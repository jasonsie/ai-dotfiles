"""What journey steps recorded of their own traffic, and their calls and socket sends in the API answer.

`step end` keeps each step's recording (step.har, with bodies) and what it sent over sockets
(sends.json, which no recording holds). A run captured before those files has no steps here.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from . import hars, redact, step_triggers
from .files import read_json
from .questions import api, endpoint_facts


@dataclass
class Step:
    id: str  # j01/s02
    folder: Path
    entries: list[dict]  # the step's recorded requests, in the HAR's shape
    address: str  # of the page when the step began

    @property
    def load(self) -> str:
        return f'journey step {self.id}'


def steps(run: Path) -> list[Step]:
    found = []
    for folder in sorted((run / 'capture/journeys').glob('j*/s*')):
        entries = [e for e in hars.entries(read_json(folder / 'step.har'))
                   if urlsplit(e['request']['url']).scheme in ('http', 'https')]
        address = (read_json(folder / 'before.json') or {}).get('url') or ''
        found.append(Step(f'{folder.parent.name}/{folder.name}', folder, entries, address))
    return found


def analyze_run(run: Path, evidence) -> None:
    """Each step's calls and sends join the API answer as load-time ones do: shapes and, through it,
    the product markers."""
    calls = evidence.state(api.QUESTION, api.Calls)
    served = None
    for step in steps(run):
        sends = read_json(step.folder / 'sends.json') or []
        missed = (read_json(step.folder / 'step.json') or {}).get('sends_missed') or {}
        if not step.entries and not sends and not missed:
            continue
        served = served or step_triggers.Steps(run)
        page = {'page': '', 'url': step.address or read_json(run / 'run.json')['url'], 'load': step.load}
        facts = endpoint_facts.Load(page, {'har': {'log': {'entries': step.entries}}})
        asked = served.found(step.folder)
        facts.triggers = {id(entry): asked(entry) for entry in step.entries if api.is_call(entry)}
        calls.add(page, {'har': {'log': {'entries': step.entries}}}, facts)
        add_sends(calls, page, sends, missed)
        evidence.replace(api.QUESTION, api.KINDS, calls.items())


def add_sends(calls: api.Calls, page: dict, sends: list[dict], missed: dict[str, int]) -> None:
    by_socket: dict[str, list[str]] = {url: [] for url in missed}
    for send in sends:
        by_socket.setdefault(str(send.get('url', '')), []).append(str(send.get('data', '')))
    for url, messages in by_socket.items():
        address = redact.url(url)
        if address not in calls.sockets:
            calls.socket({'url': url}, page)
            calls.sockets[address]['source'] = {'load': page['load'], 'file': 'sends.json'}
        found = calls.sockets[address]
        found['step_sent'] = found.get('step_sent', 0) + len(messages)
        found['step_missed'] = found.get('step_missed', 0) + missed.get(url, 0)
        calls.shapes({'shapes': found.setdefault('step_shapes', [])}, messages)
