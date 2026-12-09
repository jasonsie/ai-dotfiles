"""Caching: what each response says about its lifetime, how the edge answered on each load, what the
browser did with the resources on the second load, and what a service worker and the client-side
libraries add. Only headers' words, counts and names are kept: never an ETag, a body or a cached address.

The capture loads each page twice; the HAR of each load gives the headers, and the page's Resource
Timing after the second load says how each resource arrived. Chrome's HAR shows a revalidated resource
as a 200, so a 304 is read from the timing (a cache delivery that still sent bytes), or from a HAR
that does carry the 304.
"""
from __future__ import annotations

from collections import Counter
import re
from urllib.parse import urlsplit

from .. import hars, redact
from .security_headers import header_map

QUESTION = 'caching'
LONG_LIVED = 30 * 24 * 3600  # seconds; a cache lifetime of a month or more
BUNDLER_ENDING = re.compile(r'-([A-Za-z0-9_-]{8})\.(?:m?js|css|woff2?)$')  # esbuild, Vite and Rollup
TYPE_ORDER = ('document', 'stylesheet', 'script', 'font', 'image', 'fetch', 'xhr')
POLICIES_SHOWN = 3
INITIATOR_TYPES = {'navigation': 'document', 'script': 'script', 'link': 'stylesheet', 'img': 'image',
                   'fetch': 'fetch', 'xmlhttprequest': 'xhr'}
CDN_HEADERS = ('cf-cache-status', 'x-vercel-cache', 'x-nextjs-cache', 'x-cache', 'x-cache-status',
               'x-proxy-cache', 'cdn-cache-status', 'cache-status')
CDN_WORDS = re.compile(r'\b(hit|miss|stale|revalidated|bypass|dynamic|expired|updating|prerender|pass)\b', re.I)
FETCH_HANDLER = re.compile(r'addEventListener\(\s*["\']fetch["\']|\bonfetch\b')
CLIENT_CACHES = (  # (name shown, pattern for a library's name in the code and stack evidence)
    ('TanStack Query', r'tanstack query|react[- ]query|@tanstack/[\w-]*query'), ('SWR', r'\bswr\b'),
    ('Apollo Client', r'apollo'), ('urql', r'urql'), ('Relay', r'\brelay\b'), ('RTK Query', r'rtk query'),
    ('Redux Persist', r'redux-persist'), ('Workbox', r'workbox'), ('localForage', r'localforage'),
    ('Dexie', r'dexie'), ('idb', r'\bidb\b'), ('PouchDB', r'pouchdb'))
STACK_ITEMS = ('library', 'technology')
TIMED = (('from-cache', 'from cache'), ('from-worker', 'from Cache Storage'), ('revalidated', 'revalidated (304)'),
         ('fetched', 'fetched'), ('unmeasured', 'not measurable'))
UNTIMED = (('revalidated', 'revalidated (304)'), ('other', 'other'))


def analyze(page: dict, capture: dict, evidence) -> None:
    first = entries_of(capture.get('har'))
    second = entries_of(capture.get('second_har'))
    state = capture.get('cache_state')

    def add(kind, name, **item):
        evidence.add(QUESTION, kind=kind, page=page['page'], name=name, present=item.pop('present', True), **item)

    policies(add, first)
    asset_naming(add, first)
    for load, entries in (('first', first), ('second', second)):
        cdn(add, load, entries)
    if page.get('revisit', True):  # a run captured before the crawl loaded twice says so: nothing is missing
        second_load(add, second, state)
    workers(add, state, first + second)


def edge_words(headers: dict[str, list[str]]) -> list[str]:
    """What a CDN says of one answer: its cache status, and how long it has held it."""
    words = []
    for name in CDN_HEADERS:
        found = CDN_WORDS.findall(' '.join(headers.get(name, [])))
        if found:
            words.append(f'CDN {found[0].upper()}')
            break
    age = next((value for value in headers.get('age', []) if value.isdigit() and int(value) > 0), None)
    if age:
        words.append(f'age {age} s')
    return words


def entries_of(har: dict | None) -> list[dict]:
    """The http(s) responses of a HAR; a failed or inline request has no headers to read."""
    found = hars.entries(har)
    return [e for e in found if urlsplit(e['request']['url']).scheme in ('http', 'https') and e['response'].get('status')]


def resource_type(entry: dict) -> str:
    kind = str(entry.get('_resourceType') or '').lower()
    if kind:
        return kind
    mime = entry['response'].get('content', {}).get('mimeType', '').lower()
    for word, name in (('html', 'document'), ('css', 'stylesheet'), ('javascript', 'script'), ('image/', 'image'),
                       ('font', 'font'), ('json', 'fetch')):
        if word in mime:
            return name
    return 'other'


def type_rank(name: str) -> tuple[int, str]:
    return (TYPE_ORDER.index(name) if name in TYPE_ORDER else len(TYPE_ORDER), name)


def directives(value: str) -> dict[str, str]:
    found = {}
    for part in value.lower().split(','):
        key, _, setting = part.strip().partition('=')
        if key:
            found[key] = setting.strip('"')
    return found


def seconds(setting: str | None) -> int | None:
    return int(setting) if setting and setting.isdigit() else None


def hashed(address: str) -> bool:
    """A file name with a part that looks like a content hash: eight or more letters and digits, both kinds,
    or the eight characters a bundler ends a name with, which may hold no digit (chunk-CLPOnGin.js)."""
    name = urlsplit(address).path.rsplit('/', 1)[-1]
    ending = BUNDLER_ENDING.search(name)
    return bool(ending and random_letters(ending.group(1))) or any(
        len(part) >= 8 and part.isalnum() and sum(c.isdigit() for c in part) >= 2
        and sum(c.isalpha() for c in part) >= 2 for part in re.split(r'[.\-_~]', name))


def random_letters(ending: str) -> bool:
    """Whether eight characters read as a hash and not as words: all capitals (esbuild's alphabet), or
    mixed case that breaks into at least two pieces no word would (CLP·On, not React·DOM)."""
    letters = ending.replace('-', '').replace('_', '')
    if letters == ending and letters.isalpha() and letters.isupper():
        return True
    if not (any(map(str.isupper, letters)) and any(map(str.islower, letters))):
        return False  # one case and no digit reads as a word, as in style-new-2024
    pieces = re.findall(r'[A-Z]+(?![a-z])|[A-Z]?[a-z]+', letters)
    return sum(not (len(piece) >= 3 and piece[1:].islower() and re.search('[aeiouyAEIOUY]', piece)) for piece in pieces) >= 2


def long_lived(headers: dict[str, list[str]]) -> bool:
    found = directives(', '.join(headers.get('cache-control', [])))
    return 'immutable' in found or (seconds(found.get('max-age')) or 0) >= LONG_LIVED


def policies(add, entries: list[dict]) -> None:
    """The first load's cache policy per resource type: the Cache-Control values seen, with counts, and
    how many responses carry validators, an Age, an immutable or no-store directive, or a hashed name."""
    groups: dict[str, list[dict]] = {}
    for entry in entries:
        groups.setdefault(resource_type(entry), []).append(entry)
    for kind in sorted(groups, key=type_rank):
        shown: Counter = Counter()
        counts: Counter = Counter()
        varies: set[str] = set()
        for entry in groups[kind]:
            headers = header_map(entry['response'].get('headers', []))
            control = headers.get('cache-control', [])
            found = directives(', '.join(control))
            shown[', '.join(redact.header('cache-control', part.strip().lower()) for part in ', '.join(control).split(',')
                            if part.strip()) or 'no Cache-Control'] += 1
            counts.update(name for name, present in (
                ('immutable', 'immutable' in found), ('long-lived', long_lived(headers)),
                ('hashed-name', hashed(entry['request']['url'])), ('no-store', 'no-store' in found),
                ('no-cache', 'no-cache' in found), ('no-policy', not control and 'expires' not in headers),
                ('expires', 'expires' in headers), ('etag', 'etag' in headers),
                ('last-modified', 'last-modified' in headers), ('age', 'age' in headers)) if present)
            for line in headers.get('vary', []):
                varies.update(word.strip() for word in line.split(',') if word.strip())
        ranked = sorted(shown.items(), key=lambda pair: (-pair[1], pair[0]))
        value = '; '.join(f'{text} ×{count}' for text, count in ranked[:POLICIES_SHOWN])
        if len(ranked) > POLICIES_SHOWN:
            value += f'; +{len(ranked) - POLICIES_SHOWN} more'
        add('cache-policy', kind, value=value, source={'load': 'first', 'file': 'first.har'},
            flags={'requests': len(groups[kind]), **counts, **({'vary': sorted(varies)} if varies else {})})


def asset_naming(add, entries: list[dict]) -> None:
    """Scripts, stylesheets and fonts: how many carry a content hash in their name and how many are cached
    for a month or more. A long lifetime without a hash risks stale files; a hash without one wastes it."""
    assets = [e for e in entries if resource_type(e) in ('script', 'stylesheet', 'font')]
    if not assets:
        return
    counts = Counter()
    for entry in assets:
        lasting = long_lived(header_map(entry['response'].get('headers', [])))
        counts['hashed'] += hashed(entry['request']['url'])
        counts['long-lived'] += lasting
        counts['long-lived-unhashed'] += lasting and not hashed(entry['request']['url'])
    add('asset-naming', 'fingerprinted assets', source={'load': 'first', 'file': 'first.har'},
        value=f"{counts['hashed']} of {len(assets)} scripts, stylesheets and fonts carry a content hash; "
              f"{counts['long-lived']} of {len(assets)} are cached for 30 days or more",
        flags={key: count for key, count in counts.items() if count})


def cdn(add, load: str, entries: list[dict]) -> None:
    """Each cache-status header's words with counts, and the responses that carry an Age, on one load."""
    where = {'load': load, 'file': f'{load}.har'}
    for name in CDN_HEADERS:
        words: Counter = Counter()
        for entry in entries:
            for value in header_map(entry['response'].get('headers', [])).get(name, []):
                found = [word.upper() for word in CDN_WORDS.findall(value)]
                words[', '.join(found) or value.upper()[:30]] += 1
        if words:
            ranked = sorted(words.items(), key=lambda pair: (-pair[1], pair[0]))
            add('cdn', name, value='; '.join(f'{word} ×{count}' for word, count in ranked), source=where,
                flags={'requests': sum(words.values())})
    ages = [int(value) for entry in entries
            for value in header_map(entry['response'].get('headers', [])).get('age', []) if value.isdigit() and int(value) > 0]
    if ages:
        add('cdn', 'age', value=f"{len(ages)} {'response carries' if len(ages) == 1 else 'responses carry'} Age, "
                                f"up to {max(ages)} s", source=where)


def second_load(add, entries: list[dict], state: dict | None) -> None:
    """How the second load's resources arrived: from the cache without a request, revalidated (a 304), or
    fetched in full. Resource Timing says which; without it the HAR's own statuses say only what answered 304."""
    if not entries:
        add('second-load', 'all', present=False, value=None)
        return
    found, timed = arrivals(entries, state)
    labels = TIMED if timed else UNTIMED
    where = {'load': 'second', 'file': 'cache-state.json' if timed else 'second.har'}
    basis = 'resource timing' if timed else 'HAR statuses'
    groups = {'all': Counter(how for _, _, how in found)}
    for _, kind, how in found:
        groups.setdefault(kind, Counter())[how] += 1
    for kind in ['all'] + sorted((k for k in groups if k != 'all'), key=type_rank):
        counts = groups[kind]
        add('second-load', kind, source=where,
            value=', '.join(f'{counts[key]} {text}' for key, text in labels if counts[key]),
            flags={**{key: counts[key] for key, _ in labels if counts[key]}, **({'basis': basis} if kind == 'all' else {})})


def arrivals(entries: list[dict], state: dict | None) -> tuple[list[tuple[str, str, str]], bool]:
    """(address, resource type, how it came) for each resource of the second load, and whether Resource
    Timing told; without it the HAR's own statuses say only what answered 304."""
    kinds = {e['request']['url']: resource_type(e) for e in entries}
    timing = [r for r in (state or {}).get('resources') or [] if urlsplit(str(r.get('name'))).scheme in ('http', 'https')]
    if timing:
        return [(r['name'], kinds.get(r['name']) or INITIATOR_TYPES.get(r.get('type'), 'other'), arrival(r))
                for r in timing], True
    return [(e['request']['url'], resource_type(e), 'revalidated' if e['response']['status'] == 304 else 'other')
            for e in entries], False


def arrival(timing: dict) -> str:
    """One resource's way in. A cross-origin resource without Timing-Allow-Origin reports no sizes at all."""
    if timing.get('delivery') == 'cache':
        return 'revalidated' if (timing.get('transfer') or 0) > 0 else 'from-cache'
    if timing.get('delivery') == 'cache-storage':
        return 'from-worker'
    sizes = (timing.get('transfer'), timing.get('encoded'), timing.get('decoded'))
    return 'fetched' if any(sizes) else 'unmeasured'


def workers(add, state: dict | None, entries: list[dict]) -> None:
    """Each service worker's scope, script and state, and the names of the caches the page can see."""
    where = {'load': 'second', 'file': 'cache-state.json'}
    if state is None:
        return
    registered = state.get('workers') or []
    if not registered:
        add('service-worker', 'service worker', present=False, value=None, source=where)
    for worker in registered:
        script = worker.get('script')
        text = worker.get('script_text') or next(
            (e['response'].get('content', {}).get('text') for e in entries if e['request']['url'] == script), None) or ''
        flags = {'state': worker.get('state'), 'fetch-handler': bool(FETCH_HANDLER.search(text)),
                 'workbox': 'workbox' in text.lower()}
        add('service-worker', redact.url(str(worker.get('scope'))), value=redact.url(script) if script else 'no script',
            flags=flags, source=where)
        if flags['workbox']:
            add('client-cache', 'Workbox', value='in the service worker script', source=where)
    for store in state.get('caches') or []:
        count = store.get('entries') or 0
        add('cache-storage', redact.text(str(store.get('name')))[:120], value=f"{count} {'entry' if count == 1 else 'entries'}",
            source=where)


def analyze_run(run, evidence) -> None:
    """Client-side cache libraries, from the stack and code evidence every page added."""
    known = {item['name'] for item in evidence.items[QUESTION] if item['kind'] == 'client-cache'}
    for item in list(evidence.items['stack-and-hosting']):
        if item['kind'] not in STACK_ITEMS:
            continue
        for shown, pattern in CLIENT_CACHES:
            if shown not in known and re.search(pattern, str(item['name']), re.I):
                known.add(shown)
                how = {'technology': 'fingerprint'}.get(item['kind'], 'source map' if 'source map' in str(item.get('value')) else 'served code')
                evidence.add(QUESTION, kind='client-cache', page=item.get('page', ''), name=shown, present=True,
                             value=str(item['value']).replace(' (source map)', ''), flags={'via': how},
                             source=item.get('source'))
