"""Internationalization: how the site serves more than one language, from what the first load recorded.

Per page: the document language and direction (server HTML against the rendered page), hreflang
alternates (server HTML, rendered page, Link header), the language links the page offers, the
headers and meta tags that name a language. Across the run: where the locale sits in addresses
(path, subdomain, query, domain). Nothing here is probed: a site is asked for no other language.
"""
from __future__ import annotations

from html.parser import HTMLParser
import re
from urllib.parse import parse_qsl, urljoin, urlsplit

from .. import redact
from ..addresses import LOCALE
from .security_headers import header_map, main_document
from .stack import site

QUESTION = 'internationalization'
LANGUAGES = frozenset(  # ISO 639-1: a two-letter path segment is a language only when it is one of these
    'aa ab ae af ak am an ar as av ay az ba be bg bh bi bm bn bo br bs ca ce ch co cr cs cu cv cy da de dv dz ee el en '
    'eo es et eu fa ff fi fj fo fr fy ga gd gl gn gu gv ha he hi ho hr ht hu hy hz ia id ie ig ii ik io is it iu ja jv '
    'ka kg ki kj kk kl km kn ko kr ks ku kv kw ky la lb lg li ln lo lt lu lv mg mh mi mk ml mn mr ms mt my na nb nd ne '
    'ng nl nn no nr nv ny oc oj om or os pa pi pl ps pt qu rm rn ro ru rw sa sc sd se sg si sk sl sm sn so sq sr ss st '
    'su sv sw ta te tg th ti tk tl tn to tr ts tt tw ty ug uk ur uz ve vi vo wa wo xh yi yo za zh zu'.split())
LOCALE_PARAMETERS = ('lang', 'locale', 'hl', 'lng', 'language', 'lc', 'culture', 'setlang', 'ui_locales')
DETAILED_PAGES = 3  # pages whose hreflang alternates are listed one by one; later pages only add their summary
LINK_ALTERNATE = re.compile(r'<([^>]*)>([^<]*)')


def locale_of(text: str) -> str | None:
    """The text when it is a language tag a route or a hostname can carry: en, pt_BR, en-us, zh-Hant."""
    found = LOCALE.fullmatch(text or '')
    if not found or text[:2] not in LANGUAGES:
        return None
    suffix = text[3:]
    return None if len(suffix) == 4 and not suffix.istitle() else text


class Markup(HTMLParser):
    """What a page's HTML says about language: the root's lang and dir, alternates, language links, meta tags."""

    def __init__(self, html: str):
        super().__init__()
        self.lang = self.direction = None
        self.alternates: list[tuple[str, str]] = []
        self.anchors: list[dict] = []
        self.metas: list[tuple[str, str]] = []
        self.seen_root = False
        self.feed(html or '')

    def handle_starttag(self, tag, attrs):
        found = {key.lower(): value or '' for key, value in attrs}
        if tag == 'html' and not self.seen_root:
            self.seen_root = True
            self.lang = found.get('lang') or found.get('xml:lang') or None
            self.direction = found.get('dir') or None
        elif tag == 'link' and 'alternate' in found.get('rel', '').lower().split() and found.get('hreflang') \
                and found.get('href'):
            self.alternates.append((found['hreflang'], found['href']))
        elif tag == 'a' and found.get('href'):
            self.anchors.append(found)
        elif tag == 'meta':
            key = found.get('property') or found.get('name') or found.get('http-equiv')
            if key and found.get('content'):
                self.metas.append((key.lower(), found['content']))


class Seen:
    """What the answer keeps between pages."""

    def __init__(self):
        self.detailed_pages = 0
        self.routes: dict[str, dict] = {}


def analyze(page: dict, capture: dict, evidence) -> None:
    seen = evidence.state(QUESTION, Seen)
    entries = (capture.get('har') or {}).get('log', {}).get('entries', [])
    address = page.get('final_url') or page['url']
    document = final_document(entries, page, address)
    server_html = (document or {}).get('response', {}).get('content', {}).get('text') or ''
    server, rendered = Markup(server_html), Markup(capture.get('rendered') or '')
    headers = header_map(document['response'].get('headers', [])) if document else {}
    own = site(urlsplit(address).hostname or '')

    def add(kind, name, present=True, **item):
        evidence.add(QUESTION, kind=kind, page=page['page'], name=name, present=present, **item)

    in_rendered, in_server = {'load': 'first', 'file': 'rendered.html'}, {'load': 'first', 'file': 'server HTML (HAR)'}
    language = rendered.lang or server.lang
    add('lang', 'html lang', present=bool(language), value=language,
        flags={'dir': rendered.direction or server.direction, 'server_html': server.lang, 'rendered_html': rendered.lang,
               'set_by_script': bool(server_html and rendered.lang and (server.lang or '').lower() != rendered.lang.lower())},
        source=in_rendered)
    declared_address = {'load': 'first', 'request': f'GET {redact.url(address)}'}
    content_language = headers.get('content-language', [])
    add('header', 'content-language', present=bool(content_language), value=', '.join(content_language) or None,
        source=declared_address)
    varies = any('accept-language' in value.lower() for value in headers.get('vary', []))
    add('header', 'vary: accept-language', present=varies, value='varies on Accept-Language' if varies else None,
        source=declared_address)
    sent = next((h['value'] for h in (document or {}).get('request', {}).get('headers', [])
                 if h['name'].lower() == 'accept-language'), None)
    if sent:
        add('header', 'accept-language sent', value=sent, source=declared_address)
    for key in ('og:locale', 'og:locale:alternate', 'content-language'):
        values = list(dict.fromkeys(v for markup in (server, rendered) for k, v in markup.metas if k == key))
        if values:
            add('meta', key, value=', '.join(values), source=in_rendered)
    alternates = hreflang_alternates(server, rendered, headers.get('link', []), address)
    declared = [(code, found['href']) for code, found in alternates.items()]
    if alternates and seen.detailed_pages < DETAILED_PAGES:
        seen.detailed_pages += 1
        for found in alternates.values():
            add('hreflang', found['code'], value=found['href'], flags={'sources': found['sources']},
                source=in_rendered if 'rendered html' in found['sources'] else declared_address)
    only = lambda label: [f['code'] for f in alternates.values() if f['sources'] == [label]]  # noqa: E731
    add('hreflang-set', 'alternates', present=bool(alternates),
        value=f'{len(alternates)} alternates' if alternates else None,
        flags={'count': len(alternates), 'x_default': 'x-default' in alternates,
               'self_reference': any(same_address(found['href'], address) for found in alternates.values()),
               'rendered_only': only('rendered html'), 'header_only': only('link header')} if alternates else {},
        source=in_rendered)
    links = list(dict.fromkeys(a['hreflang'] for a in rendered.anchors if a.get('hreflang')))
    if links:
        add('switcher', 'language links', value=', '.join(links), flags={'locales': links, 'count': len(links)},
            source=in_rendered)
    note_routes(seen, own, address, entries, alternates, rendered.anchors, page['url'])
    evidence.replace(QUESTION, {'locale-route'}, route_items(seen))


def final_document(entries: list[dict], page: dict, address: str) -> dict | None:
    """The document the page landed on: after a redirect, not the redirect's own response."""
    landed = [e for e in entries if same_address(e['request']['url'], address) and e['response'].get('status', 200) < 300
              and (e.get('_resourceType') == 'Document' or 'text/html' in e['response'].get('content', {}).get('mimeType', ''))]
    return landed[-1] if landed else main_document(entries, page)


def same_address(left: str, right: str) -> bool:
    a, b = urlsplit(left), urlsplit(right)
    return (a.hostname, a.path.rstrip('/'), a.query) == (b.hostname, b.path.rstrip('/'), b.query)


def hreflang_alternates(server: Markup, rendered: Markup, links: list[str], address: str) -> dict[str, dict]:
    """Alternates by lower-cased code, with where each was declared: the server HTML, the rendered page, a Link header."""
    found: dict[str, dict] = {}

    def note(code: str, href: str, label: str):
        entry = found.setdefault(code.lower(), {'code': code, 'href': redact.url(urljoin(address, href)), 'sources': []})
        if label not in entry['sources']:
            entry['sources'].append(label)

    for label, markup in (('server html', server), ('rendered html', rendered)):
        for code, href in markup.alternates:
            note(code, href, label)
    for value in links:
        for href, params in LINK_ALTERNATE.findall(value):
            code = re.search(r'hreflang="?([^";,\s]+)', params)
            if code and re.search(r'rel="?[^";]*\balternate\b', params):
                note(code.group(1), href, 'link header')
    return found


def note_routes(seen: Seen, own: str, address: str, entries: list[dict], alternates: dict, anchors: list[dict],
                page_url: str) -> None:
    """Where a locale sits in the addresses this page shows: its own, its documents, its alternates and links."""
    explicit = [(found['href'], found['code']) for found in alternates.values()]
    explicit += [(urljoin(address, a['href']), a['hreflang']) for a in anchors if a.get('hreflang')]
    implicit = [address, page_url] + [e['request']['url'] for e in entries if e.get('_resourceType') == 'Document']
    implicit += [urljoin(address, a['href']) for a in anchors]
    for url, declared in [(u, None) for u in implicit] + explicit:
        parts = urlsplit(url)
        host = parts.hostname or ''
        if site(host) != own:
            if declared and host:
                entry = seen.routes.setdefault('domain', {'locales': set(), 'domains': set(), 'declared': True})
                entry['locales'].add(declared.lower())
                entry['domains'].add(host)
            continue
        segments = [s for s in parts.path.split('/') if s]
        found = []
        if segments and locale_of(segments[0]):
            found.append(('path', segments[0], None))
        labels = host.split('.')
        if len(labels) >= 3 and locale_of(labels[0]):
            found.append(('subdomain', labels[0], None))
        found += [('query', value, name) for name, value in parse_qsl(parts.query)
                  if name.lower() in LOCALE_PARAMETERS and locale_of(value)]
        for mechanism, locale, parameter in found:
            entry = seen.routes.setdefault(mechanism, {'locales': set(), 'addresses': set(), 'declared': False})
            entry['locales'].add(locale.lower())
            entry['addresses'].add(redact.url(url))
            entry['declared'] = entry['declared'] or declared is not None
            if parameter:
                entry['parameter'] = parameter
            entry['own'] = own


def route_items(seen: Seen) -> list[dict]:
    items = []
    for mechanism, found in seen.routes.items():
        if len(found['locales']) < 2 and not found['declared']:
            continue  # one two-letter segment alone is as likely a word (/my/account) as a language
        locales = sorted(found['locales'])
        value = {'path': '/{locale}/…', 'subdomain': '{locale}.' + found.get('own', ''),
                 'query': '?{}={{locale}}'.format(found.get('parameter', 'lang')),
                 'domain': 'one domain per language'}[mechanism]
        flags = {'locales': locales}
        if mechanism == 'domain':
            flags['domains'] = sorted(found['domains'])
        else:
            flags['addresses'] = len(found['addresses'])
        items.append({'kind': 'locale-route', 'page': '', 'name': mechanism, 'present': True, 'value': value,
                      'flags': flags, 'source': {'load': 'first', 'file': 'addresses on the pages'}})
    return items
