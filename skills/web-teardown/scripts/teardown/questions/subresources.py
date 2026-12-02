"""Subresource integrity: whether each third-party script and stylesheet of a first load is pinned to
a hash, and whether the server's HTML or a script put it on the page. Read from the recording and
the two views of the document; nothing is asked of the other site.
"""
from __future__ import annotations

from urllib.parse import urldefrag, urljoin, urlsplit

from .. import dom, redact
from .caching import resource_type
from .security_headers import QUESTION, main_document, source
from .stack import site

LINKED = {'stylesheet', 'preload', 'modulepreload'}
SERVED = (False, "in the server's HTML")
INJECTED = (True, 'injected by a script (only the rendered page has its element)')
UNNAMED = (None, 'no element names it (an import, or an element removed since)')


def analyze(page: dict, capture: dict, evidence) -> None:
    entries = (capture.get('har') or {}).get('log', {}).get('entries', [])
    document = main_document(entries, page)
    if document is None:
        return
    address = document['request']['url']
    own = site(urlsplit(address).hostname or '')
    server = elements(document['response'].get('content', {}).get('text') or '', address)
    rendered = elements(capture.get('rendered') or '', page.get('final_url') or address)
    seen = set()
    for entry in entries:
        kind, url = resource_type(entry), urldefrag(entry['request']['url'])[0]
        parts = urlsplit(url)
        if kind not in ('script', 'stylesheet') or url in seen or parts.scheme not in ('http', 'https') \
                or site(parts.hostname or '') == own:
            continue
        seen.add(url)
        integrity, (injected, how) = (server[url], SERVED) if url in server \
            else (rendered[url], INJECTED) if url in rendered else (False, UNNAMED)
        evidence.add(QUESTION, kind='sri', page=page['page'], name=redact.url(url), present=True,
                     value=f"{kind} {'with' if integrity else 'without'} integrity, {how}",
                     flags={'integrity': integrity, 'injected by script': injected, 'host': parts.hostname},
                     source=source(entry))


def elements(html: str, base: str) -> dict[str, bool]:
    """The scripts and stylesheets the document's elements name, by address: whether one of them
    carries an integrity hash."""
    root = dom.parse(html)
    declared = next((node.attrs['href'] for node in root.elements() if node.tag == 'base' and node.attrs.get('href')), '')
    base = urljoin(base, declared)
    found: dict[str, bool] = {}
    for node in root.elements():
        if node.tag == 'script':
            named = node.attrs.get('src')
        elif node.tag == 'link' and LINKED & set(node.attrs.get('rel', '').lower().split()):
            named = node.attrs.get('href')
        else:
            continue
        if named:
            url = urldefrag(urljoin(base, named.strip()))[0]
            found[url] = found.get(url, False) or bool(node.attrs.get('integrity', '').strip())
    return found
