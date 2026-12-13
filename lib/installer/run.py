"""The run: a person's folder, the fetched items and a home folder in; the plan as records out, and written on apply.

Stages, in order: read config.json, the lock and the receipt; skip each plugin that exists; take each other one
through the pipe on a temporary copy (the security check, the person's scripts, the adapter); work out the
placements; build the plan; write the files, then the lock, then the receipt. A plan over folders that already match
is empty.

The fetched items are a folder holding, per plugin, its unpacked package in a folder of the plugin's name, as
the fetch (or an unpacked bundle) leaves them. Paths in records and in the receipt are relative to the home
folder.
"""
from __future__ import annotations

import contextlib
from dataclasses import dataclass, field, replace
from functools import partial
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from . import adapt, apps, bundle, cloud, core, guards, mcp, pipe, requires, security, settings
from .folder import (HOME, LOCK, RECEIPT, RULES, ConfigError, copy_mode, json_bytes, private_folder, read_config,
                     read_lock, read_receipt, through_link, write_bytes, write_json)
from .record import Record

# Raised whenever the adapter writes something different for the same plugin, so every machine adapts it again.
ADAPTER_REVISION = 5

WHICH = adapt.WHICH_SKILL  # the generated index: an item of the core's, in each skill folder

# The installer's own state, under the home folder and never in the person's folder: backups hold a person's files.
STATE = '.local/state/ai-dotfiles/installer'

NEW = 'new'
UPDATE = 'update'
NOT_OURS = 'not ours'
CHANGED_HERE = 'changed on this machine since the last run'
CLAIMED = 'yours before the first run'
BLOCKED = 'a link, a file or a folder in the way'
REPLACED = (NOT_OURS, CHANGED_HERE, CLAIMED)  # backed up first, and the run waits for a key when a terminal is attached


def file_checksum(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def tree_checksum(folder):
    """One checksum of a fetched item's files: their relative paths and contents, in path order.

    Taken over the unpacked folder, not the archive npm makes, so a fetch and a bundle give the same value.
    """
    digest = hashlib.sha256()
    for path in sorted(Path(folder).rglob('*'), key=lambda each: each.relative_to(folder).as_posix()):
        if path.name in IGNORED:
            continue
        if path.is_symlink():
            content = b'link:' + os.readlink(path).encode()
        elif path.is_file():
            content = path.read_bytes()
        else:
            continue
        digest.update(path.relative_to(folder).as_posix().encode() + b'\0')
        digest.update(hashlib.sha256(content).digest())
    return 'sha256-tree:' + digest.hexdigest()


def on_disk(path):
    """What is at `path` now, to compare with what the plan saw: a file's checksum, 'link:' and its target for a
    link, 'folder' for anything else there, None when nothing is."""
    if path.is_symlink():
        return f'link:{os.readlink(path)}'
    if path.is_file():
        return file_checksum(path.read_bytes())
    return 'folder' if path.exists() else None


def config_paths(declared, named, receipt):
    """The settings, hook and MCP paths of the named apps and of those the receipt still lists."""
    settings_held = receipt.get('settings', {})
    reached = {app.id for app in named} | {*settings_held, *receipt.get('mcp', {}),
                                           *receipt.get('core', {}).get('hooks', [])}
    paths = {entry['path'] for entry in settings_held.values()}
    for app in (declared[id] for id in reached if id in declared):
        paths |= {where.path for where in app.reads if where.kind == 'settings'}
        paths |= {each.path for each in (app.hooks, app.mcp) if each}
    return paths


def written_by(records):
    """(the records that write a file, those that remove or restore one); an app's own commands are not among them."""
    return ([record for record in records
             if record.action in ('place', 'settings', 'hooks', 'mcp') and not record.steps],
            [record for record in records if record.action == 'remove'])


def placement(home, path, data, ours, when_read):
    """How writing `data` to `path` under `home` stands: NEW, UPDATE, NOT_OURS, CHANGED_HERE, BLOCKED, or None when
    it is there. A link is never written through or backed up, so it blocks. `when_read` takes on_disk() of the
    path from the bytes read here."""
    target = Path(home) / path
    if through_link(home, target.parent):
        return BLOCKED
    parent = target.parent
    while parent != Path(home) and not parent.exists():
        parent = parent.parent
    if not parent.is_dir():
        return BLOCKED
    if not target.exists() and not target.is_symlink():
        when_read[path] = None
        return NEW
    if target.is_symlink() or not target.is_file():
        return BLOCKED
    current = target.read_bytes()
    when_read[path] = file_checksum(current)
    if current == data:
        return None
    if path not in ours:
        return NOT_OURS
    return UPDATE if file_checksum(current) == ours[path] else CHANGED_HERE


@dataclass
class Plan:
    """What a run will do, and what apply writes: the records, then the lock and the receipt.

    `records` are the changes; none means the machine already matches the folder. `absent` (the ids of named apps
    not found) and `left_alone` only inform. Presence is asked when the plan is made, once; apply never asks again.
    """
    records: list[Record]
    absent: list[str]
    left_alone: list[apps.App]
    person: Path
    home: Path
    lock: dict
    receipt: dict
    backups: str = ''  # this run's backup folder, from the home folder; unique to the run
    app_paths: frozenset[str] = frozenset()  # every path an app reads from: a removal never takes one away
    search_path: str = ''  # the PATH presence was asked of; an app's command runs from it
    core: core.Change | None = None  # the core's folder and links, set before the files
    existing: list[tuple[str, str]] = field(default_factory=list)  # (name, version) of each plugin skipped
    rules_missing: bool = False  # no rules.md in the person's folder: rules files are neither written nor removed
    no_rules_file: tuple[str, ...] = ()  # the named apps that read no global rules file
    cloud_features: tuple[str, ...] = ()  # the features named that a cloud session leaves out
    seen: dict = field(default_factory=dict)  # {path to write or remove: on_disk() of it when planned}
    warnings: tuple[str, ...] = ()  # what on this machine would undo a write (guards.py)
    interrupted: str = 'stopped; nothing written'  # what is true if apply is stopped now; apply keeps it so

    @property
    def waits(self):
        """Whether a person at a terminal is asked before the write: a file not ours, changed here or claimed is
        replaced, or anything is removed."""
        return any(record.action == 'remove' or record.action == 'place' and record.detail in REPLACED
                   for record in self.records)


def receipt_owners(receipt):
    """(owner, {'files': ...}) for each plugin of the receipt, then for rules.md, the generated which-skill and
    home/ when it has their sections."""
    return (sorted(receipt['plugins'].items()) + ([(RULES, receipt['rules'])] if 'rules' in receipt else [])
            + [(owner, receipt[owner]) for owner in (WHICH, HOME) if owner in receipt])


def folders(named):
    """{(kind, folder, format): the ids of the named apps that read it}, in the order config.json names the apps.

    Apps that read one folder share it, so its files are written once, for all of them."""
    owners = {}
    for app in named:
        for where in app.reads:
            owners.setdefault(where, []).append(app.id)
    return owners


def plugin_folders(named):
    """{Read: owners} of the folders a plugin's skills, commands and personas go to."""
    return {where: owners for where, owners in folders(named).items() if where.kind in adapt.FORMATS}


def own_reads(config, plugin, plugin_reads):
    """{Read: owners} of `plugin_reads` narrowed to the apps `plugin` goes to; a folder none of them reads drops."""
    mine = config.plugin_apps(plugin)
    narrowed = {where: [app for app in owners if app in mine] for where, owners in plugin_reads.items()}
    return {where: owners for where, owners in narrowed.items() if owners}


def reach(entry, plugin_reads):
    """The ids of every app that reads a folder the plugin of this receipt entry was placed for: an app sharing the
    folder reads it too, whether or not the plugin names it."""
    placed = {tuple(read[:3]) for read in entry.get('reads', [])}
    return {app for where, owners in plugin_reads.items() if tuple(where) in placed for app in owners}


def placed_for(plugin_reads):
    """The folders a plugin was adapted for and the apps reading each, as the receipt keeps them."""
    return sorted([*where, sorted(owners)] for where, owners in plugin_reads.items())


def pipe_signature(person, steps):
    """The pipe as the receipt keeps it: each step, a script with the checksum of its file, so a changed script
    adapts every plugin again."""
    return [f'{step} {file_checksum((Path(person) / step).read_bytes())}' if pipe.is_script(step) else step
            for step in steps]


def checked_here(was, checksum, signature):
    """Whether this machine's receipt shows these fetched files through the same steps up to the security check:
    the check then has nothing new to see (D25)."""
    if pipe.CHECK not in signature:
        return False
    upto = signature[:signature.index(pipe.CHECK) + 1]
    return was.get('checksum') == checksum and was.get('pipe', [])[:len(upto)] == upto


def existing(config, lock, receipt, plugin_reads, signature, declared):
    """The names of the plugins that exist (D25, D36): skipped, neither fetched, checked nor adapted again.

    One exists when config.json's version, the lock's checksum and the adapter revision match the receipt, it went
    to the same folders for the same apps after the same plugins through the same pipe (its `signature`), and the
    core's features are the same. Each before it must exist too, so a name an earlier plugin takes up or gives up
    (D28) always reaches the later ones; one blocked or not fetched makes every later one needed until it installs.
    One whose recorded dependencies no longer meet config.json (name, order, version) or no longer go to each of its
    apps does not exist, so the plan blocks it. A dependency installed that config.json no longer names counts as
    listed first, at its lock's version and its receipt's apps: the plan holds it back while a plugin needs it, as
    plan() orders a held one.
    """
    if sorted(config.features) != receipt.get('core', {}).get('features', []):
        return []
    found, names = [], [plugin.name for plugin in config.plugins]
    unnamed = sorted(name for name in lock['plugins'] if name in receipt['plugins'] and name not in names)
    order = [*unnamed, *names]
    for index, plugin in enumerate(config.plugins):
        before = order[:len(unnamed) + index]
        was = receipt['plugins'].get(plugin.name, {})
        wanted = {'version': plugin.version, 'checksum': was.get('checksum'), 'adapter': ADAPTER_REVISION,
                  'reads': placed_for(own_reads(config, plugin, plugin_reads)), 'after': names[:index],
                  'pipe': signature}
        as_installed = {key: was.get(key) for key in wanted}
        as_locked = {key: lock['plugins'].get(plugin.name, {}).get(key) for key in ('version', 'checksum', 'adapter')}
        if as_installed != wanted or as_locked != {key: wanted[key] for key in as_locked} \
                or requires.unmet(was.get('requires', []), order, len(before),
                                  {**{name: lock['plugins'][name]['version'] for name in unnamed},
                                   **{each.name: each.version for each in config.plugins[:index]}}) \
                or requires.unreached(was.get('requires', []),
                                      {name: reach(receipt['plugins'].get(name, {}), plugin_reads) for name in before},
                                      {app: declared[app].name for app in config.plugin_apps(plugin) if declared[app].takes_plugins}):
            break
        found.append(plugin.name)
    return found


def needed(person):
    """The plugins config.json names that a run has to fetch: all but those that exist. Read before any fetch."""
    declared = apps.declared()
    config, _ = cloud.narrowed(read_config(person, tuple(declared)), cloud.local_only(core.SOURCE),
                               core.CORE['features'])
    plugin_reads = plugin_folders([declared[app] for app in config.apps])
    skipped = existing(config, read_lock(person), read_receipt(person), plugin_reads,
                       pipe_signature(person, config.pipe), declared)
    return [plugin for plugin in config.plugins if plugin.name not in skipped]


def findings(plugin, item, named, parts):
    """The skipped record for each kind an app cannot load, and a not-carried record for each part left."""
    skipped = [Record('skipped', app.id, plugin, f'{app.name} loads no {adapt.KIND_NAMES[kind]}')
               for app in named if app.takes_plugins
               for kind in adapt.FORMATS if parts[kind] and kind not in {where.kind for where in app.reads}]
    return skipped + [Record('not carried', plugin, plugin, line) for line in adapt.not_carried(item)]


def refusals(kind, form, name, sources, readers):
    """(app, why) for each of `readers`, the apps of one folder, that cannot be given this item."""
    def why(app):
        if kind == 'commands':
            return adapt.acted_on(form, sources, app.name)
        if kind == 'agents' and app.persona_names and not re.fullmatch(app.persona_names, name):
            return f'{app.name} takes a name matching {app.persona_names} only'
        return ''
    return [(app, reason) for app in readers if (reason := why(app))]


def without(app, name, keys):
    """The line for a persona that reaches `app` without `keys`, and what that means there."""
    means = {'tools': 'has every tool' if app.all_tools else "has the app's default tools",
             'model': "runs on the session's model",
             'disallowedTools': 'loses none of the tools it names to take away'}
    return (f'{" and ".join(keys)} of the persona {name}, for {app.name}: there it '
            f'{" and ".join(means[key] for key in keys)}')


def strands(config, lock, receipt, new_lock, new_receipt, plugin_reads, declared, held, placed_here):
    """{dependency: [(a plugin installed after this run, what it needs)]} for each dependency whose change takes from a
    plugin installed after this run, placed or kept, what it had: a version in the range its receipt recorded, or an
    app it is installed for. What was not met before counts for nothing, so a pair already broken holds no change
    back. A held dependency counts at what config.json asks of it; any other at what this run leaves. Order is not
    asked: it is for the plugins placed."""
    named = {plugin.name: plugin for plugin in config.plugins}

    def after_run(name):
        """(version or None, reach) of `name` once this run is applied, or once its hold is let go."""
        if name not in held:
            return new_lock['plugins'].get(name, {}).get('version'), \
                reach(new_receipt['plugins'].get(name, {}), plugin_reads)
        if name not in named:
            return None, set()
        return named[name].version, reach({'reads': placed_for(own_reads(config, named[name], plugin_reads))},
                                          plugin_reads)

    def in_range(version, spec):
        return version is not None and (spec is None or requires.satisfies(version, spec) is not False)

    found = {}
    for name, entry in new_receipt['plugins'].items():
        version = new_lock['plugins'].get(name, {}).get('version') or entry.get('version')
        moves = name in placed_here and lock['plugins'].get(name, {}).get('version') != version
        who = f'{name} {version} ' + ('is placed' if moves else 'stays installed')
        apps_of = {app for read in entry.get('reads', []) for app in read[3]
                   if app in config.apps and declared[app].takes_plugins}
        for need, spec in entry.get('requires', []):
            if need not in lock['plugins'] or need not in receipt['plugins']:
                continue  # never installed here: nothing to hold back
            now, reaches = after_run(need)
            out_of_range = in_range(lock['plugins'][need]['version'], spec) and not in_range(now, spec)
            lost = sorted(declared[app].name
                          for app in apps_of & reach(receipt['plugins'][need], plugin_reads) - reaches)
            if out_of_range or lost:
                wants = need + (f' {spec}' if spec else '') + (f' on {", ".join(lost)}' if lost and now else '')
                found.setdefault(need, []).append((who, wants))
    return found


def plan(person, fetched, home, path=None, source=core.SOURCE):
    """The plan over the three folders; nothing is written. `path` is the PATH presence is asked of (default: this
    process's).

    A change to a dependency that would take from a plugin installed after the run what it needs is held back: the
    plan is made again with it held, and again without each hold the result no longer needs, until it settles. A
    name let go once and needed again stays held, its line naming the earlier pass that needed it: each name is
    added at most twice and let go at most once, so this stops within 3n+1 passes, n the plugins in both the lock and
    the receipt (only those can be held)."""
    held, let_go, kept_held, asked = {}, set(), set(), {}
    while True:
        result, holds = one_pass(person, fetched, home, path, source, held, asked)
        more, needless = holds.keys() - held.keys(), held.keys() - holds.keys() - kept_held
        if not more and not needless:
            return result
        kept_held |= more & let_go
        let_go |= needless
        held = {name: holds.get(name) or held[name] for name in (held.keys() | more) - needless}


def one_pass(person, fetched, home, path, source, held, asked):
    """(the plan with the changes of `held` held back, strands() of its result). `held` is {name: [(who, what it
    needs)] of the last pass that needed it}, said when this pass's result no longer needs it."""
    declared = apps.declared()
    local = cloud.local_only(source)
    config, cloud_features = cloud.narrowed(read_config(person, tuple(declared)), local, core.CORE['features'])
    named = [declared[app] for app in config.apps]
    reads = folders(named)
    plugin_reads = plugin_folders(named)
    lock, receipt = read_lock(person), read_receipt(person)
    previous = {target: entry for _, owned in receipt_owners(receipt) for target, entry in owned['files'].items()}
    ours = {target: entry['checksum'] for target, entry in previous.items()}
    backups = f'{STATE}/backups/{datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")}'
    # Both are built from what this run places: an entry they lose is removed from the machine below.
    new_lock, new_receipt = {'plugins': {}}, {'plugins': {}}
    recorded = security.recorded_checksums(fetched)
    carried = bundle.read(fetched)  # None unless the fetched items are a bundle's
    the_core = core.plan(home, config, declared, named, receipt, source)
    # A core skill's link holds its name in that skill folder: a plugin's skill of the name gives way (D28's rule).
    checks, places, owner_of_item = [], [], {tuple(path.rsplit('/', 1)): 'core' for path in the_core.skills}
    skill_folders = {where: owners for where, owners in reads.items() if where.kind == 'skills'}
    owner_of_item |= {(where.path, WHICH): WHICH for where in skill_folders}
    shadowed = {}  # {(plugin, kind, name): the winner}
    signature = pipe_signature(person, config.pipe)
    existing_names, existing_plugins = existing(config, lock, receipt, plugin_reads, signature, declared), []
    went_through, ran_on = [], {}  # the plugins the pipe took, and each script's, in order
    scratch = tempfile.TemporaryDirectory(prefix='ai-dotfiles-pipe-')  # each plugin's copy
    when_read = {}  # on_disk() of a path before what the plan writes there was computed: the pipe takes time

    def place(target, data, mode, source, owners, files, claim_equal=False):
        """Plan writing `data` to `target` from `source` (a plugin's name, rules.md, which-skill or home/) for the
        apps `owners`, and claim it in `files`; with `claim_equal`, a file already holding `data` is claimed too."""
        state = placement(home, target, data, ours, when_read)
        # Claimed: still the bytes the person had, never written by a run. Any write ends it.
        claimed = state is None and (previous[target].get('claimed', False) if target in ours else claim_equal)
        if state == UPDATE and previous[target].get('claimed'):
            state = CLAIMED
        backup = f'{backups}/{target}' if state in REPLACED else ''
        if state is not None:
            places.append(Record('place', target, source, state, data, mode, tuple(owners), backup))
        if state in (NEW, UPDATE, *REPLACED) or (state is None and (target in ours or claim_equal)):
            # The first backup is the person's own file from before the installer; a removal restores it.
            kept = previous.get(target, {}).get('backup') or backup
            files[target] = {'checksum': file_checksum(data), 'apps': owners, **({'backup': kept} if kept else {}),
                             **({'claimed': True} if claimed else {})}
        elif state == BLOCKED and target in previous:
            files[target] = previous[target]  # apply refuses this run; nothing of it is removed

    def keep_named(name):
        """The lock says what was installed: a plugin not installed now keeps its lock and receipt entries, its
        files and the names it holds (D28)."""
        if name in lock['plugins']:
            new_lock['plugins'][name] = lock['plugins'][name]
        was = receipt['plugins'].get(name)
        if was is not None:
            new_receipt['plugins'][name] = was
            for folder, item_name in was.get('items', []):
                owner_of_item.setdefault((folder, item_name), name)

    def keep_installed(plugin):
        keep_named(plugin.name)

    def still_installed(plugin):
        """What this machine still has of `plugin`, by its receipt."""
        was = receipt['plugins'].get(plugin.name)
        version = was and (was.get('version') or lock['plugins'].get(plugin.name, {}).get('version'))
        return f'{version} stays installed' if version else 'nothing installed here'
    names = [each.name for each in config.plugins]
    placed_here = set()
    held_at = {}  # {held plugin: (its record's index in checks, the rest of its detail)}: why is known once all placed
    for name in sorted(held.keys() - set(names)):  # config.json no longer names it, but a plugin installed needs it
        keep_named(name)
        held_at[name] = len(checks), None
        checks.append(Record('blocked', name, name))
    for index, plugin in enumerate(config.plugins):
        locked = lock['plugins'].get(plugin.name)
        if plugin.name in held and plugin.name not in existing_names:
            # Held at the version installed, it is only fewer apps that wait.
            waits = 'the narrower apps not applied' if locked and locked['version'] == plugin.version \
                else f'{plugin.version} not installed'
            held_at[plugin.name] = len(checks), [waits, still_installed(plugin)]
            checks.append(Record('blocked', plugin.name, plugin.name))
            keep_installed(plugin)
            continue
        if plugin.name in existing_names:
            keep_installed(plugin)
            existing_plugins.append((plugin.name, plugin.version))
            continue
        item = Path(fetched) / plugin.name
        if not item.is_dir() or not bundle.holds(carried, plugin):
            checks.append(Record('not fetched', plugin.name, plugin.name,
                                 f'{plugin.version} is not among the fetched items; {still_installed(plugin)}'))
            keep_installed(plugin)
            continue
        entry = {'version': plugin.version, 'checksum': tree_checksum(item), 'adapter': ADAPTER_REVISION}
        refused = [] if carried is None else bundle.blocks(plugin.version, entry['checksum'],
                                                           recorded.get(plugin.name), locked)
        if refused:
            checks.append(Record('blocked', plugin.name, plugin.name,
                                 '; '.join([*refused, f'{plugin.version} not installed', still_installed(plugin)])))
            keep_installed(plugin)
            continue
        went_through.append(plugin.name)
        copy = Path(scratch.name) / plugin.name
        pipe.copy_of(item, copy)
        # Checked once here: a new adapter revision alone adapts it again unchecked (D25).
        check = None if checked_here(receipt['plugins'].get(plugin.name, {}), entry['checksum'], signature) else \
            partial(security.check, version=plugin.version, checksum=entry['checksum'],
                    recorded=recorded.get(plugin.name), locked=locked)
        blocks, notes, ran = pipe.through(person, config.pipe, copy, check)
        checks += [Record('check', plugin.name, plugin.name, note) for note in notes]
        for step in ran:
            ran_on.setdefault(step, []).append(plugin.name)
        parts = {}
        if not blocks:
            try:
                parts = {kind: adapt.held(copy, kind) for kind in adapt.FORMATS}
            except adapt.Unreadable as error:
                blocks = [str(error)]
        needs = []
        if not blocks:
            # A held plugin config.json no longer names counts as listed first: it stays installed before the rest.
            order = [*sorted(held.keys() - set(names)), *names]
            before = order[:len(order) - len(names) + index]
            installed = {name: new_lock['plugins'][name]['version'] for name in before
                         if name in new_lock['plugins'] and name in new_receipt['plugins']}
            needs, more = requires.check(copy, order, len(order) - len(names) + index, installed)
            going = {app: declared[app].name for app in config.plugin_apps(plugin) if declared[app].takes_plugins}
            reached = {name: reach(new_receipt['plugins'].get(name, {}), plugin_reads) for name in installed}
            blocks = [*requires.misnamed(copy, plugin.name), *more, *requires.unreached(needs, reached, going)]
        if blocks:
            checks.append(Record('blocked', plugin.name, plugin.name,
                                 '; '.join([*blocks, f'{plugin.version} not installed', still_installed(plugin)])))
            keep_installed(plugin)
            continue
        new_lock['plugins'][plugin.name] = entry
        placed_here.add(plugin.name)
        left = sorted(local & set(parts['skills']))
        parts['skills'] = {name: files for name, files in parts['skills'].items() if name not in local}
        if receipt['plugins'].get(plugin.name, {}).get('checksum') != entry['checksum']:
            checks += [Record('not carried', plugin.name, plugin.name, f'its skill {name} stays out of a cloud session')
                       for name in left]
        cards = {name: adapt.skill_card(dict(files)[f'{name}/SKILL.md']) for name, files in parts['skills'].items()}
        if locked != entry:  # shown when the plugin is adapted, so a plan over a matching machine stays empty
            checks += findings(plugin.name, copy, [app for app in named if app.id in config.plugin_apps(plugin)],
                               parts)
        files, items = {}, []
        after = names[:index]
        # A folder several apps read (~/.agents/skills) is still read by all; the receipt names only the plugin's
        # own.
        mine = own_reads(config, plugin, plugin_reads)
        # What an app goes without is said when the plugin is adapted for it: a new release, or an app new to it.
        news = locked != entry or receipt['plugins'].get(plugin.name, {}).get('reads') != placed_for(mine)
        new_receipt['plugins'][plugin.name] = {**entry, 'reads': placed_for(mine), 'after': after,
                                               'pipe': signature, 'items': items, 'skills': cards,
                                               'files': files, **({'requires': needs} if needs else {})}
        for (kind, folder, form), owners in mine.items():
            for name, sources in parts[kind].items():
                # An item is the earlier plugin's, whole, when two hold one name (D28).
                winner = owner_of_item.get((folder, name), plugin.name)
                if winner != plugin.name:
                    shadowed.setdefault((plugin.name, kind, name), winner)
                    continue
                refused = refusals(kind, form, name, sources, [declared[app] for app in owners])
                if refused:  # nothing is placed, so the name stays free for a later plugin
                    if news:
                        checks += [Record('skipped', app.id, plugin.name,
                                          f'{adapt.KIND_SINGULAR[kind]} {name} not written: {why}')
                                   for app, why in refused]
                    continue
                owner_of_item[(folder, name)] = plugin.name
                items.append([folder, name])
                dropped = adapt.left_out(form, sources) if news and kind == 'agents' else []
                if dropped:
                    checks += [Record('not carried', plugin.name, plugin.name, without(declared[app], name, dropped))
                               for app in owners]
                for inside, data, mode in adapt.adapted(form, name, sources):
                    place(f'{folder}/{inside}', data, mode, plugin.name, owners, files)
    scratch.cleanup()
    holds = strands(config, lock, receipt, new_lock, new_receipt, plugin_reads, declared, held, placed_here)
    for name, (at, rest) in held_at.items():
        # Only a hold let go once and needed again can be left without a plugin needing it now: its earlier reason
        # may name a plugin this plan moves, so it is said as the earlier pass's.
        now = holds.get(name)
        why = [f'{who} and needs {"it" if rest is None else wants}' for who, wants in now or held[name]]
        if not now:
            why = [f'held from an earlier pass of this plan, where {"; ".join(why)}; the next run checks it again']
        checks[at] = replace(checks[at], detail='not removed: ' + '; '.join(why) if rest is None
                             else '; '.join([*why, *rest]))
    checks = pipe_records(config.pipe, went_through, ran_on) + checks + [
        Record('shadowed', name, plugin, f'its {adapt.KIND_SINGULAR[kind]} {name} gives way to {winner_name(winner)}')
        for (plugin, kind, name), winner in shadowed.items()]
    core_cards = {path: adapt.skill_card(skill_md) for path, skill_md in the_core.skill_files.items()}
    for where, owners in skill_folders.items():
        cards = active_skills(where.path, owner_of_item, core_cards, new_receipt['plugins'])
        if cards:
            files = new_receipt.setdefault(WHICH, {'files': {}})['files']
            place(f'{where.path}/{WHICH}/SKILL.md', adapt.which_skill(cards).encode(), 0o644, WHICH, owners, files)
    rules = Path(person) / RULES
    rule_reads = {where: owners for where, owners in reads.items() if where.kind == 'rules'}
    if rules.is_file():
        new_receipt['rules'] = {'files': {}}
        for where, owners in rule_reads.items():
            place(where.path, rules.read_bytes(), 0o644, RULES, owners, new_receipt['rules']['files'])
    elif 'rules' in receipt:
        new_receipt['rules'] = receipt['rules']  # nothing to write from, so nothing is taken away either
    tree = Path(person) / HOME
    if tree.is_dir():
        copied, was_copied = new_receipt.setdefault(HOME, {'files': {}})['files'], receipt.get(HOME, {'files': {}})
        for target, file, left in home_copies(tree, reserved_paths(declared, home, person)):
            if left:
                places.append(Record('left', target, HOME, left))
                if target in was_copied['files']:
                    copied[target] = was_copied['files'][target]  # left, so not taken away either
            else:
                place(target, file.read_bytes(), copy_mode(file, Path(home) / target), HOME, [], copied, claim_equal=True)
    placed = {target for _, owned in receipt_owners(new_receipt) for target in owned['files']}
    removals = []
    for name, entry in receipt_owners(receipt):
        for target, was in sorted(entry['files'].items()):
            if target in placed:
                continue
            when_read[target] = on_disk(Path(home) / target)
            record = removal(home, target, was, name, backups)
            if record:
                removals.append(record)
    wanted = {app: {**the_core.settings.get(app, {}), **config.settings.get(app, {})}
              for app in {*the_core.settings, *config.settings}}
    for target in config_paths(declared, named, receipt):
        with contextlib.suppress(OSError):  # a file the plan never reads may be unreadable
            when_read[target] = on_disk(Path(home) / target)
    merges, merged = settings.plan(home, named, wanted, config.defaults, receipt, backups)
    if merged:
        new_receipt['settings'] = merged
    pending = {record.path: record.data.decode() for record in merges if record.data}
    entries, holding = core.hooks(home, declared, named, the_core.chosen, receipt, pending, backups)
    pending |= {record.path: record.data.decode() for record in entries if record.data}
    if the_core.entry is not None or holding:
        new_receipt['core'] = {**(the_core.entry or {}), 'hooks': holding}
    search_path = os.environ.get('PATH', os.defpath) if path is None else path
    gone = [declared[app] for app in receipt.get('mcp', {}) if app in declared and declared[app] not in named]
    present = apps.present(named + gone, search_path, asked)  # an app left out of apps still takes its servers back
    absent = [app.id for app in named if app.command and app.id not in present]
    wanted_servers = {app.id: config.servers_for(app.id) for app in named}
    servers, kept = mcp.plan(home, declared, named, wanted_servers, receipt, present, pending, backups)
    if kept:
        new_receipt['mcp'] = kept
    records = (checks + the_core.records + sorted(places, key=lambda record: record.path)
               + merges + entries + servers + removals)
    for name in sorted({*lock['plugins'], *new_lock['plugins']}):
        before, entry = lock['plugins'].get(name), new_lock['plugins'].get(name)
        if before != entry:
            records.append(Record('lock', LOCK, name, lock_change(before, entry)))
    loose = others_can_reach(Path(person) / RECEIPT)
    if not records and (receipt != new_receipt or loose):
        records.append(Record('receipt', RECEIPT, detail='group or others can reach it; made 0o600' if loose else ''))
    places, removals = written_by(records)
    seen = {record.path: when_read[record.path] if record.path in when_read else on_disk(Path(home) / record.path)
            for record in places + removals}
    keys = {app.id: {*wanted.get(app.id, {}), *config.defaults.get(app.id, {})} for app in named}
    return Plan(records, absent, [app for app in named if app.left_alone], Path(person), Path(home), new_lock,
                new_receipt, backups, frozenset(where.path for app in declared.values() for where in app.reads),
                search_path, the_core.change, existing_plugins,
                rules_missing=bool(rule_reads) and not rules.is_file(),
                no_rules_file=tuple(app.name for app in named if app.takes_plugins
                                    and 'rules' not in {where.kind for where in app.reads}),
                cloud_features=cloud_features, seen=seen,
                warnings=tuple(guards.warnings(home, named, rules, merges, keys, os.environ))), holds


def others_can_reach(path):
    """Whether a file is there that the person's group or others have any permission on."""
    return path.is_file() and bool(path.stat().st_mode & 0o077)


def active_skills(folder, owner_of_item, core_cards, plugins):
    """{name: card} of the skills placed in the skill `folder`: each core skill linked there, and each winning
    plugin's (`plugins` is the new receipt's section, which keeps their cards)."""
    cards = {}
    for (where, name), owner in owner_of_item.items():
        if where != folder or owner == WHICH:
            continue
        card = core_cards.get(f'{folder}/{name}') if owner == 'core' else \
            plugins.get(owner, {}).get('skills', {}).get(name)
        if card:
            cards[name] = card
    return cards


def winner_name(winner):
    return {'core': 'the core', WHICH: f'the generated {WHICH}'}.get(winner, f'{winner}, earlier in config.json')


def pipe_records(steps, went_through, ran_on):
    """A record per script of the person's, and one when the security check is left out, once a plugin went
    through the pipe."""
    if not went_through:
        return []
    records = [Record('step', step, 'pipe', 'your script, which the security check cannot vet; ran on '
                      + (', '.join(ran_on[step]) if step in ran_on else 'no plugin, each was blocked before it'))
               for step in steps if pipe.is_script(step)]
    if pipe.CHECK not in steps:
        records.append(Record('step', pipe.CHECK, 'pipe', f'off: config.json\'s pipe leaves it out; '
                              f'{", ".join(went_through)} not checked'))
    return records


IGNORED = {'.DS_Store'}  # Finder writes one into any folder it shows


def home_copies(tree, reserved):
    """(path from the home folder, source file, why it is left or '') of each file and link in the person's home/,
    in path order. A linked folder is listed, never entered. A folder that cannot be read stops the plan: its files
    would otherwise read as taken out of home/, and be removed."""
    def unreadable(error):
        raise ConfigError(f'{HOME}/: cannot read {error.filename}: {error.strerror}')

    for folder, subfolders, names in os.walk(tree, onerror=unreadable):
        for name in sorted(names + [each for each in subfolders if Path(folder, each).is_symlink()]):
            if name not in IGNORED:
                file = Path(folder, name)
                target = file.relative_to(tree).as_posix()
                yield target, file, why_left(file, target, reserved)


def why_left(file, target, reserved):
    """Why the home/ file `file` is not copied to `target`, or '' when it is."""
    if file.is_symlink():
        return 'a link in home/; links are not copied'
    folded = target.casefold()
    for path, why in reserved.items():
        if folded == path or folded.startswith(f'{path}/'):
            return why
    return '' if os.access(file, os.R_OK) else 'cannot be read'


def reserved_paths(declared, home, person):
    """{path from the home folder, case folded as a Mac's disk compares them: why home/ leaves it}.

    Each path the installer writes for an app, named or not (so naming it later clashes with nothing), each it keeps
    for itself, and the person's folder when it sits under the home folder.
    """
    own = "the installer's own"
    reserved = {STATE: own, core.SHARE: own, core.COMMAND: own, core.DOOR_PYTHON: own, **dict.fromkeys(core.COMMANDS, own)}
    for app in declared.values():
        held = (app.mcp, app.hooks, app.extensions)
        for path in [where.path for where in app.reads] + [each.path for each in held if each]:
            reserved.setdefault(path, f'a path the installer writes for {app.name}; set it through config.json')
    folder, under = Path(person).resolve(), Path(home).resolve()
    if folder != under and folder.is_relative_to(under):
        reserved[folder.relative_to(under).as_posix()] = 'your folder itself'
    return {path.casefold(): why for path, why in reserved.items()}


def removal(home, target, was, plugin, backups):
    """The record that takes `target` off the machine, or None when there is nothing to do.

    The person's own file comes back from its backup. A file changed since the installer wrote it is backed up first.
    Left in place: a claimed file still unchanged, which no run wrote, and a link or a folder there now.
    """
    path = Path(home) / target
    if through_link(home, path.parent) or path.is_symlink() or (path.exists() and not path.is_file()):
        return Record('left', target, plugin, 'no longer a file the installer wrote')
    backup = was.get('backup', '')
    restore = backup if backup and (Path(home) / backup).is_file() else ''
    if not path.exists() and not restore:
        return None
    changed = path.exists() and file_checksum(path.read_bytes()) != was['checksum']
    action = f'restore ~/{restore}' if restore else f'remove; its backup ~/{backup} is gone' if backup else 'remove'
    if was.get('claimed') and not changed:
        return Record('left', target, plugin, CLAIMED)
    return Record('remove', target, plugin, f'{CHANGED_HERE}; {action}' if changed else action,
                  backup=f'{backups}/{target}' if changed else '', restore=restore)


def lock_change(before, after):
    if after is None:
        return 'removed'
    if before is None:
        return f'new at {after["version"]}'
    if before.get('version') != after['version']:
        return f'{before.get("version")} -> {after["version"]}'
    return 'checksum or adapter revision changed'


def key_at_terminal():
    """Wait for Enter when a person is at a terminal; Ctrl-C raises KeyboardInterrupt. Without one, go on."""
    if sys.stdin.isatty() and sys.stdout.isatty():
        input('Enter to go on, Ctrl-C to stop ')


def apply(plan, ask=key_at_terminal):
    """Write the plan: the backups, every placement and settings file, then the lock and the receipt; on a failure
    everything written goes back. When the plan waits, `ask` is called once first (None: no terminal, no wait); an
    interrupt there writes nothing. A path to write or remove that no longer holds what the plan saw stops the run:
    all are checked before the first write, and each again just before its own."""
    blocked = [record.path for record in plan.records if record.detail == BLOCKED]
    if blocked:
        raise RuntimeError(f'{BLOCKED}; nothing written: {", ".join(blocked)}')
    if plan.waits and ask is not None:
        ask()
    expected = dict(plan.seen)  # follows this run's own writes: two records can write one file

    def unchanged(*paths):
        changed = [f'~/{path}' for path in paths  # no planned path had a linked folder above it
                   if through_link(plan.home, (plan.home / path).parent) or on_disk(plan.home / path) != expected[path]]
        if changed:
            raise RuntimeError(f'{", ".join(changed)} changed since the plan; run again')

    unchanged(*expected)
    places, removals = written_by(plan.records)
    commands = [record for record in plan.records if record.steps]
    kept = [(plan.home / record.backup, *contents(plan.home / record.path))
            for record in places + removals if record.backup]
    undo, taken_back, core_undo = [], [], []
    running = None  # the app's command step under way
    running_path = before_running = None  # its file, and what that held before it ran
    commanded = set()  # files an app's own command of this run rewrote: what it wrote there is not known
    plan.interrupted = 'stopped while putting back; not everything is as it was' + (
        f'; backups are in ~/{plan.backups}' if kept else '')  # stands only if the rollback is stopped too
    try:
        if plan.core:
            core.apply(plan.home, plan.core, core_undo)
        if kept:  # backups hold copies of the person's files
            private_folder(plan.home / STATE / 'backups')
            private_folder(plan.home / plan.backups)
        for target, data, mode in kept:
            write_bytes(target, data, mode)
        for record in places:
            target = plan.home / record.path
            unchanged(record.path)
            expected[record.path] = file_checksum(record.data)
            undo.append((*before_writing(target), expected[record.path]))
            write_bytes(target, record.data, record.mode)
        for record in removals:
            target = plan.home / record.path
            unchanged(record.path)
            restored = contents(plan.home / record.restore) if record.restore else None
            undo.append((*before_writing(target), file_checksum(restored[0]) if restored else None))
            if restored:
                write_bytes(target, *restored)
            else:
                target.unlink(missing_ok=True)
                remove_empty_folders(plan.home, target.parent, plan.app_paths)
        for record in commands:
            commanded.add(plan.home / record.path)
            for step in record.steps:
                running_path = plan.home / record.path
                before_running = on_disk(running_path)
                running = step  # last: a Ctrl-C before it finds the path and snapshot already set
                run_command(plan, step.run)
                taken_back.append(step.undo)
                running = None
            if record.read_back:
                mcp.read_back(plan.home, record.path, record.read_back)
        # The receipt holds values read from the person's settings files; the lock is committed and holds none.
        for target, data, mode in ((plan.person / LOCK, plan.lock, 0o644), (plan.person / RECEIPT, plan.receipt, 0o600)):
            undo.append((*before_writing(target), file_checksum(json_bytes(data))))
            write_json(target, data, mode)
    except BaseException as error:
        # Every path and command is tried: one that cannot be put back must not keep the others from it.
        stuck = []
        # A command stopped by Ctrl-C may have written already; one that failed is taken to have written nothing.
        # Its undo may fail only because the command wrote nothing (the server is absent, or still there): then the
        # file holding what it held before is not stuck. A file that cannot be read is taken as changed.
        if (running and isinstance(error, KeyboardInterrupt) and not ran(plan, running.undo)
                and not unchanged_file(running_path, before_running)):
            stuck.append(f'`{" ".join(running.run)}` (stopped while it ran)')
        stuck += [' '.join(back) for back in reversed(taken_back) if not ran(plan, back)]
        stuck += dict.fromkeys(why for target, before, wrote in reversed(undo)
                               if (why := put_back(plan.home, target, before, wrote, target in commanded)))
        for step in reversed(core_undo):
            step()
        if stuck:  # the backups may then hold the only copy of what was there
            backups = f'; backups kept in ~/{plan.backups}' if kept else ''
            error.add_note(f'not put back: {", ".join(stuck)}{backups}')
        elif kept:
            shutil.rmtree(plan.home / plan.backups, ignore_errors=True)
        plan.interrupted = f'stopped; {"not everything" if stuck else "what was written"} is put back'
        raise
    plan.interrupted = 'stopped; everything was written'
    if plan.core:
        core.finish(plan.home, plan.core)
    return plan


def remove_empty_folders(home, folder, kept):
    """Each folder from `folder` up while it is empty, stopping at a folder an app reads from (`kept`).

    Below such a folder, a folder is one item's (a skill's), so the installer made it; the app's folder and those
    above it may be the person's, so they stay even when empty. A rules file sits in no such folder, so its own
    folder stays."""
    if not below_an_app_folder(folder.relative_to(home), kept):
        return
    while folder != home and folder.relative_to(home).as_posix() not in kept and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent


def run_command(plan, command):
    """An app's own command, run against the planned home folder and PATH."""
    subprocess.run(command, env={**os.environ, 'HOME': str(plan.home), 'PATH': plan.search_path}, check=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def unchanged_file(path, before):
    try:
        return on_disk(path) == before
    except OSError:
        return False


def ran(plan, command):
    try:
        run_command(plan, command)
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def put_back(home, target, before, wrote, commanded=False):
    """Return `target` to `before` ((bytes, mode), or None when it did not exist). A file that no longer holds what
    this run wrote (`wrote`, as on_disk gives it) was saved by someone else and is left, unless an app's command of
    this run rewrote it too (`commanded`: Gemini keeps its settings and MCP servers in one file, and its `mcp remove`
    reformats it). '' when put back, else what to tell the person."""
    shown = f'~/{target.relative_to(home).as_posix()}' if target.is_relative_to(home) else str(target)
    try:
        if (target.is_file() and contents(target) == before) or (before is None and on_disk(target) is None):
            return ''
        if on_disk(target) != wrote and not commanded:
            return f'{shown} (changed during the run)'
        if before is None:
            target.unlink(missing_ok=True)
        else:
            write_bytes(target, *before)
    except OSError:
        return shown
    return ''


def below_an_app_folder(folder, kept):
    return any(folder.is_relative_to(each) and folder.as_posix() != each for each in kept)


def contents(path):
    """(bytes, mode) of a file."""
    return path.read_bytes(), path.stat().st_mode & 0o777


def before_writing(target):
    """(target, (bytes, mode)) to put back, or (target, None) when it did not exist."""
    return target, contents(target) if target.is_file() else None


def render(plan):
    """The plan as lines for a person; a view over it, nothing more."""
    lines = []
    for record in plan.records:
        backup = f'; backup ~/{record.backup}' if record.backup else ''
        if record.action == 'place':
            apps = f' for {", ".join(record.apps)}' if record.apps else ''
            lines.append(f'place    ~/{record.path}    {record.plugin}{apps} ({record.detail}{backup})')
        elif record.action in ('remove', 'settings', 'hooks', 'mcp', 'core', 'link'):
            lines.append(f'{record.action:<8} ~/{record.path}    {record.plugin} ({record.detail}{backup})')
        elif record.action == 'skipped':
            lines.append(f'skipped  {record.plugin} for {record.path}: {record.detail}')
        elif record.action == 'step':
            lines.append(f'pipe     {record.path}: {record.detail}')
        elif record.action == 'left':
            lines.append(f'left     ~/{record.path}    {record.plugin} ({record.detail})')
        elif record.action in ('lock', 'blocked', 'not fetched', 'check', 'not carried', 'shadowed'):
            lines.append(f'{record.action:<8} {record.plugin}: {record.detail}')
        else:
            why = f' ({record.detail})' if record.detail else ''
            lines.append(f'receipt  {record.path}{why}')
    lines += [f'plugins  {name} {version} exists, skipped' for name, version in plan.existing]
    if plan.absent:
        lines.append(f'apps     not found here: {", ".join(plan.absent)} (their files are written anyway)')
    lines += [f'apps     {app.name}: left alone; {app.left_alone}' for app in plan.left_alone]
    if plan.rules_missing:
        lines.append(f'rules    no {RULES} in the folder: no rules file is written or removed')
    lines += [f'rules    {name} reads no global rules file' for name in plan.no_rules_file]
    if plan.cloud_features:
        lines.append(f'cloud    features left out: {", ".join(plan.cloud_features)}')
    lines += [f'warning  {line}' for line in plan.warnings]
    return '\n'.join(lines) if plan.records else '\n'.join(['nothing to do', *lines])
