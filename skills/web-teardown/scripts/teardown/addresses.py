"""Kinds of address: addresses that share a template, with numbers and slugs counted alike.

/product/123 and /product/blue-shoes-42 are one kind, /product/*; /blog/how-we-moved-to-rust is
/blog/*. A query keeps its parameter names, not their values. The routing answer groups the
addresses it sees this way, and the crawl opens one page per kind.
"""
from __future__ import annotations

from collections.abc import Iterable
import re
from urllib.parse import parse_qsl, unquote, urlsplit

NUMBER = re.compile(r'\d+(?:[.,]\d+)?')
HEXISH = re.compile(r'[0-9a-f]{8,}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', re.I)
LOCALE = re.compile(r'[a-z]{2}(?:[-_][A-Za-z]{2,4})?')  # en, en-us, zh-Hant, pt_BR: a dimension, not an item
ROUTE_PARAMETER = re.compile(r'\[\[?\.{0,3}[^\]]+\]\]?|:[^/]+|\$[^/]*|\*+|\{[^}]+\}')  # [id] [...all] :id $id * {id}
SIBLINGS = 5  # this many literal leaves under one parent (below the first level) are items of one kind


def variable(segment: str) -> bool:
    """A path segment that names one thing among many: a number, an id, a hash or a slug."""
    text = unquote(segment)
    if not text:
        return False
    if NUMBER.fullmatch(text) or HEXISH.fullmatch(text) or not text.isascii():
        return True
    if LOCALE.fullmatch(text):
        return False
    words = [word for word in re.split(r'[-_.~]', text) if word]
    digits, letters = any(c.isdigit() for c in text), any(c.isalpha() for c in text)
    return (digits and letters and (len(text) > 6 or len(words) > 1)) or len(words) >= 3 or len(text) >= 25


def kind(address: str) -> str:
    parts = urlsplit(address)
    segments = parts.path.rstrip('/').split('/') if parts.path not in ('', '/') else ['']
    shaped = '/'.join('*' if ROUTE_PARAMETER.fullmatch(s) or variable(s) else s.lower() for s in segments) or '/'
    names = sorted({name for name, _ in parse_qsl(parts.query, keep_blank_values=True)})
    return (shaped if shaped.startswith('/') else '/' + shaped) + ('?' + '&'.join(f'{n}=*' for n in names) if names else '')


def group(addresses: Iterable[str]) -> dict[str, list[str]]:
    """Kinds with their addresses, after a sibling pass: five or more literal leaves under one parent
    below the first level (/docs/intro, /docs/setup, ...) are one kind too, and so is a hyphenated
    leaf beside a kind of slugs."""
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
        merged = kinds.setdefault(star, [])
        for key in keys:
            merged += [a for a in kinds.pop(key) if a not in merged]
    return kinds


def templates(pages: Iterable[tuple[str, str]]) -> dict[str, list[str]]:
    """The page templates among captured pages, given as (page id, address): each kind of address with
    its page ids. The kinds carry their host when the pages span more than one."""
    hosts: dict[str, list[tuple[str, str]]] = {}
    for page, address in pages:
        hosts.setdefault(urlsplit(address).netloc, []).append((page, address))
    found = {}
    for host, members in hosts.items():
        for name, addresses in group(address for _, address in members).items():
            found[(host if len(hosts) > 1 else '') + name] = [page for page, address in members if address in addresses]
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
