"""Page templates: captured pages grouped by layout, each keeping its kinds of address.

The signal is the page's structure in its rendered body, the containers that wrap the page and what
its content region holds (<main>, else what content_region reaches): it is there on every site, while a route's chunk is named differently by each
framework and a load also fetches chunks for the content. Kinds of address on one host whose first
pages have one structure are one template; a kind is never split, and one with too few containers to
compare stays its own.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import re
from urllib.parse import urlsplit

from . import addresses, dom

LANDMARKS = {'header', 'nav', 'main', 'aside', 'footer', 'form'}
CHROME = LANDMARKS - {'main', 'form'}
BELOW_MAIN, BELOW_BODY = 2, 4  # wrapper levels compared by name; deeper names follow the content
TELLING = 2  # named containers it takes to compare two pages at all
UNREAD = CHROME | {'script', 'style', 'template', 'noscript', 'svg'}
FIELDS = {'input', 'select', 'textarea'}
BUTTONS = {'hidden', 'submit', 'button', 'reset', 'image'}  # input types that take no entry
FORM_FIELDS = 3  # fewer are a search box or an "add" control beside other content
CARD_PARTS = {'img', 'picture', 'figure', 'h2', 'h3', 'h4', 'div'}  # what sets a card apart from a prose list item
ALIKE = 3  # siblings of one name that make a repeated structure
NAV_ROLES = {'navigation', 'banner', 'contentinfo', 'complementary', 'search'}
NAV_NAME = re.compile(r'(?:^|[-_])(?:side-?bar|side-?nav|top-?bar|nav-?bar|nav|menu|drawer|breadcrumbs?)(?:$|[-_])', re.I)
HEADINGS = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
LINK_LIST = 3  # links in a block with no heading, text, table, image or field make it a menu


def grouped(run: Path, pages: list[dict]) -> list[dict]:
    """Each template with its page records and, under each kind of address, the ids of its pages. It is
    named by its first page's kind, as capture picks the page it traces."""
    by_id = {page['page']: page for page in pages}
    groups: dict[object, list[tuple[str, list[str]]]] = {}
    for kind, ids in addresses.templates((page['page'], page['url']) for page in pages).items():
        first = by_id[ids[0]]
        found = signature(run, first)
        key = (urlsplit(first['url']).netloc, found) if found else kind
        groups.setdefault(key, []).append((kind, ids))
    out = []
    for kinds in groups.values():
        ids = {page for _, members in kinds for page in members}
        more = len(kinds) - 1
        name = kinds[0][0] + (f" (+{more} kind{'s' if more != 1 else ''})" if more else '')
        out.append({'template': name, 'pages': [page for page in pages if page['page'] in ids], 'kinds': dict(kinds)})
    return out


def kind_firsts(found: dict) -> list[dict]:
    """The page record that stands for each kind of address in a template: anatomy and timeline are
    built per kind, so a kind merged into a layout keeps its own."""
    by_id = {page['page']: page for page in found['pages']}
    return [by_id[ids[0]] for ids in found['kinds'].values()]


def signature(run: Path, page: dict) -> frozenset | None:
    """The container paths of a page's rendered body and what its content region holds, or None where the
    containers are too few to tell layouts apart."""
    rendered = run / 'capture' / page['page'] / 'rendered.html'
    if addresses.moved(page) or not rendered.is_file():
        return None
    stat = rendered.stat()
    return structure(rendered, stat.st_mtime_ns, stat.st_size)


@lru_cache(maxsize=None)  # analyze groups the pages several times over
def structure(rendered: Path, changed: int, size: int) -> frozenset | None:
    """A rendered page's signature; `changed` and `size` make a rewritten file a new one."""
    document = dom.parse(rendered.read_text(errors='replace'))
    body = next((node for node in document.elements() if node.tag == 'body'), document)
    main = next((node for node in body.elements() if node.tag == 'main'), None)
    root, depth = (main, BELOW_MAIN) if main is not None else (body, BELOW_BODY)
    paths, named = set(), 0
    stack = [(child, ()) for child in containers(root)]
    while stack:
        node, above = stack.pop()
        step = name_of(node)
        path = (*above, step)
        if path not in paths:
            paths.add(path)
            named += step != 'div'
        if len(path) < depth and node.tag not in CHROME:
            stack += [(child, path) for child in containers(node)]
    if named < TELLING:
        return None
    around = {('around', node.tag) for node in body.elements() if node.tag in CHROME} if main is not None else set()
    region, aside = (main, set()) if main is not None else content_region(body)
    return frozenset(paths | around | {('holds', trait) for trait in holds(region, aside)})


def content_region(body: dom.Node) -> tuple[dom.Node, set[int]]:
    """Where a page with no <main> keeps its content, and the id() of the blocks set aside on the way.
    From the body down: empty blocks and, where others remain, navigation-like ones are set aside; the
    walk goes on while one wrapper is left."""
    node, aside = body, set()
    while True:
        children = [child for child in node.children if isinstance(child, dom.Node) and child.tag not in UNREAD
                    and any(isinstance(part, dom.Node) or part.strip() for part in child.children)]
        kept = [child for child in children if not navigation(child)]
        if kept:
            aside |= {id(child) for child in children if child not in kept}
            children = kept
        if len(children) != 1 or children[0] not in containers(node):
            return node, aside
        node = children[0]


def navigation(node: dom.Node) -> bool:
    """A sidebar, top bar or menu: by its role or its class and id names, as a block of links, or as the
    block that holds the search box and no other field."""
    names = [*node.attrs.get('class', '').split(), node.attrs.get('id', '')]
    if node.attrs.get('role') in NAV_ROLES or any(NAV_NAME.search(name) for name in names):
        return True
    inside = [node, *node.elements()]
    tags = [found.tag for found in inside]
    if HEADINGS.intersection(tags) or 'table' in tags:
        return False
    fields = [found for found in inside if found.tag in FIELDS]
    if fields:
        return all('search' in ' '.join(found.attrs.get(key, '') for key in
                                        ('type', 'name', 'placeholder', 'aria-label')).lower() for found in fields)
    return tags.count('a') >= LINK_LIST and not {'p', 'img'}.intersection(tags)


def holds(region: dom.Node, aside: set[int]) -> set[str]:
    """What a content region holds, in coarse buckets: no field, 1-2 or 3 and more; no article, one or
    several; and, where they are at least half of the region's elements, a table or the set of repeated
    cards with the most members. Pages move between buckets as these counts do (2 fields to 3, 1 article
    to 2, 2 cards to 3); more text, sections or cards beyond that changes nothing."""
    fields = articles = total = 0
    repeated: list[tuple[int, int, str]] = []  # (members, elements the set holds, its name)
    stack = [region]
    while stack:
        node = stack.pop()
        children = [child for child in node.children
                    if isinstance(child, dom.Node) and child.tag not in UNREAD and id(child) not in aside]
        stack += children
        total += len(children)
        fields += node.tag in FIELDS and node.attrs.get('type', '').lower() not in BUTTONS
        articles += node.tag == 'article'
        alike: dict[str, list[int]] = {}
        for child in children:
            if child.tag in ('div', 'article', 'li') or '-' in child.tag:
                inside = [found.tag for found in child.elements()]
                if CARD_PARTS.intersection(inside):
                    alike.setdefault(name_of(child), []).append(len(inside))
        repeated += [(len(sizes), sum(sizes) + len(sizes), name) for name, sizes in alike.items()
                     if len(sizes) >= ALIKE and 2 * len(sizes) > len(children)]
    found = set()
    if fields:
        found.add('form' if fields >= FORM_FIELDS else 'few fields')
    if articles:
        found.add('one article' if articles == 1 else 'articles')
    dominant = [group for group in repeated if 2 * group[1] >= total]
    if dominant:
        found.add(f'repeated {max(dominant)[2]}')
    if any(2 * (1 + sum(1 for _ in table.elements())) >= total for table in tables(region)):
        found.add('table')
    return found


def tables(node: dom.Node):
    """The tables a region holds directly or in plain wrappers; one inside a section or an article is content."""
    for child in node.children:
        if isinstance(child, dom.Node) and child.tag == 'table':
            yield child
        elif isinstance(child, dom.Node) and (child.tag == 'div' or '-' in child.tag):
            yield from tables(child)


def containers(node: dom.Node) -> list[dom.Node]:
    """The children that lay a page out. Sections, articles and text elements are its content."""
    return [child for child in node.children
            if isinstance(child, dom.Node) and (child.tag == 'div' or child.tag in LANDMARKS or '-' in child.tag)]


def name_of(node: dom.Node) -> str:
    """A component or landmark by its tag; a div by its first class, unless that looks generated."""
    classes = node.attrs.get('class', '').split()
    if node.tag != 'div' or not classes or any(c.isdigit() for c in classes[0]):
        return node.tag
    return f'div.{classes[0]}'
