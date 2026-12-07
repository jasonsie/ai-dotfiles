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
    """One thing the run will do. `action` is place (a file), lock (an entry of the lock) or receipt."""
    action: str
    path: str
    plugin: str = ''
    detail: str = ''
    source: Path | None = field(default=None, compare=False, repr=False)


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
class Work:
    """What a run would do: its records, and the lock and the receipt to write after them."""
    records: list[Record]
    lock: dict
    receipt: dict


def work_out(person, fetched, home):
    config = read_config(person, apps.known())
    lock, receipt = read_lock(person), read_receipt(person)
    ours = {path: checksum for entry in receipt['plugins'].values() for path, checksum in entry['files'].items()}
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
        for app in config.apps:
            folder = apps.skill_folder(app)
            for inside, source in skill_files(item):
                skill = f'{folder}/{inside.split("/")[0]}'
                # A skill is the earlier plugin's, whole, when two hold one name (D28).
                if owner_of_skill.setdefault(skill, plugin.name) != plugin.name:
                    continue
                path = f'{folder}/{inside}'
                owner_of_path[path] = plugin.name
                data = source.read_bytes()
                state = placement(home, path, data, ours)
                if state is not None:
                    places.append(Record('place', path, plugin.name, state, source))
                if state in (NEW, UPDATE) or (state is None and path in ours):
                    files[path] = file_checksum(data)
    for name, entry in new_receipt['plugins'].items():
        for path in [path for path in entry['files'] if owner_of_path.get(path, name) != name]:
            del entry['files'][path]  # another plugin places it now
    records = sorted(places, key=lambda record: record.path)
    for name, entry in sorted(new_lock['plugins'].items()):
        before = lock['plugins'].get(name)
        if before != entry:
            records.append(Record('lock', LOCK, name, lock_change(before, entry)))
    if not records and receipt != new_receipt:
        records.append(Record('receipt', RECEIPT))
    return Work(records, new_lock, new_receipt)


def lock_change(before, after):
    if before is None:
        return f'new at {after["version"]}'
    if before.get('version') != after['version']:
        return f'{before.get("version")} -> {after["version"]}'
    return 'checksum or adapter revision changed'


def plan(person, fetched, home):
    """The records of what a run would do; nothing is written."""
    return work_out(person, fetched, home).records


def apply(person, fetched, home):
    """Plan, then write every placement, the lock and the receipt; on a failure everything written goes back."""
    work = work_out(person, fetched, home)
    refused = [record.path for record in work.records if record.detail in REFUSED]
    if refused:
        raise RuntimeError(f'not written by the helper or changed since; refusing to replace: {", ".join(refused)}')
    writes = [(Path(home) / record.path, record.source.read_bytes(), record.source.stat().st_mode & 0o777)
              for record in work.records if record.action == 'place' and record.source is not None]
    undo = []
    try:
        for target, data, mode in writes:
            undo.append(before_writing(target))
            write_bytes(target, data, mode)
        for path, data in ((Path(person) / LOCK, work.lock), (Path(person) / RECEIPT, work.receipt)):
            undo.append(before_writing(path))
            write_json(path, data)
    except BaseException:
        for target, before in reversed(undo):
            if before is None:
                target.unlink(missing_ok=True)
            else:
                write_bytes(target, *before)
        raise
    return work.records


def before_writing(target):
    """(target, (bytes, mode)) to put back, or (target, None) when it did not exist."""
    if not target.is_file():
        return target, None
    return target, (target.read_bytes(), target.stat().st_mode & 0o777)


def render(records):
    """The plan as lines for a person; a view over the records, nothing more."""
    if not records:
        return 'nothing to do'
    lines = []
    for record in records:
        if record.action == 'place':
            lines.append(f'place    ~/{record.path}    {record.plugin} ({record.detail})')
        elif record.action == 'lock':
            lines.append(f'lock     {record.plugin}: {record.detail}')
        else:
            lines.append(f'receipt  {record.path}')
    return '\n'.join(lines)
