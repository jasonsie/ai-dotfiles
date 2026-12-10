"""config.json's settings keys, merged into each named app's own settings file, key by key (#203).

Every key not named stays as it was, and the file is never linked or written from the installer's keys alone. A key
holds its value when the file's equals the wanted one or, for an object, holds each wanted field: a field an app
adds on its own (Antigravity puts `enabled` in its status line) is no difference, so it never makes a plan, and a
write keeps it. A key that leaves config.json, or whose app leaves, is taken out only while it still holds what
the installer wrote; one changed since is left and listed. A key named in config.json is put back on each run,
whatever the file holds. The receipt keeps each app's file, the value written for each key and, under `was`,
the person's value the installer replaced, which comes back when the key leaves; a value the file held already is
never claimed, so never taken out.

A `default` key is written only while the file lacks it, and never claimed: from then on it is the app's, so `/model`
changes it for good, and taking it out of config.json leaves the file as it is.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import tomllib

from . import guards
from .folder import CONFIG, ConfigError, own_or_private_mode, through_link
from .record import Record
from .settings_file import (MISSING, del_dotted, drop_toml, get_dotted, merge_toml, parse_json, set_dotted,
                            without_comments)


def holds(live, wanted):
    if isinstance(wanted, dict):
        return isinstance(live, dict) and all(key in live and holds(live[key], value) for key, value in wanted.items())
    return live == wanted and isinstance(live, bool) == isinstance(wanted, bool)  # True == 1 in Python


def merged_into(live, wanted):
    """`wanted` over `live`: an object keeps the fields the app added."""
    if isinstance(wanted, dict) and isinstance(live, dict):
        return {**live, **{key: merged_into(live.get(key), value) for key, value in wanted.items()}}
    return wanted


def parsed(text, form, tolerant=False):
    """The file's keys; `tolerant` reads JSON that holds comments, for a file only read, never written from this."""
    if form == 'toml':
        data = tomllib.loads(text)
    else:
        try:
            data = parse_json(text)
        except ValueError:  # strict first: a file without comments reads exactly as it always did
            if not tolerant:
                raise
            data = parse_json(without_comments(text))
    if not isinstance(data, dict):
        raise ValueError('not an object of keys')
    return data


def edited(text, form, sets, unsets):
    if form == 'toml':
        return drop_toml(merge_toml(text, sets), unsets)
    data = parse_json(text)
    for key, value in sets.items():
        set_dotted(data, key, value)
    for key in unsets:
        del_dotted(data, key)
    return json.dumps(data, indent=2, ensure_ascii=False) + '\n'


def current_text(home, path, pending):
    """(whether the file is there, its text as this run leaves it so far); ValueError for a link or a folder there,
    which is never written through or over."""
    target = Path(home) / path
    if through_link(home, target) or (target.exists() and not target.is_file()):
        raise ValueError('a link or a folder')
    existed = target.is_file()
    return existed, pending.get(path) or (target.read_text() if existed else '')


def checked(app, form, keys):
    """The app's wanted keys; ConfigError for one its file's format cannot hold."""
    for key, value in keys.items():
        nested = isinstance(value, dict) or (isinstance(value, list) and any(isinstance(each, (dict, list))
                                                                             for each in value))
        if form == 'toml' and (key.count('.') > 1 or nested):
            raise ConfigError(f'{CONFIG}: apps.{app}.settings.{key}: a TOML key is top-level or one table deep '
                              '(`table.key`), and its value is a plain value or a list of them')
    return keys


def plan(home, named, wanted, defaults, receipt, backups):
    """(records, the receipt's new settings section) for the settings files of the named apps, and of the apps
    whose keys the receipt still lists. `wanted` keys are put back on each run; `defaults` only fill a missing key."""
    files = {app.id: where for app in named for where in app.reads if where.kind == 'settings'}
    before = receipt.get('settings', {})
    scopes = {app.id: app.default_scope for app in named}
    records, after = [], {}
    for app in [*files, *sorted(set(before) - set(files))]:
        where = files.get(app)
        path, form = (where.path, where.format) if where else (before[app]['path'], before[app]['format'])
        keys = checked(app, form, wanted.get(app, {})) if where else {}
        fills = checked(app, form, defaults.get(app, {})) if where else {}
        app_records, entry = app_plan(Path(home), path, form, app, keys, fills, before.get(app), backups,
                                      scopes.get(app))
        records += app_records
        if entry:
            after[app] = entry
    return records, after


def app_plan(home, path, form, app, keys, fills, before, backups, scope=None):
    """(records, the app's receipt entry or None) for one settings file: `keys` are wanted, `fills` written where
    missing, `before` is the app's receipt entry. A key leaving goes back to the person's value from before the
    installer (`was`), or out; a key turned into a default is left to the app. A default the app would hide
    (`scope`) is blocked: neither written nor taken out."""
    written, was = (before or {}).get('keys', {}), (before or {}).get('was', {})
    target = home / path
    if not (keys or fills or written):  # nothing named: the file is not this step's, so it is not read
        return [], before
    try:
        existed, text = current_text(home, path, {})
        current = parsed(text, form, tolerant=True)
        sets = {key: merged_into(get_dotted(current, key), value) for key, value in keys.items()
                if not holds(get_dotted(current, key), value)}
        filled = {key: value for key, value in fills.items()
                  if key not in keys and get_dotted(current, key) is MISSING}
        leaving = [key for key in written if key not in keys and key not in fills]
        unchanged = [key for key in leaving if holds(get_dotted(current, key), written[key])]
        restores = {key: was[key] for key in unchanged if key in was}
        unsets = [key for key in unchanged if key not in was]
        hidden, why = (), ''
        if scope and {scope.provider, scope.name} & {*sets, *filled}:
            merged = copy.deepcopy(current)  # not an edit of the text, which a commented file refuses
            for key, value in {**sets, **filled, **restores}.items():
                set_dotted(merged, key, value)
            for key in unsets:
                del_dotted(merged, key)
            hidden, why = guards.hidden_default(scope, merged, {*sets, *filled})
            sets = {key: value for key, value in sets.items() if key not in hidden}
            filled = {key: value for key, value in filled.items() if key not in hidden}
        changed = sets or filled or unchanged
        if changed and form == 'json':
            try:
                parse_json(text)
            except ValueError:  # read past its comments above; a write through the JSON data would drop them
                advice = ('remove them or the keys' if sets or filled
                          else 'remove the comments, or take the key out of the file yourself')
                raise ValueError(f'it holds comments, which a write would lose; {advice}') from None
        result = edited(text, form, {**sets, **filled, **restores}, unsets) if changed else text
    except ValueError as error:  # a value written across lines, too, which the line edits cannot take out
        return [Record('blocked', path, app, f'settings file not merged: {error}'.replace('\n', ' '))], before
    records = [Record('left', path, app, f'{key}: changed since the installer wrote it; left as it is')
               for key in leaving if key not in unchanged and get_dotted(current, key) is not MISSING]
    if hidden:
        records.append(Record('blocked', path, app, f'settings keys not written: {", ".join(hidden)}; {why}'))
    if changed:
        parts = [f'{verb} {", ".join(names)}' for verb, names in (('set', sets), ('default', filled),
                                                                  ('restore', restores), ('unset', unsets)) if names]
        records.append(Record('settings', path, app, '; '.join(parts), result.encode(),
                              own_or_private_mode(target),
                              backup=f'{backups}/{path}' if existed else ''))
    # A blocked key keeps the claim it had: the file still holds what that run wrote.
    claimed = {key: written[key] if key in hidden else value for key, value in keys.items()
               if key in sets or key in written}
    kept = {key: was[key] for key in claimed if key in was}
    kept |= {key: get_dotted(current, key) for key in sets
             if key not in written and get_dotted(current, key) is not MISSING}
    if not claimed:
        return records, None
    return records, {'path': path, 'format': form, 'keys': claimed, **({'was': kept} if kept else {})}
