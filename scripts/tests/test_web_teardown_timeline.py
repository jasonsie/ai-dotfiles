"""web-teardown's load timeline (#174): what each template's first page asked for, and what triggered it.

Through the command, as test_web_teardown does: hand-made recordings, a trace and a recorder log stand in for
the browser. The end-to-end test needs the pinned tools and serves its own site.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_timeline.py' -v
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import threading
import unittest

from test_web_teardown import FIXTURES, TOOLS, Teardown

FIXTURE = FIXTURES / 'timeline'
SHOP = 'https://shop.example'
SECRETS = ('SECRET-TIMELINE-TOKEN', 'SECRET-TIMELINE-FRAME', 'SECRET-TIMELINE-BODY')


class TraceCaptureTest(Teardown):
    """`capture`: one trace on each template's first page, kept only as a summary."""

    def setUp(self):
        super().setUp()
        self.env.update(STUB_HAR=str(FIXTURE / 'first.har'), STUB_HTML=str(FIXTURE / 'rendered.html'),
                        STUB_TRACE=str(FIXTURE / 'trace.json'), STUB_URL=SHOP + '/')

    def test_the_first_load_is_traced_and_summarized(self):
        run = self.start(url=SHOP + '/')
        code, out, err = self.run_cmd('capture')
        self.assertEqual(code, 0, out + err)
        steps = [' '.join(call[1]) for call in self.calls('agent-browser')]
        began = steps.index('trace start')
        stopped = next(i for i, step in enumerate(steps) if step.startswith('trace stop'))
        self.assertLess(steps.index('network har start'), began)
        self.assertLess(began, steps.index(f'open {SHOP}/'))
        self.assertLess(steps.index(f'open {SHOP}/'), stopped)
        summary = json.loads((run / 'capture/p01/trace-summary.json').read_text())
        requests = {r['url']: r for r in summary['requests']}
        main = requests[SHOP + '/main.js']
        self.assertEqual(main['initiator'], {'type': 'parser', 'fetch_type': 'script', 'url': SHOP + '/',
                                             'line': 6, 'column': 11}, 'lines and columns count from 1')
        self.assertEqual((main['priority'], main['render_blocking'], main['transfer']), ('High', 'non_blocking', 1100))
        self.assertEqual(summary['evaluations'], [{'url': SHOP + '/main.js', 'ms': 57.0}])
        self.assertEqual(summary['long_tasks'], [{'start_ms': 189.0, 'ms': 62.0}],
                         'only the page\'s main thread, only past 50 ms')
        self.assertEqual(summary['paint'], {'first_contentful_paint': 145.0, 'largest_contentful_paint': 200.0,
                                            'dom_content_loaded': 255.0, 'load': 345.0})

    def test_the_raw_trace_never_stays_on_disk(self):
        run = self.start(url=SHOP + '/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        kept = [p for p in self.state.rglob('*') if p.is_file() and 'traceEvents' in p.read_text(errors='replace')]
        self.assertEqual(kept, [])
        self.assertTrue((run / 'capture/p01/trace-summary.json').is_file())

    def test_a_trace_that_cannot_be_read_is_deleted_and_noted(self):
        broken = self.root / 'broken.json'
        broken.write_text('{"traceEvents": [ SECRET-TIMELINE-BODY')
        self.env['STUB_TRACE'] = str(broken)
        run = self.start(url=SHOP + '/')
        code, out, err = self.run_cmd('capture')
        self.assertEqual(code, 0, out + err)
        self.assertIn('trace', out)
        self.assertNotIn('SECRET', out + err)
        self.assertEqual([p for p in self.state.rglob('*') if p.is_file() and 'traceEvents' in p.read_text(errors='replace')], [])
        self.assertFalse((run / 'capture/p01/trace-summary.json').exists())

    def test_the_recorder_log_is_read_from_the_traced_load_before_a_later_step_reloads_the_page(self):
        self.start(url=SHOP + '/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        steps = [' '.join(call[1]) for call in self.calls('agent-browser')]
        read = next(i for i, step in enumerate(steps) if 'window.__wt.snapshot' in step)
        self.assertLess(read, steps.index('--json vitals'), 'vitals loads the page again, which starts a new log')

    def test_only_a_templates_first_page_is_traced(self):
        pages = [SHOP + path for path in ('/', '/product/1', '/product/2', '/about')]
        run = self.start(*[word for page in pages for word in ('--page', page)], url=SHOP + '/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        traced = sorted(p.parent.name for p in run.glob('capture/*/trace-summary.json'))
        self.assertEqual(traced, ['p01', 'p02', 'p04'])


class Timeline(Teardown):
    """A captured shop page, analyzed; `self.trace` and `self.page_log` off leave those recordings out."""

    trace = page_log = True

    def setUp(self):
        super().setUp()
        self.env.update(STUB_HAR=str(FIXTURE / 'first.har'), STUB_HTML=str(FIXTURE / 'rendered.html'),
                        STUB_URL=SHOP + '/')
        if self.trace:
            self.env['STUB_TRACE'] = str(FIXTURE / 'trace.json')
        if self.page_log:
            self.env['STUB_PAGE_LOG'] = str(FIXTURE / 'page-log.json')

    def analyzed(self, *start_args):
        self.run_folder = self.start(*start_args, url=SHOP + '/')
        outputs = []
        for command in ('capture', 'analyze'):
            code, out, err = self.run_cmd(command)
            self.assertEqual(code, 0, out + err)
            outputs.append(out + err)
        self.output = ''.join(outputs)
        self.report = Path(self.notes(self.run_folder)['report_dir'])

    def timeline(self, page='p01'):
        return json.loads((self.run_folder / 'anatomy' / page / 'timeline.json').read_text())

    def rows(self):
        return {r['url'].removeprefix(SHOP): r for r in self.timeline()['requests']}

    def assert_triggers(self, expected):
        """{address: (kind, observed or inferred, file, line)}"""
        rows = self.rows()
        found = {address: (t['kind'], t['how'], t['file'] and t['file'].removeprefix(SHOP), t['line'])
                 for address, t in ((address, rows[address]['trigger']) for address in expected)}
        self.assertEqual(found, expected)


CART = '/api/cart?token=<redacted>'
SOCKET = 'wss://live.shop.example/socket?token=<redacted>'


class TriggerTest(Timeline):
    """`analyze` with a trace and a recorder log: who asked for each request."""

    def test_the_trace_names_what_the_document_stylesheets_and_imports_asked_for(self):
        self.analyzed()
        self.assert_triggers({
            '/': ('navigation', 'observed', None, None),
            '/chunk-HOME.js': ('preload', 'observed', '/', 3),
            '/styles.css': ('parser', 'observed', '/', 4),
            '/main.js': ('parser', 'observed', '/', 6),
            '/media/hero.png': ('css', 'observed', '/styles.css', 2),
            '/chunk-SHARED.js': ('static import', 'observed', '/main.js', 1),
            '/favicon.ico': ('browser', 'observed', None, None),
        })

    def test_a_script_made_request_is_attributed_to_the_line_that_made_it(self):
        self.analyzed()
        self.assert_triggers({
            '/assets/versions.json': ('fetch', 'observed', '/vendor-http.js?key=<redacted>', 12),
            CART: ('xhr', 'observed', '/main.js', 5),
            'https://stats.vendor.test/collect': ('beacon', 'observed', '/', 6),
            SOCKET: ('websocket', 'observed', '/chunk-SHARED.js', 1),
        })
        versions = self.rows()['/assets/versions.json']
        self.assertEqual(versions['named'], {'file': SHOP + '/main.js', 'line': 3},
                         'where the app writes the address the library fetched')
        self.assertEqual([f['line'] for f in versions['trigger']['stack']], [12, 9])

    def test_a_dynamic_import_is_inferred_from_the_script_that_names_it(self):
        self.analyzed()
        self.assert_triggers({'/chunk-LAZY.js': ('dynamic import', 'inferred', '/main.js', 4)})

    def test_each_request_carries_its_times_size_cache_and_priority_in_start_order(self):
        self.analyzed()
        found = self.timeline()
        starts = [r['start_ms'] for r in found['requests']]
        self.assertEqual(starts, sorted(starts))
        self.assertEqual(len(starts), 12, 'eleven recorded requests and the socket; the data: address is no request')
        main = self.rows()['/main.js']
        self.assertEqual({k: main[k] for k in ('type', 'start_ms', 'duration_ms', 'size', 'transfer', 'render_blocking',
                                               'priority', 'party', 'evaluation_ms')},
                         {'type': 'script', 'start_ms': 92, 'duration_ms': 60, 'size': 3000, 'transfer': 1100,
                          'render_blocking': 'non_blocking', 'priority': 'High', 'party': 'first party',
                          'evaluation_ms': 57.0})
        self.assertEqual(self.rows()['/']['cache'], 'CDN HIT, age 120 s')
        self.assertEqual(self.rows()['https://stats.vendor.test/collect']['party'], 'vendor.test')
        self.assertEqual(found['long_tasks'], [{'start_ms': 189.0, 'ms': 62.0}])
        self.assertEqual(found['milestones']['first_contentful_paint'], 145.0)

    def test_no_secret_or_body_value_reaches_the_timeline(self):
        self.analyzed()
        written = [self.output, (self.run_folder / 'evidence.json').read_text(),
                   (self.run_folder / 'anatomy/p01/timeline.json').read_text(),
                   (self.report / 'anatomy/p01/timeline.md').read_text(), (self.report / 'evidence.md').read_text()]
        for secret in SECRETS:
            for text in written:
                self.assertNotIn(secret, text)

    def test_one_timeline_per_template_listed_in_the_evidence(self):
        self.analyzed('--page', SHOP + '/', '--page', SHOP + '/product/1', '--page', SHOP + '/product/2')
        self.assertEqual(sorted(p.parent.name for p in self.report.glob('anatomy/*/timeline.md')), ['p01', 'p02'])
        self.assertEqual(self.timeline('p02')['pages'], ['p02', 'p03'])
        items = [i for i in json.loads((self.run_folder / 'evidence.json').read_text())['questions']['rendering']
                 if i['kind'] == 'timeline']
        self.assertEqual([(i['page'], i['name']) for i in items], [('p01', '/'), ('p02', '/product/*')])
        self.assertIn('anatomy/p02/timeline.md', items[1]['value'])
        self.assertIn('anatomy', self.output)


class GraphTest(Timeline):
    """timeline.md's Mermaid: the waterfall, the request graph and the bytes."""

    def blocks(self):
        self.analyzed()
        text = (self.report / 'anatomy/p01/timeline.md').read_text()
        found = re.findall(r'^```mermaid\n(.*?)^```$', text, re.M | re.S)
        self.assertEqual([block.split()[0] for block in found], ['gantt', 'flowchart', 'pie', 'pie', 'pie'])
        return [[line.strip() for line in block.splitlines()] for block in found]

    def test_the_waterfall_places_each_request_in_milliseconds(self):
        waterfall = self.blocks()[0]
        for line in ('dateFormat x', '1 / :r1, 0, 80', '3 styles.css :crit, r3, 91, 121', '4 main.js :r4, 92, 152',
                     'first contentful paint :milestone, 145, 145'):
            self.assertIn(line, waterfall)
        socket = next(line for line in waterfall if 'socket' in line)
        self.assertTrue(socket.endswith(', 325, 326'), 'a bar needs a length')

    def test_the_request_graph_labels_each_edge_with_trigger_and_line_and_dashes_what_is_inferred(self):
        graph = self.blocks()[1]
        nodes = dict(re.match(r'(\w+)\["(.*)"\]$', line).groups() for line in graph if line.endswith('"]'))
        edges = set()
        for line in graph:
            found = re.match(r'(\w+) (-->|-\.->)\|"(.*)"\| (\w+)$', line)
            if found:
                source, arrow, label, target = found.groups()
                edges.add((nodes[source], arrow, label, nodes[target]))
        for edge in (('/', '-->', 'parser L6', 'main.js'),
                     ('/', '-->', 'preload L3', 'chunk-HOME.js'),
                     ('main.js', '-->', 'static import L1', 'chunk-SHARED.js'),
                     ('main.js', '-.->', 'dynamic import L4, inferred', 'chunk-LAZY.js'),
                     ('main.js', '-->', 'xhr L5', 'cart'),
                     ('vendor-http.js', '-->', 'fetch L12', 'versions.json'),
                     ('main.js', '-.->', 'address written L3', 'versions.json'),
                     ('/', '-->', 'beacon L6', 'stats.vendor.test/collect'),
                     ('chunk-SHARED.js', '-->', 'websocket L1', 'live.shop.example/socket')):
            self.assertIn(edge, edges)
        self.assertNotIn('hero.png', nodes.values(), 'images and fonts stay in the table')

    def test_bytes_are_drawn_by_type_and_by_party(self):
        _, _, types, parties, _ = self.blocks()
        self.assertIn('"image" : 9000', types)
        self.assertIn('"everything else" : 2', types)
        self.assertIn('"vendor.test" : 2', parties)
        self.assertTrue(any(line.startswith('"first party" : ') for line in parties))


class InferenceTest(Timeline):
    """A capture with neither trace nor recorder log: every trigger is inferred, and says so."""

    trace = page_log = False

    def test_triggers_come_from_the_document_the_stylesheets_and_the_scripts(self):
        self.analyzed()
        self.assert_triggers({
            '/chunk-HOME.js': ('preload', 'inferred', '/', 3),
            '/styles.css': ('parser', 'inferred', '/', 4),
            '/main.js': ('parser', 'inferred', '/', 6),
            '/media/hero.png': ('css', 'inferred', '/styles.css', 2),
            '/chunk-SHARED.js': ('static import', 'inferred', '/main.js', 1),
            '/assets/versions.json': ('address in code', 'inferred', '/main.js', 3),
            CART: ('address in code', 'inferred', '/main.js', 5),
            '/chunk-LAZY.js': ('dynamic import', 'inferred', '/main.js', 4),
            '/favicon.ico': ('unknown', None, None, None),
        })
        self.assertFalse(self.timeline()['traced'])

    def test_redirects_and_preflights_are_named_from_the_recording(self):
        recording = json.loads((FIXTURE / 'first.har').read_text())
        entries = recording['log']['entries']
        moved = json.loads(json.dumps(entries[1]))
        moved['request']['url'] = SHOP + '/old-logo.svg'
        moved['response'].update(status=301, headers=[{'name': 'Location', 'value': '/logo.svg'}])
        arrived = json.loads(json.dumps(entries[1]))
        arrived['request']['url'] = SHOP + '/logo.svg'
        asked = json.loads(json.dumps(entries[6]))
        asked['request'].update(method='OPTIONS', headers=[{'name': 'Access-Control-Request-Method', 'value': 'GET'}])
        asked['_resourceType'] = 'Preflight'
        entries += [moved, arrived, asked]
        changed = self.root / 'changed.har'
        changed.write_text(json.dumps(recording))
        self.env['STUB_HAR'] = str(changed)
        self.analyzed()
        self.assert_triggers({'/logo.svg': ('redirect', 'observed', '/old-logo.svg', None)})
        preflight = [r for r in self.timeline()['requests'] if r['method'] == 'OPTIONS']
        self.assertEqual(preflight[0]['trigger']['kind'], 'CORS preflight')


PAGE = """<!DOCTYPE html>
<html><head><link rel="modulepreload" href="/preloaded.js">
</head><body>
<script type="module" src="/main.js"></script>
</body></html>
"""
MAIN = """import {a} from './shared.js';
const items = () => fetch(`/api/items?token=SECRET-TIMELINE-TOKEN&load=${Math.random()}`);
await items();
const xhr = new XMLHttpRequest(); xhr.open('GET', '/api/xhr'); xhr.send();
navigator.sendBeacon('/api/beacon', 'SECRET-TIMELINE-BODY');
await import(`./lazy.js`);
new EventSource('/api/events');
new WebSocket(location.origin.replace('http', 'ws') + '/api/socket');
"""
SERVED = {'/': ('text/html', PAGE), '/main.js': ('text/javascript', MAIN),
          '/shared.js': ('text/javascript', 'export const a = 1;'),
          '/preloaded.js': ('text/javascript', 'export const p = 1;'),
          '/lazy.js': ('text/javascript', 'export const l = 1;'),
          '/api/items': ('application/json', '{"items": "SECRET-TIMELINE-BODY"}'),
          '/api/xhr': ('application/json', '{}'), '/api/beacon': ('text/plain', 'ok'),
          '/api/events': ('text/event-stream', 'retry: 600000\ndata: ready\n\n')}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.rfile.read(int(self.headers.get('Content-Length') or 0))
        mime, text = SERVED.get(self.path.split('?')[0], ('text/plain', None))
        self.send_response(200 if text is not None else 404)
        self.send_header('Content-Type', mime)
        self.end_headers()
        self.wfile.write((text or '').encode())

    do_POST = do_GET

    def log_message(self, *args):
        pass


@unittest.skipUnless(TOOLS, 'needs the pinned tools: web-teardown tools install, or WEB_TEARDOWN_TEST_TOOLS')
class TimelineEndToEndTest(Teardown):
    """A real browser on a local site: the trace and the recorder agree on who asked for what."""

    def setUp(self):
        super().setUp()
        self.tools.parent.mkdir(parents=True)
        self.tools.symlink_to(TOOLS, target_is_directory=True)
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.site = f'http://127.0.0.1:{server.server_address[1]}'

    def test_each_script_made_request_is_attributed_to_its_line(self):
        self.assertEqual(self.run_cmd('start', self.site + '/')[0], 0)
        run = self.state / 'runs' / (self.state / 'current').read_text().strip()
        self.addCleanup(self.run_cmd, 'end')
        outputs = []
        for command in ('capture', 'analyze'):
            code, out, err = self.run_cmd(command)
            self.assertEqual(code, 0, out + err)
            outputs.append(out + err)
        self.assertEqual([p.name for p in self.state.rglob('*trace*.json')], ['trace-summary.json'])
        found = json.loads((run / 'anatomy/p01/timeline.json').read_text())
        self.assertTrue(found['traced'] and found['recorder'])
        short = lambda address: address and re.sub(r'^\w+://[^/]+', '', address).split('?')[0]  # noqa: E731
        triggers = {short(r['url']): (r['trigger']['kind'], r['trigger']['how'], short(r['trigger']['file']),
                                      r['trigger']['line']) for r in found['requests']}
        for address, expected in {
                '/preloaded.js': ('preload', 'observed', '/', 2),
                '/main.js': ('parser', 'observed', '/', 4),
                '/shared.js': ('static import', 'observed', '/main.js', 1),
                '/api/items': ('fetch', 'observed', '/main.js', 2),
                '/api/xhr': ('xhr', 'observed', '/main.js', 4),
                '/api/beacon': ('beacon', 'observed', '/main.js', 5),
                '/lazy.js': ('dynamic import', 'inferred', '/main.js', 6),
                '/api/events': ('eventsource', 'observed', '/main.js', 7),
                '/api/socket': ('websocket', 'observed', '/main.js', 8)}.items():
            self.assertEqual(triggers.get(address), expected, address)
        self.assertIn('/main.js', [short(e['url']) for e in found['evaluations']])
        written = outputs + [(run / 'evidence.json').read_text(), (run / 'anatomy/p01/timeline.json').read_text(),
                             next(Path(self.notes(run)['report_dir']).glob('anatomy/p01/timeline.md')).read_text()]
        for text in written:
            self.assertNotIn('SECRET-TIMELINE', text)


if __name__ == '__main__':
    unittest.main()
