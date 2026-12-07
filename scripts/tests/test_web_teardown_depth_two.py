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
        self.assertEqual(sorted(found), ['Cart', 'anonymous persisted'])
        self.assertNotIn('named_from', found['Cart']['flags'])

    def test_a_response_keyed_by_data_names_nothing(self):
        ids = {f'user{number}@example.test': {} for number in range(3)}
        found = self.operations(posted(self.GRAPHQL, {'queryID': 'c' * 16, 'variables': {}}, {'data': ids}))
        self.assertEqual(list(found), ['anonymous persisted'])

    def test_a_query_id_without_variables_is_no_graphql(self):
        self.load(posted(SHOP + '/events', {'queryID': 'd' * 32, 'event': 'click'}, {'status': 'ok'}))
        self.assertEqual(list(self.items('api', 'style')), ['REST'])


if __name__ == '__main__':
    unittest.main()
