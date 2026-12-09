"""The installer's command, as install.sh runs it in a person's folder.

  init     write a person's folder (config.json, rules.md, home/, .gitignore) from this machine
  run      plan, show it, wait when it replaces or removes a file, write
  check    plan and show it; write nothing; exit 1 when the plan is not empty
  needed   the plugins a run has to fetch, one JSON entry per line (name, source, version, tag)
  record   write the fetched folder's checksums.json: each item's tree checksum
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from . import init, run, security
from .folder import ConfigError


def main(argv=None):
    parser = argparse.ArgumentParser(prog='install.sh', description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', nargs='?', default='run', choices=('init', 'run', 'check', 'needed', 'record'))
    parser.add_argument('--fetched', type=Path, required=True, help='the fetched items, one folder each')
    parser.add_argument('--person', type=Path, default=Path.cwd(), help='default: the current folder')
    parser.add_argument('--home', type=Path, default=Path.home())
    args = parser.parse_args(argv)
    try:
        return COMMANDS[args.command](args)
    except (ConfigError, ValueError, OSError, RuntimeError) as error:
        print(f'ai-dotfiles: {error}', file=sys.stderr)
        return 1


def run_command(args):
    plan = run.plan(args.person, args.fetched, args.home)
    print(run.render(plan))
    if not plan.records:
        return 0
    try:
        run.apply(plan)
    except KeyboardInterrupt:
        print('\nstopped; nothing written', file=sys.stderr)
        return 130
    return 0


def check_command(args):
    plan = run.plan(args.person, args.fetched, args.home)
    print(run.render(plan))
    return 1 if plan.records else 0


def needed_command(args):
    for plugin in run.needed(args.person):
        print(json.dumps({'name': plugin.name, 'source': plugin.source, 'version': plugin.version,
                          'tag': plugin.tag}))
    return 0


def record_command(args):
    items = sorted(item for item in args.fetched.iterdir() if item.is_dir() and not item.is_symlink())
    checksums = {item.name: run.tree_checksum(item) for item in items}
    (args.fetched / security.FETCH_RECORD).write_text(json.dumps(checksums, indent=2) + '\n')
    return 0


def init_command(args):
    print('\n'.join(init.init(args.person, args.home)))
    return 0


COMMANDS = {'init': init_command, 'run': run_command, 'check': check_command, 'needed': needed_command, 'record': record_command}
