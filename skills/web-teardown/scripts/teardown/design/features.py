"""Features: what a user can do, each as a verb phrase with where it is offered and what shows it.

Forms and controls come from the rendered pages; kinds of address, API calls, journey steps, live
channels and the service worker from the evidence; media, editors and infinite scroll from the pages
and their code. A feature read off explicit markup or recorded behaviour is observed; one named from
wording, an address or a method and path is inferred, and says from what.
"""
from __future__ import annotations

from collections import Counter
import re
from urllib.parse import urlsplit

from .. import dom
from ..markdown import table
from ..questions.stack import site as registrable
from .rows import Cited, INFERRED, OBSERVED, basis_cell, listed, where_cell
from .site import Page, Site, walk

ROWS, SIGNALS, NAMES = 80, 6, 12
SEARCH_NAMES = {'q', 'query', 'search'}
CONTROL_PHRASES = (  # (the feature, the words in a control's accessible name), first match wins
    ('open or close the navigation', r'(?:open|toggle|close|show|hide)\b.*\b(?:navigation|menu|sidebar)'),
    ('add to the cart', r'add to (?:the )?(?:cart|bag|basket)|in den (?:warenkorb|einkaufswagen)|ajouter au panier'
     r'|(?:añadir|agregar) (?:al|a la) (?:carrito|cesta)|aggiungi al carrello|(?:adicionar|colocar) (?:ao carrinho|[àa] (?:sacola|cesta))'
     r'|in (?:de )?winkel(?:wagen|mand)|lägg i (?:varu|kund)(?:korgen|vagnen)|læg i kurven|legg i handle(?:kurv|vogn)'
     r'|dodaj do koszyka|sepete ekle|в корзину|カートに(?:入れる|追加)|加入(?:购物车|購物車)|장바구니(?:에)? ?(?:담기|추가)'),
    ('check out', r'\bcheck[ -]?out\b(?! (?:date|time|our|the|my|this|these|some|more|what|how|all)\b)'
     r'|place (?:the |your )?order|^buy\b(?! (?:me|us)\b)'),
    ('accept or refuse cookies', r'cookie|got it|accept all|reject all'), ('change the theme', r'\btheme\b|dark mode|light mode'),
    ('change the language', r'\blanguage\b|\blocale\b'), ('choose a version', r'\bversion\b'),
    ('copy to the clipboard', r'\bcopy\b'), ('share', r'\bshare\b'), ('save or bookmark', r'^save\b|bookmark|wishlist|favou?rite'),
    ('like or vote', r'\b(?:up|down)?vote\b|^like\b'), ('follow', r'\bfollow\b'), ('play or pause media', r'\bplay\b|\bpause\b'),
    ('upload a file', r'\bupload\b|\battach\b'), ('download', r'\bdownload\b'),
    ('load more items', r'(?:load|show|see) more'), ('sort the results', r'^sort\b'), ('filter the results', r'\bfilters?\b|\brefine\b'),
    ('sign out', r'(?:sign|log) ?out'), ('create an account', r'sign ?up|\bregister\b|create (?:an )?account'),
    ('sign in', r'(?:sign|log) ?in\b'), ('subscribe by email', r'\bsubscribe\b'), ('send a message', r'^send\b'),
    ('write a comment', r'\bcomment\b|\breply\b'), ('delete an item', r'\bdelete\b|\bremove\b'), ('edit an item', r'^edit\b'),
    ('book or reserve', r'^book\b|\breserve\b'), ('check availability', r'availability'), ('search', r'\bsearch\b'),
)
ADDRESS_PHRASES = (  # (the feature, a pattern on a kind of address)
    ('keep a cart', r'/(?:cart|basket|bag)(?:/|\?|$)'), ('check out', r'/checkout(?:/|\?|$)'),
    ('sign in', r'/(?:log-?in|sign-?in)(?:/|\?|$)'), ('create an account', r'/(?:sign-?up|register)(?:/|\?|$)'),
    ('manage account settings', r'/(?:settings|account|profile|preferences)(?:/|\?|$)'),
    ('search', r'/search(?:/|\?|$)|\?(?:[^=&]*=\*&)*(?:q|query|search|s|keywords?)=\*'),
)
CART_ACTION = re.compile(r'/cart/add(?:\.js)?(?:[/?#]|$)', re.I)
CART_NAME = re.compile(r'add[-_]?to[-_]?(?:cart|bag|basket)', re.I)
SHORTCUT = re.compile(r'(⌘|\b(?:Command|Cmd|Control|Ctrl|Meta|Alt|Option|Shift)\b)[ +\-]*([A-Z0-9/?.]\b|[/?.])')
EDITORS = (('edit rich text', re.compile(r'(?<![\w-])(?:ProseMirror|ql-editor|DraftEditor-root|tiptap)(?![\w-])'),
            ('data-slate-editor', 'data-lexical-editor')),
           ('edit code', re.compile(r'(?<![\w-])(?:cm-editor|CodeMirror|monaco-editor|ace_editor)(?![\w-])'), ()))
EMBEDDED_VIDEO = re.compile(r'(?:youtube(?:-nocookie)?\.com/embed|player\.vimeo\.com|\bwistia\b|loom\.com/embed)', re.I)
FILE = re.compile(r'\.[a-z0-9]{2,5}$', re.I)  # /llms.txt: a file, not a page
OBSERVER = re.compile(r'new IntersectionObserver')
VERBS = {'GET': 'load', 'POST': 'send', 'PUT': 'update', 'PATCH': 'update', 'DELETE': 'delete'}
GENERIC_SEGMENTS = {'api', 'v1', 'v2', 'v3', 'v4', 'json', 'rest', 'data'}


class Features:
    def __init__(self, site: Site):
        self.site = site
        self.found: dict[str, dict] = {}

    def add(self, feature: str, purpose: str, signal: str, pages=(), evidence=(), anchors=(), basis=OBSERVED,
            why: str | None = None) -> None:
        row = self.found.setdefault(feature, {'purpose': purpose, 'pages': [], 'signals': Counter(), 'cited': Cited()})
        row['pages'] += [page for page in pages if page not in row['pages']]
        row['signals'][signal] += 1
        row['cited'].cite(evidence, anchors, basis, why)

    def rows(self) -> list[dict]:
        out = []
        order = {page.id: number for number, page in enumerate(self.site.pages)}
        for number, (feature, row) in enumerate(list(self.found.items())[:ROWS], 1):
            pages = sorted(row['pages'], key=lambda p: order.get(p, 0))
            signals = [signal if count == 1 else f'{signal} ×{count}' for signal, count in row['signals'].most_common(SIGNALS)]
            if len(row['signals']) > SIGNALS:
                signals.append(f"{len(row['signals']) - SIGNALS} more")
            out.append({'id': f'F{number}', 'feature': feature, 'purpose': row['purpose'],
                        'templates': list(dict.fromkeys(self.site.by_id[p].template for p in pages)), 'pages': pages,
                        'signals': signals, **row['cited'].data()})
        return out


def build(site: Site) -> list[dict]:
    found = Features(site)
    for page in site.pages:
        in_forms = forms(found, page)
        controls(found, page, in_forms)
        media_and_editors(found, page)
    addresses(found)
    calls(found)
    recorded(found)
    infinite_scroll(found)
    return found.rows()


def forms(found: Features, page: Page) -> set[int]:
    """Each form by its purpose, then the fields that stand outside forms; the ids() of the nodes read."""
    read: set[int] = set()
    for node in walk(page.rendered):
        if node.tag == 'form' or node.attrs.get('role') in ('search', 'form') and not node.within('form'):
            fields = [n for n in node.elements() if n.tag in ('input', 'textarea', 'select')
                      and n.attrs.get('type', '').lower() != 'hidden']
            read.update(map(id, node.elements()))
            read.add(id(node))
            if fields:
                purpose = form_purpose(page, node, fields)
                add_form(found, page, node, fields, *purpose)
    for node in walk(page.rendered):
        if id(node) in read or node.tag not in ('input', 'textarea') or node.attrs.get('type', '').lower() == 'hidden':
            continue
        words = field_words(node)
        if is_search(node):
            add_form(found, page, node, [node], 'search', explicit_search(node), 'a field named for search')
        elif node.attrs.get('type', '').lower() == 'email' and re.search(r'subscri|newsletter|notif', words):
            add_form(found, page, node, [node], 'subscribe by email', False, "the field's wording")
        elif node.tag == 'textarea' and re.search(r'message|comment|reply', words):
            add_form(found, page, node, [node], 'write a comment' if re.search('comment|reply', words) else 'send a message',
                     False, "the field's wording")
    return read


def add_form(found: Features, page: Page, node: dom.Node, fields: list[dom.Node], feature: str, observed: bool,
             why: str) -> None:
    kinds = Counter(n.attrs.get('type', '').lower() or 'text' if n.tag == 'input' else n.tag for n in fields)
    shown = ', '.join(f'{kind} ×{count}' if count > 1 else kind for kind, count in kinds.items())
    names = [name for name in (found.site.words(label_of(page, n)) for n in fields) if name]
    signal = f"{'form' if node.tag == 'form' else 'field'} with {shown}" + (f" ({', '.join(names[:4])})" if names else '')
    found.add(feature, feature, signal, [page.id], anchors=[page.anchor(node)],
              basis=OBSERVED if observed else INFERRED, why=why)


def form_purpose(page: Page, form: dom.Node, fields: list[dom.Node]) -> tuple[str, bool, str]:
    """(the feature, whether the markup states it, what an inference reads)"""
    types = [n.attrs.get('type', '').lower() for n in fields]
    buttons = [' '.join(dom.texts(n)) or n.attrs.get('value', '') for n in form.elements()
               if n.tag == 'button' or n.tag == 'input' and n.attrs.get('type', '').lower() in ('submit', 'button')]
    words = ' '.join([*map(field_words, fields), *buttons, *(form.attrs.get(k, '') for k in ('class', 'id', 'name', 'aria-label')),
                      urlsplit(form.attrs.get('action', '')).path]).lower()
    complete = ' '.join(n.attrs.get('autocomplete', '').lower() for n in fields)
    wording = "the form's wording and fields"
    if form.attrs.get('role') == 'search' or any(map(explicit_search, fields)):
        return 'search', True, ''
    if any(map(is_search, fields)):
        return 'search', False, wording
    if 'password' in types:
        if 'new-password' in complete or types.count('password') > 1 or re.search(r'sign ?up|register|create (?:an )?account', words):
            return 'create an account', 'new-password' in complete, wording
        return 'sign in', True, ''
    if re.search(r'\bcc-', complete):
        return 'pay at checkout', True, ''
    if 'email' in types and re.search(r'subscri|newsletter|notif', words):
        return 'subscribe by email', False, wording
    if any(n.tag == 'textarea' for n in fields):
        if re.search(r'comment|reply|review', words):
            return 'write a comment', False, wording
        return 'send a message', False, wording
    choices = all(n.tag == 'select' or kind in ('checkbox', 'radio', 'range') for n, kind in zip(fields, types))
    if choices or re.search(r'filter|\bsort\b|refine|facet', words):
        return 'filter the results', False, wording
    return 'submit a form', False, 'a form of no recognised purpose'


def field_words(node: dom.Node) -> str:
    return ' '.join(node.attrs.get(key, '') for key in ('placeholder', 'aria-label', 'name', 'id', 'title')).lower()


def explicit_search(node: dom.Node) -> bool:
    return node.attrs.get('type', '').lower() == 'search' or node.attrs.get('role') == 'searchbox'


def is_search(node: dom.Node) -> bool:
    named = node.attrs.get('name', '').lower() in SEARCH_NAMES
    return explicit_search(node) or named or bool(re.search(r'search', ' '.join(
        node.attrs.get(key, '') for key in ('placeholder', 'aria-label')), re.I))


def label_of(page: Page, node: dom.Node) -> str:
    """A field's public wording: its label element, aria-label or placeholder; never its value."""
    if node.attrs.get('aria-label'):
        return node.attrs['aria-label']
    identity = node.attrs.get('id')
    if identity:
        for other in page.rendered.elements():
            if other.tag == 'label' and other.attrs.get('for') == identity:
                return ' '.join(dom.texts(other))
    return node.attrs.get('placeholder', '')


def accessible_name(node: dom.Node) -> str:
    attrs = node.attrs
    if attrs.get('aria-label') or attrs.get('title'):
        return attrs.get('aria-label') or attrs['title']
    if node.tag == 'input':
        return attrs.get('value', '') if attrs.get('type', '').lower() in ('submit', 'button') else ''
    words = ' '.join(dom.texts(node))
    return words or next((n.attrs['alt'] for n in node.elements() if n.tag == 'img' and n.attrs.get('alt')), '')


def adds_to_cart(node: dom.Node) -> bool:
    """Markup that says so in any language: a form posting to a cart's add address, or a control named for it."""
    if node.tag == 'form':
        return bool(CART_ACTION.search(node.attrs.get('action', '')))
    return node.tag in ('button', 'input', 'a') and bool(CART_NAME.search(
        ' '.join(node.attrs.get(key, '') for key in ('id', 'class', 'name', 'data-testid', 'data-action'))))


def controls(found: Features, page: Page, in_forms: set[int]) -> None:
    site = found.site
    for node in walk(page.rendered):
        attrs, role = node.attrs, node.attrs.get('role', '')
        name = accessible_name(node)
        quoted = site.words(name)
        named = f' ({quoted})' if quoted else ''
        anchors = [page.anchor(node)]
        popup = attrs.get('aria-haspopup', '')
        if node.tag == 'dialog' or role in ('dialog', 'alertdialog') or popup == 'dialog':
            found.add(f'open a dialog{named}', 'dialog', role or popup or 'dialog element', [page.id], anchors=anchors)
        elif popup in ('true', 'menu'):
            found.add(f'open a menu{named}', 'menu', 'aria-haspopup', [page.id], anchors=anchors)
        elif popup == 'listbox' or role == 'combobox':
            found.add('choose from a drop-down list', 'menu', role or 'aria-haspopup=listbox', [page.id], anchors=anchors)
        shortcuts(found, page, node, name)
        if adds_to_cart(node):
            found.add('add to the cart', 'add to the cart', 'cart markup', [page.id], anchors=anchors, basis=INFERRED,
                      why="a form's action or a control's id, class or test id")
            continue
        button = node.tag in ('button', 'summary') or role == 'button' \
            or node.tag == 'input' and attrs.get('type', '').lower() in ('submit', 'button')
        if not button or popup or not name:
            continue
        feature = next((feature for feature, pattern in CONTROL_PHRASES if re.search(pattern, name.strip(), re.I)), None)
        signal = f'button “{quoted}”' if quoted else 'button'
        if feature:
            found.add(feature, feature, signal, [page.id], anchors=anchors, basis=INFERRED, why="a control's accessible name")
        elif id(node) not in in_forms and quoted:
            found.add('use other named controls', 'other', signal, [page.id], anchors=anchors, basis=OBSERVED)


def shortcuts(found: Features, page: Page, node: dom.Node, name: str) -> None:
    declared = node.attrs.get('aria-keyshortcuts') or node.attrs.get('accesskey')
    if declared and re.fullmatch(r'[\w+ ⌘⌥⇧^/?.\-]{1,30}', declared):
        found.add(f'use the keyboard shortcut {declared}', 'shortcut', 'aria-keyshortcuts or accesskey', [page.id],
                  anchors=[page.anchor(node)])
        return
    spoken = node.tag in ('button', 'a', 'kbd') or node.attrs.get('role') == 'button'
    written = SHORTCUT.search(name if node.tag != 'kbd' else ' '.join(dom.texts(node))) if spoken else None
    if written:
        key = '+'.join(written.groups()).replace('Cmd', 'Command').replace('⌘', 'Command').replace('Ctrl', 'Control')
        found.add(f'use the keyboard shortcut {key}', 'shortcut', 'written in a control or a kbd element', [page.id],
                  anchors=[page.anchor(node)], basis=INFERRED, why='the words on a control')


def media_and_editors(found: Features, page: Page) -> None:
    for node in walk(page.rendered):
        attrs, anchors = node.attrs, [page.anchor(node)]
        if node.tag in ('video', 'audio'):
            found.add(f'play {node.tag}', 'media', f'{node.tag} element', [page.id], anchors=anchors)
        elif node.tag == 'iframe' and EMBEDDED_VIDEO.search(attrs.get('src', '')):
            found.add('play embedded video', 'media', f"iframe from {urlsplit(attrs['src']).hostname}", [page.id], anchors=anchors)
        elif node.tag == 'canvas':
            found.add('see canvas graphics', 'canvas', 'canvas element', [page.id], anchors=anchors)
        classes = attrs.get('class', '')
        editor = next((feature for feature, pattern, marks in EDITORS
                       if pattern.search(classes) or any(mark in attrs for mark in marks)), None)
        if editor:
            found.add(editor, 'editor', 'editor library markup', [page.id], anchors=anchors)
        elif attrs.get('contenteditable', 'false') in ('', 'true', 'plaintext-only') and 'contenteditable' in attrs:
            found.add('edit text in place', 'editor', 'contenteditable region', [page.id], anchors=anchors)


def addresses(found: Features) -> None:
    items = [item for item in found.site.items('routing', 'address-kind') if not FILE.search(item['name'].partition('?')[0])]
    kinds_under = Counter(section(item['name']) for item in items)
    captured = {section(page.template) for page in found.site.pages}
    for item in items:
        kind = item['name']
        pages = [page.id for page in found.site.pages if page.template == kind]
        special = [feature for feature, pattern in ADDRESS_PHRASES if re.search(pattern, kind, re.I)]
        if special:
            for feature in special:
                found.add(feature, 'address', f'address {kind}', pages, [item['id']], basis=INFERRED, why='an address of the site')
            continue
        head = section(kind)
        own = head and (kinds_under[head] > 1 or head in captured)
        phrase = 'open the home page' if kind == '/' else f'browse the /{head} pages' if own else 'browse other pages'
        found.add(phrase, 'address', f'address {kind}', pages, [item['id']], basis=OBSERVED)


def section(kind: str) -> str:
    """The first path segment of a kind of address, '' when it varies."""
    head = kind.partition('?')[0].split('/')[1:2]
    return head[0] if head and '*' not in head[0] else ''


def embedded_hosts(site: Site) -> set[str]:
    """The sites framed into the pages: their calls are the embed's own, not something the product does."""
    return {registrable(urlsplit(node.attrs['src']).hostname or '') for page in site.pages for node in walk(page.rendered)
            if node.tag == 'iframe' and node.attrs.get('src', '').startswith('http') and not page.first_party(node.attrs['src'])}


def calls(found: Features) -> None:
    embeds = embedded_hosts(found.site)
    for item in found.site.items('api', 'endpoint'):
        method, _, address = item['name'].partition(' ')
        host = address.partition('/')[0]
        if host and registrable(host) in embeds:
            continue
        parts = [p for p in address.split('/')[1:] if p and not p.startswith('{') and p.lower() not in GENERIC_SEGMENTS]
        resource = parts[-1].rsplit('.', 1)[0] if parts else 'data'
        if resource.lower() in ('query', 'search'):
            phrase = 'search through the API'
        else:
            phrase = f"{VERBS.get(method, 'call')} {resource}"
        found.add(phrase, 'api', item['name'], found.site.pages_of(item), [item['id']], basis=INFERRED,
                  why='the method and path of a call')
    for kind, noun in (('graphql-operation', 'GraphQL'), ('trpc-procedure', 'tRPC')):
        for item in found.site.items('api', kind):
            found.add(f"run the {item['name']} {noun} {item['value'].split(',')[0]}", 'api', f"{noun} {item['name']}",
                      found.site.pages_of(item), [item['id']])


def recorded(found: Features) -> None:
    """What the evidence saw happen: journey steps, live channels, a service worker."""
    site = found.site
    for item in site.items('flows', 'step'):
        label = site.words(item['name'].split(' ', 1)[-1], 60) or item['name'].split(' ', 1)[0]
        found.add(label, 'journey', f"journey step: {item['value']}"[:120], evidence=[item['id']],
                  anchors=[f"journey step {item['name'].split(' ', 1)[0]}"])
    for kind, words in (('websocket', 'WebSocket'), ('event-stream', 'server-sent events')):
        for item in site.items('api', kind):
            found.add(f'get live updates over {words}', 'live', item['name'][:80], site.pages_of(item), [item['id']])
    for item in site.items('caching', 'service-worker'):
        if item.get('present'):
            found.add('keep using the site from a cache (service worker)', 'offline', f"scope {item['name']}",
                      site.pages_of(item), [item['id']])


def infinite_scroll(found: Features) -> None:
    site = found.site
    for page in site.pages:
        for node in walk(page.rendered):
            if node.attrs.get('role') == 'feed' or 'data-infinite-scroll' in node.attrs \
                    or re.search(r'infinite[-_]?scroll', node.attrs.get('class', ''), re.I):
                found.add('load more as you scroll', 'scroll', 'a feed or infinite-scroll marker', [page.id],
                          anchors=[page.anchor(node)])
    paged = [item for item in site.items('api', 'endpoint') if (item.get('flags') or {}).get('pagination')]
    observer = site.find_in_scripts(OBSERVER) if paged else None
    if observer:
        found.add('load more as you scroll', 'scroll', 'IntersectionObserver beside a paged call',
                  [p for item in paged for p in site.pages_of(item)], [item['id'] for item in paged], [observer],
                  basis=INFERRED, why='an IntersectionObserver in the code and a paged API call')


def markdown(site: Site, rows: list[dict]) -> list[str]:
    lines = ['What a user can do, drafted from the capture. A row is observed when markup or recorded behaviour '
             'states it, and inferred when it is read from wording, an address or a call.', '']
    if not rows:
        return lines + ['No feature was found in what the run captured.', '']
    return lines + table(('Id', 'Feature', 'Templates', 'Pages', 'Signals', 'Basis', 'Evidence and anchors'),
                         [(r['id'], r['feature'], listed(r['templates']), listed(r['pages'], 6), '; '.join(r['signals']),
                           basis_cell(r), where_cell(r)) for r in rows])
