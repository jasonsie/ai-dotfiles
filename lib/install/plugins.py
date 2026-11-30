#!/usr/bin/env python3
"""Install the plugins config/plugins.json lists into each CLI; writes unless --dry-run.

Each listed plugin has a pin (an exact version) and the CLIs that should get it. For each
targeted CLI that config/ai-clis.json switches on, the step installs the pin's release tag
`<name>--v<version>` through the CLI's own plugin manager, and moves a CLI whose version
differs. Before any install or move, every tag it needs must exist on GitHub, and each
listed plugin's manifest at its tag must agree with the list: named as its key, and every
dependency it declares listed for the same CLIs and pinned inside its range. A plugin the
CLI already had when first listed is taken over: moved to its pin, never removed.

A receipt records, per plugin and CLI, whether the step installed it or took it over.
Dropping a plugin, or a CLI from its targets, removes it there only where the step
installed it. A CLI switched off, and --uninstall, leave every plugin in place and list it.
Plugins the list does not name are never touched.

A plugin's commands, the executables in its bin/ at the tag, are linked into ~/.local/bin from
one checkout at the tag under ~/.local/share/ai-dotfiles/plugins/<name>, like an npm global
install, for every CLI and the shell; a name the step did not create is refused. A dropped
plugin loses its links and checkout on a full run; --uninstall leaves them and lists them.

Every outside command goes through one runner, `shell`, which tests replace. Each CLI's
plugin manager, which its adapter in lib/adapters supplies, answers the same five questions:
what it has installed ({key: (marker, handle)}), the key a plugin has there, the marker that
means "at its pin", the command (or step) that installs or moves one, and the command (or
a tuple of commands, run in order) that removes one.
"""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import installer

WORKSPACE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WORKSPACE / 'lib'))
import adapters  # noqa: E402  (what differs between the CLIs; each one's plugin manager)
PLUGINS = WORKSPACE / 'config/plugins.json'
RECEIPT = installer.STATE + '/plugins.json'
KEYS = ('source', 'version', 'targets')
NAME = re.compile(r'[a-z0-9][a-z0-9-]*')
SOURCE = re.compile(r'[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+')
SEMVER = re.compile(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?')
INSTALLED, TAKEN_OVER = 'installed', 'taken over'
SHARE = '.local/share/ai-dotfiles/plugins'  # one checkout per plugin whose bin/ holds commands
BIN = '.local/bin'  # where those commands are linked, beside ai-dotfiles and daily-log


def shell(args):
    """Run one outside command: (exit code, stdout, stderr)."""
    done = subprocess.run(args, capture_output=True, text=True)
    return done.returncode, done.stdout, done.stderr


def tag(name, entry):
    return f'{name}--v{entry["version"]}'


def rewrite(home, path, transform):
    """Edit one CLI file through the installer's safe writes: show the change, print where its backup went."""
    change = installer.edit(path, transform)
    if change:
        installer.show([change], True)
        print(f'Backup: {installer.apply(home, [change], backup="settings")}')


def plugins():
    """{name: entry} from config/plugins.json, checked strictly."""
    data = json.loads(PLUGINS.read_text())
    if data.get('version') != 1 or not isinstance(data.get('plugins'), dict):
        raise ValueError(f'{PLUGINS}: expected "version": 1 and a "plugins" object')
    listed = installer.clis()
    for name, entry in data['plugins'].items():
        where = f'{PLUGINS}: plugin {name!r}'
        if not NAME.fullmatch(name):
            raise ValueError(f'{where}: a name is lowercase letters, digits and hyphens')
        if not isinstance(entry, dict):
            raise ValueError(f'{where}: expected an object')
        problems = [f'is missing "{key}"' for key in KEYS if key not in entry]
        problems += [f'has unknown key "{key}"' for key in sorted(set(entry) - set(KEYS))]
        if problems:
            raise ValueError(f'{where} ' + ', '.join(problems))
        if not (isinstance(entry['source'], str) and SOURCE.fullmatch(entry['source'])):
            raise ValueError(f'{where}: "source" must be a GitHub owner/repo')
        if not (isinstance(entry['version'], str) and SEMVER.fullmatch(entry['version'])):
            raise ValueError(f'{where}: "version" must be an exact semver, like 2.2.0')
        targets = entry['targets']
        if not (isinstance(targets, list) and targets and all(isinstance(t, str) for t in targets)
                and len(set(targets)) == len(targets)):
            raise ValueError(f'{where}: "targets" must be a non-empty list of CLI ids, each once')
        for cli in targets:
            if cli not in listed:
                raise ValueError(f'{where}: target {cli!r} is not in config/ai-clis.json')
            if CLIS.get(cli) is None:
                raise ValueError(f'{where}: no plugins support for {cli} yet')
    return data['plugins']


class Command:
    """One outside command as a step. A CLI's install may instead return a step of its own
    that takes several commands or a file edit; every step offers the same two methods: the
    lines a dry run prints (one per change), and doing it."""

    def __init__(self, args):
        self.args = args

    def preview(self):
        return ['Would run: ' + ' '.join(self.args)]

    def run(self, runner):
        print('Run: ' + ' '.join(self.args))
        code, _, err = runner(self.args)
        if code != 0:
            raise ValueError(f'{" ".join(self.args)} failed: {err.strip()}')


def step(command):
    """The step for an action's command: a CLI's own step as is, several commands (a tuple) in order, a plain command wrapped."""
    if hasattr(command, 'run'):
        return command
    return Commands(*command) if isinstance(command, tuple) else Command(command)


class Commands:
    """Several outside commands as one step, run in order."""

    def __init__(self, *commands):
        self.commands = [Command(args) for args in commands if args]

    def preview(self):
        return [line for command in self.commands for line in command.preview()]

    def run(self, runner):
        for command in self.commands:
            command.run(runner)


TOOLS = adapters.PluginTools(tag, installer.path, rewrite)
CLIS = {cli: manager for cli in adapters.CLIS if (manager := adapters.get(cli).plugin_manager(TOOLS))}


def released(name, entry, runner):
    """True when the pin's release tag exists on GitHub."""
    code, out, _ = runner(['git', 'ls-remote', '--exit-code', '--tags',
                           f'https://github.com/{entry["source"]}', f'refs/tags/{tag(name, entry)}'])
    return code == 0 and bool(out.strip())


def plan(home, selected, listed, owned, sources, which, runner):
    """(actions, notes): each action is (command, name, cli, record), where record is the
    receipt's new value for that plugin and CLI (None drops it); notes are printed as is."""
    actions, notes = [], []
    on, off = installer.split(selected)
    for cli in off:
        notes += [f'Left in place: {cli} plugin {name} ({cli} is switched off)'
                  for name in sorted(owned) if cli in owned[name]]
    for cli in on:
        manager = CLIS.get(cli)
        if manager is None:
            continue
        if not any(cli in e['targets'] for e in listed.values()) and not any(cli in o for o in owned.values()):
            continue
        if not which(cli):
            notes.append(f'plugins: skip {cli} (not on PATH)')
            continue
        present = manager.installed(home, runner)
        for name, entry in listed.items():
            if cli not in entry['targets']:
                continue
            marker, _ = present.get(manager.key(name, entry['source']), (None, None))
            record = owned.get(name, {}).get(cli) or (INSTALLED if marker is None else TAKEN_OVER)
            if marker != manager.pin(name, entry):
                actions.append((manager.install(home, name, entry, marker), name, cli, record))
            elif owned.get(name, {}).get(cli) != record:
                actions.append((None, name, cli, record))
        for name in sorted(owned):
            entry = listed.get(name)
            if cli not in owned[name] or (entry and cli in entry['targets']):
                continue
            if owned[name][cli] == TAKEN_OVER:
                notes.append(f'Left in place: {cli} plugin {name} (taken over)')
                actions.append((None, name, cli, None))
                continue
            repo = (entry or {}).get('source') or sources.get(name, '')
            _, handle = present.get(manager.key(name, repo), (None, None))
            actions.append((manager.remove(handle) if handle else None, name, cli, None))
    return actions, notes


def recorded(owned, done):
    """The receipt's plugins after the given actions."""
    result = {name: dict(clis) for name, clis in owned.items()}
    for _, name, cli, record in done:
        if record is None:
            result.get(name, {}).pop(cli, None)
        else:
            result.setdefault(name, {})[cli] = record
    return {name: clis for name, clis in result.items() if clis}


RANGE = re.compile(r'(\^|~|>=|<=|>|<|=)?v?(\d+)(?:\.(\d+))?(?:\.(\d+))?(-[0-9A-Za-z.-]+)?')


def satisfies(version, spec):
    """Whether an exact version meets a dependency's range, read as Claude and npm read it: ^, ~,
    an exact or partial version, or one comparator (>=, >, <=, <). None for any other form."""
    match = RANGE.fullmatch(spec.strip())
    if not match:
        return None
    op, parts = match[1] or '=', [int(part) for part in match.groups()[1:4] if part is not None]
    pinned = SEMVER.fullmatch(version)
    if pinned[4] and not match[5]:
        return False  # a range matches a pre-release only when it names one
    core, low, last = tuple(int(pinned[i]) for i in (1, 2, 3)), tuple(parts + [0] * (3 - len(parts))), len(parts) - 1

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


def inspect(name, entry, runner):
    """(manifest, the command files in bin/) of the plugin at its release tag, from one shallow
    clone without files: the Claude manifest, and bin/'s executables and links."""
    with tempfile.TemporaryDirectory(prefix='ai-dotfiles-plugin-') as folder:
        clone = ['git', 'clone', '--quiet', '--depth', '1', '--branch', tag(name, entry), '--no-checkout',
                 '--filter=blob:none', f'https://github.com/{entry["source"]}', folder]
        outs = []
        for args in (clone, ['git', '-C', folder, 'show', 'HEAD:.claude-plugin/plugin.json'],
                     ['git', '-C', folder, 'ls-tree', 'HEAD', 'bin/']):
            code, out, err = runner(args)
            if code != 0:
                raise ValueError(f'cannot read {entry["source"]} at {tag(name, entry)}: {(err or out).strip()}')
            outs.append(out)
    data = json.loads(outs[1])
    files = sorted(Path(line.split('\t', 1)[1]).name for line in outs[2].splitlines()
                   if '\t' in line and line.split()[0] in ('100755', '120000'))
    return (data if isinstance(data, dict) else {}), files


def dependency_problems(listed, look):
    """Each listed plugin's manifest at its tag against the list: named as its key, and each
    dependency it declares listed, aimed at every CLI it is, and pinned inside its range."""
    problems = []
    for name, entry in sorted(listed.items()):
        data = look(name)[0]
        if data.get('name') != name:
            problems.append(f'{name}: {entry["source"]} at {tag(name, entry)} is named {data.get("name")!r}; '
                            f'list it under that name')
        for dependency in data.get('dependencies') or []:
            wanted, spec = (dependency, None) if isinstance(dependency, str) else (dependency.get('name'), dependency.get('version'))
            wanted = str(wanted).split('@')[0]
            needs = f'{name} {entry["version"]} needs {wanted}' + (f' {spec}' if spec else '')
            if wanted not in listed:
                problems.append(f'{needs}, which is not listed')
                continue
            fewer = sorted(set(entry['targets']) - set(listed[wanted]['targets']))
            if fewer:
                problems.append(f'{needs}, pinned at {listed[wanted]["version"]}, in {", ".join(fewer)} too; '
                                f'add them to its targets')
            fits = satisfies(listed[wanted]['version'], spec) if spec else True
            if fits is None:
                problems.append(f'{needs}: a range this step cannot read (^, ~, =, >=, >, <=, < or a version)')
            elif not fits:
                problems.append(f'{needs}, pinned at {listed[wanted]["version"]}')
    return problems


def current_tag(folder, runner):
    """The release tag a checkout stands at, read locally; None without one."""
    if not folder.is_dir():
        return None
    code, out, _ = runner(['git', '-C', str(folder), 'describe', '--tags', '--exact-match', 'HEAD'])
    return out.strip() if code == 0 else None


class Checkout:
    """The step that puts a plugin's checkout at its release tag: a shallow clone the first time,
    then a fetch of the tag and a checkout of it."""

    def __init__(self, folder, name, entry):
        self.folder, self.name, self.entry = folder, name, entry

    def commands(self):
        want = tag(self.name, self.entry)
        if not self.folder.is_dir():
            return [['git', 'clone', '--quiet', '--depth', '1', '--branch', want,
                     f'https://github.com/{self.entry["source"]}', str(self.folder)]]
        return [['git', '-C', str(self.folder), 'fetch', '--quiet', '--depth', '1', 'origin', 'tag', want],
                ['git', '-C', str(self.folder), 'checkout', '--quiet', want]]

    def preview(self):
        return ['Would run: ' + ' '.join(args) for args in self.commands()]

    def run(self, runner):
        for args in self.commands():
            Command(args).run(runner)


class Links:
    """The step that sets links in ~/.local/bin, through the installer's safe writes, and takes
    away a checkout no longer needed."""

    def __init__(self, home, changes, gone=None):
        self.home, self.changes, self.gone = home, changes, gone

    def preview(self):
        lines = [f'Would link: {path} -> {after[1]}' if after[0] == 'link' else f'Would remove: {path}'
                 for path, _, after in self.changes]
        return lines + ([f'Would remove folder: {self.gone}'] if self.gone else [])

    def run(self, runner):
        installer.show(self.changes, True)
        installer.apply(self.home, self.changes)
        if self.gone:
            print(f'Remove folder: {self.gone}')
            shutil.rmtree(self.gone)


def commands_plan(home, selected, listed, records, look, runner, which, full):
    """Actions (step or None, name, 'bin', record) that keep each listed plugin's commands, the
    executables in bin/ at its tag, linked from ~/.local/bin into its checkout, for plugins one
    of whose CLIs this run serves; a dropped plugin loses links and checkout on a full run.
    records: {name: {'tag': tag, 'files': [...]}}, so an unchanged pin needs no remote look."""
    entries = installer.clis()
    served = {cli for cli in selected if entries[cli]['on'] and which(cli)}
    actions = []
    for name, entry in sorted(listed.items()):
        if not served & set(entry['targets']):
            continue
        want, record = tag(name, entry), records.get(name) or {}
        files = record['files'] if record.get('tag') == want else look(name)[1]
        folder = home / SHARE / name
        mine = {home / BIN / f for f in record.get('files', [])}
        wanted = {home / BIN / f: str(folder / 'bin' / f) for f in files}
        for path, target in wanted.items():  # a recorded name counts as ours only while it holds our link
            if installer.state(path) not in (('absent',), ('link', target)):
                raise ValueError(f'Not created by the plugins step; refusing to replace: {path}')
        steps = [Checkout(folder, name, entry)] if files and current_tag(folder, runner) != want else []
        links = [(path, installer.state(path), ('link', target)) for path, target in wanted.items()
                 if installer.state(path) != ('link', target)]
        links += [(path, installer.state(path), ('absent',)) for path in sorted(mine - set(wanted))
                  if installer.state(path) == ('link', str(folder / 'bin' / path.name))]
        gone = folder if not files and folder.is_dir() and record.get('files') else None
        steps += [Links(home, links, gone)] if links or gone else []
        new = {'tag': want, 'files': files}
        actions += [(s, name, 'bin', new) for s in steps] or ([(None, name, 'bin', new)] if record != new else [])
    for name in sorted(set(records) - set(listed)) if full else ():
        folder = home / SHARE / name
        links = [(path, installer.state(path), ('absent',)) for path in (home / BIN / f for f in records[name]['files'])
                 if installer.state(path) == ('link', str(folder / 'bin' / path.name))]
        gone = folder if folder.is_dir() else None
        actions.append((Links(home, links, gone) if links or gone else None, name, 'bin', None))
    return actions


def verify(home, listed, actions, runner):
    """Read each CLI back after the step installed or moved plugins in it; stop when one is not
    at its pin, since a CLI can report success and keep the old version."""
    acted = {}
    for command, name, owner, record in actions:  # the owner is a CLI, or 'bin' for the PATH commands
        if command and record and owner != 'bin':
            acted.setdefault(owner, []).append(name)
    off = []
    for cli, names in acted.items():
        manager = CLIS[cli]
        present = manager.installed(home, runner)
        for name in names:
            marker, _ = present.get(manager.key(name, listed[name]['source']), (None, None))
            if marker != manager.pin(name, listed[name]):
                off.append(f'{cli} {name} reads {marker}, its pin is {manager.pin(name, listed[name])}')
    if off:
        raise ValueError('not at its pin after the step: ' + '; '.join(off))


def run(home, target, write, uninstall, runner=shell, which=shutil.which):
    """Install, move and remove listed plugins in the CLIs switched on; print what stays."""
    listed = plugins()
    selected = installer.scope(target)
    receipt = home / RECEIPT
    old = json.loads(receipt.read_text()) if receipt.is_file() else {'version': 1, 'plugins': {}, 'sources': {}}
    owned, sources = old['plugins'], old.get('sources', {})
    if uninstall:
        for name in sorted(owned):
            for cli in sorted(set(owned[name]) & set(selected)):
                print(f'Left in place: {cli} plugin {name} ({owned[name][cli]})')
        for name, record in sorted(old.get('bin', {}).items()) if target == 'all' else ():
            for file in record['files']:
                print(f'Left in place: {home / BIN / file} ({name}\'s command)')
            if (home / SHARE / name).is_dir():
                print(f'Left in place: {home / SHARE / name}')
        print('Plugins stay; remove them with each CLI\'s own uninstall if unwanted.')
        return 0
    actions, notes = plan(home, selected, listed, owned, sources, which, runner)
    for note in notes:
        print(note)
    pins = {name for command, name, _, record in actions if command and record}
    missing = [tag(name, listed[name]) for name in sorted(pins) if not released(name, listed[name], runner)]
    if missing:
        raise ValueError(f'no release tag on GitHub for {", ".join(missing)}; make it in the plugin '
                         f'repo with `claude plugin tag --push`, then run again')
    seen = {}

    def look(name):
        if name not in seen:
            seen[name] = inspect(name, listed[name], runner)
        return seen[name]

    problems = dependency_problems(listed, look) if any(command for command, *_ in actions) else []
    if problems:
        raise ValueError('dependencies: ' + '; '.join(problems))
    actions += commands_plan(home, selected, listed, old.get('bin', {}), look, runner, which, target == 'all')
    steps = [step(command) for command, *_ in actions if command]
    changes = sum(len(s.preview()) for s in steps)

    def content(done):
        after = recorded(owned, [a for a in done if a[2] != 'bin'])
        bins = dict(old.get('bin', {}))
        for _, name, owner, record in done:
            if owner == 'bin' and record is None:
                bins.pop(name, None)
            elif owner == 'bin':
                bins[name] = record
        data = {'version': 1, 'plugins': after,
                'sources': {name: listed[name]['source'] if name in listed else sources[name] for name in after}}
        return {**data, 'bin': bins} if bins else data

    files = [] if content(actions) == old else [(receipt, installer.state(receipt), installer.receipt(content(actions)))]
    if not write:
        for line in (line for s in steps for line in s.preview()):
            print(line)
        installer.show(files, False)
        return changes + len(files)
    done = []
    try:
        for action in actions:
            if action[0]:
                step(action[0]).run(runner)
            done.append(action)
        verify(home, listed, actions, runner)
    finally:
        if content(done) != old:
            change = (receipt, installer.state(receipt), installer.receipt(content(done)))
            installer.show([change], True)
            installer.apply(home, [change])
    return changes + len(files)


SUMMARY = "config/plugins.json → each CLI's own plugin manager, at the pinned release tag, each read back after"
UNDO = 'left in place, listed: plugins work without this repo'
CLOUD_SKIP = 'plugins: skipped in a cloud session (scripts/cloud/setup.sh clones them at their pins)'


def execute(options):
    """The step as lib/install/run.py runs it: the number of changes."""
    return run(options.home, options.target, options.apply, options.uninstall)


def main():
    args = installer.parser(__doc__).parse_args()
    return installer.finish('plugins', lambda: run(args.home, args.target, not args.dry_run, args.uninstall))


if __name__ == '__main__':
    sys.exit(main())
