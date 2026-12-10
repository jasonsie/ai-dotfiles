"""A plugin's declared dependencies, held to what config.json names.

The manifest's `dependencies` holds names (`name@marketplace`) or `{"name", "version"}` objects, whose version is a
range: one or more comparators separated by spaces, all of which must hold.
"""
import json
import re

from . import adapt
from .folder import EXACT

COMPARATOR = re.compile(r'(\^|~|>=|<=|>|<|=)?v?(\d+)(?:\.(\d+))?(?:\.(\d+))?(-[0-9A-Za-z.-]+)?')
FORMS = '^, ~, =, >=, >, <=, < or a version; several, space-separated, must all hold'


def satisfies(version, spec):
    """Whether an exact version meets a range, read as npm reads it; None for a form this does not read. A
    pre-release meets only a range that names one."""
    parts = re.sub(r'([\^~<>=])\s+', r'\1', spec).split()
    matches = [COMPARATOR.fullmatch(part) for part in parts]
    if not matches or not all(matches):
        return None
    pinned = EXACT.fullmatch(version)
    if pinned[4] and not any(match[5] for match in matches):
        return False
    core = tuple(int(pinned[i]) for i in (1, 2, 3))
    return all(holds(core, match) for match in matches)


def holds(core, comparator):
    op, parts = comparator[1] or '=', [int(part) for part in comparator.groups()[1:4] if part is not None]
    low, last = tuple(parts + [0] * (3 - len(parts))), len(parts) - 1

    def above(i):
        return low[:i] + (low[i] + 1,) + (0,) * (2 - i)

    if op == '^':
        return low <= core < above(next((i for i, part in enumerate(parts) if part), last))
    if op == '~':
        return low <= core < above(1 if len(parts) > 1 else 0)
    full = len(parts) == 3
    return {'=': core == low if full else low <= core < above(last),
            '>=': core >= low, '<': core < low,
            '>': core > low if full else core >= above(last),
            '<=': core <= low if full else core < above(last)}[op]


def declared(item):
    """([[name, range or None]], why each unreadable entry blocks) of the manifest of the plugin in `item`."""
    listed = adapt.read_json(item / '.claude-plugin/plugin.json').get('dependencies', [])
    if not isinstance(listed, list):
        return [], [f'its manifest\'s dependencies is {json.dumps(listed)}, which is not a list']
    found, unreadable = [], []
    for entry in listed:
        name, spec = (entry, None) if isinstance(entry, str) else \
            (entry.get('name'), entry.get('version')) if isinstance(entry, dict) else (None, None)
        if isinstance(name, str) and name and (spec is None or isinstance(spec, str)):
            found.append([name.split('@')[0], spec])
        else:
            unreadable.append(f'its manifest\'s dependencies holds {json.dumps(entry)}, which is not a dependency')
    return found, unreadable


def check(item, plugins):
    """(what the plugin in `item` requires, why it is blocked) against `plugins`, the entries config.json names."""
    requires, unreadable = declared(item)
    return requires, unreadable + unmet(requires, plugins)


def unmet(requires, plugins):
    """Why each of `requires` is not met by `plugins`, the entries config.json names."""
    named = {plugin.name: plugin.version for plugin in plugins}
    reasons = []
    for name, spec in requires:
        needs = f'needs {name}' + ('' if spec is None else f' {spec}')
        if spec is not None and satisfies('0.0.0', spec) is None:
            reasons.append(f'{needs}: a range the installer cannot read ({FORMS})')
        elif name not in named:
            reasons.append(f'{needs}; config.json does not name it')
        elif spec is not None and not satisfies(named[name], spec):
            reasons.append(f'{needs}; config.json names {named[name]}')
    return reasons
