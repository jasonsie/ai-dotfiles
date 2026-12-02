"""The load timeline of each page template: every request of its first page's first load, in order,
with its times, size, cache status, priority and trigger.

A template is a kind of address among the captured pages; its artifacts sit under anatomy/<the id of
its first page>/: timeline.md, with its graphs, in the report folder, and timeline.json for the agent
in the run's private folder. Every address written has passed redaction.
"""
from __future__ import annotations

import base64
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
from urllib.parse import urlsplit

from . import addresses, redact, runs, timeline_report
from .paths import private_folder
from .questions.caching import CDN_HEADERS, CDN_WORDS, TIMED, arrivals, entries_of, resource_type
from .questions.security_headers import header_map, main_document
from .questions.stack import site
from .triggers import Attribution, Served

FIRST_PARTY = 'first party'


def analyze_run(run: Path, evidence) -> None:
    pages = load(run / 'capture/pages.json') or []
    report = Path(runs.notes(run)['report_dir'])
    for template, members in templates(pages):
        first = members[0]
        folder = run / 'capture' / first['page']
        found = build(first, load(folder / 'first.har'), load(folder / 'trace-summary.json'), load(folder / 'page-log.json'),
                      load(folder / 'cache-state.json'), load(folder / 'second.har'))
        if found is None:
            continue
        found = {'page': first['page'], 'template': template, 'pages': [p['page'] for p in members], **found}
        where = f"anatomy/{first['page']}/timeline"
        private = private_folder(run / 'anatomy' / first['page'])
        (private / 'timeline.json').write_text(json.dumps(found, indent=1, ensure_ascii=False) + '\n')
        target = report / f'{where}.md'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(timeline_report.markdown(found))
        add_evidence(evidence, found, f'{where}.md')
        print(f'load timeline of {template}: {target}')


def templates(pages: list[dict]) -> list[tuple[str, list[dict]]]:
    return addresses.page_templates(pages)


def build(page: dict, har: dict | None, summary: dict | None, log: dict | None, state: dict | None,
          second: dict | None) -> dict | None:
    entries = [e for e in (har or {}).get('log', {}).get('entries', [])
               if urlsplit(e['request']['url']).scheme in ('http', 'https')]
    document = main_document([e for e in entries if e['response'].get('status', 0) < 300] or entries, page)
    if document is None:
        return None
    served = Served(entries, document)
    attribution = Attribution(served, summary, (log or {}).get('calls') or [])
    own = site(urlsplit(served.document).hostname or '')
    party = lambda address: FIRST_PARTY if site(urlsplit(address).hostname or '') == own \
        else site(urlsplit(address).hostname or '')  # noqa: E731
    evaluated = {e['url']: e['ms'] for e in (summary or {}).get('evaluations', [])}
    began = min(moment(e) for e in entries)
    measured = {r.get('name'): r.get('decoded') for r in (state or {}).get('resources') or []}
    again = SecondVisit(entries_of(second), state)
    rows = []
    for entry in sorted(entries, key=moment):
        request, response = entry['request'], entry['response']
        kind = resource_type(entry)
        traced = None if request['method'] == 'OPTIONS' else attribution.traced_request(request['method'], request['url'])
        asked, written = attribution.of(entry, kind, traced)
        size = response.get('content', {}).get('size')
        rows.append({
            'url': request['url'], 'method': request['method'], 'type': kind, 'status': response.get('status'),
            'start_ms': round((moment(entry) - began) * 1000), 'duration_ms': round(max(entry.get('time') or 0, 0)),
            'size': size if isinstance(size, int) and size > 0 else max(response.get('bodySize') or 0, 0),
            'decoded': decoded_size(entry, measured),
            'transfer': (traced or {}).get('transfer'), 'cache': cache_status(response, traced),
            'render_blocking': (traced or {}).get('render_blocking'), 'priority': (traced or {}).get('priority'),
            'party': party(request['url']), 'evaluation_ms': evaluated.pop(request['url'], None),
            'trigger': asked, 'named': written, 'second_visit': again.of(request['url']),
        })
    for call in attribution.unrecorded_sockets():
        asked, written = attribution.called(call, call['url'])
        rows.append({'url': call['url'], 'method': 'GET', 'type': call['type'], 'status': None,
                     'start_ms': round(call.get('at') or 0), 'duration_ms': None, 'size': 0, 'decoded': None, 'transfer': None,
                     'cache': None, 'render_blocking': None, 'priority': None, 'party': party(call['url']),
                     'evaluation_ms': None, 'trigger': asked, 'named': written, 'second_visit': None})
    rows.sort(key=lambda row: row['start_ms'])
    return redacted({
        'url': page.get('final_url') or page['url'], 'document': served.document,
        'traced': bool((summary or {}).get('requests')), 'recorder': 'calls' in (log or {}),
        'milestones': (summary or {}).get('paint', {}), 'long_tasks': (summary or {}).get('long_tasks', []),
        'evaluations': (summary or {}).get('evaluations', []),
        'second_visit': again.sources(),
        'requests': [{'n': n, **row} for n, row in enumerate(rows, 1)],
    })


class SecondVisit:
    """How the second load got the first load's resources; nothing to say when there was none."""

    def __init__(self, entries: list[dict], state: dict | None):
        self.loaded = bool(entries)
        found, timed = arrivals(entries, state) if entries else ([], False)
        self.words = dict(TIMED if timed else (('revalidated', 'revalidated (304)'), ('other', 'requested again')))
        self.how: dict[str, str] = {}
        for address, _, how in found:
            self.how.setdefault(address, self.words[how])
        for entry in entries:  # what Resource Timing leaves out, such as a beacon, the recording still holds
            self.how.setdefault(entry['request']['url'], recorded(entry['response']))
        self.found = found

    def of(self, address: str) -> str | None:
        return self.how.get(address, 'not requested') if self.loaded else None

    def sources(self) -> list[list] | None:
        """[how, resources] counted over the whole second load."""
        if not self.loaded:
            return None
        counts = Counter(how for _, _, how in self.found)
        return [[word, counts[how]] for how, word in self.words.items() if counts[how]]


def recorded(response: dict) -> str:
    """What the second load's recording alone says of one request; it shows a cached answer as a 200."""
    if response['status'] == 304:
        return 'revalidated (304)'
    sizes = (response.get('bodySize'), response.get('content', {}).get('size'))
    return 'no bytes on the wire' if sizes == (0, 0) else 'requested again'


def decoded_size(entry: dict, measured: dict) -> int | None:
    """The body's size after decompression: of the text the recording holds, else what Resource Timing
    measured. The recording's own sizes count wire bytes."""
    content = entry['response'].get('content', {})
    text = content.get('text')
    if text:
        return len(base64.b64decode(text)) if content.get('encoding') == 'base64' else len(text.encode())
    return measured.get(entry['request']['url']) or None


def moment(entry: dict) -> float:
    """When the request started; an entry without a start time (some recorders omit it) counts as the first."""
    try:
        return datetime.fromisoformat(entry['startedDateTime'].replace('Z', '+00:00')).timestamp()
    except (KeyError, AttributeError, ValueError):
        return 0.0


def cache_status(response: dict, traced: dict | None) -> str | None:
    """How the response was served: from the browser, from a service worker, or what a CDN says of it."""
    words = []
    if response.get('status') == 304:
        words.append('revalidated (304)')
    elif (traced or {}).get('from_service_worker'):
        words.append('from a service worker')
    elif (traced or {}).get('from_cache'):
        words.append('from the browser cache')
    headers = header_map(response.get('headers', []))
    for name in CDN_HEADERS:
        found = CDN_WORDS.findall(' '.join(headers.get(name, [])))
        if found:
            words.append(f'CDN {found[0].upper()}')
            break
    age = next((value for value in headers.get('age', []) if value.isdigit() and int(value) > 0), None)
    if age:
        words.append(f'age {age} s')
    return ', '.join(words) or None


def redacted(value, name: str = ''):
    """The timeline with every address in it redacted."""
    if isinstance(value, dict):
        return {key: redacted(item, key) for key, item in value.items()}
    if isinstance(value, list):
        return [redacted(item, name) for item in value]
    return redact.url(value) if name in ('url', 'file', 'document') and isinstance(value, str) else value


def add_evidence(evidence, found: dict, artifact: str) -> None:
    how = Counter(row['trigger']['how'] for row in found['requests'])
    counts = f"{how['observed']} triggers observed, {how['inferred']} inferred, {how[None]} unknown"
    evidence.add('rendering', kind='timeline', page=found['page'], name=found['template'], present=True,
                 value=f"{len(found['requests'])} requests: {counts}; {artifact}",
                 flags={'traced': found['traced'], 'pages': found['pages']},
                 source={'load': 'first', 'file': 'first.har'})


def load(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None
