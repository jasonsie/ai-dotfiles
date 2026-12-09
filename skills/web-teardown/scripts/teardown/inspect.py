"""inspect: a closer look at a run, for the agent to check a mechanism before it writes it down.

It reads what `analyze` wrote (anatomy/<page>/*.json and design/*.json in the run's private folder) and, for
`code`, the scripts the capture recorded; it writes nothing. Output is short: the report folder's
anatomy/ files hold everything.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import re
from urllib.parse import urldefrag, urlsplit

from . import (Refusal, a11y_inspect, addresses, anatomy, code_window, deferred_blocks, hars, layouts, markup, payloads,
               redact, runs, script_roles, step_inspect, step_traffic, timeline_report)
from .design import show
from .files import read_json
from .paths import state_root
from .questions.caching import resource_type
from .questions.code import scripts as script_entries
from .questions.design_system import stylesheet_text
from .quoting import quoted

OWN_OPTIONS = ('-h', '--help', '--find', '--context', '--run')
HOPS = 20
FRAMES = 8
CANDIDATES = 8
REQUESTS, LOADING, REGIONS, PAYLOADS, SCRIPTS = 40, 30, 20, 8, 12  # lines of each list shown
CHANGES, SLOWEST = 15, 3
WIDTH = 200  # characters of a table line shown
SCRIPT_MADE = ('fetch', 'xhr', 'beacon', 'eventsource', 'websocket', 'script', 'static import', 'dynamic import',
               'address in code')
STATE = re.compile(r'__next_f|__NUXT__|__sveltekit_|kit\.start\(|__remixContext|__reactRouter|\$R[CRSX]\b'
                   r'|__staticRouterHydrationData|__APOLLO_STATE__|__PRELOADED_STATE__|__INITIAL_STATE__')
CONTROL = re.compile(r'[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]')  # terminal escapes, bidi overrides, odd line breaks


def add_parser(steps) -> None:
    top = steps.add_parser('inspect', help='read an analyzed run closely: short, redacted, changes nothing')
    kept_run = 'a kept run (default: the run in progress)'
    top.add_argument('--run', help=kept_run)
    after_view = {'default': argparse.SUPPRESS, 'help': kept_run}  # a view's own default would erase one named before it
    views = top.add_subparsers(dest='view', required=True)
    added = {}
    for name, summary in (('anatomy', "one template's document and scripts"), ('timeline', "one template's first load"),
                          ('diff', 'what only scripts put on one page'), ('why', 'what asked for a request, back to the document')):
        added[name] = views.add_parser(name, help=summary)
        added[name].add_argument('--run', **after_view)
    for name in ('anatomy', 'timeline', 'diff'):
        also = '; or a journey step, such as j01/s02' if name == 'timeline' else ''
        added[name].add_argument('page', help=f'a page id, a template or a captured address{also}')
    code = views.add_parser('code', help='the lines of a served script or stylesheet around a text: short, numbered, '
                            'redacted')
    code.add_argument('script', help="a script's or stylesheet's address, path or file name; a page's address for its "
                      "inline scripts, style blocks and server HTML markup")
    code.add_argument('--find', required=True,
                      help='the text to look for, as the code writes it; it may start with a dash (--find --mat-sys)')
    code.add_argument('--context', type=int, default=code_window.CONTEXT,
                      help=f'lines shown around each match (default {code_window.CONTEXT}, at most {code_window.MOST_CONTEXT})')
    code.add_argument('--run', **after_view)
    audit = views.add_parser('a11y', help="one page's accessibility rules with the elements they flag")
    audit.add_argument('page', help='a page id, a template or a captured address')
    audit.add_argument('--run', **after_view)
    draft = views.add_parser('design', help='the design draft: features, components, entities and the product type',
                             description='Without a part: the product type guess, the focus and what each part holds.')
    draft.add_argument('part', nargs='?', choices=show.PARTS, help='one part in short; all of it is in design/<part>.md')
    draft.add_argument('--run', **after_view)
    added['why'].add_argument('url', help='the address, its path or its file name')
    added['why'].add_argument('--page', help="a page of the template whose load to read (default: the first template that has the request)")


def keep_dashed_text(argv: list[str]) -> list[str]:
    """argparse takes a word starting with a dash for an option, so such a text is joined to its --find."""
    view = 1
    while view < len(argv) and argv[view].startswith('--run'):
        view += 1 if '=' in argv[view] else 2
    if argv[:1] != ['inspect'] or argv[view:view + 1] != ['code']:
        return argv
    out = []
    for word in argv:
        if out and out[-1] == '--find' and word.startswith('-') and word.split('=', 1)[0] not in OWN_OPTIONS:
            out[-1] = f'--find={word}'
        else:
            out.append(word)
    return out


def inspect(args) -> int:
    run = state_root() / 'runs' / args.run if args.run else runs.require_current()
    if not (run / 'run.json').is_file():
        raise Refusal(f'no run named {args.run}')
    if args.view == 'design':
        print('\n'.join(CONTROL.sub('·', line) for line in show.lines(run, args.part)))
        return 0
    analyzed = Analyzed(run)
    if args.view == 'why':
        lines = why(analyzed, args.url, args.page)
    elif args.view == 'code':
        lines = code_lines(analyzed, args.script, args.find, args.context)
    elif args.view == 'a11y':
        lines = a11y_inspect.lines(analyzed.run, analyzed.page(args.page))
    elif args.view == 'timeline' and step_inspect.STEP.fullmatch(args.page):
        lines = step_inspect.timeline_lines(analyzed, args.page)
    else:
        template, first = analyzed.resolve(args.page)
        lines = {'anatomy': anatomy_lines, 'timeline': timeline_lines, 'diff': diff_lines}[args.view](analyzed, template, first)
    print('\n'.join(CONTROL.sub('·', line) for line in lines))
    return 0


class Analyzed:
    """A run's pages by template, and what analyze wrote for each template."""

    def __init__(self, run: Path):
        self.run = run
        pages = read_json(run / 'capture/pages.json')
        if pages is None:
            raise Refusal('nothing captured in this run')
        self.pages = pages
        self.grouped = layouts.grouped(run, pages)
        self.templates = [(found['template'], found['pages']) for found in self.grouped]

    def view(self, first: str, name: str) -> dict:
        found = read_json(self.run / 'anatomy' / first / f'{name}.json')
        if found is None:
            raise Refusal(f'no {name} analysis for {first}: run `web-teardown analyze --run {self.run.name}`')
        return found

    def page(self, argument: str) -> dict:
        """The page named by its id or address, else the first page of the kind or template named."""
        _, first = self.resolve(argument)
        return next((page for page in self.pages
                     if argument == page['page'] or redact.url(argument) == redact.url(page['url'])), first)

    def resolve(self, argument: str) -> tuple[str, dict]:
        """(template, the record of the page analyzed for it): for a template, its first page; for a kind
        of address, a page id or a captured page's address, the first page of that one kind."""
        wanted = redact.url(argument)
        for found in self.grouped:
            if argument == found['template']:
                return argument, found['pages'][0]
            by_id = {page['page']: page for page in found['pages']}
            for (kind, ids), first in zip(found['kinds'].items(), layouts.kind_firsts(found)):
                for page in map(by_id.get, ids):
                    known = {redact.url(address) for address in (page['url'], page.get('final_url') or page['url'])}
                    if argument in (page['page'], kind) or wanted in known \
                            or argument.startswith('/') and wanted in {urlsplit(address).path for address in known}:
                        return found['template'], first
        listed = '; '.join(f"{template} ({', '.join(p['page'] for p in members)})" for template, members in self.templates)
        raise Refusal(f'no page {wanted} in this run; its templates and pages: {listed}')


def code_lines(analyzed: Analyzed, argument: str, wanted: str, context: int) -> list[str]:
    """The windows of a served script, or of what a page's document holds, around a text."""
    if not wanted:
        raise Refusal('--find needs a text to look for')
    served: dict[str, tuple[str, str]] = {}  # address, redacted: (the load that first had it, its text)
    loads = [(f"first load of {page['page']}", hars.page_entries(analyzed.run / 'capture' / page['page']) or [])
             for page in analyzed.pages]
    for load, entries in loads + [(step.load, step.entries) for step in step_traffic.steps(analyzed.run)]:
        for address, text in code_files(entries):
            if text and not address.startswith('data:'):
                served.setdefault(redact.url(address), (load, text))
    matched = named(argument, list(served))
    if len(matched) > 1:
        raise Refusal(f'{redact.url(argument)} fits {len(matched)} files that differ in their query; '
                      f'name one in full:\n  ' + '\n  '.join(matched[:CANDIDATES]))
    left_out = 0
    if matched:
        address, (load, text) = matched[0], served[matched[0]]
        codes, what = [code_window.Code(script_roles.short(address), text)], address
    else:
        page, address, codes, left_out = inline(analyzed, argument)
        load, what = f'first load of {page}', f'the inline scripts, styles and server HTML of {address}'
    found, hidden, lines, embedded = code_window.windows(codes, wanted, context, column=bool(matched))
    if not found:
        unread = f' (inline scripts left unread because they carry page state: {left_out})' if left_out else ''
        raise Refusal(f'that text is not in {what}{unread}')
    head = f"code of {what} ({load}): found {found} time{'s' if found != 1 else ''}"
    more = [f'{hidden} more matches are not shown; a longer text picks one out'] if hidden else []
    blocks = deferred_blocks.lines(analyzed.run, analyzed.pages, address) if matched else []
    return [head, *(quoted('site code', lines) if lines else []), *embedded, *more,
            *(quoted('site code facts', blocks) if blocks else [])]


def code_files(entries: list[dict]):
    """(address, text) of each script and stylesheet a load recorded."""
    for entry in script_entries(entries):
        yield entry['request']['url'], entry['response'].get('content', {}).get('text')
    for entry in entries:
        if resource_type(entry) == 'stylesheet':
            yield entry['request']['url'], stylesheet_text(entry['response'].get('content', {}))


def inline(analyzed: Analyzed, argument: str) -> tuple[str, str, list, int]:
    """(page, address, its inline scripts, style blocks and markup, how many scripts are left out) for the page
    whose document is named. No data block and no script that carries the page's state is read."""
    addresses_of = {}
    for page in analyzed.pages:
        addresses_of.setdefault(redact.url(page.get('final_url') or page['url']), page)
    matched = named(argument, list(addresses_of))
    loaded = anatomy.load(analyzed.run, addresses_of[matched[0]]) if matched else None
    if loaded is None:
        raise Refusal(f'no script or stylesheet at {redact.url(argument)} in the captured loads; '
                      '`web-teardown inspect timeline <page>` '
                      'lists what each load asked for')
    notes = runs.notes(analyzed.run)
    if notes.get('sign_in') or notes.get('signed_in'):
        raise Refusal("this run signed in, so nothing of its server HTML is quoted; `inspect anatomy` says what "
                      'each inline script is for')
    found = script_roles.scripts_of(loaded.base, [], loaded.server)
    code = [script for script in found if not (STATE.search(script.text) or payloads.ASSIGNED.search(script.text))]
    read = [code_window.Code('inline script', script.text, script.first_line) for script in code]
    read += [code_window.Code('inline style', node.raw(), node.line) for node in loaded.server.elements()
             if node.tag == 'style']
    read.append(code_window.Code('server HTML', markup.quotable(loaded.document['response']['content'].get('text') or '')))
    return addresses_of[matched[0]]['page'], matched[0], read, len(found) - len(code)


def heading(view: str, analyzed: Analyzed, template: str, first: dict) -> str:
    members = next(members for name, members in analyzed.templates if name == template)
    asked = f" (asked for {redact.url(first['url'])})" if addresses.moved(first) else ''
    return (f"{view} of {first['page']}, template {template}: {redact.url(first.get('final_url') or first['url'])}{asked}"
            + (f"; the template's pages: {', '.join(p['page'] for p in members)}" if members[1:] else ''))


def some(rows: list, limit: int, what: str, where: str) -> list[str]:
    """The first rows, each cut to a line's width, and where the rest are."""
    lines = [row if len(row) <= WIDTH else row[:WIDTH - 1] + '…' for row in rows[:limit]]
    return lines + ([f'  … {len(rows) - limit} more {what}: {where} in the report folder'] if len(rows) > limit else [])


def anatomy_lines(analyzed: Analyzed, template: str, first: dict) -> list[str]:
    page = first['page']
    document, scripts = analyzed.view(page, 'document'), analyzed.view(page, 'scripts')
    where, response = f'anatomy/{page}/document.md', document['response']
    lines = [heading('anatomy', analyzed, template, first),
             f"response: status {response['status']}, {anatomy.size(response['bytes'])} of HTML, "
             f"{anatomy.size(response['transfer_bytes'])} on the wire"]
    lines += some([f'  {name}: {value}' for part in ('cache', 'edge') for name, value in response[part].items()],
                  len(response['cache']) + len(response['edge']), 'headers', where)
    lines += ['render context:'] + (some([f"  {m['name']} {m['value']}" + (f" (line {m['line']})" if m.get('line') else '')
                                          for m in document['markers']], LOADING, 'markers', where) or ['  no marker'])
    loading = [item for item in document['loading'] if item['element'] != 'meta']
    lines += ['loading, in document order (meta elements left out):']
    lines += some([loading_line(item) for item in loading], LOADING, 'elements', where)
    body = document['body']
    regions = [f"{'  ' * (depth + 1)}{region['region']}" + (f" ×{region['count']}" if 'count' in region else '')
               + f': {anatomy.text_sizes(region)}'
               + (f"  [{anatomy.marks(region['attributes'])}]" if region['attributes'] else '')
               for depth, region in anatomy.walk(body['regions'])]
    lines += [f"body text: server {body['server_chars']} / rendered {body['rendered_chars']} characters; regions:"]
    lines += some(regions, REGIONS, 'regions', where)
    if document['payloads']:
        lines += ['inline payloads (shapes only):']
        lines += some([f"  {p['id']} (line {p['line']}, {anatomy.size(p['bytes'])}): {p['shape']}"
                       for p in document['payloads']], PAYLOADS, 'payloads', where)
    ordered = sorted(scripts['scripts'], key=lambda script: -script['bytes'])
    lines += ['scripts, largest first:'] + some([script_line(s) for s in ordered], SCRIPTS, 'scripts', f'anatomy/{page}/scripts.md')
    return lines + [f'all of it: {where}, scripts.md and diff.md beside it, in the report folder']


def loading_line(item: dict) -> str:
    what = item.get('url') or item.get('id') or item.get('name') or item.get('type') or ''
    words = [f"{item['where']} line {item['line']}", item['element'], item.get('loading', ''), what,
             anatomy.size(item['bytes']) if 'bytes' in item else '',
             f"purpose: {item['purpose']}" if 'purpose' in item else '']
    return '  ' + '  '.join(word for word in words if word)


def script_line(script: dict) -> str:
    words = [f"{script['name']} ({anatomy.size(script['bytes'])})", 'loaded by ' + '; '.join(script['loaded_by'][:2])]
    if script['runtime']:
        words.append('carries ' + ', '.join(script['runtime']))
    words += [f"{b['call']} line {b['line']}: {'; '.join(b['options']) or 'no options read'}" for b in script['bootstrap']]
    words += [f"{key} {script.get(f'{key}_total', len(script[key]))}" for key in ('routes', 'deferred', 'calls') if script[key]]
    return '  ' + '  |  '.join(words)


def timeline_lines(analyzed: Analyzed, template: str, first: dict) -> list[str]:
    page = first['page']
    found = analyzed.view(page, 'timeline')
    shown = lambda address: timeline_report.short(address, found['document'])  # noqa: E731
    lines = [heading('timeline', analyzed, template, first),
             f"{len(found['requests'])} requests of the first load; "
             + ('traced' if found['traced'] else f"not traced ({found.get('untraced') or 'no reason kept'}): every trigger but a recorded call is inferred")]
    if found.get('warm_after'):
        total = found['weights']['total']
        lines.append(f"warm cache: {', '.join(found['warm_after'])} loaded before it; {total['cached']} requests, "
                     f"{anatomy.size(total['cached_bytes'])}, came from the browser cache")
    if found['milestones']:
        lines.append('first load (trace) milestones: ' + ', '.join(f"{name.replace('_', ' ')} {ms:g} ms"
                                                for name, ms in sorted(found['milestones'].items(), key=lambda m: m[1])))
    if found['long_tasks']:
        longest = max(task['ms'] for task in found['long_tasks'])
        lines.append(f"long tasks: {len(found['long_tasks'])}, the longest {longest:g} ms")
    slowest = sorted(found['evaluations'], key=lambda e: -e['ms'])[:SLOWEST]
    if slowest:
        lines.append('slowest to evaluate: ' + ', '.join(f"{shown(e['url'])} {e['ms']:g} ms" for e in slowest))
    rows = [request_line(row, shown) for row in found['requests']]
    return lines + some(rows, REQUESTS, 'requests', f'anatomy/{page}/timeline.md')


def request_line(row: dict, shown) -> str:
    asked = row['trigger']
    origin = asked['kind'] + (f" in {shown(asked['file'])}{place(asked)}" if asked['file'] else '')
    method = '' if row['method'] == 'GET' else row['method'] + ' '
    status = f" {row['status']}" if row['status'] and (row['type'] == 'document' or row['status'] >= 300) else ''
    return (f"  {row['n']:>3}  {row['start_ms']} ms  {row['type']}{status}  {sizes(row)}  "
            f"{method}{shown(row['url'])} <- {origin}" + (f" ({asked['how']})" if asked['how'] else '')
            + timeline_report.called_from(asked, shown)
            + (f"; second visit: {row['second_visit']}" if row.get('second_visit') else ''))


def sizes(row: dict) -> str:
    found = [f'{anatomy.size(count)} {unit}' for count, unit in ((row['size'], 'wire'), (row.get('decoded'), 'decoded')) if count]
    return ', '.join(found) or '-'


def diff_lines(analyzed: Analyzed, template: str, first: dict) -> list[str]:
    page = first['page']
    found = analyzed.view(page, 'diff')
    lines = [heading('diff', analyzed, template, first),
             f"text on screen: {found['server_chars']} characters in the server's HTML, {found['rendered_chars']} rendered"]
    if found.get('not_compared'):
        return lines + [f"not compared: {found['not_compared']}"]
    if not found['regions']:
        return lines + ['no region exists or grows only after scripts run']
    notes = runs.notes(analyzed.run)
    if notes.get('sign_in') or notes.get('signed_in'):
        lines.append('no page text is quoted: this run signed in')
    rows = []
    for region in found['regions'][:CHANGES]:
        count = f" ×{region['count']}" if 'count' in region else ''
        server = 'none' if region['server_chars'] is None else region['server_chars']
        rows.append(f"{region['region']}{count}: {region['change']}; text server {server}, rendered "
                    f"{region['rendered_chars']}, new {region['added_chars']}")
        if region['sample']:
            rows += quoted('site text', [region['sample']])
    if len(found['regions']) > CHANGES:
        rows.append(f"… {len(found['regions']) - CHANGES} more regions: anatomy/{page}/diff.md in the report folder")
    return lines + rows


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
    chosen = [analyzed.resolve(page)] if page else [(found['template'], first) for found in analyzed.grouped
                                                    for first in layouts.kind_firsts(found)]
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
    lines = step_inspect.why(analyzed, argument, {template for template, _ in chosen})
    if lines:
        return lines
    read_from = ', '.join(first for _, first, _ in loads)
    raise Refusal(f'no request for {redact.url(argument)} in the load timelines of {read_from} '
                  "(each covers the first page of one kind of address)")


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
    stack = asked.get('stack') or []
    if len(stack) > 1 or any(frame.get('library') for frame in stack):
        more = f' <- … {len(stack) - FRAMES} more frames' if len(stack) > FRAMES else ''
        lines.append('   stack: ' + ' <- '.join(framed(frame, shown) for frame in stack[:FRAMES]) + more)
    if any(frame.get('library') for frame in stack):
        caller = asked.get('caller')
        lines.append(f"   caller: {shown(caller['file'])}{place(caller)}, the first frame outside the known libraries"
                     if caller else '   no caller: every recorded frame is inside a known library')
    if row['named']:
        lines.append(f"   address written at {shown(row['named']['file'])}:{row['named']['line']} (inferred)")
    return lines


def framed(frame: dict, shown) -> str:
    return shown(frame['file']) + place(frame) + (f" ({frame['library']})" if frame.get('library') else '')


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
