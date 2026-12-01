"""web-teardown, the internationalization answer (ticket #155): tests through the command.

The fixtures under fixtures/web-teardown/i18n/ hold a multilingual shop's capture: a redirect from
/ to /en-us/, hreflang in the server HTML, the rendered page and a Link header, locale routes by
path, subdomain, query and domain, translation bundles, Intl use and a locale cookie.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_i18n.py' -v
"""
import json
from pathlib import Path
import shutil

from test_web_teardown import FIXTURES, PINS, Teardown

I18N = FIXTURES / 'i18n'
QUESTION = 'internationalization'
I18N_SECRETS = ('SECRET-HREFLANG-TOKEN', 'SECRET-BUNDLE-HOME', 'SECRET-BUNDLE-BUY', 'SECRET-BUNDLE-ACCUEIL',
                'SECRET-GETTEXT-VALUE', 'SECRET-LANG-COOKIE-VALUE', 'SECRET-CART-COOKIE')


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

