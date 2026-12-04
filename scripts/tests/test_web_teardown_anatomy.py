"""web-teardown's anatomy: per page template, the document, the scripts' roles, and what scripts add.

Tests through the command, as in test_web_teardown.py. A fixture folder holds the server's HTML,
the rendered page, the scripts, and traffic.json, from which a test builds the HAR the stub records.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_anatomy.py' -v
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import unittest
from urllib.parse import urljoin

from test_web_teardown import FIXTURES, SECRETS, TOOLS, Teardown

ANATOMY = FIXTURES / 'anatomy'
ANATOMY_SECRETS = ('SECRET-ANATOMY', 'SECRETANATOMY', 'jane@secret-anatomy.example')


class Anatomy(Teardown):
    """A run captured from a fixture folder, analyzed, and its anatomy read."""

    def site(self, name):
        """The HAR and the rendered page a fixture folder describes, set for the stub; the page's address."""
        folder = ANATOMY / name
        traffic = json.loads((folder / 'traffic.json').read_text())
        entries = []
        for found in traffic['entries']:
            text = (folder / found['file']).read_text() if 'file' in found else found.get('body', '')
            headers = {'content-type': found['mime'], **found.get('headers', {})}
            entries.append({
                '_resourceType': found['type'], 'startedDateTime': '2026-12-02T04:00:00.000Z',
                'request': {'method': found.get('method', 'GET'), 'url': urljoin(traffic['origin'], found['path']),
                            'headers': []},
                'response': {'status': found.get('status', 200),
                             'headers': [{'name': k, 'value': v} for k, v in headers.items()],
                             'content': {'size': found.get('transfer', len(text)), 'mimeType': found['mime'],
                                         'text': text}}})
        har = self.root / f'{name}.har'
        har.write_text(json.dumps({'log': {'entries': entries}}))
        url = traffic['origin'] + '/'
        self.env.update(STUB_HAR=str(har), STUB_HTML=str(folder / 'rendered.html'), STUB_URL=url)
        return url

    def captured(self, name, *start_args, pages=()):
        url = self.site(name)
        self.run = self.start(*start_args, url=url)
        for address in (url, *(urljoin(url, p) for p in pages)):
            self.env['STUB_URL'] = address
            self.assertEqual(self.run_cmd('capture', address)[0], 0)
        return self.analyzed()

    def analyzed(self):
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        self.report = Path(self.notes(self.run)['report_dir'])
        self.evidence = json.loads((self.run / 'evidence.json').read_text())
        written = out + err + ''.join(p.read_text() for p in (*self.report.rglob('*'), self.run / 'evidence.json',
                                                              *(self.run / 'anatomy').rglob('*')) if p.is_file())
        for secret in (*ANATOMY_SECRETS, *SECRETS):
            self.assertNotIn(secret, written)
        return out

    def json_of(self, name, page='p01'):
        return json.loads((self.run / 'anatomy' / page / f'{name}.json').read_text())

    def markdown_of(self, name, page='p01'):
        return (self.report / 'anatomy' / page / f'{name}.md').read_text()


class DocumentTest(Anatomy):
    """The document anatomy: the first response, the head in order, the body's regions, payloads, markers."""

    def test_the_first_response_its_cache_and_its_edge(self):
        self.captured('angular')
        response = self.json_of('document')['response']
        self.assertEqual((response['status'], response['transfer_bytes']), (200, 812))
        self.assertGreater(response['bytes'], 1500)
        self.assertEqual(response['cache']['cache-control'], 'max-age=3600')
        self.assertEqual(response['edge']['x-served-by'], 'cache-sin-wsss1830092-SIN')
        self.assertEqual(response['edge']['x-cache'], 'HIT')
        markdown = self.markdown_of('document')
        self.assertIn('max-age=3600', markdown)
        self.assertIn('cache-sin-wsss1830092-SIN', markdown)

    def test_the_head_in_order_with_how_styles_and_scripts_load(self):
        self.captured('angular')
        loading = self.json_of('document')['loading']
        self.assertEqual([item['order'] for item in loading], list(range(1, len(loading) + 1)))
        theme = loading[0]
        self.assertEqual((theme['element'], theme['where'], theme['line']), ('inline script', 'head', 2))
        self.assertIn('localStorage themePreference', theme['purpose'])
        self.assertIn('before paint', theme['purpose'])
        preconnect = next(i for i in loading if i['element'] == 'preconnect')
        self.assertEqual(preconnect['url'], 'https://fonts.gstatic.com')
        sheets = [i for i in loading if i['element'] == 'stylesheet']
        self.assertEqual([s['loading'] for s in sheets],
                         ['render-blocking', 'media-swapped: print, then all (Beasties)', 'noscript fallback'])
        styles = self.json_of('document')['styles']
        self.assertEqual((styles['inline_blocks'], styles['critical_css']), (2, 'Beasties'))
        self.assertEqual(styles['framework_blocks'], 1)
        scripts = {i.get('id') or i.get('url') or i['purpose']: i for i in loading if 'script' in i['element']}
        self.assertIn('event replay', scripts['ng-event-dispatch-contract']['purpose'])
        main = scripts['https://ng.example/main-QC4S.js']
        self.assertEqual((main['element'], main['loading'], main['where']), ('script', 'module', 'body'))
        preload = next(i for i in loading if i['element'] == 'modulepreload')
        self.assertEqual(preload['url'], 'https://ng.example/chunk-HOME.js')
        purposes = [i.get('purpose', '') for i in loading]
        self.assertTrue(any('starts recording early click, keydown events' in p for p in purposes), purposes)
        self.assertTrue(any('switches the deferred stylesheet' in p for p in purposes), purposes)
        self.assertIn('csrf-token', [i.get('name') for i in loading if i['element'] == 'meta'])
        markdown = self.markdown_of('document')
        self.assertLess(markdown.index('themePreference'), markdown.index('fonts.gstatic.com'))
        self.assertIn('media-swapped', markdown)

    def changed_site(self, change):
        """The angular fixture with its HAR's entries changed; the run captured and analyzed at the address `change` gives."""
        self.site('angular')
        path = self.root / 'angular.har'
        har = json.loads(path.read_text())
        address, final = change(har['log']['entries'])
        path.write_text(json.dumps(har))
        self.env['STUB_URL'] = final
        self.run = self.start(url=address)
        self.assertEqual(self.run_cmd('capture')[0], 0)
        self.analyzed()

    def test_a_deep_page_resolves_addresses_against_its_base(self):
        deep = 'https://ng.example/docs/guide/intro'

        def change(entries):
            document = entries[0]
            document['request']['url'] = deep
            content = document['response']['content']
            content['text'] = content['text'].replace('<meta charset="utf-8">', '<meta charset="utf-8"><base href="/">')
            return deep, deep

        self.changed_site(change)
        urls = [i.get('url') for i in self.json_of('document')['loading']]
        self.assertIn('https://ng.example/main-QC4S.js', urls)
        main = next(s for s in self.json_of('scripts')['scripts'] if s['name'] == 'main-QC4S.js')
        self.assertTrue(main['loaded_by'][0].startswith('script element in the server HTML body'), main['loaded_by'])

    def test_a_redirected_page_is_read_at_the_address_it_landed_on(self):
        def change(entries):
            entries.insert(0, {'_resourceType': 'Document',
                               'request': {'method': 'GET', 'url': 'https://ng.example/old', 'headers': []},
                               'response': {'status': 301, 'headers': [{'name': 'location', 'value': '/'}],
                                            'content': {'size': 0, 'mimeType': 'text/html', 'text': ''}}})
            return 'https://ng.example/old', 'https://ng.example/'

        self.changed_site(change)
        document = self.json_of('document')
        self.assertEqual((document['response']['status'], document['url']), (200, 'https://ng.example/'))

    def test_the_body_as_a_region_tree_with_server_and_rendered_text(self):
        self.captured('angular')
        body = self.json_of('document')['body']
        root = body['regions'][0]
        self.assertEqual(root['region'], 'adev-root')
        self.assertEqual(root['server_chars'],
                         len('Docs and guides for everyone Build fast web apps Get started Footer links'))
        self.assertGreater(root['rendered_chars'], root['server_chars'])
        self.assertEqual(root['attributes']['hydration'], {'ng-server-context': 'ssg', 'ngh': 3})
        self.assertEqual(root['attributes']['encapsulation'], {'_ngcontent': 8, '_nghost': 3})
        self.assertEqual(root['attributes']['events'], {'jsaction': 2})
        children = {r['region']: r for r in root['regions']}
        self.assertEqual(list(children), ['div.adev-nav', 'main', 'footer', 'docs-cookie-popup'])
        home = children['main']['regions'][0]
        self.assertEqual((home['region'], home['server_chars']), ('adev-home', len('Build fast web apps Get started')))
        self.assertEqual(home['regions'][0]['region'], 'adev-signal-demo')
        self.assertIsNone(children['docs-cookie-popup']['server_chars'])
        markdown = self.markdown_of('document')
        mermaid = markdown.split('```mermaid')[1].split('```')[0]
        self.assertIn('flowchart', mermaid)
        self.assertIn('adev-home<br/>server 31 / rendered', mermaid)
        self.assertIn('docs-cookie-popup<br/>client only', mermaid)
        self.assertIn('ngh 3', markdown)

    def markers(self):
        return {m['name']: m for m in self.json_of('document')['markers']}

    def payloads(self):
        return {p['id']: p for p in self.json_of('document')['payloads']}

    def test_angulars_inline_payloads_and_render_context(self):
        self.captured('angular')
        state = self.payloads()['ng-state']
        self.assertEqual(state['shape'], '{__nghData__: [{n: {<key>: string}}], user: string}')
        self.assertGreater(state['bytes'], 40)
        markers = self.markers()
        self.assertEqual(markers['ng-server-context']['value'], 'ssg')
        self.assertIn('build time', markers['ng-server-context']['meaning'])
        self.assertEqual(markers['ng-version']['value'], '22.3.2')
        self.assertEqual(markers['event-replay']['value'], '2 jsaction elements')
        self.assertEqual(markers['ng-hydration']['value'], '3 elements annotated ngh')
        markdown = self.markdown_of('document')
        self.assertIn('ng-server-context', markdown)
        self.assertIn('__nghData__', markdown)

    def test_a_next_js_pages_router_page(self):
        self.captured('next-pages')
        data = self.payloads()['__NEXT_DATA__']
        self.assertIn('pageProps: {product: {id: number, name: string}', data['shape'])
        marker = self.markers()['__NEXT_DATA__']
        self.assertEqual(marker['value'], 'page /products/[id], getServerSideProps')
        root = self.json_of('document')['body']['regions'][0]
        self.assertEqual(root['region'], 'div#__next')
        self.assertEqual(root['server_chars'], root['rendered_chars'])
        self.assertIn('x-vercel-cache', self.json_of('document')['response']['edge'])

    def test_server_components_streaming_swaps_and_preloaded_state(self):
        self.captured('next-app')
        markers = self.markers()
        self.assertEqual(markers['next-flight']['value'], '2 self.__next_f chunks')
        self.assertIn('B:0 filled from S:0', markers['streaming-swaps']['value'])
        state = self.payloads()['window.__PRELOADED_STATE__']
        self.assertEqual(state['shape'], '{cart: {items: [{sku: string}]}, theme: string}')

    def test_astro_islands_nuxt_and_sveltekit_markers(self):
        self.captured('islands')
        self.assertEqual(self.markers()['astro-islands']['value'], '1 island: Counter client:visible')
        self.assertEqual(self.run_cmd('end')[0], 0)
        self.captured('nuxt')
        self.assertIn('data-ssr true', self.markers()['__NUXT_DATA__']['value'])
        self.assertIn('data-v (Vue scoped)', self.json_of('document')['body']['totals']['encapsulation'])
        self.assertEqual(self.run_cmd('end')[0], 0)
        self.captured('sveltekit')
        self.assertIn('sveltekit', self.markers())
        fetched = self.payloads()['sveltekit-fetched /api/posts?api_key=<redacted>']
        self.assertEqual(fetched['shape'], '{status: number, body: string}')


class ScriptRolesTest(Anatomy):
    """Script roles: how each script was loaded and by what, what it carries, boots, routes, defers and calls."""

    def scripts(self):
        return {s['name']: s for s in self.json_of('scripts')['scripts']}

    def test_how_each_script_was_loaded_and_by_what(self):
        self.captured('angular')
        scripts = self.scripts()
        main = scripts['main-QC4S.js']
        self.assertEqual(main['url'], 'https://ng.example/main-QC4S.js')
        self.assertIn('script element in the server HTML body, line 23 (module)', main['loaded_by'])
        self.assertEqual(main['transfer_bytes'], 600)
        self.assertIn('Angular', main['runtime'])
        self.assertEqual(scripts['chunk-HOME.js']['loaded_by'],
                         ['modulepreload in the server HTML, line 23', 'dynamic import() in main-QC4S.js line 9'])
        self.assertEqual(scripts['chunk-DEMO.js']['loaded_by'], ['dynamic import() in main-QC4S.js line 11'])
        self.assertEqual(scripts['chunk-DEMO.js']['components'], ['adev-signal-demo'])
        self.assertEqual(scripts['chunk-HOME.js']['bootstrap'], [], "another library's createRoot boots no page")

    def test_a_request_the_page_made_is_placed_without_its_query_values(self):
        url = self.site('angular')
        har = json.loads((self.root / 'angular.har').read_text())
        har['log']['entries'].append({
            '_resourceType': 'Fetch', 'request': {'method': 'GET', 'url': url + 'assets/others/versions.json?cid=visitor-163977275', 'headers': []},
            'response': {'status': 200, 'headers': [], 'content': {'size': 2, 'mimeType': 'application/json', 'text': '[]'}}})
        har['log']['entries'] = [e for e in har['log']['entries'] if e['request']['url'] != url + 'assets/others/versions.json']
        (self.root / 'angular.har').write_text(json.dumps(har))
        self.run = self.start(url=url)
        self.assertEqual(self.run_cmd('capture')[0], 0)
        self.analyzed()
        self.assertIn(('request GET', 'https://ng.example/assets/others/versions.json?…'),
                      [(c['call'], c['address']) for c in self.scripts()['main-QC4S.js']['calls']])
        self.assertNotIn('visitor-163977275', self.markdown_of('scripts'))


    def test_a_minified_angular_bundle_boot_routes_deferred_blocks_and_calls(self):
        self.captured('angular')
        main = self.scripts()['main-QC4S.js']
        [boot] = main['bootstrap']
        self.assertEqual((boot['call'], boot['line']), ('bootstrapApplication', 13))
        self.assertTrue(boot['basis'].startswith('inferred'))
        self.assertEqual(boot['options'], [
            'provideRouter(…, withInMemoryScrolling(), withViewTransitions(), withComponentInputBinding())',
            'provideClientHydration() with its defaults: withHttpTransferCache() (ships), withIncrementalHydration() (ships), '
            "withEventReplay() (on: the HTML's dispatch contract)"])
        features = {f['name']: f['line'] for f in main['features']}
        self.assertEqual((features['withEventReplay'], features['withIncrementalHydration'],
                          features['withHttpTransferCache'], features['withViewTransitions']), (4, 5, 6, 8))
        self.assertEqual([(r['path'], r['load'], r['chunk'], r['line']) for r in main['routes']],
                         [('', 'loadComponent', 'https://ng.example/chunk-HOME.js', 9),
                          ('docs/:page', 'loadChildren', 'https://ng.example/chunk-DOCS.js', 9),
                          ('{e.PLAYGROUND}', 'loadComponent', 'https://ng.example/chunk-PLAY.js', 11)])
        self.assertEqual([(d['line'], d['loads']) for d in main['deferred']],
                         [(11, ['https://ng.example/chunk-DEMO.js'])])
        calls = {(c['call'], c['address'], c['line']) for c in main['calls']}
        self.assertIn(('fetch', '/api/search?api_key=<redacted>', 12), calls)
        self.assertIn(('request GET', 'https://ng.example/assets/others/versions.json', 12), calls)
        self.assertEqual([(c['call'], c['address']) for c in self.scripts()['chunk-DEMO.js']['calls']],
                         [('EventSource', '/api/live?token=<redacted>')])
        markdown = self.markdown_of('scripts')
        for words in ('bootstrapApplication', 'withEventReplay', 'chunk-HOME.js', 'versions.json'):
            self.assertIn(words, markdown)

    def test_react_boot_lazy_components_and_beacons(self):
        self.captured('next-pages')
        main = self.scripts()['main.js']
        self.assertEqual([(b['call'], b['line'], b['options']) for b in main['bootstrap']],
                         [('hydrateRoot', 2, ['container #__next'])])
        self.assertEqual(main['loaded_by'], ['preload in the server HTML, line 1',
                                             'script element in the server HTML head, line 1 (defer)'])
        self.assertEqual([(d['how'], d['line'], d['loads']) for d in main['deferred']],
                         [('lazy()', 4, ['https://shop.example/assets/cart.js'])])
        self.assertIn(('sendBeacon', '/metrics?session=<redacted>', 5),
                      [(c['call'], c['address'], c['line']) for c in main['calls']])

    def test_next_js_own_minified_boot_and_webpack_chunks(self):
        self.captured('next-pages')
        scripts = self.scripts()
        self.assertEqual([(b['call'], b['options']) for b in scripts['webpack.js']['bootstrap']],
                         [('hydrateRoot', ['option onRecoverableError'])])
        self.assertEqual(scripts['972.d10c430071e5a41c.js']['loaded_by'],
                         ['inferred: its content hash appears in webpack.js line 1 (a bundler\'s chunk map)'])

    def test_a_client_only_shell_boot_routes_and_static_imports(self):
        self.captured('shell')
        scripts = self.scripts()
        index = scripts['index.js']
        self.assertEqual([(b['call'], b['options']) for b in index['bootstrap']], [('createRoot', ['container #root'])])
        self.assertEqual([(r['path'], r['load']) for r in index['routes']],
                         [('/reports', 'lazy'), ('/settings', 'component')])
        self.assertEqual(scripts['vendor.js']['loaded_by'], ['static import in index.js line 1'])
        self.assertEqual([(c['call'], c['address'], c['line']) for c in index['calls']], [('fetch', '/api/me', 4)])

    def test_vue_sveltekit_and_astro_boots(self):
        self.captured('nuxt')
        boots = self.scripts()['entry.js']['bootstrap']
        self.assertIn(('createSSRApp', 2, ['use ×2', 'mount #__nuxt']),
                      [(b['call'], b['line'], b['options']) for b in boots])
        self.assertEqual(self.run_cmd('end')[0], 0)
        self.captured('sveltekit')
        scripts = self.scripts()
        inline = scripts['inline script, server HTML line 3']
        self.assertEqual([(b['call'], b['options']) for b in inline['bootstrap']],
                         [('kit.start', ['data keys node_ids, data, form, error'])])
        self.assertEqual(scripts['start.js']['loaded_by'], ['dynamic import() in inline script, server HTML line 3'])
        self.assertEqual(self.run_cmd('end')[0], 0)
        self.captured('islands')
        self.assertEqual(self.scripts()['Counter.9f2c.js']['loaded_by'], ['astro-island component-url (client:visible)'])


class ServerAgainstRenderedTest(Anatomy):
    """Server against rendered: the regions that exist or grow only after scripts, and the evidence that points there."""

    def changes(self, page='p01'):
        return {r['region']: r for r in self.json_of('diff', page)['regions']}

    def test_regions_that_exist_only_after_scripts_with_a_short_public_sample(self):
        self.captured('angular')
        changes = self.changes()
        self.assertEqual(sorted(changes), ['adev-root > docs-cookie-popup', 'adev-root > main > adev-home > adev-signal-demo'])
        demo = changes['adev-root > main > adev-home > adev-signal-demo']
        self.assertEqual((demo['change'], demo['server_chars']), ('client only', None))
        self.assertTrue(demo['sample'].startswith('Type in the box to filter the list of fruits.'))
        self.assertIn('<redacted>', demo['sample'])
        self.assertLessEqual(len(demo['sample']), 161)
        self.assertIn('We use cookies', changes['adev-root > docs-cookie-popup']['sample'])
        self.assertIn('Type in the box', self.markdown_of('diff'))

    def test_alike_additions_count_once_and_a_short_one_is_not_called_moved(self):
        url = self.site('angular')
        rendered = self.root / 'alike.html'
        rendered.write_text((ANATOMY / 'angular/rendered.html').read_text().replace(
            'Footer links', 'Footer links' + '<docs-link><docs-icon>link</docs-icon></docs-link>' * 2))
        self.env['STUB_HTML'] = str(rendered)
        self.run = self.start(url=url)
        self.assertEqual(self.run_cmd('capture')[0], 0)
        self.analyzed()
        found = [r for r in self.json_of('diff')['regions'] if r['region'] == 'adev-root > footer > docs-link']
        self.assertEqual([(r['change'], r.get('count')) for r in found], [('client only', 2)])

    def test_a_client_only_shell_grows_from_nothing(self):
        self.captured('shell')
        changes = self.changes()
        self.assertEqual(sorted(changes), ['div#root > header', 'div#root > main'])
        self.assertIn('Welcome back', changes['div#root > main']['sample'])

    def test_streamed_text_that_only_moved_is_not_called_new(self):
        self.captured('next-app')
        article = self.changes()['main > article']
        self.assertEqual(article['change'], 'moved: its text was already in the server HTML')
        self.assertEqual(article['added_chars'], 0)

    def test_a_signed_in_run_keeps_no_sample_of_the_page(self):
        self.captured('angular', '--sign-in')
        demo = self.changes()['adev-root > main > adev-home > adev-signal-demo']
        self.assertIsNone(demo['sample'])
        self.assertNotIn('Type in the box', self.markdown_of('diff'))
        self.assertIn('signed in', self.markdown_of('diff'))

    def test_the_evidence_points_at_each_templates_anatomy(self):
        self.captured('angular', pages=('item/1', 'item/2'))
        self.assertEqual(sorted(p.name for p in (self.report / 'anatomy').iterdir() if p.is_dir()), ['p01', 'p02'])
        self.assertEqual(self.json_of('document', 'p02')['pages'], ['p02', 'p03'])
        self.assertEqual(self.json_of('diff', 'p02')['template'], '/item/*')
        items = self.evidence['questions']['rendering']
        found = [i for i in items if i['kind'] == 'anatomy']
        self.assertEqual([(i['page'], i['name']) for i in found], [('p01', '/'), ('p02', '/item/*')])
        self.assertIn('anatomy/p01/', found[0]['source']['file'])
        context = [i for i in items if i['kind'] == 'render-context' and i['page'] == 'p01']
        self.assertIn(('ng-server-context', 'ssg'), [(i['name'], i['value']) for i in context])
        boot = next(i for i in items if i['kind'] == 'bootstrap' and i['page'] == 'p01')
        self.assertIn('withEventReplay()', boot['value'])
        self.assertEqual(boot['source']['request'], 'GET https://ng.example/main-QC4S.js')
        only = next(i for i in items if i['kind'] == 'client-only' and i['page'] == 'p01')
        self.assertIn('docs-cookie-popup', only['value'])
        self.assertNotIn('We use cookies', json.dumps(self.evidence))


class AnatomySite:
    """A local server-rendered page whose module scripts load a chunk, fetch, and add a banner."""

    FILES = {
        '/': ('text/html; charset=utf-8',
              '<!DOCTYPE html><html><head><title>Anatomy</title>'
              '<script>document.documentElement.className = localStorage.getItem("theme") || "dark-theme"</script>'
              '<style>h1{margin:0}</style><link rel="modulepreload" href="/chunk-home.js"></head><body>'
              '<app-root ng-server-context="ssg" ng-version="22.0.0" ngh="0"><main><h1>Heading from the server</h1></main>'
              '</app-root><script type="module" src="/main.js"></script></body></html>'),
        '/main.js': ('text/javascript',
                     'function provideClientHydration(){}\nfunction withEventReplay(){}\nfunction bootstrapApplication(){}\n'
                     'bootstrapApplication(null, {providers: [provideClientHydration(withEventReplay())]});\n'
                     'const routes = [{path: "", loadComponent: () => import("./chunk-home.js")}];\n'
                     'await routes[0].loadComponent();\n'
                     'const found = await (await fetch("/api/items?token=SECRET-E2E-TOKEN")).json();\n'
                     'const banner = document.createElement("app-banner");\n'
                     'banner.textContent = "Banner added after scripts ran, listing " + found.count + " items";\n'
                     'document.querySelector("app-root").append(banner);\n'),
        '/chunk-home.js': ('text/javascript', 'export default 1;\n'),
        '/api/items': ('application/json', '{"count": 3}'),
    }

    def __init__(self):
        files = self.FILES

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                found = files.get(self.path.split('?', 1)[0])
                self.send_response(200 if found else 404)
                if found:
                    self.send_header('Content-Type', found[0])
                    self.send_header('Cache-Control', 'max-age=60')
                self.end_headers()
                self.wfile.write(found[1].encode() if found else b'')

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.httpd.server_address[1]}'

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@unittest.skipUnless(TOOLS, 'needs the pinned tools: web-teardown tools install, or WEB_TEARDOWN_TEST_TOOLS')
class AnatomyEndToEndTest(Anatomy):
    """A real run with the pinned agent-browser and Chrome for Testing, against a local site."""

    def setUp(self):
        super().setUp()
        self.tools.parent.mkdir(parents=True)
        self.tools.symlink_to(TOOLS, target_is_directory=True)
        self.site_served = AnatomySite()
        self.addCleanup(self.site_served.close)

    def test_the_anatomy_of_a_real_page(self):
        origin = self.site_served.url
        code, out, err = self.run_cmd('start', origin + '/')
        self.assertEqual(code, 0, out + err)
        self.run = self.state / 'runs' / (self.state / 'current').read_text().strip()
        self.addCleanup(self.run_cmd, 'end')
        code, out, err = self.run_cmd('capture')
        self.assertEqual(code, 0, out + err)
        self.analyzed()
        document = self.json_of('document')
        self.assertEqual(document['response']['cache']['cache-control'], 'max-age=60')
        self.assertIn(('ng-server-context', 'ssg'), [(m['name'], m['value']) for m in document['markers']])
        self.assertIn(origin + '/chunk-home.js', [i.get('url') for i in document['loading'] if i['element'] == 'modulepreload'])
        scripts = {s['name']: s for s in self.json_of('scripts')['scripts']}
        self.assertEqual(scripts['main.js']['bootstrap'][0]['options'], ['provideClientHydration(withEventReplay())'])
        self.assertEqual(scripts['chunk-home.js']['loaded_by'],
                         ['modulepreload in the server HTML, line 1', 'dynamic import() in main.js line 5'])
        self.assertIn(('fetch', '/api/items?token=<redacted>', 7),
                      [(c['call'], c['address'], c['line']) for c in scripts['main.js']['calls']])
        [banner] = self.json_of('diff')['regions']
        self.assertEqual((banner['region'], banner['change']), ('app-root > app-banner', 'client only'))
        self.assertEqual(banner['sample'], 'Banner added after scripts ran, listing 3 items')
        self.assertEqual(self.run_cmd('end')[0], 0)


if __name__ == '__main__':
    unittest.main()
