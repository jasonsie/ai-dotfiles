"""One Chrome trace of each page's first load, kept only as a summary.

A trace runs to tens of megabytes. What the load timeline needs from it, each request's trigger, how
it blocked rendering, how long each script took to evaluate, the long tasks and the paint times, is
written to trace-summary.json beside the page's recording, and the trace itself is deleted. It is
written into the browser's profile folder, so that `end` and the sweep delete it even when a capture
dies before it can.

Times are milliseconds from the start of the navigation, which is where the recording's first request
starts too: the renderer reports the document's own request only once the answer has arrived. The
trace counts lines and columns from 0; the summary counts them from 1.

A load left without a usable trace has a reason, kept with the page so that no inferred trigger is read
as measured.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import browser, redact

LONG_TASK = 50_000  # microseconds
TASKS = ('RunTask', 'ThreadControllerImpl::RunTask')  # the name depends on the trace categories recorded
EVALUATIONS = ('EvaluateScript', 'v8.evaluateModule')
PAINT = {'firstPaint': 'first_paint', 'firstContentfulPaint': 'first_contentful_paint',
         'largestContentfulPaint::Candidate': 'largest_contentful_paint',
         'domContentLoadedEventEnd': 'dom_content_loaded', 'loadEventEnd': 'load'}
NO_DOCUMENT = "the trace holds no request for the page's document"
NO_REASON = 'the capture kept no trace of this load and no reason (an older capture traced only some pages)'


def start(run: Path, folder: Path) -> str | None:
    """Start tracing the load `folder` keeps; why not, when no trace started."""
    (folder / 'trace-summary.json').unlink(missing_ok=True)  # an earlier capture's would pass for this load's
    done = browser.run(run, ['trace', 'start'])
    return None if done.returncode == 0 else 'the trace did not start' + said(run, done)


def keep_summary(run: Path, folder: Path) -> str | None:
    """Stop the trace, write the page's trace-summary.json and delete the trace; why the load has no
    usable trace, when it has none."""
    raw = run / 'browser/profile/web-teardown-trace.json'
    done = None
    try:
        done = browser.run(run, ['trace', 'stop', str(raw)], timeout=120)
        summary = summarize(json.loads(raw.read_text())['traceEvents'])
        (folder / 'trace-summary.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False) + '\n')
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        if done is not None and done.returncode != 0:
            return 'the trace did not stop' + said(run, done)
        return 'the trace could not be read'
    finally:
        raw.unlink(missing_ok=True)
    return None if summary['requests'] else NO_DOCUMENT


def said(run: Path, done) -> str:
    """The tool's last line about a failure, without the private folder or an address's secrets."""
    lines = [line.strip() for line in (done.stderr or done.stdout or '').splitlines() if line.strip()]
    return f": {redact.text(lines[-1].replace(str(run), '<run>'))[:200]}" if lines else ''


def why_missing(page: dict, summary: dict | None) -> str | None:
    """Why a captured page's first load has no trace to read triggers from; None when it has one."""
    if (summary or {}).get('requests'):
        return None
    return redact.text(page.get('untraced') or (NO_REASON if summary is None else NO_DOCUMENT))


def summarize(events: list[dict]) -> dict:
    sends = [e for e in events if e.get('name') == 'ResourceSendRequest' and web(data(e).get('url'))]
    document = next((e for e in sends if data(e).get('resourceType') == 'Document'), None)
    if document is None:
        return {'document': None, 'requests': [], 'evaluations': [], 'long_tasks': [], 'paint': {}}
    zero, frame = navigation_start(events, document), data(document).get('frame')
    answered = answer_time(events, document)
    main = main_thread(events, document)
    since = lambda ts: round((ts - zero) / 1000, 1)  # noqa: E731
    answers, finishes = {}, {}
    for event in events:
        if event.get('name') == 'ResourceReceiveResponse':
            answers[data(event).get('requestId')] = data(event)
        elif event.get('name') == 'ResourceFinish':
            finishes[data(event).get('requestId')] = data(event)
    requests = []
    for event in sorted(sends, key=lambda e: e['ts']):
        sent = data(event)
        answer, finish = answers.get(sent.get('requestId'), {}), finishes.get(sent.get('requestId'), {})
        requests.append({
            'url': redact.scrub_address(sent['url']), 'method': sent.get('requestMethod', 'GET'),
            'start_ms': since(event['ts']), 'resource_type': sent.get('resourceType'),
            'priority': sent.get('priority'), 'render_blocking': sent.get('renderBlocking'),
            'preload': bool(sent.get('isLinkPreload')), 'initiator': initiator(sent.get('initiator')),
            'from_cache': bool(answer.get('fromCache')), 'from_service_worker': bool(answer.get('fromServiceWorker')),
            'transfer': finish.get('encodedDataLength'),
        })
    evaluations: dict[str, float] = {}
    for event in events:
        url = data(event).get('url')
        if event.get('name') in EVALUATIONS and event.get('ph') == 'X' and web(url):
            url = redact.scrub_address(url)
            evaluations[url] = evaluations.get(url, 0) + event.get('dur', 0) / 1000
    return {'document': redact.scrub_address(data(document)['url']), 'requests': requests,
            'evaluations': [{'url': url, 'ms': round(ms, 1)} for url, ms in
                            sorted(evaluations.items(), key=lambda pair: -pair[1])],
            'long_tasks': [{'start_ms': since(start), 'ms': round(length / 1000, 1)}
                           for start, length in long_tasks(events, main) if start >= answered],
            'paint': paint_times(events, document, frame, zero, answered)}


def navigation_start(events: list[dict], document: dict) -> int:
    """When the navigation to the document began."""
    asked = data(document).get('requestId')
    return next((e['ts'] for e in events
                 if e.get('name') == 'navigationStart' and data(e).get('navigationId') == asked), document['ts'])


def answer_time(events: list[dict], document: dict) -> int:
    """When the page's document answered. Until then the blank tab it replaces still paints and runs
    on the same thread, so nothing earlier is the page's own."""
    return next((e['ts'] for e in events if e.get('name') == 'ResourceReceiveResponse'
                 and data(e).get('requestId') == data(document).get('requestId')), document['ts'])


def paint_times(events: list[dict], document: dict, frame: str | None, zero: int, answered: int) -> dict[str, float]:
    """The page's own milestones, in its frame."""
    asked = data(document).get('requestId')
    found: dict[str, float] = {}
    for event in sorted(events, key=lambda e: e.get('ts', 0)):
        name = PAINT.get(event.get('name'))
        own = name and (event.get('args', {}).get('frame') or data(event).get('frame')) in (None, frame) \
            and data(event).get('navigationId') in (None, asked) and event['ts'] >= answered
        if own and (name == 'largest_contentful_paint' or name not in found):  # a later candidate replaces it
            found[name] = round((event['ts'] - zero) / 1000, 1)
    return found


def data(event: dict) -> dict:
    found = (event.get('args') or {}).get('data')
    return found if isinstance(found, dict) else {}


def web(url) -> bool:
    return isinstance(url, str) and url.startswith(('http://', 'https://'))


def initiator(found: dict | None) -> dict | None:
    if not found:
        return None
    line, column = found.get('lineNumber'), found.get('columnNumber')
    return {'type': found.get('type'), 'fetch_type': found.get('fetchType'),
            'url': redact.scrub_address(found['url']) if found.get('url') else None,
            'line': None if line is None else line + 1, 'column': None if column is None else column + 1}


def main_thread(events: list[dict], document: dict) -> tuple[int, int]:
    """The renderer's main thread of the page: the one named so in the process that sent the document's request."""
    for event in events:
        if (event.get('name') == 'thread_name' and event.get('pid') == document.get('pid')
                and (event.get('args') or {}).get('name') == 'CrRendererMain'):
            return event['pid'], event['tid']
    return document.get('pid'), document.get('tid')


def long_tasks(events: list[dict], thread: tuple[int, int]) -> list[tuple[int, int]]:
    """(start, length) of each task over 50 ms on the thread; a task nested in a counted one is not counted again."""
    found = sorted(((e['ts'], e['dur']) for e in events
                    if e.get('name') in TASKS and e.get('ph') == 'X' and (e.get('pid'), e.get('tid')) == thread
                    and e.get('dur', 0) > LONG_TASK), key=lambda task: (task[0], -task[1]))
    outer, end = [], 0
    for start, length in found:
        if start >= end:
            outer.append((start, length))
            end = start + length
    return outer
