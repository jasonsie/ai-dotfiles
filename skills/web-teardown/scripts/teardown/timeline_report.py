"""timeline.md: one template's load timeline for a reader."""
from __future__ import annotations

from urllib.parse import urlsplit

from . import timeline_graphs
from .markdown import cell

QUERY_SHOWN = 60  # characters of a query kept in a table


def markdown(found: dict) -> str:
    own = found['document']
    shown = lambda address: short(address, own)  # noqa: E731
    lines = [f"# Load timeline: {found['template']}", '',
             f"Page {found['page']} {shown_page(found['url'])}"
             + (f" (asked for {shown_page(found['asked'])})" if found.get('asked') else '')
             + f", first load; the template's pages: {', '.join(found['pages'])}. "
             'Times are milliseconds from the start of the navigation. '
             + ('Traced.' if found['traced'] else f"Not traced ({found['untraced']}): every trigger but a recorded call is inferred."), '']
    if found['warm_after']:
        lines += [f"Warm cache: {', '.join(found['warm_after'])} of the same site had been loaded in this browser, so "
                  "this load's weight and times are not a first visit's.", '']
    if found['milestones']:
        lines += ['First load (trace) milestones: ' + ', '.join(f"{name.replace('_', ' ')} {ms:g} ms"
                                             for name, ms in sorted(found['milestones'].items(), key=lambda m: m[1])) + '.', '']
    lines += ['## Waterfall', '', *timeline_graphs.waterfall(found),
              '## Trimmed request graph', '', *trimmed_words(found), *timeline_graphs.trimmed_graph(found),
              '## Request graph', '', 'Solid edges were observed; dashed ones are inferred, or have no seen origin.', '',
              *timeline_graphs.request_graph(found),
              '## Bytes', '', *cache_weights(found), *timeline_graphs.bytes_graphs(found),
              '## Second visit', '', *timeline_graphs.second_visit(found)]
    lines += ['## Requests', '',
              '| # | Start | Duration | Status | Type | Wire size | Decoded size | Cache | Second visit | Blocking | Priority | Address | Trigger |',
              '|---|---|---|---|---|---|---|---|---|---|---|---|---|']
    for row in found['requests']:
        lines.append('| ' + ' | '.join(cell(value) for value in (
            row['n'], row['start_ms'], row['duration_ms'], row['status'], row['type'], row['size'] or '', row['decoded'] or '', row['cache'], row['second_visit'],
            (row['render_blocking'] or '').replace('_', ' '), row['priority'],
            ('' if row['method'] == 'GET' else row['method'] + ' ') + shown(row['url']),
            described(row, shown))) + ' |')
    lines.append('')
    if found['evaluations']:
        lines += ['## Script evaluation', '', '| Script | ms |', '|---|---|']
        lines += [f"| {cell(shown(e['url']))} | {e['ms']:g} |" for e in found['evaluations']]
        lines.append('')
    if found['long_tasks']:
        lines += ['## Long tasks (over 50 ms, main thread)', '']
        lines += [f"- at {task['start_ms']:g} ms, {task['ms']:g} ms" for task in found['long_tasks']]
        lines.append('')
    return '\n'.join(lines)


def trimmed_words(found: dict) -> list[str]:
    words = ('The document, the render-blocking resources, the API calls (no beacons or telemetry) and what each '
             "waits on, by its trigger; the full graph is below. Edges read as the full graph's.")
    if not found['traced']:
        words += ' Not traced: which resources block rendering is unknown, so none is kept for that.'
    return [words, '']


def cache_weights(found: dict) -> list[str]:
    """Which of the load's bytes the browser's cache answered; nothing to say of a cold load that used none."""
    total = found['weights']['total']
    if not (total['cached'] or found['warm_after']):
        return []
    lines = [f"{total['cached']} of {total['requests']} requests came from the browser cache: "
             f"{total['cached_bytes']} of {total['bytes']} bytes (decoded where known).", '',
             '| Type | Requests | From cache | Bytes | Bytes from cache |', '|---|---|---|---|---|']
    lines += [f"| {cell(kind)} | {row['requests']} | {row['cached']} | {row['bytes']} | {row['cached_bytes']} |"
              for kind, row in sorted(found['weights']['types'].items(), key=lambda pair: -pair[1]['bytes'])]
    return lines + ['']


def described(row: dict, shown) -> str:
    asked = row['trigger']
    words = asked['kind']
    if asked['file']:
        words += f" in {shown(asked['file'])}"
        if asked['line']:
            words += f":{asked['line']}" + (f":{asked['column']}" if asked['column'] else '')
    if asked['how']:
        words += f" ({asked['how']})"
    words += called_from(asked, shown)
    if row['named']:
        words += f"; address written at {shown(row['named']['file'])}:{row['named']['line']} (inferred)"
    return words


def called_from(asked: dict, shown) -> str:
    """Who asked, when a recorded call's top frame is a library's: the first frame outside them."""
    caller, stack = asked.get('caller'), asked.get('stack')
    if not caller or not stack or not stack[0].get('library'):
        return ''
    return f", called from {shown(caller['file'])}:{caller['line']}:{caller['column']}"


def shown_page(address: str) -> str:
    return short(address, '')


def short(address: str, own: str) -> str:
    """An address as a table shows it: a path on the document's own origin, a long query cut."""
    parts = urlsplit(address)
    query = f'?{parts.query}' if parts.query else ''
    if len(query) > QUERY_SHOWN:
        query = '?…'
    origin = f'{parts.scheme}://{parts.netloc}'
    if own and origin == '{0.scheme}://{0.netloc}'.format(urlsplit(own)):
        origin = ''
    return origin + parts.path + query
