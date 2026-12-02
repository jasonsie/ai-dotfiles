"""Routing: the site's route table, the kinds of address it serves, how it navigates, and how its
code splits by route.

The route table comes from framework manifests the pages loaded (Next.js build and SSG manifests,
the Remix and React Router manifest), data requests (Next.js, Gatsby, Nuxt, React Server
Components), the route strings in the served code, and the addresses seen: pages, links, History
API calls and journey steps, grouped into kinds. Journeys show which steps load a new document and
which navigate on the client, and the scripts each client-side step loaded.
"""
from __future__ import annotations

from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import parse_qsl, urljoin, urlsplit

from .. import addresses, redact, run_graphs
from . import flows
from .security_headers import source

QUESTION = 'routing'
NEXT_BUILD = re.compile(r'self\.__BUILD_MANIFEST\s*=')
NEXT_ROUTE = re.compile(r'"(/[^"]*)"\s*:\s*\[')
NEXT_SSG = re.compile(r'self\.__SSG_MANIFEST\s*=\s*new Set\((\[.*?\])\)', re.S)
ROUTER_MANIFEST = re.compile(r'window\.__(remix|reactRouter)Manifest\s*=\s*\{')
DATA = (('Next.js data requests', re.compile(r'/_next/data/[^/]+(/.*?)(?:/index)?\.json$')),
        ('Gatsby page-data requests', re.compile(r'/page-data(/.*?)/page-data\.json$')),
        ('Nuxt payload requests', re.compile(r'(/.*?)/_payload\.json$')))
ROUTES_SHOWN, KINDS_SHOWN = 80, 60


def analyze_run(run: Path, evidence) -> None:
    table: dict[str, dict] = {}
    manifests: dict[str, dict] = {}
    seen: list[tuple[str, str]] = []  # (address, how it was seen)
    on_load: Counter = Counter()

    def route(pattern: str, how: str, where: dict | None, chunks: list[str] | None = None) -> dict:
        found = table.setdefault(addresses.route_kind(pattern), {'pattern': pattern, 'sources': [], 'chunks': None,
                                                                  'prerendered': False, 'data': False, 'source': where})
        if how not in found['sources']:
            found['sources'].append(how)
        if chunks is not None and found['chunks'] is None:
            found['chunks'] = chunks
        return found

    def manifest(name: str, where: dict) -> dict:
        return manifests.setdefault(name, {'count': 0, 'source': where})

    pages = json.loads((run / 'capture/pages.json').read_text()) if (run / 'capture/pages.json').is_file() else []
    own = urlsplit(pages[0].get('final_url') or pages[0]['url']).hostname if pages else ''
    for page in pages:
        folder = run / 'capture' / page['page']
        address = page.get('final_url') or page['url']
        seen += [(page['url'], 'page'), (address, 'page')]
        try:
            entries = json.loads((folder / 'first.har').read_text())['log']['entries']
        except (OSError, ValueError, KeyError):
            entries = []
        for entry in entries:
            url, text = entry['request']['url'], entry['response'].get('content', {}).get('text') or ''
            parts = urlsplit(url)
            if NEXT_BUILD.search(text):
                for pattern, chunks in next_routes(text):
                    route(pattern, 'Next.js build manifest', source(entry), chunks)
                    manifest('Next.js build manifest', source(entry))['count'] += 1
            ssg = NEXT_SSG.search(text)
            if ssg:
                for pattern in parsed_list(ssg.group(1)):
                    route(pattern, 'Next.js SSG manifest', source(entry))['prerendered'] = True
                    manifest('Next.js SSG manifest', source(entry))['count'] += 1
            for name, found in router_manifest(text):
                route(found['path'], f'{name} manifest', source(entry), found['chunks'])
                manifest(f'{name} manifest', source(entry))['count'] += 1
            for name, pattern in DATA:
                hit = pattern.search(parts.path)
                if hit and parts.hostname == own:
                    manifest(name, source(entry))['count'] += 1
                    seen.append((urljoin(address, hit.group(1) or '/'), 'data request'))
            if any(name == '_rsc' for name, _ in parse_qsl(parts.query)):
                manifest('React Server Components requests', source(entry))['count'] += 1
                seen.append((urljoin(address, parts.path), 'data request'))
        links = Links()
        links.feed((folder / 'rendered.html').read_text() if (folder / 'rendered.html').is_file() else '')
        for target in links.addresses(address):
            if urlsplit(target).scheme in ('http', 'https') and urlsplit(target).hostname == own:
                seen.append((target.split('#', 1)[0], 'link'))
        log = json.loads((folder / 'page-log.json').read_text()) if (folder / 'page-log.json').is_file() else {}
        for entry in log.get('nav') or []:
            on_load[str(entry.get('type'))] += 1
            seen.append((urljoin(address, str(entry.get('url', ''))), 'navigation'))
    for item in evidence.items[QUESTION]:
        if item['kind'] == 'route-string':
            route(item['name'], 'code', item.get('source'))
    moves, chunked = journeys(run, own, seen)
    crawled = json.loads((run / 'crawl/log.json').read_text()) if (run / 'crawl/log.json').is_file() else None
    for members in (crawled or {}).get('found', {}).values():
        seen += [(address, 'crawl') for address in members]
    visited = {entry['address'] for entry in (crawled or {}).get('visited', [])}

    groups = addresses.group(address for address, _ in seen)
    hows = {}
    for address, how in seen:
        hows.setdefault(addresses.kind(address), set()).add(how)
    for kind, found in table.items():
        observed = [k for k in {*groups, *hows} if addresses.matches(kind, k)]  # a group may be wider than a route
        found['observed'] = bool(observed)
        found['data'] = any('data request' in hows.get(k, set()) for k in observed)

    add = lambda what, name, value, where=None, **flags: evidence.add(  # noqa: E731
        QUESTION, kind=what, page='', name=name, present=True, value=value, flags=flags, source=where)
    for name, found in manifests.items():
        add('manifest', name, f"{found['count']} {'routes' if 'requests' not in name else 'requests'}", found['source'])
    for kind, found in sorted(table.items(), key=lambda pair: (not pair[1]['observed'], pair[0]))[:ROUTES_SHOWN]:
        add('route', found['pattern'], ', '.join(found['sources']), found['source'], kind=kind,
            chunks=len(found['chunks']) if found['chunks'] is not None else None, prerendered=found['prerendered'] or None,
            data=found['data'] or None, observed=found['observed'])
    for kind, members in sorted(groups.items(), key=lambda pair: (-len(pair[1]), pair[0]))[:KINDS_SHOWN]:
        hows_here = sorted(set().union(*(hows.get(addresses.kind(a), set()) for a in members)))
        add('address-kind', redact.url(kind) if kind.startswith('http') else kind,
            f"{len(members)} address{'es' if len(members) != 1 else ''}",
            examples=[flows.short(a, own) for a in members[:3]], seen=hows_here,
            crawled=bool(visited & set(members)) or None)
    if own and groups:
        unseen = sorted(kind for kind, found in table.items() if not found['observed'])
        markdown, data = run_graphs.route_tree(own, {kind: len(members) for kind, members in groups.items()}, unseen)
        written = run_graphs.write(run, 'routes', data, markdown)
        add('route-tree', 'route tree', f'{len(groups)} kinds of address, drawn as a mindmap in {written}',
            {'load': 'first', 'file': written})
    if crawled:
        add('crawl', 'crawl', f"{len(crawled['visited'])} pages, one per kind, of {crawled['kinds']} kinds found; "
            f"{crawled['stopped']}", {'load': 'crawl', 'file': 'crawl/log.json'}, budget=crawled['budget'],
            sources=[f'{k} {n}' for k, n in crawled['sources'].items()])
    if on_load:
        add('navigation', 'history calls on load', ', '.join(f'{k} {n}' for k, n in on_load.most_common()),
            {'load': 'first', 'file': 'page-log.json'})
    if moves:
        add('navigation', 'journey steps', ', '.join(f'{k} {n}' for k, n in moves.most_common()),
            {'load': 'journeys', 'file': 'requests.json'})
    for name, scripts in chunked:
        add('chunks', name, f"{len(scripts)} scripts loaded: {', '.join(scripts[:8])}",
            {'load': f"journey step {name.split(' ', 1)[0]}", 'file': 'requests.json'})


def journeys(run: Path, own: str, seen: list) -> tuple[Counter, list[tuple[str, list[str]]]]:
    """How the journey steps navigated, and the scripts each client-side step loaded."""
    moves, chunked = Counter(), []
    for folder in sorted((run / 'capture/journeys').glob('j*/s*')):
        if not (folder / 'after.json').is_file():
            continue
        step = flows.read(folder)
        found = flows.change(step, own)
        moves[found['navigation'].split(' (', 1)[0]] += 1
        seen += [(step['before'].get('url') or '', 'journey'), (step['after'].get('url') or '', 'journey')]
        scripts = [Path(urlsplit(r.get('url', '')).path).name for r in step['requests'] if r.get('resourceType') == 'Script']
        if scripts and found['navigation'] != 'full load':
            chunked.append((f"{step['record']['step']} {step['record']['label']}", scripts))
    return moves, chunked


def balanced(text: str, start: int, opening: str, closing: str) -> str:
    """The bracketed text from `start` (at an opening bracket) to its match, skipping strings."""
    depth, quote, escaped = 0, None, False
    for index in range(start, len(text)):
        char = text[index]
        if quote:
            escaped, quote = (not escaped and char == '\\'), (None if char == quote and not escaped else quote)
            continue
        if char in '"\'`':
            quote = char
        elif char == opening:
            depth += 1
        elif char == closing:
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    return text[start:]


def next_routes(text: str) -> list[tuple[str, list[str]]]:
    """Next.js build manifest routes with their chunk files (variables the minifier made count too)."""
    found = []
    for hit in NEXT_ROUTE.finditer(text):
        body = balanced(text, hit.end() - 1, '[', ']')[1:-1]
        items = [item.strip() for item in re.split(r',(?=(?:[^"]*"[^"]*")*[^"]*$)', body) if item.strip()]
        found.append((hit.group(1), [Path(i.strip('"')).name if i.startswith('"') else i for i in items]))
    return [(pattern, chunks) for pattern, chunks in found if not pattern.startswith('/_')]


def parsed_list(text: str) -> list[str]:
    try:
        return [str(item) for item in json.loads(text)]
    except ValueError:
        return []


def router_manifest(text: str) -> list[tuple[str, dict]]:
    """Routes from window.__remixManifest or __reactRouterManifest: full paths and route modules."""
    hit = ROUTER_MANIFEST.search(text)
    if not hit:
        return []
    try:
        routes = json.loads(balanced(text, hit.end() - 1, '{', '}')).get('routes') or {}
    except ValueError:
        return []
    name = 'Remix' if hit.group(1) == 'remix' else 'React Router'

    def full(route_id: str, depth: int = 0) -> str:
        found = routes.get(route_id) or {}
        own = found.get('path') or ''
        parent = full(found['parentId'], depth + 1) if found.get('parentId') and depth < 20 else ''
        return (parent.rstrip('/') + '/' + own.lstrip('/')) if own else parent or '/'

    out = []
    for route_id, found in routes.items():
        if found.get('path') is None and not found.get('index'):
            continue
        modules = [found.get('module', '')] + list(found.get('imports') or [])
        out.append((name, {'path': full(route_id) or '/', 'chunks': [Path(m).name for m in modules if m]}))
    return out


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found: list[str] = []
        self.base: str | None = None

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get('href')
        if tag == 'a' and href and not href.startswith(('#', 'mailto:', 'tel:', 'javascript:')):
            self.found.append(href)
        elif tag == 'base' and href and self.base is None:
            self.base = href

    def addresses(self, page: str) -> list[str]:
        """The links as the browser follows them: from the page's <base>, when it names one."""
        base = urljoin(page, self.base or '')
        return [urljoin(base, href) for href in self.found]
