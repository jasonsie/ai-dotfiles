"""Reading what a run kept."""
from __future__ import annotations

import json
from pathlib import Path


def read_json(path: Path):
    """The file's JSON; None when it is missing or cannot be read."""
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None
