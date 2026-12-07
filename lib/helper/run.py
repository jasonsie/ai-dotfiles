"""The run: a person's folder, the fetched items and a home folder in; the plan as records out, and written on apply.

Stages, in order: read config.json, the lock and the receipt; adapt each plugin; work out the placements; build the
plan; write the files, then the lock, then the receipt. A plan over folders that already match is empty.

The fetched items are a folder holding, per plugin, its unpacked package in a folder of the plugin's name, as
the fetch (or an unpacked bundle) leaves them. Paths in records and in the receipt are relative to the home
folder.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path

from . import apps
from .folder import LOCK, RECEIPT, read_config, read_lock, read_receipt, write_bytes, write_json

# Raised whenever the adapter writes something different for the same plugin, so every machine adapts it again.
ADAPTER_REVISION = 1

NEW = 'new'
UPDATE = 'update'
NOT_OURS = 'not ours'
CHANGED_HERE = 'changed on this machine since the last run'
# Placements apply refuses until the wait and the backup land (#194).
REFUSED = (NOT_OURS, CHANGED_HERE)


@dataclass(frozen=True)
class Record:
    """One line of the plan. `action` is place (a file), lock (an entry of the lock), receipt, or note."""
    action: str
    path: str
    plugin: str = ''
    detail: str = ''
    source: Path | None = field(default=None, compare=False, repr=False)
    apps: tuple[str, ...] = ()  # place: the apps that read the file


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
    """How writing `data` to `path` under `home` stands: one of NEW, UPDATE, REFUSED, or None when it is there."""
    target = Path(home) / path
    if through_link(home, target.parent):
        return NOT_OURS
    if not target.exists() and not target.is_symlink():
        return NEW
    if target.is_symlink() or not target.is_file():
        return NOT_OURS
    current = target.read_bytes()
    if current == data:
        return None
    if path not in ours:
        return NOT_OURS
    return UPDATE if file_checksum(current) == ours[path] else CHANGED_HERE


@dataclass
class Plan:
    """What a run will do, and what apply writes: the records, then the lock and the receipt.

    `records` are the changes; none means the machine already matches the folder. `notes` only inform (apps not
    found, an app left alone). Presence is asked here, once; apply never asks again.
    """
    records: list[Record]
    notes: list[Record]
    person: Path
    home: Path
    lock: dict
    receipt: dict


def skill_folders(named):
    """{skill folder: the ids of the named apps that read it}, in the order config.json names the apps."""
    owners = {}
    for app in named:
        if app.skills:
            owners.setdefault(app.skills, []).append(app.id)
    return owners


def notes_on(named, path):
    notes = []
    absent = apps.missing(named, path)
    if absent:
        notes.append(Record('note', '', detail=f'apps not found here: {", ".join(app.id for app in absent)} '
                                               '(their files are written anyway)'))
    notes += [Record('note', '', detail=f'{app.name}: left alone; {app.left_alone}') for app in named if app.left_alone]
    return notes


def plan(person, fetched, home, path=None):
    """The plan over the three folders; nothing is written. `path` is the PATH presence is asked of (default: this
    process's)."""
    declared = apps.declared()
    config = read_config(person, tuple(declared))
    named = [declared[app] for app in config.apps]
    folders = skill_folders(named)
    lock, receipt = read_lock(person), read_receipt(person)
    ours = {target: entry['checksum']
            for plugin in receipt['plugins'].values() for target, entry in plugin['files'].items()}
    # A plugin no longer named keeps its entries, as its files are still on the machine: removal is #195's.
    new_lock = {'plugins': dict(lock['plugins'])}
    new_receipt = {'plugins': {name: {'files': dict(entry['files'])} for name, entry in receipt['plugins'].items()}}
    places, owner_of_skill, owner_of_path = [], {}, {}
    for plugin in config.plugins:
        item = Path(fetched) / plugin.name
        if not item.is_dir():
            raise ValueError(f'{plugin.name} {plugin.version} is not among the fetched items in {fetched}')
        new_lock['plugins'][plugin.name] = {'version': plugin.version, 'checksum': tree_checksum(item),
                                            'adapter': ADAPTER_REVISION}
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
                if state is not None:
                    places.append(Record('place', target, plugin.name, state, source, tuple(owners)))
                if state in (NEW, UPDATE) or (state is None and target in ours):
                    files[target] = {'checksum': file_checksum(data), 'apps': owners}
    for name, entry in new_receipt['plugins'].items():
        for target in [target for target in entry['files'] if owner_of_path.get(target, name) != name]:
            del entry['files'][target]  # another plugin places it now
    records = sorted(places, key=lambda record: record.path)
    for name, entry in sorted(new_lock['plugins'].items()):
        before = lock['plugins'].get(name)
        if before != entry:
            records.append(Record('lock', LOCK, name, lock_change(before, entry)))
    if not records and receipt != new_receipt:
        records.append(Record('receipt', RECEIPT))
    path = os.environ.get('PATH', os.defpath) if path is None else path
    return Plan(records, notes_on(named, path), Path(person), Path(home), new_lock, new_receipt)


def lock_change(before, after):
    if before is None:
        return f'new at {after["version"]}'
    if before.get('version') != after['version']:
        return f'{before.get("version")} -> {after["version"]}'
    return 'checksum or adapter revision changed'


def apply(plan):
    """Write the plan: every placement, then the lock and the receipt; on a failure everything written goes back."""
    refused = [record.path for record in plan.records if record.detail in REFUSED]
    if refused:
        raise RuntimeError(f'not written by the helper or changed since; refusing to replace: {", ".join(refused)}')
    writes = [(plan.home / record.path, record.source.read_bytes(), record.source.stat().st_mode & 0o777)
              for record in plan.records if record.action == 'place' and record.source is not None]
    undo = []
    try:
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
        raise
    return plan


def before_writing(target):
    """(target, (bytes, mode)) to put back, or (target, None) when it did not exist."""
    if not target.is_file():
        return target, None
    return target, (target.read_bytes(), target.stat().st_mode & 0o777)


def render(plan):
    """The plan as lines for a person; a view over its records and notes, nothing more."""
    lines = []
    for record in plan.records:
        if record.action == 'place':
            lines.append(f'place    ~/{record.path}    {record.plugin} for {", ".join(record.apps)} ({record.detail})')
        elif record.action == 'lock':
            lines.append(f'lock     {record.plugin}: {record.detail}')
        else:
            lines.append(f'receipt  {record.path}')
    lines += [f'note     {note.detail}' for note in plan.notes]
    return '\n'.join(lines) if plan.records else '\n'.join(['nothing to do', *lines])
