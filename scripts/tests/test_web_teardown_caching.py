"""web-teardown: the caching answer (ticket #156), tested through the command as the rest are.

The stub agent-browser of test_web_teardown answers one HAR for every load, so these tests lay a thin
layer over it: the second `network har stop` of a page copies STUB_HAR_SECOND, and the one eval that
reads Resource Timing, service workers and Cache Storage answers STUB_CACHE_STATE. The end-to-end
tests start their own small server and skip without the pinned tools, as EndToEndTest does.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_caching.py' -v
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import unittest

from test_web_teardown import FIXTURES, STUB_AGENT_BROWSER, TOOLS, Teardown

CACHING = FIXTURES / 'caching'
SECRETS = ('SECRET-ETAG-DOC', 'SECRET-ETAG-HERO', 'SECRET-CACHE-QUERY', 'SECRET-SW-QUERY', 'SECRET-E2E-ETAG')
STUB_MARKER = "if Path(sys.argv[0]).name == 'har-to-openapi':"
CACHING_STUB = r'''
if plain[:3] == ['network', 'har', 'stop']:  # a page records two loads: the first, then the second
    counter = Path(os.environ['FAKE_LOG'] + '.hars')
    stops = int(counter.read_text()) if counter.exists() else 0
    counter.write_text(str(stops + 1))
    if stops % 2 == 1:
        if os.environ.get('STUB_HAR_SECOND'):
            shutil.copy(os.environ['STUB_HAR_SECOND'], plain[3])
        sys.exit(0)
if plain[:1] == ['eval'] and 'getEntriesByType' in plain[-1] and os.environ.get('STUB_CACHE_STATE'):
    state = json.loads(Path(os.environ['STUB_CACHE_STATE']).read_text())
    print(json.dumps({'success': True, 'data': {'result': state}, 'error': None}))
    sys.exit(0)
'''


class CachingTest(Teardown):
    def setUp(self):
        super().setUp()
        stub = self.root / 'agent-browser-stub'
        self.assertIn(STUB_MARKER, STUB_AGENT_BROWSER)
        stub.write_text(STUB_AGENT_BROWSER.replace(STUB_MARKER, CACHING_STUB + STUB_MARKER))

    def analyzed(self, scenario, state=True, second=True):
        """A run whose pages loaded the scenario's traffic twice; the caching items and the whole output."""
        folder = CACHING / scenario
        self.env.update(STUB_HAR=str(folder / 'first.har'), STUB_HTML=str(FIXTURES / 'bare/rendered.html'),
                        STUB_URL='https://shop.example/')
        if second:
            self.env['STUB_HAR_SECOND'] = str(folder / 'second.har')
        if state:
            self.env['STUB_CACHE_STATE'] = str(folder / 'cache-state.json')
        run = self.start(url='https://shop.example/')
        outputs = []
        for command in ('capture', 'analyze'):
            code, out, err = self.run_cmd(command)
            self.assertEqual(code, 0, out + err)
            outputs.append(out)
        self.run = run
        evidence = (run / 'evidence.json').read_text()
        markdown = (Path(self.notes(run)['report_dir']) / 'evidence.md').read_text()
        for secret in SECRETS:
            self.assertNotIn(secret, evidence + markdown + ''.join(outputs))
        return json.loads(evidence)['questions'].get('caching', []), markdown

    def item(self, items, kind, name, load=None):
        found = [i for i in items if i['kind'] == kind and i['name'] == name
                 and (load is None or i['source']['load'] == load)]
        self.assertEqual(len(found), 1, f'{kind} {name}: {found}')
        return found[0]


class CaptureSecondLoadTest(CachingTest):
    """`capture` loads each page a second time, as a returning visitor would, and reads what the browser kept."""

    def test_each_page_gets_a_second_load_beside_the_first(self):
        self.analyzed('cdn')
        page = self.run / 'capture/p01'
        for name in ('first.har', 'second.har', 'cache-state.json'):
            self.assertTrue((page / name).is_file(), name)
        pages = json.loads((self.run / 'capture/pages.json').read_text())
        self.assertEqual(pages[0]['loads'], ['first', 'second'])

    def test_the_second_load_is_a_visit_not_a_reload(self):
        self.analyzed('cdn')
        steps = [' '.join(call[1]) for call in self.calls('agent-browser')]
        self.assertNotIn('reload', ' '.join(steps).split())
        opens = [i for i, step in enumerate(steps) if step.startswith('open ')]
        self.assertEqual([steps[i] for i in opens], ['open about:blank', 'open https://shop.example/',
                                                      'open about:blank', 'open https://shop.example/'])
        starts = [i for i, step in enumerate(steps) if step == 'network har start']
        self.assertEqual(len(starts), 2)
        self.assertLess(opens[2], starts[1], 'the browser is blank before the second recording starts')

    def test_a_missing_second_load_is_an_open_point_not_a_stop(self):
        folder = CACHING / 'cdn'
        self.env.update(STUB_HAR=str(folder / 'first.har'), STUB_HTML=str(FIXTURES / 'bare/rendered.html'),
                        STUB_URL='https://shop.example/')
        run = self.start(url='https://shop.example/')
        code, out, err = self.run_cmd('capture')
        self.assertEqual(code, 0, out + err)
        self.assertIn('no second load was recorded', out)
        self.assertFalse((run / 'capture/p01/second.har').exists())
        self.assertEqual(self.run_cmd('analyze')[0], 0)
        items = json.loads((run / 'evidence.json').read_text())['questions']['caching']
        self.assertFalse(self.item(items, 'second-load', 'all')['present'])


class CachePolicyTest(CachingTest):
    def test_the_policy_is_a_table_per_resource_type(self):
        items, _ = self.analyzed('cdn')
        script = self.item(items, 'cache-policy', 'script')
        self.assertEqual(script['value'], 'public, max-age=31536000, immutable ×1')
        self.assertEqual(script['flags'], {'requests': 1, 'immutable': 1, 'long-lived': 1, 'hashed-name': 1})
        document = self.item(items, 'cache-policy', 'document')
        self.assertEqual(document['value'], 'public, max-age=0, must-revalidate ×1')
        self.assertEqual(document['flags'], {'requests': 1, 'etag': 1, 'vary': ['Accept-Encoding', 'Cookie']})
        image = self.item(items, 'cache-policy', 'image')
        self.assertEqual(image['value'], 'public, max-age=86400 ×1')
        self.assertEqual(image['flags'], {'requests': 1, 'etag': 1, 'last-modified': 1, 'age': 1, 'vary': ['Accept']})
        fetch = self.item(items, 'cache-policy', 'fetch')
        self.assertEqual((fetch['value'], fetch['flags']), ('no-store ×1', {'requests': 1, 'no-store': 1}))

    def test_a_site_with_no_caching_says_so(self):
        items, _ = self.analyzed('none')
        script = self.item(items, 'cache-policy', 'script')
        self.assertEqual((script['value'], script['flags']), ('no Cache-Control ×1', {'requests': 1, 'no-policy': 1}))
        self.assertEqual(self.item(items, 'cache-policy', 'stylesheet')['value'], 'no Cache-Control ×1')
        self.assertFalse(any(i['kind'] in ('cdn', 'cache-storage') for i in items))
        self.assertEqual(self.item(items, 'second-load', 'all')['value'], '3 fetched')
        self.assertEqual(self.item(items, 'asset-naming', 'fingerprinted assets')['value'],
                         '0 of 2 scripts, stylesheets and fonts carry a content hash; 0 of 2 are cached for 30 days or more')
        worker = self.item(items, 'service-worker', 'service worker')
        self.assertFalse(worker['present'])

    def test_hashed_names_and_long_lifetimes_are_set_side_by_side(self):
        items, _ = self.analyzed('cdn')
        names = self.item(items, 'asset-naming', 'fingerprinted assets')
        self.assertEqual(names['value'], '2 of 3 scripts, stylesheets and fonts carry a content hash; '
                                         '3 of 3 are cached for 30 days or more')
        self.assertEqual(names['flags'], {'hashed': 2, 'long-lived': 3, 'long-lived-unhashed': 1})


class CdnTest(CachingTest):
    def test_the_cdn_status_is_counted_per_load(self):
        items, _ = self.analyzed('cdn')
        first = self.item(items, 'cdn', 'cf-cache-status', 'first')
        second = self.item(items, 'cdn', 'cf-cache-status', 'second')
        self.assertEqual(first['value'], 'DYNAMIC ×2; HIT ×2; MISS ×2')
        self.assertEqual(second['value'], 'HIT ×4; DYNAMIC ×2')
        self.assertEqual(second['flags'], {'requests': 6})
        self.assertEqual(self.item(items, 'cdn', 'age', 'second')['value'], '3 responses carry Age, up to 300 s')

    def test_each_cdn_header_has_its_own_item_and_its_words_are_normalized(self):
        items, _ = self.analyzed('revalidation', state=False)
        self.assertEqual(self.item(items, 'cdn', 'x-vercel-cache', 'second')['value'], 'HIT ×1')
        self.assertEqual(self.item(items, 'cdn', 'x-cache', 'second')['value'], 'HIT ×1', 'Hit from cloudfront')


class SecondLoadTest(CachingTest):
    def test_resource_timing_tells_cache_hits_from_revalidations_and_downloads(self):
        items, _ = self.analyzed('cdn')
        total = self.item(items, 'second-load', 'all')
        self.assertEqual(total['value'], '3 from cache, 1 revalidated (304), 2 fetched')
        self.assertEqual(total['flags'], {'from-cache': 3, 'revalidated': 1, 'fetched': 2, 'basis': 'resource timing'})
        self.assertEqual(self.item(items, 'second-load', 'script')['value'], '1 from cache')
        self.assertEqual(self.item(items, 'second-load', 'image')['value'], '1 revalidated (304)')
        self.assertEqual(self.item(items, 'second-load', 'font')['value'], '1 from cache')
        self.assertEqual(self.item(items, 'second-load', 'document')['value'], '1 fetched')

    def test_a_304_in_the_har_counts_when_no_timing_was_read(self):
        items, _ = self.analyzed('revalidation', state=False)
        total = self.item(items, 'second-load', 'all')
        self.assertEqual(total['value'], '3 revalidated (304), 3 other')
        self.assertEqual(total['flags'], {'revalidated': 3, 'other': 3, 'basis': 'HAR statuses'})
        self.assertEqual(self.item(items, 'second-load', 'image')['value'], '1 revalidated (304)')


class ServiceWorkerTest(CachingTest):
    def test_the_scope_the_script_and_the_cache_names(self):
        items, markdown = self.analyzed('service-worker')
        worker = self.item(items, 'service-worker', 'https://shop.example/')
        self.assertEqual(worker['value'], 'https://shop.example/sw.js?token=<redacted>')
        self.assertEqual(worker['flags'], {'state': 'activated', 'fetch-handler': True, 'workbox': True})
        self.assertEqual(self.item(items, 'cache-storage', 'workbox-precache-v2-https://shop.example/')['value'], '42 entries')
        self.assertEqual(self.item(items, 'cache-storage', 'runtime-images')['value'], '7 entries')
        self.assertIn('| cache-storage | runtime-images | 7 entries |', markdown)

    def test_resources_a_worker_served_and_ones_the_browser_cannot_measure_are_told_apart(self):
        items, _ = self.analyzed('service-worker')
        total = self.item(items, 'second-load', 'all')
        self.assertEqual(total['value'], '1 from Cache Storage, 1 not measurable')
        self.assertEqual(total['flags'], {'from-worker': 1, 'unmeasured': 1, 'basis': 'resource timing'})
        self.assertEqual(self.item(items, 'second-load', 'image')['value'], '1 from Cache Storage')

    def test_a_worker_library_is_a_client_cache(self):
        items, _ = self.analyzed('service-worker')
        self.assertEqual(self.item(items, 'client-cache', 'Workbox')['value'], 'in the service worker script')


class ClientCacheTest(CachingTest):
    def test_client_cache_libraries_come_from_the_code_evidence(self):
        items, _ = self.analyzed('cdn')
        found = {i['name']: i for i in items if i['kind'] == 'client-cache'}
        self.assertEqual(sorted(found), ['Apollo Client', 'TanStack Query'])
        self.assertEqual(found['Apollo Client']['value'], 'present')
        self.assertEqual(found['Apollo Client']['flags'], {'via': 'served code'})

    def test_a_site_without_them_has_none(self):
        items, _ = self.analyzed('none')
        self.assertFalse([i for i in items if i['kind'] == 'client-cache'])


class RunsAgainTest(CachingTest):
    def test_analyze_reads_only_the_capture(self):
        self.analyzed('cdn')
        before = (self.run / 'evidence.json').read_text()
        self.assertEqual(self.run_cmd('analyze')[0], 0)
        self.assertEqual((self.run / 'evidence.json').read_text(), before)


class CachingSite:
    """A local site that caches the way a real one does: immutable hashed assets, a revalidated image, a service worker."""

    PAGE = (b'<!DOCTYPE html><html><head><link rel="stylesheet" href="/static/app.3f9a1c7e2b.css"></head><body>shop'
            b'<script src="/static/app.3f9a1c7e2b.js"></script><img src="/img/logo.png">'
            b'<script>if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js");</script></body></html>')
    WORKER = (b'self.addEventListener("install", e => e.waitUntil(caches.open("shell-v1").then(c => c.add("/img/logo.png"))));'
              b'self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));'
              b'self.addEventListener("fetch", () => {});')
    MODIFIED = 'Wed, 01 Jan 2025 00:00:00 GMT'

    def __init__(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                headers = {}
                if self.path == '/':
                    body, kind = CachingSite.PAGE, 'text/html'
                    headers = {'Cache-Control': 'no-cache', 'ETag': '"SECRET-E2E-ETAG"'}
                elif self.path.startswith('/static/'):
                    kind = 'text/css' if self.path.endswith('.css') else 'application/javascript'
                    body = b'a{}' if kind == 'text/css' else b'window.__APOLLO_CLIENT__ = {};'
                    headers = {'Cache-Control': 'public, max-age=31536000, immutable'}
                elif self.path == '/img/logo.png':
                    body, kind = b'PNG', 'image/png'
                    headers = {'Cache-Control': 'max-age=0, must-revalidate', 'Last-Modified': CachingSite.MODIFIED}
                elif self.path == '/sw.js':
                    body, kind = CachingSite.WORKER, 'application/javascript'
                    headers = {'Cache-Control': 'no-cache'}
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                if headers.get('Last-Modified') and self.headers.get('If-Modified-Since') == headers['Last-Modified']:
                    self.send_response(304)
                    for key, value in headers.items():
                        self.send_header(key, value)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header('Content-Type', kind)
                self.send_header('Content-Length', str(len(body)))
                for key, value in headers.items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.httpd.server_address[1]}'

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@unittest.skipUnless(TOOLS, 'needs the pinned tools: web-teardown tools install, or WEB_TEARDOWN_TEST_TOOLS')
class CachingEndToEndTest(Teardown):
    """A real run with the pinned agent-browser and Chrome for Testing, against a local site that caches."""

    def setUp(self):
        super().setUp()
        self.tools.parent.mkdir(parents=True)
        self.tools.symlink_to(TOOLS, target_is_directory=True)
        self.site = CachingSite()
        self.addCleanup(self.site.close)

    def test_the_second_load_shows_what_the_browser_kept(self):
        self.assertEqual(self.run_cmd('start', self.site.url + '/')[0], 0)
        run = self.state / 'runs' / (self.state / 'current').read_text().strip()
        self.addCleanup(self.run_cmd, 'end')
        for command in ('capture', 'analyze'):
            code, out, err = self.run_cmd(command)
            self.assertEqual(code, 0, out + err)
        evidence = (run / 'evidence.json').read_text()
        markdown = (Path(self.notes(run)['report_dir']) / 'evidence.md').read_text()
        for secret in SECRETS:
            self.assertNotIn(secret, evidence + markdown + out)
        items = json.loads(evidence)['questions']['caching']
        policy = {i['name']: i for i in items if i['kind'] == 'cache-policy'}
        self.assertEqual(policy['script']['value'], 'public, max-age=31536000, immutable ×1')
        self.assertEqual(policy['document']['flags']['etag'], 1)
        reuse = {i['name']: i['value'] for i in items if i['kind'] == 'second-load'}
        self.assertEqual(reuse['script'], '1 from cache')
        self.assertEqual(reuse['stylesheet'], '1 from cache')
        self.assertEqual(reuse['image'], '1 revalidated (304)')
        worker = next(i for i in items if i['kind'] == 'service-worker')
        self.assertEqual(worker['name'], self.site.url + '/')
        self.assertEqual(worker['value'], self.site.url + '/sw.js')
        self.assertTrue(worker['flags']['fetch-handler'])
        stored = next(i for i in items if i['kind'] == 'cache-storage')
        self.assertEqual((stored['name'], stored['value']), ('shell-v1', '1 entry'))
        self.assertIn('Apollo Client', [i['name'] for i in items if i['kind'] == 'client-cache'])


if __name__ == '__main__':
    unittest.main()
