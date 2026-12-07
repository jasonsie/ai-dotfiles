"""web-teardown: the depth two validation runs found missing (ticket #239), tested through the command.

Recordings are built here, with the library snippets under fixtures/web-teardown/depth-two/.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_depth_two.py' -v
"""
import json
import unittest
from urllib.parse import urlencode

from test_web_teardown import FIXTURES
from test_web_teardown_gaps import SHOP, Gaps, entry, har

SECRETS = ('SECRET-DEPTH-QUERY', 'SECRET-DEPTH-BODY', 'SECRET-DEPTH-KEY', 'SECRET-DEPTH-STORED')
DEPTH_TWO = FIXTURES / 'depth-two'
PAGE = '<!DOCTYPE html><html><head></head><body>x</body></html>'


class DepthTwo(Gaps):
    def analyzed(self):
        evidence = super().analyzed()
        written = (self.run_folder / 'evidence.json', *self.report.rglob('*'),
                   *(self.run_folder / 'anatomy').rglob('*'), *(self.run_folder / 'design').rglob('*'))
        for text in [self.output] + [path.read_text() for path in written if path.is_file()]:
            for secret in SECRETS:
                self.assertNotIn(secret, text)
        return evidence

    def items(self, question, kind):
        return {item['name']: item for item in self.evidence.get(question, []) if item['kind'] == kind}

    def load(self, *entries, html=PAGE, **options):
        self.captured(har(entry(SHOP + '/', 'Document', html), *entries), html=html, **options)
        self.evidence = self.analyzed()


class LibraryTest(DepthTwo):
    def test_each_library_is_found_by_what_its_shipped_code_keeps(self):
        snippets = json.loads((DEPTH_TWO / 'libraries.json').read_text())
        self.load(*(entry(f'{SHOP}/chunk{number}.js', text=text, at=number + 1)
                    for number, text in enumerate(snippets.values())))
        found = self.items('stack-and-hosting', 'library')
        self.assertEqual(sorted(found), sorted(snippets))
        self.assertTrue(found['Relay']['source']['request'].endswith('/chunk13.js'))
        self.assertIn('Relay', self.items('data-flow', 'client-cache'))

    def test_a_mention_of_a_librarys_name_is_not_the_library(self):
        self.load(entry(SHOP + '/list.js', text=(DEPTH_TWO / 'mentions.js').read_text()))
        self.assertEqual(self.items('stack-and-hosting', 'library'), {})

    def test_relays_registers_in_an_inline_script_are_found_with_their_line(self):
        html = ('<!DOCTYPE html><html><head></head><body>\n'
                '<script>window.__PWS_RELAY_REGISTER_COMPLETED_REQUEST__("{\\"queryID\\":\\"SECRET-DEPTH-BODY\\"}", {});'
                '</script></body></html>')
        self.load(html=html)
        found = self.items('stack-and-hosting', 'library')['Relay']
        self.assertEqual((found['source']['file'], found['source']['line']), ('server HTML (HAR)', 2))
        self.assertIn('Relay', self.items('data-flow', 'client-cache'))


def posted(url, body, answer, form=False, at=1):
    """A POST with this body, a form or JSON, answered with JSON."""
    found = entry(url, 'Fetch', json.dumps(answer), method='POST', at=at)
    kind = 'application/x-www-form-urlencoded' if form else 'application/json'
    found['request']['headers'] = [{'name': 'content-type', 'value': kind}]
    found['request']['postData'] = {'mimeType': kind, 'text': urlencode(body) if form else json.dumps(body)}
    return found


class PersistedGraphqlTest(DepthTwo):
    GRAPHQL = SHOP + '/_/graphql/'

    def operations(self, *calls):
        self.load(*calls)
        return self.items('api', 'graphql-operation')

    def test_a_query_sent_by_its_id_is_persisted_and_named_from_the_response_root(self):
        found = self.operations(posted(self.GRAPHQL, {'queryID': 'abcdef0123456789', 'variables': {'q': 'SECRET-DEPTH-BODY'}},
                                       {'data': {'v3GetPinQuery': {'title': 'SECRET-DEPTH-BODY'}}, 'extensions': {}}))
        operation = found['v3GetPinQuery']
        self.assertEqual(operation['value'], 'persisted')
        self.assertEqual(operation['flags']['persisted'], 'abcdef012345')
        self.assertEqual(operation['flags']['named_from'], 'response root')

    def test_a_form_encoded_document_id_is_read_too(self):
        body = {'doc_id': '7766554433221100', 'variables': json.dumps({'q': 'SECRET-DEPTH-BODY'})}
        found = self.operations(posted(SHOP + '/api/query', body, {'data': {'viewer': {}, 'feed': {}}}, form=True))
        self.assertEqual(found['viewer+feed']['value'], 'persisted')
        self.assertIn('GraphQL', self.items('api', 'style'))

    def test_a_given_name_wins_and_an_unanswered_query_stays_anonymous(self):
        found = self.operations(
            posted(self.GRAPHQL, {'operationName': 'Cart', 'queryID': 'a' * 16, 'variables': {}}, {'data': {'cart': {}}}),
            posted(self.GRAPHQL, {'queryID': 'b' * 16, 'variables': {}}, {'errors': [{'message': 'SECRET-DEPTH-BODY'}]}, at=2))
        self.assertEqual(sorted(found), ['Cart', 'anonymous persisted bbbbbbbbbbbb'])
        self.assertNotIn('named_from', found['Cart']['flags'])

    def test_a_response_keyed_by_data_names_nothing(self):
        ids = {f'user{number}@example.test': {} for number in range(3)}
        found = self.operations(posted(self.GRAPHQL, {'queryID': 'c' * 16, 'variables': {}}, {'data': ids}))
        self.assertEqual(list(found), ['anonymous persisted cccccccccccc'])

    def test_unnamed_queries_of_different_ids_stay_apart(self):
        refused = {'message': 'SECRET-DEPTH-BODY', 'status': 429}
        found = self.operations(*(posted(self.GRAPHQL, {'queryHash': letter * 32, 'variables': {}}, refused, at=number)
                                  for number, letter in enumerate('eef', 1)))
        self.assertEqual({name: item['flags']['calls'] for name, item in found.items()},
                         {'anonymous persisted eeeeeeeeeeee': 2, 'anonymous persisted ffffffffffff': 1})

    def test_apollos_persisted_query_counts_without_its_hash(self):
        body = {'extensions': {'persistedQuery': {'version': 1}}, 'variables': {}}
        self.load(posted(SHOP + '/api/data', body, {'data': {}}))
        self.assertEqual(list(self.items('api', 'style')), ['GraphQL'])

    def test_a_query_id_without_variables_is_no_graphql(self):
        self.load(posted(SHOP + '/events', {'queryID': 'd' * 32, 'event': 'click'}, {'status': 'ok'}))
        self.assertEqual(list(self.items('api', 'style')), ['REST'])


class UndecidedTest(DepthTwo):
    AUDIT = {'axeVersion': '4.11', 'counts': {'violations': 1, 'passes': 3, 'incomplete': 3},
             'violations': [{'id': 'image-alt', 'impact': 'serious', 'nodeCount': 2, 'help': 'Images need alternative text'}],
             'incomplete': [{'id': 'aria-required-children', 'impact': 'critical', 'nodeCount': 1, 'help': 'children'},
                            {'id': 'color-contrast', 'impact': 'serious', 'nodeCount': 18, 'help': 'contrast'},
                            {'id': 'region', 'impact': None, 'nodeCount': 1, 'help': 'regions'}]}

    def test_rules_axe_left_undecided_are_counted_beside_the_violated_ones(self):
        self.load(files={'a11y.json': self.AUDIT})
        found = self.items('accessibility', 'by-impact')['findings by impact']['value']
        self.assertIn('violated: critical 0, serious 1, moderate 0, minor 0;', found)
        self.assertIn('undecided: critical 1, serious 1, moderate 0, minor 0, no impact 1', found)
        chart = (self.report / 'anatomy/accessibility.md').read_text()
        violated, undecided = self.blocks(chart, 'xychart-beta')
        self.assertIn('bar [0, 1, 0, 0]', violated)
        self.assertIn('bar [1, 1, 0, 0]', undecided)
        self.assertIn('| critical | 0 | 0 |  | 1 | 1 | aria-required-children |', chart)
        self.assertIn('| serious | 1 | 2 | image-alt | 1 | 18 | color-contrast |', chart)
        self.assertIn('| no impact | 0 | 0 |  | 1 | 1 | region |', chart)


class ReadBeforePaintTest(DepthTwo):
    HEAD = ('<!DOCTYPE html><html><head>\n'
            '<script>const KEY="themePreference"; const t=localStorage.getItem(KEY); document.documentElement.className=t;'
            ' if (localStorage.length && sessionStorage.getItem("seenBanner")) {} localStorage.lastVisit = 1;</script>\n'
            '</head><body><h1>x</h1></body></html>')

    def storage(self, html, stored=()):
        log = {'storage': {'local': [{'key': key, 'chars': 20, 'shape': None} for key in stored]}}
        self.load(html=html, files={'page-log.json': log})
        return self.items('data-flow', 'storage')

    def test_a_key_read_before_paint_has_an_item_though_nothing_wrote_it(self):
        found = self.storage(self.HEAD)
        local = found['localStorage']
        self.assertEqual(local['value'], '0 keys stored; read before paint, not stored: themePreference')
        self.assertEqual(local['flags']['read before paint'], ['themePreference'])
        self.assertEqual((local['source']['file'], local['source']['line']), ('server HTML (HAR)', 2))
        self.assertEqual(found['sessionStorage']['flags']['read before paint'], ['seenBanner'])
        self.assertIn('browser storage: localStorage, sessionStorage',
                      self.items('data-flow', 'hint')['candidate-flow']['value'])

    def test_a_stored_key_that_is_also_read_is_one_key(self):
        local = self.storage(self.HEAD, stored=('themePreference', 'cart'))['localStorage']
        self.assertEqual(local['value'], '2 keys: themePreference, cart')
        self.assertEqual(local['flags']['read before paint'], ['themePreference'])
        self.assertNotIn('read, not stored', local['flags'])

    def test_a_script_before_the_bodys_content_runs_before_paint_too(self):
        html = '<html><body><script>document.body.dataset.t = localStorage.theme</script><main>x</main></body></html>'
        self.assertEqual(self.storage(html)['localStorage']['flags']['read before paint'], ['theme'])

    def test_a_script_that_runs_later_reads_nothing_before_paint(self):
        read = 'localStorage.getItem("later")'
        html = (f'<html><head><script type="module">{read}</script><script type="application/json">{read}</script></head>'
                f'<body><main>x</main><script>{read}</script></body></html>')
        self.assertEqual(self.storage(html), {})


class WarmLoadTest(DepthTwo):
    """Two pages in one run's browser: the second gets main.js from the cache the first filled."""

    def two_pages(self, second_url=SHOP + '/about'):
        cached = entry(SHOP + '/main.js?token=SECRET-DEPTH-QUERY', text='m' * 5000, wire=0, at=10)
        self.captured(har(entry(SHOP + '/', 'Document', PAGE), entry(SHOP + '/main.js', text='m' * 5000, wire=900, at=10)))
        recording = self.root / 'second.har'
        recording.write_text(json.dumps(har(entry(second_url, 'Document', PAGE), cached,
                                            entry(SHOP + '/new.js', text='n' * 1000, wire=400, at=20))))
        self.env.update(STUB_HAR=str(recording), STUB_URL=second_url)
        self.command('capture', second_url)
        self.evidence = self.analyzed()

    def timelines(self):
        return {item['page']: item for item in self.evidence['rendering'] if item['kind'] == 'timeline'}

    def test_a_page_loaded_after_another_of_its_site_says_its_cache_was_warm(self):
        self.two_pages()
        run = json.loads((self.run_folder / 'evidence.json').read_text())['run']
        self.assertEqual([page.get('warm_after') for page in run['pages']], [None, ['p01']])
        self.assertIn('Loaded with a warm cache', (self.report / 'evidence.md').read_text())
        self.assertIn('p02 after p01', (self.report / 'evidence.md').read_text())
        self.assertIn('Warm cache: p01', self.artifact('timeline.md', 'p02'))
        self.assertNotIn('Warm cache', self.artifact('timeline.md', 'p01'))
        self.assertIn('warm cache: p01', self.command('inspect', 'timeline', 'p02'))

    def test_a_templates_weights_say_which_bytes_came_from_the_cache(self):
        self.two_pages()
        text = self.artifact('timeline.md', 'p02')
        total = len(PAGE) + 5000 + 1000
        self.assertIn(f'1 of 3 requests came from the browser cache: 5000 of {total} bytes', text)
        self.assertIn('| script | 2 | 1 | 6000 | 5000 |', text)
        self.assertIn(f'| document | 1 | 0 | {len(PAGE)} | 0 |', text)
        found = self.timelines()
        self.assertEqual((found['p02']['flags']['warm_after'], found['p02']['flags']['from_cache'],
                          found['p02']['flags']['cached_bytes']), (['p01'], 1, 5000))
        self.assertEqual(found['p01']['flags']['from_cache'], 0)
        self.assertNotIn('warm_after', found['p01']['flags'])

    def test_a_long_list_of_earlier_pages_is_cut_in_the_evidence_table(self):
        self.two_pages()
        for number in (3, 4):
            url = f'{SHOP}/about/{number}'
            self.env['STUB_URL'] = url
            self.command('capture', url)
        self.analyzed()
        self.assertIn('p04 after p01 and 2 more', (self.report / 'evidence.md').read_text())

    def test_another_sites_page_leaves_this_one_cold(self):
        self.two_pages('https://other.test/')
        run = json.loads((self.run_folder / 'evidence.json').read_text())['run']
        self.assertEqual([page.get('warm_after') for page in run['pages']], [None, None])


if __name__ == '__main__':
    unittest.main()
