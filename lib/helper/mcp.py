"""config.json's MCP servers, added to each named app (#204): through the app's own command when it is on PATH,
written into its file when it is missing, since a missing app has no running session that could rewrite that
file. An app with no such command (its declaration names none) always gets its file.

The run never fetches a server's package and never starts a server. After a command, the app's file is read
back rather than `mcp list` or `mcp get`, which connect to every server. An entry holds when it has each field
config.json names (settings.holds), so a field an app adds, such as Claude Code's `type`, is no difference. A
server no longer named is taken out only while its entry still holds what the helper wrote; one changed since
is left and listed, as is an entry of the same name the helper did not write.
"""
from __future__ import annotations

import json
from pathlib import Path

from .record import Check, Record, Step
from .settings import current_text, holds, merged_into, parsed
from .settings_file import MISSING, drop_toml_table, parse_json, set_toml_table


def needs_network(entry):
    """Whether starting the server fetches its package first: `npx -y` does, at each start."""
    return Path(entry['command']).name == 'npx' and bool({'-y', '--yes'} & set(entry.get('args', [])))


def argv(template, name, entry):
    """A declared command with the server filled in: `{args}` stands for the whole argument list."""
    filled = {'{name}': name, '{command}': entry['command']}
    words = []
    for word in template:
        words += entry.get('args', []) if word == '{args}' else [filled.get(word, word)]
    return tuple(words)


def plan(home, apps, named, wanted, receipt, present, pending, backups):
    """(records, the receipt's new mcp section) for the MCP files of the named apps, and of the apps whose servers
    the receipt still lists. `apps` is every declared app by id; `wanted`, each named app's servers by its id;
    `present`, the ids of those on PATH; `pending`, a file's text as an earlier record of this run leaves it."""
    before = receipt.get('mcp', {})
    named_ids = [app.id for app in named]
    records, after = [], {}
    for app in [*named_ids, *sorted(set(before) - set(named_ids))]:
        declared = apps[app].mcp if app in apps else None
        if declared is None:
            continue
        app_records, servers = app_plan(Path(home), app, declared, wanted.get(app, {}),
                                        before.get(app, {}).get('servers', {}), app in present, pending, backups)
        records += app_records
        if servers:
            after[app] = {'path': declared.path, 'servers': servers}
    return records, after


def app_plan(home, app, declared, wanted, written, present, pending, backups):
    """(records, the servers the helper now owns) for one app's MCP file."""
    target = home / declared.path
    try:
        existed, text = current_text(home, declared.path, pending)
    except ValueError as error:
        return [blocked(declared.path, app, error)], written
    try:
        live = parsed(text, declared.format).get(declared.key, {})
    except ValueError as error:
        # A file we cannot parse (comments, say) is the app's own to rewrite through its command; we never write it.
        if not (present and declared.add):
            return [blocked(declared.path, app, error)], written
        return by_command(declared, app, wanted, [], {}, written), dict(wanted)
    adds, removes, records = {}, [], []
    for name, entry in wanted.items():
        current = live.get(name, MISSING)
        if holds(current, entry):
            continue
        if current is MISSING or (name in written and holds(current, written[name])):
            adds[name] = entry
            if declared.no_underscore and '_' in name:
                records.append(Record('check', declared.path, app,
                                      f'server name {name} holds `_`, which the app\'s docs advise against; '
                                      'added as is'))
        else:
            records.append(left(declared.path, app, name, 'an entry the helper did not write, or changed since'))
    for name, entry in written.items():
        current = live.get(name, MISSING)
        if name in wanted or current is MISSING:
            continue
        if holds(current, entry):
            removes.append(name)
        else:
            records.append(left(declared.path, app, name, 'changed since the helper wrote it'))
    owned = {name: entry for name, entry in wanted.items() if name in adds or name in written}
    if not adds and not removes:
        return records, owned
    if present and declared.add:
        return records + by_command(declared, app, adds, removes, live, written), owned
    try:
        data, stuck = edited(text, declared, adds, removes, live)
    except ValueError as error:
        return [blocked(declared.path, app, error)], written
    records += [left(declared.path, app, name, 'it holds a table of its own the helper did not write')
                for name in stuck]
    removes = [name for name in removes if name not in stuck]
    if not adds and not removes:
        return records, owned
    detail = '; '.join([*(described('add', name, entry) for name, entry in adds.items()),
                        *(f'remove {name}' for name in removes)]) + '; in its file'
    backup = f'{backups}/{declared.path}' if existed and declared.path not in pending else ''
    mode = target.stat().st_mode & 0o777 if existed else 0o644
    return records + [Record('mcp', declared.path, app, detail, data.encode(), mode, backup=backup)], owned


def blocked(path, app, error):
    return Record('blocked', path, app, f'MCP file not changed: {error}'.replace('\n', ' '))


def left(path, app, name, why):
    return Record('left', path, app, f'{name}: {why}; left as it is')


def by_command(declared, app, adds, removes, live, written):
    """A record per server, each step a command and the one that takes it back."""
    def add(name, entry):
        return argv(declared.add, name, entry)

    def remove(name):
        return argv(declared.remove, name, {'command': ''})

    def check(name, entry):
        return Check(declared.format, declared.key, name, entry)

    records = []
    for name, entry in adds.items():
        # An entry of the helper's that config.json changed is replaced: an app's add may refuse a name it holds.
        steps = (Step(remove(name), add(name, written[name])),) if name in live else ()
        steps += (Step(add(name, entry), remove(name)),)
        detail = f'{described("add", name, entry)}; `{" ".join(add(name, entry))}`'
        records.append(Record('mcp', declared.path, app, detail, steps=steps, read_back=check(name, entry)))
    for name in removes:
        records.append(Record('mcp', declared.path, app, f'remove {name}; `{" ".join(remove(name))}`',
                              steps=(Step(remove(name), add(name, written[name])),), read_back=check(name, None)))
    return records


def described(verb, name, entry):
    return f'{verb} {name}' + (' (needs the network at each start: npx -y)' if needs_network(entry) else '')


def edited(text, declared, adds, removes, live):
    """(the file's new text, the servers it could not take out: a TOML table holding a table of its own)."""
    stuck = []
    if declared.format == 'toml':
        for name, entry in adds.items():
            text = set_toml_table(text, f'{declared.key}.{name}', merged_into(live.get(name), entry))
        for name in removes:
            try:
                text = drop_toml_table(text, f'{declared.key}.{name}')
            except ValueError:
                stuck.append(name)
        return text, stuck
    data = parse_json(text)
    servers = data.setdefault(declared.key, {})
    for name, entry in adds.items():
        servers[name] = merged_into(live.get(name), entry)
    for name in removes:
        servers.pop(name)
    return json.dumps(data, indent=2, ensure_ascii=False) + '\n', stuck


def read_back(home, path, check):
    """RuntimeError unless the app's file now holds (or, for a removal, lacks) the server a command was run for."""
    target = Path(home) / path
    live = parsed(target.read_text() if target.is_file() else '', check.format).get(check.key, {})
    current = live.get(check.name, MISSING)
    if check.entry is None and current is not MISSING:
        raise RuntimeError(f'{check.name} is still in ~/{path} after its removal')
    if check.entry is not None and not holds(current, check.entry):
        raise RuntimeError(f'{check.name} is not in ~/{path} as config.json names it after its addition')
