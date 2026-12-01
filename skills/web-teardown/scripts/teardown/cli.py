"""The command line: one subcommand per step of a run; `ab` passes everything after it to agent-browser."""
from __future__ import annotations

import argparse
import sys

from . import Refusal, analyze, browser, capture, cleanup, runs, tools, unpack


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
    begin = steps.add_parser('start', help='start a run: its private folder and notes')
    begin.add_argument('url')
    begin.add_argument('--report-dir', help='where the report goes (default ./web-teardown/<host>/<date>/)')
    begin.add_argument('--page', action='append', help='a page for the baseline pass (repeatable; default: url)')
    begin.add_argument('--mobile', action='store_true', help='load every page as a phone would')
    steps.add_parser('ab', help='the pinned agent-browser, kept in the run folder (args pass through)')
    steps.add_parser('capture', help='the baseline pass on each named page').add_argument(
        'pages', nargs='*', help="pages to capture, added to the run's pages (default: the run's pages)")
    steps.add_parser('analyze', help='numbered evidence from the capture, secrets removed').add_argument(
        '--run', help='a kept run to analyze again (default: the run in progress)')
    unpacking = steps.add_parser('unpack', help='split one served bundle into modules with wakaru (private)')
    unpacking.add_argument('script', help="the script's address, as the evidence names it")
    unpacking.add_argument('--run', help='a kept run (default: the run in progress)')
    steps.add_parser('end', help="close the browser, delete its profile, end the run")
    steps.add_parser('sweep', help='delete runs older than 14 days and browsers left by ended runs')
    wipe = steps.add_parser('wipe', help='delete the private data (everything, or one site), after an OK')
    wipe.add_argument('site', nargs='?', help='a host or address: only its runs (default: everything)')
    wipe.add_argument('--yes', action='store_true', help="the owner's OK, relayed by the agent")
    return top


def main(argv: list[str]) -> int:
    try:
        if argv[:1] == ['ab']:  # everything after `ab` belongs to agent-browser, flags included
            return browser.exec_ab(argv[1:])
        args = parser().parse_args(argv)
        if args.command == 'start':
            return runs.start(args.url, args.report_dir, args.page, args.mobile)
        if args.command == 'capture':
            return capture.capture(args.pages)
        if args.command == 'analyze':
            return analyze.analyze(args.run)
        if args.command == 'unpack':
            return unpack.unpack(args.script, args.run)
        if args.command == 'end':
            return runs.end()
        if args.command == 'sweep':
            return cleanup.sweep()
        if args.command == 'wipe':
            return cleanup.wipe(args.site, args.yes)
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
