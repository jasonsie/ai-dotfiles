"""Design system: what the pages' stylesheets and class names say about how the site is styled.

Per run, across pages: the design tokens (CSS custom properties, by group and count, never by
value), the colors, breakpoints and fonts the stylesheets declare, the CSS approach and component
libraries the rendered class names show, and the icon sets. Stylesheets come from the HAR; a page's
inline `<style>` blocks come from the rendered page. Evidence names and counts; it never copies CSS.
"""
from __future__ import annotations

import base64
from collections import Counter
import hashlib
from html.parser import HTMLParser
import re
from typing import NamedTuple
from urllib.parse import unquote, urljoin, urlsplit

from .. import css
from .security_headers import source
from .stack import site

QUESTION = 'design-system'
KINDS = {'token', 'palette', 'breakpoints', 'media-feature', 'font', 'font-stack', 'font-file', 'css-approach',
         'component-library', 'icon-set', 'framework', 'stylesheets', 'type-scale', 'spacing-scale'}
LIST_LIMIT = 12  # names or examples kept in one cell
INTERNAL_TOKENS = '--tw-'  # Tailwind's per-utility plumbing, not the site's tokens
ROOT_SELECTORS = {':root', 'html', ':host', '*', 'body'}
THEME_WORDS = re.compile(r'dark|light|theme|mode|contrast|color-scheme', re.I)  # a class that scopes one font is no theme
GROUP_LIMIT = 12  # token groups listed, largest first
VAR_USE = re.compile(r'var\(\s*(--[\w-]+)')
SPACING = re.compile(r'(?:margin|padding)(?:-[a-z-]+)?|(?:row-|column-)?gap')
SIZE_TOKEN = re.compile(r'font-?size|text-?size|(?<![a-z])fs(?![a-z])', re.I)
SPACE_TOKEN = re.compile(r'spac|(?<![a-z])gap(?![a-z])', re.I)
LENGTH = re.compile(r'(?<![\w.#])-?(\d*\.?\d+)(px|rem|em|pt)(?![\w%])', re.I)
FLUID = re.compile(r'\b(?:clamp|min|max)\(|\d(?:vw|vh|vmin|cqw|cqi)\b', re.I)
PIXELS_PER = {'px': 1, 'rem': 16, 'em': 16, 'pt': 4 / 3}
PALETTE_TOP = 5
FONT_URL = re.compile(r'url\(\s*([\'"]?)(.*?)\1\s*\)', re.I)
FONT_FORMAT = re.compile(r'format\(\s*[\'"]?([\w-]+)', re.I)
FONT_FILE = re.compile(r'\.(woff2?|ttf|otf|eot)$', re.I)
FONT_MIME = ('font/', 'application/font', 'application/x-font', 'application/vnd.ms-fontobject')
COLOR = re.compile(r'#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b|\b(rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\([^()]*\)', re.I)
QUOTED_OR_URL = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|url\([^)]*\)', re.I)
WIDTH = re.compile(r'\(\s*(min|max)-width\s*:\s*([\d.]+)(px|em|rem)\s*\)'
                   r'|\(\s*width\s*(>=?|<=?)\s*([\d.]+)(px|em|rem)\s*\)'
                   r'|\(\s*([\d.]+)(px|em|rem)\s*(>=?|<=?)\s*width\s*\)', re.I)
UTILITY_PARTS = (  # Tailwind's utilities and their relatives, the shapes a class name takes
    r'[pm][xytrblse]?-(?:\d+(?:\.\d+)?|px|auto|\[[^\]]+\])',
    r'(?:w|h|min-w|max-w|min-h|max-h|size)-(?:\d+(?:/\d+)?|full|screen|auto|min|max|fit|xs|sm|md|lg|xl|[2-7]xl|\[[^\]]+\])',
    r'(?:text|bg|border|ring|fill|stroke|from|to|via|divide|outline|decoration|accent|caret|placeholder)-'
    r'(?:[a-z]+-\d{2,3}(?:/\d+)?|white|black|transparent|current|inherit|\[[^\]]+\])',
    r'text-(?:xs|sm|base|lg|[2-9]?xl|left|center|right|justify)',
    r'font-(?:thin|extralight|light|normal|medium|semibold|bold|extrabold|black|sans|serif|mono)',
    r'rounded(?:-(?:none|sm|md|lg|xl|2xl|3xl|full|[trbl]{1,2}(?:-[a-z0-9]+)?))?',
    r'gap(?:-[xy])?-\d+(?:\.\d+)?', r'space-[xy]-\d+(?:\.\d+)?',
    r'(?:items|justify|content|self|place-items|place-content)-(?:start|end|center|between|around|evenly|stretch|baseline)',
    r'flex(?:-(?:row|col|wrap|nowrap|1|auto|none|grow|shrink))?', r'grid(?:-cols-\d+|-rows-\d+)?',
    r'col-span-(?:\d+|full)', r'inline-flex|inline-block|inline-grid|inline|block|hidden|relative|absolute|fixed|sticky|static',
    r'overflow(?:-[xy])?-(?:hidden|auto|scroll|visible)', r'opacity-\d+', r'z-\d+', r'transition(?:-[a-z]+)?',
    r'duration-\d+', r'shadow(?:-(?:sm|md|lg|xl|2xl|inner|none))?', r'border(?:-[trblxy])?(?:-\d+)?', r'container',
    r'truncate|uppercase|lowercase|capitalize|underline|sr-only|antialiased|italic', r'leading-[\w.]+',
    r'tracking-\w+', r'cursor-[a-z-]+', r'object-[a-z-]+', r'(?:top|bottom|left|right|inset)-\d+',
)
UTILITY = re.compile(r'^(?:[a-z0-9-]+:)*!?-?(?:' + '|'.join(UTILITY_PARTS) + r')$')
UTILITY_MINIMUM, UTILITY_SHARE = 8, 0.25  # distinct utility class names, and their share of all class names
MODULE_FORMS = (
    ('Name_local__hash', re.compile(r'^[A-Za-z][A-Za-z0-9]*_[\w-]+__[A-Za-z0-9_-]{5}$')),
    ('_local_hash_n', re.compile(r'^_[A-Za-z][\w-]*_[a-z0-9]{5,6}_\d+$')),
)
MEDIA_FEATURES = ('prefers-color-scheme', 'prefers-reduced-motion', 'prefers-contrast', 'forced-colors', 'hover',
                  'pointer', 'orientation', 'print')


class Signature(NamedTuple):
    name: str
    classes: re.Pattern
    style_attributes: tuple[str, ...] = ()
    style_id: re.Pattern | None = None


CSS_IN_JS = (
    Signature('Emotion', re.compile(r'^css-(?=[a-z]*\d)[a-z0-9]+(?:-[\w-]+)?$'), ('data-emotion',)),
    Signature('styled-components', re.compile(r'^sc-[A-Za-z0-9]{5,8}(?:-\d+)?$'), ('data-styled', 'data-styled-version')),
    Signature('JSS', re.compile(r'^(?:jss\d+|makeStyles-[\w-]+-\d+)$'), ('data-jss',)),
    Signature('styled-jsx', re.compile(r'^jsx-\d{5,}$'), (), re.compile(r'^__jsx-\d+$')),
    Signature('Stitches', re.compile(r'^c-[A-Za-z]{4,8}(?:-[A-Za-z]{4,8})*-css$'), ('data-stitches',)),
)


class Library(NamedTuple):
    name: str
    marker: re.Pattern
    minimum: int = 1  # distinct markers before the library counts as present
    attribute: bool = False  # the marker names an attribute, not a class


BOOTSTRAP = re.compile(
    r'^(?:btn(?:-[a-z-]+)?|navbar(?:-[a-z-]+)?|col-(?:(?:sm|md|lg|xl|xxl)-)?\d{1,2}|form-control|form-group|nav-(?:link|item)'
    r'|modal-(?:dialog|content|header|body|footer)|dropdown-(?:menu|item|toggle)|container-fluid|card-(?:body|title|text|header|footer)'
    r'|alert-(?:primary|secondary|success|danger|warning|info|light|dark))$')
LIBRARIES = (
    Library('Material UI', re.compile(r'^Mui[A-Z]')), Library('Chakra UI', re.compile(r'^chakra-')),
    Library('Ant Design', re.compile(r'^ant-')), Library('Mantine', re.compile(r'^mantine-')),
    Library('Bootstrap', BOOTSTRAP, 3), Library('Material Design Components', re.compile(r'^mdc-')),
    Library('Angular Material', re.compile(r'^mat-(?:mdc-)?[a-z]')), Library('Element Plus', re.compile(r'^el-[a-z]')),
    Library('Vuetify', re.compile(r'^v-(?:btn|card|app|toolbar|list|row|col|container|sheet|icon|input|text-field|select|main)\b')),
    Library('Quasar', re.compile(r'^q-(?:btn|card|page|layout|header|footer|drawer|toolbar|input|select)\b')),
    Library('PrimeReact / PrimeNG', re.compile(r'^p-(?:button|inputtext|datatable|dropdown|dialog|component|card|menubar)\b')),
    Library('Fluent UI', re.compile(r'^(?:fui-[A-Z]|ms-[A-Z])')),
    Library('Radix UI', re.compile(r'^data-radix-'), attribute=True),
    Library('Headless UI', re.compile(r'^data-headlessui-'), attribute=True),
    Library('Reach UI', re.compile(r'^data-reach-'), attribute=True),
)


class IconSet(NamedTuple):
    name: str
    classes: re.Pattern
    font: re.Pattern  # the @font-face family an icon font of this set declares
    svg: bool = False  # drawn as inline SVG, no font


NO_FONT = re.compile(r'(?!)')
ICON_SETS = (
    IconSet('Font Awesome', re.compile(r'^(?:fa[srlbdt]?|fa-[a-z0-9-]+)$'), re.compile(r'font ?awesome', re.I)),
    IconSet('Material Icons', re.compile(r'^material-(?:icons|symbols)(?:-[a-z]+)?$'), re.compile(r'material (?:icons|symbols)', re.I)),
    IconSet('Bootstrap Icons', re.compile(r'^bi(?:-[a-z0-9-]+)?$'), re.compile(r'bootstrap-icons', re.I)),
    IconSet('Remix Icon', re.compile(r'^ri-[a-z0-9-]+$'), re.compile(r'remixicon', re.I)),
    IconSet('Boxicons', re.compile(r'^(?:bx[sl]?|bx-[a-z0-9-]+)$'), re.compile(r'boxicons', re.I)),
    IconSet('Ionicons', re.compile(r'^(?:ionicons|ion-[a-z-]+)$'), re.compile(r'ionicons', re.I)),
    IconSet('Glyphicons', re.compile(r'^glyphicon(?:-[a-z-]+)?$'), re.compile(r'glyphicons', re.I)),
    IconSet('Lucide', re.compile(r'^lucide(?:-[a-z0-9-]+)?$'), NO_FONT, svg=True),
    IconSet('Feather', re.compile(r'^feather(?:-[a-z-]+)?$'), NO_FONT, svg=True),
)
DESIGN_CATEGORIES = {'UI frameworks', 'CSS frameworks', 'Font scripts'}  # webappanalyzer categories this answer reads
MARKUP_SOURCE = {'load': 'first', 'file': 'rendered.html'}


class Markup(HTMLParser):
    """The class names and style tags of a rendered page; script text is not markup and never reaches it."""

    def __init__(self):
        super().__init__()
        self.classes: dict[str, None] = {}
        self.style_tags: list[dict] = []
        self.style_text: list[str] = []
        self.in_style = False
        self.data_attributes: dict[str, None] = {}
        self.svg: Counter = Counter()

    def handle_starttag(self, tag, attrs):
        attributes = {name.lower(): value or '' for name, value in attrs}
        if tag in ('svg', 'symbol', 'use'):
            self.svg[tag] += 1
            reference = attributes.get('href') or attributes.get('xlink:href') or ''
            if tag == 'use' and reference and not reference.startswith('#'):
                self.svg['external'] += 1
        self.data_attributes.update(dict.fromkeys(name for name in attributes if name.startswith('data-')))
        self.classes.update(dict.fromkeys(attributes.get('class', '').split()))
        if tag == 'style':
            self.in_style = True
            self.style_tags.append(attributes)
            self.style_text.append('')

    def handle_endtag(self, tag):
        if tag == 'style':
            self.in_style = False

    def handle_data(self, data):
        if self.in_style:
            self.style_text[-1] += data


def analyze(page: dict, capture: dict, evidence) -> None:
    design = evidence.state(QUESTION, Design)
    design.add_page(page, capture)
    evidence.replace(QUESTION, KINDS, framework_items(evidence) + design.items())


class Scale:
    """The lengths declarations of one purpose use, as written, each with how often."""

    def __init__(self):
        self.uses: Counter = Counter()
        self.fluid = self.variables = 0
        self.source: dict | None = None

    def add(self, value: str, where: dict, first_only: bool = False) -> None:
        if FLUID.search(value):
            self.fluid += 1
            return
        found = [f'{float(number):g}{unit.lower()}' for number, unit in LENGTH.findall(value) if float(number)]
        if not found and 'var(' in value:
            self.variables += 1
        for length in found[:1] if first_only else found:
            self.uses[length] += 1
            self.source = self.source or where

    def steps(self, noun: str) -> str:
        shown = sorted((length for length, _ in self.uses.most_common(LIST_LIMIT)), key=in_pixels)
        more = f' (the {LIST_LIMIT} most used)' if len(self.uses) > LIST_LIMIT else ''
        return f'{plural(len(self.uses), noun)}{more}: {", ".join(shown)}'

    def flags(self) -> dict:
        ranked = sorted(self.uses.items(), key=lambda pair: (-pair[1], in_pixels(pair[0])))
        return {'most-used': [f'{length} x{count}' for length, count in ranked[:LIST_LIMIT]],
                'fluid': self.fluid or None, 'through-variables': self.variables or None}

    def on_grid(self, step: int) -> str:
        fitting = sum(count for length, count in self.uses.items() if abs(in_pixels(length) % step) < 0.01)
        return f'{fitting} of {sum(self.uses.values())} uses'


class Design:
    """What the run's pages have shown so far; each stylesheet counts once, however many pages load it."""

    def __init__(self):
        self.seen: set[str] = set()
        self.tokens: dict[str, dict] = {}
        self.used: set[str] = set()
        self.themes: list[str] = []
        self.colors: Counter = Counter()
        self.color_format: dict[str, str] = {}
        self.token_colors: set[str] = set()
        self.palette_source: dict | None = None
        self.widths: dict[str, set[str]] = {'min': set(), 'max': set()}
        self.width_queries = 0
        self.width_source: dict | None = None
        self.media: Counter = Counter()
        self.media_source: dict | None = None
        self.svg: Counter = Counter()  # the most of each on any one page: pages share their header icons
        self.style_files: dict[str, int] = {}
        self.inline_blocks = 0
        self.type_scale, self.spacing_scale = Scale(), Scale()
        self.faces: list[dict] = []
        self.font_files: dict[str, dict] = {}
        self.stacks: Counter = Counter()
        self.own_site = ''
        self.classes: dict[str, None] = {}
        self.data_attributes: dict[str, None] = {}
        self.style_tags: list[dict] = []

    def add_page(self, page: dict, capture: dict) -> None:
        entries = (capture.get('har') or {}).get('log', {}).get('entries', [])
        self.own_site = self.own_site or site(urlsplit(page.get('final_url') or page['url']).hostname or '')
        for entry in entries:
            content = entry['response'].get('content', {})
            address = entry['request']['url']
            if entry.get('_resourceType') == 'Stylesheet' or content.get('mimeType', '').startswith('text/css'):
                self.add_sheet(stylesheet_text(content), source(entry), address, address)
                self.style_files[address] = content.get('size') or len(content.get('text') or '')
            elif is_font(entry):
                self.font_files.setdefault(without_query(address), {'address': address, 'source': source(entry),
                                                                    'size': content.get('size') or 0})
        self.add_markup(capture.get('rendered') or '', page.get('final_url') or page['url'])

    def add_markup(self, rendered: str, address: str) -> None:
        markup = Markup()
        markup.feed(rendered)
        self.classes.update(markup.classes)
        self.data_attributes.update(markup.data_attributes)
        self.svg |= markup.svg
        self.inline_blocks = max(self.inline_blocks, len(markup.style_tags))
        self.style_tags += markup.style_tags
        for text in markup.style_text:
            self.add_sheet(text, MARKUP_SOURCE, 'inline:' + hashlib.sha1(text.encode()).hexdigest(), address)

    def add_sheet(self, text: str | None, where: dict, key: str, base: str) -> None:
        if not text or key in self.seen:
            return
        self.seen.add(key)
        for rule in css.rules(text):
            self.add_rule(rule, where, base)

    def add_rule(self, rule: css.Rule, where: dict, base: str) -> None:
        if rule.selector.startswith(('@media', '@container')):
            self.add_query(rule.selector, where)
        elif rule.selector == '@font-face':
            self.add_face(rule, where, base)
        theme = theme_of(rule)
        for name, value in rule.declarations:
            self.used.update(VAR_USE.findall(value))
            if not name.startswith(INTERNAL_TOKENS):
                self.add_colors(name, value, where)
            if rule.selector != '@font-face' and not name.startswith(INTERNAL_TOKENS):
                self.add_lengths(name, value, where)
            if name == 'font-family' and rule.selector != '@font-face':
                self.stacks[shorten(' '.join(value.replace('!important', '').split()))] += 1
            if name.startswith('--'):
                token = self.tokens.setdefault(name, {'declared': 0, 'source': where})
                token['declared'] += 1
                if theme and not name.startswith(INTERNAL_TOKENS) and theme not in self.themes:
                    self.themes.append(theme)

    def add_lengths(self, name: str, value: str, where: dict) -> None:
        """A font size or a spacing a declaration sets, in its own words or as a token named for it."""
        token = name.startswith('--')
        if name == 'font-size' or token and SIZE_TOKEN.search(name):
            self.type_scale.add(value, where, first_only=True)
        elif name == 'font' and (shorthand := LENGTH.search(value)):
            self.type_scale.add(shorthand.group(), where, first_only=True)
        elif SPACING.fullmatch(name) or token and SPACE_TOKEN.search(name):
            self.spacing_scale.add(value, where)

    def add_colors(self, name: str, value: str, where: dict) -> None:
        for found in COLOR.finditer(QUOTED_OR_URL.sub(' ', value)):
            key, notation = color_key(found)
            self.colors[key] += 1
            self.color_format.setdefault(key, notation)
            self.palette_source = self.palette_source or where
            if name.startswith('--'):
                self.token_colors.add(key)

    def add_query(self, prelude: str, where: dict) -> None:
        if prelude.startswith('@container'):
            self.media['container-queries'] += 1
            self.media_source = self.media_source or where
            return
        found_width = False
        for match in WIDTH.finditer(prelude):
            bound, number, unit, comparison, number2, unit2, number3, unit3, comparison3 = match.groups()
            if comparison3:  # `768px <= width` reads the other way round
                bound = 'max' if comparison3.startswith('>') else 'min'
                number, unit = number3, unit3
            elif comparison:
                bound = 'min' if comparison.startswith('>') else 'max'
                number, unit = number2, unit2
            self.widths[bound.lower()].add(pixels(number, unit))
            found_width = True
        if found_width:
            self.width_queries += 1
            self.width_source = self.width_source or where
        for feature in MEDIA_FEATURES:
            if re.search(rf'(?<![\w-]){feature}(?![\w-])', prelude):
                self.media[feature] += 1
                self.media_source = self.media_source or where

    def add_face(self, rule: css.Rule, where: dict, base: str) -> None:
        declared = dict(rule.declarations)
        sources = css.split_top(declared.get('src', ''), ',')
        addresses = [urljoin(base, FONT_URL.search(part).group(2)) for part in sources if FONT_URL.search(part)]
        formats = [(FONT_FORMAT.search(part) or FONT_FILE.search(address.split('?')[0]) or [None, None])[1]
                   for part, address in zip(sources, addresses)]
        self.faces.append({
            'family': declared.get('font-family', '').strip('\'" ') or 'unnamed', 'source': where,
            'weight': declared.get('font-weight', '400'), 'display': declared.get('font-display'),
            'formats': [f.lower() for f in formats if f], 'subset': 'unicode-range' in declared,
            'local': not addresses and 'local(' in declared.get('src', ''),
            'addresses': [a for a in addresses if not a.startswith('data:')]})

    def items(self) -> list[dict]:
        return (self.approach_items() + self.library_items() + self.token_items() + self.palette_items() + self.scale_items()
                + self.breakpoint_items() + self.font_items() + self.icon_items() + self.stylesheet_items())

    def scale_items(self) -> list[dict]:
        items = []
        if self.type_scale.uses:
            items.append(item('type-scale', 'font-size', self.type_scale.steps('size'), self.type_scale.source,
                              self.type_scale.flags()))
        if self.spacing_scale.uses:
            items.append(item('spacing-scale', 'spacing', self.spacing_scale.steps('length'), self.spacing_scale.source,
                              {**self.spacing_scale.flags(), 'on-4px-grid': self.spacing_scale.on_grid(4),
                               'on-8px-grid': self.spacing_scale.on_grid(8)}))
        return items

    def icon_items(self) -> list[dict]:
        items = []
        for icons in ICON_SETS:
            names = [name for name in self.classes if icons.classes.match(name)]
            font = next((face['family'] for face in self.faces if icons.font.search(face['family'])), None)
            if names or font:
                items.append(item('icon-set', icons.name, plural(len(names), 'class name') if names
                                  else 'icon font, no class names on the page', MARKUP_SOURCE if names else None, {
                                      'font': font, 'delivery': 'inline SVG' if icons.svg else None,
                                      'examples': names[:3] or None}))
        if self.svg['svg']:
            items.append(item('icon-set', 'inline SVG', plural(self.svg['svg'], 'svg element'), MARKUP_SOURCE))
        if self.svg['symbol'] or self.svg['use']:
            external = f" ({self.svg['external']} external)" if self.svg['external'] else ''
            items.append(item('icon-set', 'SVG sprite', f"{plural(self.svg['symbol'], 'symbol')}, "
                              f"{plural(self.svg['use'], 'use')}{external}", MARKUP_SOURCE))
        return items

    def stylesheet_items(self) -> list[dict]:
        if not self.style_files and not self.inline_blocks:
            return []
        return [item('stylesheets', 'css', f'{plural(len(self.style_files), "file")}, '
                     f'{sum(self.style_files.values())} bytes', None, {'inline-blocks': self.inline_blocks or None})]

    def library_items(self) -> list[dict]:
        found = []
        for library in LIBRARIES:
            names = [name for name in (self.data_attributes if library.attribute else self.classes)
                     if library.marker.match(name)]
            if len(names) >= library.minimum:
                found.append(item('component-library', library.name,
                                  plural(len(names), 'attribute' if library.attribute else 'class name'),
                                  MARKUP_SOURCE, {'examples': names[:3]}))
        return sorted(found, key=lambda each: (-int(each['value'].split()[0]), each['name']))

    def approach_items(self) -> list[dict]:
        names = list(self.classes)
        items = []
        utilities = [name for name in names if UTILITY.match(name)]
        if len(utilities) >= UTILITY_MINIMUM and len(utilities) / len(names) >= UTILITY_SHARE:
            items.append(item('css-approach', 'utility classes',
                              f'{len(utilities)} utility classes ({len(utilities) * 100 // len(names)}% of '
                              f'{len(names)} class names)', MARKUP_SOURCE, {
                                  'variants': sum(':' in name for name in utilities),
                                  'arbitrary-values': sum('[' in name for name in utilities),
                                  'examples': utilities[:PALETTE_TOP]}))
        hashed = {form: [name for name in names if pattern.match(name)] for form, pattern in MODULE_FORMS}
        if any(hashed.values()):
            every = [name for found in hashed.values() for name in found]
            forms = sorted((f'{form} x{len(found)}' for form, found in hashed.items() if found),
                           key=lambda text: -int(text.rsplit('x', 1)[1]))
            items.append(item('css-approach', 'CSS modules', plural(len(every), 'hashed class name'), MARKUP_SOURCE,
                              {'forms': forms, 'examples': every[:3]}))
        for signature in CSS_IN_JS:
            classes = [name for name in names if signature.classes.match(name)]
            tags = sum(any(tag.get(attribute) is not None for attribute in signature.style_attributes)
                       or bool(signature.style_id and signature.style_id.match(tag.get('id', '')))
                       for tag in self.style_tags)
            if classes or tags:
                found = ([plural(len(classes), 'class name')] if classes else []) + (
                    [plural(tags, 'style tag')] if tags else [])
                items.append(item('css-approach', f'CSS-in-JS ({signature.name})', ', '.join(found), MARKUP_SOURCE,
                                  {'examples': classes[:3] or None}))
        if names and not items and not self.library_items():
            items.append(item('css-approach', 'plain class names', f'{len(names)} class names, no utility, module '
                              'or CSS-in-JS signature', MARKUP_SOURCE))
        return items

    def font_items(self) -> list[dict]:
        families: dict[str, list[dict]] = {}
        for face in self.faces:
            families.setdefault(face['family'], []).append(face)
        items, declared = [], set()
        for family, faces in families.items():
            loaded = {}
            for face in faces:
                for address in face['addresses']:
                    declared.add(without_query(address))
                    if without_query(address) in self.font_files:
                        loaded[without_query(address)] = self.font_files[without_query(address)]
            hosts = {urlsplit(a).hostname or '' for face in faces for a in face['addresses']}
            weights = unique(face['weight'] for face in faces)
            items.append(item('font', family, plural(len(faces), 'face'), faces[0]['source'], {
                'weights': weights, 'formats': unique(f for face in faces for f in face['formats']) or None,
                'local': True if all(face['local'] for face in faces) else None,
                'display': unique(face['display'] for face in faces if face['display']) or None,
                'subsets': sum(face['subset'] for face in faces) or None,
                'files': [base_name(address) for address in loaded] or None,
                'loaded': False if not loaded and any(face['addresses'] for face in faces) else None, 'bytes': sum(f['size'] for f in loaded.values()) or None,
                'host': self.hosts_label(hosts)}))
        for key, found in self.font_files.items():
            if key not in declared:
                host = urlsplit(key).hostname or ''
                items.append(item('font-file', base_name(key), f"{'first-party' if self.same_site(host) else host}, "
                                  f"{found['size']} bytes", found['source']))
        if self.stacks:
            ranked = self.stacks.most_common(LIST_LIMIT)
            items.append(item('font-stack', 'font-family', ranked[0][0], None,
                              {'stacks': [f'{stack} x{count}' for stack, count in ranked[:PALETTE_TOP]]}))
        return items

    def hosts_label(self, hosts: set[str]) -> str | None:
        """`first-party` when every host is the page's own site, else the other hosts' names."""
        others = sorted(host for host in hosts if not self.same_site(host))
        return (', '.join(others) or 'first-party') if hosts else None

    def same_site(self, host: str) -> bool:
        return site(host) == self.own_site

    def palette_items(self) -> list[dict]:
        if not self.colors:
            return []
        formats = Counter(self.color_format.values())
        order = [notation for notation in ('hex', 'rgb', 'hsl') if notation in formats]
        order += sorted(notation for notation in formats if notation not in order)
        top = [f'{key} x{count}' for key, count in self.colors.most_common(PALETTE_TOP)]
        return [item('palette', 'colors', f'{len(self.colors)} distinct colors', self.palette_source, {
            'formats': ', '.join(f'{notation} {formats[notation]}' for notation in order),
            'in-tokens': len(self.token_colors), 'top': top})]

    def breakpoint_items(self) -> list[dict]:
        items = []
        every = self.widths['min'] | self.widths['max']
        if every:
            items.append(item('breakpoints', 'media queries', ', '.join(sorted(every, key=pixel_key)[:LIST_LIMIT]),
                              self.width_source, {'min-width': sorted(self.widths['min'], key=pixel_key)[:LIST_LIMIT],
                                                  'max-width': sorted(self.widths['max'], key=pixel_key)[:LIST_LIMIT]
                                                  or None, 'queries': self.width_queries}))
        for feature, count in self.media.items():
            items.append(item('media-feature', feature, plural(count, 'rule'), self.media_source))
        return items

    def token_items(self) -> list[dict]:
        own = {name: token for name, token in self.tokens.items() if not name.startswith(INTERNAL_TOKENS)}
        if not own and not self.tokens:
            return []
        groups: dict[str, list[str]] = {}
        for name in own:
            groups.setdefault(name[2:].split('-', 1)[0], []).append(name)
        grouped = {prefix: names for prefix, names in groups.items() if len(names) > 1}
        declarations = sum(token['declared'] for token in own.values())
        undeclared = {name for name in self.used if name not in self.tokens}
        first = next(iter(own.values()), next(iter(self.tokens.values())))['source']
        items = [item('token', 'custom properties', f'{len(own)} tokens ({declarations} declarations), '
                      f'{len(self.used & set(own))} used', first, {
                          'framework-internal': len(self.tokens) - len(own) or None,
                          'ungrouped': sum(len(names) for names in groups.values()) - sum(map(len, grouped.values())),
                          'undeclared-uses': len(undeclared) or None, 'groups': len(grouped), 'themes': self.themes[:LIST_LIMIT] or None})]
        for prefix, names in sorted(grouped.items(), key=lambda pair: (-len(pair[1]), pair[0]))[:GROUP_LIMIT]:
            items.append(item('token', f'--{prefix}-*', f'{len(names)} tokens', own[names[0]]['source'], {
                'names': sorted(names)[:LIST_LIMIT], 'used': len(self.used & set(names))}))
        return items


def framework_items(evidence) -> list[dict]:
    """The technologies the stack answer found in this answer's categories, by name; their signals stay there."""
    return [item('framework', found['name'], found['value'], found.get('source'), {
        'categories': found['flags']['categories'], 'confidence': found['flags']['confidence'],
        'in': 'stack-and-hosting'})
        for found in evidence.items['stack-and-hosting']
        if found['kind'] == 'technology' and DESIGN_CATEGORIES & set(found['flags']['categories'])]


def item(kind: str, name: str, value, where: dict | None, flags: dict | None = None) -> dict:
    flags = {key: found for key, found in (flags or {}).items() if found is not None}
    return {'kind': kind, 'name': name, 'present': True, 'value': value, 'flags': flags or None, 'source': where}


def is_font(entry: dict) -> bool:
    mime = entry['response'].get('content', {}).get('mimeType', '').lower()
    return (entry.get('_resourceType') == 'Font' or mime.startswith(FONT_MIME)
            or bool(FONT_FILE.search(urlsplit(entry['request']['url']).path)))


def without_query(address: str) -> str:
    parts = urlsplit(address)
    return f'{parts.scheme}://{parts.netloc}{parts.path}'


def base_name(address: str) -> str:
    return unquote(urlsplit(address).path.rsplit('/', 1)[-1])[:80]


def unique(values) -> list:
    return list(dict.fromkeys(values))


def color_key(found: re.Match) -> tuple[str, str]:
    """A color as one comparable string, and the notation it was written in: #0a5 and rgb(0, 170, 85) agree."""
    text = found.group().lower()
    if text.startswith('#'):
        digits = text[1:]
        if len(digits) in (3, 4):
            digits = ''.join(digit * 2 for digit in digits)
        if len(digits) == 8 and digits.endswith('ff'):
            digits = digits[:6]
        return '#' + digits, 'hex'
    function = found.group(1).lower()
    compact = re.sub(r'\s+', '', text)
    numbers = re.fullmatch(r'rgba?\((\d{1,3}),(\d{1,3}),(\d{1,3})(?:,1(?:\.0+)?)?\)', compact)
    if numbers and all(int(n) < 256 for n in numbers.groups()):
        return '#' + ''.join(f'{int(n):02x}' for n in numbers.groups()), 'rgb'
    return compact, {'rgba': 'rgb', 'hsla': 'hsl'}.get(function, function)


def pixels(number: str, unit: str) -> str:
    value = float(number) * (16 if unit.lower() in ('em', 'rem') else 1)
    return f'{value:g}px'


def in_pixels(length: str) -> float:
    number, unit = LENGTH.fullmatch(length).groups()
    return float(number) * PIXELS_PER[unit]


def pixel_key(width: str) -> float:
    return float(width[:-2])


def shorten(text: str, limit: int = 100) -> str:
    return text if len(text) <= limit else text[:limit - 1] + '…'


def plural(count: int, noun: str) -> str:
    return f'{count} {noun}' if count == 1 else f'{count} {noun}s'


def theme_of(rule: css.Rule) -> str | None:
    """What a rule redefining tokens is for, when it is not the base: a selector (`.dark`), or a color-scheme query."""
    scheme = next((c for c in rule.context if re.search(r'prefers-(color-scheme|contrast)', c)), None)
    if scheme:
        return re.search(r'prefers-(?:color-scheme|contrast)\s*:\s*[\w-]+', scheme).group()
    selector = rule.selector
    if (selector and not selector.startswith('@') and selector not in ROOT_SELECTORS and not rule.context
            and THEME_WORDS.search(selector)):
        return selector[:60]
    return None


def stylesheet_text(content: dict) -> str | None:
    text = content.get('text')
    if text and content.get('encoding') == 'base64':
        try:
            return base64.b64decode(text).decode('utf-8', 'replace')
        except ValueError:
            return None
    return text
