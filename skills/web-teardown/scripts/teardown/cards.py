"""How many of each repeated structure stood before and after a step: more of them reads as infinite
scroll or "load more", a flat count under scrolling as virtualization.

The structures are the design draft's. One found on either side is counted on both, so a list that
only became long enough to count during the step still reads "2 → 8".
"""
from __future__ import annotations

from pathlib import Path

from . import dom, regions
from .design import components
from .design.site import walk


def counted(before: Path, after: Path) -> list[str]:
    """'div.card 24 → 48' per structure; none when a side kept no snapshot."""
    if not (before.is_file() and after.is_file()):
        return []
    sides = [dom.parse(path.read_text(errors='replace')) for path in (before, after)]
    samples: dict[tuple, dom.Node] = {}
    for side in sides:
        for members, _ in components.repeated(side):
            samples.setdefault(components.signature(members[0]), members[0])
    out = []
    for (tag, first_class), sample in list(samples.items())[:components.REPEATED]:
        name = f'{tag}.{regions.public_words(first_class[:40])}' if first_class else tag
        # a bare tag would count every such element, so a classless structure also matches its children
        like = components.signature if first_class else components.structure
        was, now = (sum(like(node) == like(sample) for node in walk(side)) for side in sides)
        out.append(f'{name} {was} → {now}')
    return out
