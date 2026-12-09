"""Evidence: numbered facts per question, written as JSON (for the agent and the tests) and Markdown.

Ids run E1, E2, ... across the questions in the report's order, so the report cites one sequence.
What repeats across the pages of one template (one layout) is one item: the reading most pages share, how many
pages it was read on, and the pages that read differently.
Every value here has passed redaction; nothing in it may name a secret.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

from .markdown import cell

QUESTIONS = (  # what the owner asks of a site, in the report's order; one with no analyzer has no items
    ('stack-and-hosting', 'Stack and hosting'), ('flows', 'Flows'), ('authentication', 'Authentication'),
    ('rendering', 'Rendering'), ('api', 'API'), ('routing', 'Routing'), ('data-flow', 'Data flow'),
    ('caching', 'Caching'), ('security-headers', 'Security headers'), ('seo', 'SEO'),
    ('internationalization', 'Internationalization'), ('design-system', 'Design system'),
    ('accessibility', 'Accessibility'),
)


DIFFERENCES_SHOWN, DIFFERENCE_WIDTH = 3, 60  # in a Markdown cell; the JSON holds every difference


class Evidence:
    def __init__(self):
        self.items: dict[str, list[dict]] = {key: [] for key, _ in QUESTIONS}
        self.states: dict[str, object] = {}

    def add(self, question: str, **item) -> None:
        self.items[question].append(item)

    def state(self, key: str, factory):
        """What an analyzer that adds up across pages keeps between them."""
        if key not in self.states:
            self.states[key] = factory()
        return self.states[key]

    def replace(self, question: str, kinds: set[str], items: list[dict]) -> None:
        """An analyzer's items of these kinds, rebuilt; they lead the question's other items."""
        self.items[question] = items + [item for item in self.items[question] if item['kind'] not in kinds]

    def merge(self, templates: dict[str, list[str]]) -> None:
        """Fold each page's items into their template's. Run-level analyzers read items page by page,
        so this comes after them."""
        template_of = {page: name for name, pages in templates.items() for page in pages}
        for question, items in self.items.items():
            self.items[question] = merged(items, template_of, templates)

    def numbered(self) -> dict[str, list[dict]]:
        count, out = 0, {}
        for key, _ in QUESTIONS:
            if self.items[key]:
                out[key] = []
                for item in self.items[key]:
                    count += 1
                    out[key].append({'id': f'E{count}', **item})
        return out

    def write(self, json_path: Path, markdown_path: Path, run: dict) -> dict[str, list[dict]]:
        questions = self.numbered()
        json_path.write_text(json.dumps({'version': 1, 'run': run, 'questions': questions}, indent=2,
                                        ensure_ascii=False) + '\n')
        markdown_path.parent.mkdir(parents=True, exist_ok=True)
        markdown_path.write_text(markdown(questions, run))
        return questions


def merged(items: list[dict], template_of: dict[str, str], templates: dict[str, list[str]]) -> list[dict]:
    """The items with those of one template's pages that answer the same question made one, where
    the first of them stood."""
    groups: dict[object, list[dict]] = {}
    seen: Counter = Counter()
    for position, item in enumerate(items):
        template = template_of.get(item.get('page'))
        if template is None:
            groups[position] = [item]
            continue
        found = item.get('flags') or {}
        # one origin files a frame item per attribute set: like pairs with like, whatever their order
        attributes = repr((found.get('sandbox'), found.get('allow'))) if item['kind'] == 'iframe' else None
        what = (item['kind'], item['name'], (item.get('source') or {}).get('load'), found.get('host'), attributes)
        seen[item['page'], what] += 1  # a page may file one name twice: the second pairs with the second
        groups.setdefault((template, what, seen[item['page'], what]), []).append(item)
    out = []
    for key, members in groups.items():
        if len(members) == 1:
            out += members
            continue
        readings = Counter(reading(item) for item in members)
        usual = next(item for item in members if reading(item) == readings.most_common(1)[0][0])
        one = {**usual, 'template': key[0], 'pages': len(members)}
        if len(members) < len(templates[key[0]]):
            one['on'] = [item['page'] for item in members]
        differs = [difference(item, usual) for item in members if reading(item) != reading(usual)]
        if differs:
            one['differs'] = differs
        out.append(one)
    return out


def reading(item: dict) -> str:
    return json.dumps([item.get('present', True), item.get('value'), item.get('flags') or {}], sort_keys=True, default=str)


def difference(item: dict, usual: dict) -> dict:
    """How one page reads against its template's usual reading: its value, and only the flags that differ."""
    own, common = item.get('flags') or {}, usual.get('flags') or {}
    changed = {key: own.get(key) for key in {**common, **own} if own.get(key) != common.get(key)}
    return {'page': item['page'], 'present': item.get('present', True), 'value': item.get('value'),
            **({'flags': changed} if changed else {}), 'source': item.get('source')}


def markdown(questions: dict[str, list[dict]], run: dict) -> str:
    shared = any(len(t['pages']) > 1 for t in run.get('templates', []))
    pages = 'listed by template below' if shared else '; '.join(f"{p['page']} {p['url']}" for p in run['pages'])
    lines = [f"# Evidence: {run['host']}", '',
             f"Run {run['run']}, started {run['started']}. Pages: {pages}. Values that could be secrets show as "
             '`<redacted>`; bodies only by their shape.', '']
    if shared:
        lines += template_table(run)
    moved = [f"{p['page']} asked {p['url']}, ended on {p['final_url']}" for p in run['pages'] if p.get('redirected')]
    if moved:
        lines += [f"Ended on another address than asked: {'; '.join(moved)}.", '']
    warm = [f"{p['page']} after {earlier(p['warm_after'])}" for p in run['pages'] if p.get('warm_after')]
    if warm:
        lines += ['Loaded with a warm cache (the run\'s browser had already loaded pages of the same site, so these '
                  f"first loads are not a first visit's): {'; '.join(warm)}.", '']
    titles = dict(QUESTIONS)
    for key, items in questions.items():
        lines += [f'## {titles[key]}', '', '| Id | Page | Kind | Name | Value | Flags | Where |',
                  '|---|---|---|---|---|---|---|']
        for item in items:
            lines.append('| ' + ' | '.join(cell(x) for x in (
                item['id'], page_cell(item), item['kind'], item['name'], value_cell(item), flags(item.get('flags')),
                where(item.get('source')))) + ' |')
        lines.append('')
    return '\n'.join(lines)


def earlier(pages: list[str]) -> str:
    """A crawl's later pages follow dozens: the first is named, evidence.json lists them all."""
    return pages[0] + (f' and {len(pages) - 1} more' if len(pages) > 1 else '')


def template_table(run: dict) -> list[str]:
    addresses = {page['page']: page['url'] for page in run['pages']}
    lines = ["A row of a template stands for its pages: ×n counts the pages it was read on, and `differs on` names "
             'those that read otherwise (all of them in evidence.json).', '',
             '| Template | Kinds of address (pages) | Pages | First address |', '|---|---|---|---|']
    lines += [f"| {cell(t['template'])} | {cell(kinds(t))} | {' '.join(t['pages'])} | {cell(addresses[t['pages'][0]])} |"
              for t in run['templates']]
    return lines + ['']


def kinds(template: dict) -> str:
    return '; '.join(f"{kind} ({' '.join(pages)})" for kind, pages in template['kinds'].items())


def page_cell(item: dict) -> str:
    return f"{item['template']} ×{item['pages']}" if 'template' in item else item.get('page', '')


def value_cell(item: dict) -> str:
    shown = str(item.get('value') if item.get('value') is not None else '') if item.get('present', True) else '(absent)'
    differs = item.get('differs')
    if not differs:
        return shown
    named = [f"{d['page']}: {short(other_reading(d, item))}" for d in differs[:DIFFERENCES_SHOWN]]
    if len(differs) > DIFFERENCES_SHOWN:
        named.append(f"{len(differs) - DIFFERENCES_SHOWN} more")
    return f"{shown} (differs on {'; '.join(named)})"


def other_reading(difference: dict, item: dict) -> str:
    if not difference['present']:
        return '(absent)'
    if difference['value'] != item.get('value'):
        return str(difference['value'])
    return flags(difference.get('flags')) or 'other flags'


def short(text: str) -> str:
    return text if len(text) <= DIFFERENCE_WIDTH else text[:DIFFERENCE_WIDTH - 1] + '…'


def flags(found: dict | None) -> str:
    if not found:
        return ''
    words = []
    for key, value in found.items():
        if value is True:
            words.append(key)
        elif isinstance(value, list):
            words.append(f"{key}=[{'; '.join(map(str, value))}]")
        elif value is not None and value is not False:  # a count of 0 is a finding too
            words.append(f'{key}={value}')
    return ', '.join(words)


def where(source: dict | None) -> str:
    """Where an item was seen, short enough for a table cell: a long query shows as `?…`."""
    if not source:
        return ''
    if 'request' in source:
        method, _, address = source['request'].partition(' ')
        if len(address) > 80 and '?' in address:
            address = address.split('?', 1)[0] + '?…'
        return f"{source['load']} load, {method} {address}"
    return f"{source['load']} load, {source.get('file', '')}"
