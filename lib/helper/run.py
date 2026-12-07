"""The run: a person's folder, the fetched items and a home folder in; the plan as records out, and written on apply.

Stages, in order: read config.json, the lock and the receipt; adapt each plugin; work out the placements; build the
plan; write the files, then the lock, then the receipt. A plan over folders that already match is empty.

The fetched items are a folder holding, per plugin, its unpacked package in a folder of the plugin's name, as
the fetch (or an unpacked bundle) leaves them. Paths in records and in the receipt are relative to the home
folder.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import shutil
import sys

from . import apps, security
from .folder import LOCK, RECEIPT, read_config, read_lock, read_receipt, write_bytes, write_json

# Raised whenever the adapter writes something different for the same plugin, so every machine adapts it again.
ADAPTER_REVISION = 1

# The helper's own state, under the home folder and never in the person's folder: backups hold a person's files.
STATE = '.local/state/ai-dotfiles/helper'

NEW = 'new'
UPDATE = 'update'
NOT_OURS = 'not ours'
CHANGED_HERE = 'changed on this machine since the last run'
BLOCKED = 'a link or a folder in the way'
REPLACED = (NOT_OURS, CHANGED_HERE)  # backed up first, and the run waits for a key when a terminal is attached


@dataclass(frozen=True)
class Record:
    """One change the run will make, or one finding. `action` is place (a file), lock (an entry of the lock),
    receipt, blocked (a plugin skipped, `detail` says why) or check (what the security check shows, blocking
    nothing)."""
    action: str
    path: str
    plugin: str = ''
    detail: str = ''
    source: Path | None = field(default=None, compare=False, repr=False)
    apps: tuple[str, ...] = ()  # place: the apps that read the file
    backup: str = ''            # place: where the file it replaces is kept, from the home folder


def file_checksum(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def tree_checksum(folder):
    """One checksum of a fetched item's files: their relative paths and contents, in path order.

    Taken over the unpacked folder, not the archive npm makes, so a fetch and a bundle give the same value.
    """
    digest = hashlib.sha256()
    for path in sorted(Path(folder).rglob('*'), key=lambda each: each.relative_to(folder).as_posix()):
        if path.is_symlink():
            content = b'link:' + os.readlink(path).encode()
        elif path.is_file():
            content = path.read_bytes()
        else:
            continue
        digest.update(path.relative_to(folder).as_posix().encode() + b'\0')
        digest.update(hashlib.sha256(content).digest())
    return 'sha256-tree:' + digest.hexdigest()


def through_link(root, path):
    """Whether `path`, or a folder between `root` and it, is a link."""
    relative = Path(path).relative_to(root)
    return any((Path(root) / Path(*relative.parts[:depth])).is_symlink() for depth in range(1, len(relative.parts) + 1))


def skill_files(item):
    """(path inside the skill folder, source file) for every file of every skill the plugin holds.

    A link is never followed, so nothing outside the plugin is placed; the security check (#196) blocks a plugin
    that holds one.
    """
    skills = item / 'skills'
    if skills.is_symlink():
        return []
    return [(source.relative_to(skills).as_posix(), source)
            for skill_md in sorted(skills.glob('*/SKILL.md')) if not through_link(skills, skill_md)
            for source in sorted(skill_md.parent.rglob('*'))
            if source.is_file() and not through_link(skills, source)]


def placement(home, path, data, ours):
    """How writing `data` to `path` under `home` stands: NEW, UPDATE, one of REPLACED, BLOCKED, or None when it is
    there. A link is never written through or backed up, so it blocks."""
    target = Path(home) / path
    if through_link(home, target.parent):
        return BLOCKED
    if not target.exists() and not target.is_symlink():
        return NEW
    if target.is_symlink() or not target.is_file():
        return BLOCKED
    current = target.read_bytes()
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

    @property
    def waits(self):
        """Whether a person at a terminal is asked before the write: a file not ours, or changed here, is replaced."""
        return any(record.detail in REPLACED for record in self.records)


def skill_folders(named):
    """{skill folder: the ids of the named apps that read it}, in the order config.json names the apps."""
    owners = {}
    for app in named:
        if app.skills:
            owners.setdefault(app.skills, []).append(app.id)
    return owners


def plan(person, fetched, home, path=None):
    """The plan over the three folders; nothing is written. `path` is the PATH presence is asked of (default: this
    process's)."""
    declared = apps.declared()
    config = read_config(person, tuple(declared))
    named = [declared[app] for app in config.apps]
    folders = skill_folders(named)
    lock, receipt = read_lock(person), read_receipt(person)
    previous = {target: entry for plugin in receipt['plugins'].values() for target, entry in plugin['files'].items()}
    ours = {target: entry['checksum'] for target, entry in previous.items()}
    backups = f'{STATE}/backups/{datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")}'
    # A plugin no longer named keeps its entries, as its files are still on the machine: removal is #195's.
    new_lock = {'plugins': dict(lock['plugins'])}
    new_receipt = {'plugins': {name: {'files': dict(entry['files'])} for name, entry in receipt['plugins'].items()}}
    recorded = security.recorded_checksums(fetched)
    checks, places, owner_of_skill, owner_of_path = [], [], {}, {}
    for plugin in config.plugins:
        item = Path(fetched) / plugin.name
        if not item.is_dir():
            raise ValueError(f'{plugin.name} {plugin.version} is not among the fetched items in {fetched}')
        entry = {'version': plugin.version, 'checksum': tree_checksum(item), 'adapter': ADAPTER_REVISION}
        locked = lock['plugins'].get(plugin.name)
        # Checked once, when it came in: a new adapter revision alone adapts it again unchecked (D25).
        if locked is None or (locked['version'], locked['checksum']) != (entry['version'], entry['checksum']):
            blocks, notes = security.check(item, plugin.version, entry['checksum'], recorded.get(plugin.name), locked)
            checks += [Record('check', plugin.name, plugin.name, note) for note in notes]
            if blocks:
                # The lock says what was installed: a blocked plugin keeps its old entry, and its files stay.
                checks.append(Record('blocked', plugin.name, plugin.name, '; '.join(blocks)))
                continue
        new_lock['plugins'][plugin.name] = entry
        files = new_receipt['plugins'].setdefault(plugin.name, {'files': {}})['files']
        for folder, owners in folders.items():
            for inside, source in skill_files(item):
                skill = f'{folder}/{inside.split("/")[0]}'
                # A skill is the earlier plugin's, whole, when two hold one name (D28).
                if owner_of_skill.setdefault(skill, plugin.name) != plugin.name:
                    continue
                target = f'{folder}/{inside}'
                owner_of_path[target] = plugin.name
                data = source.read_bytes()
                state = placement(home, target, data, ours)
                backup = f'{backups}/{target}' if state in REPLACED else ''
                if state is not None:
                    places.append(Record('place', target, plugin.name, state, source, tuple(owners), backup))
                if state in (NEW, UPDATE, *REPLACED) or (state is None and target in ours):
                    files[target] = {'checksum': file_checksum(data), 'apps': owners}
                    # The first backup is the person's own file from before the helper; removal (#195) restores it.
                    kept = previous.get(target, {}).get('backup') or backup
                    if kept:
                        files[target]['backup'] = kept
    for name, entry in new_receipt['plugins'].items():
        for target in [target for target in entry['files'] if owner_of_path.get(target, name) != name]:
            del entry['files'][target]  # another plugin places it now
    records = checks + sorted(places, key=lambda record: record.path)
    for name, entry in sorted(new_lock['plugins'].items()):
        before = lock['plugins'].get(name)
        if before != entry:
            records.append(Record('lock', LOCK, name, lock_change(before, entry)))
    if not records and receipt != new_receipt:
        records.append(Record('receipt', RECEIPT))
    absent = [app.id for app in apps.missing(named, os.environ.get('PATH', os.defpath) if path is None else path)]
    return Plan(records, absent, [app for app in named if app.left_alone], Path(person), Path(home), new_lock,
                new_receipt, backups)


def lock_change(before, after):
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
    """Write the plan: the backups, every placement, then the lock and the receipt; on a failure everything written
    goes back. When the plan waits, `ask` is called once first (None: no terminal, no wait); an interrupt there
    writes nothing."""
    blocked = [record.path for record in plan.records if record.detail == BLOCKED]
    if blocked:
        raise RuntimeError(f'{BLOCKED}; nothing written: {", ".join(blocked)}')
    if plan.waits and ask is not None:
        ask()
    places = [record for record in plan.records if record.action == 'place' and record.source is not None]
    kept = [(plan.home / record.backup, *contents(plan.home / record.path)) for record in places if record.backup]
    writes = [(plan.home / record.path, *contents(record.source)) for record in places]
    undo = []
    try:
        for target, data, mode in kept:
            write_bytes(target, data, mode)
        for target, data, mode in writes:
            undo.append(before_writing(target))
            write_bytes(target, data, mode)
        for target, data in ((plan.person / LOCK, plan.lock), (plan.person / RECEIPT, plan.receipt)):
            undo.append(before_writing(target))
            write_json(target, data)
    except BaseException:
        for target, before in reversed(undo):
            if before is None:
                target.unlink(missing_ok=True)
            else:
                write_bytes(target, *before)
        if kept:
            shutil.rmtree(plan.home / plan.backups, ignore_errors=True)
        raise
    return plan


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
        if record.action == 'place':
            backup = f'; backup ~/{record.backup}' if record.backup else ''
            lines.append(f'place    ~/{record.path}    {record.plugin} for {", ".join(record.apps)} '
                         f'({record.detail}{backup})')
        elif record.action == 'lock':
            lines.append(f'lock     {record.plugin}: {record.detail}')
        elif record.action in ('blocked', 'check'):
            lines.append(f'{record.action:<8} {record.plugin}: {record.detail}')
        else:
            lines.append(f'receipt  {record.path}')
    if plan.absent:
        lines.append(f'apps     not found here: {", ".join(plan.absent)} (their files are written anyway)')
    lines += [f'apps     {app.name}: left alone; {app.left_alone}' for app in plan.left_alone]
    return '\n'.join(lines) if plan.records else '\n'.join(['nothing to do', *lines])
