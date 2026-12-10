"""What the plan says about a machine that would undo what it writes (#321). Where each app's override file, folder
variable and default scope are is the app's declaration."""
from __future__ import annotations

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
