"""Pi."""
import fnmatch
import json
import re

from .base import Adapter, Extension
from .rows import args, items, obj, text, when


class PiPlugins:
    """Pi's packages: install and move with `pi install git:github.com/<repo>@<tag>`, which
    replaces the entry and moves the checkout; remove with `pi remove`; read the installed
    ones from the packages in Pi's settings, keyed by repo, the tag as their marker."""

    GIT = re.compile(r'git:github\.com/([^@]+?)(?:\.git)?(?:@(.+))?')

    def __init__(self, tools):
        self.tools = tools

    def installed(self, home, runner):
        """{owner/repo (lowercase): (ref or None, the source as Pi has it)}."""
        path = self.tools.path(home, 'pi', 'settings')
        data = json.loads(path.read_text() or '{}') if path.is_file() else {}
        found = {}
        for package in data.get('packages', []):
            source = package if isinstance(package, str) else package.get('source', '')
            match = self.GIT.fullmatch(source)
            if match:
                found[match[1].lower()] = (match[2], source)
        return found

    def key(self, name, repo):
        return repo.lower()

    def pin(self, name, entry):
        return self.tools.tag(name, entry)

    def install(self, home, name, entry, current):
        return ['pi', 'install', f'git:github.com/{entry["source"]}@{self.tools.tag(name, entry)}']

    def remove(self, source):
        return ['pi', 'remove', source]


class Pi(Adapter):
    cli = 'pi'
    tools = {'edit': frozenset(('edit', 'write')), 'shell': frozenset(('bash',)),
             'read': frozenset(('read', 'grep', 'find', 'ls'))}
    path_keys = ('path',)
    session_store = '.pi/agent/sessions'  # <store>/<cwd-slug>/<ts>_<id>.jsonl
    shows_worktree_move = False  # its footer is drawn by an extension (scripts/statusline.ts)
    hook_file = False
    kinds = ('pre', 'stop', 'end', 'prompt', 'start')  # the events its extension (scripts/agent_hooks.ts) sends
    timeouts = {'pre': 60, 'end': 60}
    continuation_unflagged = True
    config_dir_variable = 'PI_CODING_AGENT_DIR'
    instructions_override = 'AGENTS.override.md'
    extensions = (Extension('ai-dotfiles-hooks.ts', 'scripts/agent_hooks.ts', retired=('ai-dotfiles-daily-log.ts',)),
                  Extension('ai-dotfiles-statusline.ts', 'scripts/statusline.ts'))

    def plugin_manager(self, tools):
        return PiPlugins(tools)

    def check_settings(self, data, keys):
        if not keys.keys() & {'defaultProvider', 'defaultModel'}:
            return
        patterns = data.get('enabledModels') or []
        full = f"{data.get('defaultProvider', '')}/{data.get('defaultModel', '')}"
        if patterns and not any(fnmatch.fnmatch(full, pattern) for pattern in patterns):
            raise ValueError(f'Pi default {full} is not in enabledModels; add it there first')  # its scope would hide it

    def mcp_add(self, server):
        described = ('--description', server['description']) if server.get('description') else ()
        return self.native_mcp_add(server, after=described)

    def session_survives_end(self, reason):
        return reason == 'reload'

    def transcripts(self, store):
        return sorted(store.glob('*/*.jsonl'))

    def session_id(self, stem):
        return stem.split('_', 1)[-1]

    def read_row(self, reader, row):
        kind = row.get('type')
        if kind == 'session':
            reader.id = text(row.get('id')) or reader.id
            reader.cwd = text(row.get('cwd'))
            return
        at = when(row.get('timestamp'))
        if kind != 'message' or at is None:
            return
        message = obj(row.get('message'))
        content = message.get('content')
        parts = items(content)
        texts = [content] if isinstance(content, str) else [part.get('text') for part in parts
                                                            if part.get('type') == 'text']
        if message.get('role') == 'user':
            reader.user(at, texts)
        elif message.get('role') == 'assistant':
            reader.assistant(at, texts)
            for part in parts:
                if part.get('type') == 'toolCall' and part.get('name') in self.tools['edit']:
                    reader.edited(at, args(part.get('arguments')).get('path'))
