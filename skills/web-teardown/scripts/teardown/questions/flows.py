"""Flows: each journey the run walked, as its steps, each with the requests it caused and the change it made.

A step's change: how the page moved (a full load, a client-side History API navigation, or none),
its address and title before and after, the text the page gained or lost, the cookies and storage
keys added or removed (names only), and the API calls and other requests it caused.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit

from .. import cards, redact, step_triggers, walls
from ..files import read_json
from . import api

QUESTION = 'flows'
TRIGGERS_SHOWN = 8


def analyze_run(run: Path, evidence) -> None:
    for page in read_json(run / 'capture/pages.json') or []:
        found = read_json(run / 'capture' / page['page'] / 'wall.json')
        if found:
            add_wall(evidence, found, 'was up after the load', page=page['page'], name='sign-in wall',
                     source={'load': 'first', 'file': 'wall.json'})
    root = run / 'capture/journeys'
    served = step_triggers.Steps(run) if root.is_dir() else None
    for folder in sorted(root.glob('j*')) if root.is_dir() else []:
        steps = [read(step) for step in sorted(folder.glob('s*')) if (step / 'after.json').is_file()]
        if not steps:
            continue
        own = urlsplit(steps[0]['before'].get('url') or '').hostname or ''
        visited = []
        for step in steps:
            for address in (step['before'].get('url'), step['after'].get('url')):
                if address and short(address, own) not in visited:
                    visited.append(short(address, own))
        changes = [{**change(step, own), 'triggers': triggers(step, own, served)} for step in steps]
        blocked = [step['record']['step'] for step in steps if step['after'].get('wall')]
        evidence.add(QUESTION, kind='journey', page='', name=f"{folder.name} {steps[0]['record']['name']}", present=True,
                     value=f'{len(steps)} steps: ' + ' → '.join(step['record']['label'] for step in steps),
                     flags={'pages': visited, 'requests': sum(c['requests'] for c in changes),
                            'api calls': sum(len(c['api']) for c in changes),
                            **({'blocked by sign-in': blocked} if blocked else {})},
                     source={'load': f'journey {folder.name}', 'file': 'step.json'})
        for step, found in zip(steps, changes):
            evidence.add(QUESTION, kind='step', page='', name=f"{step['record']['step']} {step['record']['label']}",
                         present=True, value=found.pop('summary'), flags=found,
                         source={'load': f"journey step {step['record']['step']}", 'file': 'requests.json'})
            wall = step['after'].get('wall')
            if wall:
                when = 'was already up when the step began' if step['before'].get('wall') else 'appeared during the step'
                add_wall(evidence, wall, when, page='', name=f"{step['record']['step']} {step['record']['label']}",
                         source={'load': f"journey step {step['record']['step']}", 'file': 'after.json'})


def add_wall(evidence, found: dict, when: str, **item) -> None:
    evidence.add(QUESTION, kind='wall', present=True, flags=walls.flags(found),
                 value=f'blocked by sign-in: a dialog with a sign-in form {when} ({walls.blocking(found)})', **item)


def read(folder: Path) -> dict:
    load = lambda name: json.loads((folder / name).read_text()) if (folder / name).is_file() else {}  # noqa: E731
    return {'folder': folder, 'record': load('step.json'), 'before': load('before.json'), 'after': load('after.json'),
            'requests': load('requests.json') or []}


def short(address: str, own: str) -> str:
    """An address on the site as its path and query; elsewhere in full; redacted either way."""
    parts = urlsplit(redact.url(address or ''))
    if parts.hostname != own:
        return redact.url(address or '')
    return (parts.path or '/') + (f'?{parts.query}' if parts.query else '')


def change(step: dict, own: str) -> dict:
    before, after, requests = step['before'], step['after'], step['requests']
    url_before, url_after = before.get('url') or '', after.get('url') or ''
    if before.get('origin') and after.get('origin') and before['origin'] != after['origin']:
        moved, history = 'full load', after.get('nav') or []
    else:
        history = (after.get('nav') or [])[len(before.get('nav') or []):]
        kinds = ', '.join(sorted({str(entry.get('type')) for entry in history}))
        moved = f'client-side ({kinds})' if history else 'address change' if url_before != url_after else 'none'
    entries = [entry(found) for found in requests]
    calls = [e for e in entries if api.is_call(e)]
    labels = []
    for found in calls:
        if not api.is_telemetry(found) and label(found, own) not in labels:
            labels.append(label(found, own))
    beacons = sum(1 for found in calls if api.is_telemetry(found))
    gained = lambda key: sorted(set(after.get(key) or []) - set(before.get(key) or []))  # noqa: E731
    lost = lambda key: sorted(set(before.get(key) or []) - set(after.get(key) or []))  # noqa: E731
    stored = [f'{area}: {key}' for area in ('local', 'session') for key in gained(area)]
    unstored = [f'{area}: {key}' for area in ('local', 'session') for key in lost(area)]
    text = (after.get('text') or 0) - (before.get('text') or 0)
    title = f"{before.get('title')} → {after.get('title')}" if before.get('title') != after.get('title') else None
    parts = [moved]
    if after.get('wall'):
        parts.insert(0, 'blocked by sign-in')
    if url_before != url_after:
        parts.append(f'{short(url_before, own)} → {short(url_after, own)}')
    parts.append(f"{len(labels)} API call{'s' if len(labels) != 1 else ''}, {len(requests)} requests")
    if gained('cookies') or stored:
        parts.append(f"+{len(gained('cookies'))} cookies, +{len(stored)} storage keys")
    counts = cards.changes(before.get('cards'), after.get('cards'))
    grew = [f'{name} {was} → {now}' for name, was, now in counts if was != now]
    if grew:
        parts.append(f"cards: {', '.join(grew[:3])}")
    return {'cards': [f'{name} {was} → {now}' for name, was, now in counts] or None,
            'summary': '; '.join(parts), 'by': step['record'].get('by'), 'navigation': moved,
            'from': short(url_before, own), 'to': short(url_after, own), 'title': title, 'requests': len(requests),
            'documents': sum(1 for e in entries if e['_resourceType'] == 'Document'), 'api': labels,
            'telemetry': beacons or None, 'cookies added': gained('cookies') or None,
            'cookies removed': lost('cookies') or None, 'storage added': stored or None,
            'storage removed': unstored or None, 'text change': f'{text:+,} characters' if text else None,
            'history': [f"{entry.get('type')} {short(str(entry.get('url', '')), own)}" for entry in history][:6] or None}


def triggers(step: dict, own: str, served) -> list[str] | None:
    """Each of the step's API calls with what asked for it."""
    asked = served.triggers(step['folder'], step['before'].get('url') or '')
    out = []
    for found in (entry(logged) for logged in step['requests']):
        if api.is_call(found):
            words = asked(found)  # every call takes its own recorded stack, in order, telemetry too
            if not api.is_telemetry(found) and f'{label(found, own)}: {words}' not in out:
                out.append(f'{label(found, own)}: {words}')
    return out[:TRIGGERS_SHOWN] or None


def entry(found: dict) -> dict:
    """A request-log item in the HAR entry's shape, so the API answer's rules apply to it."""
    headers = lambda values: [{'name': k, 'value': str(v)} for k, v in (values or {}).items()]  # noqa: E731
    return {'_resourceType': found.get('resourceType', ''),
            'request': {'method': found.get('method', 'GET'), 'url': found.get('url', ''), 'headers': headers(found.get('headers'))},
            'response': {'status': found.get('status'), 'headers': headers(found.get('responseHeaders')),
                         'content': {'mimeType': found.get('mimeType') or ''}}}


def label(found: dict, own: str) -> str:
    parts = urlsplit(found['request']['url'])
    host = '' if parts.hostname == own else parts.hostname or ''
    kind = api.style(found)
    if kind == 'REST':
        return f"{found['request']['method']} {host}{api.template(parts.path)}"
    return f"{found['request']['method']} {host}{parts.path} ({kind})"
