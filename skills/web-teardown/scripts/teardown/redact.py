"""What may leave the private folder: credential values become <redacted>, bodies only their shape."""
from __future__ import annotations

import json
import re
from urllib.parse import parse_qsl, unquote, unquote_plus, urlencode, urlsplit, urlunsplit

SECRET = '<redacted>'
TOKEN_MARK = '<token>'  # in a path, where the rest stays readable
JWT = re.compile(r'(?<![A-Za-z0-9])eyJ[\w-]{4,}(?:\.[\w-]*){1,4}')  # three parts, a JWE five; the first is base64 of '{"'; not inside a word
OPAQUE = re.compile(r'[\w-]{24,}')
HEX = re.compile(r'[0-9a-fA-F]{32,}')
KNOWN = re.compile(  # formats a vendor documents, whatever their case; a value that merely starts alike is shorter
    r'(?:(?:AKIA|ASIA)[A-Z0-9]{16}|ya29\.[\w-]{30,}|gh[pousr]_[A-Za-z0-9]{36,}|xox[abpr]-\d+-[\w-]{10,}'
    r'|[sr]k_live_[A-Za-z0-9]{24,}|AIza[\w-]{35})(?![\w-])', re.I)
MATRIX_PARAM = re.compile(r';([^;=/]+)=([^;/]+)')
BASE64 = re.compile(r'[A-Za-z0-9+/]{24,}={0,2}')  # standard alphabet; a plain path has slashes and none of + =
UUID = re.compile(r'[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}')
SECRET_HEADERS = {'authorization', 'proxy-authorization', 'cookie', 'set-cookie', 'api-key', 'x-api-key',
                  'x-auth-token', 'x-csrf-token', 'x-xsrf-token', 'csrf-token', 'x-amz-security-token',
                  'x-goog-api-key'}
SECRET_HEADER_WORDS = re.compile(r'token|secret|api-?key|csrf|xsrf|session|signature|password|auth', re.I)
NAMES_NOT_VALUES = {'www-authenticate', 'access-control-allow-headers', 'access-control-expose-headers',
                    'access-control-request-headers', 'vary'}  # their values name headers; they hold none
URL_HEADERS = {'content-security-policy', 'content-security-policy-report-only', 'report-to', 'reporting-endpoints',
               'link', 'location', 'refresh', 'content-location', 'nel'}  # values that hold addresses
URL_IN_TEXT = re.compile(r'https?://[^\s\'"<>]+')
URL_IN_HEADER = re.compile(r'https?://[^\s;,\'"<>]+')  # a header value's `;` and `,` separate its parts
SECRET_PARAMS = re.compile(r'(access_|id_|refresh_)?token|code|state|sid|jsessionid|phpsessid|session_id|aspsessionid\w*|nonce|_?csrf|xsrf|api_?key|key|signature|sig'
                           r'|password|passwd|pass|secret|session(id)?|auth|jwt|ticket'
                           r'|client_id|client[-_]request[-_]id|code_(?:challenge|verifier)|login_hint|id_token_hint|assertion|client_assertion'
                           r'|saml(?:request|response)|relaystate|x[-_](?:amz|goog)[-_](?:credential|security[-_]token)', re.I)  # an OAuth or SAML sign-in address's own values
SECRET_PARAM_WORDS = re.compile(  # a compound name ending or starting in one of them: x-algolia-api-key, auth_code
    r'(?:^|[-_.])(?:api[-_]?key|apikey|token|tk|secret|password|signature|csrf|xsrf|session(?:id)?|auth|jwt'
    r'|cf[-_]chl)(?:$|[-_.])', re.I)  # cf_chl: Cloudflare's challenge parameters, __cf_chl_rt_tk and its kin


def header(name: str, value: str) -> str:
    name = name.lower()
    if name in NAMES_NOT_VALUES:
        return value
    if name in SECRET_HEADERS or SECRET_HEADER_WORDS.search(name):
        return SECRET
    if name in URL_HEADERS:
        if name in ('location', 'content-location') and value.startswith('/'):
            return url(value)
        return URL_IN_HEADER.sub(lambda found: url(found.group(0)), value)
    return value


def url(address: str, depth: int = 0) -> str:
    """The address with each credential-like query or fragment parameter's value redacted."""
    try:
        parts = urlsplit(address)
        port = '*' if parts.netloc.endswith(':*') else parts.port  # a CSP source's any-port
    except ValueError:
        return SECRET
    query = redact_params(parts.query, depth)
    fragment = redact_fragment(parts.fragment, depth)
    netloc = parts.hostname or ''
    if port:
        netloc += f':{port}'  # '*' too: a CSP source's any-port
    path = '/'.join(blank_tokens(segment, TOKEN_MARK) for segment in matrix_names(parts.path).split('/'))
    return urlunsplit((parts.scheme, netloc, path, query, fragment))  # user:password@ dropped


def redact_fragment(fragment: str, depth: int = 0) -> str:
    """A parameter list, or a hash route read as a path, with its own query if it has one."""
    route, mark, query = fragment.partition('?')
    if '=' in (route if mark else fragment) and not matrix_route(route):
        return redact_params(fragment, depth)
    route = '/'.join(blank_tokens(segment, TOKEN_MARK) for segment in matrix_names(route).split('/'))
    return route + mark + redact_params(query, depth)


def matrix_names(path: str) -> str:
    """Each `;name=value` of a path whose name is secret, blanked as a query parameter of that name is."""
    return MATRIX_PARAM.sub(lambda p: f';{p[1]}={SECRET}' if secret_param(p[1]) else p[0], path)


def matrix_route(route: str) -> bool:
    """`/s;k=…`: a `;` before the first `=` and no `&`, which a parameter list shaped like a route has not."""
    return route.startswith(('/', '!/')) and '&' not in route and ';' in route.partition('=')[0]


NESTING = 3  # an address in a value in a value; deeper is a redirect loop, blanked whole


def redact_value(value: str, depth: int = 0) -> str:
    """A path or URL held by a value is read as an address, and kept as written unless that removes something."""
    if credential_like(value) or not value.lower().startswith(('/', 'http://', 'https://')):
        return blank_tokens(value, SECRET)
    if depth >= NESTING:
        return SECRET
    nested = url(value, depth + 1)
    removed = SECRET in nested or TOKEN_MARK in nested or '@' in value.partition('//')[2].partition('/')[0]
    return nested if removed else value


def blank_tokens(value: str, mark: str) -> str:
    """The value as a token, or each part after a `;`, `=` or `:` that is one (;jsessionid=…, share:…).
    A token beside a file extension (`<token>.pdf`) is not split, so it stays."""
    if credential_like(value):
        return mark
    return ''.join(mark if credential_like(part) or credential_like(unquote(part)) else part
                   for part in re.split(r'([;=:])', value))


def credential_like(value: str) -> bool:
    """A JWT, or a long opaque token: 24 or more URL-safe characters mixing letters and digits in both
    cases, or 32 or more hex digits. A UUID, a slug or a hashed file name is an id, not a secret."""
    if JWT.search(value) or KNOWN.match(value):
        return True
    if BASE64.fullmatch(value) and ('+' in value or value.endswith('=')) and value.count('+') * 16 <= len(value) and re.search(r'\d', value) \
            and re.search(r'[a-z]', value) and re.search(r'[A-Z]', value):
        return True
    if UUID.fullmatch(value) or not OPAQUE.fullmatch(value) or not re.search(r'\d', value):
        return False
    return bool(HEX.fullmatch(value)) or (bool(re.search(r'[a-z]', value)) and bool(re.search(r'[A-Z]', value)))


def text(words: str) -> str:
    """Free text, such as a failure message, with every address in it redacted."""
    return URL_IN_TEXT.sub(lambda found: url(found.group(0)), words)


def redact_params(text: str, depth: int = 0) -> str:
    if not text:
        return text
    pairs = parse_qsl(text, keep_blank_values=True)
    written = [chunk.partition('=')[2] for chunk in text.split('&') if chunk]  # parse_qsl reads a raw `+` as a space
    return urlencode([(k, SECRET if secret_param(k) or structured(v) or ('+' in raw and random_like(unquote(raw)) and credential_like(unquote(raw)))
                       else redact_value(v, depth)) for (k, v), raw in zip(pairs, written)], safe='<>')


def random_like(raw: str) -> bool:
    """Padded, or switching between upper, lower, digit and sign as often as random base64 does (about two
    in three neighbours); words joined by `+` (Windows11+Professional) switch far less."""
    kinds = ['l' if c.islower() else 'u' if c.isupper() else 'd' if c.isdigit() else 'o' for c in raw]
    return raw.endswith('=') or sum(a != b for a, b in zip(kinds, kinds[1:])) >= (len(raw) - 1) / 2


def secret_param(name: str) -> bool:
    return bool(SECRET_PARAMS.fullmatch(name) or SECRET_PARAM_WORDS.search(name))


def structured(value: str) -> bool:
    """A JSON object or list in a query value (GraphQL variables, tRPC input) is a body in disguise."""
    if not value.lstrip().startswith(('{', '[')):
        return False
    try:
        return isinstance(json.loads(value), (dict, list))
    except ValueError:
        return False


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


DATA_KEY = re.compile(r'\d+|[0-9a-f]{8}-[0-9a-f-]{27}|[0-9a-f]{16,}|[^@\s]+@[^@\s]+|.{40,}', re.I)
MAP_KEYS = 30  # an object with more keys than this is a map keyed by data, not a record
SHAPE_LIMIT = 400
STAND_INS = (  # (a string's format, the stand-in that keeps it), for tools that infer schemas from samples
    (re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', re.I), '00000000-0000-4000-8000-000000000000'),
    (re.compile(r'\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}.*'), '1970-01-01T00:00:00Z'),
    (re.compile(r'\d{4}-\d{2}-\d{2}'), '1970-01-01'),
    (re.compile(r'[^@\s]+@[^@\s]+\.[a-z]{2,}', re.I), 'user@example.com'),
    (re.compile(r'https?://\S+', re.I), 'https://example.com/'),
)


def keyed_by_data(value: dict) -> bool:
    return len(value) > MAP_KEYS or all(DATA_KEY.fullmatch(str(key)) for key in value)


def shape(value, depth: int = 0) -> str:
    """A JSON value as its keys and types, never its values: {items: [{id: number}], next: string}."""
    if depth > 8:
        return '…'
    if isinstance(value, dict):
        if not value:
            return '{}'
        if keyed_by_data(value):
            return '{<key>: ' + shape(next(iter(value.values())), depth + 1) + '}'
        return '{' + ', '.join(f'{key}: {shape(item, depth + 1)}' for key, item in value.items()) + '}'
    if isinstance(value, list):
        return f'[{shape(value[0], depth + 1)}]' if value else '[]'
    if isinstance(value, bool):
        return 'boolean'
    if isinstance(value, (int, float)):
        return 'number'
    return 'null' if value is None else 'string'


def body_shape(text: str | None) -> str | None:
    """The shape of a JSON body, cut to a table cell's length; None when it is not JSON."""
    try:
        found = shape(json.loads(text))
    except (TypeError, ValueError):
        return None
    return found if len(found) <= SHAPE_LIMIT else found[:SHAPE_LIMIT - 1] + '…'


def stand_in(value):
    """The value with every scalar replaced by a stand-in of its type and format."""
    if isinstance(value, dict):
        if value and keyed_by_data(value):
            return {'key': stand_in(next(iter(value.values())))}
        return {key: stand_in(item) for key, item in value.items()}
    if isinstance(value, list):
        return [stand_in(item) for item in value[:3]]
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return 0
    if isinstance(value, float):
        return 0.5
    if value is None:
        return None
    return next((kept for pattern, kept in STAND_INS if pattern.fullmatch(value)), 'string')


def stand_in_text(text: str) -> str:
    """A query or form value's stand-in: JSON by its stand-in, digits by 0, the rest by format."""
    try:
        parsed = json.loads(text)
        if isinstance(parsed, (dict, list)):
            return json.dumps(stand_in(parsed))
    except ValueError:
        pass
    return '0' if text.isdigit() else stand_in(text)


# What a person types and a recording must not keep: no password rests on disk, even in the private
# folder: the owner signs in, and the run may watch but never keep the password. Names only decide; a
# value is blanked, the field's name stays.
PASSWORD_NAME = re.compile(r'password|passwd|passcode|passphrase|pwd|(?:^|[-_.\[ ])(?:pass|pin|otp|totp|cvv|cvc)(?:$|[-_.\] ])'
                           r'|(?:mfa|verification|security|one[-_]?time)[-_]?(?:code|token|password)|card[-_]?number', re.I)
MULTIPART_FIELD = re.compile(r'(Content-Disposition:[^\r\n]*?name="([^"]*)"[^\r\n]*\r?\n(?:[^\r\n]+\r?\n)*\r?\n)(.*?)(\r?\n--)',
                             re.S)
BODY_KEYS = ('postData', 'body', 'requestBody', 'data')  # where a request log may keep what was sent


def password_name(name: str) -> bool:
    return bool(PASSWORD_NAME.search(name))


def scrub_pairs(text: str, separator: str = '&') -> str:
    """A form-encoded string with the value of each password-like field blanked."""
    def one(pair: str) -> str:
        name, equals, _ = pair.partition('=')
        return f'{name}={SECRET}' if equals and password_name(unquote_plus(name)) else pair

    return separator.join(one(pair) for pair in text.split(separator))


def scrub_json(value):
    if isinstance(value, dict):
        return {key: SECRET if password_name(str(key)) else scrub_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [scrub_json(item) for item in value]
    return value


def scrub_body(text: str) -> str:
    """A request body as JSON, multipart or form-encoded text, its password-like fields blanked."""
    try:
        parsed = json.loads(text)
        if isinstance(parsed, (dict, list)):
            return json.dumps(scrub_json(parsed), ensure_ascii=False)
    except ValueError:
        pass
    if 'Content-Disposition' in text:
        return MULTIPART_FIELD.sub(lambda m: m.group(1) + (SECRET if password_name(m.group(2)) else m.group(3)) + m.group(4), text)
    return scrub_pairs(text)


def scrub_address(address: str) -> str:
    """The address with password-like query or fragment parameters blanked (credentials as such: see url())."""
    head, hash_, fragment = address.partition('#')
    base, mark, query = head.partition('?')
    return base + mark + scrub_pairs(query) + hash_ + (scrub_pairs(fragment) if '=' in fragment else fragment)


def scrub_request(request: dict) -> None:
    """One HAR entry's request, or one request-log item, in place."""
    post = request.get('postData')
    if isinstance(post, dict):
        if isinstance(post.get('text'), str):
            post['text'] = scrub_body(post['text'])
        for param in post.get('params') or []:
            if password_name(str(param.get('name', ''))):
                param['value'] = SECRET
    for key in BODY_KEYS:
        if isinstance(request.get(key), str):
            request[key] = scrub_body(request[key])
        elif isinstance(request.get(key), (dict, list)) and key != 'postData':
            request[key] = scrub_json(request[key])
    for query in request.get('queryString') or []:
        if password_name(str(query.get('name', ''))):
            query['value'] = SECRET
    if isinstance(request.get('url'), str):
        request['url'] = scrub_address(request['url'])


def scrub_har(path) -> bool:
    """A recorded HAR with every request's typed passwords blanked; False when it cannot be read."""
    try:
        data = json.loads(path.read_text())
        for entry in data['log']['entries']:
            scrub_request(entry['request'])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    path.write_text(json.dumps(data, ensure_ascii=False))
    return True
