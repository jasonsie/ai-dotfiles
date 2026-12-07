"""The server's HTML as `inspect code` may search it: the tags and text as written, without what carries
values rather than structure.

The contents of scripts, styles and text areas are left out (scripts and styles are searched on their
own, state and data blocks not at all). So is the value of every input, of a meta tag or attribute with
a secret-sounding name, of a nonce, and of an attribute that holds JSON or a long data value: that is
the page's state. Addresses in attributes are redacted as addresses are everywhere. Line numbers stay
the document's.
"""
from __future__ import annotations

import html
from html.parser import HTMLParser
import re
from urllib.parse import unquote

from . import code_window, redact

SECRET_NAME = re.compile(code_window.NAMES, re.I)
EMPTIED = ('script', 'style', 'textarea')
ADDRESSES = ('href', 'src', 'action', 'formaction', 'poster', 'data-src', 'data-href', 'data-url', 'content')
ADDRESS_SETS = ('srcset', 'imagesrcset', 'data-srcset')
DATA_VALUE = 500  # characters: a data- or srcdoc attribute longer than this holds state


def hidden(tag: str, name: str, value: str, secret_meta: bool) -> bool:
    if (tag == 'input' and name == 'value') or name == 'nonce' or (secret_meta and name == 'content'):
        return True
    if SECRET_NAME.search(name) and name != 'autocomplete':
        return True
    if (name.startswith('data-') or name == 'srcdoc') and len(value) > DATA_VALUE:
        return True
    return unquote(value).lstrip().startswith(('{', '[{', '["', '[['))


def redacted_address(value: str) -> str:
    """The address as written, unless it carries something redaction takes out."""
    if not value.startswith(('http:', 'https:', '/', './', '../', '?')):
        return value
    found = redact.url(value)
    authority = value.partition('//')[2].partition('/')[0]
    return found if redact.SECRET in found or '@' in authority else value


def shown(name: str, value: str) -> str:
    """An attribute's value with its addresses redacted."""
    if name in ADDRESS_SETS:
        return ', '.join(' '.join([redacted_address(words[0]), *words[1:]]) if (words := entry.split()) else entry
                         for entry in re.split(r',\s+', value))
    return redacted_address(value) if name in ADDRESSES else value


class Masked(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.pieces: list[str] = []
        self.lines = 1
        self.inside: str | None = None

    def put(self, text: str) -> None:
        """A construct, on the line the document has it."""
        gap = max(self.getpos()[0] - self.lines, 0)
        self.pieces.append('\n' * gap + text)
        self.lines += gap + text.count('\n')

    def start(self, tag: str, attrs: list) -> None:
        named = dict(attrs)
        secret_meta = tag == 'meta' and any(SECRET_NAME.search(named.get(key) or '') or 'nonce' in (named.get(key) or '')
                                            for key in ('name', 'property', 'itemprop', 'http-equiv', 'id'))
        masked = {name for name, value in attrs if value and hidden(tag, name, value, secret_meta)}
        if not masked and all(value is None or shown(name, value) == value for name, value in attrs):
            return self.put(self.get_starttag_text())
        escaped = lambda text: html.escape(text).replace(html.escape(redact.SECRET), redact.SECRET)  # noqa: E731
        written = [name if value is None else f'{name}="{redact.SECRET if name in masked else escaped(shown(name, value))}"'
                   for name, value in attrs]
        self.put(f"<{' '.join([tag, *written])}>")

    def handle_starttag(self, tag, attrs):
        self.start(tag, attrs)
        if tag in EMPTIED:
            self.inside = tag

    def handle_startendtag(self, tag, attrs):
        self.start(tag, attrs)

    def handle_endtag(self, tag):
        if self.inside in (None, tag):
            self.inside = None
            self.put(f'</{tag}>')

    def handle_data(self, data):
        if not self.inside:
            self.put(data)

    def handle_entityref(self, name):
        self.handle_data(f'&{name};')

    def handle_charref(self, name):
        self.handle_data(f'&#{name};')

    def handle_comment(self, data):
        if not self.inside:
            self.put(f'<!--{data}-->')

    def handle_decl(self, decl):
        self.put(f'<!{decl}>')


def masked(document: str) -> str:
    parser = Masked()
    parser.feed(document)
    parser.close()
    return ''.join(parser.pieces)
