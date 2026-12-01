"""The command line: one subcommand per step of a run; `ab` passes everything after it to agent-browser."""
from __future__ import annotations

import argparse
import sys

from . import Refusal, tools


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog='web-teardown', description='Take a running website apart and explain '
                                  'how it is built. The skill beside this command says when each step runs.')
    steps = top.add_subparsers(dest='command', required=True)
    tool = steps.add_parser('tools', help='install, check or remove the pinned tools')
    actions = tool.add_subparsers(dest='action', required=True)
    actions.add_parser('install', help='install what differs from the pins, after an OK').add_argument(
        '--yes', action='store_true', help="the owner's OK, relayed by the agent")
    actions.add_parser('check', help='exit 0 when every tool matches its pin')
    actions.add_parser('remove', help='delete the tools folder').add_argument('--yes', action='store_true')
    return top


def main(argv: list[str]) -> int:
    try:
        args = parser().parse_args(argv)
        if args.command == 'tools':
            return {'install': lambda: tools.install(args.yes), 'check': tools.check,
                    'remove': lambda: tools.remove(args.yes)}[args.action]()
    except Refusal as refusal:
        print(f'web-teardown: {refusal}', file=sys.stderr)
        return 2
    except RuntimeError as failure:
        print(f'web-teardown: {failure}', file=sys.stderr)
        return 1
    return 1
