"""SEO: what a crawler can read from each page, and from the public discovery files.

Each page's tags are read twice: from the HTML the server sent (the JavaScript-off view, the main
document's body in the first load's HAR) and from the rendered page. Every tag says whether the
server's HTML held it too (`js_off`: same, different, missing, only). Evidence holds tag text, never
a body: addresses go through redaction, structured data shows its types only. robots.txt and
sitemap.xml come from the capture's discovery folder (analyze_run).
"""
from __future__ import annotations

from html.parser import HTMLParser
import json

from .. import redact
from .rendering import text_share, visible_text
from .security_headers import header_map, main_document, source

QUESTION = 'seo'
TEXT_LIMIT = 200  # characters of a title, description or heading kept in the evidence


def analyze(page: dict, capture: dict, evidence) -> None:
    entries = (capture.get('har') or {}).get('log', {}).get('entries', [])
    document = main_document(entries, page)
    server_html = (document or {}).get('response', {}).get('content', {}).get('text') or ''
    server, rendered = Tags.read(server_html), Tags.read(capture.get('rendered') or '')
    where = {'load': 'first', 'file': 'server HTML (HAR) and rendered.html'}
    add = lambda kind, name, present=True, **item: evidence.add(  # noqa: E731
        QUESTION, kind=kind, page=page['page'], name=name, present=present, **item)
    for name, shown in (('title', text), ('description', text), ('canonical', address), ('robots', text)):
        value, before = shown(rendered.single[name]), shown(server.single[name])
        found = rendered.single[name] is not None or server.single[name] is not None
        if not found and name == 'robots':
            continue  # no robots meta tag is the default, not a finding
        add('tag', name, found, value=value or before,
            flags=compare(before, value, {'length': len(value or before or '')} if name in ('title', 'description') else {}),
            source=where)
    heading_texts, server_texts = [text(h) for h in rendered.h1], [text(h) for h in server.h1]
    add('tag', 'h1', bool(rendered.h1 or server.h1), value='; '.join((heading_texts or server_texts)[:3]) or None,
        flags=compare_lists(server_texts, heading_texts, {'count': len(heading_texts)}), source=where)
    add('tag', 'open-graph', bool(rendered.open_graph or server.open_graph),
        value=', '.join(sorted(rendered.open_graph or server.open_graph)) or None,
        flags=compare_lists(sorted(server.open_graph), sorted(rendered.open_graph), {
            **({'image': address(rendered.open_graph['og:image'])} if rendered.open_graph.get('og:image') else {})}),
        source=where)
    card, server_card = rendered.twitter.get('twitter:card'), server.twitter.get('twitter:card')
    add('tag', 'twitter-card', bool(rendered.twitter or server.twitter), value=text(card or server_card),
        flags=compare(text(server_card), text(card), {'properties': sorted(rendered.twitter or server.twitter)}),
        source=where)
    types, server_types = rendered.types(), server.types()
    add('tag', 'structured-data', bool(types or server_types), value=', '.join(types or server_types) or None,
        flags=compare_lists(server_types, types, {'blocks': len(rendered.structured)}), source=where)
    if rendered.hreflang or server.hreflang:  # i18n (#155) reads these; here, only as a signal to search engines
        add('tag', 'hreflang', value=', '.join(rendered.hreflang or server.hreflang),
            flags=compare_lists(server.hreflang, rendered.hreflang, {}), source=where)
    server_text, rendered_text = visible_text(server_html), visible_text(capture.get('rendered') or '')
    add('content', 'server-html-text', value=f'a crawler without JavaScript reads {len(server_text)} of '
        f'{len(rendered_text)} characters of the rendered text', source=where,
        flags={'server_chars': len(server_text), 'rendered_chars': len(rendered_text),
               'ratio': text_share(server_text, rendered_text)})
    if document is not None:
        for value in header_map(document['response'].get('headers', [])).get('x-robots-tag', []):
            add('header', 'x-robots-tag', value=redact.text(value), source=source(document))


def compare(server, rendered, flags: dict) -> dict:
    """How one tag's value in the server's HTML stands against the rendered page's."""
    if rendered is None and server is None:
        return flags
    if rendered is None:
        return {**flags, 'js_off': 'only'}
    if server is None:
        return {**flags, 'js_off': 'missing'}
    if server == rendered:
        return {**flags, 'js_off': 'same'}
    return {**flags, 'js_off': 'different', 'js_off_value': server}


def compare_lists(server: list, rendered: list, flags: dict) -> dict:
    """The same for a tag that comes in several: what only one of the views holds."""
    if not server and not rendered:
        return flags
    if not server:
        return {**flags, 'js_off': 'missing'}
    if not rendered:
        return {**flags, 'js_off': 'only'}
    extra, absent = [v for v in rendered if v not in server], [v for v in server if v not in rendered]
    if not extra and not absent:
        return {**flags, 'js_off': 'same'}
    return {**flags, 'js_off': 'different', **({'only_rendered': extra} if extra else {}),
            **({'only_js_off': absent} if absent else {})}


def address(value: str | None) -> str | None:
    return None if value is None else redact.url(' '.join(value.split()))


def text(value: str | None) -> str | None:
    if value is None:
        return None
    value = ' '.join(value.split())
    return redact.text(value if len(value) <= TEXT_LIMIT else value[:TEXT_LIMIT] + '…')


class Tags(HTMLParser):
    """The SEO tags of one HTML document."""

    def __init__(self):
        super().__init__()
        self.single: dict[str, str | None] = {'title': None, 'description': None, 'canonical': None, 'robots': None}
        self.h1: list[str] = []
        self.open_graph: dict[str, str] = {}
        self.twitter: dict[str, str] = {}
        self.hreflang: list[str] = []
        self.structured: list[str] = []
        self._into: str | None = None  # the element whose text is being collected
        self._buffer: list[str] = []

    @classmethod
    def read(cls, html: str) -> 'Tags':
        tags = cls()
        tags.feed(html)
        tags.close()
        return tags

    def types(self) -> list[str]:
        """The schema.org types the JSON-LD blocks declare, nested ones too; never a value."""
        found: set[str] = set()

        def walk(node):
            if isinstance(node, list):
                for child in node:
                    walk(child)
            elif isinstance(node, dict):
                kind = node.get('@type')
                found.update(k for k in ([kind] if isinstance(kind, str) else kind if isinstance(kind, list) else [])
                             if isinstance(k, str))
                for child in node.values():
                    walk(child)

        for block in self.structured:
            try:
                walk(json.loads(block))
            except ValueError:
                found.add('(invalid JSON-LD)')
        return sorted(found)

    def handle_starttag(self, tag, attrs):
        found = {k: v or '' for k, v in attrs}
        if tag in ('title', 'h1') or (tag == 'script' and 'ld+json' in found.get('type', '').lower()):
            self._into, self._buffer = tag, []
        elif tag == 'meta':
            name = (found.get('name') or found.get('property') or '').lower()
            content = found.get('content', '')
            if name == 'description' and self.single['description'] is None:
                self.single['description'] = content
            elif name == 'robots' and self.single['robots'] is None:
                self.single['robots'] = content
            elif name.startswith('og:'):
                self.open_graph.setdefault(name, content)
            elif name.startswith('twitter:'):
                self.twitter.setdefault(name, content)
        elif tag == 'link':
            relation = found.get('rel', '').lower().split()
            if 'canonical' in relation and self.single['canonical'] is None:
                self.single['canonical'] = found.get('href', '')
            elif 'alternate' in relation and found.get('hreflang'):
                self.hreflang.append(found['hreflang'])

    def handle_data(self, data):
        if self._into:
            self._buffer.append(data)

    def handle_endtag(self, tag):
        if tag != self._into:
            return
        content = ''.join(self._buffer)
        if tag == 'title' and self.single['title'] is None:
            self.single['title'] = ' '.join(content.split())
        elif tag == 'h1':
            self.h1.append(' '.join(content.split()))
        elif tag == 'script':
            self.structured.append(content)
        self._into = None
