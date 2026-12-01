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
CSS_SECRETS = ('SECRET-CSS-COMMENT', 'SECRET-TOKEN-VALUE', 'SECRET-CONTENT-STRING', 'SECRET-FONT-TOKEN',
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
        html = (DESIGN / html).read_text() if (DESIGN / html).is_file() else html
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


if __name__ == '__main__':
    unittest.main()
