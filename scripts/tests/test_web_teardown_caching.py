"""web-teardown: the caching answer (ticket #156), tested through the command as the rest are.

The stub agent-browser of test_web_teardown answers one HAR for every load, so these tests lay a thin
layer over it: the second `network har stop` of a page copies STUB_HAR_SECOND, and the one eval that
reads Resource Timing, service workers and Cache Storage answers STUB_CACHE_STATE. The end-to-end
tests start their own small server and skip without the pinned tools, as EndToEndTest does.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_caching.py' -v
"""
import json
from pathlib import Path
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


if __name__ == '__main__':
    unittest.main()
