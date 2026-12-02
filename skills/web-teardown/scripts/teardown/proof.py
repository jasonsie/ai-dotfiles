"""What the page itself proves about hydration. A bundle ships a feature's code whether or not the
app turns it on; only the server's HTML shows it at work.
"""
from __future__ import annotations

import json

from .dom import Node

CONTRACT_ID = 'ng-event-dispatch-contract'
BLOCK = 'ngb'  # Angular marks the root elements of a block it will hydrate incrementally


def blocks(server: Node) -> dict[str, list[Node]]:
    """The incrementally hydrated blocks of the server's HTML, each with its root elements."""
    found: dict[str, list[Node]] = {}
    for node in server.elements():
        if BLOCK in node.attrs:
            found.setdefault(node.attrs[BLOCK], []).append(node)
    return found


def transferred(server: Node) -> int:
    """HTTP responses in the state payload: entries holding an address, a status and headers."""
    count = 0
    for node in server.elements():
        if node.tag != 'script' or 'json' not in node.attrs.get('type', '') or not node.attrs.get('id', '').endswith('-state'):
            continue
        try:
            values = json.loads(node.raw()).values()
        except (ValueError, AttributeError):
            continue
        count += sum(1 for value in values if isinstance(value, dict) and {'u', 's', 'h'} <= value.keys())
    return count


def hydration(server: Node) -> dict[str, str]:
    """Each Angular hydration feature this page proves is on, with the proof."""
    elements = list(server.elements())
    found = {}
    if any('ngh' in node.attrs for node in elements):
        found['DOM hydration (provideClientHydration)'] = "the server HTML's ngh annotations"
    if any(node.attrs.get('id') == CONTRACT_ID or '__jsaction_bootstrap' in node.raw()
           for node in elements if node.tag == 'script'):
        found['withEventReplay'] = "the HTML's dispatch contract"
    marked = len(blocks(server))
    if marked:
        found['withIncrementalHydration'] = f"{marked} ngb block{'s' if marked != 1 else ''} in the server HTML"
    responses = transferred(server)
    if responses:
        found['withHttpTransferCache'] = f"{responses} HTTP response{'s' if responses != 1 else ''} in the state payload"
    return found


def state(name: str, proven: dict[str, str]) -> str:
    return f'on: {proven[name]}' if name in proven else 'ships'
