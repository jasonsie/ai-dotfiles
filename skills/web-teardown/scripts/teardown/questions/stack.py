"""Stack and hosting: the technologies webappanalyzer's fingerprints find on each page, the other
sites the page calls (third parties, by host and service), and the headers that name the server
and the edge in front of it.
"""
from __future__ import annotations

from html.parser import HTMLParser
import re
from urllib.parse import urljoin, urlsplit

from .. import fingerprints, redact
from .code import scripts
from .security_headers import header_map, main_document, source

QUESTION = 'stack-and-hosting'
HTML_EDGE = 100_000  # characters matched from each end of a long page
SERVER_HEADERS = ('server', 'via', 'x-powered-by')
EDGES = (  # (header, who sends it, the edge location in its value)
    ('cf-ray', 'Cloudflare', r'-([A-Z]{3})$'),
    ('x-amz-cf-pop', 'Amazon CloudFront', r'^([A-Z]{3})'),
    ('x-vercel-id', 'Vercel', r'^([a-z]{3}\d)::'),
    ('x-served-by', 'Fastly', r'-([A-Z]{3})$'),
    ('fly-request-id', 'Fly.io', r'-([a-z]{3})$'),
    ('x-nf-request-id', 'Netlify', None),
    ('x-azure-ref', 'Azure Front Door', None),
    ('akamai-grn', 'Akamai', None),
)
SECOND_LEVEL = {'ac', 'co', 'com', 'edu', 'go', 'gov', 'ne', 'net', 'or', 'org'}  # example.co.uk is one site
FILE_SIGNALS = {'cookies': 'cookies.json', 'meta': 'rendered.html', 'html': 'rendered.html', 'js': 'globals.json'}
KNOWN_HOSTS = {  # services the host alone names; a leading dot takes every host under the name
    'fonts.googleapis.com': 'Google Fonts', 'fonts.gstatic.com': 'Google Fonts', 'fonts.bunny.net': 'Bunny Fonts',
    'use.typekit.net': 'Adobe Fonts', 'p.typekit.net': 'Adobe Fonts', 'use.fontawesome.com': 'Font Awesome',
    'kit.fontawesome.com': 'Font Awesome', 'cdn.jsdelivr.net': 'jsDelivr', 'cdnjs.cloudflare.com': 'cdnjs',
    'unpkg.com': 'unpkg', 'esm.sh': 'esm.sh', 'cdn.skypack.dev': 'Skypack', 'ajax.googleapis.com': 'Google Hosted Libraries',
    'code.jquery.com': 'jQuery CDN', 'maxcdn.bootstrapcdn.com': 'BootstrapCDN', 'stackpath.bootstrapcdn.com': 'BootstrapCDN',
    '.cloudfront.net': 'Amazon CloudFront', '.akamaized.net': 'Akamai', '.b-cdn.net': 'bunny.net',
    'www.googletagmanager.com': 'Google Tag Manager', '.google-analytics.com': 'Google Analytics',
    'analytics.google.com': 'Google Analytics', '.doubleclick.net': 'Google DoubleClick',
    'connect.facebook.net': 'Meta Pixel and SDKs', 'static.cloudflareinsights.com': 'Cloudflare Web Analytics',
    'challenges.cloudflare.com': 'Cloudflare Turnstile', 'js.stripe.com': 'Stripe', '.sentry.io': 'Sentry',
    '.algolia.net': 'Algolia', '.algolianet.com': 'Algolia', 'www.youtube.com': 'YouTube',
    'www.youtube-nocookie.com': 'YouTube', 'i.ytimg.com': 'YouTube', 'player.vimeo.com': 'Vimeo',
}
FRAMEWORK_GLOBALS = {'next.version': 'Next.js', 'React.version': 'React'}
POLICY = 'content-security-policy'  # and its report-only twin: a host it names may never be asked
SHARE_IMAGES = ('og:image', 'og:image:secure_url', 'twitter:image')
REACT_DOM = re.compile(r'version:["\'`](\d+\.\d+\.\d+[\w.-]{0,40})["\'`],rendererPackageName:["\'`]react-dom["\'`]')
VERSION = re.compile(r'\d{1,4}(?:\.\d{1,6}){1,3}(?:-[\w.]{1,40})?')
LABELS = {'headers': 'header {}', 'cookies': 'cookie {}', 'meta': 'meta {}', 'js': 'global {}', 'url': 'url',
          'html': 'html', 'xhr': 'request host {}', 'implied': 'implied by {}'}


def analyze(page: dict, capture: dict, evidence) -> None:
    entries = (capture.get('har') or {}).get('log', {}).get('entries', [])
    document = main_document(entries, page)
    headers = header_map(document['response'].get('headers', [])) if document else {}
    address = page.get('final_url') or page['url']
    rendered = capture.get('rendered') or ''
    known = {(item['kind'], item['name']) for item in evidence.items[QUESTION]}

    def add(kind, name, **item):
        if (kind, name) not in known:
            known.add((kind, name))
            evidence.add(QUESTION, kind=kind, page=page['page'], name=name, present=True, **item)

    tags = Tags()
    tags.feed(rendered)
    script_sources = {entry['request']['url']: source(entry) for entry in reversed(scripts(entries))}
    for src in tags.scripts:
        script_sources.setdefault(urljoin(address, src), {'load': 'first', 'file': 'rendered.html'})
    host_sources = {}
    for entry in entries:
        host_sources.setdefault(urlsplit(entry['request']['url']).hostname or '', source(entry))
    host_sources.pop('', None)
    server_html = (document or {}).get('response', {}).get('content', {}).get('text') or ''
    own = site(urlsplit(address).hostname or '')
    found = fingerprints.match({
        'url': [address], 'html': [trimmed(rendered), trimmed(server_html)], 'scriptSrc': list(script_sources),
        'xhr': list(host_sources), 'headers': headers, 'meta': tags.meta,
        'cookies': {c['name']: [str(c.get('value', ''))] for c in capture.get('cookies') or [] if c.get('name')},
        'js': {chain: [str(value).lower() if isinstance(value, bool) else str(value)]
               for chain, value in (capture.get('globals') or {}).items()},
    }, own=lambda host: site(host) == own) if fingerprints.installed() else {}

    def where(signal, depth=0):
        kind, key = signal
        if kind == 'scriptSrc':
            return script_sources.get(key)
        if kind == 'xhr':
            return host_sources.get(key)
        if kind in FILE_SIGNALS:
            return {'load': 'first', 'file': FILE_SIGNALS[kind]}
        if kind == 'implied' and key in found and depth < 5:
            return where(found[key]['signals'][0], depth + 1)
        return source(document) if document else None

    for name, tech in sorted(found.items(), key=lambda pair: (-pair[1]['confidence'], pair[0].lower())):
        labels = [f'script {redact.url(key)}' if kind == 'scriptSrc' else LABELS.get(kind, kind).format(key)
                  for kind, key in tech['signals']]
        allowed = all(kind == 'headers' and key.lower().startswith(POLICY) for kind, key in tech['signals'])
        add('technology', name, value=tech['version'] or 'version unknown', source=where(tech['signals'][0]),
            flags={'categories': tech['categories'], 'confidence': tech['confidence'], 'signals': labels,
                   **({'allowed-only': True} if allowed else {}), **({'weak': True} if tech['weak'] else {})})
    framework_versions(add, tags, server_html, document, capture, entries)
    assets = declared_asset_sites(address, tags, server_html)
    third_parties(add, entries, address, found, host_sources, assets)
    where_document = source(document) if document else None
    for name in SERVER_HEADERS:
        if headers.get(name):
            add('hosting', name, value=redact.header(name, headers[name][0]), source=where_document)
    for name, provider, pattern in EDGES:
        if headers.get(name):
            location = re.search(pattern, headers[name][0]) if pattern else None
            add('hosting', name, value=f'{provider}, edge {location.group(1)}' if location else provider,
                source=where_document)


def framework_versions(add, rendered, server_html: str, document: dict | None, capture: dict, entries: list[dict]) -> None:
    """The framework's own version, where a marker of the rendered page or its code gives it."""
    def framework(name: str, version: str, marker: str, where: dict | None) -> None:
        found = VERSION.match(version)
        if found:
            add('framework', name, value=found.group(0), flags={'from': marker}, source=where)

    server = Tags()
    server.feed(server_html)
    for tags, where in ((rendered, {'load': 'first', 'file': 'rendered.html'}),
                        (server, source(document) if document else None)):
        if tags.angular:
            framework('Angular', tags.angular, 'the ng-version attribute', where)
    for chain, name in FRAMEWORK_GLOBALS.items():
        value = (capture.get('globals') or {}).get(chain)
        if isinstance(value, str):
            framework(name, value, f'window.{chain}', {'load': 'first', 'file': 'globals.json'})
    for entry in scripts(entries):
        text = entry['response'].get('content', {}).get('text') or ''
        hit = REACT_DOM.search(text)
        if hit:
            framework('React', hit.group(1), "react-dom's own version in the served code",
                      {**source(entry), 'line': text.count('\n', 0, hit.start()) + 1})


def declared_asset_sites(address: str, rendered: 'Tags', server_html: str) -> set[str]:
    """The sites the page's own icons and share images come from."""
    server = Tags()
    server.feed(server_html)
    return {site(host) for tags in (rendered, server)
            for found in tags.icons + [value for name in SHARE_IMAGES for value in tags.meta.get(name, [])]
            if (host := urlsplit(urljoin(address, found)).hostname)}


def third_parties(add, entries: list[dict], address: str, found: dict, host_sources: dict, assets: set[str]) -> None:
    """Each host on another site, with the service the fingerprints tie it to; unknown ones as they are, apart
    from those on a site the page takes its icons or share images from, which are the site's own."""
    own = site(urlsplit(address).hostname or '')
    services: dict[str, list[str]] = {}
    for name, tech in found.items():
        for kind, key in tech['signals']:
            host = urlsplit(key).hostname if kind == 'scriptSrc' else key if kind == 'xhr' else None
            if host and name not in services.setdefault(host, []):
                services[host].append(name)
    counts: dict[str, int] = {}
    kinds: dict[str, set] = {}
    for entry in entries:
        host = urlsplit(entry['request']['url']).hostname
        if host and site(host) != own:
            counts[host] = counts.get(host, 0) + 1
            kinds.setdefault(host, set()).add(str(entry.get('_resourceType') or 'other').lower())
    for host in sorted(counts, key=lambda h: (not services.get(h), ', '.join(services.get(h, [])), h)):
        by_name = None if services.get(host) else known_host(host)
        if not services.get(host) and not by_name and site(host) in assets:
            add('asset-host', host, value="the site's own, by where its icons or share images come from (inferred)",
                flags={'requests': counts[host], 'types': sorted(kinds[host])}, source=host_sources.get(host))
            continue
        add('third-party', host, value=', '.join(services.get(host, [])) or by_name or 'unknown service',
            flags={'requests': counts[host], 'types': sorted(kinds[host]),
                   **({'named-by': 'its host name'} if by_name else {})}, source=host_sources.get(host))


def known_host(host: str) -> str | None:
    return KNOWN_HOSTS.get(host) or next(
        (service for name, service in KNOWN_HOSTS.items() if name.startswith('.') and host.endswith(name)), None)


def site(host: str) -> str:
    """The registrable part of a host, without the public suffix list: last two labels, or three
    under a two-letter country code's second level (shop.example.co.uk -> example.co.uk)."""
    labels = host.lower().rstrip('.').split('.')
    if ':' in host or host.replace('.', '').isdigit() or len(labels) < 3:
        return host.lower()
    if len(labels[-1]) == 2 and labels[-2] in SECOND_LEVEL:
        return '.'.join(labels[-3:])
    return '.'.join(labels[-2:])


def trimmed(html: str) -> str:
    return html if len(html) <= 2 * HTML_EDGE else html[:HTML_EDGE] + html[-HTML_EDGE:]


class Tags(HTMLParser):
    """Meta tags (name or property -> content) and script addresses, as the fingerprints read them."""

    def __init__(self):
        super().__init__()
        self.meta: dict[str, list[str]] = {}
        self.scripts: list[str] = []
        self.angular: str | None = None
        self.icons: list[str] = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        self.angular = self.angular or attributes.get('ng-version')
        if tag == 'meta':
            key = attributes.get('name') or attributes.get('property')
            if key and attributes.get('content') is not None:
                self.meta.setdefault(key.lower(), []).append(attributes['content'])
        elif tag == 'link' and 'icon' in (attributes.get('rel') or '').lower() and attributes.get('href'):
            self.icons.append(attributes['href'])
        elif tag == 'script' and attributes.get('src'):
            self.scripts.append(attributes['src'])
