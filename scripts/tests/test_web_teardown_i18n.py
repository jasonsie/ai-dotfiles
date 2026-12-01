"""web-teardown, the internationalization answer (ticket #155): tests through the command.

The fixtures under fixtures/web-teardown/i18n/ hold a multilingual shop's capture: a redirect from
/ to /en-us/, hreflang in the server HTML, the rendered page and a Link header, locale routes by
path, subdomain, query and domain, translation bundles, Intl use and a locale cookie.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_i18n.py' -v
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import threading
import unittest

from test_web_teardown import FIXTURES, PINS, TOOLS, Teardown

I18N = FIXTURES / 'i18n'
QUESTION = 'internationalization'
I18N_SECRETS = ('SECRET-HREFLANG-TOKEN', 'SECRET-BUNDLE-HOME', 'SECRET-BUNDLE-BUY', 'SECRET-BUNDLE-ACCUEIL',
                'SECRET-GETTEXT-VALUE', 'SECRET-LANG-COOKIE-VALUE', 'SECRET-CART-COOKIE', 'SECRET-E2E-BUNDLE',
                'SECRET-E2E-LANG-COOKIE')


class I18nTest(Teardown):
    """A run over one of the i18n fixtures, analyzed, with every secret planted in it checked absent."""

    def upstream(self):
        root = super().upstream()  # the fingerprints folder gains a localization library
        pin = PINS['fingerprints']
        src = root / pin['repo'] / pin['commit'] / 'src'
        shutil.copy(I18N / 'fingerprints/technologies.json', src / 'technologies/_.json')
        shutil.copy(I18N / 'fingerprints/categories.json', src / 'categories.json')
        return root

    def analyzed(self, folder=I18N, url='https://shop.example/', final='https://shop.example/en-us/'):
        """Items of the answer by (kind, name); the markdown and the command's output are read too."""
        self.env.update(STUB_HAR=str(folder / 'first.har'), STUB_HTML=str(folder / 'rendered.html'), STUB_URL=final)
        if (folder / 'cookies.json').is_file():
            self.env['STUB_COOKIES'] = str(folder / 'cookies.json')
        run = self.start(url=url)
        self.assertEqual(self.run_cmd('capture')[0], 0)
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        text = (run / 'evidence.json').read_text()
        markdown = (Path(self.notes(run)['report_dir']) / 'evidence.md').read_text()
        for secret in I18N_SECRETS:
            self.assertNotIn(secret, text + markdown + out)
        items = json.loads(text)['questions'].get(QUESTION, [])
        found = {(item['kind'], item['name']): item for item in items}
        self.assertEqual(len(found), len(items), 'one item per kind and name')
        return found


class LanguageTest(I18nTest):
    """Language and direction, hreflang, and where the locale sits in the addresses."""

    def test_the_document_language_and_direction_come_from_the_server_and_the_rendered_page(self):
        lang = self.analyzed()[('lang', 'html lang')]
        self.assertEqual(lang['value'], 'en-US')
        self.assertEqual((lang['flags']['dir'], lang['flags']['server_html'], lang['flags']['rendered_html']),
                         ('ltr', 'en-US', 'en-US'))
        self.assertFalse(lang['flags'].get('set_by_script'))

    def test_a_language_a_script_sets_and_a_right_to_left_page_are_marked(self):
        lang = self.analyzed(I18N / 'rtl', 'https://rtl.example/', 'https://rtl.example/')[('lang', 'html lang')]
        self.assertEqual((lang['value'], lang['flags']['dir']), ('ar', 'rtl'))
        self.assertTrue(lang['flags']['set_by_script'])
        self.assertIsNone(lang['flags']['server_html'])

    def test_a_page_with_no_language_shows_the_absence(self):
        found = self.analyzed(FIXTURES / 'bare', 'http://bare.example/', 'http://bare.example/')
        self.assertFalse(found[('lang', 'html lang')]['present'])
        self.assertFalse(found[('hreflang-set', 'alternates')]['present'])
        self.assertEqual({kind for kind, _ in found} - {'lang', 'hreflang-set', 'header', 'hint'}, set())

    def test_hreflang_alternates_say_where_each_was_declared(self):
        found = self.analyzed()
        sources = {name: item['flags']['sources'] for (kind, name), item in found.items() if kind == 'hreflang'}
        self.assertEqual(sources['fr-FR'], ['server html', 'rendered html', 'link header'])
        self.assertEqual(sources['en-US'], ['server html', 'rendered html'])
        self.assertEqual(sources['es'], ['rendered html'])
        self.assertEqual(sources['ja'], ['link header'])
        self.assertEqual(found[('hreflang', 'de')]['value'], 'https://shop.example/de/?token=<redacted>')
        alternates = found[('hreflang-set', 'alternates')]
        self.assertEqual(alternates['flags']['count'], 6)
        self.assertTrue(alternates['flags']['x_default'])
        self.assertTrue(alternates['flags']['self_reference'])
        self.assertEqual((alternates['flags']['rendered_only'], alternates['flags']['header_only']), (['es'], ['ja']))

    def test_language_links_in_the_page_are_the_switcher(self):
        switcher = self.analyzed()[('switcher', 'language links')]
        self.assertEqual(switcher['flags']['locales'], ['fr-FR', 'de'])

    def test_a_language_select_is_a_switcher_too(self):
        picker = self.analyzed()[('switcher', 'language select')]
        self.assertEqual((picker['flags']['count'], picker['flags']['id']), (3, 'lang-picker'))

    def test_a_long_alternate_list_is_summarized_with_only_the_odd_ones_listed(self):
        found = self.analyzed(I18N / 'many', 'https://many.example/', 'https://many.example/')
        self.assertEqual([name for kind, name in found if kind == 'hreflang'], ['cs'], 'rendered only')
        alternates = found[('hreflang-set', 'alternates')]['flags']
        self.assertEqual((alternates['count'], alternates['rendered_only']), (16, ['cs']))
        self.assertEqual(len(alternates['locales']), 16)
        self.assertEqual(found[('locale-route', 'path')]['flags']['locale_count'], 15)

    def test_locale_routes_by_path(self):
        route = self.analyzed()[('locale-route', 'path')]
        self.assertEqual(route['value'], '/{locale}/…')
        self.assertEqual(route['flags']['locales'], ['de', 'en-us', 'es', 'fr-fr', 'ja'])

    def test_locale_routes_by_subdomain_query_and_domain(self):
        found = self.analyzed(I18N / 'hosts', 'https://shop.example/', 'https://shop.example/')
        self.assertEqual(found[('locale-route', 'subdomain')]['value'], '{locale}.shop.example')
        self.assertEqual(found[('locale-route', 'subdomain')]['flags']['locales'], ['fr'])
        self.assertEqual(found[('locale-route', 'query')]['value'], '?lang={locale}')
        self.assertEqual(found[('locale-route', 'query')]['flags']['locales'], ['de'])
        self.assertEqual(found[('locale-route', 'domain')]['flags']['domains'], ['shop.example.jp'])
        self.assertNotIn(('locale-route', 'path'), found, '/about is no locale')

    def test_headers_and_meta_tags_name_the_language(self):
        found = self.analyzed()
        self.assertEqual(found[('header', 'content-language')]['value'], 'en-US')
        self.assertTrue(found[('header', 'vary: accept-language')]['present'])
        self.assertEqual(found[('header', 'accept-language sent')]['value'], 'en-US,en;q=0.9')
        self.assertEqual(found[('meta', 'og:locale')]['value'], 'en_US')
        self.assertEqual(found[('meta', 'og:locale:alternate')]['value'], 'fr_FR')


class CodeSignalsTest(I18nTest):
    """Translation bundles, the framework's i18n config, i18n libraries and Intl use in the served code."""

    def test_translation_bundles_are_found_by_path_and_read_by_count_never_by_text(self):
        found = self.analyzed()
        english = found[('bundle', '/locales/en-US/common.json')]
        self.assertEqual(english['value'], '4 keys in 3 groups')
        self.assertEqual((english['flags']['locale'], english['flags']['namespace'], english['flags']['depth']),
                         ('en-US', 'common', 2))
        self.assertEqual(english['flags']['groups'], ['nav', 'cta', 'items'])
        self.assertEqual(english['flags']['placeholders'], ['{{name}} 1', 'ICU message 1'])
        self.assertEqual(found[('bundle', '/locales/fr-FR/common.json')]['value'], '3 keys in 2 groups')
        gettext = found[('bundle', '/static/messages/fr.json')]
        self.assertEqual((gettext['flags']['locale'], gettext['flags']['keys_are_text']), ('fr', True))
        self.assertNotIn('groups', gettext['flags'], 'keys that are sentences are not named')
        self.assertFalse([name for kind, name in found if kind == 'bundle' and 'api' in name], '/api/cart is no bundle')

    def test_the_next_js_i18n_config_comes_from_the_page_data(self):
        config = self.analyzed()[('config', 'Next.js i18n routing')]
        self.assertEqual(config['value'], 'locales en-US, fr-FR, de; default en-US')
        self.assertEqual(config['flags']['namespaces'], ['common', 'cart'])
        self.assertEqual(config['source']['file'], 'server HTML (HAR)')

    def test_i18n_libraries_come_from_the_code_and_the_fingerprints(self):
        found = self.analyzed()
        self.assertEqual(found[('library', 'i18next')]['source']['line'], 2)
        self.assertEqual(found[('library', 'i18next')]['source']['request'],
                         'GET https://shop.example/_next/static/chunks/main.js')
        kit = found[('library', 'Locale Kit')]
        self.assertEqual((kit['value'], kit['flags']['categories']), ('3.1.0', ['Localization']))

    def test_intl_use_in_the_served_code_is_counted_with_the_currencies_it_names(self):
        found = self.analyzed()
        numbers = found[('intl-use', 'Intl.NumberFormat')]
        self.assertEqual((numbers['value'], numbers['flags']['calls'], numbers['flags']['currencies']),
                         ('1 script', 2, ['USD', 'EUR']))
        self.assertEqual(found[('intl-use', 'Intl.DateTimeFormat')]['flags']['calls'], 1)
        self.assertIn(('intl-use', 'Intl.PluralRules'), found)
        self.assertEqual({found[('intl-use', 'toLocaleDateString')]['flags']['calls'],
                          found[('intl-use', 'toLocaleString')]['flags']['calls']}, {1})
        self.assertNotIn(('intl-use', 'toLocaleTimeString'), found)


class FormatAndDetectionTest(I18nTest):
    """Formats shown on the page, how the locale is chosen on the first load, and the summary of it all."""

    def test_currency_and_date_formats_come_from_the_text_the_page_shows(self):
        found = self.analyzed()
        dollar, euro = found[('format', 'currency $')], found[('format', 'currency €')]
        self.assertEqual((dollar['flags']['position'], dollar['flags']['decimal'], dollar['flags']['grouping'],
                          dollar['flags']['amounts'], dollar['flags']['sample']), ('before', '.', ',', 3, '$9,999.99'))
        self.assertEqual((euro['flags']['position'], euro['flags']['decimal'], euro['flags']['grouping'],
                          euro['flags']['sample']), ('after', ',', '.', '9.999,99 €'))
        dates = found[('format', 'date')]
        self.assertEqual(dates['flags']['styles'], ['ISO 1', 'month-first numeric 1', 'month name first 1'])
        self.assertEqual(dates['flags']['time_elements'], 1)

    def test_a_redirect_to_a_locale_route_names_what_it_varies_on(self):
        redirect = self.analyzed()[('detection', 'redirect on first load')]
        self.assertEqual(redirect['value'], '/ → /en-us/')
        flags = redirect['flags']
        self.assertEqual((flags['status'], flags['locale'], flags['mechanism'], flags['vary_accept_language'],
                          flags['accept_language_sent']), (307, 'en-us', 'path', True, 'en-US,en;q=0.9'))

    def test_a_moved_address_alone_shows_as_a_redirect(self):
        found = self.analyzed(I18N / 'hosts', 'https://shop.example/', 'https://shop.example/fr/')
        redirect = found[('detection', 'redirect on first load')]
        self.assertEqual((redirect['value'], redirect['flags']['status'], redirect['flags']['vary_accept_language']),
                         ('/ → /fr/', None, False))

    def test_a_plain_load_shows_no_redirect(self):
        plain = self.analyzed(I18N / 'rtl', 'https://rtl.example/', 'https://rtl.example/')
        self.assertNotIn(('detection', 'redirect on first load'), plain)

    def test_locale_cookies_show_by_name_and_whether_the_value_is_a_locale_never_the_value(self):
        found = self.analyzed()
        cookie = found[('detection', 'cookie NEXT_LOCALE')]
        self.assertEqual((cookie['value'], cookie['flags']['locale_code'], cookie['flags']['persistent']),
                         ('<redacted>', True, True))
        self.assertFalse(found[('detection', 'cookie lang')]['flags']['locale_code'])
        self.assertNotIn(('detection', 'cookie cart'), found)

    def test_the_summary_adds_up_the_signals(self):
        multilingual = self.analyzed()[('hint', 'candidate-approach')]['value']
        self.assertTrue(multilingual.startswith('multilingual: locales by path'), multilingual)
        for signal in ('hreflang alternates', 'translation bundles loaded at run time', 'i18next',
                       'a locale redirect on first load'):
            self.assertIn(signal, multilingual)

    def test_a_site_with_no_signal_is_one_language(self):
        found = self.analyzed(FIXTURES / 'bare', 'http://bare.example/', 'http://bare.example/')
        self.assertTrue(found[('hint', 'candidate-approach')]['value'].startswith('single language'))


class LocaleSite:
    """A local site that sends / to /en/ with a locale cookie, names its alternates, and loads a bundle and uses Intl."""

    PAGE = (b'<!DOCTYPE html><html lang="%s"><head><title>Locale shop</title>'
            b'<link rel="alternate" hreflang="en" href="/en/"><link rel="alternate" hreflang="fr" href="/fr/">'
            b'<link rel="alternate" hreflang="x-default" href="/"></head><body><p id="t">loading</p>'
            b'<script src="/app.js"></script></body></html>')
    SCRIPT = (b'fetch("/locales/en/common.json").then(r => r.json()).then(m => { document.getElementById("t").textContent = '
              b'new Intl.NumberFormat("en", {style: "currency", currency: "USD"}).format(5) + m.hello; });')

    def __init__(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == '/':
                    self.send_response(302)
                    self.send_header('Location', '/en/')
                    self.send_header('Vary', 'Accept-Language')
                    self.send_header('Set-Cookie', 'NEXT_LOCALE=en; Path=/')
                    self.send_header('Set-Cookie', 'lang=SECRET-E2E-LANG-COOKIE; Path=/')
                    self.end_headers()
                elif self.path in ('/en/', '/fr/'):
                    self.reply('text/html; charset=utf-8', LocaleSite.PAGE % self.path.strip('/').encode(),
                               {'Content-Language': self.path.strip('/'), 'Vary': 'Accept-Language'})
                elif self.path == '/app.js':
                    self.reply('application/javascript', LocaleSite.SCRIPT)
                elif self.path == '/locales/en/common.json':
                    self.reply('application/json', b'{"hello": "SECRET-E2E-BUNDLE", "bye": {"short": "x"}}')
                else:
                    self.send_response(404)
                    self.end_headers()

            def reply(self, kind, body, headers=None):
                self.send_response(200)
                self.send_header('Content-Type', kind)
                for name, value in (headers or {}).items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.httpd.server_address[1]}'

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@unittest.skipUnless(TOOLS, 'needs the pinned tools: web-teardown tools install, or WEB_TEARDOWN_TEST_TOOLS')
class EndToEndI18nTest(Teardown):
    """A real run with the pinned agent-browser and Chrome for Testing, against a local multilingual site."""

    def test_a_run_on_a_local_multilingual_site(self):
        self.tools.parent.mkdir(parents=True)
        self.tools.symlink_to(TOOLS, target_is_directory=True)
        site = LocaleSite()
        self.addCleanup(site.close)
        self.assertEqual(self.run_cmd('start', site.url + '/')[0], 0)
        run = self.state / 'runs' / (self.state / 'current').read_text().strip()
        self.addCleanup(self.run_cmd, 'end')
        for args in (('capture',), ('analyze',)):
            code, out, err = self.run_cmd(*args)
            self.assertEqual(code, 0, out + err)
        text = (run / 'evidence.json').read_text()
        markdown = (Path(self.notes(run)['report_dir']) / 'evidence.md').read_text()
        for secret in I18N_SECRETS:
            self.assertNotIn(secret, text + markdown + out)
        found = {(i['kind'], i['name']): i for i in json.loads(text)['questions'][QUESTION]}
        self.assertEqual(found[('lang', 'html lang')]['value'], 'en')
        self.assertEqual(found[('header', 'content-language')]['value'], 'en')
        self.assertEqual(found[('hreflang-set', 'alternates')]['flags']['count'], 3)
        self.assertEqual(found[('locale-route', 'path')]['flags']['locales'], ['en', 'fr'])
        self.assertEqual(found[('bundle', '/locales/en/common.json')]['value'], '2 keys in 2 groups')
        self.assertEqual(found[('intl-use', 'Intl.NumberFormat')]['flags']['currencies'], ['USD'])
        self.assertEqual(found[('detection', 'redirect on first load')]['value'], '/ → /en/')
        self.assertTrue(found[('detection', 'cookie NEXT_LOCALE')]['flags']['locale_code'])
        self.assertTrue(found[('hint', 'candidate-approach')]['value'].startswith('multilingual'))
        self.assertEqual(self.run_cmd('end')[0], 0)
