"""What the server's HTML carries besides markup: inline payloads, by id, size and shape, and the
marks that say how the page was rendered. Shapes are keys and types only.
"""
from __future__ import annotations

import json
import re

from . import proof, redact
from .brackets import balanced
from .dom import Node
from .loading import DATA_TYPES
from .regions import attributes, public_words, word

ASSIGNED = re.compile(r'\b(?:window|self|globalThis)\.(__[A-Za-z0-9_]{2,40}|[A-Z][A-Z0-9_]{3,40})\s*=\s*(?=[\[{])')
SWAP = re.compile(r'\$R[CRS]\(\s*"([\w:-]{1,20})"\s*,\s*"([\w:-]{1,20})"')
BLOCKS_LISTED = 12
CONTEXTS = {'ssg': 'Angular prerendered this page at build time', 'ssr': 'Angular rendered this page for this request',
            'isg': 'Angular rendered this page on demand and cached it'}


def inline_scripts(document: Node) -> list[Node]:
    return [node for node in document.elements() if node.tag == 'script' and 'src' not in node.attrs]


def payloads(document: Node) -> list[dict]:
    found = []

    def add(name, node, text):
        taken = sum(p['id'] == name or p['id'].startswith(name + ' #') for p in found)
        found.append({'id': f'{name} #{taken + 1}' if taken else name, 'line': node.line, 'bytes': len(text.encode()),
                      'shape': redact.body_shape(text) or 'not JSON'})

    flight = []
    for node in inline_scripts(document):
        text, attrs = node.raw(), node.attrs
        if DATA_TYPES.search(attrs.get('type', '')):
            if 'data-sveltekit-fetched' in attrs:
                add(f"sveltekit-fetched {redact.url(attrs.get('data-url', ''))}", node, text)
            else:
                add(public_words(attrs.get('id') or attrs.get('type'))[:60], node, text)
            continue
        if 'self.__next_f' in text:
            flight.append((node, text))
            continue
        for hit in ASSIGNED.finditer(text):
            opening = text[hit.end()]
            add(f'window.{hit.group(1)}', node, balanced(text, hit.end(), opening, ']' if opening == '[' else '}'))
    if flight:
        found.append({'id': 'self.__next_f', 'line': flight[0][0].line,
                      'bytes': sum(len(text.encode()) for _, text in flight),
                      'shape': f'React Server Component stream in {len(flight)} inline scripts'})
    return found


def markers(server: Node, rendered: Node) -> list[dict]:
    found = []

    def add(name, value, meaning, node=None):
        found.append({'name': name, 'value': value, 'meaning': meaning, **({'line': node.line} if node else {})})

    elements = list(server.elements())
    inline = [(node, node.raw()) for node in inline_scripts(server)]
    context = next((node for node in elements if 'ng-server-context' in node.attrs), None)
    if context is not None:
        value = word(context.attrs['ng-server-context'])
        add('ng-server-context', value, CONTEXTS.get(value, 'Angular rendered this page on a server'), context)
    versioned = next((node for node in (*elements, *rendered.elements()) if 'ng-version' in node.attrs), None)
    if versioned is not None:
        add('ng-version', word(versioned.attrs['ng-version'].split('+', 1)[0]), 'the Angular version the page names')
    counts = attributes([server])
    if counts.get('hydration', {}).get('ngh'):
        add('ng-hydration', f"{counts['hydration']['ngh']} elements annotated ngh",
            'Angular can hydrate this HTML: the annotations map DOM nodes to components')
    if counts.get('events', {}).get('jsaction'):
        add('event-replay', f"{counts['events']['jsaction']} jsaction elements",
            'events on these elements before hydration are recorded and replayed')
    deferred = proof.blocks(server)
    if deferred:
        listed = ', '.join(f'{word(block)} {hydrates(nodes)}' for block, nodes in list(deferred.items())[:BLOCKS_LISTED])
        add('incremental-hydration', f"{len(deferred)} block{'s' if len(deferred) != 1 else ''}: {listed}",
            'Angular: each block of server HTML hydrates on its own trigger, read from its jsaction events',
            next(iter(deferred.values()))[0])
    for node, text in inline:
        if node.attrs.get('id') == '__NEXT_DATA__':
            add('__NEXT_DATA__', next_data(text), 'Next.js pages router: the data the page hydrates with', node)
        if node.attrs.get('id') == '__NUXT_DATA__':
            add('__NUXT_DATA__', f"data-ssr {word(node.attrs.get('data-ssr', 'unset'))}",
                'Nuxt: the payload the app hydrates with', node)
    pushes = [(node, text.count('__next_f.push(')) for node, text in inline if '__next_f.push(' in text]
    if pushes:
        add('next-flight', f'{sum(n for _, n in pushes)} self.__next_f chunks',
            'Next.js App Router: React Server Component payload streamed into the HTML', pushes[0][0])
    swaps = [(node, hit) for node, text in inline for hit in SWAP.finditer(text)]
    if swaps:
        listed = ', '.join(f'{hit.group(1)} filled from {hit.group(2)}' for _, hit in swaps[:8])
        add('streaming-swaps', f"{len(swaps)} swap{'s' if len(swaps) != 1 else ''}: {listed}",
            'React streaming: the shell was sent first, and late segments moved into their placeholders', swaps[0][0])
    islands = [node for node in elements if node.tag == 'astro-island']
    if islands:
        listed = ', '.join(sorted({f"{island_name(i)} client:{word(i.attrs.get('client', 'none'))}" for i in islands}))
        add('astro-islands', f"{len(islands)} island{'s' if len(islands) != 1 else ''}: {listed[:300]}",
            'Astro: static HTML in which only these islands hydrate', islands[0])
    started = next((node for node, text in inline if '__sveltekit_' in text), None)
    if started is not None or any('data-sveltekit-fetched' in node.attrs for node, _ in inline):
        add('sveltekit', 'client start script in the HTML' if started is not None else 'fetched data in the HTML',
            'SvelteKit: server HTML the client app takes over', started)
    for attribute, name, meaning in (('data-server-rendered', 'vue-server-rendered', 'Vue 2 server rendering'),
                                     ('data-v-app', 'vue-app', 'a Vue 3 app root already in the server HTML'),
                                     ('data-reactroot', 'react-root', 'server HTML from an older ReactDOMServer'),
                                     ('q:container', 'qwik-container', 'Qwik: resumable HTML, no hydration pass')):
        node = next((node for node in elements if attribute in node.attrs), None)
        if node is not None:
            add(name, attribute, meaning, node)
    return found


def hydrates(nodes: list[Node]) -> str:
    """The hydrate trigger a block's root elements name: Angular listens for these events to wake it."""
    events = {name for node in nodes for name in re.findall(r'(\w+):', node.attrs.get('jsaction', ''))}
    if 'mouseenter' in events:
        return 'hydrate on hover'
    if {'click', 'keydown'} <= events:
        return 'hydrate on interaction'
    return 'with no trigger named in the HTML'


def island_name(node: Node) -> str:
    return public_words(node.attrs.get('component-url', '').rsplit('/', 1)[-1].split('.', 1)[0][:40]) or 'unnamed'


def next_data(text: str) -> str:
    try:
        data = json.loads(text)
        page = str(data.get('page', ''))[:120]
    except (ValueError, AttributeError):
        return 'present, not readable'
    how = [label for key, label in (('gssp', 'getServerSideProps'), ('gsp', 'getStaticProps'),
                                    ('autoExport', 'static, no data function'), ('isFallback', 'fallback page'),
                                    ('appGip', 'getInitialProps in _app'), ('gip', 'getInitialProps')) if data.get(key)]
    return ', '.join([f'page {redact.text(page)}', *how])
