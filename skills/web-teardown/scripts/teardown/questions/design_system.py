"""Design system: what the pages' stylesheets and class names say about how the site is styled.

Per run, across pages: the design tokens (CSS custom properties, by group and count, never by
value), the colors, breakpoints and fonts the stylesheets declare, the CSS approach and component
libraries the rendered class names show, and the icon sets. Stylesheets come from the HAR; a page's
inline `<style>` blocks come from the rendered page. Evidence names and counts; it never copies CSS.
"""
from __future__ import annotations

import base64
from collections import Counter
import re

from .. import css, redact
from .security_headers import source

QUESTION = 'design-system'
KINDS = {'token', 'palette', 'breakpoints', 'media-feature', 'font', 'font-stack', 'font-file', 'css-approach',
         'component-library', 'icon-set', 'framework', 'stylesheets'}
LIST_LIMIT = 12  # names or examples kept in one cell
INTERNAL_TOKENS = '--tw-'  # Tailwind's per-utility plumbing, not the site's tokens
ROOT_SELECTORS = {':root', 'html', ':host', '*', 'body'}
VAR_USE = re.compile(r'var\(\s*(--[\w-]+)')
PALETTE_TOP = 5
COLOR = re.compile(r'#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b|\b(rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\([^()]*\)', re.I)
QUOTED_OR_URL = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|url\([^)]*\)', re.I)
WIDTH = re.compile(r'\(\s*(min|max)-width\s*:\s*([\d.]+)(px|em|rem)\s*\)'
                   r'|\(\s*width\s*(>=?|<=?)\s*([\d.]+)(px|em|rem)\s*\)'
                   r'|\(\s*([\d.]+)(px|em|rem)\s*(>=?|<=?)\s*width\s*\)', re.I)
MEDIA_FEATURES = ('prefers-color-scheme', 'prefers-reduced-motion', 'prefers-contrast', 'forced-colors', 'hover',
                  'pointer', 'orientation', 'print')


def analyze(page: dict, capture: dict, evidence) -> None:
    design = evidence.state(QUESTION, Design)
    design.add_page(page, capture)
    evidence.replace(QUESTION, KINDS, design.items())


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

    def add_page(self, page: dict, capture: dict) -> None:
        entries = (capture.get('har') or {}).get('log', {}).get('entries', [])
        for entry in entries:
            content = entry['response'].get('content', {})
            if entry.get('_resourceType') == 'Stylesheet' or content.get('mimeType', '').startswith('text/css'):
                self.add_sheet(stylesheet_text(content), source(entry), entry['request']['url'])

    def add_sheet(self, text: str | None, where: dict, key: str) -> None:
        if not text or key in self.seen:
            return
        self.seen.add(key)
        for rule in css.rules(text):
            self.add_rule(rule, where)

    def add_rule(self, rule: css.Rule, where: dict) -> None:
        if rule.selector.startswith(('@media', '@container')):
            self.add_query(rule.selector, where)
        theme = theme_of(rule)
        for name, value in rule.declarations:
            self.used.update(VAR_USE.findall(value))
            if not name.startswith(INTERNAL_TOKENS):
                self.add_colors(name, value, where)
            if name.startswith('--'):
                token = self.tokens.setdefault(name, {'declared': 0, 'source': where})
                token['declared'] += 1
                if theme and not name.startswith(INTERNAL_TOKENS) and theme not in self.themes:
                    self.themes.append(theme)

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

    def items(self) -> list[dict]:
        return self.token_items() + self.palette_items() + self.breakpoint_items()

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
                          'undeclared-uses': len(undeclared) or None, 'themes': self.themes[:LIST_LIMIT] or None})]
        for prefix, names in sorted(grouped.items(), key=lambda pair: (-len(pair[1]), pair[0])):
            items.append(item('token', f'--{prefix}-*', f'{len(names)} tokens', own[names[0]]['source'], {
                'names': sorted(names)[:LIST_LIMIT], 'used': len(self.used & set(names))}))
        return items


def item(kind: str, name: str, value, where: dict | None, flags: dict | None = None) -> dict:
    flags = {key: found for key, found in (flags or {}).items() if found is not None}
    return {'kind': kind, 'name': name, 'present': True, 'value': value, 'flags': flags or None, 'source': where}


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


def pixel_key(width: str) -> float:
    return float(width[:-2])


def plural(count: int, noun: str) -> str:
    return f'{count} {noun}' if count == 1 else f'{count} {noun}s'


def theme_of(rule: css.Rule) -> str | None:
    """What a rule redefining tokens is for, when it is not the base: a selector (`.dark`), or a color-scheme query."""
    scheme = next((c for c in rule.context if re.search(r'prefers-(color-scheme|contrast)', c)), None)
    if scheme:
        return re.search(r'prefers-(?:color-scheme|contrast)\s*:\s*[\w-]+', scheme).group()
    selector = rule.selector
    if selector and not selector.startswith('@') and selector not in ROOT_SELECTORS and not rule.context:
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
