"""Rendering: how each page's DOM gets built, from the HTML the server sent against the rendered page.

The JavaScript-off view is the main document's body as the first load's HAR recorded it: the exact
bytes the server sent, before any script ran (blocking script requests would still run inline
scripts). Evidence: how much of the rendered text the server already sent; framework markers;
cache headers that hint at prerendering; the React tree and Suspense boundaries; page speed. A
candidate strategy is computed from these, for the agent to confirm or overrule.
"""
from __future__ import annotations

from html.parser import HTMLParser
import re

from .security_headers import header_map, main_document, source, unloaded_view

QUESTION = 'rendering'
SERVER_MARKERS = (  # (name, what it means, text found in the HTML the server sent)
    ('next-data', 'Next.js pages router: server or prerendered HTML with hydration data', '__NEXT_DATA__'),
    ('next-flight', 'Next.js App Router: React Server Component payload in the HTML', 'self.__next_f'),
    ('streamed-suspense', 'React streaming: Suspense fallbacks replaced as chunks arrive', '<template id="B:'),
    ('streamed-suspense', 'React streaming: Suspense fallbacks replaced as chunks arrive', '$RC('),
    ('nuxt', 'Nuxt: server HTML with its payload', '__NUXT'),
    ('remix', 'Remix: server HTML with its route context', '__remixContext'),
    ('astro-island', 'Astro: static HTML with islands hydrated on their own', '<astro-island'),
    ('qwik', 'Qwik: resumable HTML, no hydration pass', 'q:container'),
    ('angular-hydration', 'Angular: server HTML with hydration annotations', 'ngh='),
    ('sveltekit', 'SvelteKit: server HTML with its data', '__sveltekit'),
    ('gatsby', 'Gatsby: prerendered HTML', 'id="___gatsby"'),
    ('react-root', 'React: server HTML from an older ReactDOMServer', 'data-reactroot'),
)
RENDERED_MARKERS = (('angular', 'Angular application', 'ng-version='),)
HYDRATED = {'next-data', 'nuxt', 'remix', 'sveltekit', 'angular-hydration', 'gatsby', 'react-root'}
CACHE_HINTS = ('x-nextjs-cache', 'x-nextjs-prerender', 'x-vercel-cache', 'cf-cache-status', 'x-cache', 'age',
               'cache-control')
DEVICE = 'iPhone 12'
PAINT_GAP_MS, PAINT_GAP_SHARE = 50, 0.25  # paint times closer than either are one measurement's noise


def analyze(page: dict, capture: dict, evidence) -> None:
    entries = (capture.get('har') or {}).get('log', {}).get('entries', [])
    document = main_document(entries, page)
    server = (document or {}).get('response', {}).get('content', {}).get('text') or ''
    rendered = capture.get('rendered') or ''
    add = lambda kind, name, **item: evidence.add(QUESTION, kind=kind, page=page['page'], name=name,  # noqa: E731
                                                  present=True, **item)
    server_text, rendered_text = visible_text(server), visible_text(rendered)
    unseen = unloaded_view(entries, page)
    ratio = None if unseen else text_share(server_text, rendered_text)
    add('text', 'server-vs-rendered', value=f'not compared: {unseen}' if unseen else
        f'the server sent {len(server_text)} of {len(rendered_text)} characters of text ({ratio:.0%})',
        flags={'server_chars': len(server_text), 'compared': False} if unseen else
        {'server_chars': len(server_text), 'rendered_chars': len(rendered_text), 'ratio': ratio},
        source={'load': 'first', 'file': 'server HTML (HAR) and rendered.html'})
    found = set()
    for name, meaning, needle in SERVER_MARKERS:
        if name not in found and needle in server:
            found.add(name)
            add('marker', name, value=meaning, source={'load': 'first', 'file': 'server HTML (HAR)'})
    for name, meaning, needle in RENDERED_MARKERS:
        if needle in rendered:
            found.add(name)
            add('marker', name, value=meaning, source={'load': 'first', 'file': 'rendered.html'})
    if not unseen and len(server_text) < 200 and len(rendered_text) >= 500:
        found.add('empty-shell')
        add('marker', 'empty-shell', value='the server sends an empty shell; scripts build the page',
            source={'load': 'first', 'file': 'server HTML (HAR) and rendered.html'})
    rsc = next((e for e in entries if 'x-component' in e['response'].get('content', {}).get('mimeType', '')
                or '_rsc=' in e['request']['url']), None)
    if rsc is not None:
        found.add('rsc-request')
        add('marker', 'rsc-request', value='React Server Component payloads fetched (text/x-component)',
            source=source(rsc))
    if document is not None:
        headers = header_map(document['response'].get('headers', []))
        for name in CACHE_HINTS:
            if name in headers:
                add('cache-hint', name, value='; '.join(headers[name]), source=source(document))
    react = react_flags(capture.get('react_tree') or '', capture.get('suspense') or '')
    if react['components']:
        add('react', 'component-tree', value=f"{react['components']} components, {react['compiler_memoized']} "
            f"memoized by the React Compiler, {react['suspense_boundaries']} Suspense boundaries",
            flags=react, source={'load': 'first', 'file': 'react-tree.txt, suspense.md'})
    speed = vitals_flags(capture.get('vitals') or {})
    if speed:
        measured = ', '.join(f'{k} {v}' for k, v in speed.items() if v is not None)
        traced, loads = first_load_paint(speed, (capture.get('trace') or {}).get('paint') or {})
        add('vitals', 'page-speed', value=f'reload after the first load: {measured}{loads}',
            flags={**speed, **traced}, source={'load': 'reload', 'file': 'vitals.json'})
    add('hint', 'candidate-strategy', value=candidate(found, ratio),
        source={'load': 'first', 'file': 'computed from the items above'})


def text_share(server_text: str, rendered_text: str) -> float:
    """How much of the rendered text the server's HTML already held, 0 to 1."""
    return round(min(len(server_text) / len(rendered_text), 1.0), 2) if rendered_text else 0.0


def candidate(found: set[str], ratio: float | None) -> str:
    if ratio is None:
        return "not judged: the server's HTML and the rendered page are two views"
    if 'empty-shell' in found:
        return 'client-rendered: the server sends an empty shell and the browser builds the page'
    if 'astro-island' in found:
        return 'static or server HTML with islands that hydrate on their own'
    if found & {'next-flight', 'rsc-request'}:
        return 'React Server Components' + (', streamed' if 'streamed-suspense' in found else '')
    if ratio >= 0.7 and found & HYDRATED:
        return 'server-rendered or prerendered, then hydrated in the browser'
    if ratio >= 0.7:
        return 'server HTML (static or server-rendered)'
    return 'mixed: the server sends part of the page and scripts add the rest'


def first_load_paint(reload: dict, paint: dict) -> tuple[dict, str]:
    """The first load's paint times from its trace, and whether the reload's agree with them."""
    first = {short: paint[name] for short, name in (('fcp', 'first_contentful_paint'),
                                                   ('lcp', 'largest_contentful_paint')) if name in paint}
    if not first:
        return {}, ''
    apart = any(isinstance(reload.get(f'{short}_ms'), (int, float))
                and abs(reload[f'{short}_ms'] - ms) > max(PAINT_GAP_MS, PAINT_GAP_SHARE * max(reload[f'{short}_ms'], ms))
                for short, ms in first.items())
    said = '; first load (trace): ' + ', '.join(f'{short} {ms:g} ms' for short, ms in first.items())
    if apart:
        said += '; the loads disagree: the first is what an arriving visitor waited, the reload reuses its cache'
    flags = {f'first_load_{short}_ms': ms for short, ms in first.items()}
    return {**flags, 'loads': 'disagree' if apart else 'agree'}, said


def react_flags(tree: str, suspense: str) -> dict:
    components = len(re.findall(r'^\d+ \d+ ', tree, re.M))
    counts = re.search(r'(\d+) boundaries: (\d+) dynamic holes?, (\d+) static', suspense)
    total, dynamic, static = (int(n) for n in counts.groups()) if counts else (0, 0, 0)
    return {'components': components, 'compiler_memoized': tree.count('Forget('), 'suspense_boundaries': total,
            'dynamic': dynamic, 'static': static}


def vitals_flags(data: dict) -> dict:
    if not data:
        return {}
    lcp, cls = data.get('lcp') or {}, data.get('cls') or {}
    return {'fcp_ms': data.get('fcp'), 'lcp_ms': lcp.get('startTime') if isinstance(lcp, dict) else lcp,
            'cls': cls.get('score') if isinstance(cls, dict) else cls, 'ttfb_ms': data.get('ttfb'),
            'inp_ms': data.get('inp'), 'hydration': data.get('hydration')}


def visible_text(html: str) -> str:
    class Text(HTMLParser):
        HIDDEN = {'script', 'style', 'noscript', 'template', 'head'}

        def __init__(self):
            super().__init__()
            self.depth, self.parts = 0, []

        def handle_starttag(self, tag, attrs):
            if tag in self.HIDDEN:
                self.depth += 1

        def handle_endtag(self, tag):
            if tag in self.HIDDEN and self.depth:
                self.depth -= 1

        def handle_data(self, data):
            if not self.depth:
                self.parts.append(data)

    parser = Text()
    parser.feed(html)
    return ' '.join(' '.join(parser.parts).split())
