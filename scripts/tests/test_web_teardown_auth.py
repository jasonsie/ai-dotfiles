"""web-teardown: signed-in runs and the authentication answer, tested through the command (ticket #151).

Fixtures under fixtures/web-teardown/auth/ plant SECRET-... values (a typed password, tokens, cookie
values, JWT claims and signatures) that no file the run writes for the report, and no output, may hold.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_auth.py' -v
"""
import json
from pathlib import Path
import unittest

from test_web_teardown import FIXTURES, Teardown

AUTH = FIXTURES / 'auth'


class ScrubTest(Teardown):
    """A typed password never rests on disk, not even in the run's private folder."""

    def capture_typed(self):
        self.env.update(STUB_HAR=str(AUTH / 'typed/first.har'), STUB_HTML=str(FIXTURES / 'bare/rendered.html'),
                        STUB_URL='https://shop.example/login')
        run = self.start(url='https://shop.example/login')
        code, out, err = self.run_cmd('capture')
        self.assertEqual(code, 0, out + err)
        return run

    def test_the_raw_har_keeps_no_typed_password_but_keeps_the_field_names(self):
        run = self.capture_typed()
        raw = (run / 'capture/p01/first.har').read_text()
        for secret in ('SECRET-FORM-PASSWORD', 'SECRET-JSON-PASSWORD', 'SECRET-JSON-PIN', 'SECRET-MULTIPART-PASSWORD',
                       'SECRET-QUERY-PASSWORD'):
            self.assertNotIn(secret, raw)
        entries = json.loads(raw)['log']['entries']
        form = entries[1]['request']['postData']
        self.assertIn('password=', form['text'])
        self.assertIn('email=owner%40example.com', form['text'], 'what is not a password stays')
        self.assertEqual([p['value'] for p in form['params']], ['owner@example.com', '<redacted>'])
        self.assertEqual(json.loads(entries[2]['request']['postData']['text'])['email'], 'owner@example.com')
        self.assertIn('passwd', [q['name'] for q in entries[4]['request']['queryString']])


if __name__ == '__main__':
    unittest.main()
