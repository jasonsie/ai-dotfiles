"""inspect's views of a journey step: its timeline, and the chain from a request only a step made."""
from __future__ import annotations

import re

from . import Refusal, inspect, redact, step_timeline, timeline_report

STEP = re.compile(r'j\d+/s\d+')


def timeline_lines(analyzed, step: str) -> list[str]:
    views = step_timeline.views(analyzed.run)
    found = next((view for view in views if view['step'] == step), None)
    if found is None:
        listed = ', '.join(view['step'] for view in views) or 'none (run `web-teardown analyze` after the steps)'
        raise Refusal(f'no recorded requests for step {step}; steps with a timeline: {listed}')
    shown = lambda address: timeline_report.short(address, found['document'])  # noqa: E731
    return [f"timeline of journey step {step} '{redact.text(found['label'])}', taken on {found['page']}; "
            'times from its first request',
            f"{len(found['requests'])} requests; not traced: every trigger but a recorded call is inferred",
            *inspect.some([inspect.request_line(row, shown) for row in found['requests']], inspect.REQUESTS, 'requests',
                          'the step is not in the report folder; name one with `inspect why`')]


def why(analyzed, argument: str, templates: set[str]) -> list[str]:
    """The chain of a request only a journey step made: through the step, the journey's earlier ones and
    the load they continued from."""
    earlier: dict[str, list[dict]] = {}
    for view in step_timeline.views(analyzed.run):
        before = earlier.setdefault(view['step'].split('/')[0], [])
        matched = inspect.named(argument, [row['url'] for row in view['requests']])
        template, first = analyzed.resolve(view['page'])
        if matched and template in templates:
            load = analyzed.view(first['page'], 'timeline')
            rows = [{**row, 'n': n} for n, row in enumerate(load['requests'] + before + view['requests'], 1)]
            other = '' if first['page'] == view['page'] else f"; the chain starts from the first load of {first['page']}"
            return [f"why {timeline_report.short(matched[0], '')}",
                    f"journey step {view['step']}, taken on {view['page']}, template {template}{other}",
                    *inspect.chain({**load, 'requests': rows}, analyzed.view(first['page'], 'document'), matched[0])]
        before += view['requests']
    return []
