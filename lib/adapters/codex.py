"""Codex CLI: it edits through apply_patch, whose patch arrives in the command field, and reads through its shell."""
import json
import re

from .base import PATCH_HEADER, Adapter
from .rows import args, items, obj, text, when


def with_ref(text, marketplace, ref):
    """Codex's config with `ref` set in one marketplace's table, every other line kept; checked
    to parse to the same config but that key."""
    lines = text.splitlines(keepends=True)
    name = re.escape(marketplace)
    header = re.compile(rf'\s*\[\s*marketplaces\s*\.\s*(?:"{name}"|{name})\s*\]\s*(?:#.*)?')
    start = next((i for i, line in enumerate(lines) if header.fullmatch(line.rstrip('\r\n'))), None)
    if start is None:
        raise ValueError(f'Codex config has no [marketplaces.{marketplace}] table to pin')
    end = next((i for i in range(start + 1, len(lines)) if lines[i].lstrip().startswith('[')), len(lines))
    line = f'ref = {json.dumps(ref)}\n'
    at = next((i for i in range(start + 1, end) if re.match(r'\s*ref\s*=', lines[i])), None)
    if at is None:
        at = max(i for i in range(start, end) if lines[i].strip()) + 1
        if not lines[at - 1].endswith('\n'):
            lines[at - 1] += '\n'
        lines.insert(at, line)
    else:
        lines[at] = line
    result = ''.join(lines)
    import tomllib  # here, not at the top: hook code imports this module, and the system Python 3.9 has no tomllib
    before, after = tomllib.loads(text), tomllib.loads(result)
    pinned = after['marketplaces'][marketplace].pop('ref', None)
    before['marketplaces'][marketplace].pop('ref', None)
    if pinned != ref or after != before:
        raise ValueError(f'Codex config did not round-trip pinning {marketplace}')
    return result


class CodexPlugins:
    """Codex's plugins, each from its GitHub marketplace pinned to the release tag. Install with
    `codex plugin marketplace add <repo> --ref <tag> --json`, then `codex plugin add
    <name>@<marketplace>`, the marketplace named by the first command's output. Move by setting
    the marketplace's `ref` in Codex's config, backed up, then `codex plugin marketplace
    upgrade`, which refreshes the installed plugin: Codex refuses a second `marketplace add`
    with a new ref, and another `plugin add` would re-enable a plugin the user disabled. Remove
    with `codex plugin remove <name>@<marketplace>`. Read `codex plugin list --json` and the
    marketplaces in Codex's config, keyed by name and repo, (version, ref) as the marker."""

    GITHUB = re.compile(r'https://github\.com/([^/]+/[^/]+?)(?:\.git)?/?')

    def __init__(self, tools):
        self.tools = tools

    def marketplaces(self, home):
        """{owner/repo (lowercase): (marketplace, ref or None)} of Codex's GitHub marketplaces."""
        path = self.tools.path(home, 'codex', 'settings')
        import tomllib  # see with_ref
        data = tomllib.loads(path.read_text()) if path.is_file() else {}
        found = {}
        for marketplace, conf in (data.get('marketplaces') or {}).items():
            match = self.GITHUB.fullmatch(str(conf.get('source', ''))) if isinstance(conf, dict) else None
            if match:
                found[match[1].lower()] = (marketplace, conf.get('ref'))
        return found

    def installed(self, home, runner):
        """{(name, owner/repo): ((version, ref), (name, marketplace))}, plugins from those marketplaces."""
        code, out, err = runner(['codex', 'plugin', 'list', '--json'])
        if code != 0:
            raise ValueError(f'codex plugin list --json failed: {(err or out).strip()}')
        sources = {mp: (repo, ref) for repo, (mp, ref) in self.marketplaces(home).items()}
        found = {}
        for plugin in json.loads(out or '{}').get('installed', []):
            repo, ref = sources.get(plugin.get('marketplaceName'), (None, None))
            if repo and isinstance(plugin.get('name'), str):
                found[(plugin['name'], repo)] = ((plugin.get('version'), ref), (plugin['name'], plugin['marketplaceName']))
        return found

    def key(self, name, repo):
        return (name, repo.lower())

    def pin(self, name, entry):
        return (entry['version'], self.tools.tag(name, entry))

    def install(self, home, name, entry, current):
        return CodexInstall(self, home, name, entry, installed=current is not None)

    def remove(self, handle):
        name, marketplace = handle
        return ['codex', 'plugin', 'remove', f'{name}@{marketplace}']


class CodexInstall:
    """The step that installs or moves one plugin in Codex, as Codex's class says: the
    marketplace's name comes from Codex, and a move edits Codex's config."""

    def __init__(self, codex, home, name, entry, installed):
        self.codex, self.home, self.name, self.entry, self.installed = codex, home, name, entry, installed
        self.tools, self.tag = codex.tools, codex.tools.tag
        self.config = self.tools.path(home, 'codex', 'settings')

    def todo(self):
        """(marketplace or None until Codex names it, the operations in order)."""
        want = self.tag(self.name, self.entry)
        marketplace, ref = self.codex.marketplaces(self.home).get(self.entry['source'].lower(), (None, None))
        if marketplace is None:
            return None, ['add', 'plugin']
        ops = (['ref'] if ref != want else []) + (['upgrade'] if self.installed or ref != want else [])
        return marketplace, ops + ([] if self.installed else ['plugin'])

    def command(self, op, marketplace):
        if op == 'add':
            return ['codex', 'plugin', 'marketplace', 'add', self.entry['source'], '--ref', self.tag(self.name, self.entry), '--json']
        if op == 'upgrade':
            return ['codex', 'plugin', 'marketplace', 'upgrade', marketplace]
        return ['codex', 'plugin', 'add', f'{self.name}@{marketplace}', '--json']

    def preview(self):
        marketplace, ops = self.todo()
        return [f'Would update: {self.config}' if op == 'ref' else
                'Would run: ' + ' '.join(self.command(op, marketplace or '<its marketplace>')) for op in ops]

    def run(self, runner):
        marketplace, ops = self.todo()
        for op in ops:
            if op == 'ref':
                self.pin_ref(marketplace)
                continue
            args = self.command(op, marketplace)
            print('Run: ' + ' '.join(args))
            code, out, err = runner(args)
            if code != 0:
                raise ValueError(f'{" ".join(args)} failed: {(err or out).strip()}')
            if op == 'add':
                marketplace = json.loads(out)['marketplaceName']
        hooks = self.config.parent / 'plugins/cache' / marketplace / self.name / self.entry['version'] / 'hooks/hooks.json'
        if hooks.is_file():
            print(f"Codex: approve {self.name}'s hooks once with /hooks; Codex runs no unreviewed hook.")

    def pin_ref(self, marketplace):
        want = self.tag(self.name, self.entry)
        self.tools.rewrite(self.home, self.config, lambda old: with_ref(old.decode(), marketplace, want).encode())


class Codex(Adapter):
    cli = 'codex'
    tools = {'edit': frozenset(('apply_patch', 'Edit', 'Write')), 'shell': frozenset(('Bash',)), 'read': frozenset()}
    patch_edits = True
    shows_worktree_move = False  # no status line follows a steered session
    prompt_starts_open = True
    session_store = '.codex/sessions'  # <store>/YYYY/MM/DD/rollout-<ts>-<id>.jsonl, a folder per local day
    rollout = re.compile(r'rollout-\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d-(.+)')
    matchers = {'edit': 'Edit|Write', 'shell': 'Bash'}  # it matches apply_patch as Edit or Write
    # SessionStart runs only inside a session's first turn there, too late to report a resumed session.
    kinds = ('pre', 'tool', 'stop', 'end', 'prompt', 'permission', 'interrupt')
    timeouts = {'pre': 60, 'end': 3, 'interrupt': 3}  # it runs SessionEnd and Interrupt hooks 3 s at most
    settings_format = 'toml'  # config.toml holds its settings and its MCP servers
    mcp_key = 'mcp_servers'
    config_dir_variable = 'CODEX_HOME'
    instructions_override = 'AGENTS.override.md'
    hooks_approval = 'Codex: approve the new hooks once with /hooks; Codex runs no unreviewed hook.'

    def mcp_add(self, server):
        return self.native_mcp_add(server)

    def plugin_manager(self, tools):
        return CodexPlugins(tools)

    def transcripts(self, store):
        # Files sit under the day the session began and a session resumed days later keeps writing there.
        return sorted(store.glob('*/*/*/*.jsonl'))

    def session_id(self, stem):
        named = self.rollout.fullmatch(stem)
        return named.group(1) if named else stem

    def files_in_patch(self, patch):
        return [match.group(2).strip() for match in PATCH_HEADER.finditer(patch) if match.group(2).strip()]

    def read_row(self, reader, row):
        kind, payload = row.get('type'), obj(row.get('payload'))
        if kind == 'session_meta':
            if not reader.opened:  # a forked thread repeats its parent's meta after its own
                reader.opened = True
                reader.id = text(payload.get('id')) or reader.id
                reader.cwd = text(payload.get('cwd'))
                source = payload.get('source')
                reader.subagent = payload.get('thread_source') == 'subagent' or (
                    isinstance(source, dict) and 'subagent' in source)
            return
        at = when(row.get('timestamp'))
        if kind != 'response_item' or at is None:
            return
        item = payload.get('type')
        if item == 'message':
            texts = [part.get('text') for part in items(payload.get('content'))
                     if part.get('type') in ('input_text', 'output_text')]
            if payload.get('role') == 'user':  # the injected AGENTS.md starts with '#'
                reader.user(at, texts, hidden=('<', '#'))
            elif payload.get('role') == 'assistant':
                reader.assistant(at, texts)
        elif item in ('custom_tool_call', 'function_call'):
            body = payload.get('input' if item == 'custom_tool_call' else 'arguments')
            for path in self.patched(payload.get('name'), body):
                reader.edited(at, path)

    def patched(self, name, body):
        """The paths a Codex tool call edits, from the patch in its text, whatever the call is named.
        apply_patch carries the patch as its input, or as the `input` of JSON arguments. Any other
        call (exec runs JavaScript that calls apply_patch; a shell call may too) carries it inside a
        string, with the newlines escaped, so those are unescaped first. Only a line that starts with
        a directive counts, not a '+' line of a hunk that happens to quote one."""
        if not isinstance(body, str):
            return []
        if name == 'apply_patch':
            body = text(args(body).get('input')) or body
        return self.files_in_patch(body.replace('\\n', '\n'))
