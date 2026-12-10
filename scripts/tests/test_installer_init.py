"""`init` (#209): a person's folder written from a fixture machine, then a run over it.

Run: python3 -m unittest discover -s scripts/tests -p 'test_installer_init.py' -v
"""
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest import mock

from support import ROOT
from test_installer_run import tree
from installer import core, run  # noqa: E402  (test_installer_run puts lib/ on the path)
from installer import init as initializer  # noqa: E402
from installer.folder import ConfigError  # noqa: E402

RULES = '# My rules\n'
VERSION = json.loads((ROOT / 'package.json').read_text())['version']


class Init(unittest.TestCase):
    """A machine with Claude Code and Codex on PATH, an nvim folder that is a repo, and Herdr's folder."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.person, self.home, self.bin = root / 'my-config', root / 'home', root / 'bin'
        for folder in (self.person, self.home, self.bin):
            folder.mkdir()
        self.on_path('claude', 'codex')
        self.write('.claude/CLAUDE.md', RULES)
        self.write('.codex/AGENTS.md', RULES)
        self.write('.config/nvim/init.lua', 'vim.o.number = true\n')
        self.write('.config/nvim/lua/plugins.lua', 'return {}\n')
        self.write('.config/nvim/.git/HEAD', 'ref: refs/heads/main\n')
        self.write('.config/nvim/nvim.log', 'started\n')
        self.write('.config/herdr/config.toml', 'theme = "dark"\n')
        self.write('.config/herdr/herdr-server.log', 'log\n')
        self.write('.config/herdr/.plugins.lock', '')
        self.write('.config/herdr/session.json', '{}\n')

    def on_path(self, *commands):
        for command in commands:
            (self.bin / command).write_text('#!/bin/sh\n')
            (self.bin / command).chmod(0o755)

    def write(self, relative, text):
        (self.home / relative).parent.mkdir(parents=True, exist_ok=True)
        (self.home / relative).write_text(text)

    def init(self):
        return initializer.init(self.person, self.home, path=str(self.bin), source=ROOT)

    def config(self):
        return json.loads((self.person / 'config.json').read_text())

    def test_config_names_the_apps_found_every_feature_no_plugin_and_the_default_pipe(self):
        self.init()
        config = self.config()
        self.assertEqual(['claude-code', 'codex', 'herdr', 'nvim'], sorted(config['apps']))
        self.assertEqual(list(core.CORE['features']), config['features'])
        self.assertEqual(([], ['security-check', 'adapter']), (config['plugins'], config['pipe']))
        self.assertEqual({'source': 'github:jasonsie/ai-dotfiles', 'version': VERSION}, config['installer'])
        self.assertEqual('.local/\nbundle.tgz*\n', (self.person / '.gitignore').read_text())

    def test_the_starter_holds_nothing_init_works_out(self):
        starter = json.loads((ROOT / 'starter/config.json').read_text())
        self.assertEqual(set(), set(starter) & {'installer', 'apps', 'features', 'pipe'})

    def test_the_same_rules_everywhere_give_that_text(self):
        report = self.init()
        self.assertEqual(RULES, (self.person / 'rules.md').read_text())
        self.assertFalse([line for line in report if 'differs' in line])

    def test_different_rules_give_the_first_in_declaration_order_and_name_the_others(self):
        self.write('.codex/AGENTS.md', '# Other\n')
        report = self.init()
        self.assertEqual(RULES, (self.person / 'rules.md').read_text(), 'claude-code is declared before codex')
        self.assertIn('rules    ~/.codex/AGENTS.md differs and is left out; the first run backs it up and replaces it',
                      report)

    def test_home_holds_the_declared_files_only(self):
        listener = socket.socket(socket.AF_UNIX)
        self.addCleanup(listener.close)
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.home / '.config/nvim')
        listener.bind('server')  # relative: a socket's path has a short limit; no suffix, so only its type keeps it out
        os.chdir(here)
        os.mkfifo(self.home / '.config/nvim/pipe')
        (self.home / '.config/nvim/linked.lua').symlink_to(self.home / '.config/nvim/init.lua')
        self.write('.config/nvim/.env', 'TOKEN=secret\n')
        self.init()
        self.assertEqual({'home/.config/herdr/config.toml', 'home/.config/nvim/init.lua',
                          'home/.config/nvim/lua/plugins.lua'},
                         {path for path in tree(self.person) if path.startswith('home/')})

    def test_a_copy_into_home_is_only_ever_at_its_final_mode(self):
        (self.home / '.config/nvim/init.lua').chmod(0o600)
        arrived, real = {}, os.replace

        def replace(source, target):
            arrived[Path(target)] = os.stat(source).st_mode & 0o777
            real(source, target)

        with mock.patch('os.replace', replace):
            self.init()
        nvim = self.person / 'home/.config/nvim'
        self.assertEqual(arrived.get(nvim / 'init.lua'), 0o600)
        self.assertEqual({path for path in tree(self.person) if path.startswith('home/')},
                         {path.relative_to(self.person).as_posix() for path in arrived})

    def test_no_settings_mcp_or_desktop_config_is_read_into_the_folder(self):
        secret = 'sk-do-not-copy'
        self.write('.claude/settings.json', json.dumps({'env': {'KEY': secret}}))
        self.write('.claude.json', json.dumps({'mcpServers': {'x': {'env': {'KEY': secret}}}}))
        self.write('.codex/config.toml', f'key = "{secret}"\n')
        self.write('Library/Application Support/Claude/claude_desktop_config.json', json.dumps({'k': secret}))
        self.init()
        self.assertFalse([path for path, data in tree(self.person).items() if secret.encode() in data])

    def test_an_app_is_found_by_a_declared_file_when_its_command_is_not_on_path(self):
        self.write('.config/ghostty/config', 'font-size = 14\n')
        self.init()
        self.assertIn('ghostty', self.config()['apps'])
        self.assertTrue((self.person / 'home/.config/ghostty/config').is_file())

    def test_a_folder_with_a_config_is_refused(self):
        (self.person / 'config.json').write_text('{}')
        with self.assertRaisesRegex(ConfigError, 'config.json is already here'):
            self.init()
        self.assertEqual({'config.json': b'{}'}, tree(self.person))

    def test_the_first_run_replaces_nothing_and_turns_the_features_on(self):
        self.init()
        fetched = self.person.parent / 'fetched'
        fetched.mkdir()
        plan = run.plan(self.person, fetched, self.home, path=str(self.bin), source=ROOT)
        replaced = [r for r in plan.records if r.detail in run.REPLACED or r.detail == run.UPDATE]
        self.assertEqual([], replaced)
        core_records = [r for r in plan.records if r.action == 'core']
        self.assertTrue(core_records)
        self.assertIn('small-commits', core_records[0].detail)
        run.apply(plan, ask=None)
        self.assertEqual([], run.plan(self.person, fetched, self.home, path=str(self.bin), source=ROOT).records)


if __name__ == '__main__':
    unittest.main()
