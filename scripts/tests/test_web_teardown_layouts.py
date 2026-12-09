"""Templates by layout, trimmed request graphs and transfer-cache links, through the command: no
browser and no tools. Each test writes by hand what a capture records, then runs `analyze` on it.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from support import ROOT

SCRIPT = ROOT / 'skills/web-teardown/scripts/web_teardown.py'
SITE = 'https://studied.invalid'


def docs(content):
    return (f'<body><app-root><header><nav></nav></header><main><doc-page><doc-viewer>{content}'
            '</doc-viewer></doc-page></main></app-root></body>')


GUIDE = docs('<h1>Signals</h1><doc-callout><p>A note</p></doc-callout>')
REFERENCE = docs('<h1>signal()</h1><section><table></table></section>')
PRICING = ('<body><app-root><header></header><main><price-table><div class="plans"></div></price-table>'
           '</main></app-root></body>')
PLAIN = '<body><main><h1>About</h1><p>words</p></main></body>'


def boot(columns):
    return (f'<body><header><nav></nav></header><main><div class="container"><div class="row">{columns}'
            '</div></div></main><footer></footer></body>')


def app(content):
    return ('<body><div id="root"><div class="app"><header><input type="search"></header><div class="layout">'
            f'<div class="content">{content}</div></div></div></div></body>')


def utility(content):
    return (f'<body><header></header><main><div class="mx-auto max-w-7xl"><div class="grid gap-8">{content}'
            '</div></div></main></body>')


def card(opening, closing='div'):
    return f'<{opening}><img src="x.png"><h3>Name</h3><p>words</p></{closing}>'


def field(name):
    return f'<div class="mb-3"><label>{name}</label><input name="{name}"></div>'


SAME_WRAPPERS = {
    'bootstrap': {
        '/': boot('<div class="col-12"><h1>Hi</h1><p>words</p><a>Go</a></div>' + 3 * card('div class="col-md-4"')),
        '/product': boot('<div class="col-md-6"><img src="a.png"><img src="b.png"></div><div class="col-md-6">'
                         '<h1>Shoe</h1><p>words</p><form><select></select><button>Add</button></form></div>'),
        '/blog': boot('<div class="col-lg-8"><article><h1>Post</h1><p>a</p><h2>b</h2><p>c</p></article></div>'),
        '/checkout': boot(f'<div class="col-md-8"><h1>Pay</h1><form>{field("a")}{field("b")}{field("c")}'
                          '<button>Pay</button></form></div>')},
    'app without main': {
        '/': app('<div class="hero"><h1>Hi</h1><p>words</p></div><div class="cards">'
                 + 3 * card('div class="card"') + '</div>'),
        '/settings': app(f'<h1>Settings</h1><form>{field("a")}{field("b")}{field("c")}</form>'),
        '/feed': app('<h1>Feed</h1><div class="feed">' + 4 * card('article class="post"', 'article') + '</div>')},
    'utility classes': {
        '/': utility('<div><h1>Ship faster</h1><p>words</p><a>Start</a></div><div><img src="hero.png"></div>'),
        '/pricing': utility(3 * '<div class="rounded-lg p-6"><h3>Plan</h3><p>$</p><ul><li>one</li></ul>'
                            '<button>Buy</button></div>')}}


def shell(content, tail=''):
    items = 8 * '<div class="nav-item"><div class="icon"></div><span>Go</span></div>'
    return (f'<body><div id="root"><div class="app-shell"><div class="sidebar">{items}</div><div class="main-area">'
            '<div class="topbar"><input type="search" placeholder="Search"></div>'
            f'<div class="page-content">{content}</div></div></div></div>{tail}</body>')


STAT = '<div class="stat-card"><div class="value">9</div><span>Orders</span></div>'
ROW = '<tr><td>a</td><td>b</td><td>c</td></tr>'
PANEL = '<div class="panel"><h2>Part</h2><p>words</p></div>'
SHELL = {'/dashboard': shell(f'<div class="stats">{4 * STAT}</div><div class="chart"><canvas></canvas></div>'),
         '/customers': shell(f'<h1>Customers</h1><table><tbody>{6 * ROW}</tbody></table>'),
         '/customers/detail': shell(f'<h1>Name</h1>{2 * PANEL}', tail='<div class="toasts"></div>')}


def entry(address, resource, text='', method='GET', at=0):
    return {'startedDateTime': f'2026-01-02T10:00:00.{at:03d}Z', 'time': 5, '_resourceType': resource,
            'request': {'method': method, 'url': address, 'headers': []},
            'response': {'status': 200, 'headers': [], 'content': {'size': len(text), 'text': text}, 'bodySize': len(text)}}


class Run(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='web-teardown 空間 ')
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.run_folder = self.home / '.local/state/web-teardown/runs/studied.invalid-2026-01-02'
        self.report = self.home / 'report'
        self.pages = []

    def page(self, path, rendered, server=None, entries=(), trace=None, log=None, site=SITE):
        address = path if '://' in path else site + path
        page = f'p{len(self.pages) + 1}'
        folder = self.run_folder / 'capture' / page
        folder.mkdir(parents=True)
        document = entry(address, 'Document', rendered if server is None else server)
        (folder / 'first.har').write_text(json.dumps({'log': {'entries': [document, *entries]}}))
        (folder / 'rendered.html').write_text(rendered)
        for name, value in (('trace-summary', trace), ('page-log', log)):
            if value is not None:
                (folder / f'{name}.json').write_text(json.dumps(value))
        self.pages.append({'page': page, 'url': address, 'final_url': address, 'problems': []})
        return address

    def command(self, *args):
        done = subprocess.run([sys.executable, str(SCRIPT), *args, '--run', self.run_folder.name], capture_output=True,
                              text=True, timeout=60, env={'HOME': str(self.home), 'PATH': os.defpath,
                                                          'LANG': 'en_US.UTF-8'})
        self.assertEqual((done.returncode, done.stderr), (0, ''), done.stdout)
        return done.stdout

    def analyze(self):
        (self.run_folder / 'run.json').write_text(json.dumps({
            'run': self.run_folder.name, 'url': SITE + '/', 'host': 'studied.invalid',
            'started': '2026-01-02T10:00:00+00:00', 'report_dir': str(self.report)}))
        (self.run_folder / 'capture/pages.json').write_text(json.dumps(self.pages))
        self.command('analyze')
        return json.loads((self.run_folder / 'evidence.json').read_text())

    def written(self):
        """Everything a reader of the run gets: the report folder and the agent's evidence."""
        files = [*self.report.rglob('*.md'), *self.report.rglob('*.yaml'), self.run_folder / 'evidence.json']
        return '\n'.join(path.read_text() for path in files)


class Layouts(Run):
    def test_kinds_of_address_that_share_a_layout_are_one_template(self):
        self.page('/guide/signals', GUIDE)
        self.page('/pricing', PRICING)
        self.page('/api/core/signal', REFERENCE)
        found = self.analyze()
        self.assertEqual(found['run']['templates'], [
            {'template': '/guide/signals (+1 kind)', 'pages': ['p1', 'p3'],
             'kinds': {'/guide/signals': ['p1'], '/api/core/signal': ['p3']}},
            {'template': '/pricing', 'pages': ['p2'], 'kinds': {'/pricing': ['p2']}}])
        table = (self.report / 'evidence.md').read_text()
        self.assertIn('| /guide/signals (+1 kind) | /guide/signals (p1); /api/core/signal (p3) | p1 p3 |', table)
        for page in ('p1', 'p3'):
            self.assertTrue((self.report / f'anatomy/{page}/timeline.md').is_file())
        self.assertIn("the template's pages: p1, p3", self.command('inspect', 'anatomy', '/api/core/signal'))
        merged = [item for items in found['questions'].values() for item in items
                  if item.get('template') == '/guide/signals (+1 kind)']
        self.assertTrue(merged and all(item['pages'] == 2 for item in merged))

    def test_each_kind_of_a_merged_template_keeps_its_own_anatomy_and_timeline(self):
        for path, script in (('/guide/how-signals-work', 'guide.js'), ('/guide/why-effects-run', 'later.js'),
                             ('/api/core/signal', 'reference.js')):
            self.page(path, GUIDE, server=f'<script src="/{script}"></script>{GUIDE}',
                      entries=[entry(f'{SITE}/{script}', 'Script', at=1)])
        found = self.analyze()
        self.assertEqual([t['pages'] for t in found['run']['templates']], [['p1', 'p2', 'p3']])
        for page in ('p1', 'p3'):
            for name in ('document', 'scripts', 'diff', 'timeline'):
                self.assertTrue((self.report / f'anatomy/{page}/{name}.md').is_file(), f'{page} {name}')
        self.assertFalse((self.report / 'anatomy/p2').exists())
        for view in ('anatomy', 'timeline', 'diff'):
            for argument in ('/api/core/signal', 'p3'):
                self.assertIn(f'{view} of p3,', self.command('inspect', view, argument))
        for argument in ('/guide/*', 'p2', '/guide/* (+1 kind)'):
            self.assertIn('anatomy of p1,', self.command('inspect', 'anatomy', argument))
        shown = self.command('inspect', 'anatomy', SITE + '/api/core/signal')
        self.assertIn('reference.js', shown)
        self.assertNotIn('guide.js', shown)
        self.assertIn('first load of p3', self.command('inspect', 'why', SITE + '/reference.js'))

    def test_a_template_is_named_by_its_first_captured_page_past_ten_pages(self):
        for path in ('/a', '/second', '/c', '/d', '/e', '/f', '/g', '/h', '/i', '/tenth'):
            self.page(path, GUIDE if path in ('/second', '/tenth') else PLAIN)
        merged = [t for t in self.analyze()['run']['templates'] if len(t['pages']) > 1]
        self.assertEqual(merged, [{'template': '/second (+1 kind)', 'pages': ['p2', 'p10'],
                                   'kinds': {'/second': ['p2'], '/tenth': ['p10']}}])

    def test_one_set_of_wrappers_around_different_content_is_not_one_layout(self):
        for case, pages in SAME_WRAPPERS.items():
            with self.subTest(case):
                self.setUp()
                for path, rendered in pages.items():
                    self.page(path, rendered)
                self.assertEqual([t['pages'] for t in self.analyze()['run']['templates']],
                                 [[f'p{n}'] for n in range(1, len(pages) + 1)])

    def test_one_structure_with_other_text_and_more_of_the_same_is_one_layout(self):
        section = '<section><h2>Part</h2><p>words</p></section>'
        cards = lambda count: app('<h1>Shop</h1><div class="cards">' + count * card('div class="card"') + '</div>')
        for case, first, second in (
                ('sections', docs('<h1>A</h1>' + 2 * section), docs('<h1>B</h1>' + 5 * section)),
                ('cards', cards(3), cards(9)),
                ('product', SAME_WRAPPERS['bootstrap']['/product'],
                 SAME_WRAPPERS['bootstrap']['/product'].replace('Shoe', 'Hat'))):
            with self.subTest(case):
                self.setUp()
                self.page('/first', first)
                self.page('/second', second)
                self.assertEqual([t['pages'] for t in self.analyze()['run']['templates']], [['p1', 'p2']])

    def test_a_shell_with_no_main_is_compared_by_its_content_not_its_sidebar_and_top_bar(self):
        for path, rendered in SHELL.items():
            self.page(path, rendered)
        self.page('/orders', SHELL['/customers'].replace('Customers', 'Orders').replace(ROW, 2 * ROW, 1))
        templates = self.analyze()['run']['templates']
        self.assertEqual([t['pages'] for t in templates], [['p1'], ['p2', 'p4'], ['p3']])

    def test_a_listing_is_not_a_detail_page_with_a_strip_of_related_items(self):
        item = '<li class="product"><img src="a.png"><h3>Name</h3></li>'
        wrap = lambda content: f'<body><main><div class="page"><div class="wrap">{content}</div></div></main></body>'
        self.page('/shoes', wrap(f'<h1>Shoes</h1><ul>{12 * item}</ul>'))
        self.page('/shoe', wrap('<h1>Shoe</h1><div class="gallery">' + 6 * '<img src="b.png">' + '</div>'
                                + '<div class="about">' + 12 * '<p>words</p>' + f'</div><ul>{4 * item}</ul>'))
        self.assertEqual([t['pages'] for t in self.analyze()['run']['templates']], [['p1'], ['p2']])

    def test_too_little_structure_or_another_host_keeps_kinds_apart(self):
        self.page('/about', PLAIN)
        self.page('/terms', PLAIN)
        self.page('/guide/signals', GUIDE)
        self.page('/guide/signals', GUIDE, site='https://docs.studied.invalid')
        templates = self.analyze()['run']['templates']
        self.assertEqual([t['pages'] for t in templates], [['p1'], ['p2'], ['p3'], ['p4']])


def traced(address, resource, blocking='non_blocking', by=None, kind='parser', method='GET'):
    return {'url': address, 'method': method, 'resource_type': resource, 'priority': 'High', 'render_blocking': blocking,
            'preload': False, 'from_cache': False, 'from_service_worker': False, 'transfer': 100,
            'initiator': {'type': kind, 'url': by, 'line': 3, 'column': 1} if by else None}


class TrimmedGraph(Run):
    def graphs(self, trace=True):
        home, style, app, data = (SITE + path for path in ('/', '/base.css', '/app.js', '/data.js'))
        lazy, logo, items, beacon = (SITE + path for path in ('/lazy.js', '/logo.png', '/api/items', '/collect'))
        files = [(style, 'Stylesheet'), (app, 'Script'), (data, 'Script'), (lazy, 'Script'), (logo, 'Image'),
                 (items, 'Fetch'), (beacon, 'Fetch')]
        rows = [traced(home, 'Document', 'blocking'), traced(style, 'Stylesheet', 'blocking', home),
                traced(app, 'Script', by=home), traced(data, 'Script', by=app, kind='script'),
                traced(lazy, 'Script', by=app, kind='script'), traced(logo, 'Image', by=home)]
        calls = [{'type': 'fetch', 'method': 'GET', 'url': url, 'at': 20,
                  'stack': [{'file': script, 'line': 7, 'column': 2}]} for url, script in ((items, data), (beacon, lazy))]
        self.page('/', GUIDE, entries=[entry(url, resource, at=n) for n, (url, resource) in enumerate(files, 1)],
                  trace={'requests': rows} if trace else None, log={'calls': calls})
        self.analyze()
        text = (self.report / 'anatomy/p1/timeline.md').read_text()
        trimmed = text.split('## Trimmed request graph')[1].split('## Request graph')[0]
        return trimmed, text.split('## Request graph')[1].split('## Bytes')[0]

    def test_holds_the_document_blocking_resources_calls_and_what_they_wait_on(self):
        trimmed, full = self.graphs()
        for name in ('["/"]', '"base.css"', '"app.js"', '"data.js"', '"items"', 'fetch L7', 'static import L3'):
            self.assertIn(name, trimmed)
        for name in ('lazy.js', 'logo.png', 'collect'):
            self.assertNotIn(name, trimmed)
        self.assertIn('"lazy.js"', full)
        self.assertNotIn('Not traced', trimmed)

    def test_says_when_render_blocking_is_unknown(self):
        trimmed, _ = self.graphs(trace=False)
        self.assertIn('Not traced', trimmed)
        self.assertIn('"items"', trimmed)


class TransferCache(Run):
    STATE = {
        '2815': {'b': '<h1>HELDBODY</h1>', 'h': {}, 's': 200, 'st': 'OK', 'u': '/assets/signals.md.html', 'rt': 'text'},
        '9001': {'b': {'title': 'HELDVALUE'}, 'h': {}, 's': 200, 'u': SITE + '/api/items?token=HELDTOKEN'},
        '__nghData__': [{}], 'own-key': {'u': 'not a cached response'}}

    def test_each_entry_is_filed_with_its_key_and_the_request_it_replays(self):
        server = f'<script id="ng-state" type="application/json">{json.dumps(self.STATE)}</script>' + GUIDE
        again = entry(SITE + '/api/items?token=HELDTOKEN', 'Fetch', at=5)
        for path in ('/guide/signals', '/api/core/signal'):
            self.page(path, GUIDE, server=server, entries=[again])
        found = self.analyze()
        items = {item['name']: item for item in found['questions']['data-flow'] if item['kind'] == 'transfer-cache'}
        self.assertEqual(sorted(items), ['ng-state 2815', 'ng-state 9001'])
        held, fetched = items['ng-state 2815'], items['ng-state 9001']
        self.assertEqual(held['flags'], {'key': '2815', 'replays': SITE + '/assets/signals.md.html', 'status': 200,
                                         'requested by the first load': 'no request for this path',
                                         'pages': ['p1', 'p2']})
        self.assertEqual(held['value'], f'replays {SITE}/assets/signals.md.html; body string; '
                                        'first load: no request for this path')
        self.assertEqual(held['source'], {'load': 'first', 'file': 'server HTML (HAR) #ng-state'})
        self.assertEqual(fetched['flags']['replays'], SITE + '/api/items?token=<redacted>')
        self.assertEqual(fetched['flags']['requested by the first load'], 'matched exactly')
        self.assertIn('body {title: string}', fetched['value'])
        for value in ('HELDBODY', 'HELDVALUE', 'HELDTOKEN'):
            self.assertNotIn(value, self.written())

    def replays(self, addresses, requested=()):
        state = {str(number): {'b': 'x', 'u': address} for number, address in enumerate(addresses, 1)}
        server = f'<script id="ng-state" type="application/json">{json.dumps(state)}</script>' + GUIDE
        self.page('/guide/signals', GUIDE, server=server,
                  entries=[entry(address, 'Fetch', at=n) for n, address in enumerate(requested, 1)])
        items = self.analyze()['questions']['data-flow']
        return {item['flags']['key']: item for item in items if item['kind'] == 'transfer-cache'}

    def test_says_only_what_was_compared_with_the_first_load(self):
        found = self.replays(['/api/exact?page=2', '/api/items', '/api/absent', '/api/other?page=3'],
                             [SITE + '/api/exact?page=2', SITE + '/api/items?page=2', SITE + '/api/other?page=4'])
        self.assertEqual({key: item['flags']['requested by the first load'] for key, item in found.items()}, {
            '1': 'matched exactly', '2': 'matched without its query', '3': 'no request for this path',
            '4': 'no request for this exact address'})
        for item in found.values():
            self.assertTrue(item['value'].endswith(f"first load: {item['flags']['requested by the first load']}"))

    def test_a_request_on_another_origin_is_not_reported_as_no_request_for_the_path(self):
        found = self.replays(['http://localhost:4000/api/items', 'http://localhost:4000/api/other?page=1',
                              'http://localhost:4000/api/absent'],
                             [SITE + '/api/items', SITE + '/api/other?page=2'])
        self.assertEqual([item['flags']['requested by the first load'] for item in found.values()],
                         ['path requested on another origin', 'path requested on another origin',
                          'no request for this path'])

    def test_a_default_port_or_a_trailing_slash_makes_no_difference(self):
        found = self.replays([SITE + ':443/api/port', '/api/slash/', '/api/bare', 'http://studied.invalid:abc/api/port'],
                             [SITE + '/api/port', SITE + '/api/slash', SITE + '/api/bare/'])
        self.assertEqual({key: item['flags']['requested by the first load'] for key, item in found.items()},
                         {'1': 'matched exactly', '2': 'matched exactly', '3': 'matched exactly'})

    def test_a_replayed_address_keeps_its_route_and_loses_what_names_a_person_or_a_key(self):
        key = 'sk_' + 'live_FIXTUREonly0123456789'
        access = 'AKIA' + 'FIXTUREKEYIDONLY'
        host = 'https://internal.corp.invalid:8080'
        found = self.replays([
            f'{host}/v1/users/jane.doe@corp.invalid/{key}',
            f'{host}/v1/users/jane.doe%40corp.invalid/orders/4815162342',
            f'{host}/v1/files/0f8fad5b-d9cb-469f-a165-70867728950e/content/signals.md.html?owner=jane%40corp.invalid&page=2',
            f'{host}/v1/keys/{access}'])
        self.assertEqual([item['flags']['replays'] for item in found.values()], [
            f'{host}/v1/users/<redacted>/<redacted>', f'{host}/v1/users/<redacted>/orders/<redacted>',
            f'{host}/v1/files/<redacted>/content/signals.md.html?owner=<redacted>&page=2', f'{host}/v1/keys/<redacted>'])
        for value in ('jane', key, access, '4815162342', '0f8fad5b'):
            self.assertNotIn(value, self.written())

    def test_a_replayed_address_names_no_entity_after_a_person(self):
        state = {'1': {'b': {'id': 1, 'title': 'x'}, 'u': '/v1/users/jane.doe@corp.invalid'}}
        server = f'<script id="ng-state" type="application/json">{json.dumps(state)}</script>' + GUIDE
        self.page('/guide/signals', GUIDE, server=server)
        self.analyze()
        written = self.written()
        self.assertIn('User', (self.report / 'design/entities.md').read_text())
        self.assertNotIn('jane', written.lower())

    def test_an_unreadable_address_is_skipped(self):
        state = {'1': {'b': {'title': 'x'}, 'u': 'http://[bad'}, '2': {'b': 'x', 'u': '/api/items'}}
        server = f'<script id="ng-state" type="application/json">{json.dumps(state)}</script>' + GUIDE
        self.page('/guide/signals', GUIDE, server=server)
        items = self.analyze()['questions']['data-flow']
        self.assertEqual([item['name'] for item in items if item['kind'] == 'transfer-cache'], ['ng-state 2'])

    def test_files_a_bounded_number_and_counts_the_rest(self):
        found = self.replays([f'/api/part-{number}' for number in range(43)])
        self.assertEqual(len(found), 40)
        self.assertEqual([item['flags'].get('entries not filed') for item in found.values()], [3] + 39 * [None])

    def test_an_entry_with_an_empty_key_is_named_by_its_payload(self):
        server = '<script id="ng-state" type="application/json">{"": {"b": "x", "u": "/a"}}</script>' + GUIDE
        self.page('/guide/signals', GUIDE, server=server)
        items = self.analyze()['questions']['data-flow']
        self.assertEqual([item['name'] for item in items if item['kind'] == 'transfer-cache'], ['ng-state'])


if __name__ == '__main__':
    unittest.main()
