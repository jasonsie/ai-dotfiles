"""Bracketed text in served code, read without parsing it."""
from __future__ import annotations


def balanced(text: str, start: int, opening: str, closing: str) -> str:
    """The bracketed text from `start` (at an opening bracket) to its match, skipping strings."""
    depth, quote, escaped = 0, None, False
    for index in range(start, len(text)):
        char = text[index]
        if quote:
            escaped, quote = (not escaped and char == '\\'), (None if char == quote and not escaped else quote)
            continue
        if char in '"\'`':
            quote = char
        elif char == opening:
            depth += 1
        elif char == closing:
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    return text[start:]
