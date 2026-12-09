"""API: how the pages talk to their servers, by style, from the recorded traffic and the page recorder.

REST calls group into endpoints (method and path, with ids, UUIDs and hashes as parameters), GraphQL
calls into operations, tRPC calls into procedures, gRPC-web calls into methods. WebSocket and
server-sent event streams come from the page recorder: the HAR holds no WebSocket traffic. Every
body, variable set, input and message is cut to its shape. Telemetry (analytics, error and speed
beacons) is counted apart, by host. The analysis adds up across the run's pages, so its items are
rebuilt after each page.
"""
from __future__ import annotations

from collections import Counter
import json
import re
from urllib.parse import parse_qsl, unquote, urlsplit

from .. import hars, redact
from . import endpoint_facts
from .security_headers import header_map, source
from .stack import site

QUESTION = 'api'
KINDS = {'style', 'endpoint', 'error-shape', 'convention', 'graphql-operation', 'trpc-procedure', 'grpc-web-method',
         'websocket', 'event-stream', 'telemetry'}
STYLES = ('REST', 'GraphQL', 'tRPC', 'gRPC-web', 'WebSocket', 'server-sent events')
UNITS = {'REST': 'endpoints', 'GraphQL': 'operations', 'tRPC': 'procedures', 'gRPC-web': 'methods',
         'WebSocket': 'connections', 'server-sent events': 'streams'}
CALL_TYPES = {'xhr', 'fetch', 'eventsource'}
TELEMETRY_HOSTS = re.compile(  # derive-client's noise list, widened to the common beacons
    r'(?:^|\.)(?:google-analytics\.com|analytics\.google\.com|googletagmanager\.com|doubleclick\.net|segment\.(?:io|com)'
    r'|sentry\.io|datadoghq\.(?:com|eu)|intercom\.io|hotjar\.(?:com|io)|clarity\.ms|facebook\.(?:com|net)|mixpanel\.com'
    r'|amplitude\.com|nr-data\.net|newrelic\.com|bugsnag\.com|fullstory\.com|cloudflareinsights\.com|posthog\.com'
    r'|heapanalytics\.com|hubspot\.com|linkedin\.com|tiktok\.com|bing\.com)$'
    r'|^(?:telemetry|analytics|metrics|rum|stats|beacons?|collect)\.', re.I)  # telemetry.algolia.com
TELEMETRY_PATHS = re.compile(r'/(?:collect|track|beacon|log|rum|telemetry|pixel)/?$|/_vercel/(?:speed-)?insights/|^/cdn-cgi/',
                             re.I)  # /cdn-cgi/: Cloudflare's own challenge and beacon endpoints
PARAMETERS = (
    ('{id}', re.compile(r'\d+')),
    ('{uuid}', re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', re.I)),
    ('{hash}', re.compile(r'[0-9a-f]{16,}', re.I)),
    ('{token}', re.compile(r'(?=.*\d)(?=.*[A-Za-z])[A-Za-z0-9_.:~-]{20,}')),
)
VERSION = re.compile(r'v\d+(?:\.\d+)?', re.I)
PAGINATION = (  # (style, its query parameters, its response keys), lower-cased
    ('cursor', {'cursor', 'after', 'before', 'page_token', 'pagetoken', 'continuation', 'starting_after', 'ending_before'},
     {'next_cursor', 'nextcursor', 'end_cursor', 'endcursor', 'has_more', 'hasmore', 'hasnextpage',
      'next_page_token', 'nextpagetoken'}),
    ('page number', {'page', 'page_number', 'pagenumber', 'per_page', 'perpage', 'page_size', 'pagesize'},
     {'total_pages', 'totalpages', 'page_count', 'pagecount', 'next_page', 'nextpage', 'current_page', 'currentpage'}),
    ('offset', {'offset', 'skip', 'start'}, {'offset'}),
)
NESTED_CURSORS = {  # names that mean a cursor at any depth, each with the values it must hold to mean it
    'bookmark': lambda value: is_text(value), 'bookmarks': lambda value: is_text(value),  # Pinterest; not a saved flag
    'continuation': lambda value: is_text(value),
    'next_cursor': lambda value: True, 'nextcursor': lambda value: True,
    'pageinfo': lambda value: isinstance(value, dict) and bool({str(k).lower() for k in value} & {'endcursor', 'hasnextpage'}),
}
CURSOR_DEPTH = 6  # data.feed.pageInfo is three deep, and wrappers add a few
SOCKET_KINDS = (  # (what speaks over a WebSocket, a pattern on its address and subprotocols)
    ('GraphQL over WebSocket', r'graphql-(?:transport-)?ws'), ('Socket.IO', r'/socket\.io/'), ('Phoenix', r'/websocket\?vsn='),
    ('SignalR', r'signalr|/hubs?/'), ('Action Cable', r'/cable\b'), ('Pusher', r'pusher(?:app)?\.com'), ('Ably', r'ably\.io'),
)
GRAPHQL_PATH = re.compile(r'/(?:graphql|gql)(?:/|$)')
PERSISTED_IDS = ('queryid', 'queryhash', 'documentid', 'doc_id')  # what a client sends in place of the query's text
ROOT_NAME = re.compile(r'[_A-Za-z]\w{0,59}')
ROOT_NAMES = 3
GRAPHQL_TEXT = re.compile(r'\s*(?:(query|mutation|subscription)\b\s*([_A-Za-z]\w*)?|\{)')


def analyze(page: dict, capture: dict, evidence) -> None:
    calls = evidence.state(QUESTION, Calls)
    calls.add(page, capture)
    evidence.replace(QUESTION, KINDS, calls.items())


def is_call(entry: dict) -> bool:
    """A request the page's code made: fetch, XHR or EventSource (or JSON from elsewhere), not a CORS preflight."""
    kind = str(entry.get('_resourceType', '')).lower()
    mime = entry['response'].get('content', {}).get('mimeType', '').lower()
    return entry['request']['method'] != 'OPTIONS' and (kind in CALL_TYPES or (kind == 'other' and 'json' in mime))


def is_telemetry(entry: dict) -> bool:
    parts = urlsplit(entry['request']['url'])
    return bool(TELEMETRY_HOSTS.search(parts.hostname or '')
                or (entry.get('_resourceType') != 'EventSource' and TELEMETRY_PATHS.search(parts.path)))


def style(entry: dict) -> str:
    request = entry['request']
    path = urlsplit(request['url']).path
    sent = header_map(request.get('headers', [])).get('content-type', [''])[0].lower()
    mime = entry['response'].get('content', {}).get('mimeType', '').lower()
    if 'grpc-web' in sent or 'grpc-web' in mime:
        return 'gRPC-web'
    if entry.get('_resourceType') == 'EventSource' or 'text/event-stream' in mime:
        return 'server-sent events'
    if '/trpc/' in path:
        return 'tRPC'
    if GRAPHQL_PATH.search(path) or graphql_operations(request):
        return 'GraphQL'
    return 'REST'


def parsed(text):
    try:
        return json.loads(text) if isinstance(text, str) else None
    except ValueError:
        return None


def graphql_operations(request: dict) -> list[dict]:
    """The GraphQL operations a request carries: a JSON body (one, or a batch), a form or GET parameters."""
    found = sent_body(request)
    found = found if isinstance(found, list) else [found]
    if request['method'] == 'GET':
        params = dict(parse_qsl(urlsplit(request['url']).query))
        found = [{'operationName': params.get('operationName'), 'query': params.get('query'),
                  'variables': parsed(params.get('variables')), 'extensions': parsed(params.get('extensions'))}]
    on_graphql = bool(GRAPHQL_PATH.search(urlsplit(request['url']).path))
    return [op for op in found if isinstance(op, dict) and (
        (isinstance(op.get('query'), str) and GRAPHQL_TEXT.match(op['query']))
        or persisted_id(op, on_graphql) is not None)]


def sent_body(request: dict):
    """A request's JSON body, or its form fields with the variables decoded."""
    text = (request.get('postData') or {}).get('text')
    body = parsed(text)
    sent = header_map(request.get('headers', [])).get('content-type', [''])[0].lower()
    if body is None and isinstance(text, str) and 'x-www-form-urlencoded' in sent:
        body = dict(parse_qsl(text))
        if 'variables' in body:
            body['variables'] = parsed(body['variables'])
    return body


def persisted_id(op: dict, on_graphql: bool) -> str | None:
    """The id that stands for the query's text: Apollo's hash, or a compiler's id sent beside the variables.
    A bare `id` counts only on a GraphQL address: elsewhere it is any record's."""
    extensions = op.get('extensions')
    apollo = extensions.get('persistedQuery') if isinstance(extensions, dict) else None
    if apollo is not None:
        return str(apollo.get('sha256Hash') or '') if isinstance(apollo, dict) else ''
    if 'variables' not in op or isinstance(op.get('query'), str):
        return None
    names = PERSISTED_IDS + (('id',) if on_graphql else ())
    sent = {str(key).lower(): value for key, value in op.items()}
    return next((str(sent[name]) for name in names if isinstance(sent.get(name), (str, int)) and sent[name]), None)


def root_name(reply) -> str | None:
    """An unnamed operation's name from what it answered: the fields at the root of `data`."""
    data = reply.get('data') if isinstance(reply, dict) else None
    if not isinstance(data, dict) or not data or redact.keyed_by_data(data):
        return None
    names = [key for key in data if key != '__typename' and ROOT_NAME.fullmatch(str(key))]
    return '+'.join(names[:ROOT_NAMES]) or None


def template(path: str) -> str:
    return '/'.join(next((name for name, pattern in PARAMETERS if pattern.fullmatch(part)), part)
                    for part in path.split('/')) or '/'


def casing(word: str) -> str | None:
    """A multi-word name's convention; a single lower-case word shows none."""
    word = word.strip('_-')
    if '-' in word:
        return 'kebab-case'
    if '_' in word:
        return 'snake_case'
    if re.search(r'[a-z][A-Z]', word):
        return 'PascalCase' if word[:1].isupper() else 'camelCase'
    return None


def keys(value, depth: int = 0):
    if depth > 3:
        return
    if isinstance(value, dict) and not redact.keyed_by_data(value):
        for key, item in value.items():
            yield str(key)
            yield from keys(item, depth + 1)
    elif isinstance(value, list) and value:
        yield from keys(value[0], depth + 1)


def message_shape(text: str) -> str:
    if text.startswith('<') and text.endswith('>'):
        return text  # a binary frame, by its type
    found = redact.body_shape(re.sub(r'^\d+(?=[\[{])', '', text))  # Socket.IO prefixes a packet type
    return found or 'text'


def summary(counter: Counter) -> str:
    if not counter:
        return 'no multi-word names seen'
    if len(counter) == 1:
        return next(iter(counter))
    return 'mixed: ' + ', '.join(f'{name} {count}' for name, count in counter.most_common())


class Calls:
    """What the API analysis has seen so far, across the run's pages."""

    def __init__(self):
        self.styles: dict[str, dict] = {}
        self.endpoints: dict[str, dict] = {}
        self.errors: dict[str, dict] = {}
        self.operations: dict[str, dict] = {}
        self.procedures: dict[str, dict] = {}
        self.methods: dict[str, dict] = {}
        self.sockets: dict[str, dict] = {}
        self.streams: dict[str, dict] = {}
        self.telemetry: dict[str, dict] = {}
        self.versions: dict[str, set] = {}
        self.paginations: set[str] = set()
        self.path_words, self.field_words = Counter(), Counter()  # each distinct segment or field counts once
        self.named: set[str] = set()
        self.own: dict | None = None  # the first first-party endpoint: conventions describe the site's own API

    def add(self, page: dict, capture: dict, load: endpoint_facts.Load | None = None) -> None:
        own = urlsplit(page.get('final_url') or page['url']).hostname or ''
        handlers = {'GraphQL': self.graphql, 'tRPC': self.trpc, 'gRPC-web': self.grpc,
                    'server-sent events': self.stream_call}
        load = load or endpoint_facts.Load(page, capture)
        for entry in hars.entries(capture.get('har')):
            if not is_call(entry):
                continue
            host = urlsplit(entry['request']['url']).hostname or ''
            if is_telemetry(entry):
                self.record(self.telemetry, host, page, source(entry), calls=0)['calls'] += 1
                continue
            kind = style(entry)
            counted = self.record(self.styles, kind, page, None, calls=0, hosts=set())
            counted['calls'] += 1
            counted['hosts'].add(host)
            label = '' if host == own else host
            if kind == 'REST':  # conventions are the site's own: a third party's API has its own
                found = self.rest(entry, page, label, first_party=site(host) == site(own))
                endpoint_facts.add(found['facts'], load.facts(entry))
            else:
                handlers[kind](entry, page, label)
        log = capture.get('page_log') or {}
        for socket in log.get('ws') or []:
            self.socket(socket, page)
        for stream in log.get('sse') or []:
            found = self.record(self.streams, redact.url(stream.get('url', '')), page, {'load': 'first', 'file': 'page-log.json'},
                                events=Counter(), shapes=[])
            found['events'].update(stream.get('events') or {})
            self.shapes(found, stream.get('samples') or [])

    @staticmethod
    def record(table: dict, name: str, page: dict, where: dict | None, **fields) -> dict:
        if name not in table:
            if where and page.get('load'):  # a journey step's call, not the first load's
                where = {**where, 'load': page['load']}
            table[name] = {'page': page['page'], 'source': where, **fields}
        return table[name]

    def shapes(self, found: dict, samples: list[str]) -> None:
        for sample in samples:
            shaped = message_shape(str(sample))
            if shaped not in found['shapes'] and len(found['shapes']) < 4:
                found['shapes'].append(shaped)

    def rest(self, entry: dict, page: dict, host: str, first_party: bool) -> dict:
        request, response = entry['request'], entry['response']
        parts = urlsplit(request['url'])
        label = f"{request['method']} {host}{template(parts.path)}"
        found = self.record(self.endpoints, label, page, source(entry), calls=0, statuses=set(), query=set(),
                            value=None, request=None, pagination=None, facts={})
        found['calls'] += 1
        from_step(found, page)
        status = response.get('status') or 0
        found['statuses'].add(status)
        params = parse_qsl(parts.query, keep_blank_values=True)
        found['query'].update(name for name, _ in params)
        text = response.get('content', {}).get('text')
        body = parsed(text)
        if status >= 400 and body is not None:
            mime = response.get('content', {}).get('mimeType', '')
            self.record(self.errors, f'{status} {label}', page, source(entry), value=redact.body_shape(text),
                        problem='problem+json' in mime)
        elif body is not None and found['value'] is None:
            found['value'] = redact.body_shape(text)
            if first_party:
                fresh = {key for key in keys(body) if casing(key)} - self.named
                self.named |= fresh
                self.field_words.update(map(casing, fresh))
        if found['request'] is None:
            found['request'] = redact.body_shape((request.get('postData') or {}).get('text'))
        paging = pagination(params, body, header_map(response.get('headers', [])))
        if paging:
            found['pagination'] = paging
        if first_party:
            self.own = self.own or found
            self.conventions(parts, params, request, paging)
        return found

    def conventions(self, parts, params: list[tuple[str, str]], request: dict, paging: str | None) -> None:
        if paging:
            self.paginations.add(paging)
        for part in parts.path.split('/'):
            if VERSION.fullmatch(part):
                self.versions.setdefault('path', set()).add(part.lower())
            elif part not in self.named and part != 'api' and casing(part) and not any(p.fullmatch(part) for _, p in PARAMETERS):
                self.named.add(part)
                self.path_words[casing(part)] += 1
        sent = header_map(request.get('headers', []))
        for name in ('api-version', 'x-api-version'):
            if sent.get(name):
                self.versions.setdefault('header', set()).add(sent[name][0])
        if any(name.lower() in ('api-version', 'api_version') for name, _ in params):
            self.versions.setdefault('query', set()).update(v for n, v in params if n.lower() in ('api-version', 'api_version'))
        media = re.search(r'vnd\.[\w.-]*?\.?(v\d+)', ' '.join(sent.get('accept', [])))
        if media:
            self.versions.setdefault('media type', set()).add(media.group(1))

    def graphql(self, entry: dict, page: dict, host: str) -> None:
        request = entry['request']
        endpoint = host + urlsplit(request['url']).path
        answer = parsed(entry['response'].get('content', {}).get('text'))
        answers = answer if isinstance(answer, list) else [answer]
        batch = isinstance(parsed((request.get('postData') or {}).get('text')), list)
        for index, op in enumerate(graphql_operations(request) or [{}]):
            head = GRAPHQL_TEXT.match(op.get('query') or '')
            persisted = persisted_id(op, bool(GRAPHQL_PATH.search(urlsplit(request['url']).path)))
            kind = (head.group(1) or 'query') if head else 'persisted' if persisted else 'unknown'
            name = op.get('operationName') or (head.group(2) if head and head.group(2) else None)
            reply = answers[index] if index < len(answers) else None
            from_root = None if name or head else root_name(reply)
            unnamed = f'anonymous {kind} {persisted[:12]}' if persisted else f'anonymous {kind}'  # each id is its own query
            name = name or from_root or unnamed
            found = self.record(self.operations, str(name), page, source(entry), value=kind, calls=0, endpoint=endpoint,
                                variables=None, persisted=None, batch=False, response=None, errors=False, pagination=None,
                                named_from='response root' if from_root else None)
            found['calls'] += 1
            from_step(found, page)
            found['batch'] = found['batch'] or batch
            if isinstance(op.get('variables'), (dict, list)) and found['variables'] is None:
                found['variables'] = redact.body_shape(json.dumps(op['variables']))
            if persisted:
                found['persisted'] = str(persisted)[:12]
            variables = op.get('variables') if isinstance(op.get('variables'), dict) else {}
            data = reply.get('data') if isinstance(reply, dict) else None
            found['pagination'] = pagination(list(variables.items()), data, {}) or found['pagination']
            if isinstance(reply, dict):
                if reply.get('data') is not None and found['response'] is None:
                    found['response'] = redact.body_shape(json.dumps(reply['data']))
                found['errors'] = found['errors'] or bool(reply.get('errors'))

    def trpc(self, entry: dict, page: dict, host: str) -> None:
        request = entry['request']
        parts = urlsplit(request['url'])
        params = dict(parse_qsl(parts.query))
        batch = params.get('batch') == '1'
        kind = 'query' if request['method'] == 'GET' else 'mutation'
        inputs = parsed(params.get('input')) if request['method'] == 'GET' else parsed((request.get('postData') or {}).get('text'))
        answers = parsed(entry['response'].get('content', {}).get('text'))
        for index, name in enumerate(p for p in unquote(parts.path.split('/trpc/', 1)[1]).split(',') if p):
            given = inputs.get(str(index)) if batch and isinstance(inputs, dict) else inputs
            found = self.record(self.procedures, name, page, source(entry), value=kind + (', batched' if batch else ''),
                                calls=0, endpoint=host + parts.path.split('/trpc/', 1)[0] + '/trpc', input=None, output=None)
            found['calls'] += 1
            from_step(found, page)
            if given is not None and found['input'] is None:
                found['input'] = redact.body_shape(json.dumps(given))
            reply = answers[index] if batch and isinstance(answers, list) and index < len(answers) else answers
            data = (reply.get('result') or {}).get('data') if isinstance(reply, dict) else None
            if data is not None and found['output'] is None:
                found['output'] = redact.body_shape(json.dumps(data))

    def grpc(self, entry: dict, page: dict, host: str) -> None:
        path = urlsplit(entry['request']['url']).path.rstrip('/')
        found = self.record(self.methods, '/'.join(path.split('/')[-2:]), page, source(entry), calls=0,
                            value=entry['response'].get('content', {}).get('mimeType', ''), endpoint=host + path)
        found['calls'] += 1
        from_step(found, page)

    def stream_call(self, entry: dict, page: dict, host: str) -> None:
        self.record(self.streams, redact.url(entry['request']['url']), page, source(entry), events=Counter(), shapes=[])

    def socket(self, socket: dict, page: dict) -> None:
        address = redact.url(str(socket.get('url', '')))
        protocols = [str(p) for p in socket.get('protocols') or []] + [str(socket.get('protocol') or '')]
        found = self.record(self.sockets, address, page, {'load': 'first', 'file': 'page-log.json'}, sent=0, received=0,
                            shapes=[], protocols=sorted({p for p in protocols if p}))
        found['sent'] += int(socket.get('sent') or 0)
        found['received'] += int(socket.get('received') or 0)
        samples = socket.get('samples') or {}
        self.shapes(found, list(samples.get('sent') or []) + list(samples.get('received') or []))
        counted = self.record(self.styles, 'WebSocket', page, None, calls=0, hosts=set())
        counted['calls'] += 1
        counted['hosts'].add(urlsplit(address).hostname or '')

    def items(self) -> list[dict]:
        out = []

        def add(kind, name, found, value, **flags):
            out.append({'kind': kind, 'page': found['page'], 'name': name, 'present': True, 'value': value,
                        'flags': flags, 'source': found['source']})

        units = {'REST': self.endpoints, 'GraphQL': self.operations, 'tRPC': self.procedures, 'gRPC-web': self.methods,
                 'WebSocket': self.sockets, 'server-sent events': self.streams}
        for name in (s for s in STYLES if s in self.styles):
            found = self.styles[name]
            hosts = sorted(h for h in found['hosts'] if h)
            add('style', name, found, f"{found['calls']} calls, {len(units[name])} {UNITS[name]}, on {', '.join(hosts)}",
                calls=found['calls'], hosts=hosts)
        for name, found in sorted(self.endpoints.items(), key=lambda pair: pair[0].split(' ', 1)[::-1]):
            add('endpoint', name, found, found['value'] or '(no JSON body)', calls=found['calls'],
                statuses=sorted(found['statuses']), query=sorted(found['query']) or None, pagination=found['pagination'],
                request=found['request'], **endpoint_facts.flags(found['facts']), **in_steps(found))
        for name, found in sorted(self.errors.items()):
            add('error-shape', name, found, found['value'], **{'problem+json': found['problem'] or None})
        if self.own:
            first = self.own
            versions = '; '.join(f"{scheme} ({', '.join(sorted(seen))})" for scheme, seen in sorted(self.versions.items()))
            for name, value in (('versioning', versions or 'none seen'),
                                ('pagination', ', '.join(sorted(self.paginations)) or 'none seen'),
                                ('path naming', summary(self.path_words)), ('field naming', summary(self.field_words))):
                add('convention', name, first, value)
        for name, found in sorted(self.operations.items()):
            add('graphql-operation', name, found, found['value'], calls=found['calls'], endpoint=found['endpoint'],
                variables=found['variables'], persisted=found['persisted'], batch=found['batch'] or None,
                response=found['response'], errors=found['errors'] or None, pagination=found['pagination'],
                **in_steps(found), **({'named_from': found['named_from']} if found['named_from'] else {}))
        for name, found in sorted(self.procedures.items()):
            add('trpc-procedure', name, found, found['value'], calls=found['calls'], endpoint=found['endpoint'],
                batch=', batched' in found['value'] or None, input=found['input'], output=found['output'], **in_steps(found))
        for name, found in sorted(self.methods.items()):
            add('grpc-web-method', name, found, found['value'], calls=found['calls'], endpoint=found['endpoint'],
                **in_steps(found))
        for name, found in sorted(self.sockets.items()):
            spoken = [label for label, pattern in SOCKET_KINDS
                      if re.search(pattern, ' '.join([name, *found['protocols']]), re.I)]
            value = ', '.join(spoken) or 'unknown protocol'
            if found['protocols']:
                value += f" (subprotocol {', '.join(found['protocols'])})"
            sends = {'sent in steps': found['step_sent'], 'step shapes': found['step_shapes']} \
                if found.get('step_sent') else {}
            if found.get('step_missed'):
                sends['step sends not logged'] = f"{found['step_missed']} (the recorder's log was full)"
            add('websocket', name, found, value, sent=found['sent'], received=found['received'], shapes=found['shapes'],
                **sends)
        for name, found in sorted(self.streams.items()):
            events = ', '.join(f'{event} {count}' for event, count in found['events'].most_common()) or 'no events seen'
            add('event-stream', name, found, events, shapes=found['shapes'] or None)
        for name, found in sorted(self.telemetry.items(), key=lambda pair: -pair[1]['calls']):
            add('telemetry', name, found, f"{found['calls']} beacon calls", calls=found['calls'])
        return out


def from_step(found: dict, page: dict) -> None:
    if page.get('load'):
        found['step_calls'] = found.get('step_calls', 0) + 1


def in_steps(found: dict) -> dict:
    return {'in-steps': found['step_calls']} if found.get('step_calls') else {}


def is_text(value) -> bool:
    return isinstance(value, str) or (isinstance(value, list) and bool(value) and all(isinstance(v, str) for v in value))


def without_echo(body):
    """An answer without the request it repeats: Pinterest returns the options it was sent as resource.options,
    bookmarks and all, paged or not."""
    echo = body.get('resource') if isinstance(body, dict) else None
    if not (isinstance(echo, dict) and 'options' in echo):
        return body
    return {**body, 'resource': {key: value for key, value in echo.items() if key != 'options'}}


def has_cursor(value, depth: int = 0) -> bool:
    if depth > CURSOR_DEPTH:
        return False
    if isinstance(value, dict):
        return any(str(key).lower() in NESTED_CURSORS and NESTED_CURSORS[str(key).lower()](item)
                   or has_cursor(item, depth + 1) for key, item in value.items())
    return isinstance(value, list) and any(has_cursor(item, depth + 1) for item in value[:5])


def pagination(params: list[tuple[str, str]], body, headers: dict) -> str | None:
    names = {name.lower() for name, _ in params}
    fields = {str(key).lower() for key in body} if isinstance(body, dict) else set()
    for paging, query, response in PAGINATION:
        if names & query or fields & response or (paging == 'cursor' and (
                has_cursor(without_echo(body)) or any(has_cursor(parsed(value)) for _, value in params if isinstance(value, str)))):
            return paging
    return 'link header' if any('rel="next"' in value for value in headers.get('link', [])) else None
