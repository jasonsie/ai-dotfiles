"""inspect: a closer look at a run, for the agent to check a mechanism before it writes it down.

It reads what `analyze` wrote (anatomy/<page>/*.json in the run's private folder) and writes
nothing. Output is short: the report folder's anatomy/ files hold everything.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
from urllib.parse import urldefrag, urlsplit

from . import Refusal, addresses, redact, runs, timeline_report
from .paths import state_root

HOPS = 20
FRAMES = 6
CANDIDATES = 8
SCRIPT_MADE = ('fetch', 'xhr', 'beacon', 'eventsource', 'websocket', 'script', 'static import', 'dynamic import',
               'address in code')
CONTROL = re.compile(r'[\x00-\x08\x0b-\x1f\x7f-\x9f  ‪-‮⁦-⁩]')


def add_parser(steps) -> None:
    top = steps.add_parser('inspect', help='read an analyzed run closely: short, redacted, changes nothing')
    views = top.add_subparsers(dest='view', required=True)
    why = views.add_parser('why', help='what asked for a request, back to the document')
    why.add_argument('url', help='the address, its path or its file name')
    why.add_argument('--page', help="the page whose load to read (default: the first template that has the request)")
    why.add_argument('--run', help='a kept run (default: the run in progress)')


def inspect(args) -> int:
    run = state_root() / 'runs' / args.run if args.run else runs.require_current()
    if not (run / 'run.json').is_file():
        raise Refusal(f'no run named {args.run}')
    print('\n'.join(CONTROL.sub('·', line) for line in why(Analyzed(run), args.url, args.page)))
    return 0


class Analyzed:
    """A run's pages by template, and what analyze wrote for each template."""

    def __init__(self, run: Path):
        self.run = run
        pages = read(run / 'capture/pages.json')
        if pages is None:
            raise Refusal('nothing captured in this run')
        self.pages = pages
        self.templates = addresses.page_templates(pages)

    def view(self, first: str, name: str) -> dict:
        found = read(self.run / 'anatomy' / first / f'{name}.json')
        if found is None:
            raise Refusal(f'no {name} analysis for {first}: run `web-teardown analyze --run {self.run.name}`')
        return found

    def resolve(self, argument: str) -> tuple[str, dict]:
        """(template, its first page's record) for a page id, a template or a captured page's address."""
        wanted = redact.url(argument)
        for template, members in self.templates:
            for page in members:
                known = {redact.url(address) for address in (page['url'], page.get('final_url') or page['url'])}
                if argument in (page['page'], template) or wanted in known \
                        or argument.startswith('/') and wanted in {urlsplit(address).path for address in known}:
                    return template, members[0]
        listed = '; '.join(f"{template} ({', '.join(p['page'] for p in members)})" for template, members in self.templates)
        raise Refusal(f'no page {wanted} in this run; its templates and pages: {listed}')


def read(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def named(argument: str, found: list[str]) -> list[str]:
    """The addresses of those found that the argument names: in full, without its query, by its path or
    by the end of it. They differ at most in their query; a name that fits several paths is refused."""
    wanted = urldefrag(redact.url(argument)).url
    bare = lambda address: urldefrag(address).url.split('?', 1)[0]  # noqa: E731
    for same in (lambda a: urldefrag(a).url == wanted,
                 lambda a: bare(a) == wanted,
                 lambda a: urlsplit(a).path == bare(wanted),
                 lambda a: urlsplit(a).path.endswith('/' + bare(wanted))):
        matched = list(dict.fromkeys(address for address in found if same(address)))
        paths = list(dict.fromkeys(map(bare, matched)))
        if len(paths) > 1:
            listed = '\n  '.join(paths[:CANDIDATES])
            raise Refusal(f'{redact.url(argument)} fits {len(paths)} addresses; name one of:\n  {listed}')
        if matched:
            return matched
    return []


def why(analyzed: Analyzed, argument: str, page: str | None) -> list[str]:
    chosen = [analyzed.resolve(page)] if page else [(template, members[0]) for template, members in analyzed.templates]
    loads = [(template, first['page'], analyzed.view(first['page'], 'timeline')) for template, first in chosen]
    for number, (template, first, found) in enumerate(loads):
        matched = named(argument, [row['url'] for row in found['requests']])
        if not matched:
            continue
        address = matched[0]
        also = [one for _, one, other in loads[number + 1:] if any(row['url'] == address for row in other['requests'])]
        lines = [f"why {timeline_report.short(address, '')}",
                 f'first load of {first}, template {template}' + (f"; also requested in the loads of {', '.join(also)}" if also else '')]
        if len(matched) > 1:
            lines.append(f'{len(matched)} addresses differ only in their query; the first is shown')
        return lines + chain(found, analyzed.view(first, 'document'), address)
    read_from = ', '.join(first for _, first, _ in loads)
    raise Refusal(f'no request for {redact.url(argument)} in the load timelines of {read_from} '
                  "(each covers its template's first page)")


def chain(found: dict, document: dict, address: str) -> list[str]:
    """The request, then whatever asked for it, until the document or a point with no seen origin."""
    rows, own = found['requests'], found['document']
    shown = lambda one: timeline_report.short(one, own)  # noqa: E731
    row = first_row(rows, address)
    lines, seen = [], set()
    for number in range(1, HOPS + 1):
        seen.add(row['n'])
        asked = row['trigger']
        status = '' if row['status'] is None else f", status {row['status']}"
        again = sum(other['url'] == row['url'] and other['method'] == row['method'] for other in rows)
        times = f', requested {again} times (the first is shown)' if again > 1 else ''
        method = '' if row['method'] == 'GET' else row['method'] + ' '
        lines.append(f"{number}. {method}{shown(row['url'])}  {row['type']}, at {row['start_ms']} ms{status}{times}")
        if asked['kind'] == 'navigation':
            return lines + [f"   navigation ({asked['how']}): the chain starts here"]
        lines += asked_by(row, document, own, shown)
        parent = parent_of(rows, row)
        if parent is None:
            lines.append(f"   the chain stops here: {shown(asked['file'])} is not among this load's requests"
                         if asked['file'] else '   the chain stops here: no file asked for it')
            return lines
        if parent['n'] in seen:
            return lines + ['   the chain stops here: it loops back on itself']
        row = parent
    return lines + [f'   cut after {HOPS} steps']


def first_row(rows: list[dict], address: str) -> dict:
    same = [row for row in rows if row['url'] == address]
    return next((row for row in same if row['method'] != 'OPTIONS'), same[0])


def parent_of(rows: list[dict], row: dict) -> dict | None:
    asked = row['trigger']
    if asked['kind'] == 'CORS preflight':  # the browser sent it for the request that follows
        return next((other for other in rows if other['url'] == row['url'] and other['method'] != 'OPTIONS'), None)
    if not asked['file']:
        return None
    same = [other for other in rows if other['url'] == asked['file'] and other['method'] != 'OPTIONS']
    if asked['kind'] == 'redirect':
        return next((other for other in same if 300 <= (other['status'] or 0) < 400), None)
    return next((other for other in same if not 300 <= (other['status'] or 0) < 400), None)


def asked_by(row: dict, document: dict, own: str, shown) -> list[str]:
    asked = row['trigger']
    if asked['kind'] == 'CORS preflight':
        return [f"   CORS preflight ({asked['how']}): the browser asked it before the request below"]
    words = asked['kind']
    if asked['file']:
        words += f" in {shown(asked['file'])}" + place(asked)
    words += f" ({asked['how']})" if asked['how'] else ': nothing recorded or written names it'
    if asked['file'] == own:
        words += element(document, row)
    lines = [f'   {words}']
    if asked.get('stack') and len(asked['stack']) > 1:
        lines.append('   stack: ' + ' <- '.join(shown(frame['file']) + place(frame) for frame in asked['stack'][:FRAMES]))
    if row['named']:
        lines.append(f"   address written at {shown(row['named']['file'])}:{row['named']['line']} (inferred)")
    return lines


def place(found: dict) -> str:
    line, column = found.get('line'), found.get('column')
    return '' if not line else f':{line}' + (f':{column}' if column else '')


def element(document: dict, row: dict) -> str:
    """What stands in the document where it asked: the element that names the address, or the inline script."""
    asked = row['trigger']
    if not asked['line']:
        return ''
    naming = next((item for item in document['loading']
                   if item['line'] == asked['line'] and item.get('url') == row['url']), None)
    if naming:
        return f': {tag(naming)}'
    if asked['kind'] not in SCRIPT_MADE:
        return ''
    inline = [item for item in document['loading'] if item['element'] == 'inline script' and item['line'] <= asked['line']]
    return f": inline script from line {inline[-1]['line']} ({inline[-1]['purpose']})" if inline else ''


def tag(item: dict) -> str:
    """A loading element of the document anatomy as its opening tag, then how it loads."""
    how = item.get('loading', '')
    if item['element'] == 'script':
        modes = how.split()
        attributes = ''.join(' type=module' if mode == 'module' else f' {mode}'
                             for mode in modes if mode in ('module', 'async', 'defer', 'nomodule'))
        return f'<script{attributes}>' + ('' if attributes else f' ({how})')
    return f"<link rel={item['element']}>" + (f' ({how})' if how else '')
