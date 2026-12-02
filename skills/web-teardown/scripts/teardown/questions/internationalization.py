"""Internationalization: how the site serves more than one language, from what the first load recorded.

Per page: the document language and direction (server HTML against the rendered page), hreflang
alternates (server HTML, rendered page, Link header), the language links the page offers, the
headers and meta tags that name a language. Across the run: where the locale sits in addresses
(path, subdomain, query, domain). Nothing here is probed: a site is asked for no other language.
"""
from __future__ import annotations

from collections import Counter
from html.parser import HTMLParser
import json
import re
from urllib.parse import parse_qsl, urljoin, urlsplit

from .. import redact
from ..addresses import LOCALE
from .code import scripts
from .rendering import visible_text
from .security_headers import header_map, main_document, source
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
DETAIL_LIMIT = 12  # alternates listed one by one; a longer list gets its summary and the alternates that differ
LISTED = 20  # codes a flag lists before it only counts
LANGUAGE_SELECT = re.compile(r'lang|locale', re.I)
LINK_ALTERNATE = re.compile(r'<([^>]*)>([^<]*)')
BUNDLE_FOLDERS = {'locales', 'locale', 'i18n', 'l10n', 'translations', 'translation'}  # a JSON file here is a bundle
LOCALE_FOLDERS = BUNDLE_FOLDERS | {'lang', 'langs', 'languages', 'messages', 'intl', 'strings'}  # and here with a locale
IDENTIFIER = re.compile(r'[A-Za-z0-9_.-]{1,40}')
ICU = re.compile(r'\{\s*\w+\s*,\s*(?:plural|select|selectordinal)\b')
I18N_LIBRARIES = (  # (name, marker the minified code keeps)
    ('i18next', r'i18next::'), ('react-i18next', r'react-i18next::'), ('react-intl', r'\[React Intl\]'),
    ('vue-i18n', r'__VUE_I18N_(?:FULL_INSTALL|LEGACY_API)__'), ('next-intl', r'NextIntlClientProvider'),
    # core's own `$localize.locale` fallback and API lists name $localize: only a call or a message id is use
    ('Angular i18n', r'\bloadTranslations\(|\$localize\s*`:[^`]{0,200}?@@[^`:]{1,200}:'), ('LinguiJS', r'@lingui/'),
)
INTL = re.compile(r'\bIntl\.(NumberFormat|DateTimeFormat|PluralRules|RelativeTimeFormat|ListFormat|Collator|'
                  r'DisplayNames|Segmenter|Locale)\b|\.(toLocaleString|toLocaleDateString|toLocaleTimeString)\(')
COOKIE_NAME = re.compile(r'locale|lang|lng|i18n|culture', re.I)
SYMBOLS = '$€£¥₹₩₽₺₫₴₪₱฿'
AMOUNT = r'\d{1,3}(?:[.,\u00a0\u202f ]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?'
PRICE_BEFORE = re.compile(rf'(?<![\w{SYMBOLS}])([{SYMBOLS}]|R\$|CHF|USD|EUR|GBP|JPY|CAD|AUD)\s?({AMOUNT})')
PRICE_AFTER = re.compile(rf'({AMOUNT})\s?([{SYMBOLS}]|zł|kr|Kč|CHF|USD|EUR|GBP|JPY)(?!\w)')
MONTH = r'(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?'
DATES = (  # (style, pattern); a numeric date's order is read from the day or month that exceeds 12
    ('ISO', re.compile(r'\b\d{4}-\d{2}-\d{2}\b')),
    ('numeric', re.compile(r'\b(\d{1,2})([/.])(\d{1,2})\2\d{2,4}\b')),
    ('month name first', re.compile(rf'\b{MONTH}\s\d{{1,2}},?\s\d{{4}}\b')),
    ('day first with month name', re.compile(rf'\b\d{{1,2}}\s{MONTH},?\s\d{{4}}\b')),
)
CURRENCY = re.compile(r'currency\s*:\s*["\']([A-Z]{3})["\']')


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
        self.times = 0
        self.selects: list[dict] = []
        self.select: dict | None = None
        self.feed(html or '')

    def handle_endtag(self, tag):
        if tag == 'select' and self.select is not None:
            self.selects.append(self.select)
            self.select = None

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
        elif tag == 'time':
            self.times += 1
        elif tag == 'select':
            self.select = {'id': found.get('id'), 'label': ' '.join(found.get(k, '') for k in ('name', 'id', 'class')),
                           'values': []}
        elif tag == 'option' and self.select is not None:
            self.select['values'].append(found.get('value', ''))
        elif tag == 'meta':
            key = found.get('property') or found.get('name') or found.get('http-equiv')
            if key and found.get('content'):
                self.metas.append((key.lower(), found['content']))


class Seen:
    """What the answer keeps between pages."""

    def __init__(self):
        self.detailed_pages = 0
        self.routes: dict[str, dict] = {}
        self.named: set[tuple[str, str]] = set()  # (kind, name) of items filed once for the run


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

    def add_once(kind, name, **item):
        if (kind, name) not in seen.named:
            seen.named.add((kind, name))
            add(kind, name, **item)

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
    common = Counter(tuple(f['sources']) for f in alternates.values()).most_common(1)
    if alternates and seen.detailed_pages < DETAILED_PAGES:
        seen.detailed_pages += 1
        for found in alternates.values():
            if len(alternates) > DETAIL_LIMIT and tuple(found['sources']) == common[0][0]:
                continue  # a long list is the same everywhere; only what differs is worth a row
            add('hreflang', found['code'], value=found['href'], flags={'sources': found['sources']},
                source=in_rendered if 'rendered html' in found['sources'] else declared_address)
    only = lambda label: [f['code'] for f in alternates.values() if f['sources'] == [label]]  # noqa: E731
    add('hreflang-set', 'alternates', present=bool(alternates),
        value=f'{len(alternates)} alternates' if alternates else None,
        flags={'count': len(alternates), 'locales': [f['code'] for f in alternates.values()][:LISTED],
               'x_default': 'x-default' in alternates,
               'self_reference': any(same_address(found['href'], address) for found in alternates.values()),
               'rendered_only': only('rendered html'), 'header_only': only('link header')} if alternates else {},
        source=in_rendered)
    links = list(dict.fromkeys(a['hreflang'] for a in rendered.anchors if a.get('hreflang')))
    if links:
        add('switcher', 'language links', value=', '.join(links[:LISTED]),
            flags={'locales': links[:LISTED], 'count': len(links)}, source=in_rendered)
    picker = max((s for s in rendered.selects if LANGUAGE_SELECT.search(s['label'])
                  and sum(1 for v in s['values'] if locale_of(v)) >= 3), key=lambda s: len(s['values']), default=None)
    if picker:
        languages = [v for v in picker['values'] if locale_of(v)]
        add('switcher', 'language select', value=f'{len(languages)} languages in a select',
            flags={'count': len(languages), 'id': picker['id'], 'locales': languages[:LISTED]}, source=in_rendered)
    config = next_config(server_html)
    if config:
        listed = config['locales'][:LISTED // 2]
        more = f" and {len(config['locales']) - len(listed)} more" if len(config['locales']) > len(listed) else ''
        add_once('config', 'Next.js i18n routing', value=f"locales {', '.join(listed)}{more}; default {config['default']}",
                 flags={'locales': config['locales'][:LISTED], 'locale_count': len(config['locales']),
                        'default': config['default'], 'namespaces': config['namespaces'], 'locale': config['locale']},
                 source=in_server)
    for entry in entries:
        found = bundle(entry, own)
        if found:
            add_once('bundle', found.pop('name'), **found)
    code_signals(add_once, entries, own, evidence)
    for name, found in formats(visible_text(capture.get('rendered') or ''), rendered.times).items():
        add_once('format', name, **found, source=in_rendered)
    redirect = locale_redirect(entries, page, address, own)
    if redirect:
        add_once('detection', 'redirect on first load', **redirect)
    for jar_cookie in capture.get('cookies') or []:
        name = str(jar_cookie.get('name', ''))
        if COOKIE_NAME.search(name):
            add_once('detection', f'cookie {name}', value=redact.SECRET,
                     flags={'locale_code': bool(locale_of(str(jar_cookie.get('value', '')))),
                            'host': str(jar_cookie.get('domain', '')).lstrip('.'),
                            'persistent': not jar_cookie.get('session', False)},
                     source={'load': 'first', 'file': 'cookies.json'})
    note_routes(seen, own, address, entries, alternates, rendered.anchors, page['url'])
    routes = route_items(seen)
    evidence.replace(QUESTION, {'locale-route', 'hint'}, [summary(evidence.items[QUESTION], routes)] + routes)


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
        found = locales_in(url, own)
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
        flags = {'locales': locales[:LISTED], 'locale_count': len(locales)}
        if mechanism == 'domain':
            flags['domains'] = sorted(found['domains'])
        else:
            flags['addresses'] = len(found['addresses'])
        items.append({'kind': 'locale-route', 'page': '', 'name': mechanism, 'present': True, 'value': value,
                      'flags': flags, 'source': {'load': 'first', 'file': 'addresses on the pages'}})
    return items


def next_config(html: str) -> dict | None:
    """Next.js i18n routing, from the page data its server renders: the locales, the default, the namespaces."""
    found = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    try:
        data = json.loads(found.group(1)) if found else {}
    except ValueError:
        return None
    if not data.get('locales'):
        return None
    namespaces = ((data.get('props') or {}).get('pageProps') or {}).get('_nextI18Next', {}).get('ns') or []
    return {'locales': [str(x) for x in data['locales']], 'default': data.get('defaultLocale'),
            'locale': data.get('locale'), 'namespaces': [str(x) for x in namespaces]}


def bundle(entry: dict, own: str) -> dict | None:
    """A translation bundle: a JSON response from a locale folder or named for a locale. Counts and names, no text."""
    mime = entry['response'].get('content', {}).get('mimeType', '')
    request = urlsplit(entry['request']['url'])
    segments = [s for s in request.path.split('/') if s]
    stem = segments[-1].rsplit('.', 1)[0] if segments else ''
    if 'json' not in mime and not request.path.endswith('.json') or not segments:
        return None
    folders = {s.lower() for s in segments[:-1]}
    locale = next((s for s in reversed(segments[:-1] + [stem]) if locale_of(s)), None)
    if not (folders & BUNDLE_FOLDERS or (folders & LOCALE_FOLDERS or locale_of(stem)) and locale):
        return None
    flags = {'locale': locale, 'namespace': stem if stem != locale else None}
    name = short(entry['request']['url'], own)
    try:
        data = json.loads(entry['response']['content'].get('text') or '')
    except ValueError:
        return {'name': name, 'value': 'not read', 'flags': flags, 'source': source(entry)}
    leaves = list(leaf_strings(data))
    top = list(data) if isinstance(data, dict) else []
    keys_are_text = not all(IDENTIFIER.fullmatch(str(key)) for key in top)  # gettext style: the keys are the sentences
    placeholders = {'{{name}}': sum(len(re.findall(r'\{\{[^}]+\}\}', t)) for t in leaves),
                    'ICU message': sum(len(ICU.findall(t)) for t in leaves)}
    flags.update(keys=len(leaves), depth=depth(data), keys_are_text=keys_are_text,
                 placeholders=[f'{style} {count}' for style, count in placeholders.items() if count])
    grouped = bool(top) and not keys_are_text and any(isinstance(v, (dict, list)) for v in data.values())
    if grouped:
        flags['groups'] = [str(key) for key in top[:8]]
    return {'name': name, 'value': f'{len(leaves)} keys in {len(top)} groups' if grouped else f'{len(leaves)} keys',
            'flags': flags, 'source': source(entry)}


def leaf_strings(data):
    if isinstance(data, dict):
        for value in data.values():
            yield from leaf_strings(value)
    elif isinstance(data, list):
        for value in data:
            yield from leaf_strings(value)
    elif isinstance(data, str):
        yield data


def depth(data) -> int:
    if isinstance(data, dict) and data:
        return 1 + max(depth(v) for v in data.values())
    return 0


def short(address: str, own: str) -> str:
    """An address as its path when it is on the site; in full elsewhere; redacted either way."""
    parts = urlsplit(redact.url(address))
    return (parts.path or '/') + (f'?{parts.query}' if parts.query else '') if site(parts.hostname or '') == own else redact.url(address)


def code_signals(add_once, entries: list[dict], own: str, evidence) -> None:
    """I18n libraries and Intl use in the scripts the page loaded; localization technologies the fingerprints found."""
    calls: dict[str, dict] = {}
    for entry in scripts(entries):
        text = entry['response'].get('content', {}).get('text') or ''
        where = lambda offset: {**source(entry), 'line': text.count('\n', 0, offset) + 1}  # noqa: E731
        for name, marker in I18N_LIBRARIES:
            hit = re.search(marker, text)
            if hit:
                found = where(hit.start())
                add_once('library', name, value='present', source=found,
                         flags={'script': short(entry['request']['url'], own), 'line': found['line']})
        for hit in INTL.finditer(text):
            name = f'Intl.{hit.group(1)}' if hit.group(1) else hit.group(2)
            found = calls.setdefault(name, {'calls': 0, 'scripts': set(), 'currencies': [], 'where': where(hit.start())})
            found['calls'] += 1
            found['scripts'].add(entry['request']['url'])
        numbers = calls.get('Intl.NumberFormat')
        if numbers and entry['request']['url'] in numbers['scripts']:
            numbers['currencies'] += [c for c in dict.fromkeys(CURRENCY.findall(text)) if c not in numbers['currencies']]
    for name, found in calls.items():
        count = len(found['scripts'])
        flags = {'calls': found['calls'], **({'currencies': found['currencies']} if name == 'Intl.NumberFormat' else {})}
        add_once('intl-use', name, value=f"{count} script{'s' if count != 1 else ''}", flags=flags, source=found['where'])
    for item in evidence.items['stack-and-hosting']:
        if item['kind'] == 'technology' and 'Localization' in (item.get('flags') or {}).get('categories', []):
            add_once('library', item['name'], value=item['value'], flags={'categories': item['flags']['categories']},
                     source=item.get('source'))


def locales_in(url: str, own: str) -> list[tuple[str, str, str | None]]:
    """The locales an address on the site carries: (mechanism, locale, query parameter)."""
    parts = urlsplit(url)
    host = parts.hostname or ''
    if site(host) != own:
        return []
    segments = [s for s in parts.path.split('/') if s]
    found = [('path', segments[0], None)] if segments and locale_of(segments[0]) else []
    labels = host.split('.')
    if len(labels) >= 3 and locale_of(labels[0]):
        found.append(('subdomain', labels[0], None))
    return found + [('query', value, name) for name, value in parse_qsl(parts.query)
                    if name.lower() in LOCALE_PARAMETERS and locale_of(value)]


def locale_redirect(entries: list[dict], page: dict, address: str, own: str) -> dict | None:
    """The first load's move to a locale: the redirect the HAR holds, else the page's address having changed."""
    hop = next((e for e in entries if e.get('_resourceType') == 'Document' and 300 <= e['response'].get('status', 0) < 400
                and any(h['name'].lower() == 'location' for h in e['response'].get('headers', []))), None)
    if hop:
        origin = hop['request']['url']
        location = next(h['value'] for h in hop['response']['headers'] if h['name'].lower() == 'location')
        target, status = urljoin(origin, location), hop['response']['status']
        headers = header_map(hop['response'].get('headers', []))
        sent = next((h['value'] for h in hop['request'].get('headers', []) if h['name'].lower() == 'accept-language'), None)
    elif not same_address(page['url'], address):
        origin, target, status, headers, sent = page['url'], address, None, {}, None
    else:
        return None
    found = locales_in(target, own)
    if not found:
        return None
    mechanism, locale, _ = found[0]
    return {'value': f'{short(origin, own)} → {short(target, own)}',
            'flags': {'status': status, 'locale': locale.lower(), 'mechanism': mechanism,
                      'vary_accept_language': any('accept-language' in v.lower() for v in headers.get('vary', [])),
                      'accept_language_sent': sent},
            'source': {'load': 'first', 'request': f'GET {redact.url(origin)}', 'status': status}}


def formats(text: str, time_elements: int) -> dict[str, dict]:
    """Currency and date formats in the text a page shows, as shapes: digits become 9."""
    found: dict[str, dict] = {}
    prices: dict[str, list[tuple[str, str, str]]] = {}
    for symbol, amount in ((m.group(1), m.group(2)) for m in PRICE_BEFORE.finditer(text)):
        prices.setdefault(symbol, []).append(('before', amount, f'{symbol}{shape(amount)}'))
    for amount, symbol in ((m.group(1), m.group(2)) for m in PRICE_AFTER.finditer(text)):
        prices.setdefault(symbol, []).append(('after', amount, f'{shape(amount)} {symbol}'))
    for symbol, seen in prices.items():
        decimals, groupings = Counter(), Counter()
        for _, amount, _ in seen:
            decimal, grouping = separators(amount)
            decimals.update([decimal] if decimal else [])  # a small amount has no grouping; it says nothing about it
            groupings.update([grouping] if grouping else [])
        positions = {position for position, _, _ in seen}
        position = positions.pop() if len(positions) == 1 else 'both'
        decimal = decimals.most_common(1)[0][0] if decimals else None
        grouping = groupings.most_common(1)[0][0] if groupings else None
        sample = max(seen, key=lambda item: len(item[1]))[2]
        found[f'currency {symbol}'] = {
            'value': f'{symbol} {position} the amount; decimal {decimal or "none"}, grouping {repr(grouping) if grouping else "none"}',
            'flags': {'amounts': len(seen), 'position': position, 'decimal': decimal, 'grouping': grouping, 'sample': sample}}
    styles: Counter = Counter()
    for style, pattern in DATES:
        for match in pattern.finditer(text):
            if style == 'numeric':
                first, second = int(match.group(1)), int(match.group(3))
                style_name = 'day-first numeric' if first > 12 else 'month-first numeric' if second > 12 else 'numeric, order unclear'
            else:
                style_name = style
            styles[style_name] += 1
    if styles or time_elements:
        found['date'] = {'value': f'{sum(styles.values())} dates: ' + ', '.join(f'{s} {n}' for s, n in styles.items()),
                         'flags': {'styles': [f'{s} {n}' for s, n in styles.items()], 'time_elements': time_elements}}
    return found


def shape(amount: str) -> str:
    return re.sub(r'\d', '9', amount)


def separators(amount: str) -> tuple[str | None, str | None]:
    """(decimal, grouping) of an amount: the last separator is the decimal one unless three digits follow it."""
    marks = re.findall(r'[.,\u00a0\u202f ]', amount)
    if not marks:
        return None, None
    last = amount.rsplit(marks[-1], 1)[1]
    if len(last) == 3:
        return None, marks[-1]
    grouping = next((m for m in marks[:-1] if m != marks[-1]), marks[0] if len(marks) > 1 else None)
    return marks[-1], grouping


def locales_seen(items: list[dict]) -> list[str]:
    """The distinct locales the items name. A bare language beside a region of it (en, en-US) is the
    same locale said twice."""
    codes: list[str] = []
    for item in items:
        flags = item.get('flags') or {}
        if item['kind'] in ('lang', 'meta') or (item['kind'], item['name']) == ('header', 'content-language'):
            codes += str(item.get('value') or '').split(',') + [flags.get('server_html') or '']
        elif item['kind'] == 'hreflang':
            codes.append(item['name'])
        codes += [flags.get('locale') or '', *(flags.get('locales') or [])]
    found = {code.strip().replace('_', '-').lower() for code in codes} - {'', 'x-default'}
    return sorted(code for code in found if '-' in code or not any(other.startswith(code + '-') for other in found))


def summary(items: list[dict], routes: list[dict]) -> dict:
    """The approach the signals add up to, for the agent to confirm or overrule."""
    named = lambda kind: [i['name'] for i in items if i['kind'] == kind and i.get('present', True)]  # noqa: E731
    signals = []
    if routes:
        signals.append('locales by ' + ' and '.join(r['name'] for r in routes))
    if named('hreflang-set'):
        signals.append('hreflang alternates')
    if named('config'):
        signals.append('Next.js i18n routing')
    if named('bundle'):
        signals.append('translation bundles loaded at run time')
    if named('library'):
        signals.append('an i18n library (' + ', '.join(dict.fromkeys(named('library'))) + ')')
    if named('detection') and 'redirect on first load' in named('detection'):
        signals.append('a locale redirect on first load')
    locales = locales_seen(items + routes)
    if len(locales) > 1:
        value = 'multilingual: ' + ('; '.join(signals) or 'locales ' + ', '.join(locales[:LISTED]))
    elif signals:
        seen = f'one locale seen: {locales[0]}' if locales else 'no locale seen'
        value = f"not shown to be multilingual ({seen}): {'; '.join(signals)}"
    else:
        value = 'single language: no hreflang, locale routes, translation bundles or i18n library seen'
    return {'kind': 'hint', 'page': '', 'name': 'candidate-approach', 'present': True, 'value': value,
            'source': {'load': 'first', 'file': 'computed from the items above'}}
