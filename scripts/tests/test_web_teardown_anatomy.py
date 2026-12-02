"""web-teardown's anatomy: per page template, the document, the scripts' roles, and what scripts add.

Tests through the command, as in test_web_teardown.py. A fixture folder holds the server's HTML,
the rendered page, the scripts, and traffic.json, from which a test builds the HAR the stub records.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_anatomy.py' -v
"""
import json
from pathlib import Path
import unittest
from urllib.parse import urljoin

from test_web_teardown import FIXTURES, SECRETS, Teardown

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


if __name__ == '__main__':
    unittest.main()
