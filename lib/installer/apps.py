"""The apps the installer knows: one declaration each, lib/installer/apps/<id>.json, and nothing else says where an app
reads things. Adding an app is adding its file.

A declaration holds `name`, the app's own name; `command`, the command on PATH that tells the app is installed;
and, per kind of thing it reads (`skills`, `commands`, `agents`), where it reads it: a path from the home folder,
or `{"path": ..., "format": ...}` when the app wants a format other than the plugin's own (the formats are in
adapt.py). `agents` may add `names`, the pattern a persona's name must match for the app to take it, and `unnamed_tools: "all"` when its docs
give a persona that names no tools every tool. `rules` is the path of its global rules file, which gets the person's rules.md; `settings`, of its
settings file (format json, the default, or toml), which gets config.json's settings keys. `mcp` says where it
keeps MCP servers (`path`, `format`, `key`) and, when it has them, the `add` and `remove` commands, with `{name}`,
`{command}` and `{args}` filled in per server, and `"no_underscore": true` when its docs advise against `_` in a server name. `hooks` names its hook file and the id the door knows it by, `extensions`, for an app with no hook file, the folder it loads extension files from and that id;
`feature_settings`, the settings keys a core feature adds, per feature. A kind the app does not declare is one
it cannot load. `home` lists the files a person writes for the app (a path from the home folder, a file or a
folder), which `init` copies into the person's `home/`; the run never writes them for the app. An app the installer
never writes to holds `left_alone` instead: what the plan says about it.

For the plan's guards (guards.py): `rules_override`, the `file` that beside the rules file hides it, when it has content
or, with `empty_hides`, even when empty; `folder`, the `variable` that moves the app's folder and the `path` the installer writes; `default_scope`,
for an app whose settings name a default and the ones it offers, the three settings keys `provider`, `name` and
`within`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import shutil
from typing import NamedTuple

from .adapt import FORMATS

DECLARATIONS = Path(__file__).with_name('apps')
KINDS = {**FORMATS, 'rules': ('markdown',), 'settings': ('json', 'toml')}
FIELDS = {'name', 'command', 'left_alone', 'mcp', 'hooks', 'extensions', 'feature_settings', 'home',
          'rules_override', 'folder', 'default_scope', *KINDS}


class Read(NamedTuple):
    """Where an app reads one kind of thing, and in which format."""
    kind: str
    path: str  # from the home folder, without the leading ~/: a folder, or for rules and settings the file
    format: str


class Mcp(NamedTuple):
    """Where an app keeps its MCP servers, and the commands that add and remove one (none: its file is written)."""
    path: str
    format: str
    key: str
    add: tuple[str, ...] = ()
    remove: tuple[str, ...] = ()
    no_underscore: bool = False  # its docs advise against `_` in a server name


class Hooks(NamedTuple):
    """An app's hook file, and the id the door knows it by (`ai-dotfiles hook <kind> --cli <cli>`)."""
    path: str
    cli: str


class Folder(NamedTuple):
    """The environment variable that moves an app's folder, and the folder the installer writes."""
    variable: str
    path: str  # from the home folder


class Override(NamedTuple):
    """The file that, beside an app's rules file, hides it."""
    file: str
    empty_hides: bool = False  # the app takes the first such file there, not the first with content


class DefaultScope(NamedTuple):
    """The settings keys of a default model and of the patterns that say which models the app offers."""
    provider: str
    name: str
    within: str


@dataclass(frozen=True)
class App:
    id: str
    name: str
    command: str | None = None
    reads: tuple[Read, ...] = ()
    left_alone: str | None = None
    mcp: Mcp | None = None
    hooks: Hooks | None = None
    extensions: Hooks | None = None  # the folder it loads extension files from, where it has no hook file
    feature_settings: dict = field(default_factory=dict)  # {core feature: {settings key: value}}
    home: tuple[str, ...] = ()  # the files a person writes for it, from the home folder: what init copies
    persona_names: str = ''  # the pattern a persona's name must match; '' takes any
    all_tools: bool = False  # a persona that names no tools gets every one
    rules_override: Override | None = None
    folder: Folder | None = None
    default_scope: DefaultScope | None = None

    @property
    def takes_plugins(self):
        """Whether it reads a kind a plugin or rules.md brings; an app with only `home` files does not."""
        return any(where.kind in (*FORMATS, 'rules') for where in self.reads)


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
                               data.get('left_alone'), mcp_of(path, data.get('mcp')), hooks_of(path, data.get('hooks')),
                               hooks_of(path, data.get('extensions'), 'extensions'),
                               data.get('feature_settings', {}), home_of(path, data.get('home', [])),
                               names_of(path, data.get('agents')), all_tools_of(path, data.get('agents')),
                               override_of(path, data.get('rules_override')), folder_of(path, data.get('folder')),
                               default_scope_of(path, data.get('default_scope'), data.get('settings')))
    return found


def where_it_reads(path, kind, where):
    folder, form = (where, KINDS[kind][0]) if isinstance(where, str) else (where.get('path', ''), where.get('format'))
    if not folder.startswith('~/'):
        raise ValueError(f'{path}: the path of "{kind}" must start with ~/')
    if form not in KINDS[kind]:
        raise ValueError(f'{path}: "{kind}" takes the format {" or ".join(KINDS[kind])}, not {form}')
    return Read(kind, folder.removeprefix('~/'), form)


def names_of(path, agents):
    pattern = agents.get('names', '') if isinstance(agents, dict) else ''
    try:
        re.compile(pattern)
    except (re.error, TypeError):
        raise ValueError(f'{path}: "names" of "agents" is not a pattern') from None
    return pattern


def all_tools_of(path, agents):
    value = agents.get('unnamed_tools') if isinstance(agents, dict) else None
    if value not in (None, 'all'):
        raise ValueError(f'{path}: "unnamed_tools" of "agents" is "all" or left out')
    return value == 'all'


def home_of(path, home):
    if not isinstance(home, list) or not all(isinstance(each, str) and each.startswith('~/') for each in home):
        raise ValueError(f'{path}: "home" is a list of paths that start with ~/')
    return tuple(each.removeprefix('~/') for each in home)


def folder_of(path, folder):
    if folder is None:
        return None
    if set(folder) != {'variable', 'path'} or not str(folder['path']).startswith('~/'):
        raise ValueError(f'{path}: "folder" holds variable and path (~/...)')
    return Folder(folder['variable'], folder['path'].removeprefix('~/'))


def override_of(path, override):
    if override is None:
        return None
    if set(override) - set(Override._fields) or not override.get('file'):
        raise ValueError(f'{path}: "rules_override" holds file and, optionally, empty_hides')
    return Override(**override)


def default_scope_of(path, scope, settings):
    if scope is None:
        return None
    if set(scope) != set(DefaultScope._fields):
        raise ValueError(f'{path}: "default_scope" holds {", ".join(DefaultScope._fields)}')
    if not settings or isinstance(settings, dict) and settings.get('format', 'json') != 'json':
        raise ValueError(f'{path}: "default_scope" needs "settings" in the format json')
    return DefaultScope(**scope)


def mcp_of(path, mcp):
    if mcp is None:
        return None
    if (set(mcp) - {'path', 'format', 'key', 'add', 'remove', 'no_underscore'} or not str(mcp.get('path', '')).startswith('~/')
            or mcp.get('format') not in ('json', 'toml') or not mcp.get('key')
            or bool(mcp.get('add')) != bool(mcp.get('remove'))):
        raise ValueError(f'{path}: "mcp" holds path (~/...), format (json or toml), key, and add and remove or neither')
    return Mcp(mcp['path'].removeprefix('~/'), mcp['format'], mcp['key'], tuple(mcp.get('add', ())),
               tuple(mcp.get('remove', ())), mcp.get('no_underscore', False) is True)


def hooks_of(path, hooks, key='hooks'):
    if hooks is None:
        return None
    if set(hooks) != {'path', 'cli'} or not str(hooks['path']).startswith('~/'):
        raise ValueError(f'{path}: "{key}" holds path (~/...) and cli, the id the door knows the app by')
    return Hooks(hooks['path'].removeprefix('~/'), hooks['cli'])


def present(listed, path, asked=None):
    """The ids of the listed apps whose command is on `path` (a PATH string); each asked once, another never.
    `asked` carries the answers across the passes of one plan: {command: found}."""
    asked = {} if asked is None else asked
    for app in listed:
        if app.command and app.command not in asked:
            asked[app.command] = bool(shutil.which(app.command, path=path))
    return {app.id for app in listed if app.command and asked[app.command]}
