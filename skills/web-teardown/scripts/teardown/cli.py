"""The command line: one subcommand per step of a run; `ab` passes everything after it to agent-browser."""
from __future__ import annotations

import argparse
import sys

from . import Refusal, analyze, browser, capture, checks, cleanup, crawl, inspect, journeys, keyboard, runs, sources, tools, unpack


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
    begin.add_argument('--journey', action='append', help='a journey to walk, such as "search to cart" (repeatable)')
    begin.add_argument('--headed', action='store_true', help='show the browser window, for steps the owner takes')
    begin.add_argument('--sign-in', action='store_true', help='the owner signs in, in the browser window (implies --headed)')
    begin.add_argument('--extra-checks', action='store_true', help="the owner's yes to the extra checks (default: no)")
    begin.add_argument('--crawl-budget', type=int, default=crawl.DEFAULT_BUDGET, help='pages the crawl may open (default 50)')
    begin.add_argument('--focus', help='what the owner most wants to learn, such as "how the feed loads" '
                       '(a feature, a part of the page or a quality); the report puts its deep dive first')
    steps.add_parser('ab', help='the pinned agent-browser, kept in the run folder (args pass through)')
    capturing = steps.add_parser('capture', help='the baseline pass on each named page')
    capturing.add_argument('pages', nargs='*', help="pages to capture, added to the run's pages (default: the run's pages)")
    capturing.add_argument('--keyboard', action='store_true',
                           help=f'then press Tab {keyboard.PRESSES} times on each page and note what takes the focus')
    steps.add_parser('analyze', help='numbered evidence from the capture, secrets removed').add_argument(
        '--run', help='a kept run to analyze again (default: the run in progress)')
    steps.add_parser('journey', help='open a journey: the steps that follow belong to it').add_argument('name')
    stepping = steps.add_parser('step', help="one step of the open journey: begin, act, end")
    phases = stepping.add_subparsers(dest='action', required=True)
    opening = phases.add_parser('begin', help="note the page's state and clear the request log")
    opening.add_argument('label', help='what the step does, such as "add the first result to the cart"')
    opening.add_argument('--by', choices=('agent', 'owner'), default='agent', help='who acts (default: agent)')
    phases.add_parser('end', help='the requests the step caused and the page after it')
    steps.add_parser('checks', help='the extra checks, only when the owner said yes: schema requests, API docs, a made-up path')
    crawling = steps.add_parser('crawl', help='extra checks: one page of each kind of address, in the run\'s browser')
    crawling.add_argument('--budget', type=int, help="pages to open (default: the run's crawl budget)")
    crawling.add_argument('--stop', action='store_true', help='stop a crawl in progress before its next page')
    unpacking = steps.add_parser('unpack', help='split one served bundle into modules with wakaru (private)')
    unpacking.add_argument('script', help="the script's address, as the evidence names it")
    unpacking.add_argument('--run', help='a kept run (default: the run in progress)')
    source = steps.add_parser('source', help='the documented sources a report cites')
    adding = source.add_subparsers(dest='action', required=True).add_parser(
        'add', help="fetch a source and record its title, date and retrieval time in the run")
    adding.add_argument('url', help='a page the makers published; never the site under study')
    adding.add_argument('--supports', required=True, help='what it backs in the report')
    adding.add_argument('--run', help='a kept run (default: the run in progress)')
    inspect.add_parser(steps)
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
        args = parser().parse_args(inspect.keep_dashed_text(argv))
        if args.command == 'start':
            return runs.start(args.url, args.report_dir, args.page, mobile=args.mobile, journeys=args.journey,
                              headed=args.headed, extra_checks=args.extra_checks, crawl_budget=args.crawl_budget,
                              sign_in=args.sign_in, focus=args.focus)
        if args.command == 'crawl':
            return crawl.crawl(args.budget, args.stop)
        if args.command == 'checks':
            return checks.checks()
        if args.command == 'journey':
            return journeys.journey(args.name)
        if args.command == 'step':
            return journeys.begin(args.label, args.by) if args.action == 'begin' else journeys.end()
        if args.command == 'capture':
            return capture.capture(args.pages, tabbed=args.keyboard)
        if args.command == 'analyze':
            return analyze.analyze(args.run)
        if args.command == 'unpack':
            return unpack.unpack(args.script, args.run)
        if args.command == 'source':
            return sources.add(args.url, args.supports, args.run)
        if args.command == 'inspect':
            return inspect.inspect(args)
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
