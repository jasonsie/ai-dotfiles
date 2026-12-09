"""Data flow: where a page's data comes from, where it is held and how it reaches the page.

What the server embedded in its HTML (hydration payloads, by shape, and the requests a transfer cache
replays), the state and client-cache
libraries the code and fingerprints found, client storage by key names, endpoints polled on a timer,
live channels, and each journey step as action, requests and change. Every value is cut to names
and shapes: a payload's keys and types, a store's slice names, never a value. The analysis adds up
across the run's pages, so its page-level items are rebuilt after each page.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from html.parser import HTMLParser
import json
from pathlib import Path
from statistics import median
import re
from urllib.parse import parse_qsl, unquote, urldefrag, urlencode, urljoin, urlsplit, urlunsplit

from .. import dom, hars, loading, redact, regions
from . import api, flows
from .security_headers import main_document, source

QUESTION = 'data-flow'
KINDS = {'hydration', 'transfer-cache', 'state-library', 'client-cache', 'storage', 'polling'}
ASSIGNMENT = re.compile(r'(?:window|self|globalThis)\.(__[A-Za-z0-9_]+)\s*=\s*')
STATE_NAME = re.compile(r'STATE|DATA|STORE|PROPS|CONTEXT|CACHE|^__(?:NUXT|remixContext|staticRouterHydrationData)__?$', re.I)
FLIGHT = re.compile(r'self\.__next_f\.push\(')
EMBEDDED_STORES = {  # a key inside a payload that holds a whole store or cache, by name
    'dehydratedstate': 'dehydratedState', 'initialapollostate': 'initialApolloState', '__apollo_state__': '__APOLLO_STATE__',
    'apollostate': 'apolloState', 'initialreduxstate': 'initialReduxState', 'reduxstate': 'reduxState',
    'preloadedstate': 'preloadedState', 'initialstate': 'initialState', 'zustandstate': 'zustandState'}
APOLLO_ROOTS = ('ROOT_QUERY', 'ROOT_MUTATION', 'ROOT_SUBSCRIPTION', '__META')
MAX_DEPTH = 5
STATE, CACHE = 'state-library', 'client-cache'
CATALOG = {  # what a library item or fingerprint is called, lower-cased: (the name here, its role)
    'redux': ('Redux', STATE), '@reduxjs/toolkit': ('Redux', STATE), 'react-redux': ('Redux', STATE),
    'redux persist': ('Redux Persist', STATE), 'redux-persist': ('Redux Persist', STATE), 'zustand': ('Zustand', STATE),
    'mobx': ('MobX', STATE), 'mobx-react': ('MobX', STATE), 'mobx-state-tree': ('MobX', STATE), 'vuex': ('Vuex', STATE),
    'pinia': ('Pinia', STATE), 'recoil': ('Recoil', STATE), 'jotai': ('Jotai', STATE), 'valtio': ('Valtio', STATE),
    'xstate': ('XState', STATE), 'ngrx': ('NgRx', STATE), '@ngrx/store': ('NgRx', STATE),
    'tanstack query': ('TanStack Query', CACHE), '@tanstack/react-query': ('TanStack Query', CACHE),
    '@tanstack/vue-query': ('TanStack Query', CACHE), 'react-query': ('TanStack Query', CACHE), 'swr': ('SWR', CACHE),
    'apollo client': ('Apollo Client', CACHE), '@apollo/client': ('Apollo Client', CACHE), 'apollo': ('Apollo Client', CACHE),
    'urql': ('urql', CACHE), '@urql/core': ('urql', CACHE), 'rtk query': ('RTK Query', CACHE),
    'relay': ('Relay', CACHE), 'react-relay': ('Relay', CACHE)}
PERSISTED = {  # where a library writes its state in the browser: a storage key pattern
    'Redux': r'^persist:', 'Redux Persist': r'^persist:', 'TanStack Query': r'REACT_QUERY_OFFLINE_CACHE',
    'Apollo Client': r'apollo-cache-persist'}
EMBEDDED_BY = {  # what of a page the server filled for a library: (a payload's name, a store's key inside a payload)
    'Redux': (r'PRELOADED|REDUX|INITIAL_STATE', r'^(?:initialReduxState|reduxState|preloadedState|initialState)'),
    'Apollo Client': (r'APOLLO', r'^(?:initialApolloState|apolloState|__APOLLO_STATE__)'),
    'TanStack Query': ('', r'^dehydratedState'), 'Vuex': (r'INITIAL_STATE|NUXT', ''), 'Pinia': (r'NUXT|PINIA', '')}
ID_PART = re.compile(r'[0-9a-f]{8}-[0-9a-f-]{27}|[0-9a-f]{16,}|\d{5,}|[^@\s:]+@[^@\s]+\.[a-z]{2,}', re.I)
ACCESS_KEY_ID = re.compile(r'(?:AKIA|ASIA)[0-9A-Z]{16}')  # AWS: too short and plain for public_words
POLL_CALLS, POLL_SPREAD, POLL_MIN_SECONDS = 3, 0.5, 0.5  # three calls, each gap within half the median, a median over 0.5 s
KEYS_SHOWN = 20
REPLAYS_FILED = 40  # a state payload can hold hundreds of answers
ASKED = ('no request for this path', 'path requested on another origin',  # how a replayed address was found
         'no request for this exact address', 'matched without its query', 'matched exactly')  # weakest first
DEFAULT_PORTS = {'http': 80, 'https': 443}
UNSEEN_TAGS = ('html', 'head', 'body', 'script', 'style', 'link', 'meta', 'noscript', 'template')


def analyze(page: dict, capture: dict, evidence) -> None:
    flow = evidence.state(QUESTION, Flow)
    flow.add(page, capture)
    evidence.replace(QUESTION, KINDS, flow.items(evidence))


def analyze_run(run: Path, evidence) -> None:
    """After every page: the live channels the API answer found, each journey step as action, requests and change."""
    for item in evidence.items['api']:
        if item['kind'] in ('websocket', 'event-stream'):
            style = 'WebSocket' if item['kind'] == 'websocket' else 'server-sent events'
            evidence.add(QUESTION, kind='channel', page=item['page'], name=item['name'], present=True,
                         value=f"{style}: {item['value']}", flags=item.get('flags') or {}, source=item['source'])
    root = run / 'capture/journeys'
    for folder in sorted(root.glob('j*')) if root.is_dir() else []:
        steps = [flows.read(step) for step in sorted(folder.glob('s*')) if (step / 'after.json').is_file()]
        own = urlsplit(steps[0]['before'].get('url') or '').hostname or '' if steps else ''
        for step in steps:
            found = step_flow(step, own)
            evidence.add(QUESTION, kind='step-flow', page='', name=f"{step['record']['step']} {step['record']['label']}",
                         present=True, value=found.pop('value'), flags=present(found),
                         source={'load': f"journey step {step['record']['step']}", 'file': 'requests.json'})
    evidence.add(QUESTION, kind='hint', page='', name='candidate-flow', present=True, value=candidate(evidence),
                 source={'load': 'first', 'file': 'computed from the items above'})


def candidate(evidence) -> str:
    """One line over the whole answer, for the agent to confirm or overrule: what the HTML carries, what is
    fetched, what holds the state, what survives a visit, what stays live, and how the steps were served."""
    items = evidence.items[QUESTION]
    names = lambda kind: [item['name'] for item in items if item['kind'] == kind]  # noqa: E731
    kept = []
    for item in items:
        kept += [where for where in item['flags'].get('persisted in', []) if where not in kept]
    steps = [item['flags']['served by'] for item in items if item['kind'] == 'step-flow']
    parts = {'embedded in the HTML': names('hydration'),
             'fetched': [item['name'] for item in evidence.items['api'] if item['kind'] == 'style'],
             'state held by': names(STATE), 'client cache': names(CACHE), 'browser storage': names('storage'),
             'kept across visits in': kept,
             'live': [f"{len(names('channel'))} channels"] if names('channel') else [], 'polled': names('polling')}
    found = [f"{label}: {', '.join(values)}" for label, values in parts.items() if values]
    if steps:
        found.append(f"journey steps: {sum(1 for served in steps if served == 'the network')} of {len(steps)} used the network")
    return '; '.join(found) or 'no state, storage or live data seen'


def step_flow(step: dict, own: str) -> dict:
    """One journey step: the action, the requests it caused (reads, writes, calls repeated like a poll) and
    what changed in the page and the browser's storage, with where the data most likely came from."""
    change = flows.change(step, own)
    requests = change['api']
    calls = Counter(flows.label(entry, own) for entry in map(flows.entry, step['requests'])
                    if api.is_call(entry) and not api.is_telemetry(entry))
    writes = [label for label in requests if re.fullmatch(r'(?:POST|PUT|PATCH|DELETE) \S+', label)]
    moved = change['navigation']
    changes = [moved] if moved != 'none' else []
    changes += [change['text change']] if change['text change'] else []
    changes += [f"stored {', '.join(change['storage added'])}"] if change['storage added'] else []
    changes += [f"cookie {', '.join(change['cookies added'])}"] if change['cookies added'] else []
    shown = ', '.join(requests[:3]) + (f' +{len(requests) - 3} more' if len(requests) > 3 else '')
    if requests or change['documents']:
        origin = 'the network'
    else:
        origin = 'the page: no request, so its state or cache held the data' if changes else 'nothing seen'
    return {'value': f"{step['record']['label']} → {shown or 'no request'} → {', '.join(changes) or 'no visible change'}",
            'action': step['record']['label'], 'by': step['record'].get('by'), 'requests': requests, 'writes': writes,
            'repeated': [f'{label} x{count}' for label, count in calls.items() if count >= POLL_CALLS],
            'navigation': moved, 'text change': change['text change'], 'storage added': change['storage added'],
            'storage removed': change['storage removed'], 'cookies added': change['cookies added'],
            'cookies removed': change['cookies removed'], 'served by': origin}


def key_name(key: str) -> str:
    """A storage key or cookie name, with ids and addresses in it as {id}."""
    return ID_PART.sub('{id}', str(key))[:80]


class Scripts(HTMLParser):
    """Each script's attributes and text, in document order."""

    def __init__(self):
        super().__init__()
        self.found: list[tuple[dict, str]] = []
        self.open: tuple[dict, list[str]] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == 'script':
            self.open = (dict(attrs), [])

    def handle_data(self, data):
        if self.open:
            self.open[1].append(data)

    def handle_endtag(self, tag):
        if tag == 'script' and self.open:
            self.found.append((self.open[0], ''.join(self.open[1])))
            self.open = None


def read_before_paint(html: str) -> list[tuple[str, str, int]]:
    """(storage, key, line) read by the classic inline scripts that run before anything is on screen: those in
    the head, and those in the body ahead of its first element."""
    found = []
    for node in dom.parse(html).elements():
        if node.tag == 'script':
            if 'src' not in node.attrs and node.attrs.get('type', '').strip().lower() in ('', 'text/javascript'):
                text = node.raw()
                found += [(area, key, node.line + text.count('\n', 0, at))
                          for area, key, at in loading.storage_reads(text)]
        elif node.tag not in UNSEEN_TAGS and node.within('body'):
            break
    return found


def hydration(html: str) -> list[tuple[str, str, dict]]:
    """The state a page's HTML carries: JSON script tags, `window.__X__ = {...}` assignments, and
    React Server Component chunks; each as (name, value, flags)."""
    parser = Scripts()
    parser.feed(html)
    found, chunks, flight_chars = [], 0, 0
    for attributes, text in parser.found:
        kind = (attributes.get('type') or '').lower()
        if kind == 'application/json' and text.strip():
            name = attributes.get('id') or (f"data-url {redact.url(attributes['data-url'])}" if attributes.get('data-url')
                                            else 'application/json')
            found.append(payload(name, parse(text), len(text)))
        count = len(FLIGHT.findall(text))
        if count:
            chunks, flight_chars = chunks + count, flight_chars + len(text)
        for assignment in ASSIGNMENT.finditer(text):
            if STATE_NAME.search(assignment.group(1)):
                decoded = parse(text, assignment.end())
                found.append(payload(assignment.group(1), decoded, len(text) - assignment.end()))
    if chunks:
        found.append(('self.__next_f', f'React Server Component payload in {chunks} chunks',
                      {'chunks': chunks, 'chars': flight_chars}))
    return found


def transfer_entries(html: str) -> list[tuple[str, str, dict]]:
    """(payload id, key, entry) of each HTTP response a state payload holds for the client to replay:
    Angular's transfer cache keeps the body `b` and the address `u` it answered."""
    parser = Scripts()
    parser.feed(html)
    found = []
    for attributes, text in parser.found:
        if (attributes.get('type') or '').lower() != 'application/json':
            continue
        value = parse(text)
        for key, item in value.items() if isinstance(value, dict) else ():
            if isinstance(item, dict) and 'b' in item and isinstance(item.get('u'), str):
                found.append((attributes.get('id') or 'application/json', key, item))
    return found


def private_words(text: str) -> bool:
    """Whether a path segment or query value holds an email, a token or key, or a long id."""
    words = unquote(text)
    return bool(ID_PART.search(words) or ACCESS_KEY_ID.search(words)) or regions.public_words(words) != words


def replayed_address(address: str) -> str:
    """A replayed address as it may be shown. The server made that call, so beyond redact.url its path
    and query can name a person or a key: each such segment or value goes, the route's words stay."""
    shown = redact.url(address)
    if shown == redact.SECRET:
        return shown
    parts = urlsplit(shown)
    path = '/'.join(redact.SECRET if private_words(segment) else segment for segment in parts.path.split('/'))
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    query = parts.query
    if any(private_words(value) for _, value in pairs):
        query = urlencode([(name, redact.SECRET if private_words(value) else value) for name, value in pairs], safe='<>')
    return urlunsplit((parts.scheme, parts.netloc, path, query, parts.fragment))


def place(address: str) -> tuple[tuple, str, str]:
    """(origin, path, query) of an address, a default port and a trailing slash aside."""
    parts = urlsplit(address)
    port = None if parts.port == DEFAULT_PORTS.get(parts.scheme) else parts.port
    return (parts.scheme, parts.hostname, port), parts.path.rstrip('/') or '/', parts.query


def compared(replayed: tuple[tuple, str, str], requests: list[tuple[tuple, str, str]]) -> int:
    """The index in ASKED of the closest request to a replayed address. The path alone is looked for too:
    a server may call another host (localhost, an internal name) for what the browser asks the site."""
    origin, path, query = replayed
    if replayed in requests:
        return ASKED.index('matched exactly')
    if any((origin, path) == request[:2] for request in requests):
        return ASKED.index('no request for this exact address' if query else 'matched without its query')
    if any(path == request[1] for request in requests):
        return ASKED.index('path requested on another origin')
    return ASKED.index('no request for this path')


def held_shape(body) -> str:
    return redact.body_shape(body if isinstance(body, str) else json.dumps(body)) or 'string'


def parse(text: str, start: int = 0):
    """The JSON object or list at `start`, or None when it is script code instead (a Nuxt 2 function call)."""
    try:
        value, _ = json.JSONDecoder().raw_decode(text.lstrip() if not start else text, start)
    except ValueError:
        return None
    return value if isinstance(value, (dict, list)) else None


def payload(name: str, value, chars: int) -> tuple[str, str, dict]:
    if value is None:
        return name, 'script code, not plain JSON', {'chars': chars}
    flags = {'chars': chars, 'top': top_keys(value), 'holds': embedded(value) or None}
    if isinstance(value, dict) and 'ROOT_QUERY' in value:  # its other keys are Type:id, an id each
        return name, apollo(value), {**flags, 'top': [key for key in value if key in APOLLO_ROOTS]}
    focus = ((value.get('props') or {}).get('pageProps') if isinstance(value, dict) else None) or value
    return name, redact.body_shape(json.dumps(focus)) or 'text', flags


def top_keys(value) -> list[str]:
    if not isinstance(value, dict):
        return []
    return ['<key>'] if redact.keyed_by_data(value) else [str(key) for key in value]


def embedded(value, depth: int = 0) -> list[str]:
    """Keys inside the payload that hold a whole store or cache; a dehydrated query cache with its query count."""
    if depth > MAX_DEPTH or not isinstance(value, dict) or redact.keyed_by_data(value):
        return []
    found = []
    for key, item in value.items():
        label = EMBEDDED_STORES.get(str(key).lower())
        if label:
            queries = item.get('queries') if isinstance(item, dict) else None
            found.append(f'{label} ({len(queries)} queries)' if isinstance(queries, list) else label)
        found += embedded(item, depth + 1)
    return found


def apollo(cache: dict) -> str:
    """An Apollo Client cache by the types it holds and the query fields at its root, never an id or a value."""
    types = Counter(key.split(':', 1)[0] for key in cache if ':' in key and key not in APOLLO_ROOTS)
    fields = []
    for key in cache.get('ROOT_QUERY') or {}:
        name = key.split('(', 1)[0]
        if name != '__typename' and name not in fields:
            fields.append(name)
    held = ', '.join(f'{name} {count}' for name, count in types.most_common()) or 'none'
    return f"cache entries: {held}; root fields: {', '.join(fields) or 'none'}"


def started(entry: dict) -> float | None:
    try:
        return datetime.fromisoformat(entry['startedDateTime']).timestamp()
    except (KeyError, TypeError, ValueError):
        return None


def present(flags: dict) -> dict:
    return {key: value for key, value in flags.items() if value}


class Flow:
    """What the data-flow analysis has seen so far, across the run's pages."""

    def __init__(self):
        self.payloads: dict[str, dict] = {}
        self.replays: dict[tuple[str, str], dict] = {}
        self.areas: dict[str, dict[str, dict]] = {'localStorage': {}, 'sessionStorage': {}}
        self.databases: dict[str, dict] = {}
        self.cookies: dict[str, dict] = {}
        self.polls: dict[str, dict] = {}
        self.reads: dict[str, dict[str, dict]] = {'localStorage': {}, 'sessionStorage': {}}  # before paint

    def add(self, page: dict, capture: dict) -> None:
        entries = hars.entries(capture.get('har'))
        document = main_document(entries, page)
        server = (document or {}).get('response', {}).get('content', {}).get('text') or ''
        for html, where in ((server, 'server HTML (HAR)'), (capture.get('rendered') or '', 'rendered.html')):
            for name, value, flags in hydration(html):
                self.payloads.setdefault(name, {'page': page['page'], 'value': value, 'flags': flags,
                                                'source': {'load': 'first', 'file': where}})
        self.replayed(page, document, entries, server)
        for area, key, line in read_before_paint(server):
            self.reads[area].setdefault(key_name(key), {
                'page': page['page'], 'source': {'load': 'first', 'file': 'server HTML (HAR)', 'line': line}})
        recorded = {'load': 'first', 'file': 'page-log.json'}
        stored = (capture.get('page_log') or {}).get('storage') or {}
        for label, area in (('localStorage', 'local'), ('sessionStorage', 'session')):
            for entry in stored.get(area) or []:
                self.areas[label].setdefault(key_name(entry.get('key')), {
                    'page': page['page'], 'chars': entry.get('chars'), 'shape': entry.get('shape'), 'source': recorded})
        for database in stored.get('databases') or []:
            self.databases.setdefault(key_name(database.get('name')), {'page': page['page'], 'source': recorded})
        for cookie in capture.get('cookies') or []:
            self.cookies.setdefault(key_name(cookie.get('name')), {
                'page': page['page'], 'httponly': bool(cookie.get('httpOnly')),
                'source': {'load': 'first', 'file': 'cookies.json'}})
        self.polling(page, entries)

    def replayed(self, page: dict, document: dict | None, entries: list[dict], server: str) -> None:
        """Each transfer-cache entry with the request it replays, both as the server's HTML writes them,
        and how that address compares with what the load that carried it asked for."""
        base = document['request']['url'] if document else page['url']
        asked = [urldefrag(entry['request']['url'])[0] for entry in entries]
        requests = [place(url) for url in asked]
        for payload_id, key, item in transfer_entries(server):
            try:
                address = urldefrag(urljoin(base, item['u']))[0]
                replayed = place(address)
            except ValueError:  # such as an unclosed IPv6 host or a port that is no number
                continue
            name = regions.public_words(f'{payload_id}')[:60]
            shown = key if key.isdigit() else regions.public_words(key)[:80]  # Angular's key is a hash of the request
            found = self.replays.setdefault((' '.join(filter(None, (name, shown))), replayed_address(address)), {
                'page': page['page'], 'pages': [], 'requested': 0, 'key': shown, 'status': item.get('s'),
                'body': held_shape(item['b']), 'source': {'load': 'first', 'file': f'server HTML (HAR) #{name}'}})
            found['pages'] += [] if page['page'] in found['pages'] else [page['page']]
            found['requested'] = max(found['requested'], compared(replayed, requests))

    def polling(self, page: dict, entries: list[dict]) -> None:
        """Endpoints the page called again and again at an even pace: a timer, not a user."""
        own = urlsplit(page.get('final_url') or page['url']).hostname or ''
        calls: dict[str, list[tuple[float, dict]]] = {}
        for entry in entries:
            moment = started(entry)
            if moment is not None and api.is_call(entry) and not api.is_telemetry(entry) \
                    and api.style(entry) != 'server-sent events':
                calls.setdefault(flows.label(entry, own), []).append((moment, entry))
        for label, found in calls.items():
            found.sort(key=lambda call: call[0])
            gaps = [later[0] - earlier[0] for earlier, later in zip(found, found[1:])]
            if len(found) >= POLL_CALLS and median(gaps) >= POLL_MIN_SECONDS \
                    and all(abs(gap - median(gaps)) <= POLL_SPREAD * median(gaps) for gap in gaps):
                self.polls.setdefault(label, {'page': page['page'], 'source': source(found[0][1]), 'calls': len(found),
                                              'seconds': round(median(gaps), 1)})

    def items(self, evidence) -> list[dict]:
        out = []

        def add(kind, name, found, value, flags=None):
            out.append({'kind': kind, 'page': found['page'], 'name': name, 'present': True, 'value': value,
                        'flags': flags or {}, 'source': found['source']})

        for name, found in self.payloads.items():
            add('hydration', name, found, found['value'], found['flags'])
        rest = len(self.replays) - REPLAYS_FILED
        for number, ((name, address), found) in enumerate(list(self.replays.items())[:REPLAYS_FILED]):
            asked = ASKED[found['requested']]
            add('transfer-cache', name, found, f"replays {address}; body {found['body']}; first load: {asked}",
                {'key': found['key'], 'replays': address,
                 'status': found['status'] if isinstance(found['status'], int) else None,
                 'requested by the first load': asked, 'pages': found['pages'],
                 **({'entries not filed': rest} if rest > 0 and not number else {})})
        for name, found in self.libraries(evidence):
            add(found['role'], name, found, found['value'], found['flags'])
        for label, found in self.areas.items():
            read = self.reads[label]
            if found or read:
                first = next(iter((found or read).values()))
                shapes = [f"{key}: {redact.body_shape(json.dumps(entry['shape']))}"
                          for key, entry in found.items() if entry['shape'] is not None]
                unwritten = [key for key in read if key not in found]
                value = f'{len(found)} keys: ' + ', '.join(list(found)[:KEYS_SHOWN]) if found else '0 keys stored'
                if unwritten:
                    value += '; read before paint, not stored: ' + ', '.join(unwritten[:KEYS_SHOWN])
                add('storage', label, first, value, present(
                    {'keys': len(found), 'json values': shapes, 'read before paint': list(read),
                     'read, not stored': unwritten}))
        if self.databases:
            add('storage', 'IndexedDB', next(iter(self.databases.values())), ', '.join(self.databases),
                {'databases': len(self.databases)})
        if self.cookies:
            hidden = [name for name, found in self.cookies.items() if found['httponly']]
            readable = [name for name in self.cookies if name not in hidden]
            add('storage', 'cookies', next(iter(self.cookies.values())), f'{len(self.cookies)} cookies, by name only',
                present({'httpOnly (the server alone reads them)': hidden, 'script-readable': readable}))
        for label, found in self.polls.items():
            add('polling', label, found, f"{found['calls']} calls, about one every {found['seconds']:g} s",
                {'calls': found['calls'], 'seconds': found['seconds']})
        return out

    def libraries(self, evidence) -> list[tuple[str, dict]]:
        """The state and cache libraries the code and the fingerprints found, each with where it keeps
        state: storage keys, store slices, and what the server filled in."""
        found: dict[str, dict] = {}
        for item in evidence.items['stack-and-hosting']:
            entry = CATALOG.get(item['name'].lower()) if item['kind'] in ('library', 'technology') else None
            if entry is None:
                continue
            how = 'fingerprint' if item['kind'] == 'technology' else 'source map' if 'source map' in str(item['value']) \
                else 'served code'
            record = found.setdefault(entry[0], {'role': entry[1], 'page': item['page'], 'source': item['source'],
                                                 'value': 'present', 'by': []})
            record['by'] += [how] if how not in record['by'] else []
            if re.match(r'\d', str(item['value'])):
                record['value'] = item['value']
        out = []
        for name, record in sorted(found.items(), key=lambda pair: pair[1]['role'] != STATE):
            slices, kept, embedded_by = [], [], []
            for label, keys in self.areas.items():
                for key, entry in keys.items():
                    if re.search(PERSISTED.get(name) or '(?!)', key):
                        kept.append(f'{label}: {key}')
                        slices += [k for k in top_keys(entry['shape']) if k not in slices]
            names, inside = EMBEDDED_BY.get(name, ('', ''))
            for payload_name, payload_found in self.payloads.items():
                if names and re.search(names, payload_name):
                    embedded_by.append(payload_name)
                    slices += [k for k in payload_found['flags'].get('top') or [] if k not in slices and name == 'Redux']
                embedded_by += [f'{payload_name}: {held}' for held in payload_found['flags'].get('holds') or []
                                if inside and re.match(inside, held)]
            flags = {'found by': record['by'], 'persisted in': kept, 'embedded by the server': embedded_by}
            if record['role'] == STATE:
                flags['slices'] = slices
            out.append((name, {**record, 'flags': present(flags)}))
        return out
