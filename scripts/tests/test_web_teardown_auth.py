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


class CaptureStorageTest(Teardown):
    """capture keeps each page's cookie jar and storage dumps in the private folder, values and all."""

    def test_a_page_keeps_its_local_and_session_storage(self):
        script = self.root / 'storage-script.json'
        script.write_text(json.dumps({'storage local': [{'data': {'auth_token': 'SECRET-STORED-TOKEN'}}],
                                      'storage session': [{'data': {'flash': 'SECRET-FLASH'}}]}))
        self.env.update(STUB_HAR=str(AUTH / 'oauth/first.har'), STUB_HTML=str(AUTH / 'oauth/rendered.html'),
                        STUB_SCRIPT=str(script), STUB_URL=LOGIN_URL)
        run = self.start(url='https://shop.example/account')
        code, out, err = self.run_cmd('capture')
        self.assertEqual(code, 0, out + err)
        storage = json.loads((run / 'capture/p01/storage.json').read_text())
        self.assertEqual(storage, {'local': {'auth_token': 'SECRET-STORED-TOKEN'}, 'session': {'flash': 'SECRET-FLASH'}})
        pages = json.loads((run / 'capture/pages.json').read_text())
        self.assertIn('storage.json', pages[0]['files'])
        self.assertNotIn('SECRET-STORED-TOKEN', out)


class SignInOptionTest(SignIn):
    """`start --sign-in`: a visible browser on the run's fresh profile, the owner signs in, `end` deletes the session."""

    def test_start_with_sign_in_opens_a_visible_browser_and_plans_the_sign_in_journey(self):
        self.install_tools()
        code, out, err = self.run_cmd('start', 'https://shop.example/', '--sign-in', '--journey', 'checkout')
        self.assertEqual(code, 0, out + err)
        run = self.state / 'runs' / (self.state / 'current').read_text().strip()
        notes = self.notes(run)
        self.assertEqual((notes['sign_in'], notes['headed'], notes['signed_in']), (True, True, False))
        self.assertEqual(notes['planned_journeys'], ['sign-in', 'checkout'])
        self.assertIn('the owner signs in', out)
        self.assertIn('never types or reads the password', out)
        self.assertIn('test account', out)

    def test_a_run_without_the_option_says_nothing_of_signing_in(self):
        run = self.start()
        self.assertEqual((self.notes(run)['sign_in'], self.notes(run)['headed']), (False, False))

    def test_the_run_is_signed_in_once_the_owner_step_leaves_a_session(self):
        run = self.sign_in('--sign-in')
        self.assertTrue(self.notes(run)['signed_in'])
        self.assertEqual(self.run_cmd('analyze')[0], 0)
        self.assertTrue(json.loads((run / 'evidence.json').read_text())['run']['signed_in'])

    def test_an_agent_step_does_not_sign_the_run_in(self):
        run = self.start('--sign-in')
        self.assertEqual(self.run_cmd('journey', 'sign-in')[0], 0)
        self.assertEqual(self.run_cmd('step', 'begin', 'look around')[0], 0)
        self.assertEqual(self.run_cmd('step', 'end')[0], 0)
        self.assertFalse(self.notes(run)['signed_in'])

    def test_end_deletes_the_session(self):
        run = self.sign_in('--sign-in')
        (run / 'browser/profile/Default').mkdir(parents=True)
        (run / 'browser/profile/Default/Cookies').write_text('SECRET-SESSION-ON-DISK')
        self.assertEqual(self.run_cmd('end')[0], 0)
        self.assertFalse((run / 'browser/profile').exists())
        self.assertFalse((run / 'browser/sockets').exists())


if __name__ == '__main__':
    unittest.main()
