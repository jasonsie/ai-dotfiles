"""The document's loading elements in order: hints, styles and how they load, scripts and how they
run, and one line for what each inline script is there to do.

An inline script's purpose is read from its patterns and names only (storage keys, globals, event
names): its text never leaves the private folder.
"""
from __future__ import annotations

import re
from urllib.parse import urljoin

from . import redact
from .dom import Node
from .regions import public_words

HINTS = ('preconnect', 'dns-prefetch', 'preload', 'modulepreload', 'prefetch')
LINKS = HINTS + ('stylesheet', 'manifest', 'canonical', 'alternate')
DATA_TYPES = re.compile(r'json|importmap|speculationrules', re.I)
FRAMEWORK_STYLES = {'ng-app-id': 'Angular component styles rendered on the server',
                    'data-emotion': 'Emotion styles rendered on the server',
                    'data-styled': 'styled-components styles rendered on the server',
                    'data-n-href': 'Next.js stylesheet inlined', 'data-astro-cid': 'Astro component styles'}
NAME = r'[\w.:-]{1,40}'
STORAGE_MEMBERS = ('getItem', 'setItem', 'removeItem', 'clear', 'key', 'length')


def loading_elements(document: Node, base: str) -> list[dict]:
    found = []
    for node in document.elements():
        item = element(node, base)
        if item is not None:
            found.append({'order': len(found) + 1, 'where': 'head' if node.within('head') else 'body',
                          'line': node.line, **item})
    return found


def address(base: str, reference: str) -> str:
    if reference.startswith('data:'):
        return 'data:…'
    return redact.url(urljoin(base, reference))


def element(node: Node, base: str) -> dict | None:
    attrs = node.attrs
    if node.tag == 'meta' and node.within('head'):
        name = next((attrs[key] for key in ('name', 'property', 'http-equiv') if key in attrs),
                    'charset' if 'charset' in attrs else 'unnamed')
        return {'element': 'meta', 'name': public_words(name)}
    if node.tag == 'title' and node.within('head'):
        return {'element': 'title'}
    if node.tag == 'base' and 'href' in attrs:
        return {'element': 'base', 'url': address(base, attrs['href'])}
    if node.tag == 'link':
        return link(node, base)
    if node.tag == 'style' and not node.within('svg'):
        marks = [meaning for mark, meaning in FRAMEWORK_STYLES.items() if mark in attrs]
        found = {'element': 'inline style', 'bytes': len(node.raw().encode()),
                 'loading': 'noscript fallback' if node.within('noscript') else 'render-blocking'}
        return {**found, 'purpose': marks[0]} if marks else found
    if node.tag == 'script':
        return script(node, base)
    return None


def link(node: Node, base: str) -> dict | None:
    attrs = node.attrs
    rels = attrs.get('rel', '').lower().split()
    rel = next((rel for rel in LINKS if rel in rels), None)
    if rel is None or 'href' not in attrs:
        return None
    found = {'element': rel, 'url': address(base, attrs['href'])}
    if rel == 'stylesheet':
        found['loading'] = style_loading(node)
    if attrs.get('as'):
        found['as'] = public_words(attrs['as'])
    if 'crossorigin' in attrs:
        found['crossorigin'] = True
    return found


def style_loading(node: Node) -> str:
    attrs = node.attrs
    if node.within('noscript'):
        return 'noscript fallback'
    media = attrs.get('media', '').strip().lower()
    swapped_by = 'Beasties' if 'data-beasties-media' in attrs else 'onload' if 'onload' in attrs else None
    if media == 'print' and swapped_by:
        return f'media-swapped: print, then all ({swapped_by})'
    if media and media not in ('all', 'screen'):
        return f'only for media {media}'
    if 'disabled' in attrs:
        return 'disabled'
    return 'render-blocking'


def script(node: Node, base: str) -> dict:
    attrs = node.attrs
    kind = attrs.get('type', '').strip().lower()
    if 'src' in attrs:
        modes = [word for word, on in (('module', kind == 'module'), ('async', 'async' in attrs),
                                       ('defer', 'defer' in attrs), ('nomodule', 'nomodule' in attrs)) if on]
        return {'element': 'script', 'url': address(base, attrs['src']),
                'loading': ' '.join(modes) or 'classic, parser-blocking'}
    text = node.raw()
    found = {'element': 'inline data' if DATA_TYPES.search(kind) else 'inline script', 'bytes': len(text.encode())}
    if attrs.get('id'):
        found['id'] = public_words(attrs['id'])
    if kind and kind != 'text/javascript':
        found['type'] = public_words(kind)
    if found['element'] == 'inline script':
        found['loading'] = 'module (deferred)' if kind == 'module' else 'runs where it stands'
        found['purpose'] = purpose(text, attrs.get('id', ''), node.within('head') and kind != 'module')
    return found


def purpose(text: str, element_id: str, before_paint: bool) -> str:
    """What an inline script is there to do, in one line, from what it names."""
    found = []
    if element_id == 'ng-event-dispatch-contract' or re.search(r'__jsaction_bootstrap\s*=', text):
        found.append("defines Angular's event replay contract (jsaction), which can record events before the app runs")
    call = re.search(r'__jsaction_bootstrap\(', text)
    if call:
        events = re.search(r'\[((?:\s*["\']\w+["\']\s*,?)+)\]', text[call.end():])
        names = ', '.join(re.findall(r'\w+', events.group(1))) if events else 'user'
        found.append(f'starts recording early {names} events, to replay them after hydration')
    if 'data-beasties-media' in text:
        found.append('switches the deferred stylesheet back to all media (Beasties)')
    if 'localStorage' in text and re.search(r'classList|className|setAttribute|dataset', text) \
            and re.search(r'theme|dark', text, re.I):
        keys = ', '.join(storage_keys(text)) or '(a computed key)'
        found.append(f"reads localStorage {keys} and sets a theme class on <html>{' before paint' if before_paint else ''}")
    for pattern, meaning in (
            (r'self\.__next_f', 'Next.js: pushes a chunk of the React Server Component payload'),
            (r'\$R[CSRX]\b', 'React streaming: moves a finished Suspense segment into its placeholder'),
            (r'__sveltekit_', "SvelteKit: starts the client app with the server's data"),
            (r'__NUXT__', "Nuxt: sets the app's server state, window.__NUXT__"),
            (r'customElements\.define\(\s*["\']astro-island', 'Astro: defines <astro-island>, which hydrates each island'),
            (r'self\.Astro\b', 'Astro: defines a client directive that decides when an island hydrates'),
            (r'dataLayer|gtag\(|googletagmanager', 'sets up Google tag analytics'),
            (r'serviceWorker\s*\.\s*register\(', 'registers a service worker')):
        if re.search(pattern, text):
            found.append(meaning)
    if not found:
        imports = re.findall(r'\bimport\(\s*["\'`]([^"\'`]{1,120})["\'`]', text)
        globals_set = sorted(set(re.findall(r'\b(?:window|self|globalThis)\.([A-Za-z_$][\w$]{1,40})\s*=(?!=)', text)))
        if imports:
            found.append('imports modules: ' + ', '.join(address('https://x/', i).removeprefix('https://x') for i in imports[:5]))
        if globals_set:
            found.append('sets window globals: ' + ', '.join(globals_set[:8]))
    return '; '.join(found[:3]) or 'purpose not recognised from its names'


def storage_keys(text: str) -> list[str]:
    return list(dict.fromkeys(key for _, key, _ in storage_reads(text)))[:5]


def storage_reads(text: str) -> list[tuple[str, str, int]]:
    """(storage, key, offset) of each key a script reads, through a constant where it names one."""
    found = []
    for read in re.finditer(r'(localStorage|sessionStorage)\.getItem\(\s*([^),]{1,80})\)', text):
        area, argument = read.groups()
        literal = re.fullmatch(rf'["\'`]({NAME})["\'`]', argument.strip())
        if not literal and re.fullmatch(r'[A-Za-z_$][\w$]*', argument.strip()):
            literal = re.search(rf'\b{re.escape(argument.strip())}\s*=\s*["\'`]({NAME})["\'`]', text)
        if literal:
            found.append((area, literal.group(1), read.start()))
    # a property read, not a call and not a write
    for read in re.finditer(r'(localStorage|sessionStorage)\.([A-Za-z_$][\w$]{0,40})(?![\w$])(?!\s*(?:\(|=(?!=)))', text):
        if read.group(2) not in STORAGE_MEMBERS:
            found.append((read.group(1), read.group(2), read.start()))
    return found
