"""A small CSS reader: each rule with the at-rules around it and its declarations.

It reads enough to count tokens, colors, breakpoints and font faces; it does not validate. Quoted
strings and parentheses (a `url(data:...;base64,...)` holds semicolons) never end a declaration or open a block.
"""
from __future__ import annotations

import re
from typing import Iterator, NamedTuple

COMMENT = re.compile(r'/\*.*?\*/', re.S)
SPECIAL = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[{}();]', re.S)
MAX_CHARS = 3_000_000  # a stylesheet beyond this is read only as far as this


class Rule(NamedTuple):
    context: tuple[str, ...]  # the at-rules around it, outermost first: ('@media (min-width: 640px)',)
    selector: str  # the prelude: `.card`, or `@font-face` for an at-rule that holds declarations
    declarations: tuple[tuple[str, str], ...]


def rules(css: str) -> Iterator[Rule]:
    """Every block of the stylesheet, innermost first as each closes; a container holds no declarations itself."""
    css = COMMENT.sub('', css[:MAX_CHARS])
    frames: list[list] = [['', []]]  # [prelude, declaration chunks]
    depth = start = 0
    for found in SPECIAL.finditer(css):
        token = found.group()
        if token[0] in '"\'':
            continue
        if token == '(':
            depth += 1
        elif token == ')':
            depth = max(0, depth - 1)
        elif depth:
            continue
        elif token == '{':
            head, _, prelude = css[start:found.start()].rpartition(';')  # text before the last `;` is the parent's
            if head.strip():
                frames[-1][1].append(head)
            frames.append([' '.join(prelude.split()), []])
            start = found.end()
        elif token == '}':
            tail = css[start:found.start()]
            if tail.strip():
                frames[-1][1].append(tail)
            start = found.end()
            if len(frames) > 1:
                prelude, chunks = frames.pop()
                yield Rule(tuple(frame[0] for frame in frames[1:]), prelude, tuple(declarations(';'.join(chunks))))
        elif token == ';' and len(frames) == 1:  # @import, @charset
            start = found.end()


def declarations(text: str) -> Iterator[tuple[str, str]]:
    for part in split_top(text, ';'):
        name, colon, value = part.partition(':')
        if colon and name.strip():
            name = name.strip()
            yield (name if name.startswith('--') else name.lower()), value.strip()


def split_top(text: str, separator: str) -> list[str]:
    """The text cut at a separator outside parentheses and quotes."""
    parts, depth, start = [], 0, 0
    for found in re.finditer(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[()]|' + re.escape(separator), text, re.S):
        token = found.group()
        if token == '(':
            depth += 1
        elif token == ')':
            depth = max(0, depth - 1)
        elif token == separator and not depth:
            parts.append(text[start:found.start()])
            start = found.end()
    parts.append(text[start:])
    return [part for part in parts if part.strip()]
