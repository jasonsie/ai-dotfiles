"""SEO: what a crawler can read from each page, and from the public discovery files.

Each page's tags are read twice: from the HTML the server sent (the JavaScript-off view, the main
document's body in the first load's HAR) and from the rendered page. Every tag says whether the
server's HTML held it too (`js_off`: same, different, missing, only). Evidence holds tag text, never
a body: addresses go through redaction, structured data shows its types only. robots.txt and
sitemap.xml come from the capture's discovery folder (analyze_run).
"""
from __future__ import annotations

from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from .. import addresses, redact
from .rendering import text_share, visible_text
from .security_headers import header_map, main_document, source, unloaded_view

QUESTION = 'seo'
TEXT_LIMIT = 200  # characters of a title, description or heading kept in the evidence


def analyze(page: dict, capture: dict, evidence) -> None:
    entries = (capture.get('har') or {}).get('log', {}).get('entries', [])
    document = main_document(entries, page)
    server_html = (document or {}).get('response', {}).get('content', {}).get('text') or ''
    unseen = unloaded_view(entries, page)  # then only what a crawler reads at the address asked for
    rendered_html = server_html if unseen else capture.get('rendered') or ''
    server, rendered = Tags.read(server_html), Tags.read(rendered_html)
    where = {'load': 'first', 'file': 'server HTML (HAR)' if unseen else 'server HTML (HAR) and rendered.html'}

    def add(kind, name, present=True, **item):
        if unseen and 'js_off' in item.get('flags', {}):
            item['flags'] = {**{k: v for k, v in item['flags'].items() if k != 'js_off'}, 'compared': False}
        evidence.add(QUESTION, kind=kind, page=page['page'], name=name, present=present, **item)

    for name, shown in (('title', text), ('description', text), ('canonical', address), ('robots', text)):
        value, before = shown(rendered.single[name]), shown(server.single[name])
        found = rendered.single[name] is not None or server.single[name] is not None
        if not found and name == 'robots':
            continue  # no robots meta tag is the default, not a finding
        add('tag', name, found, value=value or before,
            flags=compare(before, value, {'length': len(value or before or '')} if name in ('title', 'description') else {}),
            source=where)
    heading_texts, server_texts = [text(h) for h in rendered.h1], [text(h) for h in server.h1]
    add('tag', 'h1', bool(rendered.h1 or server.h1), value='; '.join((heading_texts or server_texts)[:3]) or None,
        flags=compare_lists(server_texts, heading_texts, {'count': len(heading_texts)}), source=where)
    add('tag', 'open-graph', bool(rendered.open_graph or server.open_graph),
        value=', '.join(sorted(rendered.open_graph or server.open_graph)) or None,
        flags=compare_lists(sorted(server.open_graph), sorted(rendered.open_graph), {
            **({'image': address(rendered.open_graph['og:image'])} if rendered.open_graph.get('og:image') else {})}),
        source=where)
    card, server_card = rendered.twitter.get('twitter:card'), server.twitter.get('twitter:card')
    add('tag', 'twitter-card', bool(rendered.twitter or server.twitter), value=text(card or server_card),
        flags=compare(text(server_card), text(card), {'properties': sorted(rendered.twitter or server.twitter)}),
        source=where)
    types, server_types = rendered.types(), server.types()
    add('tag', 'structured-data', bool(types or server_types), value=', '.join(types or server_types) or None,
        flags=compare_lists(server_types, types, {'blocks': len(rendered.structured)}), source=where)
    if rendered.hreflang or server.hreflang:  # i18n (#155) reads these; here, only as a signal to search engines
        add('tag', 'hreflang', value=', '.join(rendered.hreflang or server.hreflang),
            flags=compare_lists(server.hreflang, rendered.hreflang, {}), source=where)
    server_text, rendered_text = visible_text(server_html), visible_text(rendered_html)
    if unseen:
        add('content', 'server-html-text', value=f'a crawler without JavaScript reads {len(server_text)} characters at '
            f'the address asked for; not compared: {unseen}', source=where,
            flags={'server_chars': len(server_text), 'compared': False})
    else:
        add('content', 'server-html-text', value=f'a crawler without JavaScript reads {len(server_text)} of '
            f'{len(rendered_text)} characters of the rendered text', source=where,
            flags={'server_chars': len(server_text), 'rendered_chars': len(rendered_text),
                   'ratio': text_share(server_text, rendered_text)})
    if document is not None:
        for value in header_map(document['response'].get('headers', [])).get('x-robots-tag', []):
            add('header', 'x-robots-tag', value=redact.text(value), source=source(document))


def analyze_run(run: Path, evidence) -> None:
    """The discovery files the capture kept, and for each page whether a crawler could index it."""
    folder = run / 'capture/discovery'
    try:
        index = json.loads((folder / 'index.json').read_text())
    except (OSError, ValueError):
        return
    robots, where = None, {'load': 'capture', 'file': 'capture/discovery'}
    for found in index:
        name = urlsplit(found['address']).path.lstrip('/')
        body = (folder / found['name']).read_text() if found['name'] else ''
        answered = {'status': found['status'], 'type': found.get('type') or None, 'bytes': found.get('bytes')}
        what = 'robots file' if name == 'robots.txt' else 'sitemap'
        if body and html_instead(body, answered['type'] or '', ROBOTS_LINE if name == 'robots.txt' else SITEMAP_ROOT):
            line, flags = f'not a {what}: the answer is HTML', {}
        elif name == 'robots.txt':
            robots = Robots(body) if body else None
            line, flags = robots.describe() if robots else ('', {})
        else:
            line, flags = describe_sitemap(body)
        evidence.add(QUESTION, kind='discovery', page='', name=name, present=bool(body), value=line or None,
                     flags={**answered, **flags}, source={**where, 'request': f"GET {redact.url(found['address'])}",
                                                          'status': found['status']})
    try:
        pages = json.loads((run / 'capture/pages.json').read_text())
    except (OSError, ValueError):
        return
    for page in pages:
        moved = any(i['kind'] == 'content' and i.get('page') == page['page'] and i['flags'].get('compared') is False
                    for i in evidence.items[QUESTION])  # a view scripts moved to: a crawler asks the first address
        parts = urlsplit(page['url'] if moved else page.get('final_url') or page['url'])
        verdicts = robots.verdicts(parts.path + (f'?{parts.query}' if parts.query else '')) if robots else {}
        refused = [agent for agent, (blocked, _) in verdicts.items() if blocked]
        reasons = []
        mine = [i for i in evidence.items[QUESTION] if i.get('page') == page['page']]
        for item in mine:
            if item['kind'] == 'header' and NOINDEX.search(item['value'] or ''):
                reasons.append('an X-Robots-Tag header says noindex')
            elif item['name'] == 'robots' and NOINDEX.search(item['value'] or ''):
                reasons.append('a robots meta tag says noindex' + ('' if item['flags'].get('js_off') == 'same'
                                                                   else ', but only once scripts have run'))
        everyone = bool(refused) and len(refused) == len(verdicts)
        if everyone:
            reasons.insert(0, 'robots.txt disallows it for ' + ('every crawler' if robots.blocks_all(
                parts.path + (f'?{parts.query}' if parts.query else '')) else named(refused)))
        value = 'not indexable: ' + '; '.join(reasons) if reasons else 'indexable'
        if refused and not everyone:
            partly = f'robots.txt disallows it for {named(refused)}'
            allowed = [agent for agent in verdicts if agent not in refused]
            value = f"{value}; {partly}" if reasons else f"indexable for {named(allowed)}; {partly}"
        flags = {'robots_txt': 'unknown' if not verdicts else 'blocked' if everyone else
                 'blocked for some' if refused else 'allowed'}
        if any(own for _, own in verdicts.values()):
            flags['crawlers'] = [f"{agent}: {'disallowed' if blocked else 'allowed'}"
                                 + ('' if agent == '*' else ' by its own group' if own else ', following *')
                                 for agent, (blocked, own) in verdicts.items()]
        evidence.add(QUESTION, kind='hint', page=page['page'], name='indexability', present=True, value=value,
                     flags=flags,
                     source={'load': 'first', 'file': 'computed from the items above and robots.txt'})


def listed(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def named(agents: list[str]) -> str:
    own = [agent for agent in agents if agent != '*']
    return listed(own + (['crawlers without a group of their own (*)'] if '*' in agents else []))


SEARCH_ENGINES = ('Googlebot', 'Bingbot')  # judged beside `*`, each by its own group when the file has one
NOINDEX = re.compile(r'\b(noindex|none)\b', re.I)
ROBOTS_LINE = re.compile(r'^\s*(?:user-agent|sitemap|disallow|allow)\s*:', re.I | re.M)
SITEMAP_ROOT = re.compile(r'<(?:urlset|sitemapindex)\b')


def html_instead(body: str, kind: str, expected: re.Pattern) -> bool:
    """Whether the answer is a web page where a file was asked for: single-page apps answer any address
    with their shell. A file served under a wrong type is still that file."""
    page = 'html' in kind.lower() or body.lstrip()[:200].lower().startswith(('<!doctype html', '<html'))
    return page and not expected.search(body)


class Robots:
    """robots.txt as rules per user agent; a crawler follows its own group, else the one for `*`."""

    def __init__(self, body: str):
        self.groups: list[tuple[list[str], list[tuple[str, str]]]] = []
        self.sitemaps: list[str] = []
        self.crawl_delay = False
        agents_open = False
        for line in body.splitlines():
            name, _, value = line.split('#', 1)[0].partition(':')
            name, value = name.strip().lower(), value.strip()
            if name == 'user-agent':
                if not agents_open:
                    self.groups.append(([], []))
                self.groups[-1][0].append(value)
                agents_open = True
                continue
            agents_open = False
            if name == 'sitemap' and value:
                self.sitemaps.append(value)
            elif name == 'crawl-delay':
                self.crawl_delay = True
            elif name in ('allow', 'disallow') and self.groups:
                self.groups[-1][1].append((name, value))

    def rules(self, agent: str = '*') -> list[tuple[str, str]]:
        return [rule for agents, group in self.groups if agent.lower() in map(str.lower, agents) for rule in group]

    def agents(self) -> list[str]:
        return list(dict.fromkeys(agent for names, _ in self.groups for agent in names))

    def verdicts(self, path: str) -> dict[str, tuple[bool, bool]]:
        """For `*` and each search engine: whether it is disallowed this path, and by a group of its own."""
        found = {'*': (self.blocks(path), True)}
        for agent in SEARCH_ENGINES:
            own = agent.lower() in map(str.lower, self.agents())
            found[agent] = (self.blocks(path, agent if own else '*'), own)
        return found

    def blocks_all(self, path: str) -> bool:
        return all(self.blocks(path, agent) for agent in self.agents())

    def blocks(self, path: str, agent: str = '*') -> bool:
        """Whether this group's rules disallow the path: the longest matching rule wins, Allow on a tie."""
        best = (-1, 'allow')
        for kind, pattern in self.rules(agent):
            if not pattern:
                continue
            expression = re.escape(pattern).replace(r'\*', '.*')
            expression = expression[:-2] + '$' if expression.endswith(r'\$') else expression
            if re.match(expression, path) and (len(pattern), kind == 'allow') > (best[0], best[1] == 'allow'):
                best = (len(pattern), kind)
        return best[1] == 'disallow'

    def describe(self) -> tuple[str, dict]:
        rules = [rule for _, group in self.groups for rule in group]
        disallowed = [value for kind, value in rules if kind == 'disallow' and value]
        agents = list(dict.fromkeys(agent for names, _ in self.groups for agent in names))
        groups = len(self.groups)
        line = (f"{groups} user-agent group{'s' * (groups != 1)}; {len(disallowed)} Disallow and "
                f"{sum(kind == 'allow' for kind, _ in rules)} Allow rules")
        return line, {'agents': agents, 'crawl_delay': self.crawl_delay,
                      'blocked_agents': [a for a in agents if ('disallow', '/') in self.rules(a)],
                      'sitemaps': [redact.url(a) for a in self.sitemaps],
                      'examples': list(dict.fromkeys(redact.url(v) for v in disallowed if v != '/'))[:6]}


def describe_sitemap(body: str) -> tuple[str, dict]:
    """A sitemap in brief: its format, how many addresses, the kinds of address and an example of each."""
    found = [unescape(a) for a in re.findall(r'<loc>\s*(.*?)\s*</loc>', body, re.S)]
    if not found and '<urlset' not in body and '<sitemapindex' not in body:
        return '', {}
    if '<sitemapindex' in body:
        return f'sitemapindex: {len(found)} sitemaps', {'format': 'sitemapindex', 'sitemaps': len(found),
                                                        'examples': [redact.url(a) for a in found[:3]]}
    kinds = addresses.group(found)
    return f'urlset: {len(found)} addresses', {
        'format': 'urlset', 'addresses': len(found), 'lastmod': body.count('<lastmod>'), 'kinds': list(kinds)[:8],
        'examples': [redact.url(members[0]) for members in list(kinds.values())[:3]]}


def compare(server, rendered, flags: dict) -> dict:
    """How one tag's value in the server's HTML stands against the rendered page's."""
    if rendered is None and server is None:
        return flags
    if rendered is None:
        return {**flags, 'js_off': 'only'}
    if server is None:
        return {**flags, 'js_off': 'missing'}
    if server == rendered:
        return {**flags, 'js_off': 'same'}
    return {**flags, 'js_off': 'different', 'js_off_value': server}


def compare_lists(server: list, rendered: list, flags: dict) -> dict:
    """The same for a tag that comes in several: what only one of the views holds."""
    if not server and not rendered:
        return flags
    if not server:
        return {**flags, 'js_off': 'missing'}
    if not rendered:
        return {**flags, 'js_off': 'only'}
    extra, absent = [v for v in rendered if v not in server], [v for v in server if v not in rendered]
    if not extra and not absent:
        return {**flags, 'js_off': 'same'}
    return {**flags, 'js_off': 'different', **({'only_rendered': extra} if extra else {}),
            **({'only_js_off': absent} if absent else {})}


def address(value: str | None) -> str | None:
    return None if value is None else redact.url(' '.join(value.split()))


def text(value: str | None) -> str | None:
    if value is None:
        return None
    value = ' '.join(value.split())
    return redact.text(value if len(value) <= TEXT_LIMIT else value[:TEXT_LIMIT] + '…')


class Tags(HTMLParser):
    """The SEO tags of one HTML document."""

    def __init__(self):
        super().__init__()
        self.single: dict[str, str | None] = {'title': None, 'description': None, 'canonical': None, 'robots': None}
        self.h1: list[str] = []
        self.open_graph: dict[str, str] = {}
        self.twitter: dict[str, str] = {}
        self.hreflang: list[str] = []
        self.structured: list[str] = []
        self._into: str | None = None  # the element whose text is being collected
        self._buffer: list[str] = []

    @classmethod
    def read(cls, html: str) -> 'Tags':
        tags = cls()
        tags.feed(html)
        tags.close()
        return tags

    def types(self) -> list[str]:
        """The schema.org types the JSON-LD blocks declare, nested ones too; never a value."""
        found: set[str] = set()

        def walk(node):
            if isinstance(node, list):
                for child in node:
                    walk(child)
            elif isinstance(node, dict):
                kind = node.get('@type')
                found.update(k for k in ([kind] if isinstance(kind, str) else kind if isinstance(kind, list) else [])
                             if isinstance(k, str))
                for child in node.values():
                    walk(child)

        for block in self.structured:
            try:
                walk(json.loads(block))
            except ValueError:
                found.add('(invalid JSON-LD)')
        return sorted(found)

    def handle_starttag(self, tag, attrs):
        found = {k: v or '' for k, v in attrs}
        if tag in ('title', 'h1') or (tag == 'script' and 'ld+json' in found.get('type', '').lower()):
            self._into, self._buffer = tag, []
        elif tag == 'meta':
            name = (found.get('name') or found.get('property') or '').lower()
            content = found.get('content', '')
            if name == 'description' and self.single['description'] is None:
                self.single['description'] = content
            elif name == 'robots' and self.single['robots'] is None:
                self.single['robots'] = content
            elif name.startswith('og:'):
                self.open_graph.setdefault(name, content)
            elif name.startswith('twitter:'):
                self.twitter.setdefault(name, content)
        elif tag == 'link':
            relation = found.get('rel', '').lower().split()
            if 'canonical' in relation and self.single['canonical'] is None:
                self.single['canonical'] = found.get('href', '')
            elif 'alternate' in relation and found.get('hreflang'):
                self.hreflang.append(found['hreflang'])

    def handle_data(self, data):
        if self._into:
            self._buffer.append(data)

    def handle_endtag(self, tag):
        if tag != self._into:
            return
        content = ''.join(self._buffer)
        if tag == 'title' and self.single['title'] is None:
            self.single['title'] = ' '.join(content.split())
        elif tag == 'h1':
            self.h1.append(' '.join(content.split()))
        elif tag == 'script':
            self.structured.append(content)
        self._into = None
