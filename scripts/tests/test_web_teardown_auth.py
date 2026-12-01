"""web-teardown: signed-in runs and the authentication answer, tested through the command (ticket #151).

Fixtures under fixtures/web-teardown/auth/ plant SECRET-... values (a typed password, tokens, cookie
values, JWT claims and signatures) that no file the run writes for the report, and no output, may hold.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_auth.py' -v
"""
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import threading
import unittest

from test_web_teardown import FIXTURES, TOOLS, Teardown

AUTH = FIXTURES / 'auth'
LOGIN_URL = 'https://shop.eu.auth0.com/u/login?state=SECRET-LOGIN-STATE'


def planted():
    """Every secret the fixtures plant: SECRET-... words, each JWT whole and in parts, and the numbers in its claims."""
    found = set()
    for path in AUTH.rglob('*'):
        found |= set(re.findall(r'SECRET-[A-Z0-9-]+', path.read_text())) if path.is_file() else set()
    for token in json.loads((AUTH / 'tokens.json').read_text()).values():
        found |= {token, *token.split('.')}
        for part in token.split('.')[:2]:
            claims = json.loads(base64.urlsafe_b64decode(part + '=' * (-len(part) % 4)))
            found |= {str(value) for value in claims.values() if isinstance(value, int)}
    return found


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

    def test_the_second_loads_recording_is_scrubbed_too(self):
        run = self.capture_typed()
        second = (run / 'capture/p01/second.har').read_text()
        self.assertIn('password=', second, 'the second load was recorded')
        for secret in ('SECRET-FORM-PASSWORD', 'SECRET-JSON-PASSWORD', 'SECRET-MULTIPART-PASSWORD', 'SECRET-QUERY-PASSWORD'):
            self.assertNotIn(secret, second)


class AddressTest(Teardown):
    """A page that ends at an identity provider's authorization address: what that address carries never shows."""

    def test_the_run_summary_redacts_the_protocol_values_in_a_final_address(self):
        address = ('https://login.example/authorize?response_type=code&client_id=SECRET-FINAL-CLIENT&code_challenge=SECRET-FINAL-CHALLENGE'
                   '&code_challenge_method=S256&code_verifier=SECRET-FINAL-VERIFIER&login_hint=SECRET-FINAL-HINT%40example.com'
                   '&client-request-id=SECRET-FINAL-REQUEST&SAMLRequest=SECRET-FINAL-SAML&RelayState=SECRET-FINAL-RELAY')
        self.env.update(STUB_HAR=str(FIXTURES / 'bare/first.har'), STUB_HTML=str(FIXTURES / 'bare/rendered.html'), STUB_URL=address)
        run = self.start(url='https://shop.example/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        written = (run / 'evidence.json').read_text() + (Path(self.notes(run)['report_dir']) / 'evidence.md').read_text() + out
        self.assertNotIn('SECRET-FINAL', written)
        self.assertIn('response_type=code', written, 'the protocol constants stay')
        self.assertIn('code_challenge_method=S256', written)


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


class AuthenticationTest(SignIn):
    """The authentication answer from a baseline pass and a signed-in journey; no value ever leaves."""

    def analyzed(self):
        run = self.sign_in('--sign-in')
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        report = Path(self.notes(run)['report_dir'])
        written = (run / 'evidence.json').read_text() + (report / 'evidence.md').read_text() + out + err
        for secret in planted():
            self.assertNotIn(secret, written)
        return json.loads((run / 'evidence.json').read_text())['questions']['authentication']

    def kind(self, items, kind):
        return {i['name']: i for i in items if i['kind'] == kind}

    def test_where_the_session_lives(self):
        items = self.analyzed()
        cookies = self.kind(items, 'session-cookie')
        self.assertEqual(sorted(cookies), ['auth0', 'auth_jwt', 'session'], 'not the analytics or CSRF cookies')
        session = cookies['session']
        self.assertEqual((session['flags']['httponly'], session['flags']['secure'], session['flags']['samesite']), (True, True, 'Lax'))
        self.assertEqual((session['flags']['holds'], session['flags']['party']), ('opaque', 'first-party'))
        self.assertEqual((cookies['auth_jwt']['flags']['holds'], cookies['auth_jwt']['flags']['httponly']), ('JWT', False))
        self.assertEqual(cookies['auth0']['flags']['party'], 'identity provider')
        stored = self.kind(items, 'token-storage')
        self.assertEqual(sorted(stored), ['localStorage access_token', 'localStorage refresh_token', 'sessionStorage oidc.user'])
        self.assertEqual(stored['localStorage access_token']['value'], 'JWT')
        self.assertEqual(stored['localStorage refresh_token']['value'], 'opaque string')
        self.assertEqual(stored['sessionStorage oidc.user']['value'], 'JSON {id_token: string, expires_at: number, profile: {sub: string}} with a JWT')
        self.assertTrue(stored['localStorage access_token']['flags']['script-readable'])
        bearer = self.kind(items, 'bearer-header')['Authorization']
        self.assertEqual(bearer['value'], 'Bearer (JWT)')
        self.assertEqual((bearer['flags']['requests'], bearer['flags']['hosts']), (3, ['api.shop.example']))
        summary = self.kind(items, 'session')['session']
        for part in ('cookie session', 'localStorage access_token', 'Authorization: Bearer'):
            self.assertIn(part, summary['value'])
        self.assertIn('token readable by scripts: localStorage access_token', summary['flags']['risks'])
        self.assertIn('session cookie auth_jwt is not HttpOnly', summary['flags']['risks'])

    def test_a_jwt_is_cut_to_its_header_and_claim_names_with_value_types(self):
        jwts = self.kind(self.analyzed(), 'jwt')
        self.assertEqual(sorted(jwts), ['Authorization header', 'cookie auth_jwt', 'localStorage access_token',
                                        'response body token (POST /api/auth/login)', 'sessionStorage oidc.user'])
        access = jwts['localStorage access_token']
        self.assertEqual(access['value'], 'header {alg: string, typ: string, kid: string}; claims {sub: string, email: string, iss: string, '
                         'aud: string, iat: number, exp: number, roles: [string], https://shop.example/claims/tenant: string}')
        self.assertEqual((access['flags']['alg'], access['flags']['lifetime'], access['flags']['signature']), ('RS256', '1 hour', 'dropped'))
        self.assertEqual(jwts['sessionStorage oidc.user']['flags']['alg'], 'HS256')
        self.assertEqual(jwts['sessionStorage oidc.user']['flags']['lifetime'], '1 day')
        self.assertEqual(jwts['cookie auth_jwt']['flags']['lifetime'], '15 min')

    def test_the_sign_in_protocol_its_pkce_and_its_identity_provider(self):
        items = self.analyzed()
        protocols = self.kind(items, 'protocol')
        self.assertEqual(sorted(protocols), ['OpenID Connect via Auth0', 'OpenID Connect via Google'])
        auth0 = protocols['OpenID Connect via Auth0']
        self.assertEqual(auth0['value'], 'authorization code flow with PKCE (S256), sign-in at shop.eu.auth0.com')
        flags = auth0['flags']
        self.assertEqual((flags['provider'], flags['flow'], flags['pkce'], flags['redirect']),
                         ('shop.eu.auth0.com', 'authorization code', 'S256', 'shop.example/callback'))
        self.assertEqual(flags['scope'], ['openid', 'profile', 'email', 'offline_access'])
        self.assertEqual((flags['state'], flags['nonce'], flags['client id'], flags['audience']), (True, True, 'sent', True))
        self.assertNotIn('code_challenge=SECRET', auth0['source']['request'])
        self.assertIn('response_type=code', auth0['source']['request'])
        google = protocols['OpenID Connect via Google']
        self.assertEqual(google['value'], 'authorization code flow, sign-in at accounts.google.com')
        self.assertEqual((google['flags']['seen'], google['flags'].get('pkce')), ('link on the page', None))
        providers = self.kind(items, 'identity-provider')
        self.assertEqual((providers['shop.eu.auth0.com']['value'], providers['shop.eu.auth0.com']['flags']['role']),
                         ('Auth0', ['authorization endpoint', 'token endpoint']))
        self.assertEqual((providers['accounts.google.com']['value'], providers['accounts.google.com']['flags']['role']),
                         ('Google', ['link on the page']))

    def test_the_token_request_names_its_grant_and_how_the_client_proves_itself(self):
        token = self.kind(self.analyzed(), 'token-request')['POST shop.eu.auth0.com/oauth/token']
        flags = token['flags']
        self.assertEqual((flags['grant'], flags['pkce verifier sent'], flags['client authentication']),
                         ('authorization_code', True, 'none (public client)'))
        self.assertEqual(flags['fields'], ['grant_type', 'client_id', 'code', 'code_verifier', 'redirect_uri'])

    def test_token_refresh_calls_and_where_the_refresh_token_travels(self):
        refresh = self.kind(self.analyzed(), 'refresh')
        self.assertEqual(sorted(refresh), ['POST /api/auth/refresh', 'POST shop.eu.auth0.com/oauth/token'])
        oauth = refresh['POST shop.eu.auth0.com/oauth/token']
        self.assertEqual(oauth['value'], 'refresh token in the request body (grant_type refresh_token)')
        self.assertEqual((oauth['flags']['credential'], oauth['flags']['calls'], oauth['flags']['status']), ('body', 1, [200]))
        self.assertEqual(oauth['flags']['fields'], ['grant_type', 'client_id', 'refresh_token'])
        first_party = refresh['POST /api/auth/refresh']
        self.assertEqual(first_party['value'], 'no token in the request: the cookies carry it (inferred)')
        self.assertEqual(first_party['flags']['credential'], 'cookie')

    def test_csrf_protection_by_mechanism_and_by_coverage(self):
        csrf = self.kind(self.analyzed(), 'csrf')
        self.assertEqual(sorted(csrf), ['cookie __Host-csrf', 'form field _csrf', 'header X-CSRF-Token', 'meta csrf-token', 'protection'])
        self.assertEqual(csrf['header X-CSRF-Token']['flags']['requests'], 1)
        cookie = csrf['cookie __Host-csrf']['flags']
        self.assertEqual((cookie['httponly'], cookie['samesite'], cookie['secure']), (False, 'Strict', True))
        protection = csrf['protection']
        self.assertEqual(protection['value'], 'token in header X-CSRF-Token, cookie __Host-csrf, meta csrf-token, form field _csrf; '
                         '1 of 5 state-changing requests carried one')
        flags = protection['flags']
        self.assertEqual((flags['state-changing requests'], flags['with a token'], flags['with a bearer token instead'], flags['neither']),
                         (5, 1, 1, 3))
        self.assertEqual(flags['session cookie samesite'], ['session=Lax', 'auth_jwt=Strict'])

    def test_the_sign_in_form_by_its_field_names_and_types(self):
        form = self.kind(self.analyzed(), 'form')['POST shop.eu.auth0.com/u/login']
        self.assertEqual(form['value'], 'state (hidden), _csrf (hidden), username (email), password (password), action (submit)')
        flags = form['flags']
        self.assertEqual((flags['password field'], flags['autocomplete'], flags['hidden']),
                         (True, ['username', 'current-password'], ['state', '_csrf']))
        self.assertEqual(form['source'], {'load': 'first', 'file': 'rendered.html'})

    def test_the_sign_in_sequence_hop_by_hop(self):
        hops = [i for i in self.analyzed() if i['kind'] == 'hop']
        self.assertEqual([(h['name'], h['value']) for h in hops], [
            ('1. GET shop.eu.auth0.com/u/login', 'page load'),
            ('2. POST shop.eu.auth0.com/u/login', 'credentials submitted'),
            ('3. GET shop.eu.auth0.com/authorize/resume', 'redirect'),
            ('4. GET shop.example/callback', 'authorization callback'),
            ('5. GET shop.example/account', 'page load'),
            ('6. POST shop.eu.auth0.com/oauth/token', 'token request (authorization_code)'),
            ('7. GET api.shop.example/v1/me', 'API call'),
            ('8. POST api.shop.example/v1/profile', 'API call'),
            ('9. POST api.shop.example/v1/orders', 'API call'),
            ('10. POST shop.eu.auth0.com/oauth/token', 'token refresh'),
            ('11. POST shop.example/api/auth/refresh', 'token refresh'),
            ('12. GET shop.example/auth/verify/{token}', 'redirect')])  # a magic link's token is not a path anyone may keep
        submit = hops[1]['flags']
        self.assertEqual((submit['to'], submit['status'], submit['fields']),
                         ('identity provider (Auth0)', 302, ['username', 'password', 'state', 'action']))
        self.assertEqual(submit['redirect'], 'https://shop.eu.auth0.com/authorize/resume?state=<redacted>')
        callback = hops[3]['flags']
        self.assertEqual((callback['to'], callback['params'], callback['redirect']),
                         ('site', ['code', 'state'], 'https://shop.example/account'))
        self.assertEqual(hops[0]['flags']['step'], 'journey step j01/s01')
        self.assertEqual(hops[6]['flags']['step'], 'journey step j01/s02')


class BotCheckTest(Teardown):
    """A site that blocks the browser: the run records the block, or the owner clears it in the visible window."""

    def capture(self, fixture, *start_args):
        self.env.update(STUB_HAR=str(AUTH / fixture / 'first.har'), STUB_HTML=str(AUTH / fixture / 'rendered.html'),
                        STUB_URL='https://shop.example/')
        run = self.start(*start_args, url='https://shop.example/')
        code, out, err = self.run_cmd('capture')
        return run, code, out + err

    def bot_checks(self, run):
        self.assertEqual(self.run_cmd('analyze')[0], 0)
        items = json.loads((run / 'evidence.json').read_text())['questions']['authentication']
        return {i['name']: i for i in items if i['kind'] == 'bot-check'}

    def test_a_blocked_first_load_is_recorded_and_the_owner_is_offered_the_window(self):
        run, code, out = self.capture('blocked')
        self.assertIn('blocked the browser (Cloudflare, status 403)', out)
        self.assertIn('--headed', out)
        found = self.bot_checks(run)['Cloudflare']
        self.assertEqual(found['value'], 'blocked the first load (status 403)')
        self.assertEqual((found['flags']['blocked'], found['flags']['status']), (True, 403))
        self.assertEqual(found['flags']['signals'], ['header cf-mitigated', 'request to /cdn-cgi/challenge-platform/', 'challenge page text'])
        self.assertNotIn('cleared in the browser by the owner', found['flags'])

    def test_a_challenge_the_owner_cleared_in_the_window_is_noted(self):
        run, _, _ = self.capture('blocked', '--headed')
        quiet = {'result': {'url': 'https://shop.example/', 'title': 'Just a moment...', 'origin': 1.0, 'text': 0, 'nav': [], 'local': [], 'session': []}}
        script = self.root / 'owner-steps.json'
        script.write_text(json.dumps({'state': [quiet, quiet], 'cookies': [{'cookies': []}, {'cookies': []}]}))
        self.env['STUB_SCRIPT'] = str(script)
        for args in (('journey', 'clear the challenge'), ('step', 'begin', 'clear the Cloudflare challenge', '--by', 'owner'), ('step', 'end')):
            self.assertEqual(self.run_cmd(*args)[0], 0)
        self.assertTrue(self.bot_checks(run)['Cloudflare']['flags']['cleared in the browser by the owner'])

    def test_a_check_on_the_page_that_never_fired_is_not_a_block(self):
        run, code, out = self.capture('captcha')
        self.assertEqual(code, 0, out)
        self.assertNotIn('blocked', out)
        found = self.bot_checks(run)
        self.assertEqual(sorted(found), ['Cloudflare Turnstile', 'Google reCAPTCHA'])
        self.assertEqual(found['Google reCAPTCHA']['value'], 'on the page, not triggered')
        self.assertFalse(found['Google reCAPTCHA']['flags']['blocked'])

    def test_a_page_with_a_token_and_no_writes_says_so(self):
        run, _, _ = self.capture('captcha')
        self.assertEqual(self.run_cmd('analyze')[0], 0)
        evidence = (run / 'evidence.json').read_text()
        self.assertNotIn('SECRET-CAPTCHA-CSRF', evidence)
        csrf = next(i for i in json.loads(evidence)['questions']['authentication'] if i['name'] == 'protection')
        self.assertEqual(csrf['value'], 'token in form field _csrf; no state-changing requests seen')


def e2e_jwt():
    part = lambda value: base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b'=').decode()  # noqa: E731
    claims = {'sub': 'SECRET-E2E-JWT-SUB', 'iat': 1796100000, 'exp': 1796103600}
    return '.'.join((part({'alg': 'HS256', 'typ': 'JWT'}), part(claims), 'SECRET-E2E-JWT-SIGNATURE'))


E2E_JWT = e2e_jwt()
E2E_SECRETS = ('SECRET-E2E-PASSWORD', 'SECRET-E2E-AUTOPW', 'SECRET-E2E-SESSION-ID', 'SECRET-E2E-JWT-SUB', 'SECRET-E2E-JWT-SIGNATURE',
               'SECRET-E2E-FORM-CSRF', 'SECRET-E2E-META-CSRF', 'SECRET-E2E-CSRF-COOKIE', E2E_JWT, E2E_JWT.split('.')[1])


class SignInSite:
    """A local site with a sign-in form: a session cookie, a CSRF token, a JWT kept in localStorage, a refresh call."""

    ACCOUNT = ('<!DOCTYPE html><html><head><title>Account</title><meta name="csrf-token" content="SECRET-E2E-META-CSRF"></head><body>'
               'account<script>localStorage.setItem("access_token", "%s"); sessionStorage.setItem("flash", "welcome");'
               'const auth = {Authorization: "Bearer %s"};'
               'fetch("/api/me", {headers: auth});'
               'fetch("/api/profile", {method: "POST", headers: {...auth, "Content-Type": "application/json", '
               '"X-CSRF-Token": document.querySelector("meta[name=csrf-token]").content}, body: JSON.stringify({name: "x"})});'
               'fetch("/auth/refresh", {method: "POST"});</script></body></html>') % (E2E_JWT, E2E_JWT)
    LOGIN = ('<!DOCTYPE html><html><head><title>Sign in</title></head><body><form method="post" action="/login">'
             '<input type="hidden" name="_csrf" value="SECRET-E2E-FORM-CSRF"><input id="email" name="email" autocomplete="username">'
             '<input id="password" type="password" name="password" autocomplete="current-password">'
             '<button id="go" type="submit">Sign in</button></form></body></html>')
    AUTO = ('<!DOCTYPE html><html><body><form method="post" action="/login"><input name="email" value="owner@example.com">'
            '<input type="password" name="password" value="SECRET-E2E-AUTOPW"></form><script>document.forms[0].submit()</script></body></html>')

    def __init__(self):
        class Handler(BaseHTTPRequestHandler):
            def reply(self, status, body=b'', kind='text/html; charset=utf-8', headers=()):
                self.send_response(status)
                self.send_header('Content-Type', kind)
                for name, value in headers:
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path == '/login':
                    self.reply(200, SignInSite.LOGIN.encode(), headers=[('Set-Cookie', 'csrf=SECRET-E2E-CSRF-COOKIE; Path=/; SameSite=Strict')])
                elif self.path == '/autologin':
                    self.reply(200, SignInSite.AUTO.encode())
                elif self.path == '/account' and 'session=' in (self.headers.get('Cookie') or ''):
                    self.reply(200, SignInSite.ACCOUNT.encode())
                elif self.path == '/account':
                    self.reply(302, headers=[('Location', '/login')])
                elif self.path == '/api/me':
                    self.reply(200, b'{"id": 1}', 'application/json')
                else:
                    self.reply(404)

            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length') or 0))
                if self.path == '/login':
                    self.reply(302, headers=[('Location', '/account'), ('Set-Cookie', 'session=SECRET-E2E-SESSION-ID; Path=/; HttpOnly; SameSite=Lax')])
                elif self.path in ('/api/profile', '/auth/refresh'):
                    self.reply(200, b'{"ok": true}', 'application/json')
                else:
                    self.reply(404)

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.httpd.server_address[1]}'

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@unittest.skipUnless(TOOLS, 'needs the pinned tools: web-teardown tools install, or WEB_TEARDOWN_TEST_TOOLS')
class SignInEndToEndTest(Teardown):
    """A real run with the pinned agent-browser against a local sign-in form, the test playing the owner."""

    def setUp(self):
        super().setUp()
        self.tools.parent.mkdir(parents=True)
        self.tools.symlink_to(TOOLS, target_is_directory=True)
        self.site = SignInSite()
        self.addCleanup(self.site.close)

    def run_ok(self, *args):
        code, out, err = self.run_cmd(*args)
        self.assertEqual(code, 0, out + err)
        return out + err

    def run_folder(self):
        return self.state / 'runs' / (self.state / 'current').read_text().strip()

    def set_headed(self, on):
        """The tests run the owner's browser without a window: only the notes say it is headed, which is what an owner step needs."""
        path = self.run_folder() / 'run.json'
        notes = json.loads(path.read_text())
        notes['headed'] = on
        path.write_text(json.dumps(notes))

    def test_a_typed_password_never_rests_in_the_raw_har(self):
        self.run_ok('start', self.site.url + '/autologin')
        self.addCleanup(self.run_cmd, 'end')
        self.run_ok('capture')
        raw = (self.run_folder() / 'capture/p01/first.har').read_text()
        self.assertIn('/login', raw, 'the HAR recorded the form post')
        self.assertNotIn('SECRET-E2E-AUTOPW', raw)
        self.assertIn('password=%3Credacted%3E' if 'password=%3C' in raw else 'password=<redacted>', raw)

    def test_the_owner_signs_in_and_the_answer_names_everything_but_a_value(self):
        self.run_ok('start', self.site.url + '/login', '--sign-in')
        run = self.run_folder()
        self.addCleanup(self.run_cmd, 'end')
        self.set_headed(False)
        self.run_ok('capture')
        self.run_ok('journey', 'sign-in')
        self.set_headed(True)
        self.run_ok('step', 'begin', 'the owner signs in', '--by', 'owner')
        self.set_headed(False)
        for args in (('open', self.site.url + '/login'), ('fill', '#email', 'owner@example.com'), ('fill', '#password', 'SECRET-E2E-PASSWORD'),
                     ('click', '#go'), ('wait', '--url', '**/account'), ('wait', '--load', 'networkidle')):
            self.run_ok('ab', *args)
        self.run_ok('step', 'end')
        self.run_ok('capture', self.site.url + '/account')  # a page only the signed-in browser can open
        self.assertTrue(json.loads((run / 'run.json').read_text())['signed_in'])
        self.assertNotIn('SECRET-E2E-PASSWORD', (run / 'capture/journeys/j01/s01/requests.json').read_text())
        out = self.run_ok('analyze')
        evidence = (run / 'evidence.json').read_text()
        markdown = (Path(json.loads((run / 'run.json').read_text())['report_dir']) / 'evidence.md').read_text()
        for secret in E2E_SECRETS:
            self.assertNotIn(secret, evidence + markdown + out)
        items = json.loads(evidence)['questions']['authentication']
        found = lambda kind: {i['name']: i for i in items if i['kind'] == kind}  # noqa: E731
        self.assertTrue(found('session-cookie')['session']['flags']['httponly'])
        self.assertEqual(found('token-storage')['localStorage access_token']['value'], 'JWT')
        self.assertEqual(found('bearer-header')['Authorization']['value'], 'Bearer (JWT)')
        self.assertEqual(found('jwt')['localStorage access_token']['flags']['alg'], 'HS256')
        self.assertIn('header X-CSRF-Token', found('csrf'))
        self.assertIn('meta csrf-token', found('csrf'))
        self.assertTrue(found('form')['POST /login']['flags']['password field'])
        self.assertIn('POST /auth/refresh', found('refresh'))
        self.assertIn('credentials submitted', [i['value'] for i in items if i['kind'] == 'hop'])
        self.assertEqual(self.run_cmd('end')[0], 0)
        self.assertFalse((run / 'browser/profile').exists(), 'the session ends with the run')


if __name__ == '__main__':
    unittest.main()
