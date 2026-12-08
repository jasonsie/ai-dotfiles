"""source add: a documented source, recorded in the run, so a report's citations come from the run.

The command fetches the source itself and keeps what the page says of itself: title, publisher,
publication date, and when it was retrieved. What the page does not say stays empty. A fetch that
fails records nothing. The site under study (the hosts of the run's own addresses, www or not) is
refused, a redirect to it included: the run observes that site, and only its browser loads it.
"""
from __future__ import annotations

from datetime import date, datetime
import fcntl
from html.parser import HTMLParser
from http import HTTPStatus
from http.client import HTTPException
import json
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import Refusal, redact, runs
from .cleanup import host_and_port
from .paths import state_root
from .quoting import quoted

READ_LIMIT = 2_000_000  # bytes; a page's title and date sit near its start
TEXT_LIMIT = 300
TIMEOUT = 30
DATE_NAMES = ('article:published_time', 'datepublished', 'citation_publication_date', 'citation_date',
              'dc.date', 'dcterms.issued', 'date')  # publication only: a changed date would misdate an old design


def studied_hosts(notes: dict) -> set[str]:
    return {host_of(address) for address in (notes.get('url'), *notes.get('pages', [])) if address} - {''}


def host_of(address: str) -> str:
    return host_and_port(urlsplit(address).netloc)[0].rstrip('.')


def check(address: str, studied: set[str]) -> None:
    """Refuse an address the command will not fetch."""
    try:
        parts = urlsplit(address)
        parts.port  # raises on a port that is no number
    except ValueError:
        raise Refusal('not a web address; nothing recorded') from None
    if parts.scheme not in ('http', 'https') or not parts.hostname:
        raise Refusal(f'not a web address: {redact.url(address)}; nothing recorded')
    if '@' in parts.netloc:
        raise Refusal('the address carries a user name or password, which a source never needs; nothing recorded')
    if host_of(address) in studied:
        raise Refusal(f'{parts.hostname} is the site under study: it is read only through the run '
                      '(`web-teardown inspect`), never fetched as a source; nothing recorded')


class StayOff(HTTPRedirectHandler):
    def __init__(self, studied: set[str]):
        self.studied = studied

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check(newurl, self.studied)  # before the request leaves
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(address: str, studied: set[str]) -> tuple[str, str]:
    """(the address that answered, its text)."""
    def failed(why: str) -> Refusal:
        return Refusal(f'could not fetch {redact.url(address)}: {why}; nothing recorded')

    try:
        request = Request(address, headers={'User-Agent': 'web-teardown'})
        with build_opener(StayOff(studied)).open(request, timeout=TIMEOUT) as answer:
            body = answer.read(READ_LIMIT)
            charset = answer.headers.get_content_charset() or 'utf-8'
            final = answer.geturl()
    except HTTPError as error:
        phrase = HTTPStatus(error.code).phrase if error.code in HTTPStatus._value2member_map_ else ''
        raise failed(f'HTTP {error.code} {phrase}'.strip()) from None
    except URLError as error:
        raise failed(str(error.reason)) from None
    except HTTPException as error:  # its message is the server's bytes
        raise failed(f'the answer was not HTTP or was cut short ({type(error).__name__})') from None
    except (OSError, ValueError) as error:
        raise failed(str(error) or type(error).__name__) from None
    try:
        return final, body.decode(charset, errors='replace')
    except LookupError:
        return final, body.decode('utf-8', errors='replace')


class Head(HTMLParser):
    """The title, meta values and JSON-LD blocks of a page."""

    def __init__(self):
        super().__init__()
        self.title: list[str] = []
        self.meta: dict[str, str] = {}
        self.linked: list[str] = []
        self.inside: str | None = None
        self.svg = 0
        self.titled = False

    def handle_starttag(self, tag, attrs):
        found = {name: value or '' for name, value in attrs}
        if tag == 'svg':
            self.svg += 1
        elif tag == 'title' and not self.svg and not self.titled:  # an icon's <title> is not the page's
            self.inside = 'title'
        elif tag == 'meta':
            name = found.get('property') or found.get('name') or found.get('itemprop')
            if name and found.get('content'):
                self.meta.setdefault(name.lower(), found['content'])
        elif tag == 'script' and found.get('type', '').lower() == 'application/ld+json':
            self.inside = 'linked'
            self.linked.append('')

    def handle_endtag(self, tag):
        if tag == 'svg' and self.svg:
            self.svg -= 1
        elif tag == 'title' and self.inside == 'title':
            self.inside, self.titled = None, True
        elif tag == 'script':
            self.inside = None

    def handle_data(self, data):
        if self.inside == 'title':
            self.title.append(data)
        elif self.inside == 'linked':
            self.linked[-1] += data


def read_head(body: str) -> Head:
    head = Head()
    try:
        head.feed(body)
        head.close()
    except AssertionError:  # html.parser's way to give up on broken markup; keep what it had read
        pass
    return head


def clean(text: str | None) -> str | None:
    """One line of printable text, secrets in its addresses removed; None when nothing is left."""
    printable = ''.join(c if c.isprintable() else ' ' for c in text or '')
    return redact.text(' '.join(printable.split()))[:TEXT_LIMIT] or None


def day(text: str) -> str | None:
    found = re.match(r'\s*(\d{4})[-/](\d{2})[-/](\d{2})(?!\d)', text)
    try:
        return date(*map(int, found.groups())).isoformat() if found else None
    except ValueError:
        return None


def linked_dates(value):
    if isinstance(value, dict):
        if isinstance(value.get('datePublished'), str):
            yield value['datePublished']
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            yield from linked_dates(item)


def published(head: Head) -> str | None:
    stated = [head.meta[name] for name in DATE_NAMES if name in head.meta]
    for block in head.linked:
        try:
            stated += linked_dates(json.loads(block))
        except (ValueError, RecursionError):
            pass
    return next((found for found in map(day, stated) if found), None)


def record(run: Path, source: dict, supports: str) -> dict:
    """The source's entry in the run's sources.json: one per address, numbered as first added."""
    with (run / 'sources.lock').open('w') as lock:  # a writer's subagents may add at the same time
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = run / 'sources.json'
        sources = json.loads(path.read_text())['sources'] if path.is_file() else []
        entry = next((s for s in sources if s['url'] == source['url']), None)
        if entry is None:
            entry = {'id': f'D{len(sources) + 1}', 'supports': []}
            sources.append(entry)
        entry.update(source)
        if supports not in entry['supports']:
            entry['supports'].append(supports)
        path.write_text(json.dumps({'version': 1, 'sources': sources}, indent=2, ensure_ascii=False) + '\n')
    return entry


def add(address: str, supports: str, run_name: str | None) -> int:
    run = state_root() / 'runs' / run_name if run_name else runs.require_current()
    if not (run / 'run.json').is_file():
        raise Refusal(f'no run named {run_name}')
    supports = redact.text(' '.join(supports.split()))
    if not supports:
        raise Refusal('--supports says what the source backs in the report; nothing recorded')
    studied = studied_hosts(runs.notes(run))
    check(address, studied)
    final, body = fetch(address, studied)
    head = read_head(body)
    entry = record(run, {
        'url': redact.url(final),
        'title': clean(''.join(head.title)) or clean(head.meta.get('og:title')),
        'publisher': clean(head.meta.get('og:site_name')) or urlsplit(final).hostname,
        'date': published(head),
        'retrieved': datetime.now().astimezone().isoformat(timespec='seconds'),
    }, supports)
    print(f"{entry['id']} recorded in {run / 'sources.json'}")
    print('\n'.join(quoted('source page', [
        f"title: {entry['title'] or '(no title)'}", f"publisher: {entry['publisher']}",
        f"date: {entry['date'] or '(undated)'}", f"address: {clean(entry['url'])}"])))
    print(f"retrieved: {entry['retrieved']}")
    print(f"supports: {'; '.join(entry['supports'])}")
    return 0
