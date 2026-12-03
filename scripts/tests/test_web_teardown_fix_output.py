"""web-teardown: wrong or leaking output the validation runs found (ticket #190), tested through the
command as the rest are.

Recordings are built here, entry by entry, so each expected value stands beside what produces it.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_fix_output.py' -v
"""
import json
from pathlib import Path
import re
import unittest
from urllib.parse import quote

from test_web_teardown import FIXTURES
from test_web_teardown_gaps import Gaps, entry, har

FIXED = FIXTURES / 'fix-output'
SITE = 'https://fix.example'


def page(body, title='T'):
    return f'<!DOCTYPE html><html lang="en"><head><title>{title}</title></head><body>{body}</body></html>'


class FixOutput(Gaps):
    def ends_on(self, final):
        """The captured page ended on this address: what `get url` said once it had loaded."""
        path = self.run_folder / 'capture/pages.json'
        pages = json.loads(path.read_text())
        pages[0]['final_url'] = final
        path.write_text(json.dumps(pages))

    def analyzed(self):
        """The evidence by question; no planted secret in anything the command wrote or printed."""
        self.output = self.command('analyze')
        self.report = Path(self.notes(self.run_folder)['report_dir'])
        self.assert_no_secret(self.output, *self.written())
        self.data = json.loads((self.run_folder / 'evidence.json').read_text())
        return self.data['questions']

    def written(self):
        found = [self.run_folder / 'evidence.json', *self.report.rglob('*'),
                 *(self.run_folder / 'anatomy').rglob('*.json'), *(self.run_folder / 'design').glob('*.json')]
        return [path.read_text() for path in found if path.is_file()]

    def assert_no_secret(self, *texts):
        for text in texts:
            at = text.find('SECRET-')
            if at >= 0:
                self.fail(f'a secret shows: …{text[max(at - 200, 0):at + 40]}…')

    def markers(self):
        product = json.loads((self.run_folder / 'design/product.json').read_text())['product']
        return {marker['marker'] for kind in product['ranking'] for marker in kind['markers']}

    def visit(self, body, path='/', headers=(), requests=()):
        """Capture and analyze one page with this body, then say which product markers it showed."""
        html = page(body)
        self.captured(har(entry(SITE + path, 'Document', html, headers=headers), *requests), html, url=SITE + path)
        self.analyzed()
        return self.markers()

    def items(self, question, kind, name=None):
        return [item for item in self.data['questions'].get(question, [])
                if item['kind'] == kind and (name is None or item['name'] == name)]

    def one(self, question, kind, name=None):
        found = self.items(question, kind, name)
        self.assertEqual(len(found), 1, found)
        return found[0]


STUB = '<!DOCTYPE html><meta http-equiv="refresh" content="0;url=/overview">'
OVERVIEW = page('<main><h1>Overview</h1><p>' + 'The overview says plenty. ' * 40 + '</p></main>', 'Overview')


class RedirectStubTest(FixOutput):
    """A page that loads a stub and then the real document is measured by the real one."""

    def setUp(self):
        super().setUp()
        self.captured(har(entry(f'{SITE}/docs', 'Document', STUB, wire=479),
                          entry(f'{SITE}/overview', 'Document', OVERVIEW, at=100)),
                      OVERVIEW, url=f'{SITE}/docs')
        self.ends_on(f'{SITE}/overview')

    def test_the_server_is_compared_with_the_rendered_page_from_the_document_that_made_it(self):
        self.analyzed()
        self.assertEqual(self.one('rendering', 'text')['flags']['ratio'], 1.0)
        self.assertEqual(self.items('rendering', 'marker', 'empty-shell'), [])
        self.assertEqual(self.one('seo', 'content')['flags']['ratio'], 1.0)
        title = self.one('seo', 'tag', 'title')
        self.assertEqual((title['value'], title['flags']['js_off']), ('Overview', 'same'))
        self.assertEqual(json.loads((self.run_folder / 'anatomy/p01/diff.json').read_text())['regions'], [])

    def test_the_final_address_is_flagged_where_a_report_can_cite_it(self):
        self.analyzed()
        found = self.one('routing', 'final-address')
        self.assertEqual((found['page'], found['name']), ('p01', '/docs'))
        self.assertIn('/overview', found['value'])
        self.assertIn('200, 479 B', found['value'])
        self.assertEqual(self.data['run']['pages'][0]['redirected'], True)
        self.assertIn('p01 asked https://fix.example/docs, ended on https://fix.example/overview',
                      (self.report / 'evidence.md').read_text())

    def test_the_timeline_and_why_show_each_documents_status(self):
        self.analyzed()
        self.assertRegex(self.artifact('timeline.md'), r'\| 1 \| 0 \| 10 \| 200 \| document \|')
        self.assertRegex(self.command('inspect', 'timeline', 'p01'), r'0 ms  document 200  .*/docs')
        self.assertRegex(self.command('inspect', 'why', '/docs'), r'/docs  document, at 0 ms, status 200')


ASKED = page('<main><h1>A pin</h1><p>' + 'Server text of the pin. ' * 40 + '</p></main>', 'A pin')
IDEAS = page('<main><h1>Ideas</h1><p>' + 'Quite other words. ' * 90 + '</p></main>', 'Ideas')


class ClientMoveTest(FixOutput):
    """A page whose scripts changed the address: one template rule, a flag, and no comparison of two views."""

    def setUp(self):
        super().setUp()
        self.captured(har(entry(f'{SITE}/pin/536891047215882350/', 'Document', ASKED)), IDEAS,
                      url=f'{SITE}/pin/536891047215882350/',
                      files={'page-log.json': {'nav': [{'type': 'replaceState', 'url': '/ideas/', 'at': 5}]}})
        self.ends_on(f'{SITE}/ideas/')

    def test_the_run_block_files_the_page_under_the_template_of_the_address_asked_for(self):
        self.analyzed()
        self.assertEqual(self.data['run']['templates'], [{'template': '/pin/*', 'pages': ['p01']}])
        self.assertEqual(self.data['run']['pages'][0]['redirected'], True)
        found = self.one('routing', 'final-address')
        self.assertIn('/ideas/', found['value'])
        self.assertIn('without loading a new document', found['value'])
        self.assertIn('replaceState', found['value'])

    def test_the_servers_document_is_not_compared_with_another_view(self):
        self.analyzed()
        text = self.one('rendering', 'text')
        self.assertEqual(text['flags']['compared'], False)
        self.assertNotIn('ratio', text['flags'])
        self.assertIn('not judged', self.one('rendering', 'hint')['value'])
        self.assertNotIn('ratio', self.one('seo', 'content')['flags'])
        title = self.one('seo', 'tag', 'title')
        self.assertEqual(title['value'], 'A pin', 'what a crawler reads at the address asked for')
        self.assertNotIn('js_off', title['flags'])
        self.assertIn('Not compared', self.artifact('diff.md'))
        self.assertIn('not compared', self.command('inspect', 'diff', 'p01'))
        components = json.loads((self.run_folder / 'design/components.json').read_text())['components']
        self.assertEqual({row['server'] for row in components['templates'][0]['components']}, {'unknown'})

    def test_inspect_says_both_addresses(self):
        self.analyzed()
        self.assertIn('asked for https://fix.example/pin/536891047215882350/',
                      self.command('inspect', 'timeline', 'p01'))


class SameViewTest(FixOutput):
    def test_a_query_added_by_scripts_keeps_the_comparison(self):
        self.captured(har(entry(f'{SITE}/find', 'Document', OVERVIEW)), OVERVIEW, url=f'{SITE}/find')
        self.ends_on(f'{SITE}/find?q=react')
        self.analyzed()
        self.assertEqual(self.one('rendering', 'text')['flags']['ratio'], 1.0)
        self.assertIn('q=react', self.one('routing', 'final-address')['value'])

    def test_a_page_that_stayed_is_not_flagged(self):
        self.captured(har(entry(f'{SITE}/', 'Document', OVERVIEW)), OVERVIEW, url=SITE)
        self.ends_on(f'{SITE}/#top')
        self.analyzed()
        self.assertEqual(self.items('routing', 'final-address'), [])
        self.assertNotIn('redirected', self.data['run']['pages'][0])


class NamedRobotsGroupsTest(FixOutput):
    """The indexability hint reads each search engine's own robots.txt group, not `*` alone."""

    def hint(self, path):
        answers = self.root / 'discovery.json'
        answers.write_text(json.dumps({f'{SITE}/robots.txt': {
            'status': 200, 'type': 'text/plain', 'text': (FIXED / 'robots-named-groups.txt').read_text()}}))
        self.env['STUB_FETCH'] = str(answers)
        html = page('<main>words</main>')
        self.captured(har(entry(SITE + path, 'Document', html)), html, url=SITE + path)
        self.analyzed()
        return self.one('seo', 'hint', 'indexability')

    def test_a_path_only_the_star_group_disallows_is_indexable_for_the_engines_with_their_own_group(self):
        found = self.hint('/ideas/')
        self.assertEqual(found['value'], 'indexable for Googlebot and Bingbot; robots.txt disallows it for crawlers '
                         'without a group of their own (*)')
        self.assertEqual(found['flags'], {'robots_txt': 'blocked for some', 'crawlers': [
            '*: disallowed', 'Googlebot: allowed by its own group', 'Bingbot: allowed by its own group']})

    def test_each_engine_gets_its_own_answer(self):
        found = self.hint('/pin/1/')
        self.assertEqual(found['value'], 'indexable for Googlebot; robots.txt disallows it for Bingbot and crawlers '
                         'without a group of their own (*)')

    def test_a_path_every_checked_group_disallows_is_not_indexable_though_another_group_may_allow_it(self):
        found = self.hint('/private/x')
        self.assertEqual(found['value'], 'not indexable: robots.txt disallows it for Googlebot, Bingbot and crawlers '
                         'without a group of their own (*)')
        self.assertEqual(found['flags']['robots_txt'], 'blocked')


class PaginationTest(FixOutput):
    """A cursor is a cursor under the names sites give it, wherever the call carries it."""

    CALLS = {  # path: (query, response body)
        'resource': ('data=' + quote(json.dumps({'options': {'bookmarks': ['SECRET-MARK-IN']}, 'context': {}})),
                     {'resource_response': {'data': []}}),
        'answered': ('q=1', {'resource_response': {'bookmark': 'SECRET-MARK-OUT', 'data': []}}),
        'next-snake': ('q=1', {'meta': {'next_cursor': 'SECRET-NEXT'}}),
        'next-camel': ('q=1', {'data': {'nextCursor': None}}),
        'relay': ('q=1', {'data': {'feed': {'pageInfo': {'endCursor': 'SECRET-END', 'hasNextPage': True}}}}),
        'continuation': ('q=1', {'contents': [{'continuation': 'SECRET-MORE'}]}),
    }
    NOT_PAGED = {
        'saved': ('q=1', {'data': {'bookmark': True, 'bookmarks': 3}}),
        'info': ('q=1', {'pageInfo': {'title': 'About'}}),
        'echoed': ('q=1', {'resource': {'name': 'ActivateExperiment', 'options': {'bookmarks': ['SECRET-ECHO']}},
                           'resource_response': {'data': []}}),
        'filtered': ('data=' + quote(json.dumps({'options': {'page_title': 'x'}})), {'items': []}),
    }

    def test_a_cursor_is_found_by_name_in_nested_answers_and_json_parameters(self):
        calls = [entry(f'{SITE}/api/{name}?{query}', 'Fetch', json.dumps(body))
                 for name, (query, body) in {**self.CALLS, **self.NOT_PAGED}.items()]
        graph = entry(f'{SITE}/graphql', 'Fetch', json.dumps({'data': {'feed': {'pageInfo': {'hasNextPage': False}}}}),
                      method='POST')
        graph['request']['postData'] = {'text': json.dumps({'query': 'query Feed { feed { pageInfo { hasNextPage } } }'})}
        self.captured(har(entry(f'{SITE}/', 'Document', page('x')), *calls, graph), page('x'), url=f'{SITE}/')
        self.analyzed()
        found = {item['name']: item['flags'].get('pagination') for item in self.items('api', 'endpoint')}
        self.assertEqual(found, {**{f'GET /api/{name}': 'cursor' for name in self.CALLS},
                                 **{f'GET /api/{name}': None for name in self.NOT_PAGED}})
        self.assertEqual(self.one('api', 'graphql-operation', 'Feed')['flags']['pagination'], 'cursor')
        self.assertEqual(self.one('api', 'convention', 'pagination')['value'], 'cursor')
        self.assertIn('paged-calls', self.markers())


class PaintTimesTest(FixOutput):
    """Two loads give two paint times: each says which it came from, and a gap between them is flagged."""

    def measured(self, reloaded, first):
        self.captured(har(entry(f'{SITE}/', 'Document', page('words'))), page('words'), url=f'{SITE}/', files={
            'vitals.json': {'fcp': reloaded, 'lcp': {'startTime': reloaded}, 'ttfb': 49.58, 'cls': {'score': 0.0}},
            'trace-summary.json': {'document': None, 'requests': [], 'evaluations': [], 'long_tasks': [],
                                   'paint': {'first_contentful_paint': first, 'largest_contentful_paint': first}}})
        self.analyzed()
        return self.one('rendering', 'vitals')

    def test_loads_that_disagree_are_named_and_flagged(self):
        found = self.measured(111.34, 470.3)
        self.assertEqual(found['source']['load'], 'reload')
        self.assertTrue(found['value'].startswith('reload after the first load: fcp_ms 111.34'), found['value'])
        self.assertIn('first load (trace): fcp 470.3 ms, lcp 470.3 ms', found['value'])
        flags = found['flags']
        self.assertEqual((flags['fcp_ms'], flags['first_load_fcp_ms'], flags['first_load_lcp_ms']), (111.34, 470.3, 470.3))
        self.assertEqual(flags['loads'], 'disagree')
        self.assertIn('the loads disagree', found['value'])
        self.assertIn('First load (trace) milestones: ', self.artifact('timeline.md'))
        self.assertIn('first load (trace) milestones: ', self.command('inspect', 'timeline', 'p01'))

    def test_loads_that_are_close_agree(self):
        found = self.measured(200.0, 230.0)
        self.assertEqual(found['flags']['loads'], 'agree')
        self.assertNotIn('disagree', found['value'])


class RunBeforeViewTest(FixOutput):
    def shown(self, *args):
        return re.sub(r'\b[0-9a-f]{8}\b', 'nonce', self.command('inspect', *args))  # each quoting marks its own fence

    def test_the_run_may_be_named_before_the_view_or_after_it(self):
        self.captured(har(entry(f'{SITE}/', 'Document', page('x')), entry(f'{SITE}/a.css', 'Stylesheet', ':root{--ink:red}')),
                      page('x'), url=f'{SITE}/')
        self.analyzed()
        name = self.run_folder.name
        views = (('timeline', 'p01'), ('design',), ('why', '/a.css'), ('code', 'a.css', '--find', '--ink'))
        for view in views:
            with self.subTest(view=view[0]):
                after = self.shown(*view, '--run', name)
                self.assertEqual(self.shown('--run', name, *view), after)
                self.assertEqual(self.shown(f'--run={name}', *view), after)
        code, out, err = self.run_cmd('inspect', '--run', 'no.such.run', 'timeline', 'p01')
        self.assertNotEqual(code, 0, out)
        self.assertIn('no.such.run', out + err)


class MarkedStack(FixOutput):
    """Fingerprints for a payment provider, and for two names that hold an editor library's letters."""

    TECHNOLOGIES = {
        'Acme Pay': {'cats': [41], 'headers': {'Content-Security-Policy': r'pay\.acme\.example'},
                     'xhr': r'pay\.acme\.example'},
        'Acme Translate': {'cats': [5], 'html': 'acme-translate'},
        'Slate': {'cats': [5], 'html': 'slate-lib'},
    }

    def upstream(self):
        found = super().upstream()
        for letters in found.rglob('_.json'):
            letters.write_text(json.dumps({**json.loads(letters.read_text()), **self.TECHNOLOGIES}))
        for categories in found.rglob('categories.json'):
            categories.write_text(json.dumps({**json.loads(categories.read_text()),
                                              '41': {'name': 'Payment processors', 'priority': 8}}))
        return found


class PaymentMarkerTest(MarkedStack):
    CSP = [('Content-Security-Policy', 'script-src https://pay.acme.example')]

    def test_a_host_the_security_policy_only_allows_is_no_payment_provider_in_use(self):
        self.assertNotIn('payment-sdk', self.visit('words', headers=self.CSP))
        found = self.one('stack-and-hosting', 'technology', 'Acme Pay')
        self.assertEqual(found['flags']['allowed-only'], True)

    def test_a_provider_the_page_called_is_one(self):
        called = entry('https://pay.acme.example/v1', 'Fetch', '{}')
        self.assertIn('payment-sdk', self.visit('words', headers=self.CSP, requests=[called]))
        self.assertNotIn('allowed-only', self.one('stack-and-hosting', 'technology', 'Acme Pay')['flags'])


class EditorMarkerTest(MarkedStack):
    def test_translate_is_not_slate(self):
        self.assertNotIn('editor-library', self.visit('<div class="acme-translate">words</div>'))

    def test_slate_is(self):
        self.assertIn('editor-library', self.visit('<div class="slate-lib">words</div>'))


def selects(*names):
    return ''.join(f'<select name="{name}"><option>a</option></select>' for name in names)


class FacetMarkerTest(FixOutput):
    def test_two_selects_on_an_ordinary_page_are_no_facets(self):
        self.assertNotIn('facets', self.visit(selects('size', 'colour'), '/about'))

    def test_choosers_of_language_and_theme_are_no_facets_even_beside_results(self):
        self.assertNotIn('facets', self.visit(selects('language', 'theme'), '/search?q=a'))

    def test_two_selects_on_a_results_page_are(self):
        self.assertIn('facets', self.visit(selects('size', 'colour'), '/search?q=a'))

    def test_two_selects_among_filters_are(self):
        self.assertIn('facets', self.visit(f'<div class="SearchFilters">{selects("size", "colour")}</div>', '/shoes'))


class CartMarkerTest(FixOutput):
    def test_other_uses_of_buy_and_check_out_are_no_cart(self):
        buttons = ('Buy me a coffee', 'Check out date', 'Check-out date', 'Check out our blog', 'Why people buy')
        self.assertNotIn('add-to-cart', self.visit(''.join(f'<button>{words}</button>' for words in buttons)))

    def test_add_to_cart_is_read_in_other_languages(self):
        buttons = ('In den Warenkorb', 'Ajouter au panier', 'Añadir al carrito', 'Aggiungi al carrello',
                   'Adicionar ao carrinho', 'カートに入れる', '加入购物车', '장바구니 담기', 'В корзину')
        self.visit(''.join(f'<button>{words}</button>' for words in buttons))
        rows = json.loads((self.run_folder / 'design/features.json').read_text())['features']
        signals = next(row['signals'] for row in rows if row['feature'] == 'add to the cart')
        self.assertEqual(signals[-1], f'{len(buttons) - len(signals) + 1} more', 'every button was read as one')

    def test_add_to_cart_is_read_from_markup_when_the_button_says_nothing_known(self):
        self.assertIn('add-to-cart', self.visit('<form action="/cart/add" method="post"><button>+</button></form>'))

    def test_an_icon_button_named_by_its_test_id_adds_to_the_cart(self):
        self.assertIn('add-to-cart', self.visit('<button data-testid="add-to-cart"><svg></svg></button>'))

    def test_checkout_and_buy_buttons_still_count(self):
        self.assertIn('add-to-cart', self.visit('<button>Proceed to checkout</button><button>Buy now</button>'))


class DatePickerMarkerTest(FixOutput):
    def test_checking_is_not_check_in(self):
        self.assertNotIn('date-picker', self.visit('<input aria-label="Checking account" name="checking">'
                                                   '<div class="spell-checking">words</div>'))

    def test_a_check_in_date_field_is(self):
        self.assertIn('date-picker', self.visit('<input name="checkInDate">'))


class AssetHostTest(FixOutput):
    def test_hosts_the_sites_icons_and_share_images_come_from_are_its_own(self):
        head = ('<link rel="apple-touch-icon" href="https://s.fiximg.example/icon.png">'
                '<meta property="og:image" content="https://img.fixcdn.example/share.jpg">')
        calls = [entry('https://s.fiximg.example/main.js'), entry('https://i.fiximg.example/1.jpg', 'Image'),
                 entry('https://img.fixcdn.example/2.jpg', 'Image'), entry('https://other.example/t.js')]
        self.visit(head, requests=calls)
        self.assertEqual({item['name'] for item in self.items('stack-and-hosting', 'asset-host')},
                         {'s.fiximg.example', 'i.fiximg.example', 'img.fixcdn.example'})
        self.assertEqual({item['name'] for item in self.items('stack-and-hosting', 'third-party')}, {'other.example'})


class RedactionTest(FixOutput):
    """Cloudflare's challenge parameters and any `tk` name are credentials wherever an address shows."""

    CHALLENGE = ('q=react&__cf_chl_rt_tk=SECRET-CF-RT&__cf_chl_tk=SECRET-CF-PLAIN&__cf_chl_f_tk=SECRET-CF-F'
                 '&__cf_chl_captcha_tk__=SECRET-CF-CAPTCHA&tk=SECRET-TK&session_tk=SECRET-SESSION-TK')

    def test_a_challenge_token_keeps_its_name_and_loses_its_value_in_every_address(self):
        address = f'{SITE}/search?q=react'
        challenged = f'{SITE}/search?{self.CHALLENGE}'
        html = page(f'<a href="/search?{self.CHALLENGE}">again</a><form action="/search?{self.CHALLENGE}">'
                    '<input name="q" type="search"></form>')
        self.captured(har(entry(address, 'Document', html),
                          entry(f'{SITE}/api/items?{self.CHALLENGE}', 'Fetch', '{"items": []}'),
                          entry(f'{SITE}/app.js', text=f'fetch("/api/find?tk=SECRET-CODE-TK");a={{path:"/r?tk=SECRET-ROUTE-TK"}}')),
                      html, url=address,
                      files={'page-log.json': {'nav': [{'type': 'replaceState', 'url': f'/search?{self.CHALLENGE}', 'at': 5}]}})
        self.analyzed()
        examples = [example for item in self.items('routing', 'address-kind') for example in item['flags']['examples']]
        self.assertTrue(any('__cf_chl_rt_tk=<redacted>' in example and 'q=react' in example for example in examples), examples)
        for view in (('timeline', 'p01'), ('anatomy', 'p01'), ('why', '/api/items'), ('design', 'features')):
            self.assert_no_secret(self.command('inspect', *view))
        self.assert_no_secret(self.command('inspect', 'code', 'app.js', '--find', 'fetch'))

    def test_a_word_that_only_holds_the_letters_is_not_a_credential(self):
        address = f'{SITE}/?stock=in&atk=7&tkt=2'
        self.captured(har(entry(address, 'Document', page('x'))), page(f'<a href="{address}">x</a>'), url=address)
        self.analyzed()
        examples = [example for item in self.items('routing', 'address-kind') for example in item['flags']['examples']]
        self.assertIn('/?stock=in&atk=7&tkt=2', examples)


if __name__ == '__main__':
    unittest.main()
