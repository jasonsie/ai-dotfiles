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
LOGIN_URL = 'https://shop.eu.auth0.com/u/login?state=SECRET-LOGIN-STATE'


class SignIn(Teardown):
    """A run on https://shop.example/account whose owner signs in at the identity provider (scripted answers)."""

    def sign_in(self, *start_args):
        self.env.update(STUB_HAR=str(AUTH / 'oauth/first.har'), STUB_HTML=str(AUTH / 'oauth/rendered.html'), STUB_URL=LOGIN_URL,
                        STUB_COOKIES=str(AUTH / 'oauth/cookies.json'))
        run = self.start(*start_args, url='https://shop.example/account')
        code, out, err = self.run_cmd('capture')
        self.assertEqual(code, 0, out + err)
        self.env['STUB_SCRIPT'] = str(AUTH / 'signin/script.json')
        for args in (('journey', 'sign-in'), ('step', 'begin', 'the owner signs in', '--by', 'owner'), ('step', 'end'),
                     ('step', 'begin', 'the agent opens the account page'), ('step', 'end')):
            code, out, err = self.run_cmd(*args)
            self.assertEqual(code, 0, out + err)
        return run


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


class SignInStepTest(SignIn):
    """What a step keeps of the owner's sign-in: its requests without the password, its jar and storage."""

    def test_a_step_keeps_no_typed_password_in_its_request_log(self):
        run = self.sign_in('--headed')
        log = (run / 'capture/journeys/j01/s01/requests.json').read_text()
        self.assertNotIn('SECRET-TYPED-PASSWORD', log)
        self.assertIn('password=<redacted>', log)
        self.assertIn('username=owner%40example.com', log, 'what is not a password stays')

    def test_a_step_keeps_the_cookie_jar_and_storage_dumps_privately(self):
        run = self.sign_in('--headed')
        folder = run / 'capture/journeys/j01/s01'
        self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
        jar = json.loads((folder / 'cookies.json').read_text())
        self.assertEqual([c['name'] for c in jar], ['session', 'auth_jwt', '__Host-csrf', '_ga'])
        storage = json.loads((folder / 'storage.json').read_text())
        self.assertEqual(sorted(storage['local']), ['access_token', 'refresh_token', 'theme'])
        self.assertEqual(sorted(storage['session']), ['oidc.user'])


if __name__ == '__main__':
    unittest.main()
