"""Claude Code."""
import json
import re

from .base import Adapter
from .rows import items, obj, text, when


def with_declaration(text, marketplace, repo, ref):
    """Claude's settings with one marketplace declared in `extraKnownMarketplaces`: its GitHub
    source at `ref`, auto-update off; every other key and the entry's other fields kept."""
    data = json.loads(text) if text.strip() else {}
    declared = data.setdefault('extraKnownMarketplaces', {}) if isinstance(data, dict) else None
    if not isinstance(declared, dict):
        raise ValueError('Claude settings: "extraKnownMarketplaces" is not an object')
    old = declared.get(marketplace) if isinstance(declared.get(marketplace), dict) else {}
    declared[marketplace] = {**old, 'source': {'source': 'github', 'repo': repo, 'ref': ref}, 'autoUpdate': False}
    return json.dumps(data, indent=2, ensure_ascii=False) + '\n'


class ClaudePlugins:
    """Claude Code's plugins, each from its GitHub marketplace pinned to the release tag with
    auto-update off, declared in `extraKnownMarketplaces` in Claude's settings. Install with
    `claude plugin marketplace add '<repo>#<tag>' --json`, which names the marketplace and
    declares it, turn auto-update off in that declaration, then `claude plugin install`. Move,
    or take over a plugin from an unpinned marketplace (declared, or known from a git URL), by
    writing the declaration, running the same `marketplace add`, then `claude plugin update`:
    Claude refuses an add its declaration does not match, and removing a marketplace deletes its
    plugins' data. Remove with `claude plugin uninstall`, then `claude plugin marketplace remove
    --scope user` when no other plugin comes from that marketplace. Read `claude plugin
    marketplace list --json`, the declarations and `claude plugin list --json` (user scope; a
    version Claude resolved as a dependency carries a 12-character commit suffix), keyed by name
    and repo, (version, ref, auto-update off) as the marker. installed() runs first in each plan
    and keeps the marketplaces it found for install()."""

    GITHUB = re.compile(r'https://github\.com/([^/]+/[^/]+?)(?:\.git)?/?')
    SUFFIX = re.compile(r'-[0-9a-f]{12}$')

    def __init__(self, tools):
        self.tools = tools
        self.catalog = {}

    def call(self, runner, args):
        code, out, err = runner(args)
        if code != 0:
            raise ValueError(f'{" ".join(args)} failed: {(err or out).strip()}')
        return json.loads(out or '[]')

    def installed(self, home, runner):
        """{(name, owner/repo): ((version, ref, auto-update off), (name, marketplace, alone))}."""
        path = self.tools.path(home, 'claude', 'settings')
        declared = (json.loads(path.read_text() or '{}') if path.is_file() else {}).get('extraKnownMarketplaces') or {}
        self.catalog = {}
        for m in self.call(runner, ['claude', 'plugin', 'marketplace', 'list', '--json']):
            match = self.GITHUB.fullmatch(m.get('url') or '') if m.get('source') == 'git' else None
            repo = m.get('repo') if m.get('source') == 'github' else (match[1] if match else None)
            if repo:
                off = (declared.get(m['name']) or {}).get('autoUpdate') is False
                self.catalog[repo.lower()] = (m['name'], m.get('ref'), off)
        repos = {mp: (repo, ref, off) for repo, (mp, ref, off) in self.catalog.items()}
        listing = [p for p in self.call(runner, ['claude', 'plugin', 'list', '--json'])
                   if isinstance(p, dict) and '@' in str(p.get('id', ''))]
        found = {}
        for plugin in listing:
            name, marketplace = plugin['id'].rsplit('@', 1)
            if plugin.get('scope') != 'user' or marketplace not in repos:
                continue
            repo, ref, off = repos[marketplace]
            alone = all(p is plugin or not p['id'].endswith('@' + marketplace) for p in listing)
            version = self.SUFFIX.sub('', str(plugin.get('version', '')))
            found[(name, repo)] = ((version, ref, off), (name, marketplace, alone))
        return found

    def key(self, name, repo):
        return (name, repo.lower())

    def pin(self, name, entry):
        return (entry['version'], self.tools.tag(name, entry), True)

    def install(self, home, name, entry, current):
        return ClaudeInstall(self.tools, home, name, entry, current, self.catalog.get(entry['source'].lower()))

    def remove(self, handle):
        name, marketplace, alone = handle
        uninstall = ['claude', 'plugin', 'uninstall', f'{name}@{marketplace}', '--json']
        if not alone:
            return uninstall
        return uninstall, ['claude', 'plugin', 'marketplace', 'remove', marketplace, '--scope', 'user', '--json']


class ClaudeInstall:
    """The step that installs or moves one plugin in Claude Code, as Claude's class says. An
    `add` that re-registers a marketplace rewrites its declaration without `autoUpdate`, so the
    declaration is written again after it; `install` and `update` keep it."""

    def __init__(self, tools, home, name, entry, current, known):
        self.tools, self.home, self.name, self.entry, self.current, self.known = tools, home, name, entry, current, known
        self.tag = tools.tag
        self.settings = tools.path(home, 'claude', 'settings')

    def todo(self):
        """(marketplace or None until Claude names it, the operations in order)."""
        if self.known is None:
            return None, ['add', 'declare', 'install']
        marketplace, ref, off = self.known
        moved = ref != self.tag(self.name, self.entry)
        ops = ['declare', 'add', 'declare'] if moved else ([] if off else ['declare'])
        if self.current is None:
            ops.append('install')
        elif moved or self.current[0] != self.entry['version']:
            ops.append('update')
        return marketplace, ops

    def command(self, op, marketplace):
        if op == 'add':
            return ['claude', 'plugin', 'marketplace', 'add', f'{self.entry["source"]}#{self.tag(self.name, self.entry)}', '--json']
        return ['claude', 'plugin', op, f'{self.name}@{marketplace}', '--json']

    def preview(self):
        marketplace, ops = self.todo()
        return [f'Would update: {self.settings}' if op == 'declare' else
                'Would run: ' + ' '.join(self.command(op, marketplace or '<its marketplace>')) for op in ops]

    def run(self, runner):
        marketplace, ops = self.todo()
        for op in ops:
            if op == 'declare':
                want = self.tag(self.name, self.entry)
                self.tools.rewrite(self.home, self.settings, lambda old: with_declaration(
                    old.decode(), marketplace, self.entry['source'], want).encode())
                continue
            args = self.command(op, marketplace)
            print('Run: ' + ' '.join(args))
            code, out, err = runner(args)
            if code != 0:
                raise ValueError(f'{" ".join(args)} failed: {(err or out).strip()}')
            result = json.loads(out.strip().splitlines()[-1]) if out.strip() else {}
            if op == 'add':
                marketplace = result['marketplace']
            if op == 'update' and ClaudePlugins.SUFFIX.sub('', str(result.get('newVersion', ''))) != self.entry['version']:
                print(f'Claude: {result.get("message", "the update stopped short of the pin")}')


class Claude(Adapter):
    cli = 'claude'
    tools = {'edit': frozenset(('Edit', 'Write', 'NotebookEdit')), 'shell': frozenset(('Bash',)),
             'read': frozenset(('Read', 'Glob', 'Grep')), 'ask': frozenset(('AskUserQuestion', 'ExitPlanMode'))}
    path_keys = ('file_path', 'notebook_path')
    enters_worktree = True  # EnterWorktree
    config_dir_variable = 'CLAUDE_CONFIG_DIR'
    serves_cloud_sessions = True
    session_store = '.claude/projects'  # <store>/<cwd-slug>/<session-id>.jsonl
    leaves_notes = True
    # Lines that look like turns but are not: injected, a subagent's, a summary, an API error.
    not_a_turn = ('isMeta', 'isSidechain', 'isCompactSummary', 'isApiErrorMessage')
    matchers = {'edit': 'Edit|Write|NotebookEdit', 'shell': 'Bash', 'read': 'Read|Glob|Grep',
                'ask': 'AskUserQuestion|ExitPlanMode'}
    # Worktree events, API errors and MCP forms are Claude Code's own.
    kinds = ('pre', 'tool', 'stop', 'end', 'prompt', 'error', 'permission', 'form', 'start', 'create', 'remove')
    # Claude Code gives SessionEnd hooks 1.5 s unless an entry asks for more (up to 60); a worktree takes a while.
    timeouts = {'pre': 60, 'end': 60, 'create': 60, 'remove': 60}

    def mcp_add(self, server):
        return self.native_mcp_add(server, before=('-s', 'user'))

    def plugin_manager(self, tools):
        return ClaudePlugins(tools)

    def is_headless(self, environ):
        return environ.get('CLAUDE_CODE_ENTRYPOINT', '').startswith('sdk-')  # `claude -p` and the SDK

    def transcripts(self, store):
        return sorted(store.glob('*/*.jsonl'))  # not deeper: Claude Code keeps subagent threads there

    def read_row(self, reader, row):
        kind = row.get('type')
        if kind == 'ai-title':  # no timestamp, and it may come again: the last one is the title
            reader.ai_title = text(row.get('aiTitle')).strip() or reader.ai_title
            return
        reader.cwd = reader.cwd or text(row.get('cwd'))
        at = when(row.get('timestamp'))
        if kind not in ('user', 'assistant') or at is None or any(row.get(flag) for flag in self.not_a_turn):
            return
        content = obj(row.get('message')).get('content')
        if kind == 'user':  # a list is tool results, not a prompt
            if isinstance(content, str):
                reader.user(at, [content])
            return
        blocks = items(content)
        reader.assistant(at, [block.get('text') for block in blocks if block.get('type') == 'text'])
        for block in blocks:
            if block.get('type') == 'tool_use' and block.get('name') in self.tools['edit']:
                edit = obj(block.get('input'))
                reader.edited(at, edit.get('file_path') or edit.get('notebook_path'))

    def note_since_prompt(self, lines, prefix):
        found = False
        for line in lines:
            try:
                row = obj(json.loads(line))
            except ValueError:
                continue
            if row.get('type') != 'user' or row.get('isSidechain'):
                continue
            content = obj(row.get('message')).get('content')
            if row.get('isMeta'):
                texts = [content] if isinstance(content, str) else [b.get('text') for b in map(obj, items(content))]
                found = found or any(text(each).startswith(prefix) for each in texts)
            elif isinstance(content, str) and content.strip():  # a new prompt: notes before it no longer count
                found = False
        return found
