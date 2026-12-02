"""What the scripts added: the regions that exist, or gained text, only in the rendered page.

Text counts as new when the server's HTML holds it nowhere, so a streamed segment that scripts only
moved into place is told apart. A sample of the new on-screen text is quoted, with addresses,
emails, keys and long numbers removed; a run that signed in quotes none, since the page may show
the account's data.
"""
from __future__ import annotations

from .dom import Node, texts
from .regions import Region, chars, public_words, subregions

SAMPLE = 160
GREW = 20  # new characters a region the server already sent must gain to be listed


def additions(server_body: Node, rendered_body: Node, tree: list[Region], quote: bool) -> list[dict]:
    sent = ' '.join(texts(server_body))
    found = []

    def new_text(nodes: list[Node], skip_regions: bool) -> str:
        pieces = []
        for node in nodes:
            skip = {id(child) for child in subregions(node)} if skip_regions else frozenset()
            pieces += [piece for piece in texts(node, skip) if piece not in sent]
        return ' '.join(pieces)

    def record(path: str, change: str, region_server: int | None, region_rendered: int, added: str):
        alike = next((one for one in found if (one['region'], one['change']) == (path, change)), None)
        if alike is not None:
            alike['count'] = alike.get('count', 1) + 1
            alike['rendered_chars'] += region_rendered
            alike['added_chars'] += len(added)
            return
        sample = public_words(added)
        sample = sample if len(sample) <= SAMPLE else sample[:SAMPLE] + '…'
        found.append({'region': path, 'change': change, 'server_chars': region_server, 'rendered_chars': region_rendered,
                      'added_chars': len(added), 'sample': (sample or None) if quote else None})

    def visit(region: Region, above: str):
        path = f'{above} > {region.name}' if above else region.name
        if not region.rendereds:
            return
        if not region.servers:
            added = new_text(region.rendereds, skip_regions=False)
            moved = not added and region.rendered_chars >= GREW  # a few letters are found anywhere
            record(path, 'moved: its text was already in the server HTML' if moved else 'client only',
                   None, region.rendered_chars, added)
            return
        added = new_text(region.rendereds, skip_regions=True)
        if len(added) >= GREW:
            record(path, 'grew', region.server_chars, region.rendered_chars, added)
        for child in region.children:
            visit(child, path)

    outside = new_text([rendered_body], skip_regions=True)
    if len(outside) >= GREW:
        record('body', 'grew', chars(server_body), chars(rendered_body), outside)
    for region in tree:
        visit(region, '')
    return found
