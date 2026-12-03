"""Security headers: what the site serves the browser, read from the first load. Never probed: a run only observes.

Per page, the main document's security headers, each present or absent; a CSP set by a meta tag in
the rendered page; the cookies' flags, never their values, from the browser's cookie jar and from
any Set-Cookie header the HAR holds (agent-browser's holds none); and the CORS answers per host.
"""
from __future__ import annotations

from html.parser import HTMLParser
from urllib.parse import urlsplit

from .. import addresses, redact

QUESTION = 'security-headers'
ISOLATED = 'crossOriginIsolated'  # the global the capture reads for this answer
DOCUMENT_HEADERS = ('content-security-policy', 'strict-transport-security', 'x-frame-options',
                    'x-content-type-options', 'referrer-policy', 'permissions-policy',
                    'cross-origin-opener-policy', 'cross-origin-embedder-policy', 'cross-origin-resource-policy')
WHEN_PRESENT = ('content-security-policy-report-only',)  # worth an item only when sent


def analyze(page: dict, capture: dict, evidence) -> None:
    entries = (capture.get('har') or {}).get('log', {}).get('entries', [])
    rendered = capture.get('rendered')
    document = main_document(entries, page)
    if document is not None:
        headers = header_map(document['response'].get('headers', []))
        for name in DOCUMENT_HEADERS + WHEN_PRESENT:
            values = headers.get(name, [])
            if values or name not in WHEN_PRESENT:
                evidence.add(QUESTION, kind='header', page=page['page'], name=name, present=bool(values),
                             value='; '.join(redact.header(name, v) for v in values) or None,
                             source=source(document))
    isolated = (capture.get('globals') or {}).get(ISOLATED)
    if isolated is not None:
        add_isolation(page, str(isolated).lower() == 'true', document, evidence)
    for content in meta_policies(rendered or ''):
        evidence.add(QUESTION, kind='meta', page=page['page'], name='content-security-policy', present=True,
                     value=content, source={'load': 'first', 'file': 'rendered.html'})
    cookies, seen_cors = {}, set()
    for entry in entries:
        headers = header_map(entry['response'].get('headers', []))
        host = urlsplit(entry['request']['url']).hostname or ''
        for set_cookie in headers.get('set-cookie', []):
            name, cookie_flags = redact.cookie(set_cookie)
            domain = (cookie_flags['domain'] or host).lstrip('.')
            cookies.setdefault((name, domain), ({'host': domain, **cookie_flags}, source(entry)))
        origins = headers.get('access-control-allow-origin')
        if origins and host not in seen_cors:
            seen_cors.add(host)
            sent = headers.get('access-control-allow-credentials', [''])[0]
            evidence.add(QUESTION, kind='cors', page=page['page'], name=host, present=True, value=origins[0],
                         flags=credential_flags(origins[0], sent), source=source(entry))
    for jar_cookie in capture.get('cookies') or []:  # the jar's flags are what the browser kept
        domain = str(jar_cookie.get('domain', '')).lstrip('.')
        name = str(jar_cookie.get('name', ''))
        cookies[(name, domain)] = (jar_flags(jar_cookie, domain), {'load': 'first', 'file': 'cookies.json'})
    for (name, _), (cookie_flags, where) in cookies.items():
        evidence.add(QUESTION, kind='cookie', page=page['page'], name=name, present=True, value=redact.SECRET,
                     flags=cookie_flags, source=where)


def add_isolation(page: dict, isolated: bool, document: dict | None, evidence) -> None:
    """What the browser itself says of the page's isolation, beside the two headers that ask for it."""
    headers = header_map(document['response'].get('headers', [])) if document else {}
    asked = {name: '; '.join(headers[header]) for name, header in
             (('opener-policy', 'cross-origin-opener-policy'), ('embedder-policy', 'cross-origin-embedder-policy'))
             if header in headers}
    evidence.add(QUESTION, kind='isolation', page=page['page'], name=f'window.{ISOLATED}', present=True,
                 value=f"{str(isolated).lower()}: the page is {'' if isolated else 'not '}cross-origin isolated",
                 flags=asked, source={'load': 'first', 'file': 'globals.json'})


def credential_flags(origin: str, sent: str) -> dict:
    """Whether a browser lets another origin read this answer to a credentialed request (Fetch's CORS
    check), and why a credentials header it was sent does not count."""
    if sent == 'true' and origin != '*':
        return {'credentials': True}
    if not sent:
        return {'credentials': False}
    why = ('ignored: with a wildcard origin browsers refuse a credentialed request; others may read the answer'
           if sent == 'true' else 'ignored: browsers read only the exact value true')
    return {'credentials': False, 'credentials-header': why}


def jar_flags(cookie: dict, domain: str) -> dict:
    name = str(cookie.get('name', ''))
    prefix = next((p for p in ('__Host-', '__Secure-') if name.startswith(p)), None)
    return {'host': domain, 'secure': bool(cookie.get('secure')), 'httponly': bool(cookie.get('httpOnly')),
            'samesite': cookie.get('sameSite') or None, 'persistent': not cookie.get('session', False),
            'domain': cookie.get('domain') or None, 'path': cookie.get('path') or None, 'prefix': prefix}


def main_document(entries: list[dict], page: dict) -> dict | None:
    """The document behind the rendered page: the one loaded at the address the page ended on, when
    the server or the page sent the browser there; else the one at the address asked for."""
    return (landed_document(entries, page) if addresses.moved(page) else None) or asked_document(entries, page)


def documents(entries: list[dict]) -> list[dict]:
    return [e for e in entries if e.get('_resourceType') == 'Document'
            or e['response'].get('content', {}).get('mimeType', '').startswith('text/html')]


def answered(entry: dict) -> bool:
    return not 300 <= (entry['response'].get('status') or 0) < 400


def asked_document(entries: list[dict], page: dict) -> dict | None:
    """The document the load began with: the one at the address asked for, past an HTTP redirect."""
    found = documents(entries)
    at = lambda address: [e for e in found if address and addresses.same_address(e['request']['url'], address)]  # noqa: E731
    matched = at(page['url']) + at(page.get('final_url'))
    return next((e for e in matched if answered(e)), None) or next(iter(matched or [e for e in found if answered(e)]
                                                                         or found), None)


def landed_document(entries: list[dict], page: dict) -> dict | None:
    """The last document loaded at the address the page ended on."""
    found = [e for e in documents(entries) if e.get('_resourceType') in (None, 'Document') and answered(e)
             and addresses.same_address(e['request']['url'], page.get('final_url') or page['url'])]
    return found[-1] if found else None


def unloaded_view(entries: list[dict], page: dict) -> str | None:
    """Why the server's HTML and the rendered page are two views, when they are: scripts took the page
    to another kind of address and no document was loaded for it."""
    if not addresses.moved(page) or landed_document(entries, page) is not None:
        return None
    asked, ended = (addresses.kind(address).partition('?')[0] for address in (page['url'], page['final_url']))
    if asked == ended:
        return None
    return (f"the page ended on {redact.url(page['final_url'])} without loading it, so the server's HTML "
            f"(for {redact.url(page['url'])}) and the rendered page are two views")


def header_map(headers: list[dict]) -> dict[str, list[str]]:
    """Lower-cased names to their values; one header holding several lines (Set-Cookie) is split."""
    found: dict[str, list[str]] = {}
    for header in headers:
        for value in str(header.get('value', '')).split('\n'):
            if value.strip():
                found.setdefault(header['name'].lower(), []).append(value.strip())
    return found


def source(entry: dict) -> dict:
    request = entry['request']
    return {'load': 'first', 'request': f"{request['method']} {redact.url(request['url'])}",
            'status': entry['response'].get('status')}


def meta_policies(html: str) -> list[str]:
    class Metas(HTMLParser):
        def __init__(self):
            super().__init__()
            self.found = []

        def handle_starttag(self, tag, attrs):
            attributes = {k.lower(): v or '' for k, v in attrs}
            if tag == 'meta' and attributes.get('http-equiv', '').lower() == 'content-security-policy':
                self.found.append(attributes.get('content', ''))

    parser = Metas()
    parser.feed(html)
    return parser.found
