"""Authentication: where the session lives, what the tokens look like, and how signing in works.

Read from the baseline pages (HAR, rendered HTML, cookie jar, storage) and from the journey steps
(request logs, jar and storage after each step), so a sign-in the owner took in the visible browser
is evidence too. Only names, flags and shapes leave: a cookie, a storage value, a token or a
password never does, and a JWT shows as its header and claim names with value types.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import json
from pathlib import Path
from urllib.parse import urlsplit

from .. import redact
from . import auth_signals as sig
from .security_headers import jar_flags
from .stack import site

QUESTION = 'authentication'
KINDS = {'session', 'session-cookie', 'token-storage', 'bearer-header', 'jwt'}


@dataclass
class Seen:
    """One request, from a HAR entry or a request-log item, with only what this answer reads."""
    method: str
    url: str
    headers: dict
    post: str
    status: int | None
    location: str | None
    mime: str
    resource: str
    load: str
    response: str | None = None

    @property
    def host(self) -> str:
        return urlsplit(self.url).hostname or ''

    @property
    def source(self) -> dict:
        return {'load': self.load, 'request': f'{self.method} {sig.shown(self.url)}', 'status': self.status}


def from_har(entry: dict) -> Seen:
    request, response = entry['request'], entry['response']
    lower = lambda pairs: {h['name'].lower(): str(h.get('value', '')) for h in pairs}  # noqa: E731
    answer = lower(response.get('headers', []))
    return Seen(request['method'], request['url'], lower(request.get('headers', [])),
                (request.get('postData') or {}).get('text') or '', response.get('status'), answer.get('location'),
                response.get('content', {}).get('mimeType', ''), str(entry.get('_resourceType', '')), 'first',
                response.get('content', {}).get('text'))


def from_log(item: dict, load: str) -> Seen:
    lower = lambda found: {str(k).lower(): str(v) for k, v in (found or {}).items()}  # noqa: E731
    return Seen(item.get('method', 'GET'), item.get('url', ''), lower(item.get('headers')), item.get('postData') or '',
                item.get('status'), lower(item.get('responseHeaders')).get('location'), item.get('mimeType') or '',
                item.get('resourceType', ''), load)


@dataclass
class Signals:
    """What the run's pages and steps show, added up; its items are rebuilt after each addition."""
    own: set = field(default_factory=set)
    signed_in: bool = False
    requests: list = field(default_factory=list)
    cookies: dict = field(default_factory=dict)
    storage: dict = field(default_factory=dict)
    jwts: dict = field(default_factory=dict)

    def add_page(self, page: dict, capture: dict) -> None:
        self.own.add(site(urlsplit(page['url']).hostname or ''))  # the address asked for: a redirect may leave the site
        self.requests += [from_har(entry) for entry in (capture.get('har') or {}).get('log', {}).get('entries', [])]
        where = {'load': 'first', 'file': 'cookies.json'}
        self.add_jar(capture.get('cookies') or [], where, page['page'])
        self.add_storage(capture.get('storage') or {}, {'load': 'first', 'file': 'storage.json'}, page['page'])

    def add_run(self, run: Path, notes: dict) -> None:
        self.signed_in = bool(notes.get('signed_in'))
        self.own.add(site(str(notes.get('host', '')).split(':')[0]))
        root = run / 'capture/journeys'
        for step in sorted(root.glob('j*/s*')) if root.is_dir() else []:
            load = f'journey step {step.parent.name}/{step.name}'
            read = lambda name: json.loads((step / name).read_text()) if (step / name).is_file() else None  # noqa: E731
            self.requests += [from_log(item, load) for item in read('requests.json') or [] if isinstance(item, dict)]
            self.add_jar(read('cookies.json') or [], {'load': load, 'file': 'cookies.json'}, '')
            self.add_storage(read('storage.json') or {}, {'load': load, 'file': 'storage.json'}, '')

    def add_jar(self, jar: list, where: dict, page: str) -> None:
        for cookie in jar:
            name, domain = str(cookie.get('name', '')), str(cookie.get('domain', '')).lstrip('.')
            tokens = sig.jwts_in(str(cookie.get('value', '')))
            holds = 'JWT' if tokens else 'opaque'
            if (name, domain) in self.cookies or sig.CSRF_NAME.search(name) or not (sig.SESSION_COOKIE.search(name) or tokens):
                continue
            party = 'first-party' if site(domain) in self.own else 'identity provider'
            self.cookies[(name, domain)] = {'flags': {**jar_flags(cookie, domain), 'holds': holds, 'party': party}, 'source': where,
                                            'page': page}
            for token in tokens[:1]:
                self.jwts.setdefault(f'cookie {name}', (token, where))

    def add_storage(self, dump: dict, where: dict, page: str) -> None:
        for area in ('local', 'session'):
            for key, value in (dump.get(area) or {}).items():
                text = value if isinstance(value, str) else json.dumps(value)
                name = f'{area}Storage {key}'
                tokens = sig.jwts_in(text)
                parsed = self.structure(text)
                keyed = isinstance(parsed, dict) and {k.lower() for k in parsed} & sig.TOKEN_JSON_KEYS
                if name in self.storage or not (tokens or keyed or sig.STORAGE_KEY.search(key)):
                    continue
                if tokens and text.strip() == sig.JWT.findall(text)[0]:
                    holds = 'JWT'
                elif parsed is not None:
                    holds = f"JSON {sig.cut(redact.shape(parsed))}" + (' with a JWT' if tokens else '')
                else:
                    holds = 'opaque string'
                self.storage[name] = {'value': holds, 'flags': {'area': area, 'script-readable': True, 'jwts': len(tokens) or None},
                                      'source': where, 'page': page}
                for token in tokens[:1]:
                    self.jwts.setdefault(name, (token, where))

    @staticmethod
    def structure(text: str):
        try:
            parsed = json.loads(text) if text.lstrip()[:1] in ('{', '[') else None
        except ValueError:
            return None
        return parsed if isinstance(parsed, (dict, list)) else None

    def items(self) -> list[dict]:
        found = self.session_items()
        for name, (token, where) in self.jwts.items():
            value, flags = sig.jwt_shape(token)
            found.append({'kind': 'jwt', 'page': '', 'name': name, 'present': True, 'value': value, 'flags': flags, 'source': where})
        return found

    def bearer(self) -> list[dict]:
        """Each token-carrying request header: its scheme, what it holds, and the hosts it goes to."""
        groups: dict = {}
        for seen in self.requests:
            for header in sig.TOKEN_HEADERS:
                value = seen.headers.get(header)
                if not value:
                    continue
                scheme, _, credential = value.partition(' ')
                tokens = sig.jwts_in(credential or value)
                label = scheme if header == 'authorization' and scheme.lower() in sig.SCHEMES else 'other' if header == 'authorization' else ''
                found = groups.setdefault((header, label, 'JWT' if tokens else 'opaque'), {'hosts': Counter(), 'seen': seen})
                found['hosts'][seen.host] += 1
                if tokens:
                    self.jwts.setdefault('Authorization header' if header == 'authorization' else f'{header} header',
                                         (tokens[0], seen.source))
        out = []
        for (header, scheme, holds), found in groups.items():
            out.append({'kind': 'bearer-header', 'page': '', 'name': header.title(),
                        'present': True, 'value': f'{scheme} ({holds})' if scheme else holds,
                        'flags': {'requests': sum(found['hosts'].values()), 'hosts': sorted(found['hosts'])}, 'source': found['seen'].source})
        return out

    def session_items(self) -> list[dict]:
        bearer = self.bearer()
        out = []
        for (name, _), found in self.cookies.items():
            out.append({'kind': 'session-cookie', 'page': found['page'], 'name': name, 'present': True, 'value': redact.SECRET,
                        'flags': found['flags'], 'source': found['source']})
        for name, found in self.storage.items():
            out.append({'kind': 'token-storage', 'page': found['page'], 'name': name, 'present': True, 'value': found['value'],
                        'flags': found['flags'], 'source': found['source']})
        out += bearer
        parts, risks = [], []
        for (name, _), found in self.cookies.items():
            flags = found['flags']
            protections = (('HttpOnly', flags['httponly']), ('Secure', flags['secure']))
            kept = [word for word, on in protections if on] + ([f"SameSite={flags['samesite']}"] if flags['samesite'] else [])
            parts.append(f"cookie {name} ({', '.join(kept)})")
            if flags['party'] == 'first-party':
                risks += [f'session cookie {name} is not {word}' for word, on in protections if not on]
        for name, found in self.storage.items():
            parts.append(f"{name} ({found['value'].split(' {')[0]})")
            risks.append(f'token readable by scripts: {name}')
        for item in bearer:
            parts.append(f"{item['name']}: {item['value']} to {', '.join(item['flags']['hosts'])}")
        summary = {'kind': 'session', 'page': '', 'name': 'session', 'present': bool(parts),
                   'value': '; '.join(parts) or 'no session cookie, token storage or Authorization header seen',
                   'flags': {'signed in': self.signed_in, 'risks': risks or None}, 'source': {'load': 'first', 'file': 'cookies.json'}}
        return [summary, *out]


def analyze(page: dict, capture: dict, evidence) -> None:
    signals = evidence.state(QUESTION, Signals)
    signals.add_page(page, capture)
    evidence.replace(QUESTION, KINDS, signals.items())


def analyze_run(run: Path, evidence) -> None:
    signals = evidence.state(QUESTION, Signals)
    signals.add_run(run, json.loads((run / 'run.json').read_text()))
    evidence.replace(QUESTION, KINDS, signals.items())
