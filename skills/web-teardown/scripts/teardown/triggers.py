"""What asked for each request of a page's first load, and whether that was observed or inferred.

Observed: the recording (a redirect, a preflight), the trace (the document, a preload, a stylesheet,
a static import) and the page recorder (the stack of each fetch, XHR, beacon, WebSocket and
EventSource call). The trace says that a script asked for a request, but not from where, for a
dynamic import() or an injected element; those, and every request of a load with no trace, are
inferred from where the address is written in the served document, stylesheets and scripts.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from html.parser import HTMLParser
import re
from urllib.parse import urldefrag, urljoin, urlsplit

from .callers import Callers
from .questions.caching import resource_type
from .questions.code import scripts
from .questions.security_headers import header_map

CALLS = {'fetch': 'fetch', 'xhr': 'xhr', 'ping': 'beacon', 'eventsource': 'eventsource',
         'websocket': 'websocket'}  # a recording's resource type to the recorder's call type
CSS_ADDRESS = re.compile(r'url\(\s*["\']?([^"\')]+)|@import\s+["\']([^"\']+)')
LITERAL_START = set('`\'"{}(),; \n\t')
BACK = 300  # characters searched back from a file name for the quote that opens its literal


def trigger(kind: str, how: str | None, file: str | None = None, line: int | None = None,
            column: int | None = None) -> dict:
    return {'kind': kind, 'how': how, 'file': file, 'line': line, 'column': column}


def place(file: str, line: int | None, column: int | None) -> str:
    return file + (f':{line}' + (f':{column}' if column else '') if line else '')


class Served(HTMLParser):
    """The text the site served that can name an address: the document's tags and inline blocks, its
    stylesheets and its scripts. Each text is (file, text, line its first line has in that file)."""

    def __init__(self, entries: list[dict], document: dict):
        super().__init__(convert_charrefs=True)
        self.document = document['request']['url']
        self.markup: list[tuple[str, str, int]] = []  # (address, parser or preload, line)
        self.scripts: list[tuple[str, str, int]] = []
        self.styles: list[tuple[str, str, int]] = []
        self.inside = None
        self.feed(body(document))
        self.scripts += [(e['request']['url'], body(e), 1) for e in scripts(entries) if e is not document]
        self.styles += [(e['request']['url'], body(e), 1) for e in entries if e.get('_resourceType') == 'Stylesheet']
        self.callers = Callers({e['request']['url']: body(e) for e in [*scripts(entries), document]})

    def handle_starttag(self, tag, attrs):
        found = dict(attrs)
        rel = (found.get('rel') or '').lower().split()
        preload = tag == 'link' and ('preload' in rel or 'modulepreload' in rel)
        address = found.get('href') if tag == 'link' else found.get('src')
        if address and tag in ('link', 'script', 'img', 'iframe', 'source', 'video', 'audio'):
            self.markup.append((absolute(self.document, address), 'preload' if preload else 'parser', self.getpos()[0]))
        kind = (found.get('type') or '').lower()
        if tag == 'style' or (tag == 'script' and not address and 'json' not in kind):
            self.inside = tag

    def handle_endtag(self, tag):
        if tag == self.inside:
            self.inside = None

    def handle_data(self, data):
        if self.inside:
            (self.styles if self.inside == 'style' else self.scripts).append((self.document, data, self.getpos()[0]))

    def in_markup(self, address: str) -> dict | None:
        return next((trigger(kind, 'inferred', self.document, line)
                     for found, kind, line in self.markup if found == address), None)

    def in_styles(self, address: str, only: str | None = None) -> tuple[str, int] | None:
        for file, text, first in self.styles:
            if only and file != only:
                continue
            for hit in CSS_ADDRESS.finditer(text):
                if absolute(file, hit.group(1) or hit.group(2)) == address:
                    return file, first + text.count('\n', 0, hit.start())
        return None

    def in_scripts(self, address: str) -> tuple[str, str, int] | None:
        """(context, file, line) where a script writes the address: in an import() or an import if any does."""
        parts = urlsplit(address)
        path = parts.path.rstrip('/')
        name = path.rpartition('/')[2]
        if not name:
            return None
        best = None
        for file, text, first in self.scripts:
            at = text.find(name)
            while at >= 0:
                end, start = at + len(name), at
                while start > 0 and at - start < BACK and text[start - 1] not in LITERAL_START:
                    start -= 1
                closes = text[end:end + 1] in ('`', "'", '"', '?', '#', '/') or text[end:end + 2] == '${'
                if closes and start > 0 and text[start - 1] in '`\'"}' \
                        and points_at(text[start:end], parts, (file, self.document), text[start - 1] == '}'):
                    context = literal_context(text[max(0, start - 20):start - 1])
                    found = (context, file, first + text.count('\n', 0, start))
                    if context != 'address in code':
                        return found
                    best = best or found
                at = text.find(name, end)
        return best


def literal_context(before: str) -> str:
    before = before.rstrip()
    if before.endswith('import('):
        return 'dynamic import'
    if re.search(r'(?:\bfrom|\bimport)$', before):
        return 'static import'
    return 'address in code'


def points_at(literal: str, target, bases: tuple[str, str], after_expression: bool) -> bool:
    """Whether a string in the code, read against the script or the document, is the address asked for."""
    if after_expression:  # `${base}/assets/x.json`: only the tail is written down
        return literal.startswith('/') and target.path.endswith(literal)
    if '/' not in literal and '.' not in literal:
        return False  # a bare word is too common to mean an address
    for base in bases:
        found = urlsplit(urljoin(base, literal))
        if (found.netloc, found.path.rstrip('/')) == (target.netloc, target.path.rstrip('/')):
            return True
    return False


def moment(entry: dict) -> float:
    """When the request started; an entry without a start time (some recorders omit it) counts as the first."""
    try:
        return datetime.fromisoformat(entry['startedDateTime'].replace('Z', '+00:00')).timestamp()
    except (KeyError, AttributeError, ValueError):
        return 0.0


def body(entry: dict) -> str:
    return entry['response'].get('content', {}).get('text') or ''


def absolute(base: str, address: str) -> str:
    return urldefrag(urljoin(base, address.strip()))[0]


def key(method: str, address: str) -> tuple[str, str]:
    return method.upper(), urldefrag(address)[0]


def recorded(call: dict, callers: Callers) -> dict:
    """The trigger of a call the page recorder logged: its top frame, the stack and who asked."""
    stack, caller = callers.mark([frame for frame in call.get('stack') or [] if frame.get('file')])
    top = stack[0] if stack else {}
    found = trigger(call['type'], 'observed', top.get('file'), top.get('line'), top.get('column'))
    if stack:
        found.update(stack=stack, caller=caller and {key: caller.get(key) for key in ('file', 'line', 'column')})
    return found


class Attribution:
    """Hands out one page's trace requests and recorder calls to its rows, each of them once, in order."""

    def __init__(self, served: Served, summary: dict | None, calls: list[dict]):
        self.served = served
        self.traced = defaultdict(list)
        self.calls = defaultdict(list)
        self.redirects: dict[str, str] = {}
        for request in (summary or {}).get('requests', []):
            self.traced[key(request['method'], request['url'])].append(request)
        for call in calls:
            self.calls[(call.get('type'), *key(call.get('method') or 'GET', str(call.get('url'))))].append(call)

    def ask(self, entry: dict) -> tuple[str, dict | None, dict, dict | None]:
        """(resource type, the trace's request, trigger, where the address is written) of the next
        recorded request; ask them in the order they started (see moment)."""
        kind = resource_type(entry)
        method, address = entry['request']['method'], entry['request']['url']
        traced = None if method == 'OPTIONS' else self.traced_request(method, address)
        return (kind, traced, *self.of(entry, kind, traced))

    def traced_request(self, method: str, address: str) -> dict | None:
        queue = self.traced.get(key(method, address))
        return queue.pop(0) if queue else None

    def of(self, entry: dict, kind: str, traced: dict | None) -> tuple[dict, dict | None]:
        """(trigger, where the address is written, when that is another place) for one recorded request;
        kind is its resource type in lower case."""
        method, address = entry['request']['method'], entry['request']['url']
        response = entry.get('response') or {}
        moved = response.get('redirectURL') or \
            (header_map(response.get('headers', [])).get('location', [None])[0] if 300 <= response.get('status', 0) < 400 else None)
        came_from = self.redirects.pop(urldefrag(address)[0], None)
        if moved:
            self.redirects[absolute(address, moved)] = address
        if address == self.served.document and not came_from:
            return trigger('navigation', 'observed'), None
        if came_from:
            return trigger('redirect', 'observed', came_from), None
        if method == 'OPTIONS' and 'access-control-request-method' in header_map(entry['request'].get('headers', [])):
            return trigger('CORS preflight', 'observed'), None
        initiator = (traced or {}).get('initiator') or {}
        by_script = initiator.get('type') == 'script'
        if traced and traced['preload']:
            return trigger('preload', 'observed', initiator.get('url'), initiator.get('line'), initiator.get('column')), None
        if initiator.get('type') in ('parser', 'preload'):
            return self.parsed(address, initiator), None
        if by_script and initiator.get('url'):
            named = 'static import' if kind == 'script' else 'script'
            return trigger(named, 'observed', initiator['url'], initiator['line'], initiator['column']), None
        call = self.call(CALLS.get(kind), method, address)
        if call:
            return self.called(call, address)
        if traced and not by_script:
            return trigger('browser', 'observed'), None  # the browser's own: a favicon, a manifest
        if not traced:
            found = self.served.in_markup(address)
            if found:
                return found, None
            style = self.served.in_styles(address)
            if style:
                return trigger('css', 'inferred', *style), None
        written = self.served.in_scripts(address)
        if written:
            return trigger(written[0], 'inferred', written[1], written[2]), None
        if by_script:
            return trigger('script, call site not seen', 'observed'), None
        return trigger('unknown', None), None

    def parsed(self, address: str, initiator: dict) -> dict:
        file, line = initiator.get('url'), initiator.get('line')
        if initiator.get('fetch_type') == 'css' and line is None:  # the trace names the stylesheet, not its line
            found = self.served.in_styles(address, only=file)
            return trigger('css', 'observed', file, found[1] if found else None)
        kind = 'preload' if initiator['type'] == 'preload' else 'parser'
        return trigger(kind, 'observed', file, line, initiator.get('column'))

    def call(self, kind: str | None, method: str, address: str) -> dict | None:
        queue = self.calls.get((kind, *key(method, address)))
        return queue.pop(0) if queue else None

    def called(self, call: dict, address: str) -> tuple[dict, dict | None]:
        found = recorded(call, self.served.callers)
        written = self.served.in_scripts(address)
        if written and (written[1], written[2]) != (found['file'], found['line']):
            return found, {'file': written[1], 'line': written[2]}
        return found, None

    def unrecorded_sockets(self) -> list[dict]:
        """Sockets and event streams the recorder saw that the recording does not hold."""
        left = [call for (kind, *_), queue in self.calls.items() if kind in ('websocket', 'eventsource') for call in queue]
        return sorted(left, key=lambda call: call.get('at') or 0)
