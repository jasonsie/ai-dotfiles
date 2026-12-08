"""What asked for a journey step's calls: the page recorder's stacks that `step end` kept, matched to
the step's request log. A request the recorder did not log has no trigger: a step is not traced.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from . import hars
from .callers import Callers
from .files import read_json
from .questions.code import scripts
from .questions.endpoint_facts import described, origin
from .questions.security_headers import main_document
from .triggers import CALLS, body, key, recorded


class Steps:
    """The run's served scripts, for telling a library's frames apart in any step."""

    def __init__(self, run: Path):
        served: dict[str, str] = {}
        for page in read_json(run / 'capture/pages.json') or []:
            entries = hars.page_entries(run / 'capture' / page['page']) or []
            document = main_document(entries, page)
            for entry in [*scripts(entries), *([document] if document else [])]:
                served.setdefault(entry['request']['url'], body(entry))
        for step in sorted((run / 'capture/journeys').glob('j*/s*')):  # chunks a step loaded
            for entry in scripts(hars.entries(read_json(step / 'step.har'))):
                served.setdefault(entry['request']['url'], body(entry))
        self.callers = Callers(served)

    def triggers(self, folder: Path, page_address: str):
        """A function that gives each request-log item of the step, asked in order, its trigger in words."""
        asked = self.found(folder)
        return lambda entry: described(asked(entry), origin(page_address))

    def found(self, folder: Path):
        """The same, as the recorded trigger itself; None when the recorder logged no such call."""
        queues = defaultdict(list)
        for call in read_json(folder / 'calls.json') or []:
            queues[(call.get('type'), *key(call.get('method') or 'GET', str(call.get('url'))))].append(call)

        def asked(entry: dict) -> str:
            request = entry['request']
            kind = CALLS.get(str(entry.get('_resourceType', '')).lower())
            queue = queues.get((kind, *key(request['method'], request['url'])))
            return recorded(queue.pop(0), self.callers) if queue else None

        return asked
