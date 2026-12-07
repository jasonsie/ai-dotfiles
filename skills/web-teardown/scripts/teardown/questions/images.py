"""Images: per page, how the body's <img> elements ask for their files, what each image response was,
and which element painted largest.

The attributes are read from the rendered page and counted; no address, text or unknown value of
theirs is quoted. The responses are listed in anatomy/<page>/images.md. The largest contentful paint
comes from the page recorder, so it is the first load's.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import re

from .. import anatomy, dom, hars, redact, regions, runs
from ..files import read_json
from ..markdown import table

QUESTION = 'rendering'
KNOWN = {'loading': ('lazy', 'eager'), 'decoding': ('async', 'sync', 'auto'), 'fetchpriority': ('high', 'low', 'auto')}
MIME = re.compile(r'[a-z]+/[a-z0-9.+-]{1,40}')
DESCRIPTOR = re.compile(r'\s\d+(?:\.\d+)?([wx])\s*(?:,|$)')
COLOUR = re.compile(r'(?:^|;)\s*background(?:-color)?\s*:\s*(?:#|rgb|hsl|oklch|oklab|lab|lch|var\()', re.I)


def analyze_run(run: Path, evidence) -> None:
    report = Path(runs.notes(run)['report_dir'])
    for page in read_json(run / 'capture/pages.json') or []:
        folder = run / 'capture' / page['page']
        rendered = folder / 'rendered.html'
        images = body_images(dom.parse(rendered.read_text(errors='replace'))) if rendered.is_file() else []
        answers = responses(hars.page_entries(folder) or [])
        file_page(evidence, page['page'], images, answers)
        if answers:
            anatomy.write(run, report, page['page'], 'images', {'responses': answers}, markdown(answers))
        painted = (read_json(folder / 'page-log.json') or {}).get('lcp')
        if painted:
            file_paint(evidence, page['page'], painted)


def body_images(document: dom.Node) -> list[dom.Node]:
    return [node for node in document.elements()
            if node.tag == 'img' and node.within('body') and not node.within('noscript') and not node.within('template')]


def file_page(evidence, page: str, images: list[dom.Node], answers: list[dict]) -> None:
    add = lambda kind, name, **item: evidence.add(QUESTION, kind=kind, page=page, name=name, present=True, **item)  # noqa: E731
    if images:
        add('images', 'body-images', flags=attributes(images), source={'load': 'first', 'file': 'rendered.html'},
            value=f'{len(images)} <img> in the rendered body (those in noscript or template left out)')
    if answers:
        types = Counter(answer['type'] for answer in answers)
        listed = ', '.join(f'{name} {count}' for name, count in sorted(types.items(), key=lambda t: (-t[1], t[0])))
        add('image-types', 'image-responses', value=f"{len(answers)} image responses: {listed}",
            source={'load': 'first', 'file': f'anatomy/{page}/images.md'})


def attributes(images: list[dom.Node]) -> dict:
    found = {}
    for name, known in KNOWN.items():
        values = Counter(value if value in known else 'other' if value else 'unset'
                         for value in (node.attrs.get(name, '').strip().lower() for node in images))
        found[name] = [f'{value} {count}' for value, count in sorted(values.items())]
    sets = [node.attrs['srcset'] for node in images if node.attrs.get('srcset')]
    described = [set(DESCRIPTOR.findall(' ' + value)) for value in sets]
    sized = [('width' in node.attrs) + ('height' in node.attrs) for node in images]
    return {**found, 'srcset': len(sets), 'srcset widths': sum('w' in d for d in described),
            'srcset densities': sum('x' in d for d in described), 'sizes': sum('sizes' in n.attrs for n in images),
            'width and height': sized.count(2), 'width or height only': sized.count(1),
            'inline placeholder colour': sum(coloured(node) for node in images),
            'in picture': sum(node.parent.tag == 'picture' for node in images)}


def coloured(node: dom.Node) -> bool:
    """A background colour set inline on the image or the box right around it: what shows before it loads."""
    around = node.parent.parent if node.parent.tag == 'picture' else node.parent
    return any(COLOUR.search(element.attrs.get('style', '')) for element in (node, around) if element is not None)


def responses(entries: list[dict]) -> list[dict]:
    found = []
    for entry in entries:
        content = entry['response'].get('content', {})
        mime = (content.get('mimeType') or '').split(';')[0].strip().lower()
        if entry.get('_resourceType') != 'Image' and not mime.startswith('image/'):
            continue
        found.append({'url': address(entry['request']['url']), 'type': mime if MIME.fullmatch(mime) else 'unnamed',
                      'status': entry['response'].get('status'), 'bytes': content.get('size')})
    return found


def address(url: str) -> str:
    return 'data: URL' if url.startswith('data:') else redact.url(url)


def markdown(answers: list[dict]) -> str:
    rows = [(a['url'], a['type'], a['status'], a['bytes']) for a in answers]
    return '\n'.join(['# Image responses of the first load', '', *table(('Address', 'Content type', 'Status', 'Bytes'), rows)])


def file_paint(evidence, page: str, painted: dict) -> None:
    tag = str(painted.get('tag') or '')
    name = tag if re.fullmatch(r'[a-z][a-z0-9-]{0,40}', tag) else 'an element since removed'
    identity, first_class = (regions.public_words(str(painted.get(key) or '')[:40]) for key in ('id', 'class'))
    name += f'#{identity}' if identity else f'.{first_class}' if first_class else ''
    flags = {'address': address(str(painted['url']))} if painted.get('url') else {}
    for key in ('loading', 'fetchpriority'):
        if painted.get(key) in KNOWN[key]:
            flags[key] = painted[key]
    flags['area'] = int(painted.get('size') or 0)
    evidence.add(QUESTION, kind='lcp-element', page=page, name='largest-contentful-paint', present=True,
                 value=f"{name}, painted at {int(painted.get('at') or 0)} ms on the first load", flags=flags,
                 source={'load': 'first', 'file': 'page-log.json'})
