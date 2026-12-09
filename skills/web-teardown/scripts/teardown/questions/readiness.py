"""How long each page looks ready but is not, and whether its first load was measured at all.

Hydration ends where the page itself shows it: its own hydration measure, or the server's `ngh`
annotations leaving the DOM, as the page recorder saw them. A performance mark is a point the page may
set before hydration starts, so it is reported as marked and is never an end. Nothing else stands in
for a missing signal: a framework that hydrates in short slices leaves no long task to read it from. An early input
is one at first contentful paint, when the page first looks usable; it waits for the main thread's
long task then running (the trace's, over 50 ms). A load with no trace says so, with the reason.
"""
from __future__ import annotations

import re

from .. import trace
from ..regions import public_words

QUESTION = 'rendering'
NOT_AN_END = re.compile(r'before|start|begin|dehydrat', re.I)  # marks that name hydration and are not its end


def analyze(page: dict, capture: dict, evidence) -> None:
    def add(kind, name, file, **item):
        if file not in (page.get('files') or []):
            file = 'pages.json'  # never cite a file this page did not keep
        evidence.add(QUESTION, kind=kind, page=page['page'], name=name, present=True,
                     source={'load': 'first', 'file': file}, **item)

    summary = capture.get('trace')
    untraced = trace.why_missing(page, summary)
    if untraced:
        add('trace', 'load trace', 'pages.json', flags={'traced': False},
            value=f'not traced: {untraced}; its triggers are inferred, not measured')
    value, end = hydration(capture.get('page_log'))
    add('hydration-end', 'hydration end', 'page-log.json', value=value,
        flags={'measured': False} if end is None else {'measured': True, 'end_ms': end})
    value, flags = input_delay(summary, untraced, end)
    add('input-delay', 'early input', 'trace-summary.json', value=value, flags=flags)


def number(value) -> bool:
    return isinstance(value, (int, float))


def hydration(log: dict | None) -> tuple[str, int | None]:
    """(what to say, when hydration ended in milliseconds or None) from the page recorder's signals."""
    if not isinstance(log, dict):
        return 'not measured: the page recorder kept no log', None
    found = log.get('hydration')
    if not isinstance(found, dict):
        return 'not measured: the capture recorded no hydration signals', None
    ends, points = [], []
    kept = found.get('marks')
    entries = [entry for entry in (kept if isinstance(kept, list) else []) if isinstance(entry, dict)
               and number(entry.get('end')) and not NOT_AN_END.search(str(entry.get('name')))]
    for kind, verb, into in (('measure', 'ends', ends), (None, 'marked', points)):
        # a record without a type is an older run's: it cannot show a measured end
        own = [entry for entry in entries if (entry.get('type') == 'measure') == (kind == 'measure')]
        if own:
            last = max(own, key=lambda entry: entry['end'])
            into.append((round(last['end']), f"the page's own {public_words(str(last['name']))[:80]} {verb}"))
    if found.get('removed') and number(found.get('last')):
        ends.append((round(found['last']), f"the last of {found['removed']} ngh annotations removed left the DOM"))
    said = '; '.join(f'{what} at {at} ms' for at, what in ends + points)
    if ends:
        end = max(at for at, _ in ends)
        return f'{end} ms: {said}', end
    if points:
        return f'not measured: {said}, a point and not a measured end', None
    return 'not seen: the page names no hydration mark or measure and removed no ngh annotation', None


def input_delay(summary: dict | None, untraced: str | None, hydrated: int | None) -> tuple[str, dict]:
    if untraced or not isinstance(summary, dict):
        return f'not measured: no load trace ({untraced})', {'measured': False}
    paint = summary.get('paint')
    painted = paint.get('first_contentful_paint') if isinstance(paint, dict) else None
    if not number(painted):
        return 'not measured: the trace holds no first contentful paint', {'measured': False}
    tasks = [(task['start_ms'], task['start_ms'] + task['ms']) for task in summary.get('long_tasks') or []]
    waiting = [(start, end) for start, end in tasks if end > painted]
    waits = [end - max(start, painted) for start, end in waiting]  # the longest wait each task can cause
    flags = {'measured': True, 'fcp_ms': round(painted),
             'wait_ms': round(max((end - painted for start, end in waiting if start <= painted), default=0)),
             'long_tasks': len(waiting)}
    if waiting:
        flags.update(busy_ms=round(sum(waits)), longest_wait_ms=round(max(waits)),
                     last_task_end_ms=round(max(end for _, end in waiting)))
        value = (f"an input at first contentful paint ({flags['fcp_ms']} ms) waits {flags['wait_ms']} ms; from that "
                 f"paint on, long tasks ({len(waiting)}) hold the main thread for {flags['busy_ms']} ms in all, the "
                 f"longest wait {flags['longest_wait_ms']} ms, the last ending at {flags['last_task_end_ms']} ms")
    else:
        value = (f"no long task from first contentful paint ({flags['fcp_ms']} ms) on: an input waits under 50 ms, "
                 'as far as long tasks tell')
    if hydrated is not None:
        flags['looks_ready_ms'] = max(hydrated - flags['fcp_ms'], 0)
        value += (f"; hydration ends at {hydrated} ms, {flags['looks_ready_ms']} ms after that paint"
                  if flags['looks_ready_ms'] else '; hydration had ended by that paint')
    return value, flags
