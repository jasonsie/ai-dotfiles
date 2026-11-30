"""Antigravity."""
import json

from .base import Adapter


class AntigravityPlugins:
    """Antigravity's plugins: install and move with `agy plugin install <repo URL>/tree/<tag>`
    (a `#<tag>` suffix is ignored and installs the latest), which replaces the installed copy
    and keeps a plugin the user disabled disabled; remove with `agy plugin uninstall <name>`;
    read the installed ones with `agy plugin list --json`, keyed by name, the version as their
    marker. A plugin's name there is its manifest name, which the list uses as its key."""

    def __init__(self, tools):
        self.tools = tools

    def installed(self, home, runner):
        """{name: (version or None, name)}."""
        code, out, err = runner(['agy', 'plugin', 'list', '--json'])
        if code != 0:
            raise ValueError(f'agy plugin list --json failed: {(err or out).strip()}')
        listing = json.loads(out or '[]')
        return {p['name']: (p.get('version'), p['name']) for p in listing
                if isinstance(p, dict) and isinstance(p.get('name'), str)}

    def key(self, name, repo):
        return name

    def pin(self, name, entry):
        return entry['version']

    def install(self, home, name, entry, current):
        return ['agy', 'plugin', 'install', f'https://github.com/{entry["source"]}/tree/{self.tools.tag(name, entry)}']

    def remove(self, name):
        return ['agy', 'plugin', 'uninstall', name]


class Antigravity(Adapter):
    cli = 'agy'
    tools = {'edit': frozenset(('write_to_file', 'replace_file_content', 'multi_replace_file_content')),
             'shell': frozenset(('run_command',)),
             'read': frozenset(('view_file', 'list_dir', 'find_by_name', 'grep_search'))}
    command_key = 'CommandLine'
    folder_key = 'Cwd'
    path_keys = ('TargetFile', 'AbsolutePath', 'DirectoryPath', 'SearchPath', 'SearchDirectory')
    matchers = {'edit': 'write_to_file|replace_file_content|multi_replace_file_content', 'shell': 'run_command',
                'read': 'view_file|list_dir|find_by_name|grep_search'}
    kinds = ('pre', 'tool', 'stop')  # no session end, and no prompt event (PreInvocation carries no prompt text)
    timeouts = {'pre': 60}
    continuation_unflagged = True
    hook_shape = 'named'  # a named top-level entry per event, not an events map
    hook_entry_prefix = 'ai-dotfiles-hook-'
    retired_hook_entries = ('ai-dotfiles-daily-log-tool', 'ai-dotfiles-daily-log-stop',
                            'ai-dotfiles-worktree-guard-pre', 'ai-dotfiles-small-commits-pre')
    mcp_lists = False  # it has no `mcp list` and no `mcp add`: its mcp_config.json is read and edited

    def plugin_manager(self, tools):
        return AntigravityPlugins(tools)
