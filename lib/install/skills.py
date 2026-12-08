#!/usr/bin/env python3
"""Link skills, the commands in COMMANDS, and Pi's extensions; writes unless --dry-run.

Every folder under skills/ or features/ that has a SKILL.md, or sits in a bundle folder (skills/git/)
one level down, is linked by name into the skill folder of each CLI that config/ai-clis.json switches on. A folder several CLIs read
(~/.agents/skills, for Codex and Pi) stays linked while any of them is on; a folder only
switched-off CLIs read loses its links. Each command in COMMANDS (scripts/ai-dotfiles, and the
web-teardown skill's script) is linked into ~/.local/bin under its name, so it
works from any folder; shell files are never edited, and a hint is printed when that folder
is not on PATH. While Pi is on and set up, each extension its adapter declares is linked into its
extensions folder: scripts/agent_hooks.ts, which sends each event to the door (`ai-dotfiles hook`),
since Pi has no hooks, and scripts/statusline.ts, its footer; the daily-log-only extension it used
to link is removed. daily-log, a command it linked before, is the daily-log plugin's now: its link
here goes, and the plugins step, which runs after this one, links the plugin's.

With --cloud (a cloud session's VM, set up by scripts/cloud/setup.sh) it leaves out the skills
config/cloud.json keeps local, and any command named after one (web-teardown).

An existing entry this script did not create is refused, unless it already is the wanted
link. A link it created that is no longer wanted is removed; a link the user changed is
left alone. A receipt records what it owns, and a failed run restores every link it
changed. --uninstall removes the links it owns for the selected CLIs, keeping a shared
folder another CLI still reads; the commands, which serve them all, go only with
--target=all.
"""
import json
import os
from pathlib import Path
import sys

import installer

WORKSPACE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WORKSPACE / 'lib'))
import adapters  # noqa: E402  (what differs between the CLIs)
RECEIPT = installer.STATE + '/skills.json'
BIN = '.local/bin'
COMMANDS = {  # name in BIN -> its target in this repo
    'ai-dotfiles': 'scripts/ai-dotfiles',
    'web-teardown': 'skills/web-teardown/scripts/web_teardown.py',
}
RETIRED_COMMANDS = ('daily-log',)  # once linked here; a plugin links it now, so only an owned link goes
COMMAND_RECEIPT = installer.STATE + '/command.json'  # left by install-command.py, which this replaced
CLOUD = 'config/cloud.json'  # local_only: the skills a cloud session's VM leaves out, each with why
SKILL_FOLDERS = ('skills', 'features')  # where the repo's skills are: a feature's own sit in its folder


def skills(source):
    """{name: folder} of every skill in this repo, a bundle's (skills/git/) flattened by name.

    The CLIs read one level of skill folders, so a bundle is the repo's grouping only: each
    skill in it is linked by its own name, and two skills with one name are refused.
    """
    found = {}
    tops = sorted(p for p in source.iterdir() if p.is_dir()) if source.is_dir() else []
    for top in tops:
        inner = [top] if (top / 'SKILL.md').is_file() else sorted(
            c for c in top.iterdir() if (c / 'SKILL.md').is_file())
        for folder in inner:
            if folder.name in found:
                raise ValueError(f'Two skills named {folder.name}: {found[folder.name]} and {folder}')
            found[folder.name] = folder
    return found


def repo_skills(workspace):
    """{name: folder} of every skill in the repo at `workspace`: those under skills/ and under
    features/ (a feature's SKILL.md, or one folder down when it has several). A name twice is refused."""
    found = {}
    for top in SKILL_FOLDERS:
        for name, folder in skills(Path(workspace) / top).items():
            if name in found:
                raise ValueError(f'Two skills named {name}: {found[name]} and {folder}')
            found[name] = folder
    return found


def local_only(workspace):
    """{skill: why it stays on the Mac} from config/cloud.json."""
    return json.loads((Path(workspace) / CLOUD).read_text())['local_only']


def cloud_skills(workspace):
    """{name: folder} of the skills a cloud session gets: every skill but config/cloud.json's local_only."""
    local = local_only(workspace)
    return {name: folder for name, folder in repo_skills(workspace).items() if name not in local}


def retired_links(home):
    """The links in ~/.local/bin to RETIRED_COMMANDS that this step still owns, as its receipt
    records them and unchanged: the next full run removes them, so a plugin may take the name."""
    receipt = home / RECEIPT
    owned = json.loads(receipt.read_text())['links'] if receipt.is_file() else {}
    paths = (home / BIN / name for name in RETIRED_COMMANDS)
    return {path for path in paths if str(path) in owned and installer.state(path) == ('link', owned[str(path)])}


def owns_commands(selected, uninstall):
    """The commands serve every CLI: each install links them; only a full uninstall removes them."""
    return not uninstall or set(selected) == set(installer.clis())


def plan(home, selected, workspace, owned, uninstall=False, live=None, cloud=False):
    """Link changes for the selected CLIs, and the receipt's next list of owned links. Skills are found
    in `workspace`; every link names the same path under `live` (installer.live_root), the workspace
    when not given. `cloud` leaves out config/cloud.json's local_only skills and their commands."""
    live = live or workspace
    local = local_only(workspace) if cloud else {}
    entries = installer.clis()
    roots = {installer.path(home, cli, 'skills') for cli in selected}
    # A folder stays linked while a CLI switched on reads it, unless this run uninstalls that CLI.
    keep = {installer.path(home, cli, 'skills') for cli, entry in entries.items()
            if entry['on'] and not (uninstall and cli in selected)}
    link_roots = set() if uninstall else roots & keep
    managed_roots = link_roots | (roots - keep)
    commands = {str(home / BIN / name): str(live / target) for name, target in COMMANDS.items()
                if name not in local}
    retired = {str(home / BIN / name) for name in RETIRED_COMMANDS}
    others = set(commands) | retired if owns_commands(selected, uninstall) else set()
    extension_links = {}  # {link: (CLI, the file it links in this repo)} for each extension a selected CLI loads
    for cli in selected:
        extensions = adapters.get(cli).extensions
        folder = installer.path(home, cli, 'extensions') if extensions else None
        for extension in extensions if folder else ():
            extension_links[str(folder / extension.name)] = (cli, extension.target)
            others.add(str(folder / extension.name))
            others.update(str(folder / name) for name in extension.retired)
    chosen = lambda path: Path(path).parent in managed_roots or path in others  # noqa: E731
    desired = {}
    if link_roots:
        found = repo_skills(workspace)
        desired = {str(root / name): str(live / folder.relative_to(workspace))
                   for root in sorted(link_roots) for name, folder in found.items() if name not in local}
    if not uninstall:
        desired.update(commands)
        for link, (cli, target) in extension_links.items():
            if entries[cli]['on'] and Path(link).parent.parent.is_dir():
                desired[link] = str(live / target)
    changes = []
    for path, target in desired.items():
        current = installer.state(Path(path))
        if current == ('link', target):
            continue
        if current != ('absent',) and not (path in owned and current[0] == 'link'):
            raise ValueError(f'Not created by this script; refusing to replace: {path}')
        changes.append((Path(path), current, ('link', target)))
    for path, target in owned.items():
        if path not in desired and chosen(path) and installer.state(Path(path)) == ('link', target):
            changes.append((Path(path), ('link', target), ('absent',)))
    links = {path: target for path, target in owned.items() if not chosen(path)}
    links.update(desired)
    return changes, links


def install(home, selected, workspace=WORKSPACE, apply=False, uninstall=False, path_env=None, live=None,
            cloud=False):
    receipt = home / RECEIPT
    owned = json.loads(receipt.read_text())['links'] if receipt.is_file() else {}
    changes, links = plan(home, selected, workspace, owned, uninstall, live, cloud)
    if links != owned:
        changes.append((receipt, installer.state(receipt), installer.receipt({'version': 1, 'links': links})))
    old = home / COMMAND_RECEIPT
    if old.exists() and owns_commands(selected, uninstall):
        changes.append((old, installer.state(old), ('absent',)))
    installer.show(changes, apply)
    if apply and changes:
        installer.apply(home, changes)
    folder = str(home / BIN)
    entries = (os.environ.get('PATH', '') if path_env is None else path_env).split(os.pathsep)
    if not uninstall and folder not in (e.rstrip('/') for e in entries):
        print(f'Hint: add {folder} to PATH to run {" and ".join(COMMANDS)} from any folder.')
    return len(changes)


SUMMARY = "skills/<name>/ → each CLI's skill folder (links); also the ai-dotfiles and web-teardown commands → ~/.local/bin, and Pi's extensions (hooks, footer)"
UNDO = "links in the receipt: skills, Pi's extensions, and the ai-dotfiles and web-teardown commands (those with --target=all only)"


def execute(options):
    """The step as lib/install/run.py runs it: the number of changes."""
    return install(options.home, installer.scope(options.target), apply=options.apply, uninstall=options.uninstall,
                   live=options.live, cloud=options.cloud)


def main():
    options = installer.parser(__doc__)
    options.add_argument('--cloud', action='store_true',
                         help="a cloud session's VM: leave out the skills config/cloud.json keeps local")
    args = options.parse_args()
    return installer.finish('skills', lambda: install(
        args.home, installer.scope(args.target), apply=not args.dry_run, uninstall=args.uninstall,
        live=installer.live_root(WORKSPACE), cloud=args.cloud))


if __name__ == '__main__':
    sys.exit(main())
