"""A page's recorded traffic: the entries of its HARs."""
from __future__ import annotations

import json
from pathlib import Path


def entries(recording: dict | None) -> list[dict]:
    """The entries of a loaded HAR; none for a load that kept no readable one."""
    return (recording or {}).get('log', {}).get('entries', [])


def page_entries(folder: Path, load: str = 'first') -> list[dict] | None:
    """The entries of one load of a captured page, from its folder; None when its HAR cannot be read."""
    try:
        return json.loads((folder / f'{load}.har').read_text())['log']['entries']
    except (OSError, ValueError, KeyError):
        return None
