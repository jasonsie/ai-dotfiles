"""Evidence: numbered facts per question, written as JSON (for the agent and the tests) and Markdown.

Ids run E1, E2, ... across the questions in the report's order, so the report cites one sequence.
Every value here has passed redaction; nothing in it may name a secret.
"""
from __future__ import annotations

import json
from pathlib import Path

QUESTIONS = (  # the report's order (R2, R7); a question with no analyzer yet has no items
    ('stack-and-hosting', 'Stack and hosting'), ('flows', 'Flows'), ('authentication', 'Authentication'),
    ('rendering', 'Rendering'), ('api', 'API'), ('routing', 'Routing'), ('data-flow', 'Data flow'),
    ('caching', 'Caching'), ('security-headers', 'Security headers'), ('seo', 'SEO'),
    ('internationalization', 'Internationalization'), ('design-system', 'Design system'),
    ('accessibility', 'Accessibility'),
)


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


def markdown(questions: dict[str, list[dict]], run: dict) -> str:
    pages = '; '.join(f"{p['page']} {p['url']}" for p in run['pages'])
    lines = [f"# Evidence: {run['host']}", '',
             f"Run {run['run']}, started {run['started']}. Pages: {pages}. Values that could be secrets show as "
             '`<redacted>`; bodies only by their shape.', '']
    titles = dict(QUESTIONS)
    for key, items in questions.items():
        lines += [f'## {titles[key]}', '', '| Id | Page | Kind | Name | Value | Flags | Where |',
                  '|---|---|---|---|---|---|---|']
        for item in items:
            value = item.get('value') if item.get('present', True) else '(absent)'
            lines.append('| ' + ' | '.join(cell(x) for x in (
                item['id'], item.get('page', ''), item['kind'], item['name'], value, flags(item.get('flags')),
                where(item.get('source')))) + ' |')
        lines.append('')
    return '\n'.join(lines)


def cell(value) -> str:
    text = '' if value is None else str(value)
    return text.replace('|', '\\|').replace('\n', ' ')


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
