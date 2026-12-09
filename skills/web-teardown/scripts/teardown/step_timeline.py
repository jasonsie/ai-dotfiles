"""The timeline of each journey step: every request of its recording, with what asked for it.

A step is not traced: a trigger is the recorder's stack for a call, else where the address is
written in what the page, and the journey's earlier steps, had loaded (inferred). One file per
step, anatomy/steps/<journey>-<step>/timeline.json in the run's private folder; `inspect timeline`
and `inspect why` read it. Beside it, scripts.json holds the deferred blocks of the scripts the step
loaded, for `inspect code`.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import dom, hars, redact, script_roles, step_traffic, timeline
from .files import read_json
from .paths import private_folder
from .questions.security_headers import asked_document
from .triggers import Attribution, Served, moment

VIEWS = 'anatomy/steps'


def analyze_run(run: Path, evidence) -> None:
    pages = read_json(run / 'capture/pages.json') or []
    earlier: dict[str, list[dict]] = {}  # journey: what its steps so far loaded
    for step in step_traffic.steps(run):
        before = earlier.setdefault(step.id.split('/')[0], [])
        page = continued(pages, step.address)
        loaded = hars.page_entries(run / 'capture' / page['page']) or [] if page else []
        document = asked_document(loaded, page) if page else None
        if step.entries and document is not None:
            found = {'step': step.id, 'label': json.loads((step.folder / 'step.json').read_text())['label'],
                     'page': page['page'], 'document': document['request']['url'],
                     'requests': rows(loaded + before, step, document)}
            folder = private_folder(run / VIEWS / step.id.replace('/', '-'))
            (folder / 'timeline.json').write_text(json.dumps(timeline.redacted(found), indent=1, ensure_ascii=False) + '\n')
            blocks = {'scripts': deferred(loaded + before, step, document)}
            (folder / 'scripts.json').write_text(json.dumps(blocks, indent=1, ensure_ascii=False) + '\n')
        before += step.entries


def deferred(loaded: list[dict], step: step_traffic.Step, document: dict) -> list[dict]:
    """The deferred blocks of the scripts the step loaded. Read together with what was loaded before:
    a chunk may import the defer instruction from a script of the first load."""
    new = {redact.url(e['request']['url']) for e in step.entries} - {redact.url(e['request']['url']) for e in loaded}
    server = dom.parse(document['response'].get('content', {}).get('text') or '')
    roles = script_roles.roles(document['request']['url'], loaded + step.entries, server, dom.parse(''))
    return [{key: script[key] for key in ('name', 'url', 'deferred')}
            for script in roles if script['url'] in new and script['deferred']]


def continued(pages: list[dict], address: str) -> dict | None:
    """The captured page the step began on, else the first one."""
    wanted = redact.url(address).split('?', 1)[0]
    return next((page for page in pages for known in (page.get('final_url'), page['url'])
                 if known and redact.url(known).split('?', 1)[0] == wanted), pages[0] if pages else None)


def rows(loaded: list[dict], step: step_traffic.Step, document: dict) -> list[dict]:
    attribution = Attribution(Served(loaded + step.entries, document), None, read_json(step.folder / 'calls.json') or [])
    began = min(moment(e) for e in step.entries)
    found = []
    for entry in sorted(step.entries, key=moment):
        kind, _, asked, written = attribution.ask(entry)
        size = entry['response'].get('content', {}).get('size')
        found.append({'url': entry['request']['url'], 'method': entry['request']['method'], 'type': kind,
                      'status': entry['response'].get('status'), 'start_ms': round((moment(entry) - began) * 1000),
                      'size': size if isinstance(size, int) and size > 0 else 0,
                      'decoded': timeline.decoded_size(entry, {}), 'trigger': asked, 'named': written})
    return [{'n': n, **row} for n, row in enumerate(found, 1)]


def views(run: Path) -> list[dict]:
    """The analyzed steps' timelines, in the order they were taken."""
    return [found for path in sorted((run / VIEWS).glob('*/timeline.json')) if (found := read_json(path))]
