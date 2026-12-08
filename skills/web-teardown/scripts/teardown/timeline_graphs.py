"""A load timeline as Mermaid: a waterfall, a request graph and the bytes by type and by party.

Mermaid reads colons, semicolons, hashes and quotes as syntax, so a label keeps a file's name and
loses its query. A large site is cut to its first requests; the table beside the graphs has all.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from .questions import api

BARS = 60
NODES = 60
LABEL = 40
SLICES = 7
GRAPHED = ('document', 'stylesheet', 'script', 'fetch', 'xhr', 'ping', 'websocket', 'eventsource')
BLOCKING = ('blocking', 'in_body_parser_blocking')
CALLS = ('fetch', 'xhr', 'websocket', 'eventsource')  # not pings: a beacon is telemetry
MILESTONES = ('first_contentful_paint', 'largest_contentful_paint', 'dom_content_loaded', 'load')


def waterfall(found: dict) -> list[str]:
    title = 'Load waterfall (ms; red bars block rendering)' if found['traced'] else 'Load waterfall (ms)'
    lines = ['gantt', f'    title {title}', '    dateFormat x', '    axisFormat %S.%L']
    for row in found['requests'][:BARS]:
        start = row['start_ms']
        end = start + max(row['duration_ms'] or 0, 1)
        mark = 'crit, ' if row['render_blocking'] in BLOCKING else ''
        lines.append(f"    {row['n']} {label(row['url'], found['document'])} :{mark}r{row['n']}, {start}, {end}")
    for name in MILESTONES:
        if name in found['milestones']:
            at = round(found['milestones'][name])
            lines.append(f"    {name.replace('_', ' ')} :milestone, {at}, {at}")
    return fenced(lines) + left_out(len(found['requests']) - BARS, 'request')


def request_graph(found: dict) -> list[str]:
    """Documents, stylesheets, scripts and calls, each joined to what asked for it; dashed where inferred."""
    rows = [row for row in found['requests'] if row['type'] in GRAPHED and row['method'] != 'OPTIONS']
    return flowchart(found, rows) + left_out(len(rows) - NODES, 'document, stylesheet, script or call')


def trimmed_graph(found: dict) -> list[str]:
    """The request graph cut to the document, what blocks rendering, the API calls and, through each
    one's trigger, whatever they wait on."""
    rows = [row for row in found['requests'] if row['method'] != 'OPTIONS']
    first = {}
    for row in rows:
        first.setdefault(row['url'], row)
    waiting = [row['url'] for row in rows
               if row['url'] == found['document'] or row['render_blocking'] in BLOCKING or is_api_call(row)]
    kept = set()
    while waiting:
        address = waiting.pop()
        if address in first and address not in kept:
            kept.add(address)
            waiting.append(first[address]['trigger']['file'])
    chosen = [row for row in rows if row['url'] in kept]
    return flowchart(found, chosen, kept) + left_out(len(chosen) - NODES, 'request kept by the trim')


def is_api_call(row: dict) -> bool:
    entry = {'request': {'url': row['url']}, '_resourceType': 'EventSource' if row['type'] == 'eventsource' else None}
    return row['type'] in CALLS and not api.is_telemetry(entry)


def flowchart(found: dict, rows: list[dict], among: set[str] | None = None) -> list[str]:
    """The rows as nodes with the edges that asked for them; `among` keeps where an address is written
    from adding a node outside it."""
    nodes: dict[str, str] = {}
    lines, edges = ['flowchart LR'], []

    def node(address: str | None) -> str:
        if address not in nodes:
            nodes[address] = f'n{len(nodes) + 1}'
            name = label(address, found['document']) if address else 'trigger not seen'
            lines.append(f'    {nodes[address]}["{name}"]')
        return nodes[address]

    for row in rows[:NODES]:
        target = node(row['url'])
        asked = row['trigger']
        if asked['kind'] == 'navigation' or asked['file'] == row['url']:
            continue
        words = asked['kind'] + (f" L{asked['line']}" if asked['line'] else '')
        dashed = asked['how'] != 'observed' or not asked['file']
        if asked['how'] == 'inferred':
            words += ', inferred'
        edges.append(edge(node(asked['file']), target, words, dashed))
        if row['named'] and (among is None or row['named']['file'] in among):
            edges.append(edge(node(row['named']['file']), target, f"address written L{row['named']['line']}", True))
    return fenced(lines + list(dict.fromkeys(edges)))


def edge(source: str, target: str, words: str, dashed: bool) -> str:
    return f'    {source} {"-.->" if dashed else "-->"}|"{plain(words)}"| {target}'


def bytes_graphs(found: dict) -> list[str]:
    """The bytes by type and by party, decoded where that size is known, saying where it is not."""
    sized = [row for row in found['requests'] if row['decoded'] or row['size']]
    wire = sum(1 for row in sized if row['decoded'] is None)
    unit = 'decoded' if wire < len(sized) else 'on the wire'
    lines = bytes_by(sized, 'type', f'Bytes by type, {unit}') + (bytes_by(sized, 'party', f'Bytes by party, {unit}') if sized else [])
    if 0 < wire < len(sized):
        one = wire == 1
        lines += [f"{wire} {'request has' if one else 'requests have'} no decoded size and "
                  f"{'is counted by its' if one else 'are counted by their'} wire size.", '']
    return lines


def bytes_by(rows: list[dict], field: str, title: str) -> list[str]:
    totals: dict[str, int] = {}
    for row in rows:
        totals[row[field]] = totals.get(row[field], 0) + (row['decoded'] or row['size'])
    if not totals:
        return ['No response sizes were recorded.', '']
    ranked = sorted(totals.items(), key=lambda pair: -pair[1])
    if len(ranked) > SLICES:
        ranked = ranked[:SLICES] + [('everything else', sum(size for _, size in ranked[SLICES:]))]
    return pie(title, ranked)


def pie(title: str, slices: list[tuple[str, int]]) -> list[str]:
    return fenced(['pie showData', f'    title {title}'] + [f'    "{plain(name)}" : {value}' for name, value in slices])


def second_visit(found: dict) -> list[str]:
    sources = found['second_visit']
    if sources is None:
        return ['No second load was recorded, so what a returning visit reuses is unknown.', '']
    total = sum(count for _, count in sources)
    return pie(f'Second visit, {total} resources', sources) if sources else ['The second load reported no resources.', '']


def label(address: str, document: str) -> str:
    """A file's name; its host too when it is not the document's own."""
    parts = urlsplit(address)
    name = parts.path.rstrip('/').rpartition('/')[2]
    if parts.netloc != urlsplit(document).netloc:
        name = f'{parts.netloc}/{name}'
    name = plain(name or '/')
    return name if len(name) <= LABEL else '…' + name[1 - LABEL:]


def plain(words: str) -> str:
    return re.sub(r'%%|[:;#"`|<>{}\[\]\n]', ' ', words).strip()


def fenced(lines: list[str]) -> list[str]:
    return ['```mermaid', *lines, '```', '']


def left_out(count: int, what: str) -> list[str]:
    return [f'{count} later {what}s are only in the table.', ''] if count > 0 else []
