"""`inspect design`: the draft, read short from the run's private folder."""
from __future__ import annotations

from pathlib import Path

from .. import Refusal
from ..files import read_json
from ..quoting import quoted
from .components import shared
from .rows import listed

PARTS = ('features', 'components', 'entities', 'product')
ROWS, WIDTH, OVERVIEW, CITED = 30, 200, 8, 3
NAMED, OWN = 12, 5  # components named on the shared line, and per template, when there are many templates


def lines(run: Path, part: str | None) -> list[str]:
    drafted = {name: read_json(run / 'design' / f'{name}.json') for name in PARTS}
    if any(found is None for found in drafted.values()):
        raise Refusal(f'no design draft for this run: run `web-teardown analyze --run {run.name}`')
    data = {name: found[name] for name, found in drafted.items()}
    shown = overview(run, data) if part is None else {'features': features, 'components': components,
                                                      'entities': entities, 'product': product}[part](data[part])
    return [shown[0], *quoted('design draft', [line if len(line) <= WIDTH else line[:WIDTH - 1] + '…' for line in shown[1:]])]


def overview(run: Path, data: dict) -> list[str]:
    guessed = data['product']
    parts = data['components']['templates']
    return [f'design draft of {run.name}',
            f'product type: {guess(guessed)}', f"focus: {guessed['focus'] or 'none given'}",
            *([f"note: {guessed['thin']}"] if guessed['thin'] else []),
            f"features ({len(data['features'])}): " + ', '.join(row['feature'] for row in data['features'][:OVERVIEW]),
            f"components: {sum(len(found['components']) for found in parts)} rows in {len(parts)} template groups",
            f"entities ({len(data['entities']['entities'])}): "
            + ', '.join(row['name'] for row in data['entities']['entities'][:OVERVIEW]),
            'a part: `web-teardown inspect design features` (or components, entities, product); all of it: design/*.md '
            'in the report folder']


def guess(data: dict) -> str:
    if data['guess'] is None:
        return 'none: no marker of any type was seen'
    also = f"; secondary: {', '.join(data['secondary'])}" if data['secondary'] else ''
    return f"{data['guess']} (inferred, {data['strength']}){also}"


def cites(row: dict) -> str:
    found = [*row['evidence'][:CITED], *row['anchors'][:1]]
    return ' '.join(found)


def more(total: int, shown: int, part: str) -> list[str]:
    return [f'… {total - shown} more: design/{part}.md in the report folder'] if total > shown else []


def features(rows: list[dict]) -> list[str]:
    out = [f"{r['id']} {r['feature']} [{r['basis']}] on {listed(r['pages']) or 'no captured page'}: "
           f"{r['signals'][0]}  {cites(r)}" for r in rows[:ROWS]]
    return [f'features: {len(rows)}', *out, *more(len(rows), len(out), 'features')]


def components(data: dict) -> list[str]:
    templates = data['templates']
    total = sum(len(found['components']) for found in templates)
    heading = f'components: {total} rows in {len(templates)} template groups'
    detailed = len(templates) * 3 <= ROWS
    out, shown = [], 0
    if not detailed:  # too many templates to detail: the parts most share once, then what sets each apart
        common = shared(templates)
        if common:
            out.append('on most templates: ' + listed([named(r) for r, _ in common.values()], NAMED))
            shown += min(len(common), NAMED)
        for found in templates[:ROWS]:
            own = [named(r) for r in found['components'] if (r['name'], r['kind'], r['server']) not in common]
            out.append(f"{listed(found['templates'], 2)} ({found['page']} anatomy/{found['page']}/document.md): "
                       f"{listed(own, OWN) or 'no part of its own'}")
            shown += min(len(own), OWN)
    else:
        each = max(ROWS // max(len(templates), 1) - 1, 2)
        for found in templates:
            out.append(f"{', '.join(found['templates'])} ({found['page']}): {len(found['components'])} components"
                       + (f"; {' '.join(found['notes'])}" if found['notes'] else ''))
            for r in found['components'][:each]:
                out.append(f"  {named(r)} [{r['kind']}, {r['server']}] {'; '.join(r['markers'][:2])}  {cites(r)}")
                shown += 1
    return [heading, *out, *more(total, shown, 'components')]


def named(row: dict) -> str:
    return row['name'] + (f" ×{row['count']}" if row['count'] > 1 else '')


def entities(data: dict) -> list[str]:
    rows = data['entities']
    out = []
    for r in rows[:ROWS]:
        fields = ', '.join(f'{key}: {kind}' for key, kind in list(r['fields'].items())[:8])
        out.append(f"{r['name']} ({', '.join(r['sources'])}) {{{fields}}}  {cites(r)}")
    return [f'entities: {len(rows)}', *out, *more(len(rows), len(out), 'entities')]


def product(data: dict) -> list[str]:
    out = [f'product type: {guess(data)}', f"focus: {data['focus'] or 'none given'}"]
    out += [f"note: {data['thin']}"] if data['thin'] else []
    for number, r in enumerate(data['ranking'], 1):
        markers = '; '.join(f"{m['marker']} {m['weight']} ({cites(m)})" for m in r['markers'][:4])
        if len(r['markers']) > 4:
            markers += f"; +{len(r['markers']) - 4} more"
        out.append(f"{number}. {r['type']} {r['score']}: {markers or 'no marker'}")
    return out
