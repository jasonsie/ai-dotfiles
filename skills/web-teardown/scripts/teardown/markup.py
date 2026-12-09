"""The server's HTML as it may be quoted: its markup, without what the page carries as data.

Script and style bodies are emptied (the inline ones are searched on their own, state left out), and
so are the attribute values that carry a visitor's or a session's data, and what a form field holds:
an input's or an option's value, a textarea's content, an option's text. Every line keeps its number.
The quoting's own secret rules still run over what is left.
"""
from __future__ import annotations

import re

from . import redact

ATTRIBUTES = r'''(?:[^'">]++|"[^"]*+"|'[^']*+')*+'''
BODY = re.compile(rf'(<(script|style)\b{ATTRIBUTES}>)(.*?)(?=</\2\s*>|\Z)', re.I | re.S)
FIELD_TEXT = re.compile(rf'(<textarea\b{ATTRIBUTES}>)(.*?)(?=</textarea\s*>|\Z)'
                        rf'|(<option\b{ATTRIBUTES}>)(.*?)(?=</?(?:option|optgroup|select|datalist)\b|\Z)', re.I | re.S)
TAG = re.compile(rf'<[A-Za-z]{ATTRIBUTES}>')
ATTRIBUTE = re.compile(r'''(?<=[\s"'/])([^\s"'/<>=]++)(\s*+=\s*+)("[^"]*+"|'[^']*+'|[^\s"'>]++)''')
SECRET_NAME = re.compile(r'csrf|xsrf|token|nonce|secret|session|auth|passw|api[-_]?key|signature', re.I)
DATA_LIMIT = 200  # characters: a longer data- value that opens as JSON is the page's state


def quotable(html: str) -> str:
    emptied = BODY.sub(lambda found: found[1] + '\n' * found[3].count('\n'), html)
    emptied = FIELD_TEXT.sub(lambda found: (found[1] or found[3]) + '\n' * (found[2] or found[4] or '').count('\n'), emptied)
    return TAG.sub(lambda found: tag(found[0]), emptied)


def tag(text: str) -> str:
    name = re.match(r'<([\w-]*)', text)[1].lower()
    values = {found[1].lower(): found[3].strip('"\'') for found in ATTRIBUTE.finditer(text)}
    named_secret = any(SECRET_NAME.search(values.get(key, '')) for key in ('name', 'property', 'http-equiv', 'id'))

    def kept(found) -> str:
        attribute, equals, value = found[1].lower(), found[2], found[3]
        inner = value.strip('"\'')
        hidden = (SECRET_NAME.search(attribute)
                  or attribute == 'value' and (name == 'input' and values.get('type', '').lower() not in ('submit', 'button')
                                               or name == 'option'
                                               or named_secret)
                  or attribute == 'content' and named_secret
                  or attribute.startswith('data-') and inner.lstrip()[:1] in ('{', '[')
                  and (len(inner) > DATA_LIMIT or '"' in inner or '&quot;' in inner))
        if hidden and inner:
            return f'{found[1]}{equals}"{redact.SECRET}"' + '\n' * value.count('\n')
        return found[0].replace('&amp;', '&')  # so a query's secret-named parameter is seen as one

    return ATTRIBUTE.sub(kept, text)
