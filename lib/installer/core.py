"""The core's features (#205): the commit gate, the worktree guard, the git steps, the Herdr label, the status line
and the docs skills, named in config.json's `features`.

The tools call the core long after a run: a hook entry runs `~/.local/bin/ai-dotfiles hook`, the status line
`~/.local/bin/ai-dotfiles statusline`. So the run copies the installer's running code (the door, the adapters, the
named features; core.json lists what each takes) into one folder of the installer's version,
~/.local/share/ai-dotfiles/<version>, outside the person's folder, which can then move without breaking a hook.
`~/.local/bin/ai-dotfiles` and each feature skill in a named app's skill folder are links into it: a feature's
skill runs code beside it (upstream-docs reads the mirror next to its query.py), which a copy would cut off. A
feature not named is not copied, and the door finds features by their folders, so its hooks do not run; a
feature another needs (the git steps and the guard import each other) is copied without its feature.json.

Each named app with a hook file gets one door entry per event a named feature wants (lib/hook_entries.py); an
app or feature that leaves takes its entries with it. With no feature named, the folder, the links and every
door entry go; backups stay. The receipt's `core` section lists the folder, its checksum and the links.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import NamedTuple
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

import adapters
import features as declared_features
import hook_entries

from .folder import CONFIG, ConfigError, own_or_private_mode
from .record import Record
from .settings import current_text, parsed

CORE = json.loads(Path(__file__).with_name('core.json').read_text())
SOURCE = Path(__file__).resolve().parents[2]  # the installer's own checkout or package: where the core's code is
SHARE = '.local/share/ai-dotfiles'
COMMAND = hook_entries.DOOR.removeprefix('~/')
BIN = COMMAND.rpartition('/')[0]
DOOR_PYTHON = '.local/state/ai-dotfiles/python3'  # scripts/ai-dotfiles starts the door with it
# Every command a feature can declare, by its path from the home folder: the installer's paths even while unnamed.
COMMANDS = {f'{BIN}/{name}': target for feature in CORE['features'].values()
            for name, target in feature.get('commands', {}).items()}
LEFT_OUT = {'tests', '__pycache__'}


@dataclass(frozen=True)
class Change:
    """What apply does to the core before the files: the folder copied, then the links set."""
    source: Path
    folder: str = ''                 # from the home folder; '' when no feature is named
    copies: tuple[str, ...] = ()     # paths in `source` copied into the folder
    left_out: tuple[str, ...] = ()   # feature.json of a feature copied only because another needs it
    links: dict = field(default_factory=dict)  # {link: its target, or None to take it out}, from the home folder
    retired: tuple[str, ...] = ()    # folders of an earlier version, removed once the run is written


class CorePlan(NamedTuple):
    records: list
    entry: dict | None     # the receipt's core section, before the apps holding door entries are added
    change: Change | None  # what apply does to the folder and the links
    settings: dict         # {app id: {key: value}}: the settings keys the named features add
    chosen: list           # the named features the door runs (features.Feature)
    skills: frozenset      # the core skills' paths in the apps' skill folders, linked or left: a plugin's of
                           # that name gives way either way
    skill_files: dict      # {a linked core skill's path in a skill folder: its SKILL.md in the installer's code}


def plan(home, config, apps, named, receipt, source=SOURCE):
    """The core's part of the plan."""
    home, before = Path(home), receipt.get('core', {})
    names = config.features
    unknown = [name for name in names if name not in CORE['features']]
    if unknown:
        raise ConfigError(f'{CONFIG}: features: unknown {", ".join(unknown)}; they are {", ".join(CORE["features"])}')
    if names and not config.installer_version:
        raise ConfigError(f'{CONFIG}: features are named, so `installer` must name the installer\'s version')
    if not names and not before:
        return CorePlan([], None, None, {}, [], frozenset(), {})
    copies, left_out, skills = what_to_copy(names)
    folder = f'{SHARE}/{config.installer_version}' if names else ''
    checksum = tree_checksum(source, copies, left_out) if names else ''
    records = []
    if folder and (before.get('folder'), before.get('checksum')) != (folder, checksum):
        was = before.get('folder')
        records.append(Record('core', folder, 'core', f'the installer\'s code for {", ".join(names)}'
                              + (f'; replaces ~/{was}' if was and was != folder else '')))
    retired = tuple(was for was in [before.get('folder', '')] if was and was != folder)
    records += [Record('core', was, 'core', 'removed: config.json names no feature' if not names else
                       'removed: an earlier version') for was in retired]
    skill_md = {f'{where.path}/{Path(skill).name}': (skill, Path(source) / skill / 'SKILL.md')
                for app in named for where in app.reads if where.kind == 'skills' for skill in skills}
    wanted = {COMMAND: f'{folder}/scripts/ai-dotfiles'} if names else {}
    wanted |= {path: f'{folder}/{skill}' for path, (skill, _) in skill_md.items()}
    wanted |= {f'{BIN}/{command}': f'{folder}/{target}' for name in names
               for command, target in CORE['features'][name].get('commands', {}).items()}
    chosen = [feature for feature in declared_features.find(source) if feature.name in names]
    wanted |= extension_links(named, names, chosen, folder)
    findings = []
    if any(feature.wants for feature in chosen):
        target, findings = door_python(home, before.get('links', {}))
        wanted |= {DOOR_PYTHON: target} if target else {}
    links, link_records = link_changes(home, wanted, before.get('links', {}), set(skill_md))
    records += link_records
    settings = {app.id: keys for app in named for feature, keys in app.feature_settings.items() if feature in names}
    left = {record.path for record in link_records if record.action == 'left'}
    entry = {'features': sorted(names), 'folder': folder, 'checksum': checksum,
             'links': {path: target for path, target in wanted.items() if path not in left}} if names else None
    change = Change(source, folder, copies, left_out, links, retired) if records else None
    return CorePlan(records + findings, entry, change, settings, chosen, frozenset(skill_md),
                    {path: file for path, (_, file) in skill_md.items() if path not in left})


def door_python(home, before):
    """(the target wanted for the door's Python link, or None; what to say when it cannot be made).

    A hook runs on every tool call, and python3 in a session's folder may be a pyenv shim: slow, and picking a
    project's own Python. So the link names the interpreter running this.
    """
    link = home / DOOR_PYTHON
    if link.exists() and not link.is_symlink():
        return None, [Record('blocked', DOOR_PYTHON, 'core', f'~/{DOOR_PYTHON}: not a link; the door\'s Python is '
                             'not set')]
    current = os.readlink(link) if link.is_symlink() else ''
    python = door_python_target()
    why = refusal(python)
    if why:
        kept = before.get(DOOR_PYTHON)
        detail = f'~/{DOOR_PYTHON}: not {"changed" if current else "linked"}, since {why}'
        return kept if kept and current == str(home / kept) else None, [Record('check', DOOR_PYTHON, 'core', detail)]
    # Another name for the same interpreter stays as it is.
    if os.path.isabs(current) and os.path.realpath(current) == os.path.realpath(python):
        return current, []
    return python, []


def door_python_target():
    """The path to link: the one Python reports, since resolving it can name a folder an upgrade deletes (Homebrew's
    Cellar). A venv's goes with the venv, so there it is the base's."""
    if not sys.executable or sys.prefix == sys.base_prefix:
        return sys.executable
    base = Path(sys.base_prefix, 'bin', 'python%d.%d' % sys.version_info[:2])
    return str(base) if os.access(base, os.X_OK) else os.path.realpath(sys.executable)


def refusal(python):
    """Why `python` is not to be linked, or ''."""
    if not python:
        return 'Python does not name its own file'
    if any('shims' in Path(each).parts for each in (python, os.path.realpath(python))):
        return f'{python} is a shim'
    return f'{python} is older than 3.11' if sys.version_info < (3, 11) else ''


def extension_links(named, names, chosen, folder):
    """{link: the file in the core folder it names} for the apps that load extension files, as their adapters
    declare them. The door's file is wanted once a named feature hooks into
    the app; a feature's own, once that feature is named."""
    wanted = {}
    for app in named if names else ():
        if not app.extensions:
            continue
        cli = app.extensions.cli
        hooked = any(cli in feature.wants for feature in chosen)
        for extension in adapters.get(cli).extensions:
            if (extension.feature in names) if extension.feature else hooked:
                wanted[f'{app.extensions.path}/{extension.name}'] = f'{folder}/{extension.target}'
    return wanted


def what_to_copy(names):
    """(paths copied, feature.json files left out, skill folders linked) for the named features."""
    copies, needed, skills = list(CORE['base']), [], []
    for name in names:
        feature = CORE['features'][name]
        copies += feature['copy']
        needed += feature.get('needs', [])
        skills += feature.get('skills', [])
    left_out = [f'{path}/feature.json' for path in needed if path not in copies]
    return tuple(dict.fromkeys(copies + needed)), tuple(left_out), tuple(dict.fromkeys(skills))


def files_to_copy(source, copies, left_out):
    seen = set()  # a feature's folder holds the base's statusline.py too
    for path in copies:
        top = Path(source) / path
        if not top.exists():
            raise FileNotFoundError(f'core.json names {path}, which the installer does not hold')
        found = [top] if top.is_file() else sorted(each for each in top.rglob('*') if each.is_file())
        for each in found:
            inside = each.relative_to(source).as_posix()
            if inside not in left_out and inside not in seen and not LEFT_OUT & set(Path(inside).parts):
                seen.add(inside)
                yield inside, each


def tree_checksum(source, copies, left_out):
    digest = hashlib.sha256()
    for inside, each in files_to_copy(source, copies, left_out):
        digest.update(inside.encode() + b'\0' + hashlib.sha256(each.read_bytes()).digest())
    return 'sha256-tree:' + digest.hexdigest()


def link_changes(home, wanted, before, skills=frozenset()):
    """({link: target or None}, records): each link set or taken out, and a path the installer did not make left."""
    links, records = {}, []
    for path, target in wanted.items():
        current = home / path
        if current.is_symlink() and os.readlink(current) == str(home / target):
            continue
        occupied = current.exists() or current.is_symlink()
        if occupied and not (current.is_symlink() and (path in before or path == DOOR_PYTHON)):
            records.append(Record('left', path, 'core', f"not the installer's; the core's link to ~/{target} not made"))
            continue
        links[path] = target
        shown = target if os.path.isabs(target) else f'~/{target}'
        detail = f'-> {shown}' + (' (a core skill)' if path in skills else '')
        records.append(Record('link', path, 'core', detail))
    for path, target in before.items():
        current = home / path
        if path not in wanted and current.is_symlink() and os.readlink(current) == str(home / target):
            links[path] = None
            records.append(Record('link', path, 'core', 'removed'))
    return links, records


def hooks(home, apps, named, chosen, receipt, pending, backups):
    """(records, the apps holding door entries now) for the hook files of the named apps and of the apps that
    held entries before."""
    home, before = Path(home), receipt.get('core', {}).get('hooks', [])
    named_ids = {app.id for app in named}
    records, holding = [], []
    reached = [app for app in named if app.hooks and chosen]
    for app in reached + [apps[id] for id in before if id in apps and apps[id] not in reached]:
        wanted = hook_entries.entries(app.hooks.cli, chosen) if app.id in named_ids else ()
        target = home / app.hooks.path
        try:
            existed, text = current_text(home, app.hooks.path, pending)
            original = parsed(text, 'json')
            data = copy.deepcopy(original)
            hook_entries.place(data, app.hooks.cli, wanted)
        except ValueError as error:
            records.append(Record('blocked', app.hooks.path, app.id, f'door entries not written: {error}'))
            holding += [app.id] if app.id in before else []
            continue
        holding += [app.id] if wanted else []
        if data == original:
            continue
        kinds = ', '.join(kind for _, kind, _, _ in wanted)
        detail = f'door entries for {kinds}' if wanted else 'door entries removed'
        approval = hook_entries.approval(app.hooks.cli)
        written = (json.dumps(data, indent=2, ensure_ascii=False) + '\n').encode()
        backup = f'{backups}/{app.hooks.path}' if existed and app.hooks.path not in pending else ''
        records.append(Record('hooks', app.hooks.path, app.id, detail + (f'; {approval}' if approval else ''),
                              written, own_or_private_mode(target), backup=backup))
    return records, holding


def apply(home, change, undo):
    """Copy the folder and set the links, adding to `undo` as each is done: run in reverse when a write fails."""
    home = Path(home)
    if change.folder:
        target = home / change.folder
        fresh = target.with_name(f'.{target.name}.new')
        shutil.rmtree(fresh, ignore_errors=True)
        for inside, each in files_to_copy(change.source, change.copies, change.left_out):
            (fresh / inside).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(each, fresh / inside)
        old = target.with_name(f'.{target.name}.old')
        undo.append(lambda: shutil.rmtree(fresh, ignore_errors=True))
        if target.exists():
            shutil.rmtree(old, ignore_errors=True)
            target.rename(old)
            undo.append(lambda: old.rename(target))
        fresh.rename(target)
        undo.append(lambda: target.rename(fresh))
    for path, wanted in change.links.items():
        link = home / path
        was = os.readlink(link) if link.is_symlink() else None
        undo.append(lambda link=link, was=was: (link.unlink(missing_ok=True) if link.is_symlink() else None,
                                                was and link.symlink_to(was)))
        if link.is_symlink():
            link.unlink()
        if wanted is not None:
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(home / wanted)


def finish(home, change):
    """Once the run is written: the earlier version's folder and the copy it replaced go."""
    for folder in change.retired:
        shutil.rmtree(Path(home) / folder, ignore_errors=True)
    if change.folder:
        target = Path(home) / change.folder
        shutil.rmtree(target.with_name(f'.{target.name}.old'), ignore_errors=True)
