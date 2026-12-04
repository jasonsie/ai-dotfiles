"""A small element tree of an HTML document, each element with the line it starts on."""
from __future__ import annotations

from collections.abc import Iterator
from html.parser import HTMLParser

VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}
UNSEEN = {'script', 'style', 'noscript', 'template', 'head', 'title'}  # their text is not on screen


class Node:
    def __init__(self, tag: str, attrs: dict, line: int = 0, parent: 'Node | None' = None):
        self.tag, self.attrs, self.line, self.parent = tag, attrs, line, parent
        self.children: list['Node | str'] = []

    def elements(self) -> Iterator['Node']:
        """Every element below this one, in document order (iterative: pages nest deeply)."""
        stack = [child for child in reversed(self.children) if isinstance(child, Node)]
        while stack:
            node = stack.pop()
            yield node
            stack += [child for child in reversed(node.children) if isinstance(child, Node)]

    def raw(self) -> str:
        return ''.join(child for child in self.children if isinstance(child, str))

    def within(self, tag: str) -> bool:
        node = self.parent
        while node is not None:
            if node.tag == tag:
                return True
            node = node.parent
        return False


class Builder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node('#document', {})
        self.open = [self.root]

    def append(self, tag, attrs) -> Node:
        node = Node(tag, {name: value or '' for name, value in attrs}, self.getpos()[0], self.open[-1])
        self.open[-1].children.append(node)
        return node

    def handle_starttag(self, tag, attrs):
        node = self.append(tag, attrs)
        if tag not in VOID:
            self.open.append(node)

    def handle_startendtag(self, tag, attrs):
        self.append(tag, attrs)

    def handle_endtag(self, tag):
        for depth in range(len(self.open) - 1, 0, -1):
            if self.open[depth].tag == tag:
                del self.open[depth:]
                return

    def handle_data(self, data):
        self.open[-1].children.append(data)


def parse(html: str) -> Node:
    builder = Builder()
    builder.feed(html)
    builder.close()
    return builder.root


def texts(node: Node, skip: set[int] = frozenset()) -> Iterator[str]:
    """The on-screen text pieces under a node, in order, leaving out the elements whose id() is in `skip`."""
    stack: list[Node | str] = [node]
    while stack:
        found = stack.pop()
        if isinstance(found, str):
            words = ' '.join(found.split())
            if words:
                yield words
        elif found is node or (found.tag not in UNSEEN and id(found) not in skip):
            stack += reversed(found.children)
