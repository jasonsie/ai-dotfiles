"""The adapter: a plugin's skills, commands and personas, each written in the format an app declares for it.

A plugin is in Claude Code's format: `skills/<name>/SKILL.md` with the skill's files, `commands/<name>.md` and
`agents/<name>.md`, each a markdown file with YAML frontmatter. What a plugin ships for one tool only (its own
manifests and copies, such as `.claude-plugin/`, `prompts/` or a root `hooks.json`) is not read. Hooks, MCP
servers, extensions and commands for PATH are not carried; `not_carried` names each.

The formats, by what they write (the apps' declarations pick one per kind):
- `markdown`: the plugin's file as it is.
- `prompt` (commands): frontmatter `description` and `argument-hint` only, and each positional argument counted
  from 1, where Claude Code counts from 0 (`$0`, `$ARGUMENTS[0]` become `$1`).
- `workflow` (commands): frontmatter `description` only; the body as it is.
- `toml` (personas): `name`, `description` and the body as `developer_instructions`.
- `name-description` (personas): frontmatter `name` and `description` only; the body as it is. Tool names and
  model names are Claude Code's own, so no other key is carried.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

FORMATS = {'skills': ('markdown',), 'commands': ('markdown', 'prompt', 'workflow'),
           'agents': ('markdown', 'toml', 'name-description')}
KIND_NAMES = {'skills': 'skills', 'commands': 'commands', 'agents': 'personas'}
POSITIONAL = re.compile(r'\$ARGUMENTS\[(\d+)\]|\$(\d+)')


def through_link(root, path):
    """Whether `path`, or a folder between `root` and it, is a link."""
    relative = Path(path).relative_to(root)
    return any((Path(root) / Path(*relative.parts[:depth])).is_symlink() for depth in range(1, len(relative.parts) + 1))


def items(item, kind):
    """{name: [(path inside the item's folder, source file)]} of one kind in the plugin; a link is never followed.

    A skill is its folder, every file in it; a command or a persona is one top-level markdown file.
    """
    folder = Path(item) / kind
    if folder.is_symlink() or not folder.is_dir():
        return {}
    if kind == 'skills':
        return {skill_md.parent.name: [(source.relative_to(folder).as_posix(), source)
                                       for source in sorted(skill_md.parent.rglob('*'))
                                       if source.is_file() and not through_link(folder, source)]
                for skill_md in sorted(folder.glob('*/SKILL.md')) if not through_link(folder, skill_md)}
    found = {}
    for source in sorted(folder.glob('*.md')):
        if source.is_symlink():
            continue
        name = frontmatter(source.read_text())[0].get('name', source.stem) if kind == 'agents' else source.stem
        found.setdefault(name, [(source.name, source)])
    return found


def adapted(kind, form, name, files):
    """[(path inside the app's folder, bytes, mode)] that `form` writes for one item."""
    if form == 'markdown':
        return [(inside, source.read_bytes(), source.stat().st_mode & 0o777) for inside, source in files]
    [(_, source)] = files
    fields, body = frontmatter(source.read_text())
    mode = source.stat().st_mode & 0o666
    if form == 'prompt':
        text = markdown(pick(fields, 'description', 'argument-hint'), POSITIONAL.sub(counted_from_1, body))
    elif form == 'workflow':
        text = markdown(pick(fields, 'description'), body)
    elif form == 'toml':
        return [(f'{name}.toml', toml({'name': name, 'description': fields.get('description', ''),
                                       'developer_instructions': body.strip() + '\n'}).encode(), mode)]
    else:
        text = markdown({'name': name, **pick(fields, 'description')}, body)
    return [(f'{name}.md', text.encode(), mode)]


def not_carried(item):
    """One line per hook event, MCP server, extension and command for PATH the plugin holds."""
    item = Path(item)
    lines = [f'hook {event}' for event in read_json(item / 'hooks/hooks.json').get('hooks', {})]
    lines += [f'MCP server {server}' for server in read_json(item / '.mcp.json').get('mcpServers', {})]
    for folder, what in (('extensions', 'extension'), ('bin', 'command for PATH')):
        if (item / folder).is_dir() and not (item / folder).is_symlink():
            lines += [f'{what} {path.relative_to(item / folder).as_posix()}'
                      for path in sorted((item / folder).rglob('*')) if path.is_file()]
    return lines


def read_json(path):
    try:
        data = json.loads(path.read_text()) if path.is_file() and not path.is_symlink() else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def frontmatter(text):
    """({key: value} of the top-level scalar keys, body). Lists, mappings and block scalars of other keys are
    skipped: the formats carry only `name`, `description` and `argument-hint`."""
    if not text.startswith('---\n'):
        return {}, text
    end = text.find('\n---', 3)
    if end == -1:
        return {}, text
    head, body = text[4:end], text[end + 4:].removeprefix('\n')
    fields = {}
    for line in head.splitlines():
        key, colon, value = line.partition(':')
        if not colon or line[:1].isspace() or not key.strip():
            continue
        value = value.strip()
        if value.startswith('"'):
            try:
                value = json.loads(value)
            except ValueError:
                continue
        elif value.startswith("'") and value.endswith("'") and len(value) > 1:
            value = value[1:-1].replace("''", "'")
        elif value[:1] in ('', '|', '>', '[', '{'):
            continue
        fields[key.strip()] = value
    return fields, body


def pick(fields, *keys):
    return {key: fields[key] for key in keys if key in fields}


def counted_from_1(found):
    return f'${int(found.group(1) or found.group(2)) + 1}'


def markdown(fields, body):
    """Frontmatter with every value a double-quoted string, which every app's YAML parser reads alike."""
    head = ''.join(f'{key}: {json.dumps(value, ensure_ascii=False)}\n' for key, value in fields.items())
    return f'---\n{head}---\n{body}' if head else body


def toml(fields):
    # A JSON string is a TOML basic string: the same quotes and escapes.
    return ''.join(f'{key} = {json.dumps(value, ensure_ascii=False)}\n' for key, value in fields.items())
