"""Entities: the data the site moves, with their fields and types, where each is held and how they relate.

They come from API response bodies, GraphQL answers and a schema the extra checks read, tRPC
results, the state embedded in the HTML, JSON values in browser storage and JSON-LD blocks. Only
keys and types leave the private folder. Nesting is a relationship observed; a field named `…Id`
is one inferred.
"""
from __future__ import annotations

import json
import re
from urllib.parse import urlsplit

from .. import redact, regions
from ..files import read_json
from ..markdown import table
from ..questions import api, data_flow
from ..questions.stack import site as registrable
from .features import embedded_hosts
from .rows import Cited, INFERRED, OBSERVED, basis_cell, listed, where_cell
from .site import Page, Site, short_address

ENTITIES, FIELDS, SHOWN_FIELDS, DRAWN, DRAWN_FIELDS, SAMPLED = 40, 30, 12, 15, 10, 5
ID_KEYS = {'id', '_id', 'uuid', 'objectid', 'guid'}
META = re.compile(r'(?:page|pages|nb\w*|total\w*|count|next\w*|prev\w*|cursor|has_?\w*|offset|limit|per_?page|page_?size|hits_?per\w*'
                  r'|query|params|meta|links|status|success|ok|errors?|message|processing\w*|exhaustive\w*|server_?time\w*|took'
                  r'|request_?id|version|index|rendering\w*|extensions)', re.I)
RESULTS = {'hits', 'results', 'items', 'data', 'entries', 'records', 'nodes', 'edges', 'rows'}  # what an answer wraps
REFERENCE = re.compile(r'(?P<name>.*?[a-z0-9])(?:Ids?|IDs?|_ids?)')
ANALYTICS_KEYS = re.compile(r'^(?:_ga|_gid|_gcl|amplitude|mp_|_hj|ajs_|_pk|optimizely)', re.I)
PLAIN = re.compile(r'string|number|boolean|null|object|array')
SINGULARS = {'statuses': 'status', 'news': 'news', 'series': 'series', 'status': 'status', 'analytics': 'analytics',
             'settings': 'settings', 'details': 'details', 'props': 'props', 'pageprops': 'pageProps', 'address': 'address'}
SCHEMA_ROOT = 'GraphQL schema'


def singular(word: str) -> str:
    known = SINGULARS.get(word.lower())
    if known:
        return known
    if word.lower().endswith('ies') and len(word) > 4:
        return word[:-3] + 'y'
    if re.search(r'(?:sses|xes|ches|shes)$', word, re.I):
        return word[:-2]
    return word[:-1] if word.lower().endswith('s') and not word.lower().endswith('ss') else word


def pascal(word: str) -> str:
    parts = re.findall(r'[A-Za-z0-9]+', regions.public_words(word) if word else '')
    name = ''.join(part[0].upper() + part[1:] for part in parts).lstrip('0123456789')
    return name[:40] or 'Record'


class Where:
    """Where an entity was read, for its row: the kind of source, where it is held and the citations."""

    def __init__(self, source: str, held: str, evidence=(), anchors=()):
        self.source, self.held, self.evidence, self.anchors = source, held, list(evidence), list(anchors)


class Entities:
    def __init__(self):
        self.found: dict[str, dict] = {}

    def entity(self, name: str, where: Where, stated: bool, named_from: str) -> dict:
        found = self.found.get(name)
        if found is None:
            found = self.found[name] = {'fields': {}, 'relations': {}, 'sources': [], 'held': [], 'cited': Cited()}
        for key, value in (('sources', where.source), ('held', where.held)):
            if value not in found[key] and len(found[key]) < 6:
                found[key].append(value)
        found['cited'].cite(where.evidence, where.anchors, OBSERVED if stated else INFERRED,
                            f'its name, read from {named_from}; its fields are observed')
        return found

    def record(self, value: dict, name: str, where: Where, named_from: str, stated: bool = False,
               depth: int = 0) -> str | None:
        """An object as an entity; the entity's name, or None for one with no fields to show."""
        if depth > 6:
            return None
        typename = value.get('__typename')
        if isinstance(typename, str) and re.fullmatch(r'[A-Za-z]\w{0,39}', typename) and typename not in ('Query', 'Mutation'):
            name, stated, named_from = typename, True, 'its __typename'
        if value and redact.keyed_by_data(value):  # a map keyed by data: what it maps to
            for item in [v for v in value.values() if isinstance(v, dict)][:SAMPLED]:
                self.record(item, name, where, named_from, stated, depth + 1)
            return None
        fields, relations = {}, []
        for key, item in list(value.items())[:FIELDS]:
            key = str(key)
            if key.startswith('__') or key.startswith('@'):
                continue
            key = regions.public_words(key)[:40]
            fields[key] = self.kind(item, key, name, where, relations, depth)
        if not fields:
            return None
        found = self.entity(name, where, stated, named_from)
        for key, kind in fields.items():
            if len(found['fields']) < FIELDS or key in found['fields']:
                known = found['fields'].get(key)
                found['fields'][key] = kind if known in (None, 'null', 'array', 'object') else known
        for to, how, field in relations:
            found['relations'].setdefault((to, how, field), OBSERVED)
        return name

    def kind(self, value, key: str, parent: str, where: Where, relations: list, depth: int) -> str:
        """A field's type; a nested object or a list of them becomes an entity of its own."""
        if isinstance(value, bool):
            return 'boolean'
        if isinstance(value, (int, float)):
            return 'number'
        if isinstance(value, str):
            return 'string'
        if value is None:
            return 'null'
        if isinstance(value, dict):
            if key.startswith('_') or META.fullmatch(key):  # a library's or the answer's own bookkeeping
                return 'object'
            reference = value.get('__ref')
            if isinstance(reference, str):
                child = pascal(reference.split(':', 1)[0])
                relations.append((child, 'has one', key))
                return child
            child = self.record(value, pascal(singular(key)), where, f'the key `{key}`', depth=depth + 1) if value else None
            if child:
                relations.append((child, 'has one', key))
            return child or 'object'
        items = [item for item in value[:SAMPLED] if isinstance(item, dict)]
        if items:
            children = [self.record(item, pascal(singular(key)), where, f'the key `{key}`', depth=depth + 1) for item in items]
            child = next(filter(None, children), None)
            if child:
                relations.append((child, 'has many', key))
                return f'{child}[]'
            return 'array'
        if value and not isinstance(value[0], list):
            return f'{self.kind(value[0], key, parent, where, relations, depth)}[]'
        return 'array'

    def root(self, value, name: str, where: Where, named_from: str, stated: bool = False) -> None:
        """A whole answer: a wrapper of paging and status words is not an entity, what it wraps is."""
        if isinstance(value, list):
            for item in [item for item in value[:SAMPLED] if isinstance(item, dict)]:
                self.record(item, name, where, named_from, stated)
            return
        if not isinstance(value, dict) or not value:
            return
        keys = [k for k in value if not str(k).startswith('__')]
        wrapped = [k for k in keys if isinstance(value[k], dict) and value[k]
                   or isinstance(value[k], list) and value[k] and isinstance(value[k][0], dict)]
        envelope = wrapped and not any(str(k).lower() in ID_KEYS for k in keys) \
            and (any(str(k).lower() in RESULTS and isinstance(value[k], list) for k in wrapped)
                 or all(META.fullmatch(str(k)) for k in keys if k not in wrapped))
        if not envelope:
            self.record(value, name, where, named_from, stated)
            return
        for key in [k for k in wrapped if k == 'data' or not META.fullmatch(str(k))]:
            if key == 'data':
                self.root(value[key], name, where, named_from, stated)
            elif key == 'pageProps':
                self.root(value[key], 'PageProps', where, 'the key `pageProps`')
            else:
                self.root(value[key], pascal(singular(str(key))), where, f'the key `{key}`')

    def references(self) -> None:
        """A field named after another entity's id points to it."""
        for name, found in self.found.items():
            for field, kind in found['fields'].items():
                named = REFERENCE.fullmatch(field)
                if not named or named.group('name').lower() == 'object' or kind not in ('number', 'string', 'number[]', 'string[]'):
                    continue
                target = pascal(singular(named.group('name')))
                if target != name:
                    found['relations'].setdefault((target, 'refers to', field), INFERRED)

    def rows(self) -> list[dict]:
        self.references()
        ordered = sorted(self.found.items(), key=lambda pair: -(len(pair[1]['sources']) * 3 + len(pair[1]['relations'])
                                                              + min(len(pair[1]['fields']), 10)))
        out = []
        for name, found in ordered[:ENTITIES]:
            relations = [{'to': to, 'kind': how, 'field': field, 'basis': basis, 'captured': to in self.found,
                          **({'inferred_from': f'the field name `{field}`'} if basis == INFERRED else {})}
                         for (to, how, field), basis in found['relations'].items()]
            out.append({'name': name, 'sources': found['sources'], 'fields': found['fields'], 'relationships': relations,
                        'held': found['held'], **found['cited'].data()})
        return out


def build(site: Site) -> dict:
    found = Entities()
    embeds = embedded_hosts(site)
    for page in site.pages:
        responses(site, page, found, embeds)
        hydration(site, page, found)
        stored(site, page, found)
        json_ld(site, page, found)
    schema(site, found)
    rows = found.rows()
    return {'entities': rows, 'left_out': max(len(found.found) - len(rows), 0)}


def parsed(text):
    try:
        return json.loads(text) if isinstance(text, str) else None
    except ValueError:
        return None


def resource(address: str) -> str | None:
    """The name an endpoint's path gives what it answers."""
    parts = [p for p in urlsplit(address).path.split('/') if p]
    parts = [p for p in api.template('/'.join(parts)).split('/') if p and p != redact.SECRET and not p.startswith('{')
             and p.lower() not in ('api', 'v1', 'v2', 'v3', 'v4', 'json', 'rest', 'graphql', 'query', 'search', 'trpc')]
    return pascal(singular(parts[-1].rsplit('.', 1)[0])) if parts else None


def responses(site: Site, page: Page, found: Entities, embeds: set[str]) -> None:
    for entry in page.entries:
        request, response = entry['request'], entry['response']
        address = request['url']
        if not api.is_call(entry) or api.is_telemetry(entry) or not 200 <= (response.get('status') or 0) < 300 \
                or registrable(urlsplit(address).hostname or '') in embeds:
            continue
        body = parsed(response.get('content', {}).get('text'))
        if body is None:
            continue
        host = urlsplit(address).hostname or ''
        label = '' if host == page.host else host
        shown = f"{request['method']} {label}{api.template(urlsplit(address).path)}"
        anchors = [page.request(entry)]
        style = api.style(entry)
        if style == 'GraphQL':
            graphql(site, page, found, entry, body, anchors)
        elif style == 'tRPC':
            names = [n for n in urlsplit(address).path.split('/trpc/', 1)[-1].split(',') if n]
            for index, name in enumerate(names):
                reply = body[index] if isinstance(body, list) and index < len(body) else body
                data = (reply.get('result') or {}).get('data') if isinstance(reply, dict) else None
                data = data.get('json', data) if isinstance(data, dict) else data
                where = Where('tRPC', f'tRPC {name}', site.cite('api', 'trpc-procedure', name), anchors)
                found.root(data, pascal(singular(name.split('.', 1)[0])), where, f'the procedure `{name}`')
        else:
            where = Where('API response', f'API response {shown}', site.cite('api', 'endpoint', shown), anchors)
            found.root(body, resource(address) or 'Response', where, "the endpoint's path")


def graphql(site: Site, page: Page, found: Entities, entry: dict, body, anchors: list[str]) -> None:
    operations = api.graphql_operations(entry['request'])
    for index, reply in enumerate(body if isinstance(body, list) else [body]):
        operation = operations[index] if index < len(operations) else {}
        name = str(operation.get('operationName') or 'anonymous')
        data = reply.get('data') if isinstance(reply, dict) else None
        if not isinstance(data, dict):
            continue
        where = Where('GraphQL', f'GraphQL {name}', site.cite('api', 'graphql-operation', name), anchors)
        for field, value in data.items():
            found.root(value, pascal(singular(str(field))), where, f'the GraphQL field `{field}`')


def hydration(site: Site, page: Page, found: Entities) -> None:
    reader = data_flow.Scripts()
    reader.feed(next((e['response'].get('content', {}).get('text') or '' for e in page.entries
                      if e.get('_resourceType') == 'Document'), ''))
    for attributes, text in reader.found:
        blocks = []
        if (attributes.get('type') or '').lower() == 'application/json' and text.strip():
            blocks.append((attributes.get('id') or 'application/json', data_flow.parse(text)))
        for assigned in data_flow.ASSIGNMENT.finditer(text):
            if data_flow.STATE_NAME.search(assigned.group(1)):
                blocks.append((assigned.group(1), data_flow.parse(text, assigned.end())))
        for name, value in blocks:
            if isinstance(value, dict):
                where = Where('hydration payload', f'hydration payload {name}', site.cite('data-flow', 'hydration', name),
                              [page.anchor(file=f'server HTML #{name}')])
                payload(found, value, name, where)


def payload(found: Entities, value: dict, name: str, where: Where) -> None:
    if name == '__NEXT_DATA__':
        value = (value.get('props') or {}).get('pageProps') or {}
    if name == '__APOLLO_STATE__':
        for key, item in value.items():
            if ':' in key and isinstance(item, dict):
                found.record(item, pascal(key.split(':', 1)[0]), where, 'the cache key', stated=True)
        return
    for key, item in value.items():
        key = str(key)
        if key.startswith('__'):
            continue
        if key == 'dehydratedState' and isinstance(item, dict):
            for query in item.get('queries') or []:
                first = (query.get('queryKey') or [None])[0]
                if isinstance(first, str) and re.fullmatch(r'[A-Za-z_]{2,30}', first):
                    found.root((query.get('state') or {}).get('data'), pascal(singular(first)), where, f'the query key `{first}`')
        elif isinstance(item, dict) and {'b', 'u'} <= set(item):  # Angular's transfer cache: a response and its address
            address = data_flow.replayed_address(str(item['u']))
            found.root(item['b'], resource(address) or 'Response', where, "the cached call's path")
        elif isinstance(item, (dict, list)) and item:
            found.root(item, pascal(singular(key)), where, f'the key `{key}`')


def stored(site: Site, page: Page, found: Entities) -> None:
    storage = page.log.get('storage') or {}
    for area, label in (('local', 'localStorage'), ('session', 'sessionStorage')):
        for entry in storage.get(area) or []:
            key, shape = data_flow.key_name(entry.get('key')), entry.get('shape')
            if ANALYTICS_KEYS.match(key) or not isinstance(shape, (dict, list)) or not shape:
                continue
            where = Where('storage', f'{label} {key}', site.cite('data-flow', 'storage', label),
                          [page.anchor(file=f'page-log.json {label} {key}')])
            if key.startswith('persist:') and isinstance(shape, dict):  # redux-persist: a store of slices
                for slice_name, part in shape.items():
                    if not slice_name.startswith('_') and isinstance(part, dict):
                        found.record(part, pascal(slice_name), where, f'the persisted slice `{slice_name}`')
            elif isinstance(shape, list):
                found.root(shape, pascal(singular(key)), where, f'the storage key `{key}`')
            else:
                found.record(shape, pascal(key), where, f'the storage key `{key}`')


def json_ld(site: Site, page: Page, found: Entities) -> None:
    document = page.server if page.has_server else page.rendered
    for node in document.elements():
        if node.tag != 'script' or 'ld+json' not in node.attrs.get('type', '').lower():
            continue
        where = Where('JSON-LD', 'JSON-LD in the HTML', site.cite('seo', 'tag', 'structured-data', page.id),
                      [page.anchor(node, 'server HTML' if page.has_server else 'rendered.html')])
        typed(found, parsed(node.raw()), where)


def typed(found: Entities, value, where: Where) -> str | None:
    """A JSON-LD value: each typed object is an entity of its type; nested ones relate to their parent."""
    if isinstance(value, list):
        return next(filter(None, [typed(found, item, where) for item in value[:SAMPLED]]), None)
    if not isinstance(value, dict):
        return None
    typed(found, value.get('@graph'), where)
    kind = value.get('@type')
    kind = kind[0] if isinstance(kind, list) and kind else kind
    if not isinstance(kind, str):
        return None
    name = pascal(kind)
    plain, relations = {}, []
    for key, item in value.items():
        if key.startswith('@'):
            continue
        children = item if isinstance(item, list) else [item]
        if any(isinstance(c, dict) and '@type' in c for c in children):
            child = typed(found, item, where)
            plain[key] = child + '[]' if isinstance(item, list) else child
            relations.append((child, 'has many' if isinstance(item, list) else 'has one', key))
        else:
            plain[key] = found.kind(item, key, name, where, relations, 0)
    entity = found.entity(name, where, True, 'its @type')
    for key, shown in plain.items():
        entity['fields'].setdefault(regions.public_words(key)[:40], shown)
    for to, how, field in relations:
        entity['relations'].setdefault((to, how, field), OBSERVED)
    return name


def schema(site: Site, found: Entities) -> None:
    """The object types of a schema the extra checks read."""
    results = read_json(site.run / 'checks/results.json') or {}
    for endpoint, answer in (results.get('schema') or {}).items():
        shown = short_address(endpoint)
        where = Where(SCHEMA_ROOT, f'{SCHEMA_ROOT} at {shown}', site.cite('api', 'schema', redact.url(endpoint)),
                      [f'p01 checks/results.json {shown}'])
        body = parsed(answer.get('text'))
        declared = (((body or {}).get('data') or {}).get('__schema') or {}) if isinstance(body, dict) else {}
        roots = {(declared.get(key) or {}).get('name') for key in ('queryType', 'mutationType', 'subscriptionType')}
        for kind in declared.get('types') or []:
            name = kind.get('name') or ''
            if kind.get('kind') != 'OBJECT' or name.startswith('__') or name in roots or not kind.get('fields'):
                continue
            entity = found.entity(pascal(name), where, True, 'the schema')
            for field in kind['fields'][:FIELDS]:
                shown_type, target, many = unwrapped(field.get('type') or {})
                entity['fields'].setdefault(field.get('name', ''), shown_type)
                if target:
                    entity['relations'].setdefault((pascal(target), 'has many' if many else 'has one', field.get('name', '')),
                                                   OBSERVED)


def unwrapped(kind: dict) -> tuple[str, str | None, bool]:
    """A schema field's type as (shown, the object type it names, whether it is a list)."""
    many = False
    while kind.get('ofType'):
        many = many or kind.get('kind') == 'LIST'
        kind = kind['ofType']
    name = kind.get('name') or 'object'
    scalars = {'String': 'string', 'ID': 'string', 'Int': 'number', 'Float': 'number', 'Boolean': 'boolean'}
    target = name if kind.get('kind') == 'OBJECT' else None
    shown = scalars.get(name, name)
    return shown + '[]' if many else shown, target, many


def diagram(rows: list[dict]) -> list[str]:
    drawn = rows[:DRAWN]
    names = {row['name'] for row in drawn}
    lines = ['```mermaid', 'erDiagram']
    for row in drawn:
        lines.append(f"  {row['name']} {{")
        seen = set()
        for field, kind in list(row['fields'].items())[:DRAWN_FIELDS]:
            attribute = re.sub(r'\W', '_', field).lstrip('_0123456789') or 'field'
            if attribute in seen:
                continue
            seen.add(attribute)
            word = 'array' if kind.endswith('[]') else kind if PLAIN.fullmatch(kind) else re.sub(r'\W', '_', kind)
            lines.append(f'    {word} {attribute}')
        lines.append('  }')
    edges = []
    for row in drawn:
        for related in row['relationships']:
            if related['to'] in names:
                link = {'has one': '||--||', 'has many': '||--o{', 'refers to': '}o--||'}[related['kind']]
                words = related['kind'] + (' (inferred)' if related['basis'] == INFERRED else '')
                edge = f"  {row['name']} {link} {related['to']} : \"{words}\""
                if edge not in edges:
                    edges.append(edge)
    return lines + edges + ['```', ''] if drawn else []


def markdown(site: Site, data: dict) -> list[str]:
    lines = ['The data the site moves, by name and type; no value is shown. Relationships from nesting are observed; '
             'from a field named after an id, inferred.', '']
    rows = data['entities']
    if not rows:
        return lines + ['No entity was read: no JSON response, hydration payload, stored JSON or JSON-LD in the capture.', '']
    lines += diagram(rows)
    if len(rows) > DRAWN:
        lines += [f'The diagram holds the {DRAWN} most connected entities.', '']
    shown = []
    for row in rows:
        fields = [f'{key}: {kind}' for key, kind in row['fields'].items()]
        related = [f"{r['kind']} {r['to']} ({r['field']}{', inferred' if r['basis'] == INFERRED else ''}"
                   f"{'' if r['captured'] else ', not captured'})" for r in row['relationships']]
        shown.append((row['name'], ', '.join(row['sources']), listed(fields, SHOWN_FIELDS), '; '.join(related),
                      '; '.join(row['held']), basis_cell(row), where_cell(row)))
    lines += table(('Entity', 'Source', 'Fields', 'Relationships', 'Held in', 'Basis', 'Evidence and anchors'), shown)
    if data['left_out']:
        lines += [f"{data['left_out']} more entities were left out.", '']
    return lines
