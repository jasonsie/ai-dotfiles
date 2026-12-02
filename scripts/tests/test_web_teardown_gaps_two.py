"""web-teardown: the gaps the second walkthroughs found (ticket #183), tested through the command.

Recordings are built here or sit under fixtures/web-teardown/gaps-two/, so each expected value is
written beside what produces it.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_gaps_two.py' -v
"""
import json
import unittest

from test_web_teardown_gaps import SHOP, Gaps, entry, har

SECRETS = ('SECRET-TWO-QUERY', 'SECRET-TWO-BODY', 'SECRET-TWO-BEARER', 'SECRET-TWO-KEY', 'SECRET-TWO-COOKIE')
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


if __name__ == '__main__':
    unittest.main()
