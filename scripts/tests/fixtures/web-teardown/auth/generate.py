"""Regenerates the fixtures of the authentication tests: `python3 generate.py` rewrites every file beside it.

The planted SECRET-... values, the JWTs (their signatures are made up and verify nothing) and the recorded
shapes (a HAR, an agent-browser request log, a cookie jar) are built here, so a fixture is changed in one
place and read as code. Nothing in it is a real credential.
"""
import base64
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def typed():
    out = ROOT / 'typed'
    out.mkdir(parents=True, exist_ok=True)

    def entry(method, url, status=200, post=None, mime='text/html', body='<html></html>', req_headers=None, resp_headers=None, kind='Document'):
        request = {'method': method, 'url': url, 'httpVersion': 'http/2.0', 'headers': req_headers or [], 'queryString': [], 'cookies': [], 'headersSize': -1, 'bodySize': 0}
        if post:
            request['postData'] = post
        return {'_resourceType': kind, 'startedDateTime': '2026-12-01T03:25:55.491Z', 'time': 40.0, 'request': request,
                'response': {'status': status, 'statusText': '', 'httpVersion': 'http/2.0', 'headers': resp_headers or [{'name': 'content-type', 'value': mime}],
                             'cookies': [], 'content': {'mimeType': mime, 'size': len(body), 'text': body}, 'redirectURL': '', 'headersSize': -1, 'bodySize': -1},
                'cache': {}, 'timings': {'send': 0, 'wait': 20, 'receive': 1}}

    boundary = '----WebKitFormBoundaryX'
    multipart = (f'--{boundary}\r\nContent-Disposition: form-data; name="email"\r\n\r\nowner@example.com\r\n'
                 f'--{boundary}\r\nContent-Disposition: form-data; name="password"\r\n\r\nSECRET-MULTIPART-PASSWORD\r\n--{boundary}--\r\n')
    entries = [
        entry('GET', 'https://shop.example/login'),
        entry('POST', 'https://shop.example/login', 302,
              {'mimeType': 'application/x-www-form-urlencoded', 'text': 'email=owner%40example.com&password=SECRET-FORM-PASSWORD&remember=1'}),
        entry('POST', 'https://shop.example/api/login', 200,
              {'mimeType': 'application/json', 'text': json.dumps({'email': 'owner@example.com', 'password': 'SECRET-JSON-PASSWORD', 'device': {'name': 'laptop', 'pin': 'SECRET-JSON-PIN'}})},
              mime='application/json', body='{"ok": true}', kind='Fetch'),
        entry('POST', 'https://shop.example/legacy/login', 200, {'mimeType': f'multipart/form-data; boundary={boundary}', 'text': multipart}),
        entry('GET', 'https://shop.example/sso?user=owner&passwd=SECRET-QUERY-PASSWORD'),
    ]
    entries[-1]['request']['queryString'] = [{'name': 'user', 'value': 'owner'}, {'name': 'passwd', 'value': 'SECRET-QUERY-PASSWORD'}]
    entries[1]['request']['postData']['params'] = [{'name': 'email', 'value': 'owner@example.com'}, {'name': 'password', 'value': 'SECRET-FORM-PASSWORD'}]
    (out / 'first.har').write_text(json.dumps({'log': {'version': '1.2', 'creator': {'name': 'agent-browser', 'version': '0.45.0'}, 'entries': entries}}, indent=1) + '\n')


def oauth():
    def b64(raw):
        return base64.urlsafe_b64encode(raw).rstrip(b'=').decode()


    def jwt(header, claims, signature):
        return '.'.join((b64(json.dumps(header).encode()), b64(json.dumps(claims).encode()), b64(signature.encode())))


    ACCESS = jwt({'alg': 'RS256', 'typ': 'JWT', 'kid': 'SECRET-KID-ONE'},
                 {'sub': 'SECRET-CLAIM-SUB', 'email': 'SECRET-CLAIM-EMAIL@example.com', 'iss': 'https://SECRET-CLAIM-ISS.example/',
                  'aud': 'SECRET-CLAIM-AUD', 'iat': 1796100000, 'exp': 1796103600, 'roles': ['SECRET-CLAIM-ROLE'],
                  'https://shop.example/claims/tenant': 'SECRET-CLAIM-TENANT'}, 'SECRET-SIGNATURE-ACCESS')
    ID = jwt({'alg': 'HS256', 'typ': 'JWT'}, {'sub': 'SECRET-ID-SUB', 'name': 'SECRET-ID-NAME', 'nonce': 'SECRET-ID-NONCE',
                                             'iat': 1796100000, 'exp': 1796186400}, 'SECRET-SIGNATURE-ID')
    SESSION_COOKIE_JWT = jwt({'alg': 'HS256', 'typ': 'JWT'}, {'uid': 'SECRET-COOKIE-UID', 'iat': 1796100000, 'exp': 1796100900},
                             'SECRET-SIGNATURE-COOKIE')
    (ROOT / 'tokens.json').write_text(json.dumps({'access': ACCESS, 'id': ID, 'cookie': SESSION_COOKIE_JWT}, indent=0) + '\n')


    def har(entries, path):
        lines = ',\n'.join(json.dumps(entry) for entry in entries)
        path.write_text('{"log": {"version": "1.2", "creator": {"name": "agent-browser", "version": "0.45.0"}, "entries": [\n' + lines + '\n]}}\n')


    def entry(method, url, status=200, kind='Document', mime='text/html', location=None, body='', req=None, post=None):
        headers = [{'name': 'content-type', 'value': mime}] + ([{'name': 'location', 'value': location}] if location else [])
        request = {'method': method, 'url': url, 'httpVersion': 'http/2.0', 'headers': req or [], 'queryString': [], 'cookies': [],
                   'headersSize': -1, 'bodySize': 0}
        if post:
            request['postData'] = post
        return {'_resourceType': kind, 'startedDateTime': '2026-12-01T03:25:55.491Z', 'time': 40.0, 'request': request,
                'response': {'status': status, 'statusText': '', 'httpVersion': 'http/2.0', 'headers': headers, 'cookies': [],
                             'content': {'mimeType': mime, 'size': len(body), 'text': body}, 'redirectURL': location or '', 'headersSize': -1,
                             'bodySize': -1}, 'cache': {}, 'timings': {'send': 0, 'wait': 20, 'receive': 1}}


    AUTHORIZE = ('https://shop.eu.auth0.com/authorize?response_type=code&client_id=SECRET-CLIENT-ID&redirect_uri=https%3A%2F%2Fshop.example%2Fcallback'
                 '&scope=openid+profile+email+offline_access&state=SECRET-STATE-1&nonce=SECRET-NONCE-1&code_challenge=SECRET-CHALLENGE'
                 '&code_challenge_method=S256&audience=https%3A%2F%2Fapi.shop.example%2F')
    LOGIN_PAGE = '<html><body>login</body></html>'
    (ROOT / 'oauth').mkdir(exist_ok=True)
    har([entry('GET', 'https://shop.example/account', 302, location=AUTHORIZE),
         entry('GET', AUTHORIZE, 302, location='/u/login?state=SECRET-LOGIN-STATE'),
         entry('GET', 'https://shop.eu.auth0.com/u/login?state=SECRET-LOGIN-STATE', 200, body=LOGIN_PAGE),
         entry('GET', 'https://shop.example/api/auth/session', 200, kind='Fetch', mime='application/json', body='{}'),
         entry('POST', 'https://shop.example/api/auth/login', 200, kind='Fetch', mime='application/json', req=[{'name': 'content-type', 'value': 'application/json'}],
               post={'mimeType': 'application/json', 'text': json.dumps({'email': 'owner@example.com', 'password': 'SECRET-BASELINE-PASSWORD'})},
               body=json.dumps({'token': ACCESS, 'user': {'id': 1}})),
         entry('POST', 'https://collector.shop.example/shop/collect', 204, kind='Ping', mime='text/plain', post={'mimeType': 'text/plain', 'text': 'page=1'})],
        ROOT / 'oauth/first.har')
    (ROOT / 'oauth/rendered.html').write_text(
        '<!DOCTYPE html><html><head><title>Sign in</title><meta name="csrf-token" content="SECRET-META-CSRF"></head><body>\n'
        '<form method="post" action="/u/login?state=SECRET-LOGIN-STATE">\n'
        '<input type="hidden" name="state" value="SECRET-LOGIN-STATE"><input type="hidden" name="_csrf" value="SECRET-FORM-CSRF">\n'
        '<input type="email" name="username" autocomplete="username"><input type="password" name="password" autocomplete="current-password">\n'
        '<button type="submit" name="action" value="default">Continue</button></form>\n'
        '<a href="https://accounts.google.com/o/oauth2/v2/auth?client_id=SECRET-GOOGLE-CLIENT&amp;response_type=code&amp;scope=openid%20email">'
        'Continue with Google</a></body></html>\n')
    (ROOT / 'oauth/cookies.json').write_text(json.dumps([
        {'name': '__Host-csrf', 'value': 'SECRET-CSRF-COOKIE', 'domain': 'shop.example', 'path': '/', 'expires': -1, 'httpOnly': False,
         'secure': True, 'sameSite': 'Strict', 'session': True},
        {'name': 'auth0', 'value': 'SECRET-AUTH0-COOKIE', 'domain': 'shop.eu.auth0.com', 'path': '/', 'expires': 1830000000,
         'httpOnly': True, 'secure': True, 'sameSite': 'None', 'session': False}]) + '\n')

    # the signed-in sign-in journey: the owner signs in (step 1), the agent uses the app (step 2)
    def req(method, url, status=200, kind='Document', mime='text/html', headers=None, post=None, location=None):
        item = {'method': method, 'url': url, 'resourceType': kind, 'status': status, 'mimeType': mime, 'headers': headers or {},
                'responseHeaders': ({'Location': location} if location else {}), 'requestId': '1.1', 'timestamp': 1}
        if post:
            item['postData'] = post
        return item


    FORM = {'Content-Type': 'application/x-www-form-urlencoded'}
    JSON = {'Content-Type': 'application/json'}
    BEARER = {'Authorization': f'Bearer {ACCESS}'}
    step1 = [req('GET', 'https://shop.eu.auth0.com/u/login?state=SECRET-LOGIN-STATE'),
             req('POST', 'https://shop.eu.auth0.com/u/login?state=SECRET-LOGIN-STATE', 302, headers=FORM, location='/authorize/resume?state=SECRET-RESUME-STATE',
                 post='username=owner%40example.com&password=SECRET-TYPED-PASSWORD&state=SECRET-LOGIN-STATE&action=default'),
             req('GET', 'https://shop.eu.auth0.com/authorize/resume?state=SECRET-RESUME-STATE', 302,
                 location='https://shop.example/callback?code=SECRET-AUTH-CODE&state=SECRET-STATE-1'),
             req('GET', 'https://shop.example/callback?code=SECRET-AUTH-CODE&state=SECRET-STATE-1', 302, location='/account'),
             req('GET', 'https://shop.example/account'),
             req('POST', 'https://shop.eu.auth0.com/oauth/token', 200, 'Fetch', 'application/json', FORM,
                 'grant_type=authorization_code&client_id=SECRET-CLIENT-ID&code=SECRET-AUTH-CODE&code_verifier=SECRET-VERIFIER'
                 '&redirect_uri=https%3A%2F%2Fshop.example%2Fcallback')]
    step2 = [req('GET', 'https://api.shop.example/v1/me', 200, 'Fetch', 'application/json', BEARER),
             req('POST', 'https://api.shop.example/v1/profile', 200, 'Fetch', 'application/json',
                 {**BEARER, **JSON, 'X-CSRF-Token': 'SECRET-CSRF-HEADER'}, '{"name": "SECRET-PROFILE-NAME"}'),
             req('POST', 'https://api.shop.example/v1/orders', 201, 'Fetch', 'application/json', {**BEARER, **JSON}, '{"sku": "SECRET-SKU-1"}'),
             req('POST', 'https://shop.eu.auth0.com/oauth/token', 200, 'Fetch', 'application/json', FORM,
                 'grant_type=refresh_token&client_id=SECRET-CLIENT-ID&refresh_token=SECRET-REFRESH-TOKEN-VALUE'),
             req('POST', 'https://shop.example/api/auth/refresh', 200, 'Fetch', 'application/json', JSON, '{}'),
             req('GET', 'https://shop.example/auth/verify/SECRET-MAGIC-LINK-TOKEN-9XYZ?next=%2Faccount', 302, location='/account')]


    def state(url, title, local, session):
        return {'result': {'url': url, 'title': title, 'origin': 1000.5, 'text': 500, 'nav': [], 'local': local, 'session': session}}


    LOCAL = {'access_token': ACCESS, 'refresh_token': 'SECRET-REFRESH-TOKEN-VALUE', 'theme': 'dark'}
    SESSION = {'oidc.user': json.dumps({'id_token': ID, 'expires_at': 1796103600, 'profile': {'sub': 'SECRET-ID-SUB'}})}
    jar = [{'name': 'session', 'value': 'SECRET-SESSION-COOKIE-VALUE', 'domain': 'shop.example', 'path': '/', 'expires': -1, 'httpOnly': True,
            'secure': True, 'sameSite': 'Lax', 'session': True},
           {'name': 'auth_jwt', 'value': SESSION_COOKIE_JWT, 'domain': 'shop.example', 'path': '/', 'expires': 1830000000, 'httpOnly': False,
            'secure': True, 'sameSite': 'Strict', 'session': False},
           {'name': '__Host-csrf', 'value': 'SECRET-CSRF-COOKIE', 'domain': 'shop.example', 'path': '/', 'expires': -1, 'httpOnly': False,
            'secure': True, 'sameSite': 'Strict', 'session': True},
           {'name': '_ga', 'value': 'SECRET-GA-VALUE', 'domain': '.shop.example', 'path': '/', 'expires': 1830000000, 'httpOnly': False,
            'secure': False, 'sameSite': 'Lax', 'session': False}]
    (ROOT / 'signin').mkdir(exist_ok=True)
    script = {
        'state': [state('https://shop.eu.auth0.com/u/login', 'Sign in', [], []), state('https://shop.example/account', 'Account', list(LOCAL), list(SESSION)),
                  state('https://shop.example/account', 'Account', list(LOCAL), list(SESSION)), state('https://shop.example/account', 'Account', list(LOCAL), list(SESSION))],
        'cookies': [{'cookies': []}, {'cookies': jar}, {'cookies': jar}, {'cookies': jar}],
        'storage local': [{'data': LOCAL}, {'data': LOCAL}],
        'storage session': [{'data': SESSION}, {'data': SESSION}],
        'network requests': [{'requests': step1}, {'requests': step2}],
    }
    (ROOT / 'signin/script.json').write_text('{\n' + ',\n'.join(f'{json.dumps(k)}: {json.dumps(v)}' for k, v in script.items()) + '\n}\n')


def bot_checks():
    def har(entries, path):
        lines = ',\n'.join(json.dumps(entry) for entry in entries)
        path.write_text('{"log": {"version": "1.2", "creator": {"name": "agent-browser", "version": "0.45.0"}, "entries": [\n' + lines + '\n]}}\n')

    def entry(method, url, status=200, kind='Document', mime='text/html', headers=None, body=''):
        return {'_resourceType': kind, 'startedDateTime': '2026-12-01T03:25:55.491Z', 'time': 40.0,
                'request': {'method': method, 'url': url, 'httpVersion': 'http/2.0', 'headers': [], 'queryString': [], 'cookies': [], 'headersSize': -1, 'bodySize': 0},
                'response': {'status': status, 'statusText': '', 'httpVersion': 'http/2.0', 'headers': [{'name': 'content-type', 'value': mime}] + [{'name': k, 'value': v} for k, v in (headers or {}).items()],
                             'cookies': [], 'content': {'mimeType': mime, 'size': len(body), 'text': body}, 'redirectURL': '', 'headersSize': -1, 'bodySize': -1},
                'cache': {}, 'timings': {'send': 0, 'wait': 20, 'receive': 1}}

    (ROOT / 'blocked').mkdir(exist_ok=True)
    page = ('<!DOCTYPE html><html><head><title>Just a moment...</title></head><body>Checking your browser before accessing shop.example'
            '<script src="/cdn-cgi/challenge-platform/h/b/orchestrate/chl_page/v1"></script></body></html>')
    har([entry('GET', 'https://shop.example/', 403, headers={'cf-mitigated': 'challenge', 'server': 'cloudflare'}, body=page),
         entry('GET', 'https://shop.example/cdn-cgi/challenge-platform/h/b/orchestrate/chl_page/v1', 200, 'Script', 'application/javascript', body='//')], ROOT / 'blocked/first.har')
    (ROOT / 'blocked/rendered.html').write_text(page + '\n')
    (ROOT / 'captcha').mkdir(exist_ok=True)
    har([entry('GET', 'https://shop.example/login', 200, body='<html><body>login</body></html>'),
         entry('GET', 'https://www.google.com/recaptcha/api.js', 200, 'Script', 'application/javascript', body='//'),
         entry('GET', 'https://challenges.cloudflare.com/turnstile/v0/api.js', 200, 'Script', 'application/javascript', body='//')], ROOT / 'captcha/first.har')
    (ROOT / 'captcha/rendered.html').write_text('<html><body><form><div class="g-recaptcha"></div><input type="hidden" name="_csrf" value="SECRET-CAPTCHA-CSRF"></form></body></html>\n')


if __name__ == '__main__':
    typed()
    oauth()
    bot_checks()
