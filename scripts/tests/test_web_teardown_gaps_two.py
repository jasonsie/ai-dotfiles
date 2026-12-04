"""web-teardown: the gaps the second walkthroughs found (ticket #183), tested through the command.

Recordings are built here or sit under fixtures/web-teardown/gaps-two/, so each expected value is
written beside what produces it.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_gaps_two.py' -v
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import unittest

from test_web_teardown import FIXTURES, TOOLS
from test_web_teardown_gaps import SHOP, Gaps, entry, har

SECRETS = ('SECRET-TWO-QUERY', 'SECRET-TWO-BODY', 'SECRET-TWO-BEARER', 'SECRET-TWO-KEY', 'SECRET-TWO-COOKIE')
GAPS_TWO = FIXTURES / 'gaps-two'
PAGE = '<!DOCTYPE html><html><head></head><body>x</body></html>'


def asked(url, kind='Fetch', headers=(), **more):
    """A HAR entry whose request carries these headers."""
    found = entry(url, kind, **more)
    found['request']['headers'] = [{'name': name, 'value': value} for name, value in headers]
    return found


class GapsTwo(Gaps):
    def analyzed(self):
        evidence = super().analyzed()
        self.assert_no_secret(self.output)
        for path in (self.run_folder / 'evidence.json', *self.report.rglob('*'), *(self.run_folder / 'anatomy').rglob('*')):
            if path.is_file():
                self.assert_no_secret(path.read_text())
        return evidence

    def assert_no_secret(self, text):
        for secret in SECRETS:
            self.assertNotIn(secret, text)

    def items(self, question, kind):
        return {item['name']: item for item in self.evidence.get(question, []) if item['kind'] == kind}

    def load(self, *entries, html=PAGE, **options):
        self.captured(har(entry(SHOP + '/', 'Document', html), *entries), html=html, **options)
        self.evidence = self.analyzed()


class CorsTest(GapsTwo):
    def cors(self, origin, credentials):
        headers = [('access-control-allow-origin', origin), ('access-control-allow-credentials', credentials)]
        self.load(entry('https://tags.vendor.test/tag.js', headers=headers))
        return self.items('security-headers', 'cors')['tags.vendor.test']

    def test_a_wildcard_origin_with_credentials_is_reported_as_browsers_treat_it(self):
        found = self.cors('*', 'true')
        self.assertEqual(found['value'], '*')
        self.assertFalse(found['flags']['credentials'])
        self.assertIn('browsers refuse a credentialed request', found['flags']['credentials-header'])

    def test_a_credentials_header_browsers_do_not_read_allows_nothing(self):
        found = self.cors(SHOP, 'True')
        self.assertFalse(found['flags']['credentials'])
        self.assertIn('only the exact value true', found['flags']['credentials-header'])

    def test_one_origin_with_credentials_allows_them(self):
        found = self.cors(SHOP, 'true')
        self.assertTrue(found['flags']['credentials'])
        self.assertNotIn('credentials-header', found['flags'])


class DashedFindTest(GapsTwo):
    SCRIPT = 'const theme = "--mat-sys-primary";'

    def test_find_takes_a_text_that_starts_with_a_dash(self):
        self.load(entry(SHOP + '/main.js', text=self.SCRIPT))
        for given in (('--find', '--mat-sys'), ('--find=--mat-sys',), ('--find', '-sys-primary', '--context', '1')):
            self.assertIn('--mat-sys-primary', self.command('inspect', 'code', 'main.js', *given), given)

    def test_the_help_says_so(self):
        self.assertIn('may start with a dash', ' '.join(self.command('inspect', 'code', '--help').split()))

    def test_a_find_left_empty_before_another_option_is_still_refused(self):
        self.load(entry(SHOP + '/main.js', text=self.SCRIPT))
        code, _, err = self.run_cmd('inspect', 'code', 'main.js', '--find', '--context', '1')
        self.assertEqual(code, 2)
        self.assertIn('--find', err)


class DiscoveryAnswerTest(GapsTwo):
    SHELL = '<!DOCTYPE html><html><head><title>app</title></head><body><app-root></app-root></body></html>'

    def discovery(self, robots, sitemap):
        answers = self.root / 'fetch.json'
        answers.write_text(json.dumps({SHOP + '/robots.txt': robots, SHOP + '/sitemap.xml': sitemap}))
        self.env['STUB_FETCH'] = str(answers)
        self.load()
        return self.items('seo', 'discovery')

    def answer(self, text, kind, status=200):
        return {'status': status, 'type': kind, 'text': text}

    def test_an_app_shell_in_place_of_the_files_is_said_to_be_neither(self):
        shell = self.answer(self.SHELL, 'text/html; charset=utf-8')
        found = self.discovery(shell, shell)
        self.assertEqual(found['robots.txt']['value'], 'not a robots file: the answer is HTML')
        self.assertEqual(found['sitemap.xml']['value'], 'not a sitemap: the answer is HTML')
        flags = found['robots.txt']['flags']
        self.assertEqual((flags['status'], flags['type'], flags['bytes']), (200, 'text/html; charset=utf-8', len(self.SHELL)))
        self.assertNotIn('agents', flags)
        self.assertEqual(self.items('seo', 'hint')['indexability']['flags']['robots_txt'], 'unknown')

    def test_real_files_carry_the_type_and_size_of_the_answer(self):
        robots = 'User-agent: *\nDisallow: /private/\n'
        sitemap = '<?xml version="1.0"?><urlset><url><loc>https://shop.example/a</loc></url></urlset>'
        found = self.discovery(self.answer(robots, 'text/html'), self.answer(sitemap, 'application/xml'))
        self.assertIn('1 user-agent group', found['robots.txt']['value'], 'a robots file under a wrong type is read')
        self.assertEqual(found['robots.txt']['flags']['type'], 'text/html')
        self.assertEqual((found['sitemap.xml']['flags']['type'], found['sitemap.xml']['flags']['bytes']),
                         ('application/xml', len(sitemap)))

    def test_a_missing_file_is_missing_whatever_its_error_page_is(self):
        gone = self.answer(self.SHELL, 'text/html', status=404)
        found = self.discovery(gone, gone)['robots.txt']
        self.assertFalse(found['present'])
        self.assertIsNone(found['value'])
        self.assertEqual((found['flags']['status'], found['flags']['type']), (404, 'text/html'))


class LocalizeUseTest(GapsTwo):
    """`$localize` in the code is Angular's own fallback or a docs list as often as a translation."""

    def library(self, text):
        self.load(entry(SHOP + '/main.js', text=text))
        return self.items('internationalization', 'library').get('Angular i18n')

    def test_the_frameworks_fallback_and_an_api_list_are_not_use(self):
        self.assertIsNone(self.library('function $0(){return typeof $localize<`u`&&$localize.locale||Ed}\n'
                                       'const api=[{name:`$localize`,type:`constant`},{name:`loadTranslations`}];'))

    def test_a_tagged_template_with_a_message_id_is_use_at_its_script_and_line(self):
        found = self.library('const a=1;\nconst t=$localize`:greeting|shown on home@@home.hello:Hello`;')
        self.assertEqual((found['flags']['script'], found['flags']['line']), ('/main.js', 2))
        self.assertEqual(found['source']['line'], 2)

    def test_loading_translations_is_use(self):
        self.assertEqual(self.library('\n\nloadTranslations({});')['flags']['line'], 3)


class IsolationTest(GapsTwo):
    def isolation(self, value, headers=()):
        known = self.root / 'globals.json'
        known.write_text(json.dumps({'crossOriginIsolated': value}))
        self.env['STUB_GLOBALS'] = str(known)
        self.captured(har(entry(SHOP + '/', 'Document', PAGE, headers=headers)))
        self.evidence = self.analyzed()
        return self.items('security-headers', 'isolation')['window.crossOriginIsolated']

    def test_an_isolated_page_is_reported_beside_the_headers_that_isolate_it(self):
        found = self.isolation('true', headers=[('cross-origin-opener-policy', 'same-origin'),
                                                ('cross-origin-embedder-policy', 'credentialless')])
        self.assertEqual(found['value'], 'true: the page is cross-origin isolated')
        self.assertEqual(found['flags'], {'opener-policy': 'same-origin', 'embedder-policy': 'credentialless'})

    def test_a_page_that_is_not_isolated_says_so(self):
        self.assertEqual(self.isolation('false')['value'], 'false: the page is not cross-origin isolated')


class SubresourceIntegrityTest(GapsTwo):
    SERVER = ('<!DOCTYPE html><html><head>'
              '<link rel="stylesheet" href="https://fonts.vendor.test/a.css">'
              '<script src="https://cdn.vendor.test/lib.js" integrity="sha384-abc" crossorigin="anonymous"></script>'
              '<script src="/own.js"></script></head><body></body></html>')
    RENDERED = SERVER.replace('</body>', '<script src="https://tags.vendor.test/tag.js?token=SECRET-TWO-QUERY"></script></body>')

    def sri(self):
        self.captured(har(
            entry(SHOP + '/', 'Document', self.SERVER),
            entry('https://fonts.vendor.test/a.css', 'Stylesheet', '@import "b.css";'),
            entry('https://cdn.vendor.test/lib.js'), entry(SHOP + '/own.js'),
            entry('https://tags.vendor.test/tag.js?token=SECRET-TWO-QUERY'),
            entry('https://fonts.vendor.test/b.css', 'Stylesheet')), html=self.RENDERED)
        self.evidence = self.analyzed()
        return self.items('security-headers', 'sri')

    def test_each_third_party_script_and_stylesheet_says_its_integrity_and_who_added_it(self):
        found = self.sri()
        self.assertEqual({name: (item['value'], item['flags']['integrity'], item['flags']['injected by script'])
                          for name, item in found.items()}, {
            'https://cdn.vendor.test/lib.js':
                ("script with integrity, in the server's HTML", True, False),
            'https://fonts.vendor.test/a.css':
                ("stylesheet without integrity, in the server's HTML", False, False),
            'https://tags.vendor.test/tag.js?token=<redacted>':
                ('script without integrity, injected by a script (only the rendered page has its element)', False, True),
            'https://fonts.vendor.test/b.css':
                ('stylesheet without integrity, no element names it (an import, or an element removed since)', False, None),
        })

    def test_the_sites_own_files_are_not_listed(self):
        self.assertNotIn(SHOP + '/own.js', self.sri())


class StylesheetCodeTest(GapsTwo):
    def test_inspect_code_reads_a_captured_stylesheet(self):
        sheet = ':root{--mat-sys-primary:#005cbb}\n.title{font-size:1.5rem;background:url(/bg.png?token=SECRET-TWO-QUERY)}'
        self.load(entry(SHOP + '/styles-AB12CD34.css', 'Stylesheet', sheet))
        out = self.command('inspect', 'code', 'styles-AB12CD34.css', '--find', 'font-size')
        self.assertIn('code of https://shop.example/styles-AB12CD34.css', out)
        self.assertIn('line 2', out)
        self.assertIn('font-size:1.5rem', out)
        self.assert_no_secret(out)

    def test_an_unknown_name_says_neither_a_script_nor_a_stylesheet_is_there(self):
        self.load()
        code, _, err = self.run_cmd('inspect', 'code', 'nothing.css', '--find', 'x')
        self.assertEqual(code, 2)
        self.assertIn('no script or stylesheet at nothing.css', err)


class ScaleTest(GapsTwo):
    SHEET = (':root{--font-size-lg:1.25rem;--space-2:8px;--tw-spacing:3px}'
             'body{font-size:16px;margin:0 auto;padding:8px 16px}'
             'p{font-size:14px;margin-bottom:16px;gap:var(--space-2)}'
             'small{font-size:14px;padding:-4px 0}'
             'h1{font-size:clamp(2rem, 5vw, 3rem);font:700 32px/40px sans-serif}'
             'code{font-size:var(--font-size-lg)}.odd{margin-top:13px}')

    def scales(self):
        self.load(entry(SHOP + '/styles.css', 'Stylesheet', self.SHEET))
        return {item['kind']: item for item in self.evidence['design-system'] if item['kind'].endswith('-scale')}

    def test_the_font_sizes_the_stylesheets_set_make_a_scale(self):
        found = self.scales()['type-scale']
        self.assertEqual(found['value'], '4 sizes: 14px, 16px, 1.25rem, 32px')
        self.assertEqual(found['flags']['most-used'], ['14px x2', '16px x1', '1.25rem x1', '32px x1'])
        self.assertEqual((found['flags']['fluid'], found['flags']['through-variables']), (1, 1))

    def test_margins_paddings_and_gaps_make_a_spacing_scale_with_its_grid(self):
        found = self.scales()['spacing-scale']
        self.assertEqual(found['value'], '4 lengths: 4px, 8px, 13px, 16px')
        self.assertEqual(found['flags']['most-used'], ['8px x2', '16px x2', '4px x1', '13px x1'])
        self.assertEqual(found['flags']['on-4px-grid'], '5 of 6 uses')
        self.assertEqual(found['flags']['through-variables'], 1)


class InspectA11yTest(GapsTwo):
    def audited(self, *start):
        self.env['STUB_A11Y'] = str(GAPS_TWO / 'a11y.json')
        self.captured(har(entry(SHOP + '/', 'Document', PAGE)), start=start)
        self.evidence = self.analyzed()

    def test_each_rule_shows_its_elements_selectors_and_why_they_fail(self):
        self.audited()
        out = self.command('inspect', 'a11y', 'p01')
        self.assertIn('violation color-contrast (serious), 7 elements', out)
        self.assertIn('.code > span:nth-child(1)', out)
        self.assertIn('insufficient color contrast of 3.04 (foreground color: #6a737d', out)
        self.assertIn('iframe#pay >>> button.buy', out)
        self.assertIn('2 more elements', out)
        self.assertIn('undecided aria-hidden-focus (serious), 1 element', out)
        self.assertIn('div[aria-hidden="true"]', out)
        self.assertIn('--- site data', out)

    def test_selectors_and_summaries_are_redacted_and_the_elements_markup_stays_private(self):
        self.audited()
        out = self.command('inspect', 'a11y', 'p01')
        self.assert_no_secret(out)
        self.assertIn('input[value="<redacted>"]', out)
        self.assertNotIn('<span>', out)

    def test_a_signed_in_runs_elements_are_not_shown(self):
        self.audited('--sign-in')
        code, out, err = self.run_cmd('inspect', 'a11y', 'p01')
        self.assertEqual(code, 2)
        self.assertIn('signed in', err)
        self.assertNotIn('span:nth-child', out + err)

    def test_a_page_with_no_audit_says_so(self):
        self.load()
        code, _, err = self.run_cmd('inspect', 'a11y', 'p01')
        self.assertEqual(code, 2)
        self.assertIn('no accessibility audit', err)


class Called(GapsTwo):
    """One page whose app code asks for /api/items through the frames a page recorder logged."""
    APP = 'function load(){return client.get("/api/items")}\n'
    CHUNK = SHOP + '/chunk-LIB.js'

    def frame(self, url, text, at, function=''):
        """The recorder's frame for the call written where `at` first stands in the text."""
        before = text[:text.index(at)]
        return {'file': url, 'line': before.count('\n') + 1, 'column': len(before) - before.rfind('\n'),
                'function': function}

    def called(self, library, frames, app=None, url=SHOP + '/api/items', call=None, entry_headers=()):
        app = app or self.APP
        self.captured(har(
            entry(SHOP + '/', 'Document', PAGE), entry(self.CHUNK, text=library, at=10), entry(SHOP + '/main.js', text=app, at=20),
            call or asked(url, at=30, text='[{"id":1}]')), files={
                'page-log.json': {'calls': [{'type': 'fetch', 'url': url, 'method': 'GET', 'at': 30, 'stack': frames}]}})
        self.evidence = self.analyzed()
        return self.command('inspect', 'why', '/api/items')


class CallerTest(Called):
    AXIOS = ('class a{request(c){return this.send(c)}send(c){if(!c)throw new E("Request aborted","ECONNABORTED");'
             'return fetch(c.url)}}const codes=["ERR_FR_TOO_MANY_REDIRECTS","ERR_DEPRECATED"];')

    def test_the_first_frame_outside_a_bundled_http_library_is_the_caller(self):
        out = self.called(self.AXIOS, [self.frame(self.CHUNK, self.AXIOS, 'fetch(c.url)', 'a.send'),
                                       self.frame(self.CHUNK, self.AXIOS, 'this.send(c)', 'a.request'),
                                       self.frame(SHOP + '/main.js', self.APP, 'client.get', 'load')])
        self.assertIn('caller: /main.js:1:24', out)
        self.assertIn('/chunk-LIB.js:1:%d (axios)' % (self.AXIOS.index('fetch(c.url)') + 1), out)

    def test_angulars_backend_and_the_frames_between_are_passed_over(self):
        angular = ('class n{fetchImpl=(...t)=>globalThis.fetch(...t);handle(t){return new O(i=>{this.doRequest(t,i)})}'
                   'async doRequest(t){let o=this.createRequestInit(t);this.ngZone.runOutsideAngular(()=>this.fetchImpl(t.url,o))}}')
        out = self.called(angular, [self.frame(self.CHUNK, angular, 'globalThis.fetch', 'n.fetchImpl'),
                                    self.frame(self.CHUNK, angular, 'this.fetchImpl(t.url'),
                                    self.frame(self.CHUNK, angular, 'runOutsideAngular(()=>', 'X.runOutsideAngular'),
                                    self.frame(self.CHUNK, angular, 'createRequestInit(t);', 'n.doRequest'),
                                    self.frame(self.CHUNK, angular, 'this.doRequest(t,i)'),
                                    self.frame(SHOP + '/main.js', self.APP, 'client.get', 'load')])
        self.assertIn('caller: /main.js:1:24', out)
        self.assertEqual(out.count('(Angular HTTP)'), 5, out)

    def test_a_library_served_under_its_own_name_is_known_by_its_file(self):
        self.CHUNK = SHOP + '/npm/ky@1.7.2/dist/ky.min.js'
        library = 'export default function(u){return fetch(u)}'
        out = self.called(library, [self.frame(self.CHUNK, library, 'fetch(u)'),
                                    self.frame(SHOP + '/main.js', self.APP, 'client.get', 'load')])
        self.assertIn('(ky)', out)
        self.assertIn('caller: /main.js:1:24', out)

    def test_the_error_codes_in_an_apps_own_handler_do_not_make_it_a_library(self):
        app = 'function load(){return fetch("/api/items").catch(e=>e.code==="ECONNABORTED"||e.code==="ERR_NETWORK")}\n'
        out = self.called('', [self.frame(SHOP + '/main.js', app, 'fetch(', 'load')], app=app)
        self.assertIn('fetch in /main.js:1:24', out)
        self.assertNotIn('(axios)', out)

    def test_rxjs_operators_between_its_own_strings_are_not_named_as_the_caller(self):
        """RxJS's operators are small closures with no string of their own, laid between the modules that have."""
        library = ('class O{_trySubscribe(t){}}' + ';' * 6000 + 'const e="Unable to lift unknown Observable type";'
                   + ';' * 5000 + 'function fin(e){return S((t,n)=>{t.subscribe(n)})}' + ';' * 9000 + 'function own(){}')
        out = self.called(library, [self.frame(self.CHUNK, library, 't.subscribe(n)'),
                                    self.frame(self.CHUNK, library, 'function own', 'own')])
        self.assertIn('(RxJS)', out)
        self.assertIn(f"caller: /chunk-LIB.js:1:{library.index('function own') + 1}", out)

    def test_a_call_with_no_caller_says_which_library_it_was_seen_in(self):
        self.called(self.AXIOS, [self.frame(self.CHUNK, self.AXIOS, 'fetch(c.url)', 'a.send')])
        trigger = self.items('api', 'endpoint')['GET /api/items']['flags']['trigger']
        self.assertEqual(trigger, f"fetch at /chunk-LIB.js:1:{self.AXIOS.index('fetch(c.url)') + 1}, "
                                  'inside axios, no caller recorded (observed)')

    def test_a_stack_wholly_inside_libraries_names_no_caller(self):
        out = self.called(self.AXIOS, [self.frame(self.CHUNK, self.AXIOS, 'fetch(c.url)', 'a.send')])
        self.assertIn('no caller: every recorded frame is inside a known library', out)

    def test_the_timeline_names_the_caller_beside_the_trigger(self):
        self.called(self.AXIOS, [self.frame(self.CHUNK, self.AXIOS, 'fetch(c.url)', 'a.send'),
                                 self.frame(SHOP + '/main.js', self.APP, 'client.get', 'load')])
        self.assertIn('called from /main.js:1:24', self.artifact('timeline.md'))
        self.assertIn('called from /main.js:1:24', self.command('inspect', 'timeline', 'p01'))


class EndpointFactsTest(Called):
    API = 'https://api.vendor.test/v1/items'

    def endpoint(self, *entries, files=None):
        app = 'function load(){return fetch("https://api.vendor.test/v1/items")}\n'
        self.captured(har(entry(SHOP + '/', 'Document', PAGE), entry(SHOP + '/main.js', text=app, at=10), *entries), files={
            'page-log.json': {'calls': [{'type': 'fetch', 'url': self.API, 'method': 'GET', 'at': 30,
                                         'stack': [self.frame(SHOP + '/main.js', app, 'fetch(', 'load')]}]}, **(files or {})})
        self.evidence = self.analyzed()
        return self.items('api', 'endpoint')

    def call(self, **more):
        return asked(self.API, at=30, text='[{"id":1}]', headers=[
            ('Accept', 'application/json'), ('Content-Type', 'application/json; charset=utf-8'),
            ('Authorization', 'Bearer SECRET-TWO-BEARER'), ('X-Api-Key', 'SECRET-TWO-KEY'), (':authority', 'api.vendor.test'),
            ('User-Agent', 'browser')], **more)

    def test_an_endpoint_names_what_asked_for_it_how_it_is_cached_and_what_rode_on_it(self):
        found = self.endpoint(self.cached())
        flags = found['GET api.vendor.test/v1/items']['flags']
        self.assertEqual(flags['trigger'], 'fetch at /main.js:1:24 (observed)')
        self.assertEqual(flags['cache-control'], 'public, max-age=60')
        self.assertEqual(flags['edge'], 'CDN HIT, age 7 s')
        self.assertEqual(flags['credential-headers'], ['authorization', 'x-api-key'])
        self.assertEqual((flags['accept'], flags['content-type']), ('application/json', 'application/json; charset=utf-8'))
        self.assertEqual(flags['preflight'], 'needed for its headers, not in the recording (inferred)')

    def cached(self):
        found = self.call()
        found['response']['headers'] = [{'name': name, 'value': value} for name, value in
                                        (('cache-control', 'public, max-age=60'), ('x-cache', 'HIT'), ('age', '7'))]
        return found

    def test_a_recorded_preflight_is_named_as_such(self):
        preflight = asked(self.API, 'Preflight', method='OPTIONS', at=20,
                          headers=[('access-control-request-method', 'GET')])
        found = self.endpoint(preflight, self.call())['GET api.vendor.test/v1/items']
        self.assertEqual(found['flags']['preflight'], 'yes, recorded')
        self.assertEqual(found['flags']['cache-control'], 'none sent')

    def test_a_simple_request_needs_none_and_a_call_to_the_sites_own_origin_never_does(self):
        simple = asked(self.API, at=30, headers=[('accept', '*/*'), ('referer', SHOP + '/'), ('origin', SHOP),
                                                 ('sec-fetch-mode', 'cors')])
        own = asked(SHOP + '/api/own', at=40, headers=[('authorization', 'Bearer SECRET-TWO-BEARER')])
        found = self.endpoint(simple, own)
        self.assertEqual(found['GET api.vendor.test/v1/items']['flags']['preflight'], 'no')
        self.assertEqual(found['GET /api/own']['flags']['preflight'], 'no (same origin)')

    def test_an_endpoint_called_through_a_library_is_triggered_by_the_apps_frame(self):
        library = 'export default function(u){return fetch(u)}'
        address = SHOP + '/npm/ky@1.7.2/dist/ky.min.js'
        self.called(library, [self.frame(address, library, 'fetch(u)'), self.frame(SHOP + '/main.js', self.APP, 'client.get')])
        flags = self.items('api', 'endpoint')['GET /api/items']['flags']
        self.assertEqual(flags['trigger'], 'fetch at /main.js:1:24, through ky (observed)')


class JourneyTriggerTest(GapsTwo):
    APP = 'function add(){return fetch("/api/add",{method:"POST"})}\nfunction find(){return fetch("/api/find")}\n'

    def call(self, path, method, line, column):
        return {'type': 'fetch', 'url': f'{SHOP}{path}?token=SECRET-TWO-QUERY', 'method': method, 'at': 10,
                'stack': [{'file': SHOP + '/main.js', 'line': line, 'column': column, 'function': ''}]}

    def request(self, path, method):
        return {'method': method, 'url': f'{SHOP}{path}?token=SECRET-TWO-QUERY', 'resourceType': 'Fetch', 'status': 200,
                'mimeType': 'application/json', 'headers': {}, 'responseHeaders': {}}

    def walk(self):
        state = lambda origin, calls: {'result': {'url': SHOP + '/', 'title': 'Shop', 'origin': origin, 'text': 1,  # noqa: E731
                                                   'nav': [], 'local': [], 'session': [], 'calls': calls}}
        loaded, added, found = self.call('/api/add', 'POST', 1, 22), self.call('/api/add', 'POST', 1, 23), \
            self.call('/api/find', 'GET', 2, 24)
        script = self.root / 'script.json'
        script.write_text(json.dumps({
            'state': [state(1, [loaded]), state(1, [loaded, added]), state(1, [loaded, added]), state(2, [found])],
            'network requests': [{'requests': [self.request('/api/add', 'POST')]},
                                 {'requests': [self.request('/api/find', 'GET'), self.request('/api/unseen', 'GET')]}]}))
        self.env['STUB_SCRIPT'] = str(script)
        self.captured(har(entry(SHOP + '/', 'Document', PAGE), entry(SHOP + '/main.js', text=self.APP, at=10)))
        self.command('journey', 'shop')
        for label in ('add', 'find on a new page'):
            self.command('step', 'begin', label)
            self.command('step', 'end')
        self.evidence = self.analyzed()
        return list(self.items('flows', 'step').values())

    def test_each_steps_calls_name_what_asked_for_them(self):
        first, second = self.walk()
        self.assertEqual(first['flags']['triggers'], ['POST /api/add: fetch at /main.js:1:23 (observed)'],
                         'the call made before the step is not the step\'s')
        self.assertEqual(second['flags']['triggers'], ['GET /api/find: fetch at /main.js:2:24 (observed)',
                                                       'GET /api/unseen: not seen'], 'a new document starts its own log')

    def test_the_steps_calls_are_kept_privately_without_typed_passwords(self):
        self.walk()
        step = self.run_folder / 'capture/journeys/j01/s01'
        self.assertEqual([c['stack'][0]['column'] for c in json.loads((step / 'calls.json').read_text())], [23])
        self.assertNotIn('calls', (step / 'after.json').read_text())


class KeyboardTest(GapsTwo):
    PRESSES = 40

    def stop(self, key, tag='a', tabbable=9, **more):
        if not key:
            return {'result': {'key': 0, 'tabbable': tabbable}}
        return {'result': {'key': key, 'tabbable': tabbable, 'tag': tag, 'role': None, 'type': None, 'id': None,
                           'class': None, 'named': True, 'seen': True, 'dialog': False, 'frame': False, **more}}

    def walk(self, stops, *start):
        script = self.root / 'script.json'
        script.write_text(json.dumps({'focus': stops}))
        self.env['STUB_SCRIPT'] = str(script)
        recording, rendered = self.root / 'first.har', self.root / 'rendered.html'
        recording.write_text(json.dumps(har(entry(SHOP + '/', 'Document', PAGE))))
        rendered.write_text(PAGE)
        self.env.update(STUB_HAR=str(recording), STUB_HTML=str(rendered), STUB_URL=SHOP + '/')
        self.run_folder = self.start(*start, url=SHOP + '/')
        self.command('capture', '--keyboard')
        self.evidence = self.analyzed()
        return self.items('accessibility', 'keyboard')['tab order'], self.items('accessibility', 'focus-trap')['tab order']

    def presses(self):
        return sum(1 for call in self.calls('agent-browser') if call[1][-2:] == ['press', 'Tab'])

    def test_a_fixed_number_of_tab_presses_records_what_takes_focus(self):
        page = [self.stop(1, id='skip', tabbable=3), self.stop(2, tag='input', type='search', named=False, tabbable=3),
                self.stop(3, tag='button', role='tab', **{'class': 'menu'}, seen=False, tabbable=3), self.stop(0, tabbable=3)]
        order, trap = self.walk(page * 10)
        self.assertEqual(self.presses(), self.PRESSES)
        self.assertEqual(order['value'], '40 Tab presses: 3 elements took focus, of 3 that can')
        self.assertEqual(order['flags']['order'], ['a#skip', 'input[type=search]', 'button[role=tab].menu', 'the page itself'])
        self.assertEqual(order['flags']['without-a-name'], ['input[type=search]'])
        self.assertEqual(order['flags']['not-visible'], ['button[role=tab].menu'])
        self.assertFalse(trap['present'])

    def test_a_link_with_no_id_or_class_is_told_apart_by_its_address(self):
        order, _ = self.walk([self.stop(1, href='/reset?token=SECRET-TWO-QUERY'), self.stop(0)] * 20)
        self.assertEqual(order['flags']['order'][0], 'a[href=/reset?token=<redacted>]')

    def test_focus_that_cannot_leave_a_group_of_elements_is_a_trap(self):
        stops = [self.stop(1, id='home'), self.stop(2, id='card'), self.stop(3, id='pay')]
        stops += [self.stop(2, id='card'), self.stop(3, id='pay')] * 19
        _, trap = self.walk(stops[:self.PRESSES])
        self.assertEqual(trap['value'], 'from press 2, Tab only goes round 2 elements: a#card, a#pay')
        self.assertFalse(trap['flags']['in-a-dialog'])

    def test_focus_that_stops_moving_is_a_trap_and_a_frame_is_not(self):
        framed = [self.stop(1), *[self.stop(2, tag='iframe', frame=True)] * 5, self.stop(3), self.stop(0)]
        _, trap = self.walk((framed * 5)[:self.PRESSES])
        self.assertFalse(trap['present'], trap)

    def test_a_stuck_element_is_a_trap(self):
        _, trap = self.walk([self.stop(1), *[self.stop(2, tag='div', dialog=True)] * 39])
        self.assertEqual(trap['value'], 'from press 2, Tab stays on div')
        self.assertTrue(trap['flags']['in-a-dialog'])

    def test_a_signed_in_runs_elements_keep_only_their_kind(self):
        order, _ = self.walk([self.stop(1, id='SECRET-TWO-COOKIE', href='/u/SECRET-TWO-KEY'), self.stop(0)] * 20, '--sign-in')
        self.assertEqual(order['flags']['order'], ['a', 'the page itself'])
        self.assertNotIn('SECRET', (self.run_folder / 'capture/p01/keyboard.json').read_text())

    def test_without_the_flag_no_key_is_pressed(self):
        self.load()
        self.assertEqual(self.presses(), 0)
        self.assertNotIn('keyboard', {item['kind'] for item in self.evidence.get('accessibility', [])})


class TwoSites:
    """A local site on 127.0.0.1 with its own small HTTP client, and another site on localhost that serves a
    script and an API to it."""

    PAGE = ('<!DOCTYPE html><html lang="en"><head><title>Two</title><link rel="stylesheet" href="/styles.css"></head>'
            '<body><a href="#main">skip</a><main id="main"><h1>Two</h1><input id="q" aria-label="search">'
            '<button id="add">Add</button></main><script src="OTHER/tag.js"></script>'
            '<script src="/vendor/axios.min.js"></script><script src="/app.js"></script></body></html>')
    TRAP = ('<!DOCTYPE html><html lang="en"><head><title>Trap</title></head><body><main><h1>Pay</h1>'
            '<a href="/">home</a><input id="card" aria-label="card"><input id="code" aria-label="code"></main><script>'
            'for (const [from, to] of [["card", "code"], ["code", "card"]]) document.getElementById(from)'
            '.addEventListener("keydown", e => { if (e.key === "Tab") { e.preventDefault(); '
            'document.getElementById(to).focus(); } });</script></body></html>')
    CLIENT = ('window.client={get:function(u){return fetch(u,{headers:{Authorization:"Bearer SECRET-TWO-BEARER",'
              'Accept:"application/json"}})},post:function(u){return fetch(u,{method:"POST"})}};')
    APP = ('function loadItems(){return client.get("/api/items")}\nloadItems();\n'
           'fetch("OTHER/api/stats",{headers:{"X-Client":"web"}});\n'
           'document.getElementById("add").addEventListener("click",function addItem(){client.post("/api/add")});\n')
    STYLES = ':root{--mat-sys-primary:#005cbb}body{font-size:16px;padding:8px}h1{font-size:2rem;margin:16px 0}'
    TAG = 'const s=document.createElement("script");s.src="OTHER/late.js";document.head.append(s);'

    def __init__(self):
        site = self
        isolating = [('Cross-Origin-Opener-Policy', 'same-origin'), ('Cross-Origin-Embedder-Policy', 'credentialless')]
        shared = [('Access-Control-Allow-Origin', '*'), ('Access-Control-Allow-Credentials', 'true'),
                  ('Access-Control-Allow-Headers', 'x-client')]

        class Handler(BaseHTTPRequestHandler):
            def answer(self, kind, text, status=200, extra=()):
                body = text.replace('OTHER', site.other).encode()
                self.send_response(status)
                for name, value in [('Content-Type', kind), ('Content-Length', str(len(body))), *extra]:
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                path = self.path.split('?')[0]
                if self.headers.get('Host', '').startswith('localhost'):
                    if path == '/api/stats':
                        return self.answer('application/json', '{"visits": 3}', extra=shared)
                    script = site.TAG if path == '/tag.js' else 'window.late = 1;'
                    return self.answer('text/javascript', script, extra=shared)
                found = {'/': ('text/html', site.PAGE), '/trap': ('text/html', site.TRAP),
                         '/robots.txt': ('text/html', site.PAGE), '/app.js': ('text/javascript', site.APP),
                         '/vendor/axios.min.js': ('text/javascript', site.CLIENT), '/styles.css': ('text/css', site.STYLES),
                         '/api/items': ('application/json', '[{"id": 1}]'),
                         '/api/add': ('application/json', '{"ok": true}')}.get(path)
                if not found:
                    return self.answer('text/plain', 'gone', 404)
                self.answer(*found, extra=isolating if found[0] == 'text/html' else ())

            do_POST = do_GET

            def do_OPTIONS(self):
                self.answer('text/plain', '', 204, shared)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}'
        self.other = f'http://localhost:{self.server.server_address[1]}'

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@unittest.skipUnless(TOOLS, 'the pinned tools are not installed')
class GapsTwoEndToEndTest(GapsTwo):
    def setUp(self):
        super().setUp()
        self.tools.parent.mkdir(parents=True)
        self.tools.symlink_to(TOOLS, target_is_directory=True)
        self.site = TwoSites()
        self.addCleanup(self.site.close)

    def test_a_real_browser_run_shows_the_new_facts(self):
        self.command('start', self.site.url + '/')
        self.run_folder = self.state / 'runs' / (self.state / 'current').read_text().strip()
        self.addCleanup(self.run_cmd, 'end')
        self.command('capture', self.site.url + '/', self.site.url + '/trap', '--keyboard')
        self.command('journey', 'add')
        self.command('ab', 'open', self.site.url + '/')
        self.command('step', 'begin', 'press Add')
        self.command('ab', 'click', '#add')
        self.command('step', 'end')
        self.evidence = self.analyzed()
        endpoints = self.items('api', 'endpoint')
        own = endpoints['GET /api/items']['flags']
        self.assertRegex(own['trigger'], r'^fetch at /app\.js:1:\d+, through axios \(observed\)$')
        self.assertEqual(own['credential-headers'], ['authorization'])
        self.assertEqual((own['accept'], own['preflight']), ('application/json', 'no (same origin)'))
        self.assertRegex(endpoints['GET localhost/api/stats']['flags']['preflight'], r'^(yes, recorded|needed for)')
        step = next(iter(self.items('flows', 'step').values()))
        self.assertRegex(step['flags']['triggers'][0], r'^POST /api/add: fetch at /app\.js:4:\d+, through axios')
        self.assertEqual(self.items('seo', 'discovery')['robots.txt']['value'], 'not a robots file: the answer is HTML')
        self.assertTrue(self.items('security-headers', 'isolation')['window.crossOriginIsolated']['value'].startswith('true'))
        pinned = {name.rsplit('/', 1)[-1]: item['flags']['injected by script']
                  for name, item in self.items('security-headers', 'sri').items()}
        self.assertEqual(pinned, {'tag.js': False, 'late.js': True})
        self.assertFalse(self.items('security-headers', 'cors')['localhost']['flags']['credentials'])
        self.assertIn('--mat-sys-primary', self.command('inspect', 'code', 'styles.css', '--find', '--mat-sys'))
        self.assertIn('accessibility of p01', self.command('inspect', 'a11y', 'p01'))
        scales = [item for item in self.evidence['design-system'] if item['kind'] == 'type-scale']
        self.assertEqual(scales[0]['value'], '2 sizes: 16px, 2rem')
        order = json.loads((self.run_folder / 'capture/p01/keyboard.json').read_text())
        self.assertEqual(order['presses'], 40)
        pages = {item['page']: item for item in self.evidence['accessibility'] if item['kind'] == 'keyboard'}
        self.assertEqual(pages['p01']['flags']['order'][:3], ['a[href=#main]', 'input[type=text]#q', 'button#add'])
        traps = {item['page']: item for item in self.evidence['accessibility'] if item['kind'] == 'focus-trap'}
        self.assertFalse(traps['p01']['present'], traps['p01'])
        self.assertIn('goes round 2 elements: input[type=text]#card, input[type=text]#code', traps['p02']['value'])


if __name__ == '__main__':
    unittest.main()
