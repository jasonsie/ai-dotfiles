"""Accessibility: agent-browser's axe audit of each page, and the structure of its rendered HTML.

From the audit: each violated rule with its impact and the number of elements it flags, and the
checks axe could not decide. The elements' HTML stays in the private folder: on a signed-in page it
can hold the person's own data. From the rendered page: landmarks, the heading outline, images
without alternative text, the page language and ARIA roles.
"""
from __future__ import annotations

from html.parser import HTMLParser
import json
from pathlib import Path

from .. import keyboard, run_graphs

QUESTION = 'accessibility'
LANDMARKS = ('header', 'nav', 'main', 'aside', 'footer')
ROLE_LANDMARKS = {'banner': 'header', 'navigation': 'nav', 'main': 'main', 'complementary': 'aside',
                  'contentinfo': 'footer'}


def analyze(page: dict, capture: dict, evidence) -> None:
    add = lambda kind, name, **item: evidence.add(QUESTION, kind=kind, page=page['page'], name=name,  # noqa: E731
                                                  present=True, **item)
    audit = capture.get('a11y') or {}
    where = {'load': 'first', 'file': 'a11y.json'}
    if audit:
        counts = audit.get('counts') or {}
        add('audit', 'axe', value=f"{counts.get('violations', 0)} rules violated, {counts.get('passes', 0)} passed, "
            f"{counts.get('incomplete', 0)} undecided (axe {audit.get('axeVersion', '?')})", flags=counts, source=where)
        for kind, rules in (('violation', audit.get('violations') or []), ('incomplete', audit.get('incomplete') or [])):
            for rule in rules:
                add(kind, rule.get('id', '?'), value=rule.get('help', ''),
                    flags={'impact': rule.get('impact'), 'nodes': rule.get('nodeCount', len(rule.get('nodes') or []))},
                    source=where)
    for item in keyboard.items(capture.get('keyboard') or {}):
        evidence.add(QUESTION, page=page['page'], **item)
    if capture.get('rendered'):
        found = Structure()
        found.feed(capture['rendered'])
        where = {'load': 'first', 'file': 'rendered.html'}
        add('structure', 'landmarks', value=', '.join(f'{k} {v}' for k, v in found.landmarks.items()) or 'none',
            flags=dict(found.landmarks), source=where)
        add('structure', 'headings', value=outline(found.headings) or 'no headings',
            flags={'h1': sum(1 for level, _ in found.headings if level == 1), 'count': len(found.headings)},
            source=where)
        add('structure', 'images-without-alt', value=f'{found.no_alt} of {found.images} images',
            flags={'count': found.no_alt, 'images': found.images}, source=where)
        add('structure', 'language', value=found.language or '(no lang attribute)', source=where)
        add('structure', 'aria', value=f"{found.aria} aria-* attributes; roles: {', '.join(found.roles) or 'none'}",
            flags={'attributes': found.aria, 'roles': found.roles}, source=where)


def analyze_run(run: Path, evidence) -> None:
    """The captured pages' violated rules by impact, and apart from them those axe could not decide."""
    rules: dict[str, dict] = {}
    undecided: dict[str, dict] = {}
    audited = False
    for path in sorted((run / 'capture').glob('p*/a11y.json')):
        try:
            audit = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        audited = audited or bool(audit)
        for table, outcome in ((rules, 'violations'), (undecided, 'incomplete')):
            for found in audit.get(outcome) or []:
                rule = table.setdefault(found.get('id', '?'), {'impact': found.get('impact'), 'nodes': 0})
                rule['nodes'] = max(rule['nodes'], found.get('nodeCount', len(found.get('nodes') or [])))
    if not audited:
        return
    markdown, data = run_graphs.impact_chart(rules, undecided)
    written = run_graphs.write(run, 'accessibility', data, markdown)
    counted = '; '.join(
        f"{label}: " + ', '.join(f"{row['impact']} {len(row[key])}" for row in data['impacts']
                                 if row[key] or row['impact'] in run_graphs.IMPACTS)
        for label, key in (('violated', 'rules'), ('undecided', 'undecided')))
    evidence.add(QUESTION, kind='by-impact', page='', name='findings by impact', present=True,
                 value=f'{counted}; {written}', source={'load': 'first', 'file': written})


def outline(headings: list[tuple[int, str]]) -> str:
    parts, previous = [], 0
    for level, text in headings[:30]:
        skip = ' (skips a level)' if previous and level > previous + 1 else ''
        parts.append(f'h{level} {text[:40]}{skip}')
        previous = level
    return ' > '.join(parts)


class Structure(HTMLParser):
    def __init__(self):
        super().__init__()
        self.landmarks: dict[str, int] = {}
        self.headings: list[tuple[int, str]] = []
        self.images = self.no_alt = self.aria = 0
        self.roles: list[str] = []
        self.language = ''
        self.heading = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == 'html':
            self.language = attributes.get('lang') or ''
        role = attributes.get('role')
        landmark = tag if tag in LANDMARKS else ROLE_LANDMARKS.get(role or '')
        if landmark:
            self.landmarks[landmark] = self.landmarks.get(landmark, 0) + 1
        if role and role not in ROLE_LANDMARKS and role not in self.roles:
            self.roles.append(role)
        self.aria += sum(1 for name in attributes if name.startswith('aria-'))
        if tag == 'img':
            self.images += 1
            self.no_alt += 'alt' not in attributes
        if len(tag) == 2 and tag[0] == 'h' and tag[1] in '123456':
            self.heading = [int(tag[1]), '']

    def handle_data(self, data):
        if self.heading is not None:
            self.heading[1] += data

    def handle_endtag(self, tag):
        if self.heading is not None and tag == f'h{self.heading[0]}':
            self.headings.append((self.heading[0], ' '.join(self.heading[1].split())))
            self.heading = None
