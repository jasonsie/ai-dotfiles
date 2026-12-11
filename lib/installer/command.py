"""The installer's command, as install.sh runs it in a person's folder.

  init     write a person's folder (config.json, rules.md, home/, .gitignore) from this machine
  run      plan, show it, wait when it replaces or removes a file, write
  check    plan and show it; write nothing; exit 1 when the plan is not empty (warnings don't count)
  needed   the plugins a run has to fetch, one JSON entry per line (name, source, version, tag)
  record   write the fetched folder's checksums.json: each item's tree checksum
  named    every plugin config.json names, one JSON entry per line: what `pack` fetches
  seal     write the fetched folder's bundle.json, which makes it a bundle's
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from . import bundle, init, run, security
from .folder import ConfigError


def main(argv=None):
    parser = argparse.ArgumentParser(prog='install.sh', description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', nargs='?', default='run', choices=tuple(COMMANDS))
    parser.add_argument('--fetched', type=Path, required=True, help='the fetched items, one folder each')
    parser.add_argument('--person', type=Path, default=Path.cwd(), help='default: the current folder')
    parser.add_argument('--home', type=Path, default=Path.home())
    args = parser.parse_args(argv)
    try:
        if args.command in ('run', 'check'):
            bundle.check_installer(args.person, args.fetched, run.file_checksum,
                                   os.environ.get(bundle.FETCHED_BY_NPX))
        return COMMANDS[args.command](args)
    except (ConfigError, ValueError, OSError, RuntimeError) as error:
        print(f'ai-dotfiles: {error}', file=sys.stderr)
        print_notes(error)
        return 1
    except subprocess.CalledProcessError as error:
        said = (error.stderr or b'').decode(errors='replace').strip().splitlines()
        why = said[-1] if said else f'exit status {error.returncode}'
        print(f'ai-dotfiles: {" ".join(error.cmd)} failed: {why}', file=sys.stderr)
        print_notes(error)
        return 1


def print_notes(error):
    """What apply added to the error: what it could not put back."""
    for note in getattr(error, '__notes__', []):
        print(f'ai-dotfiles: {note}', file=sys.stderr)


def run_command(args):
    try:
        plan = run.plan(args.person, args.fetched, args.home)
        print(run.render(plan))
    except KeyboardInterrupt:
        print('\nstopped; nothing written', file=sys.stderr)
        return 130
    if not plan.records:
        return 0
    try:
        run.apply(plan)
    except KeyboardInterrupt as error:
        print(f'\n{plan.interrupted}', file=sys.stderr)
        print_notes(error)
        return 130
    return 0


def check_command(args):
    plan = run.plan(args.person, args.fetched, args.home)
    print(run.render(plan))
    return 1 if plan.records else 0


def needed_command(args):
    return print_entries(run.needed(args.person))


def named_command(args):
    return print_entries(bundle.configured(args.person).plugins)


def print_entries(plugins):
    for plugin in plugins:
        print(json.dumps({'name': plugin.name, 'source': plugin.source, 'version': plugin.version,
                          'tag': plugin.tag}))
    return 0


def record_command(args):
    args.fetched.mkdir(exist_ok=True)  # a folder naming no plugin has fetched none
    items = sorted(item for item in args.fetched.iterdir() if item.is_dir() and not item.is_symlink())
    checksums = {item.name: run.tree_checksum(item) for item in items}
    (args.fetched / security.FETCH_RECORD).write_text(json.dumps(checksums, indent=2) + '\n')
    return 0


def seal_command(args):
    bundle.seal(args.person, args.fetched, run.file_checksum)
    return 0


def init_command(args):
    print('\n'.join(init.init(args.person, args.home)))
    return 0


COMMANDS = {'init': init_command, 'run': run_command, 'check': check_command, 'needed': needed_command,
            'record': record_command, 'named': named_command, 'seal': seal_command}
