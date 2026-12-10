"""What the plan says about a machine that would undo what it writes (#321). Where each app's override file, folder
variable and default scope are is the app's declaration."""
from __future__ import annotations

from fnmatch import fnmatchcase
import json
import os
from pathlib import Path


def warnings(home, named, rules, merges):
    """A line for each override file that hides a named app's rules (when `rules`, rules.md, is there to write),
    each variable that moves a named app's folder away from where the installer writes, and each default that the
    patterns written by `merges`, the settings records, would hide."""
    home = Path(home)
    found = []
    for app in named:
        for where in app.reads:
            if where.kind == 'rules' and app.rules_override and Path(rules).is_file():
                name, empty_hides = app.rules_override
                override = Path(where.path).with_name(name)
                if (home / override).is_file() and (empty_hides or (home / override).read_bytes().strip()):
                    remedy = 'removed' if empty_hides else 'empty or gone'
                    found.append(f'{app.name}: ~/{override.as_posix()} hides ~/{where.path}; '
                                 f'the rules take effect once it is {remedy}')
        found += newly_hidden(home, app, merges)
        value = os.environ.get(app.folder.variable) if app.folder else None
        if value and expanded(value, home) != (home / app.folder.path).resolve():
            found.append(f'{app.name}: {app.folder.variable} is {value}, but the installer writes ~/{app.folder.path}')
    return found


def expanded(value, home):
    """The folder `value` names, its leading ~ taken as `home`."""
    if value == '~' or value.startswith('~/'):
        return (home / value[2:]).resolve()
    return Path(value).resolve()


def hidden_default(scope, data, written):
    """(the keys not to write, why) when `written`, the keys about to be written, would name a default that the
    patterns in `data`, the settings as the merge leaves them, do not offer; else ((), '')."""
    keys = tuple(key for key in (scope.provider, scope.name) if key in written)
    full = keys and left_out(scope, data)
    return (keys, f'{scope.within} leaves out {full}, so it would be hidden') if full else ((), '')


def left_out(scope, data):
    """The default that `data` names and its patterns do not offer, or ''."""
    name, patterns = data.get(scope.name), data.get(scope.within)
    if not name or not patterns:
        return ''
    full = f'{data[scope.provider]}/{name}' if data.get(scope.provider) else str(name)
    return '' if any(offers(str(pattern), str(data.get(scope.provider, '')).lower(), str(name).lower()) for pattern in patterns) else full


def newly_hidden(home, app, merges):
    """A line when the run writes `app`'s patterns and no default key, and they hide the default its file already
    holds: a warning only, since the default is the person's and the patterns are what they asked for."""
    scope = app.default_scope
    for record in merges:
        if not (scope and record.plugin == app.id and record.data):
            continue
        file = home / record.path
        before = json.loads(file.read_text()) if file.is_file() else {}  # a commented file is never written
        after = json.loads(record.data)
        kept = all(before.get(key) == after.get(key) for key in (scope.provider, scope.name))
        full = kept and before.get(scope.within) != after.get(scope.within) and left_out(scope, after)
        if full:
            yield (f'{app.name}: {scope.within} leaves out {full}, the default already in ~/{record.path}, '
                   'so it would be hidden')


def offers(pattern, provider, name):
    """Whether `pattern` takes in the default: a glob or an exact id, of provider/name or the bare name, in any case,
    with or without a `:level` suffix. One with no glob also matches part of the name, alone or after the provider, and
    one with a space is a display name, as the app's fuzzy match may take them: a wrong block would refuse a good
    setting."""
    pattern = pattern.lower()
    if ' ' in pattern:
        return True
    for each in (pattern, pattern.rsplit(':', 1)[0]):
        if fnmatchcase(f'{provider}/{name}', each) or fnmatchcase(name, each):
            return True
        prefix, slash, rest = each.partition('/')
        if not any(sign in each for sign in '*?[') and (not slash and each in name or
                                                        slash and prefix == provider and rest in name):
            return True
    return False
