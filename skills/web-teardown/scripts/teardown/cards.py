"""Card counts: how many of each repeated structure a page holds, at one moment of a journey.

The structures are the design draft's (design/components.py). Only names and counts are kept: the
page's HTML is read and dropped, since a step can follow typing, which a framework may mirror into
the markup.
"""
from __future__ import annotations

from collections import Counter
import json

from . import browser, dom
from .design.components import repeated_groups, signature, structure_name
from .design.site import walk

SHOWN = 8
KEPT = 500  # names stored per moment, the most numerous first


def snapshot(run) -> dict | None:
    answer = browser.run(run, ['--json', 'eval', 'document.documentElement.outerHTML'])
    try:
        return counted(dom.parse(json.loads(answer.stdout)['data']['result']))
    except (ValueError, KeyError, TypeError):
        return None


def counted(root: dom.Node) -> dict:
    """`counts`: each tag and class by its name; `repeated`: the names that make a structure here. A name
    that makes none counts its largest set of siblings, so a list can be followed from its first items."""
    counts: Counter = Counter()
    for parent in [root, *walk(root)]:
        siblings = Counter()
        first: dict[tuple, dom.Node] = {}
        for child in parent.children:
            if isinstance(child, dom.Node):
                siblings[signature(child)] += 1
                first.setdefault(signature(child), child)
        for key, number in siblings.items():
            name = structure_name(first[key])
            counts[name] = max(counts[name], number)
    repeated = []
    for members, _ in repeated_groups(root):
        name = structure_name(members[0])
        counts[name] = len(members)
        repeated.append(name)
    kept = {**{name: counts[name] for name in repeated}, **dict(counts.most_common(KEPT))}
    return {'counts': kept, 'repeated': list(dict.fromkeys(repeated))}


def changes(before: dict | None, after: dict | None) -> list[tuple[str, int, int]]:
    """(name, count before, count after) of the structures repeated at either moment."""
    if not before or not after:
        return []
    names = dict.fromkeys([*after['repeated'], *before['repeated']])
    return [(name, before['counts'].get(name, 0), after['counts'].get(name, 0)) for name in names][:SHOWN]
