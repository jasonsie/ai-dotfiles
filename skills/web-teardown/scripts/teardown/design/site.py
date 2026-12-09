"""What the design draft reads of a run: each captured page's trees, traffic and recorder log, and
the numbered evidence it cites.

A row of the draft cites evidence ids and anchors: a page id with a file and line, or with a
request. UI text is quoted only on a run that did not sign in.
"""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit

from .. import dom, hars, layouts, redact, regions
from ..files import read_json
from ..questions import api
from ..questions.code import scripts as script_entries
from ..questions.security_headers import main_document, unloaded_view
from ..questions.stack import site as registrable

LABEL = 40  # characters of a quoted name
ANCHORS, IDS = 5, 8  # citations kept per row


class Page:
    def __init__(self, run: Path, record: dict, template: str):
        self.id, self.record, self.template = record['page'], record, template
        folder = run / 'capture' / self.id
        self.url = record.get('final_url') or record['url']
        self.host = urlsplit(self.url).hostname or ''
        self.missing: list[str] = []
        self.entries = hars.page_entries(folder) or []
        if not self.entries:
            self.missing.append('recorded traffic')
        rendered = read_text(folder / 'rendered.html')
        if rendered is None:
            self.missing.append('rendered page')
        self.rendered = dom.parse(rendered or '')
        document = main_document(self.entries, record)
        self.server = dom.parse((document or {}).get('response', {}).get('content', {}).get('text') or '')
        self.has_server = document is not None
        self.unseen = unloaded_view(self.entries, record)  # then its document is of another view than the rendered page
        self.log = read_json(folder / 'page-log.json') or {}
        if not self.log:
            self.missing.append('page recorder log (live channels, storage shapes)')
        self.react_tree = read_text(folder / 'react-tree.txt')

    def first_party(self, address: str) -> bool:
        return registrable(urlsplit(address).hostname or '') == registrable(self.host)

    def anchor(self, node: dom.Node | None = None, file: str = 'rendered.html') -> str:
        return f'{self.id} {file}' + (f':{node.line}' if node is not None and node.line else '')

    def request(self, entry: dict) -> str:
        parts = urlsplit(short_address(entry['request']['url']))  # ids and tokens in a path show by their place
        return f"{self.id} {entry['request']['method']} {parts.scheme}://{parts.netloc}{api.template(parts.path)}"


class Site:
    def __init__(self, run: Path, questions: dict[str, list[dict]], notes: dict):
        self.run, self.notes, self.questions = run, notes, questions
        self.quote = not (notes.get('sign_in') or notes.get('signed_in'))
        records = read_json(run / 'capture/pages.json') or []
        grouped = layouts.grouped(run, records)
        self.templates = [(found['template'], found['pages']) for found in grouped]
        self.kinds = {found['template']: list(found['kinds']) for found in grouped}
        self.kind_pages = {found['template']: found['kinds'] for found in grouped}
        template_of = {page['page']: name for name, members in self.templates for page in members}
        self.pages = [Page(run, record, template_of[record['page']]) for record in records]
        self.by_id = {page.id: page for page in self.pages}
        self._scripts: list[tuple[Page, str, str]] | None = None

    def items(self, question: str, *kinds: str) -> list[dict]:
        return [item for item in self.questions.get(question, []) if not kinds or item['kind'] in kinds]

    def pages_of(self, item: dict) -> list[str]:
        """The pages an evidence item was read on; a template's merged item stands for its pages."""
        if 'on' in item:
            return list(item['on'])
        if 'template' in item:
            return [page.id for page in self.pages if page.template == item['template']]
        return [item['page']] if item.get('page') else []

    def cite(self, question: str, kind: str, name: str | None = None, page: str | None = None) -> list[str]:
        return [item['id'] for item in self.items(question, kind)
                if (name is None or item['name'] == name) and (page is None or page in self.pages_of(item))]

    def words(self, text: str | None, limit: int = LABEL) -> str | None:
        """On-screen words safe to quote, cut short; None on a signed-in run."""
        if not self.quote or not text:
            return None
        found = ' '.join(regions.public_words(text).split())
        return found if len(found) <= limit else found[:limit - 1] + '…'

    def scripts(self) -> list[tuple[Page, str, str]]:
        """Each first-party script once, with the page whose load first had it: (page, address, text)."""
        if self._scripts is None:
            seen: dict[str, tuple[Page, str, str]] = {}
            for page in self.pages:
                for entry in script_entries(page.entries):
                    address = entry['request']['url']
                    text = entry['response'].get('content', {}).get('text')
                    if text and page.first_party(address) and address not in seen:
                        seen[address] = (page, address, text)
            self._scripts = list(seen.values())
        return self._scripts

    def find_in_scripts(self, pattern) -> str | None:
        """An anchor for the first first-party script that matches: page, file and line."""
        for page, address, text in self.scripts():
            found = pattern.search(text)
            if found:
                return f"{page.id} {short_address(address)}:{text.count(chr(10), 0, found.start()) + 1}"
        return None


def short_address(address: str) -> str:
    """An address without its query, so a row stays short and holds no parameter value."""
    return redact.url(address).split('?', 1)[0].split('#', 1)[0]


def walk(page_dom: dom.Node) -> Iterator[dom.Node]:
    """The elements on screen: nothing inside scripts, styles or templates."""
    for node in page_dom.elements():
        if node.tag in ('script', 'style', 'template', 'noscript') or any(node.within(tag) for tag in ('template', 'svg')):
            continue
        yield node


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(errors='replace')
    except OSError:
        return None
