"""Kinds of address: addresses that share a template, with numbers and slugs counted alike.

/product/123 and /product/blue-shoes-42 are one kind, /product/*; /blog/how-we-moved-to-rust is
/blog/*; /api/router/RouterOutlet, a code identifier, is /api/router/*. A query keeps its parameter names, not their values. The routing answer groups the
addresses it sees this way, and the crawl opens one page per kind.
"""
from __future__ import annotations

from collections.abc import Iterable
import re
from urllib.parse import parse_qsl, unquote, urlsplit

NUMBER = re.compile(r'\d+(?:[.,]\d+)?')
HEXISH = re.compile(r'[0-9a-f]{8,}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', re.I)
LOCALE = re.compile(r'[a-z]{2}(?:[-_][A-Za-z]{2,4})?')  # en, en-us, zh-Hant, pt_BR: a dimension, not an item
IDENTIFIER = re.compile(r'[A-Za-z][A-Za-z0-9_]+')  # with a capital: RouterOutlet, provideRouter, LISTBOX
ROUTE_PARAMETER = re.compile(r'\[\[?\.{0,3}[^\]]+\]\]?|:[^/]+|\$[^/]*|\*+|\{[^}]+\}')  # [id] [...all] :id $id * {id}
SIBLINGS = 5  # this many literal leaves under one parent (below the first level) are items of one kind


def variable(segment: str) -> bool:
    """A path segment that names one thing among many: a number, an id, a hash, a slug or a code identifier."""
    text = unquote(segment)
    if not text:
        return False
    if NUMBER.fullmatch(text) or HEXISH.fullmatch(text) or not text.isascii():
        return True
    if LOCALE.fullmatch(text):
        return False
    if IDENTIFIER.fullmatch(text) and text != text.lower():
        return True
    words = [word for word in re.split(r'[-_.~]', text) if word]
    digits, letters = any(c.isdigit() for c in text), any(c.isalpha() for c in text)
    return (digits and letters and (len(text) > 6 or len(words) > 1)) or len(words) >= 3 or len(text) >= 25


def same_address(left: str, right: str) -> bool:
    """One address however it is written: the fragment, a bare or trailing slash and escapes aside."""
    a, b = urlsplit(left), urlsplit(right)
    read = lambda parts: (parts.hostname, unquote(parts.path).rstrip('/'), unquote(parts.query))  # noqa: E731
    return read(a) == read(b)


def moved(page: dict) -> bool:
    """Whether a captured page ended on another address than the one asked for."""
    return bool(page.get('final_url')) and not same_address(page['url'], page['final_url'])


def kind(address: str) -> str:
    parts = urlsplit(address)
    segments = parts.path.rstrip('/').split('/') if parts.path not in ('', '/') else ['']
    shaped = '/'.join('*' if ROUTE_PARAMETER.fullmatch(s) or variable(s) else s.lower() for s in segments) or '/'
    names = sorted({name for name, _ in parse_qsl(parts.query, keep_blank_values=True)})
    return (shaped if shaped.startswith('/') else '/' + shaped) + ('?' + '&'.join(f'{n}=*' for n in names) if names else '')


def group(addresses: Iterable[str]) -> dict[str, list[str]]:
    """Kinds with their addresses, after a sibling pass: five or more literal leaves under one parent
    below the first level (/docs/intro, /docs/setup, ...) are one kind too, and so is a hyphenated
    leaf beside a kind of slugs. So are five or more sections that each hold such a kind (see sections),
    and then those sections' own pages (see section_pages)."""
    kinds: dict[str, list[str]] = {}
    for address in addresses:
        found = kinds.setdefault(kind(address), [])
        if address not in found:
            found.append(address)
    paths = [k.partition('?')[0] for k in kinds]
    parents: dict[tuple[str, str], list[str]] = {}
    for key in kinds:
        path, _, query = key.partition('?')
        head, _, leaf = path.rpartition('/')
        has_children = any(p.startswith(path + '/') for p in paths)
        if head and leaf != '*' and not has_children:
            parents.setdefault((head, query), []).append(key)
    for (head, query), keys in parents.items():
        star = f"{head}/*{'?' + query if query else ''}"
        if star in kinds:  # beside slugs, a two-word leaf is a slug too; a single word (archive) is not
            keys = [k for k in keys if re.search(r'[-_]', k.partition('?')[0].rpartition('/')[2])] if len(keys) < SIBLINGS else keys
        elif len(keys) < SIBLINGS:
            continue
        fold(kinds, keys, star)
    sections(kinds)
    section_pages(kinds)
    return kinds


def sections(kinds: dict[str, list[str]]) -> None:
    """Pages below the first level (the second under a locale, whose sections are the site's own) that
    sit in sections alike. /api/core/*, /api/router/* and three more are one kind, /api/*/*: sections
    that differ only in their names. A single page of that depth joins them, or five single pages join
    one section of many, where their names show one shape (see alike)."""
    pools: dict[tuple[tuple[str, ...], int, str], list[str]] = {}
    paths = [k.partition('?')[0] for k in kinds]
    for key in kinds:
        path, _, query = key.partition('?')
        segments = path.split('/')[1:]
        fixed = 2 if LOCALE.fullmatch(segments[0]) else 1
        if len(segments) > fixed + 1 and (segments[-1] == '*' or not any(p.startswith(path + '/') for p in paths)):
            pools.setdefault((tuple(segments[:fixed]), len(segments), query), []).append(key)
    for (head, length, query), keys in pools.items():
        tail = f'?{query}' if query else ''
        generic = '/' + '/'.join([*head, *'*' * (length - len(head))]) + tail
        split = [key.partition('?')[0].split('/')[1:] for key in keys]
        leaves = [segments for segments in split if segments[-1] != '*']
        if len(keys) - len(leaves) >= SIBLINGS or generic in kinds:
            fold(kinds, keys, generic)
        elif len(leaves) >= SIBLINGS and alike(leaves):
            shared = [column[0] if len(set(column)) == 1 else '*' for column in zip(*split)]
            fold(kinds, keys, '/' + '/'.join(shared) + tail)


def alike(leaves: list[list[str]]) -> bool:
    """Whether single pages under different parents are one kind: a page name that repeats between
    parents (cache/enable, analytics/enable), or parents that differ before a part they all go on to
    share (listbox/guide/aria, tree/guide/aria). Pages that merely sit at one depth stay apart."""
    parents: dict[str, set[tuple[str, ...]]] = {}
    for segments in leaves:
        parents.setdefault(segments[-1], set()).add(tuple(segments[:-1]))
    if any(len(found) > 1 for found in parents.values()):
        return True
    columns = list(zip(*(segments[:-1] for segments in leaves)))
    differs = next((number for number, column in enumerate(columns) if len(set(column)) > 1), len(columns))
    return any(len(set(column)) == 1 and column[0] != '*' for column in columns[differs + 1:])


def section_pages(kinds: dict[str, list[str]]) -> None:
    """Where sections became one kind (/guide/*/*), the pages one level up, each section's own, are one
    kind too: /guide/*, when it is there already or there are five."""
    for key in list(kinds):
        path, mark, query = key.partition('?')
        head = path.removesuffix('/*/*')
        if head == path or not head or head.endswith('*'):
            continue
        star = f'{head}/*{mark}{query}'
        own = [other for other in kinds if other.partition('?')[2] == query
               and other.partition('?')[0].rpartition('/')[0] == head and not other.partition('?')[0].endswith('/*')]
        if own and (star in kinds or len(own) >= SIBLINGS):
            fold(kinds, own, star)


def fold(kinds: dict[str, list[str]], keys: list[str], into: str) -> None:
    merged = kinds.setdefault(into, [])
    for key in keys:
        if key != into:
            merged += [a for a in kinds.pop(key) if a not in merged]


def templates(pages: Iterable[tuple[str, str]]) -> dict[str, list[str]]:
    """The page templates among captured pages, given as (page id, address): each kind of address with
    its page ids, by first page. A kind on another host than the first page's is named with that host."""
    hosts: dict[str, list[tuple[str, str]]] = {}
    for page, address in pages:
        hosts.setdefault(urlsplit(address).netloc, []).append((page, address))
    found = {}
    for number, (host, members) in enumerate(hosts.items()):
        for name, addresses in group(address for _, address in members).items():
            found[(host if number else '') + name] = [page for page, address in members if address in addresses]
    return dict(sorted(found.items(), key=lambda pair: pair[1]))


def matches(route_kind: str, address_kind: str) -> bool:
    """Whether an address of one kind is served by a route; a catch-all route ([...all]) takes every
    address under its prefix."""
    path = address_kind.partition('?')[0]
    if route_kind.endswith('/**'):
        prefix = route_kind[:-3]
        return path == prefix or path.startswith(prefix + '/') or (prefix == '' and path.startswith('/'))
    return path == route_kind


def route_kind(pattern: str) -> str:
    """A route pattern's kind; a catch-all segment ends it with /**."""
    out = []
    for segment in pattern.rstrip('/').split('/'):
        if re.fullmatch(r'\[\[?\.\.\.[^\]]+\]\]?|\*', segment):
            out.append('**')
            break
        out.append('*' if ROUTE_PARAMETER.fullmatch(segment) or variable(segment) else segment.lower())
    shaped = '/'.join(out)
    return shaped if shaped.startswith('/') else '/' + shaped


def page_templates(pages: list[dict]) -> list[tuple[str, list[dict]]]:
    """The run's page templates as (kind, its page records in capture order), by each one's first page:
    the one grouping the timeline and the anatomy share. It reads the requested address, as capture does
    when it picks the page that gets the trace."""
    by_id = {page['page']: page for page in pages}
    found = templates((page['page'], page['url']) for page in pages)
    return [(name, [by_id[page] for page in members]) for name, members in found.items()]
