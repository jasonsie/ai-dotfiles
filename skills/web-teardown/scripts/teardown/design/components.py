"""Components: the parts of each page template.

Regions (landmarks, custom elements, islands, app roots) come from the template's document anatomy,
with whether the server sent them and their hydration and event-replay attributes; lazy and deferred
components from its script roles; repeated sibling structures, such as a card shown 24 times, from
the rendered page; component names from the React tree. Each template gets a small Mermaid tree.
"""
from __future__ import annotations

from collections import Counter
import copy
import re

from .. import dom, layouts, regions
from ..files import read_json
from ..markdown import cell, table
from .rows import Cited, INFERRED, OBSERVED, basis_cell, where_cell
from .site import Page, Site, walk

ROWS, SHOWN, NODES = 100, 40, 30  # rows kept per template, shown in the Markdown, drawn in the tree
REPEATS, REPEATS_WITH_IMAGE, REPEATED = 5, 3, 8  # alike siblings that make a structure; structures kept per template
REACT_NAMES = 20
NOT_CARDS = {'option', 'br', 'span', 'path', 'g', 'meta', 'link', 'source', 'td', 'th', 'col', 'b', 'i', 'em', 'wbr',
             'a', 'p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'pre', 'code', 'strong', 'label', 'button'}  # text, not parts
SHARED_TEMPLATES, SHARED_PART = 4, 0.6  # from this many templates, a part on this share of them is listed once
GENERIC = {'Root', 'Anonymous', 'Fragment', 'Suspense', 'StrictMode', 'Profiler', 'Context', 'Provider', 'Consumer'}
WRAPPER = re.compile(r'(?:Forget|Memo|ForwardRef|Lazy)\((.*)\)')
ID_COUNTER = re.compile(r'(#[\w-]*?)-\d+$')  # ids a library numbers anew on each load
TREE_LINE = re.compile(r'\d+\s+\d+\s+(?:\d+|-)\s+(.+?)(?:\s+key=.*)?$')
SENT, CLIENT, GONE, UNKNOWN = 'sent by the server', 'client only', 'gone after scripts', 'unknown'


def build(site: Site) -> dict:
    drafted = []
    for grouped in site.grouped:
        template = grouped['template']
        for (kind, ids), first in zip(grouped['kinds'].items(), layouts.kind_firsts(grouped)):  # kinds of one layout differ below it
            page = site.by_id[first['page']]
            notes: list[str] = []
            found = region_rows(site, page, template, notes)
            found += repeated_rows(site, page, found)
            found += react_rows(site, page, notes)
            mark_deferred(site, page, found)
            if page.unseen:
                notes.append(f'{page.id}: what the server sent is unknown: {page.unseen}.')
                for item in found:
                    item['server'] = UNKNOWN
            for item in found[:ROWS]:
                item.update(item.pop('cited').data())
            drafted.append({'templates': [template], 'kinds': [kind], 'by_kind': len(grouped['kinds']) > 1,
                            'page': page.id, 'pages': list(ids),
                            'components': found[:ROWS], 'left_out': max(len(found) - ROWS, 0), 'notes': notes})
    site.kind_drafts = drafted  # each kind's own counts, before alike(); product reads them, the draft files hold the merged
    return {'templates': alike(copy.deepcopy(drafted))}


def alike(drafted: list[dict]) -> list[dict]:
    """Templates built from the same components, as one section."""
    merged: dict[tuple, dict] = {}
    for found in drafted:
        key = tuple((row['name'], row['kind'], row['server']) for row in found['components'])
        if key and key in merged:
            merged[key]['templates'] += [t for t in found['templates'] if t not in merged[key]['templates']]
            merged[key]['kinds'] += found['kinds']
            merged[key]['pages'] += found['pages']
        else:
            merged[key or (found['page'],)] = found
    return list(merged.values())


def row(name: str, kind: str, parent: str, count: int, server: str, markers: list[str], cited: Cited, **more) -> dict:
    return {'name': name, 'kind': kind, 'parent': parent, 'count': count, 'server': server, 'markers': markers,
            'cited': cited, **more}


def region_kind(name: str) -> str:
    tag = re.match(r'[\w-]*', name).group()
    if name.startswith('astro-island'):
        return 'island'
    if '-' in tag:
        return 'custom element'
    if tag in regions.LANDMARKS:
        return 'landmark'
    return 'app root' if name.partition('#')[2] in regions.APP_ROOTS else 'region'


def region_rows(site: Site, page: Page, template: str, notes: list[str]) -> list[dict]:
    document = read_json(site.run / 'anatomy' / page.id / 'document.json')
    if document is None:
        notes.append(f'Not read: no document anatomy for {page.id}, so no regions or custom elements.')
        return []
    cited = site.cite('rendering', 'anatomy', template) or site.cite('rendering', 'anatomy', page=page.id)
    client = site.cite('rendering', 'client-only', template)
    found: dict[str, dict] = {}

    def visit(region: dict, parent: str) -> None:
        name, count = ID_COUNTER.sub(r'\1-*', region['region']), region.get('count', 1)
        sent = CLIENT if region['server_chars'] is None else GONE if region['rendered_chars'] is None else SENT
        known = found.get(name)
        if known is None:
            known = found[name] = row(name, region_kind(name), parent, 0, sent, [], Cited(),
                                      server_chars=0, rendered_chars=0)
            known['cited'].cite([*cited, *(client if sent == CLIENT else [])],
                                [f'{page.id} anatomy/{page.id}/document.md'], OBSERVED)
        known['count'] += count
        known['server'] = SENT if SENT in (sent, known['server']) else sent
        known['server_chars'] += region['server_chars'] or 0
        known['rendered_chars'] += region['rendered_chars'] or 0
        for marker in region_markers(region.get('attributes', {})):
            if marker not in known['markers']:
                known['markers'].append(marker)
        for child in region.get('regions', []):
            visit(child, name)

    for region in document['body']['regions']:
        visit(region, 'body')
    return list(found.values())


def region_markers(attributes: dict) -> list[str]:
    hydration, events = attributes.get('hydration', {}), attributes.get('events', {})
    markers = []
    angular = [name for name in ('ngh', 'ng-server-context') if name in hydration]
    if angular:
        markers.append(f"Angular hydration ({', '.join(angular)})")
    markers += [f'hydration marker {name}' for name in hydration if name not in angular and not name.startswith('island ')]
    markers += [f'island {name.split(" ", 1)[1]}' for name in hydration if name.startswith('island ')]
    markers += [f'event replay ({name})' for name in events]
    return markers


def signature(node: dom.Node) -> tuple[str, str]:
    return node.tag, (node.attrs.get('class', '').split() or [''])[0]


def structure(node: dom.Node) -> tuple:
    return (*signature(node), tuple(sorted({c.tag for c in node.children if isinstance(c, dom.Node)})))


def repeated(root: dom.Node) -> list[tuple[list[dom.Node], bool]]:
    """The tree's repeated sibling structures, each as its members and whether they hold an image."""
    groups, inside = [], set()
    for parent in [root, *walk(root)]:
        if id(parent) in inside:
            continue
        alike_children: dict[tuple, list[dom.Node]] = {}
        for child in parent.children:
            if isinstance(child, dom.Node) and child.tag not in NOT_CARDS and '-' not in child.tag:
                alike_children.setdefault(structure(child), []).append(child)
        for members in alike_children.values():
            image = any(n.tag in ('img', 'picture', 'video') for n in members[0].elements())
            content = image or sum(1 for _ in members[0].elements()) >= 2
            if content and len(members) >= (REPEATS_WITH_IMAGE if image else REPEATS):
                groups.append((members, image))
                for member in members:
                    inside.update(map(id, member.elements()))
                    inside.add(id(member))
    return together(groups)


def repeated_rows(site: Site, page: Page, found_regions: list[dict]) -> list[dict]:
    """Alike siblings with some content, outermost first; a structure inside another is part of it."""
    server_counts = Counter(signature(node) for node in walk(page.server))
    groups = repeated(page.rendered)
    known = {r['name'] for r in found_regions}
    out = []
    for members, image in groups[:REPEATED]:
        first = members[0]
        tag, first_class = signature(first)
        name = f'{tag}.{regions.public_words(first_class[:40])}' if first_class else tag
        parent = enclosing(first, known)
        links = any(n.tag == 'a' for n in (first, *first.elements()))
        markers = [m for m, on in (('holds an image', image), ('holds a link', links)) if on]
        sent = server_counts[signature(first)]
        cited = Cited()
        landmark = next((r for r in found_regions if r['name'] == tag and r['count'] == len(members)), None)
        if landmark:  # the same elements, read as a region too: one row for both
            found_regions.remove(landmark)
            cited, markers = landmark['cited'], markers + landmark['markers']
        cited.cite(anchors=[page.anchor(first)], basis=INFERRED, why=f'{len(members)} siblings alike in tag, class and children')
        cited.basis = INFERRED
        out.append(row(name, 'repeated structure', parent, len(members), SENT if sent else CLIENT, markers, cited,
                       server_count=sent))
    return out


def together(groups: list[tuple[list[dom.Node], bool]]) -> list[tuple[list[dom.Node], bool]]:
    """Structures of one tag and class are one component, wherever they stand; those with images, then
    the most repeated, first."""
    merged: dict[tuple, tuple[list[dom.Node], bool]] = {}
    for members, image in groups:
        known, held = merged.get(signature(members[0]), ([], False))
        merged[signature(members[0])] = known + members, held or image
    return sorted(merged.values(), key=lambda group: (not group[1], -len(group[0])))


def enclosing(node: dom.Node, known: set[str]) -> str:
    """The nearest region above a node that the template lists."""
    above = node.parent
    while above is not None:
        if regions.is_region(above) and regions.label(above) in known:
            return regions.label(above)
        above = above.parent
    return 'body'


def react_rows(site: Site, page: Page, notes: list[str]) -> list[dict]:
    if not page.react_tree:
        return []
    counts: Counter = Counter()
    first: dict[str, int] = {}
    total = 0
    for number, line in enumerate(page.react_tree.splitlines(), 1):
        found = TREE_LINE.match(line.strip())
        if not found or line.startswith('#'):
            continue
        name = found.group(1).strip()
        while WRAPPER.fullmatch(name):
            name = WRAPPER.fullmatch(name).group(1)
        total += 1
        if re.fullmatch(r'[A-Z][A-Za-z0-9]{2,60}', name) and re.search(r'[a-z]', name) and name not in GENERIC:
            counts[name] += 1
            first.setdefault(name, number)
    if total and not counts:
        notes.append(f"{page.id}'s React tree names no component: the names are minified.")
    framework = site.cite('stack-and-hosting', 'framework', 'React') or site.cite('stack-and-hosting', 'library', 'React DOM')
    out = []
    for name, count in sorted(counts.items(), key=lambda pair: (-pair[1], first[pair[0]]))[:REACT_NAMES]:
        cited = Cited()
        cited.cite(framework, [f'{page.id} react-tree.txt:{first[name]}'], OBSERVED)
        out.append(row(name, 'React component', '', count, UNKNOWN, [], cited))
    return out


def mark_deferred(site: Site, page: Page, found: list[dict]) -> None:
    """Components the code loads late: those defined in a chunk that a deferred block or a lazy route loads."""
    roles = read_json(site.run / 'anatomy' / page.id / 'scripts.json')
    if roles is None:
        return
    defined = {script['url']: script.get('components', []) for script in roles['scripts'] if script.get('url')}
    loads: dict[str, list[tuple[str, str]]] = {}  # chunk address: (how it is loaded, where the code says so)
    for script in roles['scripts']:
        for item in script.get('deferred', []):
            triggers = ', '.join(item['triggers'])
            how = f"deferred: {item['how']}" + (f' ({triggers})' if triggers else '')
            for chunk in item['loads']:
                loads.setdefault(chunk, []).append((how, f"{page.id} {script['name']}:{item['line']}"))
        for route in script.get('routes', []):
            if route.get('chunk'):
                loads.setdefault(route['chunk'], []).append(('loaded with its route', f"{page.id} {script['name']}:{route['line']}"))
    known = {r['name']: r for r in found}
    for chunk, uses in loads.items():
        for name in defined.get(chunk, []):
            for how, anchor in uses:
                target = known.get(name)
                if target and how not in target['markers']:
                    target['markers'].append(how)
                    target['cited'].cite(anchors=[anchor], basis=OBSERVED)
    late = [(name, how, anchor) for chunk, uses in loads.items() for name in defined.get(chunk, [])
            for how, anchor in uses if name not in known and '-' in name and not name.startswith('ng-')]
    for name, how, anchor in late[:REPEATED]:  # defined in a late chunk, not on screen in this load
        if any(r['name'] == name for r in found):
            continue
        cited = Cited()
        cited.cite(anchors=[anchor], basis=INFERRED, why='a component defined in a chunk the code loads late')
        found.append(row(name, 'custom element', '', 0, UNKNOWN, [how], cited))


def tree(found: list[dict]) -> list[str]:
    """The regions and repeated structures as a graph, the weightiest first, parents before children."""
    drawable = [r for r in found if r['parent']]
    children: dict[str, list[dict]] = {}
    for item in drawable:
        children.setdefault(item['parent'], []).append(item)
    weight = lambda item: (item['kind'] == 'repeated structure', item.get('rendered_chars', 0) + item.get('server_chars', 0))  # noqa: E731
    queue = [(item, 'body') for item in children.get('body', [])]
    lines, drawn, client = ['```mermaid', 'flowchart TD', '  body["body"]'], {'body'}, []
    count = 0
    while queue and count < NODES - 1:
        queue.sort(key=lambda pair: weight(pair[0]), reverse=True)
        item, above = queue.pop(0)
        if item['name'] in drawn:
            continue
        drawn.add(item['name'])
        count += 1
        node = f'c{count}'
        times = f" ×{item['count']}" if item['count'] > 1 else ''
        lines.append(f'  {above} --> {node}["{escape(item["name"] + times)}"]')
        if item['server'] == CLIENT:
            client.append(node)
        queue += [(child, node) for child in children.get(item['name'], [])]
    if client:
        lines += ['  classDef clientOnly stroke-dasharray: 5 5', f"  class {','.join(client)} clientOnly"]
    return lines + ['```', ''] if count else []


def escape(label: str) -> str:
    return label.replace('"', '#quot;').replace('<', '#lt;').replace('>', '#gt;')


HEAD = ('Component', 'Kind', 'In', 'Count', 'Server', 'Markers', 'Basis', 'Evidence and anchors')


def values(r: dict) -> tuple:
    return (r['name'], r['kind'], r['parent'], r['count'], r['server'], '; '.join(r['markers']), basis_cell(r), where_cell(r))


def template_count(sections: list[dict]) -> int:
    """The templates the sections stand for: a template with several kinds has a section per kind."""
    return len({name for found in sections for name in found['templates']})


def label(found: dict) -> str:
    """The templates of a section; a template's kinds are told apart by naming the kind."""
    names = ', '.join(f'`{cell(name)}`' for name in found['templates'])
    if not found.get('by_kind'):
        return names
    return f"{names} {'kinds' if len(found['kinds']) > 1 else 'kind'} {', '.join(f'`{cell(kind)}`' for kind in found['kinds'])}"


def shared(sections: list[dict]) -> dict[tuple, tuple[dict, int]]:
    """The components most templates are built from, each as it reads on the first of them."""
    total = template_count(sections)
    if total < SHARED_TEMPLATES:
        return {}
    seen: dict[tuple, tuple[dict, set]] = {}
    for found in sections:
        for key, r in {(r['name'], r['kind'], r['server']): r for r in found['components']}.items():
            first, names = seen.get(key, (r, set()))
            seen[key] = first, names | set(found['templates'])
    return {key: (first, len(names)) for key, (first, names) in seen.items() if len(names) >= SHARED_PART * total}


def markdown(site: Site, data: dict) -> list[str]:
    lines = ["The parts of each page template. Server says whether the server's HTML already held the part; "
             'a dashed node in a tree exists only after scripts run.', '']
    common = shared(data['templates'])
    if common:
        lines += ['## On most templates', '', 'Each as it reads on the first template that has it; the templates below '
                  'list only their own parts.', '']
        total = template_count(data['templates'])
        lines += table(('Templates', *HEAD), [(f'{count} of {total}', *values(r)) for r, count in list(common.values())[:SHOWN]])
    drawn: dict[str, str] = {}
    for found in data['templates']:
        names = label(found)
        lines += [f"## Template {names}", '', f"Read on {found['page']}; pages of these templates: {', '.join(found['pages'])}.", '']
        lines += [note for note in found['notes']] + ([''] if found['notes'] else [])
        rows = found['components']
        if not rows:
            lines += ['No component was found.', '']
            continue
        graph = tree(rows)
        same = drawn.setdefault('\n'.join(graph), names)
        lines += graph if same == names or not graph else [f'The same tree as template {same}.', '']
        own = [r for r in rows if (r['name'], r['kind'], r['server']) not in common]
        if own:
            lines += table(HEAD, [values(r) for r in own[:SHOWN]])
        left = max(len(own) - SHOWN, 0) + found['left_out']
        if left:
            lines += [f'{left} more components are in the JSON.', '']
    return lines
