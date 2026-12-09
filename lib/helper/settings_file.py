"""A settings file's text, changed key by key: every key not named stays as it was.

A key is a dotted path into JSON; in TOML it is a top-level key, or `table.key` inside that table, edited line by
line so the file's comments and layout stay. Shared by today's installer (lib/install/settings.py) and the helper.
"""
import json
import re
import tomllib

MISSING = object()


def parse_json(text):
    return json.loads(text) if text.strip() else {}


def without_comments(text):
    """`text` with `//` and `/* */` comments and trailing commas left out, string contents untouched. For reading a
    JSON file an app keeps comments in; what is written back never goes through it."""
    out, i, n = [], 0, len(text)
    while i < n:
        char = text[i]
        if char == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == '\\' else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith('//', i):
            while i < n and text[i] != '\n':
                i += 1
        elif text.startswith('/*', i):
            end = text.find('*/', i + 2)
            i = n if end == -1 else end + 2
        else:
            out.append(char)
            i += 1
    return re.sub(r',(\s*[}\]])', r'\1', ''.join(out))


def set_dotted(data, dotted, value):
    *parents, leaf = dotted.split('.')
    node = data
    for key in parents:
        if not isinstance(node.get(key), dict):
            node[key] = {}
        node = node[key]
    node[leaf] = value


def get_dotted(data, dotted):
    node = data
    for key in dotted.split('.'):
        if not isinstance(node, dict) or key not in node:
            return MISSING
        node = node[key]
    return node


def del_dotted(data, dotted):
    *parents, leaf = dotted.split('.')
    node = data
    for key in parents:
        node = node.get(key) if isinstance(node, dict) else None
    if isinstance(node, dict):
        node.pop(leaf, None)


def toml_value(value):
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(value)


def toml_section(lines, table):
    """The (start, end) line range of `table` ('' for the keys before the first table), or None when absent."""
    start = 0
    if table:
        header = re.compile(r'^\s*\[\s*' + re.escape(table) + r'\s*\]\s*(#.*)?$')
        starts = [i + 1 for i, line in enumerate(lines) if header.match(line)]
        if not starts:
            return None
        start = starts[0]
    end = next((i for i in range(start, len(lines)) if lines[i].lstrip().startswith('[')), len(lines))
    return start, end


def upsert_toml(lines, table, leaf, value):
    """The lines with `leaf = value` set in `table`, which is added at the end when absent."""
    line = f'{leaf} = {toml_value(value)}\n'
    section = toml_section(lines, table)
    if section is None:
        if lines and not lines[-1].endswith('\n'):
            lines[-1] += '\n'
        return lines + (['\n'] if lines else []) + [f'[{table}]\n', line]
    start, end = section
    pattern = re.compile(rf'^\s*{re.escape(leaf)}\s*=')
    index = next((i for i in range(start, end) if pattern.match(lines[i])), None)
    if index is not None:
        lines[index] = line
        return lines
    body = lines[start:end]
    while body and not body[-1].strip():
        body.pop()
    if body and not body[-1].endswith('\n'):
        body[-1] += '\n'
    body.append(line)
    if end < len(lines):
        body.append('\n')
    return lines[:start] + body + lines[end:]


def merge_toml(text, keys):
    """Upsert each key: a plain key before the first table, `table.key` inside that table; other tables untouched."""
    tomllib.loads(text)
    lines = text.splitlines(keepends=True)
    for key, value in keys.items():
        table, _, leaf = key.rpartition('.')
        if '.' in table:
            raise ValueError(f'TOML keys are top-level or one table deep: {key}')
        lines = upsert_toml(lines, table, leaf, value)
    result = ''.join(lines)
    parsed = tomllib.loads(result)
    for key, value in keys.items():
        if get_dotted(parsed, key) != value:
            raise ValueError(f'TOML key did not round-trip: {key}')
    return result


def drop_toml(text, keys):
    """The TOML without the lines that set `keys`; a value spanning lines fails the round trip and is refused."""
    lines = text.splitlines(keepends=True)
    for key in keys:
        table, _, leaf = key.rpartition('.')
        section = toml_section(lines, table)
        if section is None:
            continue
        start, end = section
        pattern = re.compile(rf'^\s*{re.escape(leaf)}\s*=')
        lines = [line for i, line in enumerate(lines) if not (start <= i < end and pattern.match(line))]
    result = ''.join(lines)
    parsed = tomllib.loads(result)
    for key in keys:
        if get_dotted(parsed, key) is not MISSING:
            raise ValueError(f'TOML key could not be removed: {key}')
    return result


def set_toml_table(text, table, entry):
    """The TOML with `[table]` holding exactly `entry`: the table taken out where it was, then added at the end."""
    lines = without_table(text.splitlines(keepends=True), table)
    if lines and not lines[-1].endswith('\n'):
        lines[-1] += '\n'
    lines += ['\n'] if lines else []
    lines += [f'[{table}]\n', *(f'{key} = {toml_value(value)}\n' for key, value in entry.items())]
    result = ''.join(lines)
    if get_dotted(tomllib.loads(result), table) != entry:
        raise ValueError(f'TOML table did not round-trip: {table}')
    return result


def drop_toml_table(text, table):
    """The TOML without `[table]`; a table holding one of its own fails the round trip and is refused."""
    result = ''.join(without_table(text.splitlines(keepends=True), table))
    if get_dotted(tomllib.loads(result), table) is not MISSING:
        raise ValueError(f'TOML table could not be removed: {table}')
    return result


def without_table(lines, table):
    section = toml_section(lines, table)
    if section is None:
        return lines
    start, end = section
    return lines[:start - 1] + lines[end:]
