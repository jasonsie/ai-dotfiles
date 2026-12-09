"""The load timeline of each kind of address: every request of its first page's first load, in order,
with its times, size, cache status, priority and trigger.

A template is a layout among the captured pages (see layouts); each of its kinds of address has its
artifacts under anatomy/<the id of that kind's first page>/: timeline.md, with its graphs, in the report folder, and timeline.json for the agent
in the run's private folder. Every address written has passed redaction.
"""
from __future__ import annotations

import base64
from collections import Counter
import json
from pathlib import Path
from urllib.parse import urlsplit

from . import addresses, hars, layouts, redact, runs, timeline_report, trace
from .files import read_json
from .paths import private_folder
from .questions.caching import TIMED, arrivals, edge_words, entries_of
from .questions.security_headers import asked_document, header_map
from .questions.stack import site
from .triggers import Attribution, Served, moment

FIRST_PARTY = 'first party'


def analyze_run(run: Path, evidence) -> None:
    pages = read_json(run / 'capture/pages.json') or []
    report = Path(runs.notes(run)['report_dir'])
    for group in layouts.grouped(run, pages):
        template = group['template']
        for first in layouts.kind_firsts(group):
            folder = run / 'capture' / first['page']
            found = build(first, har=read_json(folder / 'first.har'), summary=read_json(folder / 'trace-summary.json'),
                          log=read_json(folder / 'page-log.json'), state=read_json(folder / 'cache-state.json'),
                          second=read_json(folder / 'second.har'))
            if found is None:
                continue
            found = {'page': first['page'], 'template': template, 'pages': [p['page'] for p in group['pages']], **found}
            where = f"anatomy/{first['page']}/timeline"
            private = private_folder(run / 'anatomy' / first['page'])
            (private / 'timeline.json').write_text(json.dumps(found, indent=1, ensure_ascii=False) + '\n')
            target = report / f'{where}.md'
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(timeline_report.markdown(found))
            add_evidence(evidence, found, f'{where}.md')
            print(f"load timeline of {template} ({first['page']}): {target}")


def build(page: dict, har: dict | None, summary: dict | None, log: dict | None, state: dict | None,
          second: dict | None) -> dict | None:
    entries = [e for e in hars.entries(har)
               if urlsplit(e['request']['url']).scheme in ('http', 'https')]
    document = asked_document(entries, page)  # the load's first document: the timeline starts there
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
        kind, traced, asked, written = attribution.ask(entry)
        size = response.get('content', {}).get('size')
        rows.append({
            'url': request['url'], 'method': request['method'], 'type': kind, 'status': response.get('status'),
            'start_ms': round((moment(entry) - began) * 1000), 'duration_ms': round(max(entry.get('time') or 0, 0)),
            'size': size if isinstance(size, int) and size > 0 else max(response.get('bodySize') or 0, 0),
            'decoded': decoded_size(entry, measured),
            'transfer': (traced or {}).get('transfer'), 'cache': cache_status(response, traced),
            'render_blocking': (traced or {}).get('render_blocking'), 'priority': (traced or {}).get('priority'),
            'from_cache': from_cache(response, traced),
            'party': party(request['url']), 'evaluation_ms': evaluated.pop(request['url'], None),
            'trigger': asked, 'named': written, 'second_visit': again.of(request['url']),
        })
    for call in attribution.unrecorded_sockets():
        asked, written = attribution.called(call, call['url'])
        rows.append({'url': call['url'], 'method': 'GET', 'type': call['type'], 'status': None,
                     'start_ms': round(call.get('at') or 0), 'duration_ms': None, 'size': 0, 'decoded': None, 'transfer': None,
                     'cache': None, 'from_cache': False, 'render_blocking': None, 'priority': None, 'party': party(call['url']),
                     'evaluation_ms': None, 'trigger': asked, 'named': written, 'second_visit': None})
    rows.sort(key=lambda row: row['start_ms'])
    return redacted({
        'url': page.get('final_url') or page['url'], 'asked': page['url'] if addresses.moved(page) else None,
        'document': served.document, 'warm_after': page.get('warm_after'), 'weights': weights(rows),
        'traced': bool((summary or {}).get('requests')), 'untraced': trace.why_missing(page, summary), 'recorder': 'calls' in (log or {}),
        'milestones': (summary or {}).get('paint') or {}, 'long_tasks': (summary or {}).get('long_tasks', []),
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


def from_cache(response: dict, traced: dict | None) -> bool:
    """Whether the body came from the browser's cache: the trace says so, or the recording holds a body
    that put no bytes on the wire."""
    if response.get('status') == 304 or (traced or {}).get('from_service_worker'):
        return False
    content = response.get('content', {})
    unsent = response.get('bodySize') == 0 and content.get('size') == 0 and bool(content.get('text'))
    return bool((traced or {}).get('from_cache')) or unsent


def weights(rows: list[dict]) -> dict:
    """The load's requests and bytes by type, and how many of each came from the browser's cache."""
    types: dict[str, dict] = {}
    for row in rows:
        found = types.setdefault(row['type'], {'requests': 0, 'cached': 0, 'bytes': 0, 'cached_bytes': 0})
        size = row['decoded'] or row['size']
        found['requests'] += 1
        found['bytes'] += size
        if row['from_cache']:
            found['cached'] += 1
            found['cached_bytes'] += size
    total = {key: sum(found[key] for found in types.values()) for key in ('requests', 'cached', 'bytes', 'cached_bytes')}
    return {'types': types, 'total': total}


def cache_status(response: dict, traced: dict | None) -> str | None:
    """How the response was served: from the browser, from a service worker, or what a CDN says of it."""
    words = []
    if response.get('status') == 304:
        words.append('revalidated (304)')
    elif (traced or {}).get('from_service_worker'):
        words.append('from a service worker')
    elif from_cache(response, traced):
        words.append('from the browser cache')
    words += edge_words(header_map(response.get('headers', [])))
    return ', '.join(words) or None


def redacted(value, name: str = ''):
    """The timeline with every address in it redacted."""
    if isinstance(value, dict):
        return {key: redacted(item, key) for key, item in value.items()}
    if isinstance(value, list):
        return [redacted(item, name) for item in value]
    return redact.url(value) if name in ('url', 'asked', 'file', 'document') and isinstance(value, str) else value


def add_evidence(evidence, found: dict, artifact: str) -> None:
    how = Counter(row['trigger']['how'] for row in found['requests'])
    counts = f"{how['observed']} triggers observed, {how['inferred']} inferred, {how[None]} unknown"
    total, warm = found['weights']['total'], found['warm_after']
    cache = f"; warm cache, {total['cached']} from it" if warm else ''
    evidence.add('rendering', kind='timeline', page=found['page'], name=found['template'], present=True,
                 value=f"{len(found['requests'])} requests: {counts}{cache}; {artifact}",
                 flags={'traced': found['traced'], **({'untraced': found['untraced']} if found['untraced'] else {}),
                        'pages': found['pages'], 'from_cache': total['cached'],
                        'cached_bytes': total['cached_bytes'], **({'warm_after': warm} if warm else {})},
                 source={'load': 'first', 'file': 'first.har'})
