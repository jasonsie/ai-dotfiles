"""A plugin's declared dependencies, held to what config.json names.

The manifest's `dependencies` holds names (`name@marketplace`) or `{"name", "version"}` objects, whose version is a
range: one or more comparators separated by spaces, all of which must hold.
"""
import json
import re

from . import adapt
from .folder import EXACT

COMPARATOR = re.compile(r'(\^|~|>=|<=|>|<|=)?v?(\d+)(?:\.(\d+)(?:\.(\d+)(?:-([0-9A-Za-z.-]+))?)?)?')
FORMS = '^, ~, =, >=, >, <=, < or a version; several, space-separated, must all hold'


RELEASE = (1,)  # above every pre-release of the same major.minor.patch
LOWEST = (0, ((0, 0, ''),))  # the `-0` npm puts on an upper bound it derives, below that version's pre-releases


def pre_release(tag):
    """The order of a version's pre-release tag, or of a release when there is none: numbers before words, by value."""
    if tag is None:
        return RELEASE
    return 0, tuple((0, int(each), '') if each.isdigit() else (1, 0, each) for each in tag.split('.'))


def comparators(spec):
    """The comparators of a range, or None for a form this does not read."""
    parts = re.sub(r'([\^~<>=])\s+', r'\1', spec).split()
    matches = [COMPARATOR.fullmatch(part) for part in parts]
    return matches if matches and all(matches) else None


def readable(spec):
    return comparators(spec) is not None


def satisfies(version, spec):
    """Whether an exact version meets a range, as npm reads the forms this reads; None for any other form. A
    pre-release meets a range only when one of its comparators names a pre-release of the same major.minor.patch."""
    matches = comparators(spec)
    if matches is None:
        return None
    pinned = EXACT.fullmatch(version)
    core = tuple(int(pinned[i]) for i in (1, 2, 3))
    tag = pinned[4] and pinned[4][1:]
    if tag and not any(match[5] and tuple(int(match[i]) for i in (2, 3, 4)) == core for match in matches):
        return False
    return all(holds((core, pre_release(tag)), match) for match in matches)


def holds(version, comparator):
    op, parts = comparator[1] or '=', [int(part) for part in comparator.groups()[1:4] if part is not None]
    core, last = tuple(parts + [0] * (3 - len(parts))), len(parts) - 1
    low = core, pre_release(comparator[5])

    def above(i):
        return core[:i] + (core[i] + 1,) + (0,) * (2 - i)

    if op == '^':
        return low <= version < (above(next((i for i, part in enumerate(parts) if part), last)), LOWEST)
    if op == '~':
        return low <= version < (above(1 if len(parts) > 1 else 0), LOWEST)
    if len(parts) == 3:
        return {'=': version == low, '>=': version >= low, '<=': version <= low,
                '>': version > low, '<': version < low}[op]
    end = above(last), LOWEST
    return {'=': low <= version < end, '>=': version >= low, '<=': version < end,
            '>': version >= (above(last), RELEASE), '<': version < (core, LOWEST)}[op]


def declared(item):
    """([[name, range or None]], why each unreadable entry blocks) of the manifest of the plugin in `item`."""
    listed = adapt.read_json(item / '.claude-plugin/plugin.json').get('dependencies', [])
    if not isinstance(listed, list):
        return [], [f'its manifest\'s dependencies is {json.dumps(listed)}, which is not a list']
    found, unreadable = [], []
    for entry in listed:
        name, spec = (entry, None) if isinstance(entry, str) else \
            (entry.get('name'), None if entry.get('version') == '' else entry.get('version')) if isinstance(entry, dict) else (None, None)
        if isinstance(name, str) and name and (spec is None or isinstance(spec, str)):
            need = [name.split('@')[0], spec]
            if need not in found:
                found.append(need)
        else:
            unreadable.append(f'its manifest\'s dependencies holds {json.dumps(entry)}, which is not a dependency')
    return found, unreadable


def check(item, names, index, installed):
    """(what the plugin in `item` requires, why it is blocked) for the plugin at `index` of `names`, config.json's
    plugins in order, against `installed`, {name: version} of the plugins before it as they are after this run."""
    requires, unreadable = declared(item)
    return requires, unreadable + unmet(requires, names, index, installed)


def unmet(requires, names, index, installed):
    """Why each of `requires` is not met by the plugins before `names[index]`, as `installed` has them. One
    listed at or after the plugin is not met, which also rules out a cycle."""
    reasons = []
    for name, spec in requires:
        needs = f'needs {name}' + ('' if spec is None else f' {spec}')
        if spec is not None and not readable(spec):
            reasons.append(f'{needs}: a range the installer cannot read ({FORMS})')
        elif name not in names:
            reasons.append(f'{needs}; config.json does not name it')
        elif name in names[index:]:
            reasons.append(f'{needs}, which config.json lists after it; list {name} first')
        elif name not in installed:
            reasons.append(f'{needs}; {name} is not installed')
        elif spec is not None and not satisfies(installed[name], spec):
            reasons.append(f'{needs}; {installed[name]} is installed')
    return reasons


def unreached(requires, reach, apps):
    """Why each of `requires` that is installed does not go to every app of `apps`, {id: name}; `reach` is {name: ids
    of the apps its folders are read by}, as installed after this run."""
    reasons = []
    for name, _ in requires:
        gone = [label for app, label in apps.items() if name in reach and app not in reach[name]]
        if gone:
            reasons.append(f'needs {name}, which does not go to {", ".join(gone)}')
    return reasons


def misnamed(item, key):
    """Why the plugin in `item` is blocked when its manifest names it other than `key`, config.json's name for it:
    the name in `.claude-plugin/plugin.json`, else in `package.json` without its `@scope/`; none, no check."""
    named = adapt.read_json(item / '.claude-plugin/plugin.json').get('name')
    if not isinstance(named, str) or not named:
        named = adapt.read_json(item / 'package.json').get('name')
        named = re.sub(r'^@[^/]+/', '', named) if isinstance(named, str) else None
    if named and named != key:
        return [f'its manifest names it {named}; config.json calls it {key}']
    return []
