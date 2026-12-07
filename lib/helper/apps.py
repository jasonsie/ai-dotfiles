"""The apps the helper knows: one declaration each, lib/helper/apps/<id>.json, and nothing else says where an app
reads things. Adding an app is adding its file.

A declaration holds `name`, the app's own name; `command`, the command on PATH that tells the app is installed;
and, per kind of thing it reads (`skills`, `commands`, `agents`), where it reads it: a path from the home folder,
or `{"path": ..., "format": ...}` when the app wants a format other than the plugin's own (the formats are in
adapt.py). `rules` is the path of its global rules file, which gets the person's rules.md; `settings`, of
its settings file (format json, the default, or toml), which gets config.json's settings keys. A kind the app does
not declare is one it cannot load. An app the helper never writes to holds `left_alone` instead: what the plan
says about it. Today's installer keeps its own copy of these paths in
config/ai-clis.json until the switch.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import shutil
from typing import NamedTuple

from .adapt import FORMATS

DECLARATIONS = Path(__file__).with_name('apps')
KINDS = {**FORMATS, 'rules': ('markdown',), 'settings': ('json', 'toml')}
FIELDS = {'name', 'command', 'left_alone', *KINDS}


class Read(NamedTuple):
    """Where an app reads one kind of thing, and in which format."""
    kind: str
    path: str  # from the home folder, without the leading ~/: a folder, or for rules and settings the file
    format: str


@dataclass(frozen=True)
class App:
    id: str
    name: str
    command: str | None = None
    reads: tuple[Read, ...] = ()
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
                               tuple(where_it_reads(path, kind, data[kind]) for kind in KINDS if kind in data),
                               data.get('left_alone'))
    return found


def where_it_reads(path, kind, where):
    folder, form = (where, KINDS[kind][0]) if isinstance(where, str) else (where.get('path', ''), where.get('format'))
    if not folder.startswith('~/'):
        raise ValueError(f'{path}: the path of "{kind}" must start with ~/')
    if form not in KINDS[kind]:
        raise ValueError(f'{path}: "{kind}" takes the format {" or ".join(KINDS[kind])}, not {form}')
    return Read(kind, folder.removeprefix('~/'), form)


def missing(named, path):
    """The named apps whose command is not on `path` (a PATH string); each asked once, an unnamed one never."""
    return [app for app in named if app.command and shutil.which(app.command, path=path) is None]
