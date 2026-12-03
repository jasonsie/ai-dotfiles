"""web-teardown: wrong or leaking output the validation runs found (ticket #190), tested through the
command as the rest are.

Recordings are built here, entry by entry, so each expected value stands beside what produces it.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_fix_output.py' -v
"""
import json
from pathlib import Path
import unittest

from test_web_teardown import FIXTURES
from test_web_teardown_gaps import Gaps, entry, har

FIXED = FIXTURES / 'fix-output'
SITE = 'https://fix.example'


def page(body, head=''):
    return f'<!DOCTYPE html><html lang="en"><head><title>T</title>{head}</head><body>{body}</body></html>'


class FixOutput(Gaps):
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

    def items(self, question, kind, name=None):
        return [item for item in self.data['questions'].get(question, [])
                if item['kind'] == kind and (name is None or item['name'] == name)]

    def one(self, question, kind, name=None):
        found = self.items(question, kind, name)
        self.assertEqual(len(found), 1, found)
        return found[0]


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
