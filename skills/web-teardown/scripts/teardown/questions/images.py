"""Images, under rendering: how each page's body images are asked for, what the servers answered with,
and which element painted largest.

Attributes are read from the rendered page and counted, so no address, alt text or colour is kept. A
placeholder colour is an inline background on the image, or on a wrapper that holds only it.
"""
from __future__ import annotations

from collections import Counter
import re

from .. import dom, hars, redact, regions

QUESTION = 'rendering'
COUNTED_BY_VALUE = {'loading': ('lazy', 'eager'), 'decoding': ('async', 'sync', 'auto'),
                    'fetchpriority': ('high', 'low', 'auto')}
NO_COLOUR = r'(?!(?:none|transparent|inherit|initial|unset|revert)\b)'
BACKGROUND = re.compile(rf'(?:^|;)\s*background(?:-color)?\s*:\s*{NO_COLOUR}(?:#|rgb|hsl|oklch|[a-z]+\s*(?:;|$))', re.I)


def analyze(page: dict, capture: dict, evidence) -> None:
    add = lambda kind, name, value, file, **flags: evidence.add(  # noqa: E731
        QUESTION, kind=kind, page=page['page'], name=name, present=True, value=value, flags=flags,
        source={'load': 'first', 'file': file})
    images = body_images(dom.parse(capture.get('rendered') or ''))
    if images:
        add('images', 'body-images', f"{len(images)} image{'s' if len(images) != 1 else ''} in the body of the "
            'rendered page', 'rendered.html', **attribute_counts(images))
    types = {}
    for entry in hars.entries(capture.get('har')):
        mime = (entry['response'].get('content', {}).get('mimeType') or '').split(';')[0].strip().lower()
        if entry.get('_resourceType') == 'Image' or mime.startswith('image/'):
            types[entry['request']['url']] = redact.text(mime) or 'no content type'
    if types:
        listed = ', '.join(f'{mime} {count}' for mime, count in Counter(types.values()).most_common())
        add('image-types', 'content-types', f"{len(types)} image response{'s' if len(types) != 1 else ''}: {listed}",
            'first.har')
    paint = (capture.get('page_log') or {}).get('lcp') or {}
    if paint.get('tag'):
        largest(paint, types, add)


def body_images(document: dom.Node) -> list[dom.Node]:
    return [node for node in document.elements() if node.tag == 'img' and node.within('body')]


def attribute_counts(images: list[dom.Node]) -> dict:
    found: dict = {}
    for name, known in COUNTED_BY_VALUE.items():
        values = Counter(node.attrs.get(name, '').lower() or 'unset' for node in images)
        found[name] = [f"{value if value in (*known, 'unset') else 'other'} {count}"
                       for value, count in sorted(values.items())]
    found['srcset'] = sum('srcset' in node.attrs for node in images)
    found['sizes'] = sum('sizes' in node.attrs for node in images)
    found['width and height'] = sum('width' in node.attrs and 'height' in node.attrs for node in images)
    found['placeholder colour'] = sum(map(placeholder, images))
    return found


def placeholder(image: dom.Node) -> bool:
    wrapper = image.parent
    alone = wrapper is not None and sum(isinstance(child, dom.Node) for child in wrapper.children) == 1
    return any(BACKGROUND.search(node.attrs.get('style', '')) for node in [image] + [wrapper] * alone)


def largest(paint: dict, types: dict, add) -> None:
    identity = str(paint.get('id') or '')
    name = regions.public_words(f"{paint['tag']}#{identity[:40]}" if identity else str(paint['tag']))
    address = str(paint.get('url') or '')
    shown = f" ({'data:…' if address.startswith('data:') else redact.url(address)})" if address else ''
    flags = {'class': regions.public_words(str(paint.get('class') or '')[:60]) or None,
             'content type': types.get(address), 'loading': paint.get('loading') or None,
             'fetchpriority': paint.get('fetchpriority') or None}
    add('lcp-element', name, f"{name}{shown}, painted at {paint.get('at')} ms", 'page-log.json',
        **{key: value for key, value in flags.items() if value})
