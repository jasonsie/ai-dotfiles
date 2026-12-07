"""Short windows of served code and markup around a text: numbered lines, with what looks like a secret removed.

Recovered code belongs to the site, so a call shows a few lines, and a minified line only the
characters around the match. Secrets are found over the whole script before anything is cut, so a
window's edge never leaves part of one. Code is no list of named values: what is removed is what is
assigned to a secret-sounding name, query values with such names, known key shapes, random-looking
strings, emails and passwords in addresses. It errs towards removing.
"""
from __future__ import annotations

import bisect
import re

from . import redact

MATCHES, LINES = 5, 40  # windows and code lines shown per call
CONTEXT, MOST_CONTEXT = 2, 10
SIDE = 120  # characters shown on each side of a match; a context line shows twice as many
DATA = 1000  # characters: a redacted run this long is data the code embeds, such as compressed WebAssembly
ENCODED = re.compile(r'[A-Za-z0-9+/_=-]+')

NAMES = (r'(?:token|secret|passw(?:or)?d|passphrase|api[-_]?key|access[-_]?key|auth|session|csrf|xsrf'
         r'|signature|credential|private[-_]?key|bearer|cookie)')
ASSIGNED = tuple(re.compile(pattern + r'[ \t]*+(?=["\'`])', re.I) for pattern in (
    NAMES + r'[\w$-]{0,40}+["\'`]?\]?[ \t]*+(?:[:=]{1,3}|!==?|\|\||\?\?)',  # token = "…", "Authorization": "…"
    r'[(\[][ \t]*+["\'`][\w$.-]{0,40}?' + NAMES + r'[\w$.-]{0,40}+["\'`][ \t]*+,'))  # set("token", "…")
BODY = {'"': re.compile(r'(?:[^"\\\n]++|\\.)*+'), "'": re.compile(r"(?:[^'\\\n]++|\\.)*+"),
        '`': re.compile(r'(?:[^`\\]++|\\.)*+')}  # a string's text up to its closing quote
CLOSING = ('+', ')', ';', ',', ']', '}', '.')  # what follows a quote that closed a string, not opened one
EXPRESSION = re.compile(r'\$\{[^{}]*\}|\b(?:Bearer|Basic|Token)\b|\s', re.I)
ADDRESS = re.compile(r'(?:https?://|\.{0,2}/)[\w./~:%-]*')
PARAMETER = re.compile(r'[?&#"\'`]([\w.\[\]-]{1,60}+)=(?!\$\{)([^&#"\'`\s\\<>]++)')
RUN = r'[A-Za-z0-9+/_-]'
QUOTED_RUN = re.compile(rf'(?<=["\'`])(?!\.{{0,2}}/)({RUN}{{20,}}+={{0,2}})(?=["\'`])')
PATH_START = re.compile(r'[a-z]{2,}+(?:[-_][a-z]++)*+/')  # reference/errors/…: a path, where base64 is not
LONG_RUN = re.compile(r'(?<![A-Za-z0-9+_-])([A-Za-z0-9+_-]{32,}+)')
SHAPES = tuple(re.compile(pattern) for pattern in (
    r'eyJ[\w-]{4,}+\.[\w-]{4,}+\.[\w-]*+',  # a JSON Web Token
    r'(?<![A-Za-z0-9])(?:(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{8,}+|sk-[\w-]{20,}+|gh[pousr]_[A-Za-z0-9]{20,}+'
    r'|github_pat_\w{20,}+|xox[abprs]-[\w-]{10,}+|AKIA[0-9A-Z]{16}|AIza[\w-]{30,}+|ya29\.[\w-]{20,}+'
    r'|SG\.[\w-]{16,}+\.[\w-]{16,}+)',
    r'-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]{0,5000}?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)',
    r'(?<![\w.+-])[\w.+-]{1,64}+@(?:[\w-]{1,63}\.)+[A-Za-z]{2,}',  # an email address
    r'(?<=//)[\w.~%+-]{1,100}+:[\w.~%!$&*+,;=-]{1,200}+(?=@[\w\[])'))  # user:password in an address
SCHEME = re.compile(r'\b(?:Bearer|Basic)[ \t]+([A-Za-z0-9._~+/=-]{8,}+)')


def random_looking(run: str) -> bool:
    if re.fullmatch(r'[0-9a-fA-F]{32,}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', run):
        return True
    return all(any(map(kind, run)) for kind in (str.isdigit, str.isupper, str.islower))


def opaque(run: str) -> bool:
    """A quoted string that reads as a key or token rather than a word or a path."""
    if PATH_START.match(run):
        return any(len(part) >= 20 and random_looking(part) for part in run.split('/'))
    return random_looking(run)


def assigned(text: str):
    """The spans of strings assigned to, or passed beside, a secret-sounding name."""
    for name in (found for pattern in ASSIGNED for found in pattern.finditer(text)):
        start = name.end() + 1
        body = BODY[text[name.end()]].match(text, start)
        value = body[0] if body else ''
        if len(value) < 4 or value.startswith(CLOSING) or not EXPRESSION.sub('', value):
            continue  # nothing to hide: too short, a closing quote, or only an expression and a scheme
        if ADDRESS.fullmatch(value) and not any(len(part) >= 20 and random_looking(part) for part in value.split('/')):
            continue  # an endpoint, such as tokenUrl: "/oauth/token"
        yield start, start + len(value)


def secret_spans(text: str) -> list[tuple[int, int]]:
    found = list(assigned(text))
    found += [hit.span(2) for hit in PARAMETER.finditer(text) if redact.secret_param(hit.group(1))]
    found += [hit.span() for shape in SHAPES for hit in shape.finditer(text)]
    found += [hit.span(1) for hit in SCHEME.finditer(text) if not hit.group(1).isalpha()]
    found += [hit.span(1) for hit in QUOTED_RUN.finditer(text) if opaque(hit.group(1))]
    found += [hit.span(1) for hit in LONG_RUN.finditer(text)
              if random_looking(hit.group(1)) and sum(map(str.isdigit, hit.group(1))) >= 4]
    merged: list[tuple[int, int]] = []
    for start, end in sorted(found):
        if merged and start <= merged[-1][1]:
            merged[-1] = merged[-1][0], max(end, merged[-1][1])
        else:
            merged.append((start, end))
    return merged


def cut(text: str, start: int, end: int, spans: list[tuple[int, int]]) -> str:
    """text[start:end], each secret it touches replaced whole."""
    pieces, at = [], start
    for low, high in spans[max(bisect.bisect_left(spans, (start,)) - 1, 0):]:
        if low >= end:
            break
        if high > start:
            pieces += [text[at:max(at, low)], redact.SECRET]
            at = high
    pieces.append(text[at:end])
    return ''.join(pieces).rstrip('\r')


class Code:
    """One script's text, whose lines count from `first`."""

    def __init__(self, name: str, text: str, first: int = 1):
        self.name, self.text, self.first = name, text, first
        self.starts = [0] + [found.end() for found in re.finditer('\n', text) if found.end() < len(text)]

    def occurrences(self, wanted: str) -> list[int]:
        return [found.start() for found in re.finditer(re.escape(wanted), self.text)]

    def line(self, index: int) -> tuple[int, int]:
        end = self.starts[index + 1] - 1 if index + 1 < len(self.starts) else len(self.text.removesuffix('\n'))
        return self.starts[index], end


def holding(spans: list[tuple[int, int]], at: int) -> tuple[int, int] | None:
    index = bisect.bisect_right(spans, (at, float('inf'))) - 1
    return spans[index] if index >= 0 and at < spans[index][1] else None


def windows(scripts: list[Code], wanted: str, context: int,
            column: bool = True) -> tuple[int, int, list[str], list[str]]:
    """(times found, times not shown, the lines to print, notes on the matches inside embedded data)."""
    context = min(max(context, 0), MOST_CONTEXT)
    out: list[str] = []
    found = hidden = shown = printed = 0
    embedded: dict[tuple[str, int, int], int] = {}  # (script's line, characters of data) to matches inside
    for code in scripts:
        places = code.occurrences(wanted)
        found += len(places)
        spans = secret_spans(code.text) if places else []
        seen: list[tuple[int, int]] = []  # the stretches of this script already printed
        for at in places:
            if any(low <= at < high for low, high in seen):
                continue
            index = bisect.bisect_right(code.starts, at) - 1
            span = holding(spans, at)
            if span and span[1] - span[0] >= DATA and ENCODED.fullmatch(code.text, *span):
                key = (code.name, code.first + index, span[1] - span[0])
                embedded[key] = embedded.get(key, 0) + 1
                continue
            around = range(max(index - context, 0), min(index + context + 1, len(code.starts)))
            if shown == MATCHES or printed + len(around) > LINES:
                hidden += 1
                continue
            shown, printed = shown + 1, printed + len(around)
            across = at - code.starts[index]
            out.append(f'{code.name}: line {code.first + index}' + (f', column {across + 1}' if column else ''))
            width = len(str(code.first + around[-1]))
            for number in around:
                start, end = code.line(number)
                low = max(start, at - SIDE) if number == index else start
                high = min(end, at + min(len(wanted), SIDE) + SIDE if number == index else start + 2 * SIDE)
                seen.append((low, high))
                text = ('…' if low > start else '') + cut(code.text, low, high, spans) + ('…' if high < end else '')
                out.append(f"{'>' if number == index else ' '} {code.first + number:>{width}} | {text}")
    inside = sum(embedded.values())
    notes = [f"{'all of them' if count == found else f'{count} more'} lie inside {size:,} characters of encoded data "
             f'(line {line}), which stays redacted: bytes of that data, not names in the code'
             for (_, line, size), count in list(embedded.items())[:MATCHES]]
    if len(embedded) > MATCHES:
        notes.append(f'{inside} matches lie inside {len(embedded)} stretches of encoded data in all')
    return found, hidden, out, notes
