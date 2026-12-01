"""Authentication: where the session lives, what the tokens look like, and how signing in works.

Read from the baseline pages (HAR, rendered HTML, cookie jar, storage) and from the journey steps
(request logs, jar and storage after each step), so a sign-in the owner took in the visible browser
is evidence too. Only names, flags and shapes leave: a cookie, a storage value, a token or a
password never does, and a JWT shows as its header and claim names with value types. This module
collects what the run shows; auth_items.py turns it into evidence.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from .. import redact
from . import auth_items
from . import auth_signals as sig
from .security_headers import jar_flags
from .stack import site

QUESTION = 'authentication'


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
    journey: str = ''

    @property
    def host(self) -> str:
        return urlsplit(self.url).hostname or ''

    @property
    def source(self) -> dict:
        return {'load': self.load, 'request': f'{self.method} {sig.shown(self.url)}', 'status': self.status}

    @cached_property
    def fields(self) -> dict:
        return sig.fields_of(self.post)

    @cached_property
    def answer(self) -> dict:
        return sig.fields_of(self.response)


def from_har(entry: dict) -> Seen:
    request, response = entry['request'], entry['response']
    lower = lambda pairs: {h['name'].lower(): str(h.get('value', '')) for h in pairs}  # noqa: E731
    answer = lower(response.get('headers', []))
    return Seen(request['method'], request['url'], lower(request.get('headers', [])),
                (request.get('postData') or {}).get('text') or '', response.get('status'), answer.get('location'),
                response.get('content', {}).get('mimeType', ''), str(entry.get('_resourceType', '')), 'first',
                response.get('content', {}).get('text'))


def from_log(item: dict, load: str, journey: str) -> Seen:
    lower = lambda found: {str(k).lower(): str(v) for k, v in (found or {}).items()}  # noqa: E731
    return Seen(item.get('method', 'GET'), item.get('url', ''), lower(item.get('headers')), item.get('postData') or '',
                item.get('status'), lower(item.get('responseHeaders')).get('location'), item.get('mimeType') or '',
                item.get('resourceType', ''), load, journey=journey)


class Markup(HTMLParser):
    """What a rendered page offers: its links, its meta names and its forms with their fields' names and types."""

    def __init__(self):
        super().__init__()
        self.links, self.metas, self.forms, self.form = [], [], [], None

    def handle_starttag(self, tag, attrs):
        found = {key.lower(): value or '' for key, value in attrs}
        if tag == 'a' and found.get('href'):
            self.links.append(found['href'])
        elif tag == 'meta' and found.get('name'):
            self.metas.append(found['name'])
        elif tag == 'form':
            self.form = {'action': found.get('action', ''), 'method': (found.get('method') or 'get').upper(), 'fields': []}
            self.forms.append(self.form)
        elif tag in ('input', 'select', 'textarea', 'button') and self.form is not None and found.get('name'):
            self.form['fields'].append({'name': found['name'], 'type': found.get('type') or tag,
                                        'autocomplete': found.get('autocomplete', '')})

    def handle_endtag(self, tag):
        if tag == 'form':
            self.form = None


@dataclass
class Signals:
    """What the run's pages and steps show, added up; its items are rebuilt after each addition."""
    own: set = field(default_factory=set)
    signed_in: bool = False
    requests: list = field(default_factory=list)
    sign_in_journeys: set = field(default_factory=set)
    cookies: dict = field(default_factory=dict)  # session cookies by (name, domain)
    csrf_cookies: dict = field(default_factory=dict)
    storage: dict = field(default_factory=dict)  # token-like web storage by 'localStorage key'
    jwts: dict = field(default_factory=dict)  # where a JWT was found -> (its decoded parts, where it was seen)
    links: list = field(default_factory=list)
    metas: list = field(default_factory=list)
    forms: list = field(default_factory=list)
    bot: list = field(default_factory=list)  # (page, a bot check the first load showed)
    cleared: bool = False  # the owner took a step that clears a challenge in the browser

    def add_page(self, page: dict, capture: dict) -> None:
        self.own.add(site(urlsplit(page['url']).hostname or ''))  # the address asked for: a redirect may leave the site
        self.add_requests([from_har(entry) for entry in (capture.get('har') or {}).get('log', {}).get('entries', [])])
        self.add_jar(capture.get('cookies') or [], {'load': 'first', 'file': 'cookies.json'}, page['page'])
        self.add_storage(capture.get('storage') or {}, {'load': 'first', 'file': 'storage.json'}, page['page'])
        markup = Markup()
        markup.feed(capture.get('rendered') or '')
        base, where = page.get('final_url') or page['url'], {'load': 'first', 'file': 'rendered.html'}
        self.links += [(urljoin(base, href), where) for href in markup.links]
        self.metas += [(name, where) for name in markup.metas if sig.CSRF_NAME.search(name)]
        self.forms += [({**form, 'action': urljoin(base, form['action'])}, where) for form in markup.forms]
        entries = (capture.get('har') or {}).get('log', {}).get('entries', [])
        self.bot += [(page['page'], found) for found in sig.bot_checks(
            entries, capture.get('rendered'), [str(c.get('name', '')) for c in capture.get('cookies') or []])]

    def add_run(self, run: Path, notes: dict) -> None:
        self.signed_in = bool(notes.get('signed_in'))
        self.own.add(site(str(notes.get('host', '')).split(':')[0]))
        self.sign_in_journeys = {j['id'] for j in notes.get('journeys', []) if sig.SIGN_IN_JOURNEY.search(j['name'])}
        root = run / 'capture/journeys'
        for step in sorted(root.glob('j*/s*')) if root.is_dir() else []:
            load = f'journey step {step.parent.name}/{step.name}'
            read = lambda name: json.loads((step / name).read_text()) if (step / name).is_file() else None  # noqa: E731
            self.add_requests([from_log(item, load, step.parent.name) for item in read('requests.json') or []
                               if isinstance(item, dict)])
            self.add_jar(read('cookies.json') or [], {'load': load, 'file': 'cookies.json'}, '')
            self.add_storage(read('storage.json') or {}, {'load': load, 'file': 'storage.json'}, '')
            record = read('step.json') or {}
            self.cleared |= record.get('by') == 'owner' and bool(sig.CHALLENGE_STEP.search(record.get('label', '')))

    def add_requests(self, requests: list[Seen]) -> None:
        self.requests += requests
        for seen in requests:
            for header in sig.TOKEN_HEADERS:
                tokens = sig.jwts_in(seen.headers.get(header))
                if tokens:
                    self.jwts.setdefault('Authorization header' if header == 'authorization' else f'{header} header',
                                         (tokens[0], seen.source))
            if seen.method == 'POST' or sig.AUTH_PATH.search(urlsplit(seen.url).path):  # a sign-in answers with its token
                for key, value in seen.answer.items():
                    tokens = sig.jwts_in(value)
                    if tokens:
                        self.jwts.setdefault(f'response body {key} ({auth_items.label(self, seen)})', (tokens[0], seen.source))

    def add_jar(self, jar: list, where: dict, page: str) -> None:
        for cookie in jar:
            name, domain = str(cookie.get('name', '')), str(cookie.get('domain', '')).lstrip('.')
            tokens = sig.jwts_in(str(cookie.get('value', '')))
            if (name, domain) in self.cookies or (name, domain) in self.csrf_cookies:
                continue
            if sig.CSRF_NAME.search(name):
                self.csrf_cookies[(name, domain)] = {'flags': jar_flags(cookie, domain), 'source': where}
            elif sig.SESSION_COOKIE.search(name) or tokens:
                party = 'first-party' if site(domain) in self.own else 'identity provider'
                self.cookies[(name, domain)] = {'flags': {**jar_flags(cookie, domain), 'holds': 'JWT' if tokens else 'opaque',
                                                          'party': party}, 'source': where, 'page': page}
                for token in tokens[:1]:
                    self.jwts.setdefault(f'cookie {name}', (token, where))

    def add_storage(self, dump: dict, where: dict, page: str) -> None:
        for area in ('local', 'session'):
            for key, value in (dump.get(area) or {}).items():
                text = value if isinstance(value, str) else json.dumps(value)
                name = f'{area}Storage {key}'
                tokens = sig.jwts_in(text)
                parsed = structure(text)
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


def structure(text: str):
    try:
        parsed = json.loads(text) if text.lstrip()[:1] in ('{', '[') else None
    except ValueError:
        return None
    return parsed if isinstance(parsed, (dict, list)) else None


def analyze(page: dict, capture: dict, evidence) -> None:
    signals = evidence.state(QUESTION, Signals)
    signals.add_page(page, capture)
    evidence.replace(QUESTION, auth_items.KINDS, auth_items.items(signals))


def analyze_run(run: Path, evidence) -> None:
    signals = evidence.state(QUESTION, Signals)
    signals.add_run(run, json.loads((run / 'run.json').read_text()))
    evidence.replace(QUESTION, auth_items.KINDS, auth_items.items(signals))
