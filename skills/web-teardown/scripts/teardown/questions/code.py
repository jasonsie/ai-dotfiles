"""Code evidence: what the served JavaScript and its source maps say, filed under the question it serves.

Every analyze searches the scripts the capture recorded (their text is in the HAR) for library
markers and versions (stack and hosting), route strings (routing) and API paths (API), each with
its script and line. A source map the site published is summarized as its module tree and the
packages it bundles; its sources stay in the private folder.
"""
from __future__ import annotations

import re
from urllib.parse import urljoin

from .. import boot, dom, hars, redact
from .security_headers import main_document, source

RELAY_REGISTERS = r'\b__[A-Z0-9]+_RELAY_[A-Z0-9_]+'  # the calls a server puts in its HTML to fill Relay's store
LIBRARIES = (  # (name, marker the minified code keeps, version pattern or None)
    ('React DOM', r'rendererPackageName:"react-dom"',
     r'version:"(\d+\.\d+\.\d+[^"]*)",rendererPackageName:"react-dom"'),
    ('Vue', r'__VUE_PROD_DEVTOOLS__|__vue_app__', None),
    ('Angular', r'\u0275(?:cmp|fac|mod)\b', None),
    ('Svelte', r'SvelteComponent|svelte/internal', None),
    ('jQuery', r'jQuery v\d', r'jQuery v(\d+\.\d+\.\d+)'),
    ('Lodash', r'lodash\.com', None),
    ('Redux', r'@@redux/INIT', None),
    ('TanStack Query', r'No QueryClient set, use QueryClientProvider to set one', None),
    ('Apollo Client', r'__APOLLO_CLIENT__', None),
    ('MobX', r'\[MobX\]', None),
    ('Zustand', r'zustand', None),
    ('Redux Persist', r'persist/REHYDRATE', None),
    ('RTK Query', r'/executeQuery\b', None),
    ('SWR', r'\$inf\$', None),
    ('Vuex', r'\[vuex\] ', None),
    ('Pinia', r'no active Pinia', None),
    ('NgRx', r'@ngrx/store/init', None),
    ('XState', r'xstate\.init', None),
    ('Sentry', r'sentry\.javascript\.', r'SDK_VERSION="(\d+\.\d+\.\d+)"'),
    ('axios', r'AxiosError', None),
    ('i18next', r'i18next::', None),
    ('Next.js', r'__NEXT_DATA__|__next_f|next/dist', None),
    ('Nuxt', r'__NUXT__', None),
    # inside chunks: what each library's shipped code keeps, so that a mention of its name is not enough
    ('Shiki', r'__shiki_resolved|ShikiError\b|\[Shiki\]', None),
    ('Oniguruma (WebAssembly)', r'\bgetWasmInstance\b[^}]{0,80}\bwasmBinary', None),
    ('OGL', r'Active uniform \$\{[\w$.]{1,40}\} has not been supplied|uniform is missing a value parameter', None),
    ('three.js', r'\b__THREE__\b|THREE\.WebGLRenderer', None),
    ('Monaco', r'\bMonacoEnvironment\b', None),
    ('CodeMirror', r'Unrecognized extension value in extension set|["\'`]CodeMirror-(?:scroll|linenumber)\b', None),
    ('highlight.js', r'\bhighlightAuto\b|One of your code blocks includes unescaped HTML', None),
    ('Prism', r'\bdisableWorkerMessageHandler\b', None),
    ('Lottie', r'\bbodymovin\b', None),
    ('GSAP', r'\bgsapVersions\b|\bGreenSockGlobals\b', None),
    ('Chart.js', r'Canvas is already in use\. Chart with ID', None),
    ('D3', r'too late; already (?:scheduled|started|running)', None),
    ('Leaflet', r'["\'`]leaflet-(?:pane|zoom-animated)\b', None),
    ('Mapbox GL', r'["\'`]mapboxgl-(?:canvas|ctrl|marker)\b', None),
    ('Relay', r'__RELAY_DEVTOOLS_HOOK__|\b__fragmentOwner\b|\bargumentDefinitions\b|' + RELAY_REGISTERS, None),
    ('Algolia', r'x-algolia-(?:agent|application-id)|Algolia for JavaScript', None),
    ('WebContainer', r'Only a single WebContainer instance|WebContainer already torn down', None),
    ('hls.js', r'\bhlsMediaAttach(?:ing|ed)\b', None),
    ('dash.js', r'__dashjs_factory_name', None),
    ('AG Grid', r'["\'`.]ag-root-wrapper\b', None),
    ('TanStack Table', r'\bgetCoreRowModel\b|Columns require an id', None),
    ('TanStack Virtual', r'\bgetVirtualItemForOffset\b', None),
    ('ECharts', r'_echarts_instance_', None),
    ('ProseMirror', r'\bProseMirror-(?:focused|selectednode|trailingBreak|widget)\b', None),
    ('Tiptap', r'\[tiptap (?:error|warn)\]', None),
    ('Lexical', r'__lexical(?:Editor|Key_)|data-lexical-editor', None),
    ('Slate', r'data-slate-(?:editor|node|leaf)\b', None),
    ('Quill', r'["\'`.]ql-(?:editor|clipboard)\b', None),
    ('Yjs', r'Yjs was already imported|__ \$YJS\$ __', None),
    ('Socket.IO client', r'["\'`]io (?:client|server) disconnect', None),
)
ROUTE = re.compile(r'\bpath\s*:\s*["\'](/[^"\'\s]{0,120})["\']')
API = re.compile(r'["\'`]((?:https?://[a-z0-9.-]+)?/(?:api|graphql|gql|rest|trpc|v\d+)\b[^"\'`\s]{0,120})["\'`]'
                 r'|["\'`](https?://api\.[^"\'`\s]{1,120})["\'`]', re.I)
MAP_COMMENT = re.compile(r'[#@]\s*sourceMappingURL=(\S+)\s*$')
MAP_HEADERS = ('sourcemap', 'x-sourcemap')
SAMPLE = 100  # route strings and API paths kept per question, per run


def scripts(entries: list[dict]) -> list[dict]:
    return [e for e in entries if e.get('_resourceType') == 'Script'
            or 'javascript' in e['response'].get('content', {}).get('mimeType', '')]


def map_reference(entry: dict) -> str | None:
    """The source map a script points to, by its trailing comment or a SourceMap header."""
    for header in entry['response'].get('headers', []):
        if header['name'].lower() in MAP_HEADERS:
            return header['value']
    text = entry['response'].get('content', {}).get('text') or ''
    found = MAP_COMMENT.search(text[-500:])
    return found.group(1) if found else None


def analyze(page: dict, capture: dict, evidence) -> None:
    entries = hars.entries(capture.get('har'))
    known = {(q, i['kind'], i['name']) for q, items in evidence.items.items() for i in items}

    def add(question, kind, name, **item):
        if (question, kind, name) not in known and sum(1 for k in known if k[:2] == (question, kind)) < SAMPLE:
            known.add((question, kind, name))
            evidence.add(question, kind=kind, page=page['page'], name=name, present=True, **item)

    for entry in scripts(entries):
        text = entry['response'].get('content', {}).get('text') or ''
        where = lambda offset: {**source(entry), 'line': text.count('\n', 0, offset) + 1}  # noqa: E731
        for name, marker, version in LIBRARIES:
            hit = re.search(marker, text)
            if hit:
                found = re.search(version, text) if version else None
                add('stack-and-hosting', 'library', name, value=found.group(1) if found else 'present',
                    source=where(hit.start()))
        for hit in ROUTE.finditer(text):
            path = redact.url(hit.group(1)) if '=' in hit.group(1) else hit.group(1)  # a ? alone marks an optional segment
            add('routing', 'route-string', path, value='a path in a route table', source=where(hit.start()))
        for hit in API.finditer(text):
            path = redact.url((hit.group(1) or hit.group(2)).split('?', 1)[0])
            add('api', 'api-path', path, value='an address the code calls', source=where(hit.start()))
    for line, text in inline_scripts(entries, page):
        hit = re.search(RELAY_REGISTERS, text)
        if hit:
            add('stack-and-hosting', 'library', 'Relay', value='present',
                source={'load': 'first', 'file': 'server HTML (HAR)', 'line': line + text.count('\n', 0, hit.start())})
    route_definitions(page, entries, evidence)
    for item in capture.get('maps') or []:
        sources = (item.get('map') or {}).get('sources') or []
        packages, folders = bundled(sources)
        for package in packages:
            add('stack-and-hosting', 'library', package, value='present (source map)',
                source={'load': 'first', 'file': item['file']})
        tree = ', '.join(f'{folder} ({count})' for folder, count in folders[:8])
        add('stack-and-hosting', 'source-map', redact.url(item['script']),
            value=f"{len(sources)} sources: {tree or 'no first-party folders'}; packages: {', '.join(packages) or 'none'}",
            flags={'sources': len(sources), 'packages': packages}, source={'load': 'first', 'file': item['file']})


def inline_scripts(entries: list[dict], page: dict) -> list[tuple[int, str]]:
    """(line, text) of each script written into the server's HTML."""
    document = main_document(entries, page)
    html = (document or {}).get('response', {}).get('content', {}).get('text') or ''
    return [(node.line, node.raw()) for node in dom.parse(html).elements()
            if node.tag == 'script' and 'src' not in node.attrs]


def route_definitions(page: dict, entries: list[dict], evidence) -> None:
    """The routes the scripts declare, each once with where its code loads from or where it leads."""
    known = {(i['name'], i['value']) for i in evidence.items['routing'] if i['kind'] == 'route-definition'}
    for entry in scripts(entries):
        text = entry['response'].get('content', {}).get('text') or ''
        address = entry['request']['url']
        lazy = [(at, {'path': item['path'], 'how': f"{item['load']}: {redact.url(urljoin(address, item['chunk']))}"})
                for at, item in boot.routes(text)]
        for at, item in sorted(lazy + boot.route_objects(text), key=lambda found: found[0]):
            name = '(a computed path)' if item['path'] is None else item['path'] or "''"
            if (name, item['how']) not in known and len(known) < SAMPLE:
                known.add((name, item['how']))
                evidence.add('routing', kind='route-definition', page=page['page'], name=name, present=True,
                             value=item['how'], source={**source(entry), 'line': text.count('\n', 0, at) + 1})


def bundled(sources: list[str]) -> tuple[list[str], list[tuple[str, int]]]:
    """The packages a map bundles, and its first-party folders with their file counts."""
    packages, folders = [], {}
    for path in sources:
        clean = re.sub(r'^[a-z]+://[^/]*/', '', path).lstrip('./')
        if 'node_modules/' in clean:
            parts = clean.split('node_modules/', 1)[1].split('/')
            package = '/'.join(parts[:2]) if parts[0].startswith('@') else parts[0]
            if package not in packages:
                packages.append(package)
        else:
            folder = '/'.join(clean.split('/')[:2]) if '/' in clean else '.'
            folders[folder] = folders.get(folder, 0) + 1
    return packages, sorted(folders.items(), key=lambda pair: -pair[1])
