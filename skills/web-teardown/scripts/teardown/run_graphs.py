"""Graphs of the whole run, beside the per-template artifacts: the route tree and the accessibility
findings by impact. Each is a Markdown file under anatomy/ in the report folder, with the same facts
as JSON under anatomy/ in the run's private folder.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

from . import runs
from .paths import private_folder
from .regions import public_words

KINDS_DRAWN, UNSEEN_DRAWN = 40, 10
IMPACTS = ('critical', 'serious', 'moderate', 'minor')


def write(run: Path, name: str, data: dict, markdown: list[str]) -> str:
    """The file's path as the evidence names it."""
    private = private_folder(run / 'anatomy')
    (private / f'{name}.json').write_text(json.dumps(data, indent=1, ensure_ascii=False) + '\n')
    public = Path(runs.notes(run)['report_dir']) / 'anatomy'
    public.mkdir(parents=True, exist_ok=True)
    (public / f'{name}.md').write_text('\n'.join(markdown) + '\n')
    return f'anatomy/{name}.md'


def mindmap_words(text: str) -> str:
    """A mindmap label: brackets, quotes and the like are Mermaid syntax there."""
    return ' '.join(re.sub(r'[()\[\]{}"`#;<>|]', ' ', public_words(text)).split())


def addresses_counted(count: int) -> str:
    return f"{count} address{'es' if count != 1 else ''}"


def route_tree(host: str, kinds: dict[str, int], unseen: list[str]) -> tuple[list[str], dict]:
    """The kinds of address by their first segment, the busiest section first, then routes the site
    declares that nothing seen matches."""
    sections: dict[str, list[tuple[str, int]]] = {}
    for kind, count in kinds.items():
        sections.setdefault(kind.partition('?')[0].split('/')[1], []).append((kind, count))
    ordered = sorted(sections.items(), key=lambda pair: (pair[0] != '', -sum(n for _, n in pair[1]), pair[0]))
    lines, drawn, number = ['```mermaid', 'mindmap', f'  root(({mindmap_words(host)}))'], 0, 0

    def node(depth: int, words: str) -> None:
        nonlocal number
        number += 1
        lines.append(f"{'  ' * depth}n{number}[{mindmap_words(words)}]")

    def leaf(depth: int, kind: str, count: int) -> None:
        one = count == 1 and '*' not in kind.partition('?')[0]
        node(depth, f"{'page' if one else 'pages'}: {kind}, {addresses_counted(count)}")

    for name, members in ordered:
        if drawn >= KINDS_DRAWN:
            break
        members = sorted(members, key=lambda pair: (-pair[1], pair[0]))[:KINDS_DRAWN - drawn]
        drawn += len(members)
        if len(sections[name]) == 1:
            leaf(2, *members[0])
            continue
        node(2, f'section: /{name}, {addresses_counted(sum(n for _, n in sections[name]))}')
        for kind, count in members:
            leaf(3, kind, count)
    for kind in unseen[:UNSEEN_DRAWN]:
        node(2, f'declared, not seen: {kind}')
    lines.append('```')
    notes = []
    if len(kinds) > drawn:
        notes.append(f'{len(kinds) - drawn} kinds with the fewest addresses are left out of the graph.')
    if len(unseen) > UNSEEN_DRAWN:
        notes.append(f'{len(unseen) - UNSEEN_DRAWN} more declared routes were not seen.')
    markdown = ['# Route tree', '', "The site's kinds of address by section, with how many addresses of each were seen.", '',
                *lines, '', *notes]
    return markdown, {'host': host, 'kinds': kinds, 'declared_not_seen': unseen}


def impact_chart(rules: dict[str, dict], undecided: dict[str, dict]) -> tuple[list[str], dict]:
    """The rules axe found violated on the captured pages, counted once each, by impact; and in a chart
    of their own those it could not decide, which a person has to check."""
    rows = []
    for impact in (*IMPACTS, None):
        row = {'impact': impact or 'no impact'}
        for key, nodes, table in (('rules', 'elements', rules), ('undecided', 'undecided_elements', undecided)):
            row[key] = sorted(name for name, rule in table.items()
                              if (rule['impact'] if rule['impact'] in IMPACTS else None) == impact)
            row[nodes] = sum(table[name]['nodes'] for name in row[key])
        if impact or row['rules'] or row['undecided']:
            rows.append(row)
    markdown = ['# Accessibility findings by impact', '',
                'Rules violated on any captured page, each counted once; elements are the most one page had, per rule. '
                'Undecided rules are those axe could not judge on some page: not passes.', '']
    for title, axis, key in (('Accessibility findings by impact', 'rules violated', 'rules'),
                             ('Rules axe left undecided, by impact', 'rules undecided', 'undecided')):
        counts = [len(row[key]) for row in rows[:len(IMPACTS)]]
        markdown += ['```mermaid', 'xychart-beta', f'    title "{title}"', f"    x-axis [{', '.join(IMPACTS)}]",
                     f'    y-axis "{axis}" 0 --> {max(*counts, 1)}', f"    bar [{', '.join(map(str, counts))}]", '```', '']
    markdown += ['| Impact | Rules | Elements | Which | Undecided | Elements | Which undecided |',
                 '|---|---|---|---|---|---|---|']
    markdown += [f"| {row['impact']} | {len(row['rules'])} | {row['elements']} | {', '.join(row['rules'])} | "
                 f"{len(row['undecided'])} | {row['undecided_elements']} | {', '.join(row['undecided'])} |" for row in rows]
    return markdown, {'impacts': rows}
