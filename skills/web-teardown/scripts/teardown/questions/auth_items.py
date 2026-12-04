"""The authentication answer's evidence items, built from what authentication.Signals collected.

Every function here is pure: it reads the signals and returns items, so the analysis can rebuild them
after each page. Names, flags and shapes only; addresses go through auth_signals.shown.
"""
from __future__ import annotations

from collections import Counter
import re
from urllib.parse import parse_qsl, urljoin, urlsplit

from .. import redact
from . import auth_signals as sig
from .api import TELEMETRY_HOSTS, TELEMETRY_PATHS, template
from .stack import site

KINDS = {'session', 'session-cookie', 'token-storage', 'bearer-header', 'jwt', 'protocol', 'identity-provider', 'token-request',
         'refresh', 'csrf', 'form', 'hop', 'bot-check'}
REFRESH_PATH = re.compile(r'/(?:refresh(?:[-_]?token)?|token/refresh|renew(?:[-_]?token)?|silent[-_]?refresh|extend[-_]?session'
                          r'|session/refresh)/?$', re.I)
STATIC = {'script', 'stylesheet', 'image', 'font', 'media', 'manifest', 'texttrack'}
CHANGING = ('POST', 'PUT', 'PATCH', 'DELETE')
CSRF_HEADERS = {'x-csrf-token': 'X-CSRF-Token', 'x-xsrf-token': 'X-XSRF-TOKEN', 'csrf-token': 'CSRF-Token',
                'x-csrftoken': 'X-CSRFToken'}
FIRST_LOAD = {'load': 'first', 'file': 'first.har'}


def item(kind: str, name: str, value, flags: dict, source: dict, page: str = '') -> dict:
    return {'kind': kind, 'page': page, 'name': name, 'present': True, 'value': value, 'flags': flags, 'source': source}


def label(signals, request) -> str:
    """Method and path, with the host unless it is the site's own."""
    return f"{request.method} {'' if site(request.host) in signals.own else request.host}{template(urlsplit(request.url).path)}"


def is_beacon(request) -> bool:
    """Analytics and speed beacons are not the site's writes: no count here includes them."""
    return bool(TELEMETRY_HOSTS.search(request.host) or TELEMETRY_PATHS.search(urlsplit(request.url).path) or request.resource.lower() == 'ping')


def items(signals) -> list[dict]:
    found = session_items(signals) + protocol_items(signals) + refresh_items(signals) + csrf_items(signals)
    found += form_items(signals) + hop_items(signals) + bot_items(signals)
    for name, (token, where) in signals.jwts.items():
        value, flags = sig.jwt_shape(token)
        found.append(item('jwt', name, value, flags, where))
    return found


def bearer_items(signals) -> list[dict]:
    """Each token-carrying request header: its scheme, what it holds, and the hosts it goes to."""
    groups: dict = {}
    for request in signals.requests:
        for header in sig.TOKEN_HEADERS:
            value = request.headers.get(header)
            if not value:
                continue
            scheme, _, credential = value.partition(' ')
            label_ = '' if header != 'authorization' else scheme if scheme.lower() in sig.SCHEMES else 'other'
            found = groups.setdefault((header, label_, 'JWT' if sig.jwts_in(credential or value) else 'opaque'),
                                      {'hosts': Counter(), 'request': request})
            found['hosts'][request.host] += 1
    return [item('bearer-header', header.title(), f'{scheme} ({holds})' if scheme else holds,
                 {'requests': sum(found['hosts'].values()), 'hosts': sorted(found['hosts'])}, found['request'].source)
            for (header, scheme, holds), found in groups.items()]


def session_items(signals) -> list[dict]:
    bearer = bearer_items(signals)
    out = [item('session-cookie', name, redact.SECRET, found['flags'], found['source'], found['page'])
           for (name, _), found in signals.cookies.items()]
    out += [item('token-storage', name, found['value'], found['flags'], found['source'], found['page'])
            for name, found in signals.storage.items()]
    parts, risks = [], []
    for (name, _), found in signals.cookies.items():
        flags = found['flags']
        protections = (('HttpOnly', flags['httponly']), ('Secure', flags['secure']))
        kept = [word for word, on in protections if on] + ([f"SameSite={flags['samesite']}"] if flags['samesite'] else [])
        parts.append(f"cookie {name} ({', '.join(kept)})")
        if flags['party'] == 'first-party':
            risks += [f'session cookie {name} is not {word}' for word, on in protections if not on]
    for name, found in signals.storage.items():
        parts.append(f"{name} ({found['value'].split(' {')[0]})")
        risks.append(f'token readable by scripts: {name}')
    parts += [f"{b['name']}: {b['value']} to {', '.join(b['flags']['hosts'])}" for b in bearer]
    summary = item('session', 'session', '; '.join(parts) or 'no session cookie, token storage or Authorization header seen',
                   {'signed in': signals.signed_in, 'risks': risks or None}, {'load': 'first', 'file': 'cookies.json'})
    summary['present'] = bool(parts)
    return [summary, *out, *bearer]


def authorizations(signals) -> list[tuple[dict, str, str, dict, bool]]:
    """Each authorization request (an address with response_type and client_id), sent or linked to, as
    (its parameters, its host, its path, where it was seen, whether a link on a page)."""
    found = []
    for address, where, linked in [(request.url, request.source, False) for request in signals.requests] + \
            [(address, where, True) for address, where in signals.links]:
        parts = urlsplit(address)
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        if 'response_type' in query and 'client_id' in query:
            found.append((query, parts.hostname or '', parts.path, where, linked))
    return found


def protocol_items(signals) -> list[dict]:
    roles: dict = {}
    flows: dict = {}
    for query, host, path, where, linked in authorizations(signals):
        scope = query.get('scope', '').split()
        types = set(query['response_type'].split())
        flow = 'authorization code' if types == {'code'} else 'hybrid' if 'code' in types else 'implicit' \
            if types <= {'token', 'id_token'} else 'other'
        challenge = 'code_challenge' in query
        method = (query.get('code_challenge_method') if query.get('code_challenge_method') in ('S256', 'plain') else 'plain') \
            if challenge else None if linked or 'code' not in types else 'none'
        name = f"{'OpenID Connect' if 'openid' in scope else 'OAuth 2.0'} via {sig.provider(host, path) or host}"
        roles.setdefault(host, []).append('link on the page' if linked else 'authorization endpoint')
        pkce = f' with PKCE ({method})' if challenge else ', no PKCE' if method == 'none' else ''
        redirect = urlsplit(query.get('redirect_uri', ''))
        mode = query.get('response_mode')
        flows.setdefault((name, flow, method), item('protocol', name, f'{flow} flow{pkce}, sign-in at {host}', {
            'provider': host, 'flow': flow, 'pkce': method, 'scope': scope or None, 'state': 'state' in query,
            'nonce': 'nonce' in query, 'client id': 'sent', 'audience': 'audience' in query or 'resource' in query,
            'redirect': f'{redirect.hostname or redirect.scheme + ":"}{redirect.path}' if redirect.path else None,
            'response mode': mode if mode in ('query', 'fragment', 'form_post', 'web_message') else None,
            'prompt': [p for p in query.get('prompt', '').split() if p in ('none', 'login', 'consent', 'select_account')] or None,
            'seen': 'link on the page' if linked else None}, where))
    tokens: dict = {}
    for request in signals.requests:
        grant = request.fields.get('grant_type')
        if request.method != 'POST' or grant is None or grant == 'refresh_token':
            continue
        grant = grant if grant in sig.GRANTS else 'other'
        roles.setdefault(request.host, []).append('token endpoint')
        client = 'private_key_jwt' if 'client_assertion' in request.fields else 'client_secret_post' if 'client_secret' in request.fields \
            else 'client_secret_basic' if request.headers.get('authorization', '').lower().startswith('basic ') else 'none (public client)'
        shape = redact.body_shape(request.response)
        found = tokens.setdefault((label(signals, request), grant), item(
            'token-request', label(signals, request), f'grant_type {grant}' + (f' → {shape}' if shape else ''),
            {'grant': grant, 'pkce verifier sent': 'code_verifier' in request.fields, 'client authentication': client,
             'fields': list(request.fields), 'calls': 0}, request.source))
        found['flags']['calls'] += 1
    providers = [item('identity-provider', host, 'first-party' if site(host) in signals.own else sig.provider(host) or 'unknown',
                      {'role': list(dict.fromkeys(kinds))}, FIRST_LOAD) for host, kinds in roles.items()]
    return [*flows.values(), *tokens.values(), *providers]


def refresh_items(signals) -> list[dict]:
    groups: dict = {}
    for request in signals.requests:
        by_grant = request.method in CHANGING and request.fields.get('grant_type') == 'refresh_token'
        by_path = REFRESH_PATH.search(urlsplit(request.url).path) and request.resource.lower() not in STATIC and request.method != 'OPTIONS'
        if not (by_grant or by_path):
            continue
        credential = 'body' if 'refresh_token' in request.fields else 'Authorization header' if request.headers.get('authorization') else 'cookie'
        group = groups.setdefault(label(signals, request), {'request': request, 'credential': credential, 'fields': list(request.fields),
                                                         'status': set(), 'calls': 0, 'grant': by_grant, 'rotates': False})
        group['calls'] += 1
        group['status'] |= {request.status} - {None}
        group['rotates'] |= 'refresh_token' in request.answer
    words = {'body': 'refresh token in the request body', 'Authorization header': 'refresh credential in the Authorization header',
             'cookie': 'no token in the request: the cookies carry it (inferred)'}
    return [item('refresh', name, words[g['credential']] + (' (grant_type refresh_token)' if g['grant'] and g['credential'] == 'body' else ''),
                 {'credential': g['credential'], 'calls': g['calls'], 'status': sorted(g['status']), 'fields': g['fields'] or None,
                  'rotates the refresh token': g['rotates']}, g['request'].source) for name, g in groups.items()]


def csrf_items(signals) -> list[dict]:
    headers: dict = {}
    fields: dict = {}
    counts: Counter = Counter()
    for request in signals.requests:
        carried = [h for h in request.headers if sig.CSRF_NAME.search(h)]
        named = [n for n in request.fields if sig.CSRF_NAME.search(n)]
        for header in carried:
            headers.setdefault(header, [0, request])[0] += 1
        for name in named:
            fields.setdefault(name, [0, request])[0] += 1
        if request.method in CHANGING and not is_beacon(request) and 'grant_type' not in request.fields:
            counts['state-changing requests'] += 1
            counts['with a token' if carried or named else 'with a bearer token instead' if request.headers.get('authorization')
                   else 'neither'] += 1
    out = [item('csrf', f'header {CSRF_HEADERS.get(h, h)}', 'sent by the page', {'requests': n}, request.source) for h, (n, request) in headers.items()]
    out += [item('csrf', f'body field {name}', 'sent by the page', {'requests': n}, request.source) for name, (n, request) in fields.items()]
    out += [item('csrf', f'cookie {name}', redact.SECRET, {**found['flags'], 'script-readable': not found['flags']['httponly']}, found['source'])
            for (name, _), found in signals.csrf_cookies.items()]
    out += [item('csrf', f'meta {name}', 'in the page head', {}, where) for name, where in dict(signals.metas).items()]
    hidden = {f['name']: where for form, where in signals.forms for f in form['fields'] if sig.CSRF_NAME.search(f['name'])}
    out += [item('csrf', f'form field {name}', 'hidden input in a form', {}, where) for name, where in hidden.items()]
    if not (out or counts):
        return []
    samesite = [f"{name}={found['flags']['samesite']}" for (name, _), found in signals.cookies.items()
                if found['flags']['party'] == 'first-party' and found['flags']['samesite']]
    carried = f"{counts['with a token']} of {counts['state-changing requests']} state-changing requests carried one" \
        if counts['state-changing requests'] else 'no state-changing requests seen'
    value = (f"token in {', '.join(i['name'] for i in out)}; " if out else 'no CSRF token seen; ') + carried
    return [item('csrf', 'protection', value, {**counts, 'session cookie samesite': samesite or None}, FIRST_LOAD), *out]


def form_items(signals) -> list[dict]:
    """The sign-in forms (a password or a one-time-code field) by their fields' names and types; no value is read."""
    out: dict = {}
    for form, where in signals.forms:
        fields = form['fields']
        password = any(f['type'].lower() == 'password' for f in fields)
        one_time = any(f['autocomplete'] == 'one-time-code' or sig.ONE_TIME.search(f['name']) for f in fields)
        if not (password or one_time):
            continue
        action = urlsplit(form['action'])
        name = f"{form['method']} {'' if site(action.hostname or '') in signals.own else action.hostname or ''}{template(action.path)}"
        out.setdefault(name, item('form', name, ', '.join(f"{f['name']} ({f['type']})" for f in fields), {
            'password field': password, 'one-time code field': one_time or None,
            'autocomplete': list(dict.fromkeys(f['autocomplete'] for f in fields if f['autocomplete'] in sig.AUTOCOMPLETE)) or None,
            'hidden': [f['name'] for f in fields if f['type'].lower() == 'hidden'] or None}, where))
    return list(out.values())


def describe_hop(request) -> tuple[str, dict]:
    """What a request in a sign-in does, and the names (never values) that show it."""
    parts = urlsplit(request.url)
    query = [name for name, _ in parse_qsl(parts.query, keep_blank_values=True)]
    grant = request.fields.get('grant_type') if request.method == 'POST' else None
    extra: dict = {}
    if 'response_type' in query and 'client_id' in query:
        what = 'authorization request'
    elif grant == 'refresh_token' or REFRESH_PATH.search(parts.path):
        what = 'token refresh'
    elif grant:
        what = f"token request ({grant if grant in sig.GRANTS else 'other'})"
    elif request.method == 'POST' and any(redact.password_name(name) for name in request.fields):
        what = 'credentials submitted'
    elif request.method == 'GET' and ({'code', 'state'} <= set(query) or {'access_token', 'id_token'} & set(query)):
        what, extra = 'authorization callback', {'params': query}
    elif request.location:
        what = 'redirect'
    elif request.resource.lower() == 'document':
        what = 'page load'
    else:
        what = 'API call'
    return what, extra


def hop_items(signals) -> list[dict]:
    """The requests of the sign-in journeys in order, for a sequence diagram: who was asked, what it was for, where it sent the browser."""
    providers = {host for _, host, _, _, _ in authorizations(signals)}
    providers |= {request.host for request in signals.requests if request.method == 'POST' and 'grant_type' in request.fields}
    out = []
    for request in signals.requests:
        if request.journey not in signals.sign_in_journeys or request.resource.lower() in STATIC or request.method == 'OPTIONS' \
                or is_beacon(request):
            continue
        what, extra = describe_hop(request)
        target = 'site' if site(request.host) in signals.own else \
            f"identity provider ({sig.provider(request.host) or request.host})" if request.host in providers else request.host
        out.append(item('hop', f'{len(out) + 1}. {request.method} {request.host}{template(urlsplit(request.url).path)}', what, {
            'to': target, 'status': request.status, 'step': request.load, 'fields': list(request.fields) if request.method != 'GET' else None,
            'redirect': sig.shown(urljoin(request.url, request.location)) if request.location else None, **extra}, request.source))
    return out[:40]


def bot_items(signals) -> list[dict]:
    """Each bot check or CAPTCHA a first load showed, and whether it blocked the browser."""
    merged: dict = {}
    for page, found in signals.bot:
        group = merged.setdefault(found['vendor'], {'page': page, 'blocked': False, 'status': None, 'signals': []})
        group['blocked'] |= found['blocked']
        group['status'] = found['status'] if found['blocked'] else group['status']
        group['signals'] += [x for x in found['signals'] if x not in group['signals']]
    return [item('bot-check', vendor, f"blocked the first load (status {g['status']})" if g['blocked'] else 'on the page, not triggered',
                 {'blocked': g['blocked'], 'status': g['status'], 'signals': g['signals'],
                  **({'cleared in the browser by the owner': True} if g['blocked'] and signals.cleared else {})},
                 {'load': 'first', 'file': 'first.har'}, g['page']) for vendor, g in merged.items()]
