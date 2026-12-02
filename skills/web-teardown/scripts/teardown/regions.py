"""The body as a tree of regions and components, in the server's HTML and in the rendered page.

A region is an element that names a part of the page: a landmark, a component host (a custom
element or one a framework marked), an island, or an app root. Server and rendered regions are
paired by tag, id and first class, in order; each side counts its on-screen text, and the server
side the attributes hydration, style encapsulation and event replay use (the rendered side's,
where the server sent no such region).
"""
from __future__ import annotations

import re

from . import redact
from .dom import Node, texts

LANDMARKS = {'header', 'nav', 'main', 'footer', 'aside', 'section', 'article', 'form', 'dialog'}
APP_ROOTS = {'root', 'app', '__next', '__nuxt', 'svelte', '___gatsby', '__layout'}
SKIPPED = {'script', 'style', 'template', 'noscript', 'svg', 'link'}
FRAMEWORK_MARKS = ('ngh', 'data-server-rendered', 'data-v-app', 'data-reactroot', 'q:container')
EMAIL = re.compile(r'[^@\s<>"\'()]+@[^@\s<>"\'()]+\.[a-z]{2,}', re.I)
LONG = re.compile(r'[\w+/=.-]{20,}')
NUMBERS = re.compile(r'\d(?:[ -]?\d){8,}')  # card, account and phone numbers


def public_words(text: str) -> str:
    """On-screen or attribute words safe to quote: addresses redacted, emails, keys and long numbers removed."""
    def key_like(found):
        run = found.group(0)
        mixed = all(any(map(kind, run)) for kind in (str.isdigit, str.isupper, str.islower))
        return redact.SECRET if mixed or sum(map(str.isdigit, run)) >= 4 else run

    return NUMBERS.sub(redact.SECRET, LONG.sub(key_like, EMAIL.sub(redact.SECRET, redact.text(text))))


def is_region(node: Node) -> bool:
    if node.tag in LANDMARKS or '-' in node.tag:
        return True
    if any(name in node.attrs for name in FRAMEWORK_MARKS) or any(n.startswith('_nghost') for n in node.attrs):
        return True
    identity = node.attrs.get('id', '')
    return identity in APP_ROOTS or bool(identity) and node.parent is not None and node.parent.tag == 'body'


def subregions(node: Node) -> list[Node]:
    """The nearest regions under a node, in document order."""
    found, stack = [], [child for child in reversed(node.children) if isinstance(child, Node)]
    while stack:
        child = stack.pop()
        if child.tag in SKIPPED:
            continue
        if is_region(child):
            found.append(child)
        else:
            stack += [c for c in reversed(child.children) if isinstance(c, Node)]
    return found


def label(node: Node) -> str:
    identity = node.attrs.get('id', '')
    if identity and not re.search(r'\d{3,}', identity):
        return public_words(f'{node.tag}#{identity[:40]}')
    if node.tag == 'astro-island':
        component = node.attrs.get('component-url', '').rsplit('/', 1)[-1].split('.', 1)[0]
        return f'astro-island({public_words(component[:40])})' if component else 'astro-island'
    classes = node.attrs.get('class', '').split()
    if '-' not in node.tag and classes and any(n.startswith('_nghost') for n in node.attrs):
        return public_words(f'{node.tag}.{classes[0][:40]}')
    return node.tag


class Region:
    def __init__(self, name: str, server: Node | None, rendered: Node | None):
        self.name = name
        self.servers = [server] if server is not None else []
        self.rendereds = [rendered] if rendered is not None else []
        self.children: list[Region] = []

    @property
    def server_chars(self) -> int | None:
        return sum(map(chars, self.servers)) if self.servers else None

    @property
    def rendered_chars(self) -> int | None:
        return sum(map(chars, self.rendereds)) if self.rendereds else None

    def count(self) -> int:
        return max(len(self.servers), len(self.rendereds))

    def data(self) -> dict:
        found = {'region': self.name, 'server_chars': self.server_chars, 'rendered_chars': self.rendered_chars,
                 'attributes': attributes(self.servers or self.rendereds)}
        if self.count() > 1:
            found['count'] = self.count()
        if self.children:
            found['regions'] = [child.data() for child in self.children]
        return found


def chars(node: Node) -> int:
    return len(' '.join(texts(node)))


def tree(server: Node | None, rendered: Node | None) -> list[Region]:
    """The paired regions under the two nodes; alike childless siblings count as one."""
    def keyed(node):
        found, seen = {}, {}
        for child in subregions(node) if node is not None else []:
            key = (label(child), (child.attrs.get('class', '').split() or [''])[0])
            seen[key] = seen.get(key, 0) + 1
            found[(*key, seen[key])] = child
        return found

    ours, theirs = keyed(server), keyed(rendered)
    paired = []
    for key in [*theirs, *(key for key in ours if key not in theirs)]:
        region = Region(key[0], ours.get(key), theirs.get(key))
        region.children = tree(ours.get(key), theirs.get(key))
        paired.append(region)
    merged: dict[str, Region] = {}
    out = []
    for region in paired:
        if region.children:
            out.append(region)
        elif region.name in merged:
            merged[region.name].servers += region.servers
            merged[region.name].rendereds += region.rendereds
        else:
            merged[region.name] = region
            out.append(region)
    return out


def attributes(nodes: list[Node]) -> dict:
    """Counts over the regions' elements of what hydration, encapsulation and event replay leave in the HTML."""
    hydration, encapsulation, events = {}, {}, {}

    def count(into, name):
        into[name] = into.get(name, 0) + 1

    for top in nodes:
        for node in (top, *top.elements()):
            names = node.attrs
            if 'ng-server-context' in names:
                hydration['ng-server-context'] = word(names['ng-server-context'])
            for mark in ('ngh', 'data-reactroot', 'data-server-rendered', 'data-v-app', 'q:container'):
                if mark in names:
                    count(hydration, mark)
            if node.tag == 'astro-island':
                count(hydration, f"island client:{word(names.get('client', 'none'))}")
            for prefix in ('_ngcontent', '_nghost', 'data-astro-cid'):
                if any(name.startswith(prefix) for name in names):
                    count(encapsulation, prefix)
            if any(re.fullmatch(r'data-v-[0-9a-f]{6,10}', name) for name in names):
                count(encapsulation, 'data-v (Vue scoped)')
            if re.search(r'(?<!\S)svelte-[a-z0-9]{4,10}(?!\S)', names.get('class', '')):
                count(encapsulation, 'svelte- class')
            if 'jsaction' in names:
                count(events, 'jsaction')
            if any(name.startswith('on:') for name in names):
                count(events, 'on: (Qwik)')
    return {group: dict(sorted(found.items())) for group, found in
            (('hydration', hydration), ('encapsulation', encapsulation), ('events', events)) if found}


def word(value: str) -> str:
    return value if re.fullmatch(r'[\w,.-]{0,40}', value) else redact.SECRET
