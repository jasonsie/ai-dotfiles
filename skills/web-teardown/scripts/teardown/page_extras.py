"""Commerce, booking and media extras, from the pages and the journey steps.

- iframe (security headers): each frame's origin with its sandbox and allow attributes, which say how
  far a payment or embed frame is kept from the page. From each rendered page, and from the frames a
  step left on the page.
- price (SEO): the prices structured data states, JSON-LD offers and microdata; values are page text,
  so a signed-in run keeps only their count and currencies.
- media-manifest (API): each HLS playlist and DASH manifest fetched, by a load or by a step such as a
  play click, cut to its facts. No address inside a manifest is kept.
"""
from __future__ import annotations

import base64
from collections import Counter
import json
from pathlib import Path
import re
from urllib.parse import urljoin, urlsplit

from . import dom, hars, redact, runs, step_traffic
from .files import read_json
from .questions.security_headers import main_document
from .questions.stack import site

TOKEN = re.compile(r'[a-z][a-z-]{1,40}')
DIRECTIVE = re.compile(r'[a-z][a-z0-9-]{1,40}')
ALLOWLIST_WORDS = ('*', "'self'", "'src'", "'none'")
# A number, with or without grouping, between an optional currency sign or code.
PRICE = re.compile(r"(?P<before>[A-Z]{3}|[A-Z]{0,2}[$€£¥₩₹])?\s*(?P<number>\d{1,3}(?:[\s']\d{3})+(?:[.,]\d{1,4})?"
                   r"|\d[\d.,]{0,14})\s*(?P<after>[A-Z]{3}|[$€£¥₩₹])?")
CURRENCY = re.compile(r'[A-Z]{3}')
SIGNS = {'€': 'EUR', '£': 'GBP', '₹': 'INR', '₩': 'KRW'}  # signs one currency uses; $ and ¥ name several
LAKHS = re.compile(r'\d{1,2}(?:,\d{2})+,\d{3}(?:\.\d{1,4})?')  # Indian grouping: 1,23,456.00
SHOWN = 8
MANIFEST = re.compile(r'\.(m3u8|mpd)$', re.I)
HLS_TYPES, DASH_TYPE = ('mpegurl',), 'dash+xml'
CODEC = re.compile(r'[A-Za-z][A-Za-z0-9]{1,7}')
PROTECTION = {'edef8ba9-79d6-4ace-a3c8-27dcd51d21ed': 'Widevine', '9a04f079-9840-4286-ab92-e65be0885f95': 'PlayReady',
              '94ce86fb-07ff-4f43-adb8-93d2fa968ca2': 'FairPlay', 'urn:mpeg:dash:mp4protection:2011': 'Common Encryption'}


def analyze_run(run: Path, evidence) -> None:
    notes = runs.notes(run)
    quote = not (notes.get('sign_in') or notes.get('signed_in'))
    steps = step_traffic.steps(run)
    for page in read_json(run / 'capture/pages.json') or []:
        folder = run / 'capture' / page['page']
        address = page.get('final_url') or page['url']
        entries = hars.page_entries(folder) or []
        try:
            rendered = dom.parse((folder / 'rendered.html').read_text(errors='replace'))
        except OSError:
            rendered = dom.parse('')
        first = {'load': 'first', 'file': 'rendered.html'}
        frames = [{'src': urljoin(address, node.attrs['src']) if node.attrs.get('src') else '',
                   'sandbox': node.attrs.get('sandbox'), 'allow': node.attrs.get('allow')}
                  for node in rendered.elements() if node.tag == 'iframe']
        add_frames(evidence, frames, address, page['page'], first)
        server = main_document(entries, page)
        server_dom = dom.parse((server or {}).get('response', {}).get('content', {}).get('text') or '')
        add_prices(evidence, rendered, server_dom, page['page'], first, quote)
        add_manifests(evidence, entries, page['page'], 'first')
    for step in steps:
        frames = (read_json(step.folder / 'after.json') or {}).get('frames') or []
        add_frames(evidence, [f for f in frames if isinstance(f, dict)], step.address, '', {'load': step.load, 'file': 'after.json'})
        add_manifests(evidence, step.entries, '', step.load)


def tokens(value) -> list[str] | str:
    """A sandbox attribute's words; 'not set' without the attribute."""
    return 'not set' if value is None else sorted(set(TOKEN.findall(str(value).lower())))


def web_origin(address: str) -> str | None:
    parts = urlsplit(address)
    return f"{parts.scheme}://{parts.netloc.rsplit('@', 1)[-1]}" if parts.scheme in ('http', 'https') and parts.netloc else None


def permissions(value) -> list[str] | str:
    """An allow attribute, directive by directive, each with its allowlist: keywords and origins only,
    so no path or query a frame was given stays."""
    if value is None:
        return 'not set'
    found = set()
    for part in re.split(r'[;,]', str(value)):  # a comma is the legacy separator
        words = part.split()
        if words and DIRECTIVE.fullmatch(words[0].lower()):
            listed = (word.lower() if word.lower() in ALLOWLIST_WORDS else web_origin(word) for word in words[1:])
            found.add(' '.join([words[0].lower(), *sorted(filter(None, listed))]))
    return sorted(found)


def add_frames(evidence, frames: list[dict], own: str, page: str, source: dict) -> None:
    """One item per origin and attribute set: two frames of one origin may be kept apart differently."""
    shown = {(item['name'], repr(item['flags']['sandbox']), repr(item['flags']['allow']), item['page'])
             for item in evidence.items['security-headers'] if item['kind'] == 'iframe'}
    grouped: dict[tuple[str, str, str], list[tuple]] = {}
    for frame in frames:
        origin = web_origin(str(frame.get('src') or '')) or 'no address (srcdoc or blank)'
        sandbox, allow = tokens(frame.get('sandbox')), permissions(frame.get('allow'))
        grouped.setdefault((origin, repr(sandbox), repr(allow)), []).append((sandbox, allow))
    for key, found in grouped.items():
        if (*key, page) in shown or not page and key in {item[:3] for item in shown}:
            continue  # a step's frame that a load or an earlier step already showed
        origin, (sandbox, allow) = key[0], found[0]
        host = urlsplit(origin).hostname
        party = 'none' if not host else 'first party' if site(host) == site(urlsplit(own).hostname or '') else 'third party'
        words = ('no sandbox' if sandbox == 'not set' else f"sandbox: {' '.join(sandbox) or 'everything off'}",
                 'no allow' if allow == 'not set' else f"allow: {'; '.join(allow) or 'empty'}")
        evidence.add('security-headers', kind='iframe', page=page, name=origin, present=True,
                     value=f"{party}; {'; '.join(words)}",
                     flags={'party': party, 'sandbox': sandbox, 'allow': allow, 'frames': len(found)}, source=source)


def offers(value, depth: int = 0):
    """(price, currency) of each priced object in a JSON-LD value."""
    if depth > 8:
        return
    if isinstance(value, list):
        for item in value[:50]:
            yield from offers(item, depth + 1)
    elif isinstance(value, dict):
        for key in ('price', 'lowPrice', 'highPrice'):
            if isinstance(value.get(key), (str, int, float)) and not isinstance(value.get(key), bool):
                yield value[key], str(value.get('priceCurrency') or '')
        for item in value.values():
            if isinstance(item, (dict, list)):
                yield from offers(item, depth + 1)


def json_ld_prices(tree: dom.Node) -> list[tuple[str, str]]:
    found = []
    for node in tree.elements():
        if node.tag == 'script' and 'ld+json' in node.attrs.get('type', '').lower():
            try:
                found += offers(json.loads(node.raw()))
            except ValueError:
                pass
    return found


def microdata_prices(tree: dom.Node) -> list[tuple[str, str]]:
    nodes = [node for node in tree.elements() if node.attrs.get('itemprop') in ('price', 'lowPrice', 'highPrice', 'priceCurrency')]
    written = lambda node: node.attrs.get('content') or ''.join(dom.texts(node)).strip()  # noqa: E731
    currencies = {id(item_of(node)): written(node) for node in nodes if node.attrs['itemprop'] == 'priceCurrency'}
    found = []
    for node in nodes:
        if node.attrs['itemprop'] != 'priceCurrency':
            scope = item_of(node)
            while scope is not None and id(scope) not in currencies:
                scope = item_of(scope)  # an offer inside an aggregate offer may leave the currency to it
            found.append((written(node), currencies.get(id(scope), '')))
    return found


def item_of(node: dom.Node) -> dom.Node | None:
    """The element that opens the microdata item holding a node."""
    found = node.parent
    while found is not None and 'itemscope' not in found.attrs:
        found = found.parent
    return found


def decimal(number: str) -> str | None:
    """A written number with a point for its decimals and no grouping; '' where one separator before
    three digits could be either; None where it is no number."""
    if LAKHS.fullmatch(number):
        return number.replace(',', '')
    spaced = re.search(r"[\s']", number)
    number = re.sub(r"[\s']", '', number)
    marks = re.findall(r'[.,]', number)
    if not marks:
        return number
    last = marks[-1]
    other = ',' if last == '.' else '.'
    if other in marks:  # two kinds: the last one holds the decimals, the other groups
        if not re.fullmatch(rf'\d{{1,3}}(?:\{other}\d{{3}})+\{last}\d{{1,4}}', number):
            return None
        return number.replace(other, '').replace(last, '.')
    if len(marks) > 1:
        return number.replace(last, '') if re.fullmatch(rf'\d{{1,3}}(?:\{last}\d{{3}}){{2,}}', number) else None
    if not re.fullmatch(r'\d+[.,]\d{1,4}', number):
        return None
    if not spaced and re.fullmatch(r'[1-9]\d{0,2}[.,]\d{3}', number):
        return ''
    return number.replace(',', '.')


def price(value, currency: str) -> tuple[str | None, str, str, str] | None:
    """(the number, or None when its separator is ambiguous; the text as written; the currency code the
    data states, else the one the text names; the code the text names where it contradicts the data)."""
    code = currency if CURRENCY.fullmatch(currency) else ''
    if not isinstance(value, str):
        return str(value), str(value), code, ''
    written = value.strip()
    hit = PRICE.fullmatch(written)
    number = decimal(hit['number']) if hit else None
    if number is None:
        return None
    around = next((word for word in (hit['before'], hit['after']) if word and CURRENCY.fullmatch(word)), '')
    named = around or next((SIGNS[word] for word in (hit['before'], hit['after']) if word in SIGNS), '')
    return number or None, written, code or around, named if code and named and named != code else ''


def shown(number: str | None, written: str, code: str, contradicted: str = '') -> str:
    note = f'; the text names {contradicted}' if contradicted else ''
    if number is None:
        return f'"{written}" {code}'.strip() + f' (decimal or thousands separator: not stated{note})'
    return f'{number} {code}'.strip() + (f' (written "{written}"{note})' if written != number or note else '')


def add_prices(evidence, rendered: dom.Node, server: dom.Node, page: str, source: dict, quote: bool) -> None:
    for name, read in (('JSON-LD', json_ld_prices), ('microdata', microdata_prices)):
        served = read(server)
        found = [hit for value, currency in read(rendered) or served if (hit := price(value, currency))]
        if not found:
            continue
        currencies = sorted({code for _, _, code, _ in found if code})
        flags = {'count': len(found), 'currencies': currencies or None, 'in server HTML': bool(served),
                 'ambiguous': sum(hit[0] is None for hit in found) or None,
                 'contradicted': sum(bool(hit[3]) for hit in found) or None}  # the data's currency kept
        if quote:
            flags['prices'] = [shown(*hit) for hit in found[:SHOWN]]
        evidence.add('seo', kind='price', page=page, name=name, present=True,
                     value=f"{len(found)} price{'s' if len(found) != 1 else ''} in {name}"
                           + (f", in {', '.join(currencies)}" if currencies else ', no currency stated'),
                     flags=flags, source=source)


def body_text(content: dict) -> str | None:
    text = content.get('text')
    if not text or content.get('encoding') != 'base64':
        return text
    try:
        return base64.b64decode(text).decode('utf-8', 'replace')
    except ValueError:
        return None


def add_manifests(evidence, entries: list[dict], page: str, load: str) -> None:
    known = {item['name'] for item in evidence.items['api'] if item['kind'] == 'media-manifest'}
    for entry in entries:
        address = redact.url(entry['request']['url']).split('?', 1)[0].split('#', 1)[0]
        content = entry['response'].get('content', {})
        mime = str(content.get('mimeType') or '').lower()
        ending = MANIFEST.search(urlsplit(address).path)
        hls = any(word in mime for word in HLS_TYPES) or bool(ending and ending.group(1).lower() == 'm3u8')
        if not (hls or DASH_TYPE in mime or ending) or address in known:
            continue
        known.add(address)
        text = body_text(content)
        value, flags = (hls_facts if hls else dash_facts)(text) if text else (
            f"{'HLS playlist' if hls else 'DASH manifest'}: its body was not kept", {})
        evidence.add('api', kind='media-manifest', page=page, name=address, present=True, value=value,
                     flags={'format': 'HLS' if hls else 'DASH', **flags},
                     source={'load': load, 'request': f"GET {address}", 'status': entry['response'].get('status')})


def heights(found: list[str]) -> str:
    numbers = sorted({int(height) for height in found})
    if not numbers:
        return ''
    return f', {numbers[0]}p' + (f' to {numbers[-1]}p' if len(numbers) > 1 else '')


def codecs(found: list[str]) -> list[str]:
    return sorted({hit.group() for listed in found for part in listed.split(',') if (hit := CODEC.match(part.strip()))})


def hls_facts(text: str) -> tuple[str, dict]:
    variants = re.findall(r'^#EXT-X-STREAM-INF:(.*)$', text, re.M)
    if variants:
        tracks = Counter(re.findall(r'^#EXT-X-MEDIA:.*?TYPE=(AUDIO|SUBTITLES|CLOSED-CAPTIONS)', text, re.M))
        tall = [hit for line in variants for hit in re.findall(r'RESOLUTION=\d+x(\d{2,5})', line)]
        return (f'HLS multivariant playlist: {len(variants)} variants{heights(tall)}',
                {'variants': len(variants), 'codecs': codecs(re.findall(r'CODECS="([^"]{1,100})"', '\n'.join(variants))),
                 'audio tracks': tracks['AUDIO'] or None, 'subtitle tracks': tracks['SUBTITLES'] + tracks['CLOSED-CAPTIONS'] or None})
    segments = len(re.findall(r'^#EXTINF:', text, re.M))
    target = re.search(r'^#EXT-X-TARGETDURATION:(\d{1,4})', text, re.M)
    method = re.search(r'^#EXT-X-KEY:METHOD=([A-Z0-9-]{2,20})', text, re.M)
    ended = '#EXT-X-ENDLIST' in text
    encryption = method.group(1) if method and method.group(1) != 'NONE' else None
    return (f"HLS media playlist: {segments} segments{f' of up to {target.group(1)} s' if target else ''}, "
            f"{'ended (on demand)' if ended else 'open (live or still growing)'}"
            + (f', encrypted ({encryption})' if encryption else ''),
            {'segments': segments, 'target seconds': int(target.group(1)) if target else None, 'encryption': encryption,
             'ended': ended, 'container': 'fragmented MP4' if '#EXT-X-MAP' in text else None})


def dash_facts(text: str) -> tuple[str, dict]:
    kind = re.search(r'<MPD\b[^>]*?\btype="(static|dynamic)"', text)
    representations = re.findall(r'<Representation\b[^>]*', text)
    tall = [hit for tag in representations for hit in re.findall(r'\bheight="(\d{2,5})"', tag)]
    schemes = re.findall(r'<ContentProtection\b[^>]*?schemeIdUri="([^"]{1,120})"', text)
    protection = sorted({PROTECTION.get(scheme.lower().removeprefix('urn:uuid:'), 'another scheme') for scheme in schemes})
    return (f"DASH manifest ({kind.group(1) if kind else 'type not stated'}): {len(representations)} representations{heights(tall)}"
            + (f", protected ({', '.join(protection)})" if protection else ''),
            {'representations': len(representations), 'codecs': codecs(re.findall(r'\bcodecs="([^"]{1,100})"', text)),
             'protection': protection or None, 'live': bool(kind and kind.group(1) == 'dynamic') or None})
