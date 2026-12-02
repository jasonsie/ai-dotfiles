"""What one recorded call tells beyond its path and shape: what asked for it, how its answer may be
cached and what the edge said of it, which credential headers rode on it (names only), what it asked
for and sent, and whether the browser had to ask permission first (a CORS preflight).
"""
from __future__ import annotations

from urllib.parse import urlsplit

from .. import redact
from ..triggers import Attribution, Served, moment
from .caching import edge_words
from .security_headers import header_map, main_document

SHOWN = 120  # characters of a header's value
SAFELISTED = {'accept', 'accept-language', 'content-language', 'content-type', 'range'}  # Fetch's CORS safelist
SIMPLE_TYPES = {'application/x-www-form-urlencoded', 'multipart/form-data', 'text/plain'}
BROWSERS_OWN = {'user-agent', 'referer', 'origin', 'host', 'connection', 'accept-encoding', 'content-length',
                'cache-control', 'pragma', 'dnt', 'upgrade-insecure-requests', 'priority', 'cookie', 'if-none-match',
                'if-modified-since'}  # the browser adds these itself: none of them makes it ask first


class Load:
    """One page's first load, for what each of its calls says."""

    def __init__(self, page: dict, capture: dict):
        entries = [e for e in (capture.get('har') or {}).get('log', {}).get('entries', [])
                   if urlsplit(e['request']['url']).scheme in ('http', 'https')]
        document = main_document([e for e in entries if e['response'].get('status', 0) < 300] or entries, page)
        self.origin = origin(page.get('final_url') or page['url'])
        self.preflights = {(e['request']['url'], asked) for e in entries if e['request']['method'] == 'OPTIONS'
                           for asked in header_map(e['request'].get('headers', [])).get('access-control-request-method', [])}
        self.triggers: dict[int, dict] = {}
        if document is None:
            return
        attribution = Attribution(Served(entries, document), capture.get('trace'),
                                  (capture.get('page_log') or {}).get('calls') or [])
        for entry in sorted(entries, key=moment):  # the recorder's calls are handed out once each, in order
            self.triggers[id(entry)] = attribution.ask(entry)[2]

    def facts(self, entry: dict) -> dict:
        request, answer = entry['request'], header_map(entry['response'].get('headers', []))
        sent = header_map(request.get('headers', []))
        shown = lambda name: redact.text(', '.join(sent[name]))[:SHOWN] if sent.get(name) else None  # noqa: E731
        return {'trigger': described(self.triggers.get(id(entry)), self.origin),
                'cache-control': ', '.join(answer.get('cache-control', []))[:SHOWN]
                or (f"expires {answer['expires'][0]}"[:SHOWN] if answer.get('expires') else 'none sent'),
                'edge': ', '.join(edge_words(answer)) or None,
                'credential-headers': sorted(name for name in sent if credential(name)),
                'accept': shown('accept'), 'content-type': shown('content-type'), 'preflight': self.preflight(request, sent)}

    def preflight(self, request: dict, sent: dict) -> str:
        if (request['url'], request['method']) in self.preflights:
            return 'yes, recorded'
        if origin(request['url']) == self.origin:
            return 'no (same origin)'
        why = []
        if request['method'] not in ('GET', 'HEAD', 'POST'):
            why.append('method')
        kind = ', '.join(sent.get('content-type', [])).split(';')[0].strip().lower()
        if kind and kind not in SIMPLE_TYPES or any(
                not name.startswith((':', 'sec-', 'proxy-')) and name not in SAFELISTED | BROWSERS_OWN for name in sent):
            why.append('headers')
        return f"needed for its {' and '.join(why)}, not in the recording (inferred)" if why else 'no'


def described(found: dict | None, own: str) -> str:
    """A trigger in a few words: what asked, at which file and line, through which library, and whether
    that was seen or inferred. Files on the page's own origin `own` show as paths."""
    if not found or not found.get('file'):
        return 'not seen' if not found or not found.get('how') else f"{found['kind']} ({found['how']})"
    stack, caller = found.get('stack') or [], found.get('caller')
    inside = stack[0].get('library') if stack else None
    through = '' if not inside else f', through {inside}' if caller else f', inside {inside}, no caller recorded'
    at = caller if inside and caller else found
    address = redact.url(at['file'])
    address = address[len(own):] if address.startswith(own + '/') else address
    line = f":{at['line']}" + (f":{at['column']}" if at.get('column') else '') if at.get('line') else ''
    return f"{found['kind']} at {address}{line}{through} ({found['how']})"


def origin(address: str) -> str:
    parts = urlsplit(address)
    return f'{parts.scheme}://{parts.netloc}'


def credential(name: str) -> bool:
    """Whether a request header carries a credential, by its name."""
    return not name.startswith(':') and name not in redact.NAMES_NOT_VALUES \
        and (name in redact.SECRET_HEADERS or bool(redact.SECRET_HEADER_WORDS.search(name)))


def add(seen: dict, facts: dict) -> None:
    """One more call's facts into what an endpoint's calls say together."""
    for name in ('trigger', 'edge'):
        values = seen.setdefault(name, [])
        if facts[name] and facts[name] not in values:
            values.append(facts[name])
    seen.setdefault('credential-headers', set()).update(facts['credential-headers'])
    for name in ('cache-control', 'accept', 'content-type'):
        seen[name] = seen.get(name) or facts[name]
    if not seen.get('preflight', '').startswith('yes'):
        seen['preflight'] = facts['preflight'] if facts['preflight'] != 'no' else seen.get('preflight') or 'no'


def flags(seen: dict) -> dict:
    one = lambda values: values[0] if len(values) == 1 else values[:3] or None  # noqa: E731
    return {'trigger': one(seen.get('trigger', [])), 'cache-control': seen.get('cache-control'),
            'edge': one(seen.get('edge', [])), 'credential-headers': sorted(seen.get('credential-headers', ())) or None,
            'accept': seen.get('accept'), 'content-type': seen.get('content-type'), 'preflight': seen.get('preflight')}
