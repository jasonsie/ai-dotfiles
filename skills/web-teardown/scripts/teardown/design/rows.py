"""A draft row and how it is written: its citations, its basis and its Markdown cell."""
from __future__ import annotations

from .site import ANCHORS, IDS

OBSERVED, INFERRED = 'observed', 'inferred'


class Cited:
    """What a row rests on: evidence ids and anchors, and whether it was observed or inferred."""

    def __init__(self):
        self.evidence: list[str] = []
        self.anchors: list[str] = []
        self.basis = INFERRED
        self.why: list[str] = []  # what an inference reads

    def cite(self, evidence=(), anchors=(), basis: str = INFERRED, why: str | None = None) -> None:
        for known, new, limit in ((self.evidence, evidence, IDS), (self.anchors, anchors, ANCHORS)):
            known += [x for x in new if x and x not in known][:max(limit - len(known), 0)]
        if basis == OBSERVED:
            self.basis = OBSERVED
        elif why and why not in self.why and len(self.why) < 3:
            self.why.append(why)

    def data(self) -> dict:
        found = {'basis': self.basis, 'evidence': self.evidence, 'anchors': self.anchors}
        if self.basis == INFERRED:
            found['inferred_from'] = '; '.join(self.why) or 'what the capture shows'
        return found


def basis_cell(row: dict) -> str:
    return row['basis'] if row['basis'] == OBSERVED else f"{INFERRED} from {row['inferred_from']}"


def where_cell(row: dict) -> str:
    return '; '.join(filter(None, [', '.join(row['evidence']), '; '.join(row['anchors'])]))


def listed(values: list[str], limit: int = 4) -> str:
    shown = ', '.join(values[:limit])
    return shown + (f' +{len(values) - limit}' if len(values) > limit else '')


def cell(value) -> str:
    return str('' if value is None else value).replace('|', '\\|').replace('\n', ' ')


def table(head: tuple, rows: list) -> list[str]:
    lines = ['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)]
    return lines + ['| ' + ' | '.join(map(cell, row)) + ' |' for row in rows] + ['']
