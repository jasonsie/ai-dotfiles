"""What the plan says about a machine that would undo what it writes (#321). Where each app's override file, folder
variable and default scope are is the app's declaration."""
from __future__ import annotations

from fnmatch import fnmatchcase
from pathlib import Path

from .settings_file import parse_json, without_comments


def warnings(home, named, rules, merges, keys, env):
    """A line for each override file that hides a named app's rules (when `rules`, rules.md, is there to write),
    each variable that moves a named app's folder away from where the installer writes, and each default hidden in
    the settings as `merges`, their records, leaves them (`keys`: {app: the keys config.json sets})."""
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
        found += still_hidden(home, app, merges, keys.get(app.id, set()))
        value = env.get(app.folder.variable) if app.folder else None
        if value and expanded(value, home) != (home / app.folder.path).resolve():
            also = f' and ~/{app.mcp.path}' if app.mcp and not app.mcp.path.startswith(f'{app.folder.path}/') else ''
            found.append(f'{app.name}: {app.folder.variable} is {value}, but the installer writes '
                         f'~/{app.folder.path}{also}')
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
    provider, name, patterns = (data.get(key) for key in scope)
    # The app ignores a default with no provider; patterns that are not a list are none.
    if not provider or not name or not isinstance(patterns, list):
        return ''
    offered = any(offers(str(each), str(provider).lower(), str(name).lower()) for each in patterns)
    return '' if offered else f'{provider}/{name}'


def still_hidden(home, app, merges, keys):
    """A line when config.json sets one of `app`'s default keys (`keys`) and the settings as `merges` leaves them hide
    the default, whether this run or something later did it. Nothing blocked: that line has said it already."""
    scope = app.default_scope
    if not scope or not set(scope) & keys:
        return
    where = next(where for where in app.reads if where.kind == 'settings')
    records = [record for record in merges if record.plugin == app.id and record.path == where.path]
    if any(record.action == 'blocked' for record in records):
        return
    file = home / where.path
    text = next((record.data.decode() for record in records if record.data),
                file.read_text() if file.is_file() else '')
    try:
        data = parse_json(text)
    except ValueError:  # comments: read past them, as the merge does
        data = parse_json(without_comments(text))
    full = left_out(scope, data)
    if full:
        yield (f'{app.name}: {scope.within} leaves out {full}, the default already in ~/{where.path}, '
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
