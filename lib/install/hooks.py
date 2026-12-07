#!/usr/bin/env python3
"""Install the door's hook entries into each CLI, one per event; writes unless --dry-run.

Every CLI reaches the features through one door, `ai-dotfiles hook <kind> --cli <cli>` (lib/door.py),
which runs every feature that wants the event. Each feature says what it wants in its feature.json
(lib/features.py); for each CLI with a hook file this step writes one entry per event any feature
wants there:
  matcher   the union of the features' tools for that event, or none when one wants every call
  timeout   the door's time for that event in that CLI (scripts/agent_hooks.py TIMEOUTS), within the
            CLI's cap, never a feature's budget: a budget changes no entry
  command   ~/.local/bin/ai-dotfiles hook <kind> --cli <cli> || true, which names no file in the
            repo: a feature that moves changes no entry. `|| true`: a missing command or bad
            arguments exit 127 or 2, which the CLIs act on (the error goes to the model; at Stop it
            keeps the turn going). All three run the command in a shell.
Codex trusts a hook by the hash of its entry and runs no new or changed one until the person approves
it in /hooks, so it asks again only when the events or tools the door listens to change.
  Claude Code   ~/.claude/settings.json      "hooks": event -> [{matcher, hooks: [handler]}]
  Codex         ~/.codex/hooks.json          the same shape
  Antigravity   ~/.gemini/config/hooks.json  a named entry per event (ai-dotfiles-hook-pre)
Pi has no hook file: skills.py links scripts/agent_hooks.ts as its extension, which sends each event
to the door. With --cloud (a cloud session's VM) only the features whose declaration says cloud get
entries; the door, which sees CLAUDE_CODE_REMOTE there, runs only those.

The door runs the Python this step ran with (install.sh's, checked to be 3.11+): the step links it as
~/.local/state/ai-dotfiles/python3, and `ai-dotfiles hook` starts that instead of python3. A pyenv
shim on PATH costs about 150 ms per call, and picks the Python of the session's folder, which may be
a project's own: an older one, or one not installed, where it falls back to another. The link
follows each install; while it is missing or broken the door starts python3. Like the commands
skills.py links, it serves every CLI, so only an uninstall of every CLI removes it.

An entry counts as ours when its command runs the door; anything else in its place is refused. An
event no feature wants any more loses its entry. Hooks this script installed before and no longer
does are taken out wherever they are found: each feature's own entries from before the door (found
by its script's path; the door's group takes the place of the first) and daily-log's Stop nudge,
replaced by the daily pass, with its state folder. Files are never written through a symlink, are
backed up before writing, and are restored on failure. --uninstall removes only these entries,
leaving every other hook as it is.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import shutil
import sys

import installer

WORKSPACE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WORKSPACE / 'lib'))
import features as declared  # noqa: E402  (each feature's feature.json; it puts scripts/ on the path)
import agent_hooks  # noqa: E402  (the CLIs' hook formats)
import adapters  # noqa: E402  (what differs between the CLIs)
from hook_entries import (  # noqa: E402  (shared with the helper, which replaces this)
    DOOR, MARK, MERGE, OURS, RETIRE, RETIRED_MARKS, RETIRED_STATE, TOOL_EVENTS, check_named_entry, drop_emptied,
    entries, group, handler, holds_ours, hook_table, is_ours, merge_events, merge_named, named_handlers, retire,
    retire_events, retire_named, strip_ours)

PYTHON = installer.STATE + '/python3'  # the Python the door starts; scripts/ai-dotfiles reads this path


def retired_state(home):
    return [home / folder for folder in RETIRED_STATE if (home / folder).is_dir()]


def plan_file(home, cli, chosen, uninstall=False):
    """(path, before, after) for one CLI's hook file, or None when nothing changes."""
    path = installer.path(home, cli, 'hooks')
    if path is None:
        return None  # no hook file: Pi takes an extension, linked by skills.py
    if cli not in agent_hooks.HOOK_FILE_CLIS:
        raise ValueError(f'No hook format for {cli} yet; add it to scripts/agent_hooks.py')
    if not path.parent.is_dir():
        return None  # CLI not set up on this machine
    wanted = () if uninstall else entries(cli, chosen)

    def change(old):
        original = json.loads(old) if old.strip() else {}
        if not isinstance(original, dict):
            raise ValueError(f'{path}: expected a JSON object')
        data = copy.deepcopy(original)
        MERGE[adapters.get(cli).hook_shape](data, cli, wanted)
        retire(data, cli, wanted)
        return old if data == original else (json.dumps(data, indent=2, ensure_ascii=False) + '\n').encode()

    return installer.edit(path, change)


def plan_python(home, uninstall=False):
    """(path, before, after) for the link to the Python the door starts, or None when it is as wanted."""
    path = home / PYTHON
    before = installer.state(path)
    after = ('absent',) if uninstall or not sys.executable else ('link', sys.executable)
    if before == after:
        return None
    if before[0] not in ('absent', 'link'):
        raise ValueError(f'Not created by this script; refusing to replace: {path}')
    return path, before, after


def install(home, add, remove=(), apply=False, chosen=None, python: bool | None = True):
    """Merge the door's entries for the chosen features into the hook files of the CLIs in `add`;
    take ours out for `remove`; retire what is no longer installed. One edit per file. `python`:
    link the door's Python (True), remove the link (False), or leave it as it is (None)."""
    chosen = declared.find() if chosen is None else chosen
    plans = ([plan_file(home, cli, chosen) for cli in add] +
             [plan_file(home, cli, chosen, True) for cli in remove] +
             ([] if python is None else [plan_python(home, uninstall=not python)]))
    changes = [change for change in plans if change]
    installer.show(changes, apply)
    if apply and changes:
        print(f'Backup: {installer.apply(home, changes, backup="settings")}')
        for cli in add:
            if adapters.get(cli).hooks_approval and any(
                    path == installer.path(home, cli, 'hooks') for path, _, _ in changes):
                print(adapters.get(cli).hooks_approval)
    folders = retired_state(home)
    for folder in folders:
        print(f'Remove folder: {folder}' if apply else f'Would remove folder: {folder}')
        if apply:
            shutil.rmtree(folder, ignore_errors=True)
    return len(changes) + len(folders)


def run(home, target, write, uninstall, repo=WORKSPACE, cloud=False):
    """Hooks for the CLIs switched on; none for those switched off, or for any on --uninstall. The
    door's Python is linked on every install, and its link removed only with every CLI's hooks."""
    selected = installer.scope(target)
    on, off = ((), selected) if uninstall else installer.split(selected)
    python = None if uninstall and set(selected) != set(installer.clis()) else not uninstall
    chosen = [feature for feature in declared.find(repo) if feature.cloud or not cloud]
    return install(home, on, off, write, chosen, python)


SUMMARY = "each feature's feature.json → one door entry per event in each CLI's hook file, the door's Python linked; retired hooks taken out"
UNDO = "the door's hook entries and its Python link, and any retired ones"


def execute(options):
    """The step as lib/install/run.py runs it: the number of changes."""
    return run(options.home, options.target, options.apply, options.uninstall, cloud=options.cloud)


def main():
    options = installer.parser(__doc__)
    options.add_argument('--cloud', action='store_true', help="a cloud session's VM: the cloud features alone")
    args = options.parse_args()
    return installer.finish('hooks', lambda: run(args.home, args.target, not args.dry_run, args.uninstall,
                                                 cloud=args.cloud))


if __name__ == '__main__':
    sys.exit(main())
