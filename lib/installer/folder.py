"""A person's folder: `config.json` read and checked, the lock and the receipt read and written.

docs/installer-folder.md is the person's description of these fields; keep the two in step.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import tempfile

from .pipe import ADAPTER, CHECK, DEFAULT, NODES, is_script
from .security import FETCH_RECORD

CONFIG = 'config.json'
LOCK = 'config.lock.json'
RECEIPT = '.local/installed.json'
RULES = 'rules.md'
HOME = 'home'  # the tree copied into the home folder, path for path


class ConfigError(ValueError):
    """config.json refused; the message is one line that names the field."""


@dataclass(frozen=True)
class Plugin:
    name: str
    source: str
    version: str
    tag: str | None = None
    apps: tuple[str, ...] | None = None  # None: every app that is on


@dataclass(frozen=True)
class Config:
    apps: tuple[str, ...]  # the apps that are on, in config.json's order
    plugins: tuple[Plugin, ...]
    settings: dict = field(default_factory=dict)  # {app id: {key: value}}, put back on each run
    defaults: dict = field(default_factory=dict)  # {app id: {key: value}}, written only where the key is missing
    mcp: dict = field(default_factory=dict)  # {server name: {command, args}}
    mcp_apps: dict = field(default_factory=dict)  # {server name: (app id, ...)}; a server not here goes to every app
    features: tuple[str, ...] = ()  # the core's features that are on
    installer_version: str = ''     # the installer's version, which names the core's folder
    pipe: tuple[str, ...] = DEFAULT  # the steps a plugin goes through, in order

    def plugin_apps(self, plugin):
        return tuple(app for app in self.apps if plugin.apps is None or app in plugin.apps)

    def servers_for(self, app):
        return {name: server for name, server in self.mcp.items() if app in self.mcp_apps.get(name, (app,))}


FIELDS = {'installer': dict, 'apps': dict, 'features': list, 'plugins': list, 'pipe': list, 'mcp': dict}
ENTRY = {'name', 'source', 'version', 'tag', 'apps'}
APP_FIELDS = {'off', 'settings'}
# A settings key is wrapped, so a value that is itself an object (a status line) is never read as the wrapper.
MODES = {'enforce': 'settings', 'default': 'defaults'}
RESERVED = {'core', 'which-skill'}  # the owners of the core's items: a plugin of the name would be taken for them
# A plugin's name is a folder in the fetch folder, beside that folder's own files: a letter or digit first, no `/`.
PLUGIN_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*')
FETCH_FILES = {'bundle.json', FETCH_RECORD}  # the record files of a bundle and of a fetch, kept in that folder
SERVER_NAME = re.compile(r'[A-Za-z0-9_-]+')
# An exact semantic version (semver.org): no `latest`, no range, no wildcard.
EXACT = re.compile(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)'
                   r'(-[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?(\+[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?')


def read_config(person, known_apps):
    """The person's config.json, checked; ConfigError names the first field refused."""
    path = Path(person) / CONFIG
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as error:
        raise ConfigError(f'{CONFIG}: not readable as JSON ({error})'.replace('\n', ' ')) from None
    if not isinstance(data, dict):
        raise ConfigError(f'{CONFIG}: expected an object of fields')
    for key, value in data.items():
        if key not in FIELDS:
            raise ConfigError(f'{CONFIG}: unknown field "{key}"; the fields are {", ".join(FIELDS)}')
        if not isinstance(value, FIELDS[key]):
            raise ConfigError(f'{CONFIG}: {key} must be {"a list" if FIELDS[key] is list else "an object"}')
    if 'installer' in data:
        checked_entry(data['installer'], 'installer', ENTRY - {'name', 'apps'}, known_apps)
    apps, by_mode = checked_apps(data.get('apps', {}), known_apps)
    mcp, mcp_apps = {}, {}
    for name, server in data.get('mcp', {}).items():
        checked_server(name, server, known_apps)
        mcp[name] = {key: value for key, value in server.items() if key != 'apps'}
        if 'apps' in server:
            mcp_apps[name] = tuple(server['apps'])
    pipe = checked_pipe(person, data.get('pipe', list(DEFAULT)))
    plugins = []
    for index, each in enumerate(data.get('plugins', [])):
        entry = checked_entry(each, f'plugins[{index}]', ENTRY, known_apps)
        plugins.append(Plugin(**{**entry, **({'apps': tuple(entry['apps'])} if 'apps' in entry else {})}))
    names = [plugin.name for plugin in plugins]
    for index, name in enumerate(names):
        if not PLUGIN_NAME.fullmatch(name) or name.lower() in FETCH_FILES:
            raise ConfigError(f'{CONFIG}: plugins[{index}].name: {json.dumps(name)} is not a plugin name (start with '
                              'a letter or digit, then letters, digits, . _ -; not a file of the bundle)')
        if name.lower() in [each.lower() for each in names[:index]]:  # one folder on a case-blind disk
            raise ConfigError(f'{CONFIG}: plugins[{index}].name: "{name}" is named twice')
        if name in RESERVED:
            raise ConfigError(f'{CONFIG}: plugins[{index}].name: "{name}" is the installer\'s own; name the plugin '
                              'otherwise')
    return Config(apps=apps, plugins=tuple(plugins), settings=by_mode['settings'], defaults=by_mode['defaults'],
                  mcp=mcp, mcp_apps=mcp_apps, features=tuple(data.get('features', [])),
                  installer_version=data.get('installer', {}).get('version', ''), pipe=pipe)


def checked_pipe(person, steps):
    """The pipe's steps: the core's, and executable files under nodes/ in the person's folder that lead nowhere
    outside it, with `adapter` last, as it turns the copy into each app's files."""
    nodes = os.path.join(os.path.realpath(person), NODES)  # a nodes/ that is a link leads elsewhere
    for index, step in enumerate(steps):
        where = f'{CONFIG}: pipe[{index}]: {json.dumps(step)}'
        if not isinstance(step, str) or (is_script(step) and not step.startswith(f'{NODES}/')):
            raise ConfigError(f'{where} is neither {CHECK}, {ADAPTER} nor a script under {NODES}/')
        if not is_script(step):
            continue
        script = Path(person) / step
        if not Path(os.path.realpath(script)).is_relative_to(nodes) or script.is_symlink():
            raise ConfigError(f'{where} leads outside {NODES}/ in the folder')
        if not script.is_file() or not os.access(script, os.X_OK):
            raise ConfigError(f'{where} is not an executable file in the folder')
    if not steps or steps[-1] != ADAPTER or steps.count(ADAPTER) > 1 or steps.count(CHECK) > 1:
        raise ConfigError(f'{CONFIG}: pipe: {ADAPTER} comes once and last; {CHECK} at most once')
    return tuple(steps)


def checked_apps(apps, known_apps):
    """(the ids of the apps that are on, {'settings': ..., 'defaults': ...}); an app with `"off": true` keeps its
    block in config.json and counts as absent."""
    on, by_mode = [], {'settings': {}, 'defaults': {}}
    for app, block in apps.items():
        where = f'apps.{app}'
        if app not in known_apps:
            raise ConfigError(f'{CONFIG}: apps: unknown app {json.dumps(app)}; the apps are {", ".join(known_apps)}')
        if not isinstance(block, dict):
            raise ConfigError(f'{CONFIG}: {where} must be an object (write {{}} for an app with no settings)')
        for key in block:
            if key not in APP_FIELDS:
                raise ConfigError(f'{CONFIG}: unknown field "{where}.{key}"; an app has '
                                  f'{", ".join(sorted(APP_FIELDS))}')
        if not isinstance(block.get('off', False), bool):
            raise ConfigError(f'{CONFIG}: {where}.off must be true or false')
        if not isinstance(block.get('settings', {}), dict):
            raise ConfigError(f'{CONFIG}: {where}.settings must be an object of keys')
        if block.get('off'):
            continue
        on.append(app)
        for key, wrapped in block.get('settings', {}).items():
            if not (isinstance(wrapped, dict) and len(wrapped) == 1 and set(wrapped) <= set(MODES)):
                raise ConfigError(f'{CONFIG}: {where}.settings.{key}: wrap the value as {{"enforce": value}} '
                                  '(put back on each run) or {"default": value} (written only when missing)')
            [(mode, value)] = wrapped.items()
            by_mode[MODES[mode]].setdefault(app, {})[key] = value
    return tuple(on), by_mode


def checked_app_list(value, where, known_apps):
    if not (isinstance(value, list) and value and all(isinstance(each, str) for each in value)):
        raise ConfigError(f'{CONFIG}: {where}.apps must be a list of app ids')
    unknown = [each for each in value if each not in known_apps]
    if unknown:
        raise ConfigError(f'{CONFIG}: {where}.apps: unknown app {json.dumps(unknown[0])}; '
                          f'the apps are {", ".join(known_apps)}')


def checked_server(name, server, known_apps):
    """An MCP server: a name of letters, digits, - and _ (it becomes a TOML table's name), a command, its args, and
    optionally the apps it goes to."""
    if not SERVER_NAME.fullmatch(name):
        raise ConfigError(f'{CONFIG}: mcp: {json.dumps(name)} is not a server name (letters, digits, - and _)')
    command, args = (server.get('command'), server.get('args', [])) if isinstance(server, dict) else (None, None)
    known = isinstance(server, dict) and not set(server) - {'command', 'args', 'apps'}
    if not (known and isinstance(command, str) and command and isinstance(args, list)
            and all(isinstance(each, str) for each in args)):
        raise ConfigError(f'{CONFIG}: mcp.{name}: an object of `command` (a string), `args` (a list of strings) '
                          'and optionally `apps`')
    if 'apps' in server:
        checked_app_list(server['apps'], f'mcp.{name}', known_apps)


def checked_entry(value, where, fields, known_apps):
    """A source-and-version entry, checked: its fields known, each a string, the version exact."""
    if not isinstance(value, dict):
        raise ConfigError(f'{CONFIG}: {where} must be an object')
    for key in value:
        if key not in fields:
            raise ConfigError(f'{CONFIG}: unknown field "{where}.{key}"; an entry has {", ".join(sorted(fields))}')
    for key in sorted(fields - {'tag', 'apps'}):
        if not isinstance(value.get(key), str) or (key != 'version' and not value[key]):
            raise ConfigError(f'{CONFIG}: {where}.{key} must be a string')
    if 'tag' in value and not (isinstance(value['tag'], str) and value['tag']):
        raise ConfigError(f'{CONFIG}: {where}.tag must be a string')
    if 'apps' in value:
        checked_app_list(value['apps'], where, known_apps)
    if not EXACT.fullmatch(value['version']):
        raise ConfigError(f'{CONFIG}: {where}.version: {json.dumps(value["version"])} is not an exact version '
                          '(write one like 1.3.1: no latest, no range)')
    return value


def read_json(path, empty):
    path = Path(path)
    return json.loads(path.read_text()) if path.is_file() else empty


def through_link(root, path):
    """Whether `path`, or a folder between `root` and it, is a link."""
    relative = Path(path).relative_to(root)
    return any((Path(root) / Path(*relative.parts[:depth])).is_symlink() for depth in range(1, len(relative.parts) + 1))


def write_bytes(path, data, mode=0o644):
    """Written whole or not at all: a temporary file beside it, then renamed over it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f'.{path.name}.')
    with os.fdopen(handle, 'wb') as out:
        out.write(data)
    os.chmod(temporary, mode)
    os.replace(temporary, path)


def json_bytes(data):
    return (json.dumps(data, indent=2, sort_keys=True) + '\n').encode()


def write_json(path, data, mode=0o644):
    write_bytes(path, json_bytes(data), mode)


def own_or_private_mode(path):
    """The mode to write an app's settings, MCP or hook file with: its own, or the person's alone for a new one,
    since such a file can hold tokens."""
    return path.stat().st_mode & 0o777 if path.is_file() else 0o600


def copy_mode(source, target):
    """The mode to copy a home/ file with: its source's, giving group and others no more than a file already at
    `target` does, so one made private there stays private."""
    mode = source.stat().st_mode & 0o777
    return mode & (target.stat().st_mode | 0o700) if target.is_file() else mode


def private_folder(path):
    path.mkdir(parents=True, exist_ok=True)
    path.chmod(0o700)


def read_lock(person):
    return read_json(Path(person) / LOCK, {'plugins': {}})


def read_receipt(person):
    return read_json(Path(person) / RECEIPT, {'plugins': {}})
