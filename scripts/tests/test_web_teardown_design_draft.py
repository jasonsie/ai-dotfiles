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
        self.assert_no_value()
        return run

    def written(self):
        files = [*(self.report / 'design').glob('*.md'), *(self.run_folder / 'design').glob('*.json'),
                 self.run_folder / 'evidence.json', self.report / 'evidence.md']
        return [path.read_text() for path in files if path.is_file()]

    def assert_no_value(self):
        """A query value that is no credential stays out of the draft (evidence keeps such values)."""
        for part in [*(self.report / 'design').glob('*.md'), *(self.run_folder / 'design').glob('*.json')]:
            self.assertNotIn('PLAINVALUE-', part.read_text(), part.name)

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

    def test_ids_that_differ_by_a_counter_are_one_component(self):
        body = page('<div id="live-announcer-31"></div><div id="live-announcer-32"></div><main><p>x</p></main>')
        (self.root / 'first.har').write_text(json.dumps({'log': {'entries': [request('https://count.example/', body)]}}))
        (self.root / 'rendered.html').write_text(body)
        self.env.update(STUB_HAR=str(self.root / 'first.har'), STUB_HTML=str(self.root / 'rendered.html'),
                        STUB_URL='https://count.example/')
        run = self.start(url='https://count.example/')
        for command in ('capture', 'analyze'):
            code, out, err = self.run_cmd(command)
            self.assertEqual(code, 0, out + err)
        self.run_folder, self.report = run, Path(self.notes(run)['report_dir'])
        self.assertEqual(self.components()['div#live-announcer-*']['count'], 2)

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


def page(body, head=''):
    return f'<!DOCTYPE html><html lang="en"><head><title>T</title>{head}</head><body>{body}</body></html>'


def json_ld(kind):
    return '<script type="application/ld+json">' + json.dumps({'@type': kind, 'name': 'SECRET-LD-NAME'}) + '</script>'


def request(url, text='', mime='text/html', kind='Document', method='GET'):
    return {'_resourceType': kind, 'startedDateTime': '2026-12-01T03:25:00.000Z', 'time': 5.0,
            'request': {'method': method, 'url': url, 'headers': []},
            'response': {'status': 200, 'headers': [{'name': 'content-type', 'value': mime}],
                         'content': {'mimeType': mime, 'size': len(text), 'text': text}}}


def call(url, body, method='GET'):
    return request(url, json.dumps(body), 'application/json', 'Fetch', method)


DOCS = page('<aside><nav>' + ''.join(f'<a href="/guide/part-{n}-of-it">Part</a>' for n in range(14)) + '</nav></aside>'
            '<main ng-server-context="ssg"><article><h1>Guide</h1><p>' + 'Read this. ' * 80 + '</p>'
            + '<pre><code>x</code></pre>' * 4 + '</article></main><button aria-label="Search docs">S</button>', json_ld('TechArticle'))
SITES = {  # a product type: (the rendered page, further requests, the page recorder's log)
    'content': (DOCS, [], {}),
    'feed': (page('<div class="grid masonry">' + ''.join(
        f'<div class="pin"><a href="/pin/{n}"><img src="https://img.example/{n}.jpg?w=236&q=70" srcset="a.jpg 1x"></a></div>'
        for n in range(12)) + '</div><script src="/app.js"></script>'),
        [request('https://feed.example/app.js', 'new IntersectionObserver(a)', 'application/javascript', 'Script'),
         call('https://feed.example/api/pins?cursor=PLAINVALUE-CURSOR&token=SECRET-FEED-TOKEN', {'items': [{'id': 1}], 'nextCursor': 'SECRET-NEXT'})], {}),
    'editor': (page('<div class="ProseMirror" contenteditable="true"><p>SECRET-DOC</p></div><canvas></canvas>'),
               [call('https://editor.example/api/docs/1', {'ok': True}, 'PATCH')],
               {'ws': [{'url': 'wss://editor.example/sync', 'sent': 3, 'received': 3,
                        'samples': {'sent': ['{"ops":[{"insert":"SECRET-OP"}],"version":3}'], 'received': []}}]}),
    'dashboard': (page('<a href="/dashboard">Board</a><div class="recharts-wrapper"></div><div role="grid"></div>'),
                  [call(f'https://dashboard.example/api/metric-{n}', {'value': 1}) for n in range(14)], {}),
    'chat': (page('<div role="log">' + '<div class="message"><span>a</span><b>b</b></div>' * 6
                  + '</div><textarea placeholder="Message the team"></textarea><a href="/channels/general">c</a>'), [],
             {'ws': [{'url': 'wss://chat.example/socket', 'sent': 1, 'received': 4, 'samples': {
                 'sent': ['{"channel":"SECRET-CHANNEL","text":"SECRET-TEXT","author":"SECRET-AUTHOR"}'], 'received': []}}]}),
    'media': (page('<div class="video-js"><video></video></div><a href="/watch?v=PLAINVALUE-VIDEO">w</a>', json_ld('VideoObject')),
              [request('https://media.example/live/index.m3u8?token=SECRET-STREAM', '#EXTM3U', 'application/vnd.apple.mpegurl', 'Media')], {}),
    'booking': (page('<div class="leaflet-container"></div><input type="date" name="checkin" value="SECRET-DATE">'
                     '<button>Reserve</button><a href="/stays?checkin=PLAINVALUE-IN&guests=PLAINVALUE-GUESTS">s</a>', json_ld('Hotel')), [], {}),
    'search': (page('<input type="search" value="SECRET-QUERY"><select><option>a</option></select><select><option>b</option></select>'
                    + '<ol>' + '<li class="result"><a href="/item/1">r</a><b>x</b></li>' * 12 + '</ol>'),
               [call('https://search.example/api/search?q=PLAINVALUE-TERM&page=1&token=SECRET-SEARCH-TOKEN', {'hits': [{'id': 1}], 'nbHits': 1})], {}),
}


class ProductTest(Drafted):
    def product(self):
        return self.draft('product')['product']

    def site(self, name, *start):
        body, requests, log = SITES[name]
        folder = self.root / name
        folder.mkdir(exist_ok=True)
        address = f'https://{name}.example/' + ('search?q=PLAINVALUE-ADDRESS' if name == 'search' else '')
        (folder / 'first.har').write_text(json.dumps({'log': {'entries': [request(address, body), *requests]}}))
        (folder / 'rendered.html').write_text(body)
        self.env.update(STUB_HAR=str(folder / 'first.har'), STUB_HTML=str(folder / 'rendered.html'), STUB_URL=address)
        self.env.pop('STUB_PAGE_LOG', None)
        if log:
            (folder / 'page-log.json').write_text(json.dumps(log))
            self.env['STUB_PAGE_LOG'] = str(folder / 'page-log.json')
        run = self.start(*start, url=address)
        for command in ('capture', 'analyze', 'end'):
            code, out, err = self.run_cmd(command)
            self.assertEqual(code, 0, out + err)
        self.run_folder, self.report = run, Path(self.notes(run)['report_dir'])
        self.assert_no_secret(*self.written())
        self.assert_no_value()
        return self.product()

    def test_each_product_type_ranks_first_on_its_own_markers(self):
        for name in SITES:
            with self.subTest(name):
                found = self.site(name)
                self.assertEqual(found['ranking'][0]['type'], name, [(r['type'], r['score']) for r in found['ranking']])
                self.assertEqual((found['guess'], found['basis']), (name, 'inferred'))

    def test_the_shop_is_commerce_with_each_marker_weighted_and_cited(self):
        self.drafted('shop', 'https://shop.example/')
        found = self.product()
        self.assertEqual(found['ranking'][0]['type'], 'commerce')
        self.assertEqual(sorted(r['type'] for r in found['ranking']), sorted(
            ['content', 'feed', 'editor', 'commerce', 'dashboard', 'chat', 'media', 'booking', 'search']))
        scores = [r['score'] for r in found['ranking']]
        self.assertEqual(scores, sorted(scores, reverse=True))
        top = found['ranking'][0]
        markers = {m['marker']: m for m in top['markers']}
        self.assertLessEqual({'product-jsonld', 'cart-route', 'add-to-cart', 'prices', 'shop-platform'}, set(markers))
        self.assertTrue(markers['shop-platform']['evidence'], 'a technology marker cites its evidence')
        self.assertEqual(top['score'], sum(m['weight'] for m in top['markers']))
        FeaturesTest.assert_cited(self, [m for r in found['ranking'] for m in r['markers']])

    def test_the_markdown_leads_with_the_focus_and_the_inferred_guess(self):
        self.drafted('shop', 'https://shop.example/', '--focus', 'how the cart works')
        lines = self.markdown('product').split('\n')
        self.assertEqual(lines[2], "Owner's focus: how the cart works")
        page_ = '\n'.join(lines)
        self.assertIn('**commerce** (inferred', page_)
        self.assertIn('| product-jsonld | 4 |', page_)
        self.assertEqual(self.product()['focus'], 'how the cart works')

    def test_a_thin_capture_says_so(self):
        self.drafted('bare', 'https://thin.example/')
        self.assertIsNone(self.product()['guess'])
        page_ = self.markdown('product')
        self.assertIn("Owner's focus: none given", page_)
        self.assertIn('thin', page_)


class InspectDesignTest(Drafted):
    def shown(self, *args):
        code, out, err = self.run_cmd('inspect', 'design', *args)
        self.assertEqual(code, 0, out + err)
        self.assert_no_secret(out)
        self.assertNotIn('PLAINVALUE-', out)
        self.assertLessEqual(len(out.splitlines()), 50, out)
        return out

    def test_the_overview_names_the_guess_the_focus_and_what_each_part_holds(self):
        self.drafted('shop', 'https://shop.example/', '--focus', 'how the cart works')
        out = self.shown()
        for words in ('product type: commerce (inferred', 'focus: how the cart works', 'features', 'components', 'entities',
                      'inspect design features'):
            self.assertIn(words, out)

    def test_each_part_is_read_short_with_its_citations(self):
        self.drafted('shop', 'https://shop.example/')
        self.assertRegex(self.shown('features'), r'F\d+ search \[observed\].*p01 rendered\.html:\d+')
        components = self.shown('components')
        self.assertIn('article.card ×8', components)
        self.assertIn('client only', components)
        self.assertRegex(self.shown('entities'), r'Item .*seller: Seller')
        self.assertRegex(self.shown('product'), r'1\. commerce \d+: .*product-jsonld 4')

    def test_a_kept_run_is_read_after_it_ended_and_a_run_not_analyzed_is_refused(self):
        run = self.drafted('shop', 'https://shop.example/')
        self.assertEqual(self.run_cmd('end')[0], 0)
        self.assertIn('commerce', self.shown('product', '--run', run.name))
        shutil.rmtree(run / 'design')
        code, out, err = self.run_cmd('inspect', 'design', '--run', run.name)
        self.assertEqual(code, 2)
        self.assertIn('web-teardown analyze', err)

    def test_many_templates_are_summed_up_with_the_shared_parts_once(self):
        kinds = [f'kind{letter}' for letter in 'abcdefghijkl']
        self.fixture('bare')
        run = self.start(*[word for kind in kinds for word in ('--page', f'https://shop.example/{kind}')],
                         url=f'https://shop.example/{kinds[0]}')
        for command in ('capture', 'analyze'):
            code, out, err = self.run_cmd(command)
            self.assertEqual(code, 0, out + err)
        for number, kind in enumerate(kinds, 1):
            (run / f'capture/p{number:02}/rendered.html').write_text(page(f'<header>h</header><main><{kind}-view>x</{kind}-view></main>'))
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        shown = self.shown('components')
        self.assertRegex(shown, r'on most templates: .*header')
        self.assertEqual(shown.count('header'), 1, shown)
        self.assertRegex(shown, r'/kindc \(p03 anatomy/p03/document\.md\): .*kindc-view')

    def test_help_says_how_to_read_it(self):
        code, out, _ = self.run_cmd('inspect', 'design', '--help')
        self.assertEqual(code, 0)
        for words in ('features', 'components', 'entities', 'product', '--run'):
            self.assertIn(words, out)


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
