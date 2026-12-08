"""Whether each page's first load was measured: a load with no trace says so, with the reason."""
from __future__ import annotations

from .. import trace

QUESTION = 'rendering'


def analyze(page: dict, capture: dict, evidence) -> None:
    def add(kind, name, **item):
        evidence.add(QUESTION, kind=kind, page=page['page'], name=name, present=True, **item)

    untraced = trace.why_missing(page, capture.get('trace'))
    if untraced:
        add('trace', 'load trace', value=f'not traced: {untraced}; its triggers are inferred, not measured',
            flags={'traced': False}, source={'load': 'first', 'file': 'pages.json'})
