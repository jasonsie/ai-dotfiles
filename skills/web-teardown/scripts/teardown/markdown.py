"""The Markdown the reports share."""
from __future__ import annotations


def cell(value) -> str:
    """A value as one table cell holds it."""
    return str('' if value is None else value).replace('|', '\\|').replace('\n', ' ')


def table(head: tuple, rows: list) -> list[str]:
    lines = ['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)]
    return lines + ['| ' + ' | '.join(map(cell, row)) + ' |' for row in rows] + ['']
