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

from .. import redact
from .security_headers import header_map

QUESTION = 'caching'
LONG_LIVED = 30 * 24 * 3600  # seconds; a cache lifetime of a month or more
TYPE_ORDER = ('document', 'stylesheet', 'script', 'font', 'image', 'fetch', 'xhr')
POLICIES_SHOWN = 3
CDN_HEADERS = ('cf-cache-status', 'x-vercel-cache', 'x-nextjs-cache', 'x-cache', 'x-cache-status',
               'x-proxy-cache', 'cdn-cache-status', 'cache-status')
CDN_WORDS = re.compile(r'\b(hit|miss|stale|revalidated|bypass|dynamic|expired|updating|prerender|pass)\b', re.I)


def analyze(page: dict, capture: dict, evidence) -> None:
    first = entries_of(capture.get('har'))
    second = entries_of(capture.get('second_har'))

    def add(kind, name, **item):
        evidence.add(QUESTION, kind=kind, page=page['page'], name=name, present=item.pop('present', True), **item)

    policies(add, first)
    asset_naming(add, first)
    for load, entries in (('first', first), ('second', second)):
        cdn(add, load, entries)


def entries_of(har: dict | None) -> list[dict]:
    """The http(s) responses of a HAR; a failed or inline request has no headers to read."""
    found = (har or {}).get('log', {}).get('entries', [])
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
    """A file name with a part that looks like a content hash: eight or more letters and digits, both kinds."""
    name = urlsplit(address).path.rsplit('/', 1)[-1]
    return any(len(part) >= 8 and part.isalnum() and sum(c.isdigit() for c in part) >= 2
               and sum(c.isalpha() for c in part) >= 2 for part in re.split(r'[.\-_~]', name))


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
