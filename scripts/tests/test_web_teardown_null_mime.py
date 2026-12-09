"""A HAR entry whose content type is null or missing reads as unknown in every question, through the commands."""
import unittest

from test_web_teardown_steps import Run, SITE

CORNERS = (None, 'missing')


def entry(path, kind, mime, method='GET', post=None, text='{}', status=200):
    content = {'size': 10, 'text': text}
    if mime != 'missing':
        content['mimeType'] = mime
    request = {'method': method, 'url': f'{SITE}{path}', 'headers': []}
    if post:
        request['postData'] = {'mimeType': None, 'text': post}
    response = {'status': status, 'headers': [], 'content': content}
    return {'_resourceType': kind, 'request': request, 'response': response}


class NullContentType(Run):
    def entries(self, mime):
        return [entry('/', 'Document', mime), entry('/app.js', 'Script', mime), entry('/api/items', 'Fetch', mime),
                entry('/api/save', 'XHR', mime, 'POST', '{"a": 1}'), entry('/a.png', 'Image', mime),
                entry('/site.css', 'Stylesheet', mime), entry('/f.woff2', 'Font', mime), entry('/data', 'Other', mime),
                entry('/en/messages.json', 'Other', mime), entry('/graphql', 'Fetch', mime, 'POST', '{"query": "{a}"}'),
                entry('/live.m3u8', 'Media', mime),
                entry('/untyped', '', mime),  # no resource type: the content type is all caching has to go on
                entry('/api/missing', 'Fetch', mime, text='{"error": 1}', status=404),
                entry('/api/form', 'XHR', mime, 'POST', 'a=1', text='a=1'),  # non-JSON bodies are read by their type
                entry('/api/plain', 'Fetch', mime, text='a=1')]

    def test_analyze_and_inspect_finish_on_each_kind_of_request(self):
        for mime in CORNERS:
            with self.subTest(mime=mime):
                self.har(*self.entries(mime))
                self.write('capture/p01/rendered.html', '<html><body><p>text</p></body></html>')
                status, _, err = self.command('analyze')
                self.assertEqual(status, 0, err)
                for view in ('anatomy', 'timeline', 'diff'):
                    self.command('inspect', view, 'p01')
                self.command('inspect', 'why', f'{SITE}/api/items')
                self.command('inspect', 'code', 'app.js', '--find', 'x')
                self.command('inspect', 'design')


if __name__ == '__main__':
    unittest.main()
