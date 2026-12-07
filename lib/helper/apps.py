"""The apps the helper knows: one declaration each, lib/helper/apps/<id>.json, and nothing else says where an app
reads things. Adding an app is adding its file.

A declaration holds `name`, the app's own name; `command`, the command on PATH that tells the app is installed;
and, per kind of thing it reads (`skills`, `commands`, `agents`), where it reads it: a path from the home folder,
or `{"path": ..., "format": ...}` when the app wants a format other than the plugin's own (the formats are in
adapt.py). A kind the app does not declare is one it cannot load. An app the helper never writes to holds
`left_alone` instead: what the plan says about it. Today's installer keeps its own copy of these paths in
config/ai-clis.json until the switch.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import shutil

from .adapt import FORMATS

DECLARATIONS = Path(__file__).with_name('apps')
FIELDS = {'name', 'command', 'left_alone', *FORMATS}


@dataclass(frozen=True)
class App:
    id: str
    name: str
    command: str | None = None
    reads: tuple[tuple[str, str, str], ...] = ()  # (kind, folder from the home folder without ~/, format)
    left_alone: str | None = None


def declared():
    """{id: App} for every declaration, in id order."""
    found = {}
    for path in sorted(DECLARATIONS.glob('*.json')):
        data = json.loads(path.read_text())
        unknown = sorted(set(data) - FIELDS)
        if unknown or 'name' not in data:
            raise ValueError(f'{path}: needs "name"; unknown fields: {", ".join(unknown) or "none"}')
        if 'left_alone' in data and set(data) - {'name', 'left_alone'}:
            raise ValueError(f'{path}: an app left alone declares no command and no path')
        found[path.stem] = App(path.stem, data['name'], data.get('command'),
                               tuple(read(path, kind, data[kind]) for kind in FORMATS if kind in data),
                               data.get('left_alone'))
    return found


def read(path, kind, where):
    folder, form = (where, 'markdown') if isinstance(where, str) else (where.get('path', ''), where.get('format'))
    if not folder.startswith('~/'):
        raise ValueError(f'{path}: the path of "{kind}" must start with ~/')
    if form not in FORMATS[kind]:
        raise ValueError(f'{path}: "{kind}" takes the format {" or ".join(FORMATS[kind])}, not {form}')
    return kind, folder.removeprefix('~/'), form


def missing(named, path):
    """The named apps whose command is not on `path` (a PATH string); each asked once, an unnamed one never."""
    return [app for app in named if app.command and shutil.which(app.command, path=path) is None]
