"""What the plan says about a machine that would undo what it writes (#321). Where each app's override file, folder
variable and default scope are is the app's declaration."""
from __future__ import annotations

from fnmatch import fnmatchcase
import os
from pathlib import Path


def warnings(home, named, rules):
    """A line for each override file that hides a named app's rules (when `rules`, rules.md, is there to write) and
    each variable that moves a named app's folder away from where the installer writes."""
    home = Path(home)
    found = []
    for app in named:
        for where in app.reads:
            if where.kind == 'rules' and app.rules_override and Path(rules).is_file():
                override = Path(where.path).with_name(app.rules_override)
                if (home / override).is_file() and (home / override).read_bytes().strip():
                    found.append(f'{app.name}: ~/{override.as_posix()} hides ~/{where.path}; '
                                 'the rules take effect once it is empty')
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
    name, patterns = data.get(scope.name), data.get(scope.within)
    if not keys or not name or not patterns:
        return (), ''
    full = f'{data[scope.provider]}/{name}' if data.get(scope.provider) else str(name)
    if any(offers(str(pattern), full.lower(), str(name).lower()) for pattern in patterns):
        return (), ''
    return keys, f'{scope.within} leaves out {full}, so it would be hidden'


def offers(pattern, full, name):
    """Whether `pattern` takes in the default: a glob or an exact id, of provider/name or the bare name, in any case,
    with or without a `:level` suffix. A pattern with no `/` also matches part of the name, as the app's fuzzy match
    may: a wrong block would refuse a good setting."""
    pattern = pattern.lower()
    return any(fnmatchcase(full, each) or fnmatchcase(name, each) or ('/' not in each and each in name)
               for each in (pattern, pattern.rsplit(':', 1)[0]))
