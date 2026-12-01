"""What may leave the private folder: credential values become <redacted>, bodies only their shape."""
from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

SECRET = '<redacted>'
SECRET_HEADERS = {'authorization', 'proxy-authorization', 'cookie', 'set-cookie', 'api-key', 'x-api-key',
                  'x-auth-token', 'x-csrf-token', 'x-xsrf-token', 'csrf-token', 'x-amz-security-token',
                  'x-goog-api-key'}
SECRET_HEADER_WORDS = re.compile(r'token|secret|api-?key|csrf|xsrf|session|signature|password|auth', re.I)
NAMES_NOT_VALUES = {'www-authenticate', 'access-control-allow-headers', 'access-control-expose-headers',
                    'access-control-request-headers', 'vary'}  # their values name headers; they hold none
URL_IN_TEXT = re.compile(r'https?://[^\s\'"<>]+')
SECRET_PARAMS = re.compile(r'(access_|id_|refresh_)?token|code|state|nonce|_?csrf|xsrf|api_?key|key|signature|sig'
                           r'|password|passwd|pass|secret|session(id)?|auth|jwt|ticket', re.I)


def header(name: str, value: str) -> str:
    name = name.lower()
    if name in NAMES_NOT_VALUES:
        return value
    return SECRET if name in SECRET_HEADERS or SECRET_HEADER_WORDS.search(name) else value


def url(address: str) -> str:
    """The address with each credential-like query or fragment parameter's value redacted."""
    try:
        parts = urlsplit(address)
    except ValueError:
        return SECRET
    query = redact_params(parts.query)
    fragment = redact_params(parts.fragment) if '=' in parts.fragment else parts.fragment
    netloc = parts.hostname or ''
    if parts.port:
        netloc += f':{parts.port}'
    return urlunsplit((parts.scheme, netloc, parts.path, query, fragment))  # user:password@ dropped


def text(words: str) -> str:
    """Free text, such as a failure message, with every address in it redacted."""
    return URL_IN_TEXT.sub(lambda found: url(found.group(0)), words)


def redact_params(text: str) -> str:
    if not text:
        return text
    pairs = parse_qsl(text, keep_blank_values=True)
    return urlencode([(k, SECRET if SECRET_PARAMS.fullmatch(k) else v) for k, v in pairs], safe='<>')


def cookie(set_cookie: str) -> tuple[str, dict]:
    """A Set-Cookie value as its name and flags; the value itself never leaves."""
    name, *attributes = [part.strip() for part in set_cookie.split(';')]
    name = name.split('=', 1)[0].strip()
    seen = {}
    for attribute in attributes:
        key, _, value = attribute.partition('=')
        seen[key.strip().lower()] = value.strip()
    prefix = next((p for p in ('__Host-', '__Secure-') if name.startswith(p)), None)
    return name, {'secure': 'secure' in seen, 'httponly': 'httponly' in seen,
                  'samesite': seen.get('samesite') or None, 'persistent': 'max-age' in seen or 'expires' in seen,
                  'domain': seen.get('domain') or None, 'path': seen.get('path') or None, 'prefix': prefix}
