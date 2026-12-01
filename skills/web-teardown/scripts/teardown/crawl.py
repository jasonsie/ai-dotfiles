"""The crawl, the extra checks' second part (R20): one page of each kind of address, in the run's browser.

Addresses come from the links on every captured page, the route manifests, sitemap.xml and
robots.txt (its Allow and Disallow lines are addresses too: the owner chose no polite limits, so
robots.txt is read, not obeyed, and there are no pauses). They are grouped into kinds as the
routing answer groups them; each kind not yet captured gets one page, captured like any other, so
crawled pages feed every answer. The crawl stops when no new kind turns up, when the page budget
is spent, or when the owner says stop (Ctrl-C, or `crawl --stop` from another shell). Its log stays
in the private folder: crawl/log.json.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
from urllib.parse import urljoin, urlsplit

from . import Refusal, addresses, capture, checks, runs
from .paths import private_folder
from .questions import routing
from .questions.stack import site

DEFAULT_BUDGET = 50
SITEMAPS = 5  # sitemap files read, an index's children included
ADDRESSES = 5000  # addresses kept from sitemaps


def crawl(budget: int | None, stop: bool) -> int:
    run = runs.require_current()
    notes = runs.notes(run)
    checks.gate(notes)
    folder = private_folder(run / 'crawl')
    if stop:
        (folder / 'stop').write_text('the owner said stop\n')
        print('the crawl stops before its next page')
        return 0
    if not (run / 'capture/pages.json').is_file():
        raise Refusal('nothing captured yet: run `web-teardown capture` first; the crawl starts from its pages')
    budget = budget if budget is not None else notes.get('crawl_budget') or DEFAULT_BUDGET
    start = urlsplit(notes['url'])
    origin, own = f'{start.scheme}://{start.netloc}', site(start.hostname or '')
    log = {'budget': budget, 'sources': {}, 'visited': [], 'stopped': None}
    found: dict[str, str] = {}  # address -> where it was first seen

    def take(address: str, source: str) -> None:
        address = address.split('#', 1)[0]
        parts = urlsplit(address)
        if parts.scheme in ('http', 'https') and site(parts.hostname or '') == own and address not in found:
            found[address] = source
            log['sources'][source] = log['sources'].get(source, 0) + 1

    for address in discovery_files(run, origin):
        take(*address)
    try:
        while True:
            pages = json.loads((run / 'capture/pages.json').read_text())
            for page in pages:
                for address in page_addresses(run, page):
                    take(address, 'link')
            kinds = addresses.group(found)
            captured = {p['url'] for p in pages} | {p.get('final_url') for p in pages}
            done = {k for k, members in kinds.items() if captured & set(members)
                    or any(addresses.kind(str(url)) == k for url in captured if url)}
            waiting = [k for k in kinds if k not in done]
            if (folder / 'stop').exists():
                log['stopped'] = 'stopped by the owner'
                break
            if not waiting:
                log['stopped'] = 'no new kinds'
                break
            if len(log['visited']) >= budget:
                log['stopped'] = f'budget spent ({budget} pages)'
                break
            address = kinds[waiting[0]][0]
            capture.capture([address], announce=False)
            log['visited'].append({'kind': waiting[0], 'address': address, 'source': found[address]})
            log['kinds'] = len(kinds)
            (folder / 'log.json').write_text(json.dumps(log, indent=1, ensure_ascii=False) + '\n')
    except KeyboardInterrupt:
        log['stopped'] = 'stopped by the owner'
    (folder / 'stop').unlink(missing_ok=True)
    kinds = addresses.group(found)
    log['kinds'] = len(kinds)
    log['found'] = {kind: members[:3] for kind, members in list(kinds.items())[:200]}
    (folder / 'log.json').write_text(json.dumps(log, indent=1, ensure_ascii=False) + '\n')
    print(f"crawl: {len(log['visited'])} pages, one per kind, of {log['kinds']} kinds found; {log['stopped']}")
    print('next: web-teardown analyze')
    return 0


def page_addresses(run: Path, page: dict) -> list[str]:
    """The links on a captured page and the concrete routes its manifests declare, as addresses."""
    folder = run / 'capture' / page['page']
    base = page.get('final_url') or page['url']
    links = routing.Links()
    links.feed((folder / 'rendered.html').read_text() if (folder / 'rendered.html').is_file() else '')
    found = [urljoin(base, href) for href in links.found]
    try:
        entries = json.loads((folder / 'first.har').read_text())['log']['entries']
    except (OSError, ValueError, KeyError):
        entries = []
    for entry in entries:
        text = entry['response'].get('content', {}).get('text') or ''
        patterns = [p for p, _ in routing.next_routes(text)] if routing.NEXT_BUILD.search(text) else []
        patterns += [found_route['path'] for _, found_route in routing.router_manifest(text)]
        found += [urljoin(base, p) for p in patterns if '*' not in addresses.route_kind(p)]
    return found


def discovery_files(run: Path, origin: str) -> list[tuple[str, str]]:
    """Addresses from robots.txt (its Sitemap, Allow and Disallow lines) and the sitemaps it names."""
    out, sitemaps = [], [origin + '/sitemap.xml']
    robots = checks.fetch(run, origin + '/robots.txt', {'credentials': 'include'})
    if robots.get('status') == 200:
        for name, value in re.findall(r'^\s*(sitemap|allow|disallow)\s*:\s*(\S+)', robots.get('text') or '', re.I | re.M):
            if name.lower() == 'sitemap':
                sitemaps.append(urljoin(origin, value))
            elif '*' not in value and '$' not in value:
                out.append((urljoin(origin, value), 'robots.txt'))
    read = 0
    while sitemaps and read < SITEMAPS:
        address = sitemaps.pop(0)
        read += 1
        answer = checks.fetch(run, address, {'credentials': 'include'})
        text = (answer.get('text') or '') if answer.get('status') == 200 else ''
        locations = [loc.strip() for loc in re.findall(r'<loc>\s*(.*?)\s*</loc>', text, re.S)]
        if '<sitemapindex' in text:
            sitemaps += locations
        else:
            out += [(loc, 'sitemap.xml') for loc in locations[:ADDRESSES]]
    return list(dict.fromkeys(out))
