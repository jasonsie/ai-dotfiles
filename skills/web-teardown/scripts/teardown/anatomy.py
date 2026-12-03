"""Anatomy: per page template, how the document is built, for the report and for the agent.

A page template is a kind of address among the captured pages; its first page stands for it. The
Markdown goes to anatomy/<page>/ in the report folder, the same facts as JSON to anatomy/<page>/
in the run's private folder. Both hold names, shapes, counts and flags: no script text, no
attribute values that carry data, no body values.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
from urllib.parse import urljoin

from . import additions, addresses, dom, loading, payloads, redact, regions, runs, script_roles
from .paths import private_folder
from .questions.security_headers import header_map, main_document, source, unloaded_view

CACHE_HEADERS = ('cache-control', 'age', 'etag', 'last-modified', 'expires', 'vary', 'content-encoding',
                 'x-nextjs-cache', 'x-nextjs-prerender', 'cdn-cache-control')
EDGE_HEADERS = ('server', 'via', 'x-cache', 'x-cache-hits', 'x-served-by', 'x-vercel-cache', 'x-vercel-id',
                'cf-cache-status', 'cf-ray', 'x-amz-cf-pop', 'x-timer')


def analyze_run(run: Path, evidence) -> None:
    pages_path = run / 'capture/pages.json'
    if not pages_path.is_file():
        return
    notes = runs.notes(run)
    report = Path(notes['report_dir'])
    quote = not (notes.get('sign_in') or notes.get('signed_in'))
    for template, members in templates(json.loads(pages_path.read_text())):
        first = load(run, members[0])
        if first is None:
            continue
        head = {'page': members[0]['page'], 'template': template, 'pages': [m['page'] for m in members],
                'url': redact.url(first.url)}
        document = {**head, **document_anatomy(first)}
        roles = {**head, 'scripts': script_roles.roles(first.base, first.entries, first.server, first.rendered)}
        write(run, report, head['page'], 'document', document, document_markdown(document))
        write(run, report, head['page'], 'scripts', roles, scripts_markdown(roles))
        diff = {**head, **server_against_rendered(first, quote)}
        write(run, report, head['page'], 'diff', diff, diff_markdown(diff, quote))
        file_evidence(evidence, document, roles, diff, first)


def templates(pages: list[dict]) -> list[tuple[str, list[dict]]]:
    return addresses.page_templates(pages)


class Page:
    """A captured page's first load: its entries, the main document, the server and rendered trees, and
    the address the document's relative references resolve against (its <base href>, if it has one)."""

    def __init__(self, url: str, entries: list[dict], document: dict, rendered: str):
        self.url, self.entries, self.document = url, entries, document
        self.server = dom.parse(document['response']['content'].get('text') or '')
        self.rendered = dom.parse(rendered)
        self.unseen: str | None = None  # why this document and the rendered page are two views
        base = next((node.attrs['href'] for node in self.server.elements() if node.tag == 'base' and 'href' in node.attrs), '')
        self.base = urljoin(url, base)


def load(run: Path, page: dict) -> Page | None:
    folder = run / 'capture' / page['page']
    try:
        entries = json.loads((folder / 'first.har').read_text())['log']['entries']
    except (OSError, ValueError, KeyError):
        return None
    document = main_document(entries, page)
    if document is None:
        return None
    rendered = folder / 'rendered.html'
    loaded = Page(document['request']['url'], entries, document,
                  rendered.read_text(errors='replace') if rendered.is_file() else '')
    loaded.unseen = unloaded_view(entries, page)
    return loaded


def document_anatomy(page: Page) -> dict:
    elements = loading.loading_elements(page.server, page.base)
    sides = [body_of(page.server), body_of(page.rendered)]
    return {'response': first_response(page.document), 'styles': styles(elements), 'loading': elements,
            'markers': payloads.markers(page.server, page.rendered), 'payloads': payloads.payloads(page.server),
            'body': {'server_chars': regions.chars(sides[0]), 'rendered_chars': regions.chars(sides[1]),
                     'totals': regions.attributes(sides[:1]),
                     'regions': [region.data() for region in regions.tree(*sides)]}}


def server_against_rendered(page: Page, quote: bool) -> dict:
    server, rendered = body_of(page.server), body_of(page.rendered)
    sizes = {'server_chars': regions.chars(server), 'rendered_chars': regions.chars(rendered)}
    if page.unseen:
        return {**sizes, 'not_compared': page.unseen, 'regions': []}
    return {**sizes, 'regions': additions.additions(server, rendered, regions.tree(server, rendered), quote)}


def file_evidence(evidence, document: dict, roles: dict, diff: dict, page: Page) -> None:
    """The facts a rendering answer cites, pointing at the template's artifacts."""
    first, folder = document['page'], f"anatomy/{document['page']}/"
    add = lambda kind, name, value, where, **flags: evidence.add(  # noqa: E731
        'rendering', kind=kind, page=first, name=name, present=True, value=value, flags=flags,
        source={'load': 'first', **where})
    add('anatomy', document['template'], f'document.md, scripts.md and diff.md in {folder}', {'file': folder},
        pages=document['pages'])
    for marker in document['markers']:
        add('render-context', marker['name'], marker['value'], {'file': 'server HTML (HAR)'}, line=marker.get('line'))
    raw = {redact.url(e['request']['url']): e for e in page.entries}
    for script in roles['scripts']:
        for item in script['bootstrap']:
            where = source(raw[script['url']]) if script['url'] in raw else {'file': script['name']}
            add('bootstrap', item['call'], '; '.join(item['options']) or 'no options read', where,
                line=item['line'], basis=item['basis'])
    blocks = [item for script in roles['scripts'] for item in script['deferred'] if '@defer' in item['how']]
    if blocks:
        named = Counter(words.partition('(')[0] for item in blocks for words in item['triggers'])
        listed = ', '.join(f'{words} {count}' for words, count in named.items())
        add('deferred', document['template'],
            f"{len(blocks)} deferred block{'s' if len(blocks) != 1 else ''}; "
            f"{f'triggers named in the code: {listed}' if listed else 'no trigger named in the code'}; {folder}scripts.md",
            {'file': f'{folder}scripts.md'}, blocks=len(blocks))
    if diff['regions']:
        listed = ', '.join(f"{r['region'].rsplit(' > ', 1)[-1]} ({r['change'].split(':', 1)[0]}, "
                           f"{r['added_chars']} new characters)" for r in diff['regions'][:8])
        add('client-only', document['template'], listed, {'file': f'{folder}diff.md'}, regions=len(diff['regions']))


def diff_markdown(diff: dict, quote: bool) -> str:
    lines = [f"# Server against rendered: {diff['page']} {diff['url']}", '',
             f"Page template `{diff['template']}`, captured as {', '.join(diff['pages'])}. Text on screen: "
             f"{diff['server_chars']} characters in the server's HTML, {diff['rendered_chars']} in the rendered page.", '']
    if diff.get('not_compared'):
        return '\n'.join(lines + [f"Not compared: {diff['not_compared']}.", ''])
    if not quote:
        lines += ['No page text is quoted: this run signed in.', '']
    if not diff['regions']:
        return '\n'.join(lines + ['No region exists or grows only after scripts run.', ''])
    rows = [(r['region'] + (f" ×{r['count']}" if 'count' in r else ''), r['change'], 'none' if r['server_chars'] is None else r['server_chars'], r['rendered_chars'],
             r['added_chars'], r['sample']) for r in diff['regions']]
    return '\n'.join(lines + table(('Region', 'Change', 'Server text', 'Rendered text', 'New', 'Sample of the new text'), rows)) + '\n'


def body_of(document: dom.Node) -> dom.Node:
    return next((node for node in document.elements() if node.tag == 'body'), document)


def styles(elements: list[dict]) -> dict:
    blocks = [e for e in elements if e['element'] == 'inline style' and e['loading'] != 'noscript fallback']
    beasties = any('(Beasties)' in e.get('loading', '') for e in elements)
    return {'inline_blocks': len(blocks), 'inline_bytes': sum(e['bytes'] for e in blocks),
            'framework_blocks': sum('purpose' in e for e in blocks),
            'critical_css': 'Beasties' if beasties else None}


def first_response(document: dict) -> dict:
    response = document['response']
    headers = header_map(response.get('headers', []))

    def shown(names):
        return {name: '; '.join(redact.header(name, v) for v in headers[name]) for name in names if name in headers}

    return {'status': response.get('status'), 'bytes': len((response['content'].get('text') or '').encode()),
            'transfer_bytes': response['content'].get('size'), 'cache': shown(CACHE_HEADERS), 'edge': shown(EDGE_HEADERS)}


def write(run: Path, report: Path, page: str, name: str, data: dict, markdown: str) -> None:
    private = private_folder(run / 'anatomy' / page)
    (private / f'{name}.json').write_text(json.dumps(data, indent=1, ensure_ascii=False) + '\n')
    public = report / 'anatomy' / page
    public.mkdir(parents=True, exist_ok=True)
    (public / f'{name}.md').write_text(markdown)


def document_markdown(document: dict) -> str:
    response = document['response']
    lines = [f"# Document anatomy: {document['page']} {document['url']}", '',
             f"Page template `{document['template']}`, captured as {', '.join(document['pages'])}.", '',
             '## First response', '',
             f"Status {response['status']}; {size(response['bytes'])} of HTML, {size(response['transfer_bytes'])} on the wire.",
             '']
    lines += table(('Header', 'Value'), [(name, value) for part in ('cache', 'edge')
                                        for name, value in response[part].items()])
    lines += markers_markdown(document['markers']) + loading_markdown(document) + body_markdown(document['body'])
    lines += payloads_markdown(document['payloads'])
    return '\n'.join(lines) + '\n'


def markers_markdown(found: list[dict]) -> list[str]:
    lines = ['## Render context', '']
    if not found:
        return lines + ["No framework's render marker in the server's HTML.", '']
    return lines + table(('Marker', 'Value', 'Line', 'Meaning'),
                         [(m['name'], m['value'], m.get('line'), m['meaning']) for m in found])


def payloads_markdown(found: list[dict]) -> list[str]:
    lines = ['## Inline payloads', '']
    if not found:
        return lines + ['The server HTML carries no inline data.', '']
    return lines + table(('Id', 'Line', 'Size', 'Shape (keys and types only)'),
                         [(p['id'], p['line'], size(p['bytes']), p['shape']) for p in found])


def loading_markdown(document: dict) -> list[str]:
    styles_found = document['styles']
    critical = f", critical CSS by {styles_found['critical_css']}" if styles_found['critical_css'] else ''
    lines = ['## Loading, in document order', '',
             f"{styles_found['inline_blocks']} inline style blocks ({size(styles_found['inline_bytes'])}, "
             f"{styles_found['framework_blocks']} marked by a framework){critical}.", '']
    rows = []
    for item in document['loading']:
        if item['element'] == 'meta' and rows and rows[-1][3] == 'meta':
            rows[-1][5] += f", {item['name']}"
            continue
        what = item.get('url') or item.get('id') or item.get('name') or item.get('type') or ''
        rows.append([item['order'], item['where'], item['line'], item['element'], item.get('loading', ''), what,
                     size(item['bytes']) if 'bytes' in item else '', item.get('purpose', '')])
    return lines + table(('#', 'Where', 'Line', 'Element', 'Loading', 'Name or address', 'Size', 'Purpose'), rows)


def body_markdown(body: dict) -> list[str]:
    lines = ['## Body: regions and components', '',
             f"Text on screen: {body['server_chars']} characters in the server's HTML, {body['rendered_chars']} in the "
             f"rendered page. Server HTML attributes: {marks(body['totals']) or 'none of hydration, encapsulation or event replay'}.",
             '', '```text', 'body']
    for depth, region in walk(body['regions']):
        name = region['region'] + (f" ×{region['count']}" if 'count' in region else '')
        lines.append(f"{'  ' * (depth + 1)}{name}: {text_sizes(region)}"
                     + (f"  [{marks(region['attributes'])}]" if region['attributes'] else ''))
    return lines + ['```', ''] + mermaid(body)


def walk(found: list[dict], depth: int = 0):
    for region in found:
        yield depth, region
        yield from walk(region.get('regions', []), depth + 1)


def text_sizes(region: dict) -> str:
    server, rendered = region['server_chars'], region['rendered_chars']
    if server is None:
        return f'client only / rendered {rendered}'
    return f"server {server} / {'gone after scripts' if rendered is None else f'rendered {rendered}'}"


def marks(attributes: dict) -> str:
    return ' · '.join(f"{group}: " + ', '.join(f'{name} {value}' for name, value in found.items())
                      for group, found in attributes.items())


def mermaid(body: dict, limit: int = 40) -> list[str]:
    """The region tree as a graph: the largest regions first, up to the limit, parents before children."""
    weight = lambda region: max(region['server_chars'] or 0, region['rendered_chars'] or 0)  # noqa: E731
    queue = [(region, 'body') for region in body['regions'] if weight(region)]
    lines = ['```mermaid', 'flowchart LR',
             f'  body["body<br/>server {body["server_chars"]} / rendered {body["rendered_chars"]}"]']
    drawn, client = 0, []
    while queue and drawn < limit:
        queue.sort(key=lambda pair: -weight(pair[0]))
        region, parent = queue.pop(0)
        drawn += 1
        node = f'r{drawn}'
        name = region['region'] + (f" ×{region['count']}" if 'count' in region else '')
        sizes = text_sizes(region)
        lines.append(f'  {parent} --> {node}["{name.replace(chr(34), "#quot;")}<br/>{sizes}"]')
        if region['server_chars'] is None:
            client.append(node)
        queue += [(child, node) for child in region.get('regions', []) if weight(child)]
    if client:
        lines += ['  classDef clientOnly stroke-dasharray: 5 5', f"  class {','.join(client)} clientOnly"]
    lines.append('```')
    left = sum(1 for _ in walk(body['regions'])) - drawn
    return lines + (['', f'{left} smaller regions are left out of the graph; the tree above holds them.'] if left else []) + ['']


def scripts_markdown(roles: dict) -> str:
    lines = [f"# Script roles: {roles['page']} {roles['url']}", '',
             f"Page template `{roles['template']}`, captured as {', '.join(roles['pages'])}. Lines are the script's "
             'as served; a minified file holds many statements per line.', '']
    for script in roles['scripts']:
        lines += [f"## {script['name']}", '']
        if script['url']:
            lines.append(f"- Address: {script['url']}")
        sent = script['transfer_bytes']
        wire = '' if sent is None else ', from the cache' if sent == 0 else f", {size(sent)} on the wire"
        lines += [f"- Size: {size(script['bytes'])}{wire}", f"- Loaded by: {'; '.join(script['loaded_by'])}",
                  f"- Framework runtime and libraries: {', '.join(script['runtime']) or 'none recognised'}"]
        if script['components']:
            lines.append(f"- Components it defines: {', '.join(script['components'])}" + more(script, 'components'))
        lines.append('')
        for key, title, head, row in SECTIONS:
            if script[key]:
                lines += [f'### {title}{more(script, key)}', ''] + table(head, [row(item) for item in script[key]])
    return '\n'.join(lines) + '\n'


def more(script: dict, key: str) -> str:
    return f" (first {len(script[key])} of {script[f'{key}_total']})" if f'{key}_total' in script else ''


SECTIONS = (
    ('bootstrap', 'Bootstrap', ('Line', 'Call', 'Options', 'Basis'),
     lambda b: (b['line'], b['call'], '; '.join(b['options']), b['basis'])),
    ('features', 'Framework features in the shipped code', ('Line', 'Feature', 'State', 'Basis'),
     lambda f: (f['line'], f['name'], f['state'], f['basis'])),
    ('routes', 'Routes loaded on demand', ('Line', 'Path', 'How', 'Module'),
     lambda r: (r['line'], '(a computed path)' if r['path'] is None else r['path'] or "'' (the root)", r['load'], r['chunk'])),
    ('deferred', 'Deferred blocks and lazy components', ('Line', 'How', 'Triggers', 'Modules'),
     lambda d: (d['line'], d['how'], ', '.join(d['triggers']) or ('none named' if '@defer' in d['how'] else ''),
                ', '.join(d['loads']) or 'none of their own')),
    ('calls', 'Calls', ('Line', 'Call', 'Address', 'Basis'),
     lambda c: (c['line'], c['call'], c['address'], c['basis'])),
)


def size(count: int | None) -> str:
    if count is None or count < 0:
        return 'unknown bytes'
    return f'{count} B' if count < 1024 else f'{count / 1024:.1f} KB'


def table(head: tuple, rows: list) -> list[str]:
    lines = ['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)]
    return lines + ['| ' + ' | '.join(cell(value) for value in row) + ' |' for row in rows] + ['']


def cell(value) -> str:
    return str('' if value is None else value).replace('|', '\\|').replace('\n', ' ')
