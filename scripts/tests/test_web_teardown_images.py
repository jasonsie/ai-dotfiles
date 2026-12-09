"""Image facts through `web-teardown analyze`: a hand-written page snapshot, recording and recorder log."""
import json
import sys
import unittest

from support import ROOT
from test_web_teardown_steps import Run, SITE

sys.path.insert(0, str(ROOT / 'skills/web-teardown/scripts'))
from teardown.questions import images  # noqa: E402

RENDERED = '''<html><head><img src="in-head.png"></head><body>
<img src="/a.webp?token=FIXTURE-TOKEN" loading="lazy" decoding="async" width="200" height="100" alt="FIXTURE-ALT"
     srcset="/a-1x.webp 1x, /a-2x.webp 2x" sizes="(max-width: 600px) 100vw, 200px">
<div style="background-color: #a1b2c3"><img src="/b.webp" loading="lazy" fetchpriority="high"></div>
<img src="/c.jpg" style="background: rgb(1, 2, 3)">
<img src="data:image/gif;base64,R0lGODlh">
<img src="/d.jpg" style="background: none">
<div style="color: red; background-color: transparent"><img src="/e.jpg"></div>
<img src="/f.jpg" style="background: NONE; border: 0">
</body></html>'''


def response(path, mime, kind='Image', status=200):
    return {'_resourceType': kind, 'request': {'method': 'GET', 'url': f'{SITE}{path}', 'headers': []},
            'response': {'status': status, 'headers': [], 'content': {'mimeType': mime, 'size': 10}}}


class ImageFacts(Run):
    def test_the_body_images_attributes_are_counted(self):
        self.write('capture/p01/rendered.html', RENDERED)
        [found] = self.evidence('rendering', 'images')
        self.assertEqual(found['value'], '7 images in the body of the rendered page')
        self.assertEqual(found['flags'], {
            'loading': ['lazy 2', 'unset 5'], 'decoding': ['async 1', 'unset 6'],
            'fetchpriority': ['high 1', 'unset 6'], 'srcset': 1, 'sizes': 1, 'width and height': 1,
            'placeholder colour': 2})
        self.assertNotIn('FIXTURE', json.dumps(found))

    def test_each_image_responses_content_type_is_counted(self):
        self.har(response('/a.webp', 'image/webp'), response('/b.webp', 'image/webp'),
                 response('/c.jpg', 'image/avif'), response('/icon', 'image/svg+xml; charset=utf-8', kind='Other'),
                 response('/gone.png', 'text/html', status=404), response('/app.js', 'text/javascript', kind='Script'))
        [found] = self.evidence('rendering', 'image-types')
        self.assertEqual(found['value'], '5 image responses: image/webp 2, image/avif 1, image/svg+xml 1, text/html 1')

    def test_an_image_response_whose_content_type_is_null_is_counted_as_such(self):
        # read through the module: other questions, older than this one, do not read a null type yet
        added = []
        recording = {'log': {'entries': [response('/a.webp', None), response('/b.webp', 'image/webp'),
                                         response('/api', None, kind='Fetch')]}}
        images.analyze({'page': 'p01'}, {'har': recording}, type('Evidence', (), {
            'add': lambda self, question, **item: added.append(item)})())
        self.assertEqual([item['value'] for item in added if item['kind'] == 'image-types'],
                         ['2 image responses: no content type 1, image/webp 1'])

    def test_the_largest_contentful_paint_element_is_named(self):
        self.har(response('/hero.jpg?token=FIXTURE-TOKEN', 'image/avif'))
        self.write('capture/p01/page-log.json', {'lcp': {
            'tag': 'img', 'id': 'hero', 'class': 'wide', 'url': f'{SITE}/hero.jpg?token=FIXTURE-TOKEN', 'at': 840,
            'area': 120000, 'loading': 'lazy', 'fetchpriority': ''}})
        [found] = self.evidence('rendering', 'lcp-element')
        self.assertEqual(found['name'], 'img#hero')
        self.assertEqual(found['value'], f'img#hero ({SITE}/hero.jpg?token=<redacted>), painted at 840 ms')
        self.assertEqual(found['flags'], {'class': 'wide', 'content type': 'image/avif', 'loading': 'lazy'})
        self.assertNotIn('FIXTURE', json.dumps(found))

    def test_a_text_block_can_be_the_largest_paint(self):
        self.write('capture/p01/page-log.json', {'lcp': {'tag': 'h1', 'id': '', 'class': '', 'url': '', 'at': 90}})
        [found] = self.evidence('rendering', 'lcp-element')
        self.assertEqual(found['value'], 'h1, painted at 90 ms')

    def test_a_page_without_images_or_a_recorded_paint_adds_nothing(self):
        self.write('capture/p01/rendered.html', '<html><body><p>text</p></body></html>')
        self.assertEqual([item['kind'] for item in self.evidence('rendering')
                          if item['kind'].startswith(('image', 'lcp'))], [])


if __name__ == '__main__':
    unittest.main()
