"""Each script's role on a page: how it was loaded and by what, what it carries, how it boots the
app, the routes and deferred blocks it declares, and the calls it makes, each with its line.

The scripts are the first load's (their text is in the HAR) and the server HTML's inline ones. An
inline script's lines are the document's.
"""
from __future__ import annotations

import bisect
import re
from urllib.parse import urljoin, urlsplit

from . import boot, proof, redact
from .dom import Node
from .loading import DATA_TYPES
from .questions.code import LIBRARIES, scripts as script_entries

RUNTIMES = LIBRARIES + (('Angular', r'ɵɵdefineComponent|["\'`]NgStandalone["\'`]', None),
                        ('Astro', r'astro-island|self\.Astro\b', None), ('SvelteKit', r'__sveltekit', None),
                        ('Qwik', r'qwikloader|q:container', None), ('webpack', r'__webpack_require__|webpackChunk', None))
STATIC = re.compile(r'(?:\bfrom|\bimport)\s*(["\'`])((?:\.{0,2}/|https?://)[^"\'`\s]{1,200})\1')
COMPONENT = re.compile(r'\bselectors:\s*\[\[\s*(["\'`])([a-z]\w*(?:-\w+)+)\1')
LITERAL_CALLS = (
    ('fetch', re.compile(r'(?:(?<![\w$.])|\b(?:window|self|globalThis)\.)fetch\(\s*(["\'`])([^"\'`\s]{1,200})\1')),
    ('sendBeacon', re.compile(r'\bsendBeacon\(\s*(["\'`])([^"\'`\s]{1,200})\1')),
    ('WebSocket', re.compile(r'\bnew WebSocket\(\s*(["\'`])([^"\'`\s]{1,200})\1')),
    ('EventSource', re.compile(r'\bnew EventSource\(\s*(["\'`])([^"\'`\s]{1,200})\1')),
    ('XHR', re.compile(r'\.open\(\s*["\'](?:GET|POST|PUT|PATCH|DELETE|HEAD)["\']\s*,\s*(["\'`])([^"\'`\s]{1,200})\1')))
REQUESTS = {'Fetch', 'XHR', 'EventSource', 'WebSocket', 'Ping'}
CONTENT_HASH = re.compile(r'[.-]([0-9a-f]{12,40})\.m?js$')
LIMITS = {'calls': 25, 'routes': 60, 'deferred': 40, 'components': 30}


class Script:
    def __init__(self, name: str, base: str, text: str, url: str | None, line: int = 1, entry: dict | None = None):
        self.name, self.base, self.text, self.url, self.first_line, self.entry = name, base, text, url, line, entry
        self.breaks = [found.start() for found in re.finditer('\n', text)]

    def line(self, offset: int) -> int:
        return self.first_line + bisect.bisect_left(self.breaks, offset)


def short(url: str) -> str:
    """A script's file name, or its host and path where the last segment is no file name."""
    parts = urlsplit(url)
    last = parts.path.rstrip('/').rsplit('/', 1)[-1]
    return last if '.' in last else f'{parts.netloc}{parts.path}'


def scripts_of(base: str, entries: list[dict], server: Node) -> list[Script]:
    found, seen = [], set()
    for entry in script_entries(entries):
        url = entry['request']['url']
        if url not in seen and not url.startswith('data:'):
            seen.add(url)
            found.append(Script(short(url), url, entry['response'].get('content', {}).get('text') or '', url, entry=entry))
    for node in server.elements():
        if node.tag == 'script' and 'src' not in node.attrs and not DATA_TYPES.search(node.attrs.get('type', '')):
            found.append(Script(f'inline script, server HTML line {node.line}', base, node.raw(), None, node.line))
    return found


def roles(base: str, entries: list[dict], server: Node, rendered: Node) -> list[dict]:
    scripts = scripts_of(base, entries, server)
    loaders = relations(base, scripts, server, rendered)
    instructions = across(scripts, {s.name: dict.fromkeys(boot.defer_functions(s.text), True) for s in scripts})
    triggers = across(scripts, {s.name: boot.trigger_functions(s.text) for s in scripts})
    proven = proof.hydration(server)
    requests = [e for e in entries if e.get('_resourceType') in REQUESTS]
    found = []
    for script in scripts:
        facts = {
            'bootstrap': [{**item, 'line': script.line(at)} for at, item in boot.bootstraps(script.text, proven)],
            'features': [{**item, 'line': script.line(at)} for at, item in boot.features(script.text, proven)],
            'routes': [{**item, 'chunk': target(script, item['chunk']), 'line': script.line(at)}
                       for at, item in boot.routes(script.text)],
            'deferred': [{**item, 'loads': [target(script, spec) for spec in item['loads']], 'line': script.line(at)}
                         for at, item in boot.deferred(script.text, set(instructions[script.name]), triggers[script.name])],
            'calls': calls(script, requests),
            'components': list(dict.fromkeys(hit.group(2) for hit in COMPONENT.finditer(script.text))),
        }
        if script.url is None and not any(facts.values()):
            continue  # an inline script with nothing beyond the purpose the document anatomy gives
        record = {'name': script.name, 'url': redact.url(script.url) if script.url else None,
                  'bytes': len(script.text.encode()),
                  'transfer_bytes': script.entry['response'].get('content', {}).get('size') if script.entry else None,
                  'loaded_by': loaders.get(script.url, []) if script.url else ['inline in the server HTML'],
                  'runtime': runtime(script.text)}
        for key, values in facts.items():
            record[key] = values[:LIMITS.get(key, len(values))]
            if len(values) > len(record[key]):
                record[f'{key}_total'] = len(values)
        count_defers(record, facts['deferred'])
        found.append(record)
    return found


def deferred_in(entries: list[dict], new: set[str], names: dict) -> list[dict]:
    """The deferred blocks of the scripts at the `new` addresses, read for nothing else. The others
    matter only for the names a new one may import from them; `names` keeps what each script holds
    and exports (defer instructions, then triggers), so a large bundle is searched once."""
    scripts = scripts_of('', entries, Node('', {}))
    for script in scripts:
        if script.url not in names:
            own = (dict.fromkeys(boot.defer_functions(script.text), True), boot.trigger_functions(script.text))
            names[script.url] = [(held, exported_by(script, held)) for held in own]
    urls = {script.url for script in scripts}
    exported = [{key: value for url in urls for key, value in names[url][kind][1].items()} for kind in (0, 1)]
    found = []
    for script in scripts:
        if redact.url(script.url) not in new:
            continue
        instructions, triggers = ({**names[script.url][kind][0], **imported(script, urls, exported[kind])}
                                  for kind in (0, 1))
        blocks = [{**item, 'loads': [target(script, spec) for spec in item['loads']], 'line': script.line(at)}
                  for at, item in boot.deferred(script.text, set(instructions), triggers)]
        if blocks:
            record = {'name': script.name, 'url': redact.url(script.url), 'deferred': blocks[:LIMITS['deferred']]}
            if len(blocks) > len(record['deferred']):
                record['deferred_total'] = len(blocks)
            count_defers(record, blocks)
            found.append(record)
    return found


def count_defers(record: dict, blocks: list[dict]) -> None:
    """Beside a cut list, how many of all the blocks are @defer blocks, which lazy components are not."""
    if len(blocks) > len(record['deferred']):
        record['defer_total'] = sum('@defer' in block['how'] for block in blocks)


def target(script: Script, specifier: str) -> str:
    return redact.url(urljoin(script.base, specifier))


def runtime(text: str) -> list[str]:
    return list(dict.fromkeys(name for name, marker, _ in RUNTIMES if re.search(marker, text)))


def relations(base: str, scripts: list[Script], server: Node, rendered: Node) -> dict[str, list[str]]:
    """Per script address, what names it: the server HTML, importing scripts, islands; failing those,
    a script element only the rendered page has, or its address inside other code."""
    found: dict[str, list[str]] = {}

    def add(url, how):
        if how not in found.setdefault(url, []):
            found[url].append(how)

    in_server = set()
    for node in server.elements():
        attrs = node.attrs
        if node.tag == 'script' and 'src' in attrs:
            url = urljoin(base, attrs['src'])
            in_server.add(url)
            modes = [word for word, on in (('module', attrs.get('type') == 'module'), ('async', 'async' in attrs),
                                           ('defer', 'defer' in attrs)) if on]
            add(url, f"script element in the server HTML {'head' if node.within('head') else 'body'}, "
                     f"line {node.line} ({' '.join(modes) or 'parser-blocking'})")
        elif node.tag == 'link' and 'href' in attrs:
            rels = attrs.get('rel', '').split()
            rel = next((r for r in rels if r in ('modulepreload', 'prefetch')
                        or r == 'preload' and attrs.get('as') == 'script'), None)
            if rel:
                add(urljoin(base, attrs['href']), f'{rel} in the server HTML, line {node.line}')
        elif node.tag == 'astro-island':
            for key in ('component-url', 'renderer-url'):
                if attrs.get(key):
                    client = re.sub(r'[^\w-]', '', attrs.get('client', 'none'))
                    add(urljoin(base, attrs[key]), f'astro-island {key} (client:{client})')
    for script in scripts:
        for how, pattern in (('static import', STATIC), ('dynamic import()', boot.IMPORT)):
            for hit in pattern.finditer(script.text):
                url = urljoin(script.base, hit.group(2))
                if url != script.url:
                    add(url, f'{how} in {script.name}{"" if script.url is None else f" line {script.line(hit.start())}"}')
    at_run_time = {urljoin(base, node.attrs['src']) for node in rendered.elements()
                   if node.tag == 'script' and 'src' in node.attrs} - in_server
    for script in scripts:
        if script.url is None or script.url in found:
            continue
        if script.url in at_run_time:
            add(script.url, 'script element added after load (only the rendered page has it)')
        parts = urlsplit(script.url)
        hashed = CONTENT_HASH.search(parts.path)
        needles = [(f'{parts.netloc}{parts.path}', 'address appears in {} line {}')] if len(parts.path) > 3 else []
        if hashed:
            needles.append((hashed.group(1), "content hash appears in {} line {} (a bundler's chunk map)"))
        for needle, how in needles:
            other = next((other for other in scripts if other is not script and needle in other.text), None)
            if other is not None:
                add(script.url, 'inferred: its ' + how.format(other.name, other.line(other.text.find(needle))))
                break
        found.setdefault(script.url, ['not named by the HTML or by the scripts read'])
    for url, names in found.items():
        if any(how.startswith('script element in the server HTML') for how in names):  # later static imports only reuse it
            found[url] = [how for how in names if not how.startswith('static import')]
    return found


def across(scripts: list[Script], own: dict[str, dict]) -> dict[str, dict]:
    """Per script, what is known of the names it calls: its own, and those an import gave it from the
    script that holds them."""
    urls = {s.url for s in scripts if s.url}
    exported = {key: value for script in scripts for key, value in exported_by(script, own[script.name]).items()}
    return {s.name: {**own[s.name], **imported(s, urls, exported)} for s in scripts}


def exported_by(script: Script, own: dict) -> dict[tuple, object]:
    """What is known of the names a script exports, by its address and the public name."""
    found = {}
    for clause in re.findall(r'\bexport\{([^}]*)\}', script.text) if own else []:
        for local, _, public in (item.strip().partition(' as ') for item in clause.split(',')):
            if local in own:
                found[(script.url, public or local)] = own[local]
    return found


def imported(script: Script, urls: set[str], exported: dict[tuple, object]) -> dict:
    """What is known of the names a script's imports gave it, from the scripts at `urls`."""
    found = {}
    for clause, _, specifier in re.findall(r'\bimport\{([^}]*)\}\s*from\s*(["\'`])([^"\'`]+)\2', script.text):
        url = urljoin(script.base, specifier)
        if url in urls:
            for public, _, local in (item.strip().partition(' as ') for item in clause.split(',')):
                if (url, public) in exported:
                    found[local or public] = exported[(url, public)]
    return found


def calls(script: Script, requests: list[dict]) -> list[dict]:
    """The calls written with a literal address, then the page's own requests whose address the code holds."""
    found = {}
    for name, pattern in LITERAL_CALLS:
        for hit in pattern.finditer(script.text):
            address = redact.url(re.sub(r'\$\{[^}]*\}', '{…}', hit.group(2)))
            found.setdefault((script.line(hit.start()), path_of(address)),
                             {'call': name, 'address': address, 'line': script.line(hit.start()),
                              'basis': 'observed in the code: a literal address'})
    for entry in requests:
        url = entry['request']['url']
        path = urlsplit(url).path
        at = script.text.find(path) if len(path) >= 6 else -1
        if at >= 0:
            address = redact.url(url).split('?', 1)[0] + ('?…' if urlsplit(url).query else '')  # a query's values are data
            found.setdefault((script.line(at), path), {
                'call': f"request {entry['request']['method']}", 'address': address, 'line': script.line(at),
                'basis': "inferred: the page made this request, and its path appears here"})
    return sorted(found.values(), key=lambda call: call['line'])


def path_of(address: str) -> str:
    return urlsplit(address.replace('{…}', '')).path
