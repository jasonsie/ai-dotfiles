"""The public discovery files, robots.txt and sitemap.xml (R1): fetched once per run from the page.

A normal run may read them (they are published for crawlers), so no extra-checks gate applies. The
fetch is the extra checks' one, a `fetch` in the page's own session and origin; each answer is kept
raw in capture/discovery/, with an index of what was asked and what came back. A file answered
once, even with a 404, is not asked again.
"""
from __future__ import annotations

from html import unescape
import json
from pathlib import Path
import re
from urllib.parse import urljoin, urlsplit

from . import checks
from .paths import private_folder

SITEMAP_FILES = 5  # sitemaps read: sitemap.xml, robots.txt's Sitemap lines and an index's children, first-party only


def fetch_once(run: Path, page_address: str) -> None:
    """Fetch robots.txt and the sitemaps from the origin of a page the browser has just loaded."""
    folder = private_folder(run / 'capture/discovery')
    index_path = folder / 'index.json'
    index = json.loads(index_path.read_text()) if index_path.is_file() else []
    parts = urlsplit(page_address)
    origin = f'{parts.scheme}://{parts.netloc}'

    def ask(name: str, address: str) -> str:
        known = next((f for f in index if f['address'] == address and f['status']), None)
        if known is not None:
            return (folder / known['name']).read_text() if known['name'] and (folder / known['name']).is_file() else ''
        answer = checks.fetch(run, address, {'credentials': 'include'})
        body = answer.get('text') or ''
        index[:] = [f for f in index if f['address'] != address]
        kept = f'{len(index) + 1}-{name}' if any(f['name'] == name for f in index) else name  # another origin's
        index.append({'name': kept if answer.get('status') == 200 else None, 'address': address,
                      'status': answer.get('status') or 0, 'type': answer.get('type') or '', 'bytes': len(body)})
        if answer.get('status') == 200:
            (folder / kept).write_text(body)
        index_path.write_text(json.dumps(index, indent=1) + '\n')
        return body if answer.get('status') == 200 else ''

    robots = ask('robots.txt', origin + '/robots.txt')
    addresses = [origin + '/sitemap.xml']
    for value in re.findall(r'^\s*sitemap\s*:\s*(\S+)', robots, re.I | re.M):
        address = urljoin(origin, value)
        if urlsplit(address).netloc == parts.netloc and address not in addresses:
            addresses.append(address)
    for number, address in enumerate(addresses, 1):
        if number > SITEMAP_FILES:
            break
        body = ask('sitemap.xml' if number == 1 else f'sitemap-{number}.xml', address)
        if '<sitemapindex' in body:  # the children join the queue behind the files already named
            for child in re.findall(r'<loc>\s*(.*?)\s*</loc>', body, re.S):
                child = urljoin(origin, unescape(child))
                if urlsplit(child).netloc == parts.netloc and child not in addresses:
                    addresses.append(child)
