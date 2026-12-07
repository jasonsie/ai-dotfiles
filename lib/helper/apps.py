"""The apps the helper knows: one declaration each, lib/helper/apps/<id>.json, and nothing else says where an app
reads things. Adding an app is adding its file.

A declaration holds `name`, the app's own name; `command`, the command on PATH that tells the app is installed;
and, per kind of thing it reads, the path where it reads it, from the home folder (`skills`). An app the helper
never writes to holds `left_alone` instead: what the plan says about it. Today's installer keeps its own copy of
these paths in config/ai-clis.json until the switch.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import shutil

DECLARATIONS = Path(__file__).with_name('apps')
FIELDS = {'name', 'command', 'skills', 'left_alone'}


@dataclass(frozen=True)
class App:
    id: str
    name: str
    command: str | None = None
    skills: str | None = None       # from the home folder, without the leading ~/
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
        for key in ('skills',):
            if key in data and not data[key].startswith('~/'):
                raise ValueError(f'{path}: "{key}" must start with ~/')
        found[path.stem] = App(path.stem, data['name'], data.get('command'),
                               data['skills'].removeprefix('~/') if 'skills' in data else None,
                               data.get('left_alone'))
    return found


def missing(named, path):
    """The named apps whose command is not on `path` (a PATH string); each asked once, an unnamed one never."""
    return [app for app in named if app.command and shutil.which(app.command, path=path) is None]
