"""analyze: a run's capture turned into numbered evidence, secrets removed.

It reads only the run's capture folder, so a capture can be analyzed again, by a newer analyzer
too, while it is kept. The JSON evidence stays in the run folder for the agent; the Markdown goes
to the report folder, beside the report the agent writes from it.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import (Refusal, addresses, anatomy, checks, design, fingerprints, layouts, openapi, page_extras, redact, runs,
               step_timeline, step_traffic, timeline, tools)
from .evidence import Evidence
from .files import read_json
from .paths import state_root
from .questions import (accessibility, api, authentication, caching, code, data_flow, design_system, flows,
                        images, internationalization, readiness, rendering, routing, security_headers, seo, stack,
                        subresources)

ANALYZERS = (rendering, readiness, images, security_headers, subresources, accessibility, stack, api, code, data_flow,
             caching, seo,
             internationalization, design_system, authentication)  # the last four read stack and code items
RUN_ANALYZERS = (step_traffic, page_extras, flows, routing, checks, data_flow, caching, seo, authentication, accessibility,
                 timeline, step_timeline, anatomy)


def analyze(run_name: str | None) -> int:
    run = state_root() / 'runs' / run_name if run_name else runs.require_current()
    if not (run / 'run.json').is_file():
        raise Refusal(f'no run named {run_name}')
    pages_path = run / 'capture/pages.json'
    if not pages_path.is_file():
        raise Refusal('nothing captured yet: run `web-teardown capture` first')
    notes = runs.notes(run)
    pages = json.loads(pages_path.read_text())
    evidence = Evidence()
    for page in pages:
        folder = run / 'capture' / page['page']
        rendered = folder / 'rendered.html'
        files = {'har': read_json(folder / 'first.har'), 'cookies': read_json(folder / 'cookies.json'),
                 'rendered': text(rendered), 'react_tree': text(folder / 'react-tree.txt'),
                 'suspense': text(folder / 'suspense.md'), 'vitals': read_json(folder / 'vitals.json'),
                 'a11y': read_json(folder / 'a11y.json'), 'storage': read_json(folder / 'storage.json'),
                 'globals': read_json(folder / 'globals.json'),
                 'page_log': read_json(folder / 'page-log.json'), 'second_har': read_json(folder / 'second.har'),
                 'trace': read_json(folder / 'trace-summary.json'), 'keyboard': read_json(folder / 'keyboard.json'),
                 'cache_state': read_json(folder / 'cache-state.json'),
                 'maps': [{**m, 'map': read_json(folder / m['file'])} for m in read_json(folder / 'maps.json') or []
                          if m.get('file')]}
        for analyzer in ANALYZERS:
            analyzer.analyze(page, files, evidence)
    for analyzer in RUN_ANALYZERS:
        analyzer.analyze_run(run, evidence)
    summary = {
        'run': notes['run'], 'url': redact.url(notes['url']), 'host': notes['host'], 'started': notes['started'],
        'signed_in': notes.get('signed_in', False), 'extra_checks': notes.get('extra_checks', False),
        'focus': redact.text(notes['focus']) if notes.get('focus') else None,
        'tools': {**notes.get('tools', {}), **fingerprints.matched_at(tools.receipt())}, 'planned_journeys': notes.get('planned_journeys', []),
        'journeys': [{'id': j['id'], 'name': j['name'], 'steps': j['steps']} for j in notes.get('journeys', [])],
        'pages': [{'page': p['page'], 'url': redact.url(p['url']),
                   'final_url': redact.url(p.get('final_url') or p['url']),
                   'problems': [redact.text(problem) for problem in p.get('problems', [])],
                   **({'redirected': True} if addresses.moved(p) else {}),
                   **({'warm_after': p['warm_after']} if p.get('warm_after') else {})} for p in pages],
    }
    summary['templates'] = [{**found, 'pages': [p['page'] for p in found['pages']]}
                            for found in layouts.grouped(run, pages)]
    evidence.merge({found['template']: found['pages'] for found in summary['templates']})
    report = Path(notes['report_dir'])
    questions = evidence.write(run / 'evidence.json', report / 'evidence.md', summary)
    total = sum(len(items) for items in questions.values())
    print(f"evidence: {total} items ({', '.join(f'{key} {len(items)}' for key, items in questions.items())})")
    print(f"  for the agent: {run / 'evidence.json'}")
    print(f"  for the report: {report / 'evidence.md'}")
    print(openapi.write(run, report, pages, notes['host']))
    print(design.write(run, report, questions, notes))
    print('next: write report.md in the report folder from this evidence, as the skill says')
    return 0


def text(path: Path) -> str | None:
    return path.read_text(errors='replace') if path.is_file() else None
