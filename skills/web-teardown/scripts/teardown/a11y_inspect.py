"""inspect a11y: a page's axe audit down to the elements, read from the private capture.

Each flagged element shows as its selector and axe's account of why it fails, redacted; its markup
stays private. Nothing of a signed-in run's pages shows: a selector can hold the person's own data.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

from . import Refusal, code_window, redact, runs
from .quoting import quoted

RULES, ELEMENTS = 20, 5  # rules shown, and elements per rule
WIDTH = 300  # characters of a selector or a summary shown
ATTRIBUTE = re.compile(r'\[([\w:-]+)([~|^$*]?=)"((?:\\.|[^"\\])*)"')
ADDRESSES = {'href', 'src', 'action', 'data-src', 'data-href', 'formaction'}


def lines(run: Path, page: dict) -> list[str]:
    notes = runs.notes(run)
    if notes.get('sign_in') or notes.get('signed_in'):
        raise Refusal("this run signed in, so no element of its pages is shown; the accessibility items count "
                      "each rule's elements")
    try:
        audit = json.loads((run / 'capture' / page['page'] / 'a11y.json').read_text())
    except (OSError, ValueError):
        audit = None
    if not audit:
        raise Refusal(f"no accessibility audit was recorded for {page['page']}")
    violations, undecided = audit.get('violations') or [], audit.get('incomplete') or []
    out = [f"accessibility of {page['page']} {redact.url(page.get('final_url') or page['url'])}: axe "
           f"{audit.get('axeVersion', '?')}, {len(violations)} rules violated, {len(undecided)} undecided"]
    rules = [('violation', rule) for rule in violations] + [('undecided', rule) for rule in undecided]
    for outcome, rule in rules[:RULES]:
        nodes = rule.get('nodes') or []
        count = rule.get('nodeCount', len(nodes))
        out.append(f"{outcome} {rule.get('id', '?')} ({rule.get('impact')}), {count} element{'s' if count != 1 else ''}: "
                   f"{rule.get('help', '')}")
        shown = []
        for node in nodes[:ELEMENTS]:
            shown += [f"  {selector(node.get('target') or [])}", f"      {clean(node.get('failureSummary') or '')}"]
        if shown:
            out += quoted('site data', shown)
        if count > min(len(nodes), ELEMENTS):
            out.append(f'  … {count - min(len(nodes), ELEMENTS)} more elements of this rule')
    if len(rules) > RULES:
        out.append(f'… {len(rules) - RULES} more rules: the accessibility items name them')
    return out


def selector(target: list) -> str:
    """axe's path to an element: one selector per frame or shadow root it passes."""
    steps = [' >>> '.join(map(str, step)) if isinstance(step, list) else str(step) for step in target]
    return clean(' >>> '.join(steps))


def clean(text: str) -> str:
    """One line with what could be a secret removed, attribute values that are typed or addresses first."""
    text = ATTRIBUTE.sub(attribute, ' '.join(text.split()))
    text = code_window.cut(text, 0, len(text), code_window.secret_spans(text))
    return text if len(text) <= WIDTH else text[:WIDTH - 1] + '…'


def attribute(found: re.Match) -> str:
    name, how, value = found.groups()
    if name.lower() == 'value' or redact.secret_param(name):
        value = redact.SECRET if value else value
    elif name.lower() in ADDRESSES:
        value = redact.url(value)
    return f'[{name}{how}"{value}"'
