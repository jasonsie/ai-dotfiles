"""How many of each repeated structure stood before and after a step: more of them reads as infinite
scroll or "load more", a flat count under scrolling as virtualization.

The structures are the design draft's. One found on either side is counted on both, so a list that
only became long enough to count during the step still reads "2 → 8".

A structure is counted as the draft finds it: elements alike in tag, first class and child tags, under
a parent of one tag and first class. A first class alone ("relative", "flex") is shared by unrelated
elements all over a page styled by utility classes, so two structures may share a name.
"""
from __future__ import annotations

from collections import Counter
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
            for member in members:  # one name may gather sibling groups from several places
                samples.setdefault(among_siblings(member), member)
    counts = [Counter(among_siblings(node) for node in walk(side)) for side in sides]
    out = []
    for key, sample in list(samples.items())[:components.REPEATED]:
        tag, first_class = components.signature(sample)
        name = f'{tag}.{regions.public_words(first_class[:40])}' if first_class else tag
        out.append(f'{name} {counts[0][key]} → {counts[1][key]}')
    return out


def among_siblings(node: dom.Node) -> tuple:
    """What a structure's members share: their own tag, first class and child tags, and their parent's
    tag and first class."""
    return components.structure(node), components.signature(node.parent) if node.parent is not None else None
