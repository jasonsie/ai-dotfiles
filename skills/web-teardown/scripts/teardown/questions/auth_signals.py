"""What the authentication answer recognizes: token formats, names of sessions and CSRF tokens, identity
providers, and how an address shows without its values. Names and shapes only; a value never leaves.
"""
from __future__ import annotations

import base64
import binascii
import json
import re
from urllib.parse import parse_qsl, quote, urlsplit

from .. import redact

JWT = re.compile(r'eyJ[A-Za-z0-9_-]{4,}\.eyJ[A-Za-z0-9_-]{2,}\.[A-Za-z0-9_-]*')
ALGORITHMS = {'HS256', 'HS384', 'HS512', 'RS256', 'RS384', 'RS512', 'ES256', 'ES384', 'ES512', 'ES256K', 'PS256', 'PS384',
              'PS512', 'EdDSA', 'none'}  # a closed list: an algorithm name is not a claim, and anything else is dropped
SHAPE_CUT = 300
SESSION_COOKIE = re.compile(r'sess|(?:^|[-_.])sid(?:$|[-_.])|auth|token|jwt|login|remember|credential|identity', re.I)
CSRF_NAME = re.compile(r'csrf|xsrf|anti-?forgery|authenticity[-_]?token|requestverificationtoken|^_token$', re.I)
STORAGE_KEY = re.compile(r'token|jwt|auth|session|credential|bearer|oidc|oauth|secret|login', re.I)
TOKEN_JSON_KEYS = {'access_token', 'refresh_token', 'id_token', 'token', 'jwt', 'session', 'sessionid', 'accesstoken',
                   'refreshtoken', 'idtoken', 'bearer'}
SIGN_IN_JOURNEY = re.compile(r'sign[- _]?(?:in|up)|log[- _]?in|auth|sso|register', re.I)
AUTH_PATH = re.compile(r'/(?:auth|login|signin|sign-in|session|token|oauth|sso)(?:/|$|\.)', re.I)
SCHEMES = {'bearer', 'basic', 'digest', 'token', 'negotiate', 'dpop', 'hawk', 'mac', 'apikey', 'aws4-hmac-sha256'}
TOKEN_HEADERS = ('authorization', 'x-auth-token', 'x-access-token', 'x-session-token', 'x-session-id', 'x-user-token')
OPEN_PARAMS = {'response_type', 'response_mode', 'scope', 'code_challenge_method', 'grant_type', 'prompt', 'access_type',
               'token_type_hint'}  # protocol constants; every other parameter's value shows as <redacted>
GRANTS = {'authorization_code', 'refresh_token', 'client_credentials', 'password', 'implicit',
          'urn:ietf:params:oauth:grant-type:device_code', 'urn:ietf:params:oauth:grant-type:token-exchange',
          'urn:ietf:params:oauth:grant-type:jwt-bearer'}
PROVIDERS = (  # (host pattern, service)
    (r'(?:^|\.)auth0\.com$', 'Auth0'), (r'^accounts\.google\.com$', 'Google'),
    (r'^login\.(?:microsoftonline|live)\.com$', 'Microsoft Entra ID'), (r'(?:^|\.)okta(?:preview)?\.com$', 'Okta'),
    (r'\.amazoncognito\.com$|^cognito-idp\.', 'Amazon Cognito'), (r'(?:^|\.)clerk\.(?:accounts\.dev|com)$|^clerk\.', 'Clerk'),
    (r'^github\.com$', 'GitHub'), (r'^(?:www\.)?facebook\.com$', 'Facebook'), (r'^appleid\.apple\.com$', 'Apple'),
    (r'^(?:www\.)?linkedin\.com$', 'LinkedIn'), (r'^discord\.com$', 'Discord'), (r'^(?:www\.|api\.)?(?:twitter|x)\.com$', 'X'),
    (r'^accounts\.spotify\.com$', 'Spotify'), (r'(?:^|\.)firebaseapp\.com$|^(?:identitytoolkit|securetoken)\.googleapis\.com$',
                                                'Firebase Authentication'),
    (r'(?:^|\.)supabase\.(?:co|com|in)$', 'Supabase Auth'), (r'(?:^|\.)onelogin\.com$', 'OneLogin'),
    (r'(?:^|\.)(?:pingone\.(?:com|eu|asia)|pingidentity\.com)$', 'Ping Identity'), (r'(?:^|\.)stytch\.(?:com|dev)$', 'Stytch'),
    (r'(?:^|\.)workos\.com$', 'WorkOS'), (r'^id\.atlassian\.com$', 'Atlassian'), (r'^login\.salesforce\.com$', 'Salesforce'),
)


def provider(host: str, path: str = '') -> str | None:
    """The sign-in service a host or path names, when known."""
    if '/realms/' in path:
        return 'Keycloak'
    return next((name for pattern, name in PROVIDERS if re.search(pattern, host or '', re.I)), None)


def decode_segment(segment: str):
    try:
        return json.loads(base64.urlsafe_b64decode(segment + '=' * (-len(segment) % 4)))
    except (ValueError, binascii.Error):
        return None


def jwts_in(text) -> list[dict]:
    """Each JWT in a string, as its decoded header and claims (the signature is dropped here)."""
    found = []
    for token in JWT.findall(text if isinstance(text, str) else ''):
        header, claims = (decode_segment(part) for part in token.split('.')[:2])
        if isinstance(header, dict) and 'alg' in header and isinstance(claims, dict):
            found.append({'header': header, 'claims': claims})
    return found


def duration(seconds: float) -> str:
    seconds = int(seconds)
    for unit, size in (('day', 86400), ('hour', 3600), ('min', 60)):
        if seconds >= size and seconds % size == 0:
            count = seconds // size
            return f"{count} {unit}{'s' if count != 1 and unit != 'min' else ''}"
    return f'{seconds} s'


def cut(text: str, limit: int = SHAPE_CUT) -> str:
    return text if len(text) <= limit else text[:limit - 1] + '…'


def number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def jwt_shape(token: dict) -> tuple[str, dict]:
    """A JWT's evidence: header and claim names with value types, its algorithm (a closed list) and lifetime."""
    header, claims = token['header'], token['claims']
    flags = {'alg': header['alg'] if header.get('alg') in ALGORITHMS else None, 'signature': 'dropped',
             'no expiry': not number(claims.get('exp'))}
    if number(claims.get('exp')) and number(claims.get('iat')) and claims['exp'] > claims['iat']:
        flags['lifetime'] = duration(claims['exp'] - claims['iat'])
    return f"header {cut(redact.shape(header))}; claims {cut(redact.shape(claims))}", flags


def shown(address: str) -> str:
    """An address with no query value but a protocol constant's: client ids, states, codes and challenges are <redacted>."""
    parts = urlsplit(address)

    def names(text: str) -> str:
        pairs = parse_qsl(text, keep_blank_values=True)
        return '&'.join(f"{key}={quote(value, safe='+:/') if key in OPEN_PARAMS else redact.SECRET}" for key, value in pairs)

    host = parts.hostname or ''
    out = f"{parts.scheme}://{host}{f':{parts.port}' if parts.port else ''}{parts.path}" if host else parts.path
    return out + (f'?{names(parts.query)}' if parts.query else '') + (f'#{names(parts.fragment)}' if '=' in parts.fragment else '')


def fields_of(text: str | None) -> dict:
    """A request body's fields: a form-encoded or JSON body, name to value. Held in memory to be classified, never shown."""
    if not text:
        return {}
    try:
        parsed = json.loads(text)
        return {str(k): v for k, v in parsed.items()} if isinstance(parsed, dict) else {}
    except ValueError:
        return dict(parse_qsl(text, keep_blank_values=True)) if '=' in text else {}
