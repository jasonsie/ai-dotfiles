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
import tempfile

from . import apps
from .folder import LOCK, RECEIPT, read_config, read_lock, read_receipt, write_json

# Raised whenever the adapter writes something different for the same plugin, so every machine adapts it again.
ADAPTER_REVISION = 1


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


def skill_files(item):
    """(path inside the skill folder, source file) for every file of every skill the plugin holds."""
    skills = item / 'skills'
    found = []
    for skill_md in sorted(skills.glob('*/SKILL.md')):
        for source in sorted(skill_md.parent.rglob('*')):
            # A link is never followed: it could read outside the plugin (the security check, #196, blocks it).
            if source.is_file() and not source.is_symlink():
                found.append((source.relative_to(skills).as_posix(), source))
    return found


@dataclass
class Desired:
    """What the machine should hold after the run."""
    files: dict[str, tuple[str, Path]] = field(default_factory=dict)  # home path -> (plugin, source)
    lock: dict = field(default_factory=lambda: {'plugins': {}})
    receipt: dict = field(default_factory=lambda: {'plugins': {}})


def desired(person, fetched):
    config = read_config(person, apps.known())
    want = Desired()
    for plugin in config.plugins:
        item = Path(fetched) / plugin.name
        if not item.is_dir():
            raise ValueError(f'{plugin.name} {plugin.version} is not among the fetched items in {fetched}')
        want.lock['plugins'][plugin.name] = {'version': plugin.version, 'checksum': tree_checksum(item),
                                             'adapter': ADAPTER_REVISION}
        placed = {}
        for app in config.apps:
            folder = apps.skill_folder(app)
            for inside, source in skill_files(item):
                path = f'{folder}/{inside}'
                want.files[path] = (plugin.name, source)
                placed[path] = file_checksum(source.read_bytes())
        want.receipt['plugins'][plugin.name] = {'files': placed}
    return want


def placed_by_us(receipt):
    """Every path the receipt says the helper wrote, with the checksum of what it wrote."""
    return {path: checksum for entry in receipt['plugins'].values() for path, checksum in entry['files'].items()}


def plan(person, fetched, home):
    """The records of what a run would do; nothing is written."""
    want = desired(person, fetched)
    ours = placed_by_us(read_receipt(person))
    records = []
    for path, (plugin, source) in sorted(want.files.items()):
        target = Path(home) / path
        if not target.exists() and not target.is_symlink():
            records.append(Record('place', path, plugin, 'new', source))
        elif not target.is_file() or target.is_symlink() or target.read_bytes() != source.read_bytes():
            records.append(Record('place', path, plugin, 'update' if path in ours else 'not ours', source))
    lock = read_lock(person)
    for name, entry in sorted(want.lock['plugins'].items()):
        before = lock['plugins'].get(name)
        if before != entry:
            records.append(Record('lock', LOCK, name, lock_change(before, entry)))
    if not records and read_receipt(person) != want.receipt:
        records.append(Record('receipt', RECEIPT))
    return records


def lock_change(before, after):
    if before is None:
        return f'new at {after["version"]}'
    if before.get('version') != after['version']:
        return f'{before.get("version")} -> {after["version"]}'
    return 'checksum or adapter revision changed'


def write_file(target, data, mode):
    """Written whole or not at all: a temporary file beside it, then renamed over it."""
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=f'.{target.name}.')
    with os.fdopen(handle, 'wb') as out:
        out.write(data)
    os.chmod(temporary, mode)
    os.replace(temporary, target)


def apply(person, fetched, home):
    """Plan, then write every placement, the lock and the receipt; on a failure the files written go back."""
    records = plan(person, fetched, home)
    refused = [record.path for record in records if record.detail == 'not ours']
    if refused:
        # Replacing a file the helper did not write waits for a key and backs it up first: ticket #194.
        raise RuntimeError(f'not written by the helper; refusing to replace: {", ".join(refused)}')
    undo = []
    try:
        for record in records:
            if record.action != 'place' or record.source is None:
                continue
            target = Path(home) / record.path
            undo.append((target, target.read_bytes() if target.is_file() else None))
            write_file(target, record.source.read_bytes(), record.source.stat().st_mode & 0o777)
    except BaseException:
        for target, before in reversed(undo):
            if before is None:
                target.unlink(missing_ok=True)
            else:
                write_file(target, before, 0o644)
        raise
    want = desired(person, fetched)
    write_json(Path(person) / LOCK, want.lock)
    write_json(Path(person) / RECEIPT, want.receipt)
    return records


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
