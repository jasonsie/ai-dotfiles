"""The design-system answer, tested through the `web-teardown` command: CSS tokens, palette, breakpoints,
fonts, the CSS approach, component libraries and icon sets, from a captured page's CSS and rendered HTML."""
from __future__ import annotations

import json
import shutil
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_web_teardown import FIXTURES, PINS, SECRETS, TOOLS, Teardown  # noqa: E402

DESIGN = FIXTURES / 'design-system'
SHOP = 'https://shop.example/'
CSS_SECRETS = ('SECRET-CSS-COMMENT', 'SECRET-CLASS-IN-SCRIPT', 'SECRET-TOKEN-VALUE', 'SECRET-CONTENT-STRING', 'SECRET-FONT-TOKEN',
               'SECRET-INLINE-STYLE')


def entry(url, mime, resource_type, text=None, size=None):
    content = {'mimeType': mime, 'size': size if size is not None else len(text or '')}
    if text is not None:
        content['text'] = text
    return {'_resourceType': resource_type, 'startedDateTime': '2026-12-01T00:00:00.000Z', 'time': 10.0,
            'request': {'method': 'GET', 'url': url, 'httpVersion': 'http/2.0', 'headers': [], 'queryString': [],
                        'cookies': [], 'headersSize': -1, 'bodySize': 0},
            'response': {'status': 200, 'statusText': '', 'httpVersion': 'http/2.0',
                         'headers': [{'name': 'content-type', 'value': mime}], 'cookies': [], 'content': content,
                         'redirectURL': '', 'headersSize': -1, 'bodySize': -1},
            'cache': {}, 'timings': {'send': 0, 'wait': 10, 'receive': 1}}


class DesignSystemTest(Teardown):
    """Evidence for the design-system question from a page's stylesheets, fonts and class names."""

    def upstream(self):
        """The pinned layout, holding this ticket's small fingerprints instead of the shared ones."""
        pin = PINS['fingerprints']
        src = self.root / 'upstream' / pin['repo'] / pin['commit'] / 'src'
        (src / 'technologies').mkdir(parents=True)
        for letter in '_abcdefghijklmnopqrstuvwxyz':
            shutil.copy(DESIGN / 'fingerprints/technologies.json', src / 'technologies' / f'{letter}.json') \
                if letter == '_' else (src / 'technologies' / f'{letter}.json').write_text('{}')
        shutil.copy(DESIGN / 'fingerprints/categories.json', src / 'categories.json')
        return self.root / 'upstream'

    def items(self, html='<html><body></body></html>', stylesheets=(), fonts=(), url=SHOP):
        """The design-system items of a run over a page with these stylesheets (fixture files) and fonts
        (address, size); the run's output is checked for the planted secrets on the way."""
        html = (DESIGN / html).read_text() if html.endswith('.html') and '<' not in html else html
        entries = [entry(url, 'text/html', 'Document', html)]
        for name in stylesheets:
            entries.append(entry(f'{url}static/{name}', 'text/css', 'Stylesheet', (DESIGN / name).read_text()))
        for address, size in fonts:
            entries.append(entry(address, 'font/woff2', 'Font', size=size))
        har = self.root / 'page.har'
        har.write_text(json.dumps({'log': {'version': '1.2', 'entries': entries}}))
        page = self.root / 'rendered.html'
        page.write_text(html)
        self.env.update(STUB_HAR=str(har), STUB_HTML=str(page), STUB_URL=url)
        run = self.start(url=url)
        self.assertEqual(self.run_cmd('capture')[0], 0)
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        evidence = (run / 'evidence.json').read_text()
        markdown = (Path(self.notes(run)['report_dir']) / 'evidence.md').read_text()
        for secret in SECRETS + CSS_SECRETS:
            self.assertNotIn(secret, evidence + markdown + out)
        return json.loads(evidence)['questions'].get('design-system', [])

    def test_custom_properties_become_design_tokens_by_group_never_by_value(self):
        items = self.items(stylesheets=['tokens.css'])
        tokens = {i['name']: i for i in items if i['kind'] == 'token'}
        summary = tokens['custom properties']
        self.assertEqual(summary['value'], '10 tokens (13 declarations), 6 used')
        self.assertEqual((summary['flags']['framework-internal'], summary['flags']['ungrouped']), (2, 3))
        self.assertEqual(summary['flags']['undeclared-uses'], 1)
        self.assertEqual(summary['flags']['themes'], ['[data-theme="dark"]', 'prefers-color-scheme: dark'])
        self.assertEqual(tokens['--color-*']['value'], '4 tokens')
        self.assertEqual(tokens['--color-*']['flags']['names'],
                         ['--color-primary', '--color-primary-dark', '--color-surface', '--color-text'])
        self.assertEqual((tokens['--space-*']['value'], tokens['--space-*']['flags']['used']), ('3 tokens', 2))
        self.assertNotIn('--font-*', tokens, 'a group needs two tokens')
        self.assertEqual(summary['source']['request'], 'GET https://shop.example/static/tokens.css')

    def test_the_palette_is_counted_by_distinct_color_and_marked_by_how_much_sits_in_tokens(self):
        palette = next(i for i in self.items(stylesheets=['tokens.css']) if i['kind'] == 'palette')
        self.assertEqual(palette['value'], '10 distinct colors')
        self.assertEqual(palette['flags']['formats'], 'hex 7, rgb 2, hsl 1')
        self.assertEqual(palette['flags']['in-tokens'], 7)
        self.assertEqual(palette['flags']['top'][0], '#00aa55 x2')
        self.assertLessEqual(len(palette['flags']['top']), 5)

    def test_breakpoints_and_media_features_come_from_the_media_queries(self):
        items = self.items(stylesheets=['tokens.css'])
        breakpoints = next(i for i in items if i['kind'] == 'breakpoints')
        self.assertEqual(breakpoints['value'], '640px, 768px, 1023px, 1024px, 1280px')
        self.assertEqual((breakpoints['flags']['min-width'], breakpoints['flags']['max-width']),
                         (['640px', '768px', '1024px', '1280px'], ['1023px']))
        self.assertEqual(breakpoints['flags']['queries'], 4)
        features = {i['name']: i['value'] for i in items if i['kind'] == 'media-feature'}
        self.assertEqual(features, {'prefers-color-scheme': '1 rule', 'prefers-reduced-motion': '1 rule'})

    FONTS = (('https://shop.example/static/fonts/inter-400.woff2?token=SECRET-FONT-TOKEN', 24000),
             ('https://shop.example/static/fonts/inter-700.woff2', 26000),
             ('https://fonts.gstatic.example/icons/materialicons.woff2', 128000),
             ('https://shop.example/static/fonts/extra.woff2', 9000))

    def test_font_faces_are_matched_to_the_font_files_the_page_loaded(self):
        items = self.items(stylesheets=['tokens.css', 'fonts.css'], fonts=self.FONTS)
        faces = {i['name']: i for i in items if i['kind'] == 'font'}
        inter = faces['Inter']
        self.assertEqual(inter['value'], '2 faces')
        self.assertEqual(inter['flags'], {'weights': ['400', '700'], 'formats': ['woff2', 'woff'], 'display': ['swap'],
                                          'files': ['inter-400.woff2', 'inter-700.woff2'], 'bytes': 50000,
                                          'host': 'first-party'})
        icons = faces['Material Icons']
        self.assertEqual((icons['flags']['host'], icons['flags']['files'], icons['flags']['bytes']),
                         ('fonts.gstatic.example', ['materialicons.woff2'], 128000))
        self.assertEqual(faces['Unloaded Sans']['flags']['loaded'], False)
        undeclared = next(i for i in items if i['kind'] == 'font-file')
        self.assertEqual((undeclared['name'], undeclared['value']), ('extra.woff2', 'first-party, 9000 bytes'))
        stack = next(i for i in items if i['kind'] == 'font-stack')
        self.assertEqual(stack['value'], 'Inter, system-ui, sans-serif')
        self.assertIn('Georgia, serif x1', stack['flags']['stacks'])

    def approaches(self, html):
        return {i['name']: i for i in self.items(html=html) if i['kind'] == 'css-approach'}

    def test_utility_classes_are_counted_by_share_variants_and_arbitrary_values(self):
        approaches = self.approaches('tailwind.html')
        utility = approaches['utility classes']
        self.assertEqual(utility['value'], '20 utility classes (95% of 21 class names)')
        self.assertEqual((utility['flags']['variants'], utility['flags']['arbitrary-values']), (3, 1))
        self.assertEqual(utility['flags']['examples'], ['antialiased', 'flex', 'items-center', 'justify-between', 'px-4'])
        self.assertEqual(utility['source'], {'load': 'first', 'file': 'rendered.html'})
        self.assertEqual(set(approaches), {'utility classes'}, 'hero-title is a plain name; the script text is no markup')

    def test_css_module_hashes_are_grouped_by_the_shape_of_their_names(self):
        modules = self.approaches('modules.html')['CSS modules']
        self.assertEqual(modules['value'], '5 hashed class names')
        self.assertEqual(modules['flags']['forms'], ['Name_local__hash x3', '_local_hash_n x2'])
        self.assertEqual(modules['flags']['examples'], ['Button_primary__3xK2a', 'Card_title__Zq9fR', 'styles_hero__1aB2c'])

    def test_css_in_js_is_told_by_class_signatures_and_style_tags(self):
        approaches = self.approaches('cssinjs.html')
        self.assertEqual({name: i['value'] for name, i in approaches.items()}, {
            'CSS-in-JS (Emotion)': '2 class names, 1 style tag',
            'CSS-in-JS (styled-components)': '1 class name, 1 style tag',
            'CSS-in-JS (styled-jsx)': '1 class name, 1 style tag'})

    def test_a_page_with_no_signature_has_plain_class_names(self):
        approaches = self.approaches('<html><body class="home page"><div class="hero"></div></body></html>')
        self.assertEqual(approaches['plain class names']['value'], '3 class names, no utility, module or CSS-in-JS signature')


if __name__ == '__main__':
    unittest.main()
