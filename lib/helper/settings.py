"""config.json's settings keys, merged into each named app's own settings file, key by key (#203).

Every key not named stays as it was, and the file is never linked or written from the helper's keys alone. A key
holds its value when the file's equals the wanted one or, for an object, holds each wanted field: a field an app
adds on its own (Antigravity puts `enabled` in its status line) is no difference, so it never makes a plan, and a
write keeps it. A key that leaves config.json, or whose app leaves, is taken out only while it still holds what
the helper wrote; one changed since is left and listed. The receipt keeps each app's file and the value written
for each key; a value the file held before the helper is the person's and never taken out.
"""
from __future__ import annotations

import json
from pathlib import Path
import tomllib

from .folder import CONFIG, ConfigError, through_link
from .record import Record
from .settings_file import MISSING, del_dotted, drop_toml, get_dotted, merge_toml, parse_json, set_dotted


def holds(live, wanted):
    if isinstance(wanted, dict):
        return isinstance(live, dict) and all(key in live and holds(live[key], value) for key, value in wanted.items())
    return live == wanted and isinstance(live, bool) == isinstance(wanted, bool)  # True == 1 in Python


def merged_into(live, wanted):
    """`wanted` over `live`: an object keeps the fields the app added."""
    if isinstance(wanted, dict) and isinstance(live, dict):
        return {**live, **{key: merged_into(live.get(key), value) for key, value in wanted.items()}}
    return wanted


def parsed(text, form):
    return tomllib.loads(text) if form == 'toml' else parse_json(text)


def edited(text, form, sets, unsets):
    if form == 'toml':
        return drop_toml(merge_toml(text, sets), unsets)
    data = parse_json(text)
    for key, value in sets.items():
        set_dotted(data, key, value)
    for key in unsets:
        del_dotted(data, key)
    return json.dumps(data, indent=2, ensure_ascii=False) + '\n'


def checked(app, form, keys):
    """The app's wanted keys; ConfigError for one its file's format cannot hold."""
    if not isinstance(keys, dict):
        raise ConfigError(f'{CONFIG}: settings.{app} must be an object of keys')
    for key, value in keys.items():
        if form == 'toml' and (key.count('.') > 1 or isinstance(value, dict)):
            raise ConfigError(f'{CONFIG}: settings.{app}.{key}: a TOML key is top-level or one table deep '
                              '(`table.key`), and its value is not an object')
    return keys


def plan(home, named, wanted, receipt, backups):
    """(records, the receipt's new settings section) for the settings files of the named apps, and of the apps
    whose keys the receipt still lists."""
    files = {app.id: where for app in named for where in app.reads if where.kind == 'settings'}
    before = receipt.get('settings', {})
    records, after = [], {}
    for app in [*files, *sorted(set(before) - set(files))]:
        where = files.get(app)
        path, form = (where.path, where.format) if where else (before[app]['path'], before[app]['format'])
        keys = checked(app, form, wanted.get(app, {})) if where else {}
        written = before.get(app, {}).get('keys', {})
        target = Path(home) / path
        try:
            if through_link(home, target) or (target.exists() and not target.is_file()):
                raise ValueError('a link or a folder')
            current = parsed(target.read_text() if target.exists() else '', form)
        except ValueError as error:
            records.append(Record('blocked', path, app, f'settings file not merged: {error}'.replace('\n', ' ')))
            if app in before:
                after[app] = before[app]
            continue
        sets = {key: merged_into(get_dotted(current, key), value) for key, value in keys.items()
                if not holds(get_dotted(current, key), value)}
        unsets = [key for key, value in written.items() if key not in keys and holds(get_dotted(current, key), value)]
        records += [Record('left', path, app, f'{key}: changed since the helper wrote it; left as it is')
                    for key, value in written.items()
                    if key not in keys and get_dotted(current, key) is not MISSING and key not in unsets]
        if sets or unsets:
            text = target.read_text() if target.exists() else ''
            parts = [f'set {", ".join(sets)}'] if sets else []
            if unsets:
                parts.append(f'unset {", ".join(unsets)}')
            records.append(Record('settings', path, app, '; '.join(parts), edited(text, form, sets, unsets).encode(),
                                  target.stat().st_mode & 0o777 if target.exists() else 0o644,
                                  backup=f'{backups}/{path}' if target.exists() else ''))
        claimed = {key: value for key, value in keys.items() if key in sets or key in written}
        if claimed:
            after[app] = {'path': path, 'format': form, 'keys': claimed}
    return records, after
