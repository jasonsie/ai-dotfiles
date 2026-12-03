"""web-teardown, the design draft (ticket #186): the features, components, entities and product type
`analyze` drafts for the report, `inspect design` and `start --focus`, tested through the
`web-teardown` command only.

The fixtures under fixtures/web-teardown/design-draft/ are hand-made captures; every value that must
not leave the private folder starts with SECRET-.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_design_draft.py' -v
"""
import json
from pathlib import Path
import re
import shutil
import unittest

from test_web_teardown import FIXTURES, Teardown
import test_web_teardown_anatomy as anatomy_tests

DRAFT = FIXTURES / 'design-draft'


class Drafted(Teardown):
    """A run captured from one fixture folder, then analyzed."""

    def fixture(self, name):
        folder = DRAFT / name
        self.env.update(STUB_HAR=str(folder / 'first.har'), STUB_HTML=str(folder / 'rendered.html'))
        for variable, file in (('STUB_PAGE_LOG', 'page-log.json'), ('STUB_REACT_TREE', 'react-tree.txt'),
                               ('STUB_COOKIES', 'cookies.json')):
            self.env.pop(variable, None)
            if (folder / file).is_file():
                self.env[variable] = str(folder / file)

    def drafted(self, name, url, *start):
        self.fixture(name)
        self.env['STUB_URL'] = url
        run = self.start(*start, url=url)
        for command in (('capture',), ('analyze',)):
            code, self.out, err = self.run_cmd(*command)
            self.assertEqual(code, 0, self.out + err)
        self.run_folder = run
        self.report = Path(self.notes(run)['report_dir'])
        self.assert_no_secret(self.out, *self.written())
        return run

    def written(self):
        files = [*(self.report / 'design').glob('*.md'), *(self.run_folder / 'design').glob('*.json'),
                 self.run_folder / 'evidence.json', self.report / 'evidence.md']
        return [path.read_text() for path in files if path.is_file()]

    def assert_no_secret(self, *texts):
        for text in texts:
            self.assertNotIn('SECRET-', text)

    def draft(self, part):
        return json.loads((self.run_folder / 'design' / f'{part}.json').read_text())

    def markdown(self, part):
        return (self.report / 'design' / f'{part}.md').read_text()


class FeaturesTest(Drafted):
    def features(self):
        self.drafted('shop', 'https://shop.example/')
        return {row['feature']: row for row in self.draft('features')['features']}

    def assert_cited(self, rows):
        """Every row cites evidence ids evidence.json holds, or anchors that start with a page, and says
        observed or inferred, and from what."""
        evidence = json.loads((self.run_folder / 'evidence.json').read_text())
        known = {item['id'] for items in evidence['questions'].values() for item in items}
        for row in rows:
            self.assertTrue(row['evidence'] or row['anchors'], row)
            self.assertLessEqual(set(row['evidence']), known, row)
            for anchor in row['anchors']:
                self.assertRegex(anchor, r'^(p\d\d |journey )', row)
            self.assertIn(row['basis'], ('observed', 'inferred'), row)
            if row['basis'] == 'inferred':
                self.assertTrue(row['inferred_from'], row)

    def test_forms_are_features_by_purpose_with_where_and_the_basis(self):
        found = self.features()
        for feature in ('search', 'sign in', 'subscribe by email', 'filter the results'):
            self.assertIn(feature, found)
        self.assertEqual(found['search']['basis'], 'observed')
        self.assertEqual(found['search']['pages'], ['p01'])
        self.assertEqual(found['search']['templates'], ['/'])
        self.assertRegex(found['sign in']['anchors'][0], r'^p01 rendered\.html:\d+$')
        self.assertEqual(found['subscribe by email']['basis'], 'inferred')
        self.assert_cited(found.values())

    def test_controls_menus_dialogs_and_shortcuts_are_features(self):
        found = self.features()
        self.assertIn('add to the cart', found)
        self.assertTrue(any('×8' in signal for signal in found['add to the cart']['signals']))
        self.assertIn('open a menu (Account menu)', found)
        self.assertIn('open a dialog (Quick view)', found)
        self.assertIn('use the keyboard shortcut Control+K', found)
        self.assertIn('play video', found)

    def test_addresses_calls_and_graphql_operations_are_features_with_their_evidence(self):
        found = self.features()
        self.assertIn('keep a cart', found)
        self.assertIn('check out', found)
        self.assertEqual(found['load products']['signals'], ['GET /api/products'])
        self.assertTrue(found['load products']['evidence'])
        self.assertIn('run the ProductReviews GraphQL query', found)
        scroll = found['load more as you scroll']
        self.assertEqual(scroll['basis'], 'inferred')
        self.assertTrue(any(anchor.startswith('p01 https://shop.example/static/app.js:') for anchor in scroll['anchors']))

    def test_the_markdown_lists_the_features_and_no_field_value(self):
        self.features()
        page = self.markdown('features')
        for words in ('| search |', 'subscribe by email', 'observed', 'inferred from', 'p01 rendered.html:'):
            self.assertIn(words, page)

    def test_a_signed_in_run_quotes_no_page_text(self):
        run = self.drafted('shop', 'https://shop.example/', '--sign-in')
        notes = self.notes(run)
        self.assertTrue(notes['sign_in'])
        page = self.markdown('features')
        self.assertNotIn('Account menu', page)
        self.assertNotIn('Search products', page)
        self.assertIn('open a menu', page)


class ComponentsTest(Drafted):
    def components(self, template='/'):
        found = next(t for t in self.draft('components')['components']['templates'] if template in t['templates'])
        return {row['name']: row for row in found['components']}

    def test_regions_and_custom_elements_say_whether_the_server_sent_them(self):
        self.drafted('shop', 'https://shop.example/')
        found = self.components()
        self.assertEqual((found['product-grid']['kind'], found['product-grid']['server']), ('custom element', 'sent by the server'))
        self.assertEqual(found['recently-viewed']['server'], 'client only')
        self.assertEqual(found['header']['kind'], 'landmark')
        self.assertIn('p01 anatomy/p01/document.md', found['product-grid']['anchors'])
        self.assertTrue(found['product-grid']['evidence'])

    def test_a_repeated_card_is_one_component_with_its_count(self):
        self.drafted('shop', 'https://shop.example/')
        card = self.components()['article.card']
        self.assertEqual((card['kind'], card['count'], card['server']), ('repeated structure', 8, 'sent by the server'))
        self.assertIn('holds an image', card['markers'])
        self.assertEqual((card['parent'], card['basis']), ('product-grid', 'inferred'))

    def test_the_react_tree_gives_framework_components_without_keys(self):
        self.drafted('shop', 'https://shop.example/')
        found = self.components()
        self.assertEqual((found['ProductCard']['kind'], found['ProductCard']['count']), ('React component', 3))
        self.assertIn('Header', found)
        self.assertNotIn('es', found)
        self.assertRegex(found['ProductCard']['anchors'][0], r'^p01 react-tree\.txt:\d+$')

    def test_the_markdown_holds_a_small_mermaid_tree_per_template(self):
        self.drafted('shop', 'https://shop.example/')
        page = self.markdown('components')
        tree = page.split('```mermaid\n', 1)[1].split('```', 1)[0]
        self.assertTrue(tree.startswith('flowchart'))
        self.assertIn('product-grid', tree)
        self.assertLessEqual(len(re.findall(r'^\s+\w+\["', tree, re.M)), 30)

    def test_a_deferred_component_is_marked_with_its_trigger(self):
        self.fixture('bare')
        url = anatomy_tests.Anatomy.site(self, 'angular')
        run = self.start(url=url)
        for command in ('capture', 'analyze'):
            code, out, err = self.run_cmd(command)
            self.assertEqual(code, 0, out + err)
        self.run_folder, self.report = run, Path(self.notes(run)['report_dir'])
        self.assert_no_secret(*self.written())
        markers = ' '.join(m for t in self.draft('components')['components']['templates']
                           for row in t['components'] for m in row['markers'])
        self.assertIn('Angular hydration', markers)
        self.assertIn('deferred', markers)

    def test_a_capture_without_anatomy_or_a_react_tree_still_drafts(self):
        run = self.drafted('bare', 'https://thin.example/')
        har = run / 'capture/p01/first.har'
        har.write_text('{"log": {"entries": []}}')
        shutil.rmtree(run / 'anatomy')
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        page = self.markdown('components')
        self.assertIn('Not read', page)
        self.assertIn('no document anatomy for p01', page)


class EntitiesTest(Drafted):
    def entities(self):
        self.drafted('shop', 'https://shop.example/')
        return {e['name']: e for e in self.draft('entities')['entities']['entities']}

    def related(self, entity):
        return {(r['to'], r['kind'], r['basis']) for r in entity['relationships']}

    def test_api_responses_give_entities_with_field_types_and_nested_ones(self):
        found = self.entities()
        item = found['Item']
        self.assertEqual({k: item['fields'][k] for k in ('id', 'title', 'categoryId', 'tags', 'seller')},
                         {'id': 'number', 'title': 'string', 'categoryId': 'number', 'tags': 'string[]', 'seller': 'Seller'})
        self.assertIn(('Seller', 'has one', 'observed'), self.related(item))
        self.assertIn(('Category', 'refers to', 'inferred'), self.related(item))
        self.assertIn('API response', item['sources'])
        self.assertIn('GET /api/products', ' '.join(item['held']))
        self.assertNotIn('Total', found)
        self.assertEqual(found['Cart']['fields']['lines'], 'Line[]')

    def test_graphql_hydration_storage_and_json_ld_are_sources_too(self):
        found = self.entities()
        self.assertIn(('User', 'has one', 'observed'), self.related(found['Review']))
        self.assertEqual((found['Review']['basis'], found['Review']['fields']['rating']), ('observed', 'number'))
        self.assertIn('GraphQL', found['Review']['sources'])
        self.assertEqual(set(found['Product']['sources']), {'hydration payload', 'JSON-LD'})
        self.assertIn(('Offer', 'has one', 'observed'), self.related(found['Product']))
        self.assertIn(('Category', 'has one', 'observed'), self.related(found['Product']))
        self.assertIn('storage', found['Cart']['sources'])
        self.assertTrue(any('localStorage cart' in held for held in found['Cart']['held']))

    def test_every_entity_cites_evidence_or_an_anchor(self):
        found = self.entities()
        FeaturesTest.assert_cited(self, found.values())
        self.assertTrue(found['Item']['evidence'])

    def test_the_markdown_holds_a_table_and_an_er_diagram(self):
        self.entities()
        page = self.markdown('entities')
        diagram = page.split('```mermaid\n', 1)[1].split('```', 1)[0]
        self.assertTrue(diagram.startswith('erDiagram'))
        self.assertIn('Item ||--|| Seller : "has one"', diagram)
        self.assertIn('number id', diagram)
        self.assertIn('| Item |', page)


class FocusTest(Drafted):
    def test_focus_is_kept_in_the_run_notes_and_the_evidence(self):
        run = self.drafted('bare', 'https://thin.example/', '--focus', 'how the list stays fast')
        self.assertEqual(self.notes(run)['focus'], 'how the list stays fast')
        self.assertEqual(json.loads((run / 'evidence.json').read_text())['run']['focus'], 'how the list stays fast')

    def test_without_a_focus_the_run_records_none(self):
        run = self.drafted('bare', 'https://thin.example/')
        self.assertIsNone(json.loads((run / 'evidence.json').read_text())['run']['focus'])

    def test_start_help_says_what_focus_is_for(self):
        code, out, _ = self.run_cmd('start', '--help')
        self.assertEqual(code, 0)
        self.assertIn('--focus', out)
        self.assertIn('what the owner most wants to learn', ' '.join(out.split()))


if __name__ == '__main__':
    unittest.main()
