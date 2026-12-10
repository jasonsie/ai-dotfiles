"""The adapter: a plugin's skills, commands and personas, each written in the format an app declares for it.

A plugin is in Claude Code's format: `skills/<name>/SKILL.md` with the skill's files (and the folders its
manifest's `skills` adds), `commands/<name>.md` and
`agents/<name>.md` (the personas), each a markdown file with YAML frontmatter. What a plugin ships for one tool
only (its own manifests and copies, such as `.antigravity-plugin/`, `prompts/` or a root `hooks.json`) is not
read. Hooks, MCP servers, extensions and commands for PATH are not carried; `not_carried` names each.

The formats, by what they write (the apps' declarations pick one per kind):
- `markdown`: the plugin's file as it is.
- `prompt` (commands): frontmatter `description` and `argument-hint` only, and each positional argument counted
  from 1, where Claude Code counts from 0 (`$0`, `$ARGUMENTS[0]` become `$1`).
- `workflow` (commands): frontmatter `description` only; the body as it is.
- `args-toml` (commands): a TOML file of `description` and the body as `prompt`, with `$ARGUMENTS` written
  `{{args}}`. The format has no positional argument, so one stays as written (gemini/cli/custom-commands.md in
  docs/upstream/). It does act on `!{` and `@{` and has no escape, so a body holding one is not written.
- `toml` (personas): `name`, `description` and the body as `developer_instructions`.
- `name-description` (personas): frontmatter `name` and `description` only; the body as it is. Tool names and
  model names are Claude Code's own, so no other key is carried (gemini/core/subagents.md too).
- `agent-file` (personas): as `name-description`, in a file named `<name>.agent.md`
  (copilot/reference/copilot-cli-reference/cli-config-dir-reference.md).
"""
from __future__ import annotations

import json
from pathlib import Path
import re

from .folder import through_link

KIND_NAMES = {'skills': 'skills', 'commands': 'commands', 'agents': 'personas'}
KIND_SINGULAR = {'skills': 'skill', 'commands': 'command', 'agents': 'persona'}
WHICH_SKILL = 'which-skill'
POSITIONAL = re.compile(r'\$ARGUMENTS\[(\d+)\]|\$(\d+)')
EVERY_ARGUMENT = re.compile(r'\$ARGUMENTS(?![\[\w])')
# A persona's name becomes a file name in the app's folder, so it may not hold a path.
FILE_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*')
# What a format's reader acts on inside a command's body, with no way to escape it, and what it does with it.
ACTS_ON = {'args-toml': {'!{': 'runs as a shell command', '@{': "replaces with a file's content"}}


def folder_of(item, name):
    """The plugin's folder `name`, or None when it is missing or a link (a link is never followed)."""
    folder = Path(item) / name
    return folder if folder.is_dir() and not folder.is_symlink() else None


class Unreadable(ValueError):
    """A plugin the adapter does not read, said in one line."""


def listed_folders(item):
    """The folders the manifest's `skills` names, each checked to be a folder inside the plugin."""
    listed = read_json(Path(item) / '.claude-plugin/plugin.json').get('skills', [])
    for path in listed if isinstance(listed, list) else [listed]:
        if not isinstance(path, str):
            raise Unreadable(f'its manifest\'s skills holds {json.dumps(path)}, which is not a path')
        if path != '.' and not path.startswith('./'):
            raise Unreadable(f'its skills path {path} does not start with "./"')
        if '..' in Path(path).parts:
            raise Unreadable(f'its skills path {path} leaves the plugin')
        folder = Path(item) / path
        if not folder.is_dir() or through_link(item, folder):
            raise Unreadable(f'its skills path {path} is not a folder in the plugin')
        yield folder


def skills_in(root, folder):
    """The skill folders directly under `folder`; none is reached through a link below `root`."""
    return [skill_md.parent for skill_md in sorted(folder.glob('*/SKILL.md')) if not through_link(root, skill_md)]


def skill_name(item, folder):
    """A skill is named by its folder; one at the plugin's root, whose folder is a temporary copy, by its
    frontmatter `name`, else by the plugin's."""
    if folder != Path(item):
        return folder.name
    name = frontmatter((folder / 'SKILL.md').read_text())[0].get('name') or \
        read_json(folder / '.claude-plugin/plugin.json').get('name', '')
    if not FILE_NAME.fullmatch(str(name)):
        raise Unreadable('the skill at its root has no name')
    return name


def skill_folders(item):
    """{name: folder} of the plugin's skills: the default `skills/` and what the manifest's `skills` adds to it, each
    listed path a skill folder or a folder of them (plugins/manifest-reference.md)."""
    default = folder_of(item, 'skills')
    folders = skills_in(default, default) if default else []
    for listed in listed_folders(item):
        skill_md = listed / 'SKILL.md'
        direct = skill_md.is_file() and not through_link(listed, skill_md)
        folders += [listed] if direct else skills_in(Path(item), listed)
    found = {}
    for folder in folders:
        name = skill_name(item, folder)
        if found.setdefault(name, folder) != folder:
            raise Unreadable(f'two skills are named {name}')
    return found


def held(item, kind):
    """{name: [(path inside the kind's folder, source file)]} of one kind in the plugin.

    A skill is its folder, every file in it; a command or a persona is one top-level markdown file, named by its
    file, or for a persona by its frontmatter `name` when that is a plain file name.
    """
    if kind == 'skills':
        return {name: [(f'{name}/{source.relative_to(folder).as_posix()}', source)
                       for source in sorted(folder.rglob('*'))
                       if source.is_file() and not through_link(folder, source)]
                for name, folder in skill_folders(item).items()}
    folder = folder_of(item, kind)
    if folder is None:
        return {}
    found = {}
    for source in sorted(path for path in folder.glob('*.md') if not path.is_symlink()):
        name = frontmatter(source.read_text())[0].get('name', '') if kind == 'agents' else ''
        found.setdefault(name if FILE_NAME.fullmatch(name) else source.stem, [(source.name, source)])
    return found


def as_is(name, files):
    if len(files) == 1 and '/' not in files[0][0]:
        # One file is written under the item's name, which for a persona can differ from its file's.
        (_, source), = files
        files = [(f'{name}{source.suffix}', source)]
    return [(inside, source.read_bytes(), source.stat().st_mode & 0o777) for inside, source in files]


def prompt(name, fields, body):
    return f'{name}.md', markdown(only(fields, 'description', 'argument-hint'), POSITIONAL.sub(counted_from_1, body))


def workflow(name, fields, body):
    return f'{name}.md', markdown(only(fields, 'description'), body)


def args_toml(name, fields, body):
    return f'{name}.toml', toml({**only(fields, 'description'),
                                 'prompt': EVERY_ARGUMENT.sub('{{args}}', body.strip()) + '\n'})


def toml_persona(name, fields, body):
    return f'{name}.toml', toml({'name': name, 'description': fields.get('description', ''),
                                 'developer_instructions': body.strip() + '\n'})


def name_description(name, fields, body):
    return f'{name}.md', markdown({'name': name, **only(fields, 'description')}, body)


def agent_file(name, fields, body):
    return f'{name}.agent.md', name_description(name, fields, body)[1]


CONVERTERS = {'prompt': prompt, 'workflow': workflow, 'args-toml': args_toml, 'toml': toml_persona,
              'name-description': name_description, 'agent-file': agent_file}
FORMATS = {'skills': ('markdown',), 'commands': ('markdown', 'prompt', 'workflow', 'args-toml'),
           'agents': ('markdown', 'toml', 'name-description', 'agent-file')}


def adapted(form, name, files):
    """[(path inside the app's folder, bytes, mode)] that the format `form` writes for one item."""
    if form == 'markdown':
        return as_is(name, files)
    (_, source), = files
    inside, text = CONVERTERS[form](name, *frontmatter(source.read_text()))
    return [(inside, text.encode(), source.stat().st_mode & 0o666)]


def acted_on(form, files, reader):
    """What `reader`, the app, would do with text of a command that the format `form` cannot hold as text; '' when
    it holds none."""
    marks = ACTS_ON.get(form)
    if not marks:
        return ''
    (_, source), = files
    body = frontmatter(source.read_text())[1]
    found = ' and '.join(f'{mark}, which {reader} {does}' for mark, does in marks.items() if mark in body)
    return f'its text holds {found}' if found else ''


def left_out(form, files):
    """Which of `tools`, `model` and `disallowedTools` a persona names that the format `form` does not carry."""
    if form == 'markdown':
        return []
    (_, source), = files
    text = source.read_text().replace('\r\n', '\n')
    end = text.find('\n---', 3)
    head = text[4:end] if text.startswith('---\n') and end != -1 else ''
    keys = {line.partition(':')[0].rstrip() for line in head.splitlines() if ':' in line}
    return [key for key in ('tools', 'model', 'disallowedTools') if key in keys]


def skill_card(skill_md):
    """{description, person_only} of a skill, from its SKILL.md's frontmatter: what which-skill lists of it.

    Read on its own, as a skill's description is often a folded or literal block, or wraps over lines; the
    frontmatter the formats carry is read by `frontmatter`.
    """
    path = Path(skill_md)
    text = path.read_bytes().decode('utf-8', errors='replace') if path.is_file() else ''
    lines = text.replace('\r\n', '\n').split('\n')
    end = lines.index('---', 1) if lines[:1] == ['---'] and '---' in lines[1:] else 0
    return {'description': scalar(lines[1:end], 'description'),
            'person_only': scalar(lines[1:end], 'disable-model-invocation').lower() == 'true'}


def scalar(head, key):
    """The text of the top-level key `key` in the frontmatter lines `head`: one line, a value wrapped over indented
    lines, or a `|` or `>` block (folded to one line either way, as which-skill shows one); '' when absent."""
    for index, line in enumerate(head):
        name, colon, value = line.partition(':')
        if not colon or line[:1].isspace() or name.strip() != key:
            continue
        value = value.split(' #', 1)[0].strip()
        rest = []
        for more in head[index + 1:]:
            if more.strip() and not more[:1].isspace():
                break
            rest.append(more.strip())
        if value[:1] in ('|', '>'):
            value = ''
        elif value[:1] in ('"', "'"):
            try:
                return json.loads(value) if value[0] == '"' else value[1:-1].replace("''", "'")
            except ValueError:
                return value
        return ' '.join(part for part in [value, *rest] if part)
    return ''


def which_skill(cards):
    """The generated which-skill (D30): {skill name: its card} of the active skills, as a SKILL.md."""
    rows = [f'| `{name}`{" *(you type)*" if card["person_only"] else ""} | '
            f'{" ".join(card["description"].split()).replace("|", "/")} |' for name, card in sorted(cards.items())]
    return '\n'.join([
        '---', f'name: {WHICH_SKILL}',
        'description: Pick the skill for a task from the skills installed here; marks the ones only the person can '
        'start. Use when unsure which skill fits.',
        '---', '', '# Which skill', '',
        'ai-dotfiles writes this list from the skills installed here, and rewrites it on each run. Read a skill\'s',
        '`SKILL.md` before you rely on what it does. A skill marked *(you type)* is one only the person starts: ask',
        'them to type `/<name>` and say why in one line.', '',
        '| Skill | What it is for |', '|---|---|', *rows, ''])


def not_carried(item):
    """One line per hook event, MCP server, extension and command for PATH the plugin holds."""
    item = Path(item)
    manifest = read_json(item / '.claude-plugin/plugin.json')
    hooks = {**read_json(item / 'hooks/hooks.json').get('hooks', {}), **mapping(manifest.get('hooks'))}
    servers = {**read_json(item / '.mcp.json').get('mcpServers', {}), **mapping(manifest.get('mcpServers'))}
    lines = [f'hook {event}' for event in hooks] + [f'MCP server {server}' for server in servers]
    for name, what in (('extensions', 'extension'), ('bin', 'command for PATH')):
        folder = folder_of(item, name)
        lines += [f'{what} {path.relative_to(folder).as_posix()}'
                  for path in sorted(folder.rglob('*')) if path.is_file()] if folder else []
    return lines


def read_json(path):
    """The JSON object in `path`; an empty one when it is missing, a link, or not an object."""
    try:
        data = json.loads(path.read_text()) if path.is_file() and not path.is_symlink() else {}
    except ValueError:
        return {}
    return mapping(data)


def mapping(value):
    return value if isinstance(value, dict) else {}


def frontmatter(text):
    """({key: value} of the top-level one-line keys, body). Lists, mappings and block scalars are skipped: the
    formats carry only `name`, `description` and `argument-hint`; which-skill reads a skill's own (skill_card)."""
    text = text.replace('\r\n', '\n')
    end = text.find('\n---', 3)
    if not text.startswith('---\n') or end == -1:
        return {}, text
    head, body = text[4:end], text[end + 4:].removeprefix('\n')
    fields = {}
    for line in head.splitlines():
        key, colon, value = line.partition(':')
        value = value.strip()
        if not colon or line[:1].isspace() or not key.strip() or value[:1] in ('', '|', '>', '[', '{'):
            continue
        if value.startswith('"'):
            try:
                value = json.loads(value)
            except ValueError:
                continue
        elif value.startswith("'") and value.endswith("'") and len(value) > 1:
            value = value[1:-1].replace("''", "'")
        fields[key.strip()] = value
    return fields, body


def only(fields, *keys):
    return {key: fields[key] for key in keys if key in fields}


def counted_from_1(found):
    return f'${int(found.group(1) or found.group(2)) + 1}'


def markdown(fields, body):
    """Frontmatter with every value a double-quoted string, which every app's YAML parser reads alike."""
    head = ''.join(f'{key}: {json.dumps(value, ensure_ascii=False)}\n' for key, value in fields.items())
    return f'---\n{head}---\n{body}' if head else body


def toml(fields):
    return ''.join(f'{key} = {toml_string(value)}\n' for key, value in fields.items())


def toml_string(value):
    # A JSON string is a TOML basic string, the same quotes and escapes, but for DEL, which TOML wants escaped.
    return json.dumps(value, ensure_ascii=False).replace('\x7f', '\\u007f')
