"""web-teardown, the data-flow answer (ticket #159): where a page's data comes from, where it is held
and how it reaches the page, tested through the `web-teardown` command only.

The fixtures under fixtures/web-teardown/data-flow/ combine code evidence (state and cache libraries in
served scripts), API evidence (polled and live endpoints), hydration payloads in the server HTML,
client storage from the page recorder, and a journey. Every value that must not leave the private
folder starts with SECRET-.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_data_flow.py' -v
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import unittest

from test_web_teardown import FIXTURES, SECRETS, TOOLS, Teardown

FLOW = FIXTURES / 'data-flow'


class DataFlowTest(Teardown):
    """The evidence under the `data-flow` question, from a fixture capture."""

    def analyzed(self, journey=False):
        self.env.update(STUB_HAR=str(FLOW / 'first.har'), STUB_HTML=str(FLOW / 'rendered.html'),
                        STUB_URL='https://shop.example/', STUB_PAGE_LOG=str(FLOW / 'page-log.json'),
                        STUB_COOKIES=str(FLOW / 'cookies.json'))
        run = self.start(url='https://shop.example/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        if journey:
            self.env['STUB_SCRIPT'] = str(FLOW / 'journey.json')
            for args in (('journey', 'search and add'), ('step', 'begin', 'search for shoes'), ('step', 'end'),
                         ('step', 'begin', 'open the filter'), ('step', 'end'),
                         ('step', 'begin', 'add to cart'), ('step', 'end')):
                code, out, err = self.run_cmd(*args)
                self.assertEqual(code, 0, out + err)
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        report = Path(self.notes(run)['report_dir'])
        written = (run / 'evidence.json').read_text() + (report / 'evidence.md').read_text() + out
        for secret in SECRETS:
            self.assertNotIn(secret, written)
        items = json.loads((run / 'evidence.json').read_text())['questions'].get('data-flow', [])
        return {(i['kind'], i['name']): i for i in items}

    def test_hydration_payloads_in_the_html_show_their_shape_and_never_a_value(self):
        found = self.analyzed()
        page = found[('hydration', '__NEXT_DATA__')]
        self.assertTrue(page['value'].startswith('{products: [{id: number, name: string, price: number}], cart: {id: string, items: []}'))
        self.assertIn('dehydratedState (2 queries)', page['flags']['holds'])
        self.assertEqual(page['flags']['top'], ['props', 'page', 'query', 'buildId', 'runtimeConfig'])
        apollo = found[('hydration', '__APOLLO_STATE__')]
        self.assertEqual(apollo['value'], 'cache entries: Product 1, Viewer 1; root fields: product, viewer')
        flight = found[('hydration', 'self.__next_f')]
        self.assertEqual((flight['value'], flight['flags']['chunks']), ('React Server Component payload in 3 chunks', 3))
        late = found[('hydration', '__PRELOADED_STATE__')]
        self.assertEqual(late['value'], '{auth: {user: null, status: string}, cart: {items: [{sku: string, qty: number}]}}')
        self.assertEqual(late['source']['file'], 'rendered.html')

    def test_state_and_cache_libraries_come_from_the_code_with_what_holds_their_state(self):
        found = self.analyzed()
        stores = {name for kind, name in found if kind == 'state-library'}
        caches = {name for kind, name in found if kind == 'client-cache'}
        self.assertEqual(stores, {'Redux', 'Redux Persist', 'Vuex', 'Pinia', 'XState'})
        self.assertEqual(caches, {'TanStack Query', 'Apollo Client', 'SWR'})
        redux = found[('state-library', 'Redux')]
        self.assertEqual(redux['source']['request'], 'GET https://shop.example/static/main.js')
        self.assertEqual(redux['flags']['persisted in'], ['localStorage: persist:root'])
        self.assertEqual(redux['flags']['slices'], ['auth', 'cart', '_persist'])
        self.assertEqual(redux['flags']['embedded by the server'], ['__PRELOADED_STATE__'])
        query = found[('client-cache', 'TanStack Query')]
        self.assertEqual(query['flags']['embedded by the server'], ['__NEXT_DATA__: dehydratedState (2 queries)'])
        apollo = found[('client-cache', 'Apollo Client')]
        self.assertEqual(apollo['flags']['embedded by the server'], ['__APOLLO_STATE__'])
        self.assertNotIn('persisted in', found[('client-cache', 'SWR')]['flags'])

    def test_client_storage_is_named_and_cookies_split_by_who_can_read_them(self):
        found = self.analyzed()
        local = found[('storage', 'localStorage')]
        self.assertEqual(local['value'], '3 keys: persist:root, theme, recent-{id}')
        self.assertEqual(local['flags']['json values'], [
            'persist:root: {auth: {user: {id: number, email: string}, status: string}, cart: {items: [{sku: string, qty: number}]}, '
            '_persist: {version: number, rehydrated: boolean}}', 'recent-{id}: [string]'])
        self.assertEqual(found[('storage', 'sessionStorage')]['flags']['json values'], ['checkout: {step: string, coupon: null}'])
        self.assertEqual(found[('storage', 'IndexedDB')]['value'], 'firebaseLocalStorageDb')
        cookies = found[('storage', 'cookies')]['flags']
        self.assertEqual((cookies['httpOnly (the server alone reads them)'], cookies['script-readable']), (['session'], ['cart_id']))

    def test_an_endpoint_called_at_an_even_pace_is_polling_and_a_pair_of_calls_is_not(self):
        found = self.analyzed()
        poll = found[('polling', 'GET /api/notifications')]
        self.assertEqual((poll['value'], poll['flags']['calls'], poll['flags']['seconds']), ('4 calls, about one every 5 s', 4, 5.0))
        self.assertNotIn(('polling', 'GET /api/products'), found)

    def test_the_capture_asks_the_page_recorder_for_a_snapshot_and_keeps_it(self):
        self.analyzed()
        evals = [call[1] for call in self.calls('agent-browser') if call[1][:2] == ['--json', 'eval'] and '__wt' in call[1][2]]
        self.assertTrue(any('snapshot()' in args[2] for args in evals))
        run = self.state / 'runs' / (self.state / 'current').read_text().strip()
        self.assertIn('firebaseLocalStorageDb', (run / 'capture/p01/page-log.json').read_text())

    def test_live_channels_come_with_the_shapes_of_their_messages(self):
        found = self.analyzed()
        socket = found[('channel', 'wss://shop.example/socket.io/?EIO=4&transport=websocket&token=<redacted>')]
        self.assertEqual(socket['value'], 'WebSocket: Socket.IO')
        self.assertEqual((socket['flags']['sent'], socket['flags']['received'], socket['flags']['shapes']), (2, 6, ['number', '[string]']))
        stream = found[('channel', 'https://shop.example/events')]
        self.assertEqual(stream['value'], 'server-sent events: message 3, price 1')
        self.assertEqual(stream['flags']['shapes'], ['{sku: string, price: number}'])

    def test_each_journey_step_is_traced_from_its_action_through_its_requests_to_the_change(self):
        found = self.analyzed(journey=True)
        search = found[('step-flow', 'j01/s01 search for shoes')]
        self.assertEqual(search['value'], 'search for shoes → GET /api/search → client-side (pushState), +1,300 characters, '
                                          'stored local: recent, cookie cart_session')
        self.assertEqual((search['flags']['requests'], search['flags']['served by']), (['GET /api/search'], 'the network'))
        self.assertEqual(search['flags']['storage added'], ['local: recent'])
        filtering = found[('step-flow', 'j01/s02 open the filter')]
        self.assertEqual(filtering['value'], 'open the filter → no request → +300 characters')
        self.assertEqual(filtering['flags']['served by'], 'the page: no request, so its state or cache held the data')
        add = found[('step-flow', 'j01/s03 add to cart')]
        self.assertEqual(add['flags']['writes'], ['POST /api/cart-items'])
        self.assertEqual(add['flags']['repeated'], ['GET /api/notifications x3'])
        self.assertEqual(add['flags']['storage added'], ['session: checkout'])

    def test_without_a_journey_there_are_no_step_flows(self):
        self.assertFalse([kind for kind, _ in self.analyzed() if kind == 'step-flow'])

    def test_a_candidate_flow_sums_up_the_sources_and_the_holders_for_the_agent_to_confirm(self):
        found = self.analyzed(journey=True)
        self.assertEqual(found[('hint', 'candidate-flow')]['value'], (
            'embedded in the HTML: __NEXT_DATA__, __APOLLO_STATE__, self.__next_f, __PRELOADED_STATE__; fetched: REST, WebSocket; '
            'state held by: Redux, Redux Persist, Vuex, Pinia, XState; client cache: TanStack Query, Apollo Client, SWR; '
            'browser storage: localStorage, sessionStorage, IndexedDB, cookies; kept across visits in: localStorage: persist:root; live: 2 channels; polled: GET /api/notifications; '
            'journey steps: 2 of 3 used the network'))

    def test_a_site_that_only_sets_cookies_still_shows_them_in_the_candidate_flow(self):
        self.env.update(STUB_HAR=str(FIXTURES / 'bare/first.har'), STUB_HTML=str(FIXTURES / 'bare/rendered.html'),
                        STUB_URL='https://shop.example/', STUB_COOKIES=str(FLOW / 'cookies.json'))
        run = self.start(url='https://shop.example/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        self.assertEqual(self.run_cmd('analyze')[0], 0)
        items = json.loads((run / 'evidence.json').read_text())['questions']['data-flow']
        self.assertEqual([(i['kind'], i['name']) for i in items], [('storage', 'cookies'), ('hint', 'candidate-flow')])
        self.assertEqual(items[1]['value'], 'browser storage: cookies')

    def test_the_candidate_flow_counts_journey_steps_only_when_a_journey_was_walked(self):
        self.assertNotIn('journey steps', self.analyzed()[('hint', 'candidate-flow')]['value'])


class StoreSite:
    """A local site that holds state the way a client-rendered shop does: a payload in its HTML, a Redux-style
    store persisted to localStorage, a session record, an IndexedDB database, cookies, a live event stream,
    and an Add button that moves the History API, writes a key and posts to the server."""

    PAGE = (b'<!DOCTYPE html><html><head><title>Store</title></head><body><div id="app">server</div>'
            b'<button id="add">Add</button><script id="__NEXT_DATA__" type="application/json">'
            b'{"props": {"pageProps": {"items": [{"id": 1, "name": "SECRET-SKU-1"}]}}, "page": "/"}</script>'
            b'<script src="/app.js"></script></body></html>')
    SCRIPT = (b'var marker = "@@redux/INIT";'
              b'localStorage.setItem("persist:root", JSON.stringify({cart: JSON.stringify({items: [{sku: "SECRET-SKU-2"}]}), '
              b'_persist: JSON.stringify({version: -1, rehydrated: true})}));'
              b'sessionStorage.setItem("checkout", JSON.stringify({step: "cart"}));'
              b'indexedDB.open("shop-db", 1);'
              b'new EventSource("/events");'
              b'document.getElementById("add").onclick = () => { history.pushState({}, "", "/cart"); '
              b'localStorage.setItem("last-added", "SECRET-SKU-3"); '
              b'fetch("/api/cart-items", {method: "POST"}).then(r => r.json())'
              b'.then(d => { document.getElementById("app").textContent = "added " + d.count; }); };')

    def __init__(self):
        page, script = self.PAGE, self.SCRIPT

        class Handler(BaseHTTPRequestHandler):
            def reply(self, kind, body, *cookies):
                self.send_response(200)
                self.send_header('Content-Type', kind)
                for cookie in cookies:
                    self.send_header('Set-Cookie', cookie)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path == '/':
                    self.reply('text/html; charset=utf-8', page, 'cart_id=SECRET-CART-ID; Path=/',
                               'session=SECRET-SESSION-VALUE-123; Path=/; HttpOnly')
                elif self.path == '/app.js':
                    self.reply('application/javascript', script)
                elif self.path == '/events':
                    self.reply('text/event-stream', b'data: {"sku": "SECRET-SKU-1", "price": 3}\n\n' * 2)
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length') or 0))
                self.reply('application/json', b'{"count": 1}')

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.httpd.server_address[1]}'

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@unittest.skipUnless(TOOLS, 'needs the pinned tools: web-teardown tools install, or WEB_TEARDOWN_TEST_TOOLS')
class DataFlowEndToEndTest(Teardown):
    """A real run with the pinned agent-browser and Chrome for Testing, against a local site that holds state."""

    def setUp(self):
        super().setUp()
        self.tools.parent.mkdir(parents=True)
        self.tools.symlink_to(TOOLS, target_is_directory=True)
        self.site = StoreSite()
        self.addCleanup(self.site.close)

    def run_through(self, *commands):
        self.assertEqual(self.run_cmd('start', self.site.url + '/')[0], 0)
        run = self.state / 'runs' / (self.state / 'current').read_text().strip()
        self.addCleanup(self.run_cmd, 'end')
        for args in commands:
            code, out, err = self.run_cmd(*args)
            self.assertEqual(code, 0, out + err)
        evidence = (run / 'evidence.json').read_text()
        markdown = (Path(self.notes(run)['report_dir']) / 'evidence.md').read_text()
        for secret in SECRETS:
            self.assertNotIn(secret, evidence + markdown)
        items = json.loads(evidence)['questions']['data-flow']
        return {(i['kind'], i['name']): i for i in items}

    def test_state_held_in_the_page_and_the_browser(self):
        found = self.run_through(('capture',), ('analyze',))
        self.assertEqual(found[('hydration', '__NEXT_DATA__')]['value'], '{items: [{id: number, name: string}]}')
        redux = found[('state-library', 'Redux')]
        self.assertEqual(redux['flags']['persisted in'], ['localStorage: persist:root'])
        self.assertEqual(sorted(redux['flags']['slices']), ['_persist', 'cart'])  # the browser's eval may sort keys
        persisted = found[('storage', 'localStorage')]['flags']['json values'][0]
        self.assertIn('cart: {items: [{sku: string}]}', persisted, 'a slice stored as a string of JSON is opened')
        self.assertEqual(found[('storage', 'sessionStorage')]['value'], '1 keys: checkout')
        self.assertEqual(found[('storage', 'IndexedDB')]['value'], 'shop-db')
        cookies = found[('storage', 'cookies')]['flags']
        self.assertEqual((cookies['httpOnly (the server alone reads them)'], cookies['script-readable']),
                         (['session'], ['cart_id']))

    def test_a_live_stream_and_a_journey_step_on_a_local_site(self):
        found = self.run_through(('capture',), ('journey', 'add to cart'), ('step', 'begin', 'press Add'),
                                 ('ab', 'click', '#add'), ('step', 'end'), ('analyze',))
        stream = found[('channel', self.site.url + '/events')]
        self.assertTrue(stream['value'].startswith('server-sent events: message'), stream)
        self.assertEqual(stream['flags']['shapes'], ['{sku: string, price: number}'])
        step = found[('step-flow', 'j01/s01 press Add')]
        self.assertEqual(step['flags']['writes'], ['POST /api/cart-items'])
        self.assertEqual((step['flags']['navigation'], step['flags']['storage added']), ('client-side (pushState)', ['local: last-added']))
        self.assertEqual(step['flags']['served by'], 'the network')


if __name__ == '__main__':
    unittest.main()
