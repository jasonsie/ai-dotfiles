"""Product type: which of nine kinds of product the site looks like, from the markers each leaves.

Each marker has a weight; a type's score is the sum of the markers seen, and the ranking is always
inferred. A marker names its evidence ids or anchors. The playbooks in the report's skill read these
ids.
"""
from __future__ import annotations

import re

from .. import dom, redact
from ..markdown import table
from .features import field_words, is_search, label_of
from .rows import Cited, INFERRED, basis_cell, where_cell
from .site import Page, Site, walk

TYPES = ('content', 'feed', 'editor', 'commerce', 'dashboard', 'chat', 'media', 'booking', 'search')
CLEAR, SECONDARY = 5, 0.5  # a top score below CLEAR is weak; another type from this share of the top is secondary too
THIN = 600  # characters of rendered text on every page, below which a capture says little
STATIC = re.compile(r'\bssg\b|getStaticProps|prerender|static|island', re.I)
ARTICLES = ('Article', 'TechArticle', 'BlogPosting', 'NewsArticle', 'HowTo', 'FAQPage')
PRICE = re.compile(r'[$€£¥]\s?\d{1,7}(?:[.,]\d{2})?(?!\d)|\d+[.,]\d{2}\s?(?:€|USD|EUR|GBP)\b')
CHARTS = r'chart\.?js|highcharts|echarts|recharts|plotly|ag[- ]?grid|apexcharts|nivo|victory|\bd3\b|vega'
CHART_MARKUP = r'recharts-|highcharts-|echarts|apexcharts-|ag-theme|ag-root|chartjs-|nvd3|plotly'
MAPS = r'mapbox|leaflet|google maps|maplibre|openlayers'
MAP_MARKUP = r'mapboxgl-map|maplibregl-map|leaflet-container|\bgm-style\b|\bol-viewport\b'
PLAYERS = r'hls\.?js|shaka|video\.?js|dash\.?js|plyr|jw ?player|flowplayer|mux'
PLAYER_MARKUP = r'\bvideo-js\b|\bplyr\b|jwplayer|shaka-video|mux-player'
EDITOR_LIBRARIES = (r'(?<![a-z])(?:prosemirror|slate(?:\.?js)?|lexical|quill(?:\.?js)?|codemirror|monaco|tiptap|ckeditor'
                    r'|tinymce|draft\.?js)(?![a-z])')  # whole names: Translate holds "slate"
SIDEBAR = re.compile(r'side|secondary|toc|menu|docs-nav|navigation-list', re.I)
DOCS_SECTIONS = re.compile(r'^/(?:docs?|guides?|learn|tutorials?|reference|api|blog|manual|handbook)(?:/|$)')
PLACE_DATE = re.compile(r'(?:[?&]|^)(?:check_?-?in|check_?-?out_?date|checkout_?date|arrive|depart|departure|arrival|guests|adults|rooms'
                        r'|lat|lng|lon|location|destination)=', re.I)
CART = re.compile(r'/(?:cart|basket|bag|checkout)(?:/|\?|$)', re.I)
SEARCH_QUERY = re.compile(r'\?(?:[^=&]*=\*&)*(?:q|query|search|s|keywords?)=\*', re.I)
SEARCH_PATH = re.compile(r'/(?:search|query|suggest|autocomplete|typeahead)(?:/|$|\?)', re.I)
MESSAGE_KEYS = re.compile(r'\b(?:message|messages|text|channel|sender|author|room|conversation|chat)\b\s*:', re.I)
OPERATION_KEYS = re.compile(r'\b(?:ops?|operations?|delta|steps|revision|clientid|awareness)\b\s*:', re.I)
FILTERS = re.compile(r'filter|facet|refine', re.I)
CHOOSER = re.compile(r'lang|locale|currency|country|region|theme|version', re.I)  # picks how the site reads, not what it lists
IMAGE_RESIZE = re.compile(r'[?&](?:w|width|q|quality|fit|auto|fm|format|dpr)=', re.I)


class Seen:
    """The run's evidence and pages, asked the questions markers ask."""

    def __init__(self, site: Site, drafted: dict):
        self.site, self.features = site, drafted['features']
        self.templates = drafted['components']['kind_drafts']  # not merged: a kind's own counts and page

    def items(self, question: str, kind: str | None, test) -> Cited | None:
        found = [item for item in self.site.items(question, *([kind] if kind else [])) if test(item)]
        return cited(evidence=[item['id'] for item in found]) if found else None

    def technology(self, names: str | None = None, categories: tuple = ()) -> Cited | None:
        pattern = re.compile(names, re.I) if names else None
        return self.items('stack-and-hosting', None, lambda item: item.get('present', True)
                          and not (item.get('flags') or {}).get('allowed-only') and (
            bool(pattern and pattern.search(item['name']))
            or bool(set(categories) & set((item.get('flags') or {}).get('categories') or []))))

    def addresses(self, pattern, how: tuple = ()) -> Cited | None:
        return self.items('routing', 'address-kind', lambda item: bool(pattern.search(item['name'])) and (
            not how or bool(set(how) & set((item.get('flags') or {}).get('seen') or []))))

    def endpoints(self, test) -> Cited | None:
        return self.items('api', 'endpoint', test)

    def paged(self) -> Cited | None:
        for kind in ('endpoint', 'graphql-operation'):
            found = self.items('api', kind, lambda item: bool((item.get('flags') or {}).get('pagination')))
            if found:
                return found
        return None

    def json_ld(self, *types: str) -> Cited | None:
        return self.items('seo', 'tag', lambda item: item['name'] == 'structured-data'
                          and bool(set(types) & set(str(item.get('value') or '').split(', '))))

    def elements(self, test, least: int = 1) -> Cited | None:
        """Pages with at least this many elements that pass."""
        anchors = []
        for page in self.site.pages:
            found = [node for node in walk(page.rendered) if test(node)]
            if len(found) >= least:
                anchors.append(page.anchor(found[0]))
        return cited(anchors=anchors) if anchors else None

    def markup(self, pattern: str) -> Cited | None:
        found = re.compile(pattern, re.I)
        return self.elements(lambda node: bool(found.search(node.attrs.get('class', '')) or found.search(node.tag)))

    def feature(self, *phrases: str) -> Cited | None:
        rows = [row for row in self.features if row['feature'] in phrases]
        return cited([i for row in rows for i in row['evidence']], [a for row in rows for a in row['anchors']]) if rows else None

    def structures(self, least: int, test) -> Cited | None:
        anchors = [a for found in self.templates for row in found['components']
                   if row['kind'] == 'repeated structure' and row['count'] >= least and test(row, found)
                   for a in row['anchors']]
        return cited(anchors=anchors) if anchors else None

    def code(self, pattern) -> Cited | None:
        anchor = self.site.find_in_scripts(pattern)
        return cited(anchors=[anchor]) if anchor else None

    def traffic(self, test) -> Cited | None:
        anchors = []
        for page in self.site.pages:
            found = next((entry for entry in page.entries if test(entry)), None)
            if found:
                anchors.append(page.request(found))
        return cited(anchors=anchors) if anchors else None

    def live(self, shapes=None) -> Cited | None:
        for kind in ('websocket', 'event-stream'):
            found = self.items('api', kind, lambda item: shapes is None or bool(shapes.search(' '.join(
                shape for key in ('shapes', 'step shapes') for shape in (item.get('flags') or {}).get(key) or []))))
            if found:
                return found
        return None

    def share_of_pages(self, question: str, kind: str, test) -> Cited | None:
        """Items that pass on at least half the pages."""
        found = [item for item in self.site.items(question, kind) if test(item)]
        pages = {page for item in found for page in self.site.pages_of(item)}
        return cited([item['id'] for item in found]) if found and 2 * len(pages) >= len(self.site.pages) else None


def cited(evidence=(), anchors=()) -> Cited:
    found = Cited()
    found.cite(evidence, anchors, INFERRED, 'the marker')
    return found


def words(pattern: str):
    found = re.compile(pattern, re.I)
    return lambda node: any(found.search(node.attrs.get(key, '')) for key in ('placeholder', 'aria-label', 'name', 'class'))


def sidebar(node: dom.Node) -> bool:
    named = node.tag == 'aside' or SIDEBAR.search(f"{node.tag} {node.attrs.get('class', '')}")
    if not (named and (node.tag in ('aside', 'nav') or '-' in node.tag or node.tag == 'div')):
        return False
    return sum(1 for n in node.elements() if n.tag == 'a') >= 10


def results_page(page: Page) -> bool:
    return bool(SEARCH_QUERY.search(page.template) or '/search' in page.template)


def among_filters(node: dom.Node) -> bool:
    while node is not None:
        if FILTERS.search(' '.join(node.attrs.get(key, '') for key in ('class', 'id', 'aria-label'))):
            return True
        node = node.parent
    return False


def facets(seen: Seen) -> Cited | None:
    for page in seen.site.pages:
        found = [node for node in walk(page.rendered)
                 if (node.tag == 'select' or node.attrs.get('role') == 'combobox') and not is_search(node)
                 and not CHOOSER.search(' '.join([field_words(node), node.attrs.get('class', ''), label_of(page, node)]))
                 and (results_page(page) or among_filters(node))]
        if len(found) >= 2:
            return cited(anchors=[page.anchor(found[0])])
    return None


def prices(seen: Seen) -> Cited | None:
    for page in seen.site.pages:
        found = [node for node in walk(page.rendered) if node.tag not in ('pre', 'code')
                 and not node.within('pre') and not node.within('code') and PRICE.search(node.raw())]
        if len(found) >= 3:
            return cited(anchors=[page.anchor(found[0])])
    return None


def many_calls(seen: Seen) -> Cited | None:
    calls = seen.site.items('api', 'endpoint')
    total = sum((item.get('flags') or {}).get('calls', 0) - (item.get('flags') or {}).get('in-steps', 0)
                for item in calls)  # a page's own calls, not what a person's steps added
    return cited([item['id'] for item in calls]) if total >= 10 * len(seen.site.pages) else None


def client_shell(item: dict) -> bool:
    return item['name'] == 'server-html-text' and (item.get('flags') or {}).get('ratio', 1) < 0.2


MARKERS = (  # (type, marker id, weight, what it sees, how to find it)
    ('content', 'static-render', 3, 'pages rendered ahead of the visit', lambda s: s.items(
        'rendering', 'render-context', lambda i: bool(STATIC.search(f"{i['name']} {i.get('value')}")))),
    ('content', 'server-text', 2, "most pages' text is in the server's HTML", lambda s: s.share_of_pages(
        'seo', 'content', lambda i: (i.get('flags') or {}).get('ratio', 0) >= 0.5
        and (i.get('flags') or {}).get('rendered_chars', 0) >= THIN)),
    ('content', 'article-jsonld', 3, 'article structured data', lambda s: s.json_ld(*ARTICLES)),
    ('content', 'docs-technology', 2, 'a documentation, blog or static-site tool', lambda s: s.technology(
        categories=('Documentation', 'Static site generator', 'Blogs'))),
    ('content', 'many-kinds', 2, 'ten or more kinds of address', lambda s: s.items(
        'routing', 'address-kind', lambda i: True) if len(s.site.items('routing', 'address-kind')) >= 10 else None),
    ('content', 'docs-addresses', 2, 'addresses under docs, guide, learn, reference or blog', lambda s: s.addresses(DOCS_SECTIONS)),
    ('content', 'docs-sidebar', 3, 'a sidebar of ten or more links', lambda s: s.elements(sidebar)),
    ('content', 'code-blocks', 2, 'three or more code blocks on a page', lambda s: s.elements(lambda n: n.tag == 'pre', 3)),
    ('content', 'search-box', 1, 'a way to search', lambda s: s.feature('search')),
    ('feed', 'image-cards', 4, 'a card with an image, repeated eight times or more', lambda s: s.structures(
        8, lambda row, _: 'holds an image' in row['markers'])),
    ('feed', 'paged-calls', 2, 'calls paged by cursor, page or offset', lambda s: s.paged()),
    ('feed', 'infinite-scroll', 2, 'more loads as the page scrolls', lambda s: s.feature('load more as you scroll', 'load more items')),
    ('feed', 'image-cdn', 2, 'images asked for by width or quality', lambda s: s.elements(
        lambda n: n.tag in ('img', 'source') and bool(IMAGE_RESIZE.search(n.attrs.get('src', '') + n.attrs.get('srcset', ''))), 3)),
    ('feed', 'srcset', 1, 'responsive image sets', lambda s: s.elements(lambda n: n.tag in ('img', 'source') and 'srcset' in n.attrs, 3)),
    ('feed', 'masonry', 3, 'a masonry layout', lambda s: s.markup(r'masonry')),
    ('editor', 'editor-markup', 4, 'an editor library on the page', lambda s: s.feature('edit rich text', 'edit code')),
    ('editor', 'editor-library', 2, 'an editor library in the stack', lambda s: s.technology(EDITOR_LIBRARIES, ('Rich text editors',))),
    ('editor', 'contenteditable', 2, 'text edited in place', lambda s: s.elements(
        lambda n: n.attrs.get('contenteditable', 'false') in ('', 'true', 'plaintext-only') and 'contenteditable' in n.attrs)),
    ('editor', 'operations-socket', 4, 'operations or revisions over a live channel', lambda s: s.live(OPERATION_KEYS)),
    ('editor', 'autosave', 2, 'saves by PUT or PATCH', lambda s: s.endpoints(lambda i: i['name'].startswith(('PUT ', 'PATCH ')))),
    ('editor', 'canvas', 1, 'canvas drawing', lambda s: s.feature('see canvas graphics')),
    ('commerce', 'product-jsonld', 4, 'product or offer structured data', lambda s: s.json_ld('Product', 'Offer', 'AggregateOffer')),
    ('commerce', 'cart-route', 3, 'a cart or checkout address', lambda s: s.addresses(CART)),
    ('commerce', 'add-to-cart', 3, 'an add-to-cart control', lambda s: s.feature('add to the cart', 'check out')),
    ('commerce', 'prices', 2, 'prices on a page', prices),
    ('commerce', 'structured-prices', 2, 'prices in JSON-LD or microdata', lambda s: s.items(
        'seo', 'price', lambda i: True)),
    ('commerce', 'payment-sdk', 2, 'a payment provider', lambda s: s.technology(r'stripe|paypal|adyen|braintree|klarna', ('Payment processors',))),
    ('commerce', 'shop-platform', 3, 'a shop platform', lambda s: s.technology(categories=('Ecommerce',))),
    ('commerce', 'cart-api', 2, 'cart, checkout or order calls', lambda s: s.endpoints(
        lambda i: bool(re.search(r'/(?:cart|checkout|orders?)(?:/|$)', i['name'])))),
    ('dashboard', 'signed-in', 3, 'the run signed in', lambda s: cited(anchors=[f'{s.site.pages[0].id} run.json sign-in'])
     if not s.site.quote and s.site.pages else None),
    ('dashboard', 'charts', 3, 'a charting or grid library', lambda s: s.technology(CHARTS) or s.markup(CHART_MARKUP)),
    ('dashboard', 'data-grid', 2, 'a data grid', lambda s: s.elements(lambda n: n.attrs.get('role') in ('grid', 'treegrid'))),
    ('dashboard', 'client-shell', 1, 'pages built by scripts', lambda s: s.share_of_pages('seo', 'content', client_shell)),
    ('dashboard', 'many-calls', 2, 'ten or more calls a page', many_calls),
    ('dashboard', 'dashboard-route', 2, 'a dashboard, analytics or reports address', lambda s: s.addresses(
        re.compile(r'^/(?:[a-z]{2}/)?(?:dashboards?|analytics|reports?|insights|metrics)(?:/|\?|$)'))),
    ('chat', 'live-channel', 3, 'a WebSocket or event stream', lambda s: s.live()),
    ('chat', 'message-shapes', 3, 'messages over the live channel', lambda s: s.live(MESSAGE_KEYS)),
    ('chat', 'message-list', 2, 'a message log', lambda s: s.elements(lambda n: n.attrs.get('role') == 'log')
     or s.structures(3, lambda row, _: bool(re.search('message', row['name'], re.I)))),
    ('chat', 'composer', 3, 'a place to write a message', lambda s: s.elements(
        lambda n: (n.tag == 'textarea' or 'contenteditable' in n.attrs) and words(r'message|reply|chat')(n))),
    ('chat', 'chat-address', 2, 'chat, channel or message addresses', lambda s: s.addresses(
        re.compile(r'/(?:chat|channels?|messages?|inbox|conversations?)(?:/|\?|$)'))),
    ('chat', 'chat-widget', 1, 'a chat widget', lambda s: s.technology(categories=('Live chat',))),
    ('media', 'media-element', 3, 'video or audio elements', lambda s: s.feature('play video', 'play audio')),
    ('media', 'manifest', 4, 'a streaming manifest', lambda s: s.traffic(
        lambda e: bool(re.search(r'\.(?:m3u8|mpd)(?:\?|$)', e['request']['url'], re.I)))
     or s.items('api', 'media-manifest', lambda i: True)),  # one a journey step fetched, after a play click
    ('media', 'player', 3, 'a video player library', lambda s: s.technology(PLAYERS) or s.markup(PLAYER_MARKUP)),
    ('media', 'video-technology', 1, 'an embedded or hosted video service', lambda s: s.technology(categories=('Video players',))),
    ('media', 'media-jsonld', 2, 'video or audio structured data', lambda s: s.json_ld(
        'VideoObject', 'MusicRecording', 'PodcastEpisode', 'Movie')),
    ('media', 'watch-address', 2, 'watch or listen addresses', lambda s: s.addresses(
        re.compile(r'/(?:watch|videos?|listen|episodes?)(?:/|\?|$)'))),
    ('booking', 'maps', 3, 'a map library', lambda s: s.technology(MAPS, ('Maps',)) or s.markup(MAP_MARKUP)),
    ('booking', 'date-picker', 3, 'a date picker', lambda s: s.elements(
        lambda n: n.tag == 'input' and n.attrs.get('type') in ('date', 'datetime-local') or bool(
            re.search(r'date-?picker|calendar', n.attrs.get('class', ''), re.I))
        or words(r'check[-_ ]?in(?:[-_ ]?date|(?-i:(?![a-z]))(?![-_ ](?:store|the|with)\b))|check[-_ ]?out[-_ ]?date')(n))),
    ('booking', 'place-date-parameters', 3, 'place, date or guest parameters', lambda s: s.addresses(
        re.compile(r'[?&](?:check_?-?in|check_?-?out|arrive|depart|guests|adults|rooms|lat|lng|location|destination)=', re.I))
     or s.traffic(lambda e: bool(PLACE_DATE.search('?' + e['request']['url'].partition('?')[2])))),
    ('booking', 'booking-jsonld', 3, 'lodging, event or place structured data', lambda s: s.json_ld(
        'LodgingBusiness', 'Hotel', 'Event', 'FlightReservation', 'Place', 'Restaurant', 'Accommodation')),
    ('booking', 'booking-controls', 2, 'reserve or availability controls', lambda s: s.feature('book or reserve', 'check availability')),
    ('search', 'results-address', 4, 'a visited results address with a query', lambda s: s.addresses(
        SEARCH_QUERY, ('page', 'navigation', 'crawl', 'data request'))),
    ('search', 'search-address', 1, 'a linked search address', lambda s: s.addresses(re.compile(r'/search(?:/|\?|$)'))),
    ('search', 'search-engine', 3, 'a search service', lambda s: s.technology(r'algolia|elasticsearch|typesense|meilisearch|coveo',
                                                                              ('Search engines',))),
    ('search', 'search-api', 3, 'calls that answer a query with hits', lambda s: s.endpoints(
        lambda i: bool(SEARCH_PATH.search(i['name'])) or bool(re.search(r'\b(?:hits|results)\b', str(i.get('value')))))),
    ('search', 'search-field', 2, 'a search field', lambda s: s.elements(
        lambda n: n.tag == 'input' and (n.attrs.get('type') == 'search' or n.attrs.get('role') == 'searchbox'))),
    ('search', 'facets', 2, 'two or more filters beside the results', facets),
    ('search', 'result-list', 1, 'a list of results', lambda s: s.structures(
        8, lambda row, found: any(SEARCH_QUERY.search(t) or '/search' in t for t in found['kinds']))),
)


def build(site: Site, drafted: dict) -> dict:
    seen = Seen(site, drafted)
    ranking = {name: {'type': name, 'score': 0, 'markers': [], 'missed': []} for name in TYPES}
    for kind, marker, weight, what, find in MARKERS:
        found = find(seen)
        if found is None:
            ranking[kind]['missed'].append(marker)
            continue
        ranking[kind]['score'] += weight
        ranking[kind]['markers'].append({'marker': marker, 'weight': weight, 'saw': what, **found.data()})
    ordered = sorted(ranking.values(), key=lambda r: (-r['score'], TYPES.index(r['type'])))
    top = ordered[0]['score']
    focus = redact.text(site.notes['focus']) if site.notes.get('focus') else None
    return {'focus': focus, 'guess': ordered[0]['type'] if top else None, 'basis': INFERRED,
            'strength': 'clear' if top >= CLEAR else 'weak',
            'secondary': [r['type'] for r in ordered[1:] if r['score'] >= max(CLEAR, SECONDARY * top)],
            'thin': thin(site), 'ranking': ordered}


def thin(site: Site) -> str | None:
    """Why the capture says little, when every page shows hardly any text."""
    texts = [sum(len(piece) for piece in dom.texts(page.rendered)) for page in site.pages]
    if texts and max(texts) >= THIN:
        return None
    blocked = any('blocked' in problem for page in site.pages for problem in page.record.get('problems', []))
    shown = f'every page shows under {THIN} characters of text'
    return f"the capture is thin: {shown}{', and the site blocked the browser' if blocked else ''}"


def markdown(site: Site, data: dict) -> list[str]:
    guess = data['guess']
    lines = [f"Owner's focus: {data['focus'] or 'none given'}", '']
    if guess is None:
        lines += ['Product type: no marker of any type was seen.', '']
    else:
        weak = ', weak: the markers are few' if data['strength'] == 'weak' else ''
        also = f"; secondary: {', '.join(data['secondary'])}" if data['secondary'] else ''
        lines += [f'Product type: **{guess}** (inferred from the markers below{weak}){also}.', '']
    if data['thin']:
        lines += [f"Note: {data['thin']}; the scores say little.", '']
    lines += table(('Rank', 'Type', 'Score', 'Markers seen'),
                   [(number, r['type'], r['score'], ', '.join(m['marker'] for m in r['markers']))
                    for number, r in enumerate(data['ranking'], 1)])
    for r in data['ranking']:
        if r['markers']:
            lines += [f"## {r['type']} (score {r['score']})", '']
            lines += table(('Marker', 'Weight', 'What it saw', 'Basis', 'Evidence and anchors'),
                           [(m['marker'], m['weight'], m['saw'], basis_cell(m), where_cell(m)) for m in r['markers']])
        if r['missed']:
            lines += [f"{'Not seen' if r['markers'] else '## ' + r['type'] + ' (score 0): not seen'}: "
                      f"{', '.join(r['missed'])}.", '']
    return lines
