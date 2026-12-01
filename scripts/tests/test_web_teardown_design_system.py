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
        self.assertEqual(summary['value'], '11 tokens (14 declarations), 6 used')
        self.assertEqual((summary['flags']['framework-internal'], summary['flags']['ungrouped']), (2, 4))
        self.assertEqual((summary['flags']['undeclared-uses'], summary['flags']['groups']), (1, 2))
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
        self.assertEqual(faces['Inter Fallback']['flags'], {'weights': ['400'], 'local': True},
                         'a face of local() fonts loads no file, so it is not "unloaded"')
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

    def test_component_libraries_are_told_by_class_and_attribute_markers(self):
        libraries = [i for i in self.items(html='libs.html') if i['kind'] == 'component-library']
        self.assertEqual([(i['name'], i['value']) for i in libraries], [
            ('Bootstrap', '5 class names'), ('Ant Design', '3 class names'), ('Material UI', '3 class names'),
            ('Chakra UI', '2 class names'), ('Radix UI', '2 attributes'), ('Headless UI', '1 attribute'),
            ('Mantine', '1 class name')])
        self.assertEqual(libraries[2]['flags']['examples'], ['MuiButton-root', 'MuiButton-contained', 'MuiTypography-body1'])
        self.assertEqual(libraries[0]['source'], {'load': 'first', 'file': 'rendered.html'})

    def test_the_fingerprints_ui_and_font_categories_are_listed_from_the_stack_evidence(self):
        frameworks = {i['name']: i for i in self.items(html='libs.html') if i['kind'] == 'framework'}
        self.assertEqual(set(frameworks), {'Utility CSS', 'Fancy Fonts'}, 'only the design categories, no servers')
        self.assertEqual((frameworks['Utility CSS']['value'], frameworks['Utility CSS']['flags']['categories']),
                         ('1', ['UI frameworks']))
        self.assertEqual(frameworks['Fancy Fonts']['flags']['categories'], ['Font scripts'])
        self.assertEqual(frameworks['Fancy Fonts']['flags']['in'], 'stack-and-hosting')

    def test_icon_sets_come_from_class_names_icon_fonts_and_svg(self):
        icons = {i['name']: i for i in self.items(html='icons.html', stylesheets=['fonts.css'], fonts=self.FONTS)
                 if i['kind'] == 'icon-set'}
        self.assertEqual({name: i['value'] for name, i in icons.items()}, {
            'Font Awesome': '4 class names', 'Material Icons': '1 class name', 'Bootstrap Icons': '2 class names',
            'Lucide': '2 class names', 'inline SVG': '5 svg elements',
            'SVG sprite': '2 symbols, 2 uses (1 external)'})
        self.assertEqual(icons['Material Icons']['flags']['font'], 'Material Icons')
        self.assertEqual(icons['Lucide']['flags']['delivery'], 'inline SVG')
        self.assertNotIn('font', icons['Font Awesome']['flags'])

    def test_an_icon_font_with_no_class_names_on_the_page_is_still_an_icon_set(self):
        icons = {i['name']: i['value'] for i in self.items(stylesheets=['fonts.css']) if i['kind'] == 'icon-set'}
        self.assertEqual(icons, {'Material Icons': 'icon font, no class names on the page'})

    def test_stylesheets_are_counted_with_their_size_and_inline_blocks(self):
        sheets = next(i for i in self.items(html='cssinjs.html', stylesheets=['tokens.css', 'fonts.css'])
                      if i['kind'] == 'stylesheets')
        size = sum(len((DESIGN / name).read_text()) for name in ('tokens.css', 'fonts.css'))
        self.assertEqual(sheets['value'], f'2 files, {size} bytes')
        self.assertEqual(sheets['flags'], {'inline-blocks': 3})


class StyledSite:
    """A local site: utility-class markup, a stylesheet with tokens, a font face and breakpoints, and the font file."""

    PAGE = (b'<!DOCTYPE html><html lang="en"><head><link rel="stylesheet" href="/app.css"></head>'
            b'<body class="antialiased"><header class="flex items-center justify-between px-4 py-2 bg-white shadow-md md:px-8">'
            b'<a class="text-sm font-medium text-gray-700 hover:text-blue-600" href="/">Home</a></header>'
            b'<div class="w-[300px] mx-auto rounded-lg border border-gray-200 p-4 lg:w-1/2">card</div>'
            b'<button class="MuiButton-root">Buy</button></body></html>')
    CSS = (b':root { --color-primary: #0a5; --color-text: #111; --space-1: 4px; --space-2: 8px; '
           b'--api-key: SECRET-TOKEN-VALUE; }\n'
           b'@font-face { font-family: "Inter"; font-weight: 400; src: url(/inter.woff2?token=SECRET-FONT-TOKEN) format("woff2"); }\n'
           b'body { color: var(--color-text); font-family: Inter, sans-serif; }\n'
           b'.banner::after { content: "SECRET-CONTENT-STRING"; }\n'
           b'@media (min-width: 640px) { body { padding: var(--space-2); } }\n')
    FONT = b'wOF2' + bytes(200)

    def __init__(self):
        site = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                path = self.path.split('?')[0]
                found = {'/': ('text/html; charset=utf-8', site.PAGE), '/app.css': ('text/css', site.CSS),
                         '/inter.woff2': ('font/woff2', site.FONT)}.get(path)
                self.send_response(200 if found else 404)
                if found:
                    self.send_header('Content-Type', found[0])
                self.end_headers()
                if found:
                    self.wfile.write(found[1])

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.httpd.server_address[1]}'

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@unittest.skipUnless(TOOLS, 'needs the pinned tools: web-teardown tools install, or WEB_TEARDOWN_TEST_TOOLS')
class DesignSystemEndToEndTest(Teardown):
    """A real run with the pinned agent-browser and Chrome for Testing against a local styled site."""

    def setUp(self):
        super().setUp()
        self.tools.parent.mkdir(parents=True)
        self.tools.symlink_to(TOOLS, target_is_directory=True)
        self.site = StyledSite()
        self.addCleanup(self.site.close)

    def test_the_stylesheet_font_and_class_names_of_a_local_site_become_evidence(self):
        self.assertEqual(self.run_cmd('start', self.site.url + '/')[0], 0)
        run = self.state / 'runs' / (self.state / 'current').read_text().strip()
        self.addCleanup(self.run_cmd, 'end')
        for args in (('capture',), ('analyze',)):
            code, out, err = self.run_cmd(*args)
            self.assertEqual(code, 0, out + err)
        evidence = (run / 'evidence.json').read_text()
        markdown = (Path(self.notes(run)['report_dir']) / 'evidence.md').read_text()
        for secret in CSS_SECRETS:
            self.assertNotIn(secret, evidence + markdown + out)
        items = json.loads(evidence)['questions']['design-system']
        by_kind = {(i['kind'], i['name']): i for i in items}
        self.assertEqual(by_kind['token', 'custom properties']['value'], '5 tokens (5 declarations), 2 used')
        self.assertEqual(by_kind['font', 'Inter']['flags']['files'], ['inter.woff2'])
        self.assertEqual(by_kind['breakpoints', 'media queries']['value'], '640px')
        self.assertEqual(by_kind['css-approach', 'utility classes']['flags']['arbitrary-values'], 1)
        self.assertEqual(by_kind['component-library', 'Material UI']['value'], '1 class name')
        self.assertEqual(self.run_cmd('end')[0], 0)


if __name__ == '__main__':
    unittest.main()
