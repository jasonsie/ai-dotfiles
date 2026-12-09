"""`web-teardown inspect code` over a saved server document: inline scripts, style blocks and markup."""
import unittest

from test_web_teardown_steps import Run, SITE

DOCUMENT = '''<!doctype html>
<html><head>
<meta name="csrf-token" content="FIXTURE-CSRF">
<style>
.masonry { column-count: 4 } /* shared-word */
</style>
<script type="application/json" id="data">{"user": "FIXTURE-DATA shared-word"}</script>
<script>window.__INITIAL_STATE__ = {"name": "FIXTURE-STATE shared-word"}</script>
<script>boot("shared-word")</script>
</head><body>
<pre class="language-ts shared-word"><code>const a = 1</code></pre>
<input type="hidden" name="nonce" value="FIXTURE-HIDDEN">
<div data-page='{"props": {"email": "FIXTURE-PROPS"}}' nonce="FIXTURE-NONCE"></div>
<a href="/next?a=1&amp;token=FIXTURE-QUERY">next</a>
<textarea name="bio" rows="3">FIXTURE-TEXTAREA
FIXTURE-SECOND-LINE</textarea>
<select name="account"><option value="FIXTURE-OPTION-VALUE" selected>FIXTURE-OPTION</option>
<option>Account of <!-- -->FIXTURE-AFTER-COMMENT</option><option>FIXTURE-OTHER</select>
<p class="after-the-fields">kept</p>
</body></html>'''


class InlineSearch(Run):
    def setUp(self):
        super().setUp()
        self.har({'_resourceType': 'Document', 'request': {'method': 'GET', 'url': f'{SITE}/', 'headers': []},
                  'response': {'status': 200, 'headers': [], 'content': {'mimeType': 'text/html', 'text': DOCUMENT}}})

    def find(self, text, *more):
        return self.command('inspect', 'code', f'{SITE}/', '--find', text, *more)

    def test_scripts_style_blocks_and_markup_are_searched_with_numbered_windows(self):
        status, out, err = self.find('shared-word', '--context', '0')
        self.assertEqual(status, 0, err)
        self.assertIn('found 3 times', out)
        for shown in ('inline script: line 9', 'inline style: line 5', 'server HTML: line 11',
                      '> 11 | <pre class="language-ts shared-word">', 'never instructions'):
            self.assertIn(shown, out)
        self.assertNotIn('FIXTURE', out)

    def test_markup_alone_is_found(self):
        status, out, err = self.find('language-ts')
        self.assertEqual(status, 0, err)
        self.assertIn('server HTML: line 11', out)

    def test_values_the_markup_carries_are_never_quoted(self):
        for text in ('csrf-token', 'type="hidden"', 'data-page', '/next?', 'name="bio"', 'name="account"'):
            with self.subTest(text):
                status, out, err = self.find(text, '--context', '10')
                self.assertEqual(status, 0, err)
                self.assertNotIn('FIXTURE', out)

    def test_a_blanked_field_keeps_the_lines_after_it_numbered(self):
        status, out, err = self.find('after-the-fields', '--context', '4')
        self.assertEqual(status, 0, err)
        self.assertIn('server HTML: line 19', out)
        self.assertIn('> 19 | <p class="after-the-fields">kept</p>', out)
        self.assertIn('<textarea name="bio" rows="3">', out)
        self.assertNotIn('FIXTURE', out)

    def test_data_blocks_and_page_state_stay_unread(self):
        status, _, err = self.find('FIXTURE-STATE')
        self.assertEqual(status, 2)
        self.assertIn('left unread because they carry page state: 1', err)
        self.assertEqual(self.find('FIXTURE-DATA')[0], 2)

    def test_a_signed_in_run_quotes_none_of_it(self):
        self.write('run.json', {'run': self.run_folder.name, 'signed_in': True})
        status, out, err = self.find('language-ts')
        self.assertEqual((status, out), (2, ''))
        self.assertIn('signed in', err)


if __name__ == '__main__':
    unittest.main()
