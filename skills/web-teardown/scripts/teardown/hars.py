"""A page's recorded traffic: the entries of its HARs."""
from __future__ import annotations

import json
from pathlib import Path


def entries(recording: dict | None) -> list[dict]:
    """The entries of a loaded HAR; none for a load that kept no readable one."""
    return (recording or {}).get('log', {}).get('entries', [])


def mime(part: dict | None) -> str:
    """The content type a HAR's content or postData names; '' when it is null or missing, so it reads as unknown."""
    return str((part or {}).get('mimeType') or '')


def response_mime(entry: dict) -> str:
    return mime(entry['response'].get('content'))


def page_entries(folder: Path) -> list[dict] | None:
    """The entries of a captured page's first load, from its folder; None when its HAR cannot be read."""
    try:
        return json.loads((folder / 'first.har').read_text())['log']['entries']
    except (OSError, ValueError, KeyError):
        return None
