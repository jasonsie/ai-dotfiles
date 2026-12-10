"""`npx ai-dotfiles` (#208): bin/ai-dotfiles.js fetching folder sources, so no network.

Each test runs the command in a person's folder with TMPDIR pointed at an empty folder of its own: whatever
happened, that folder is empty after the run.

Run: python3 -m unittest discover -s scripts/tests -p 'test_installer_npx.py' -v
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from support import ROOT
from test_installer_run import SKILL_A, tree
from installer import run  # noqa: E402  (test_installer_run puts lib/ on the path)

NODE = shutil.which('node') and shutil.which('npm')
VERSION = json.loads((ROOT / 'package.json').read_text())['version']


@unittest.skipUnless(NODE, 'needs node and npm')
class Npx(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.person, self.home, self.tmp, self.fakes = (self.root / name for name in
                                                        ('my-config', 'home', 'tmp', 'fakes'))
        for folder in (self.person, self.home, self.tmp, self.fakes):
            folder.mkdir()
        self.installer = self.installer_package()
        self.kit = self.package('kit', '1.3.1', {'skills/alpha/SKILL.md': SKILL_A})
        self.configure()

    def installer_package(self):
        """The installer as a small package: its install.sh, lib/ and what lib/ imports, enough for a run naming no feature."""
        folder = self.root / 'installer-src'
        shutil.copytree(ROOT / 'lib', folder / 'lib', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copy2(ROOT / 'install.sh', folder / 'install.sh')
        (folder / 'scripts').mkdir()
        shutil.copy2(ROOT / 'scripts/agent_hooks.py', folder / 'scripts/agent_hooks.py')  # lib/features.py's
        (folder / 'package.json').write_text(json.dumps({'name': 'ai-dotfiles', 'version': VERSION}))
        return folder

    def package(self, name, version, files, **fields):
        folder = self.root / f'{name}-src'
        folder.mkdir()
        (folder / 'package.json').write_text(json.dumps({'name': name, 'version': version, **fields}))
        for relative, text in files.items():
            (folder / relative).parent.mkdir(parents=True, exist_ok=True)
            (folder / relative).write_text(text)
        return folder

    def configure(self, installer=None, plugins=None, **fields):
        installer = installer or {'source': str(self.installer), 'version': VERSION}
        plugins = [{'name': 'kit', 'source': str(self.kit), 'version': '1.3.1'}] if plugins is None else plugins
        (self.person / 'config.json').write_text(json.dumps({'installer': installer, 'apps': {'claude-code': {}},
                                                             'plugins': plugins, **fields}))

    def fake(self, name, script):
        (self.fakes / name).write_text(f'#!/bin/sh\n{script}\n')
        (self.fakes / name).chmod(0o755)

    def npx(self, *argv):
        env = {**os.environ, 'HOME': str(self.home), 'TMPDIR': str(self.tmp),
               'PATH': f'{self.fakes}{os.pathsep}{os.environ["PATH"]}', 'npm_config_offline': 'true'}
        result = subprocess.run(['node', str(ROOT / 'bin/ai-dotfiles.js'), *argv], cwd=self.person, env=env,
                                capture_output=True, text=True, timeout=300)
        self.assertEqual([], os.listdir(self.tmp), 'a temporary folder was left')
        return result

    def test_a_run_places_the_plugin_and_check_then_passes(self):
        result = self.npx()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(SKILL_A.encode(), (self.home / '.claude/skills/alpha/SKILL.md').read_bytes())
        self.assertIn('kit', json.loads((self.person / 'config.lock.json').read_text())['plugins'])
        self.assertEqual(0, self.npx('check').returncode)

    def test_a_run_writes_what_the_run_called_directly_writes(self):
        self.assertEqual(0, self.npx().returncode)
        person, fetched, home = (self.root / name for name in ('direct-config', 'direct-fetched', 'direct-home'))
        person.mkdir()
        shutil.copy2(self.person / 'config.json', person / 'config.json')
        shutil.copytree(self.kit, fetched / 'kit')
        home.mkdir()
        run.apply(run.plan(person, fetched, home), ask=None)
        self.assertEqual(tree(home, index=True), tree(self.home, index=True))
        self.assertEqual((person / 'config.lock.json').read_bytes(), (self.person / 'config.lock.json').read_bytes())

    def test_check_writes_nothing_and_fails_while_the_plan_is_not_empty(self):
        before = tree(self.home), tree(self.person)
        result = self.npx('check')
        self.assertEqual(1, result.returncode, result.stderr)
        self.assertIn('skills/alpha/SKILL.md', result.stdout)
        self.assertEqual(before, (tree(self.home), tree(self.person)))

    def test_a_plugin_that_exists_is_not_fetched(self):
        self.assertEqual(0, self.npx().returncode)
        shutil.rmtree(self.kit)  # a fetch of it would fail now
        result = self.npx('check')
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn('kit 1.3.1 exists, skipped', result.stdout)

    def test_the_fetch_runs_no_package_script_and_the_check_blocks_the_plugin(self):
        marker = self.root / 'ran'
        script = f'touch {marker}'
        self.kit = self.package('tricky', '1.3.1', {'skills/alpha/SKILL.md': SKILL_A},
                                scripts={'preinstall': script, 'prepare': script, 'prepack': script})
        self.configure()
        result = self.npx()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertFalse(marker.exists())
        self.assertIn('blocked', result.stdout)
        self.assertFalse((self.home / '.claude/skills/alpha').exists())

    def asked(self, *argv, **config):
        """The repo specs the command asked npm for; the fake fetches none, and npm packs every other source."""
        self.fake('npm', f'case "$2" in github:*) echo "$2" >> "$HOME/specs"; exit 1;; esac\n'
                         f'exec "{shutil.which("npm")}" "$@"')
        self.configure(**config)
        (self.home / 'specs').unlink(missing_ok=True)
        self.assertEqual(1, self.npx(*argv).returncode)
        return (self.home / 'specs').read_text().splitlines()

    def test_a_repo_plugin_is_fetched_at_its_release_tag(self):
        plugin = {'name': 'kit', 'source': 'github:someone/kit-repo', 'version': '1.3.1'}
        for argv in ((), ('pack',)):
            self.assertEqual(['github:someone/kit-repo#kit--v1.3.1'], self.asked(*argv, plugins=[plugin]))

    def test_a_plugin_entrys_own_tag_wins(self):
        plugin = {'name': 'kit', 'source': 'github:someone/kit', 'version': '1.3.1', 'tag': 'release-3'}
        self.assertEqual(['github:someone/kit#release-3'], self.asked(plugins=[plugin]))

    def test_a_repo_installer_is_fetched_at_v_version(self):
        installer = {'source': 'github:someone/ai-dotfiles', 'version': VERSION}
        self.assertEqual([f'github:someone/ai-dotfiles#v{VERSION}'], self.asked(installer=installer))

    def test_a_failed_fetch_stops_the_run_and_leaves_nothing(self):
        shutil.rmtree(self.kit)
        result = self.npx()
        self.assertEqual(1, result.returncode)
        self.assertIn('could not fetch', result.stderr)
        self.assertEqual(({}, False), (tree(self.home), (self.person / 'config.lock.json').exists()))

    def test_an_installer_of_another_version_is_refused(self):
        self.configure(installer={'source': str(self.installer), 'version': '9.9.9'})
        result = self.npx()
        self.assertEqual(1, result.returncode)
        self.assertIn(f'the installer fetched is {VERSION}; config.json names 9.9.9', result.stderr)

    def test_without_python_3_11_it_says_so_and_writes_nothing(self):
        self.fake('python3', 'exit 1')
        result = self.npx()
        self.assertNotEqual(0, result.returncode)
        self.assertIn('ai-dotfiles: needs Python 3.11 or newer as python3; nothing was installed', result.stderr)
        self.assertEqual({}, tree(self.home))

    def test_an_npm_that_would_run_a_prepare_script_is_refused_before_any_fetch(self):
        self.fake('npm', '[ "$1" = --version ] && echo 10.9.2 && exit 0\ntouch "$HOME/fetched"')
        result = self.npx()
        self.assertEqual((1, 1), (result.returncode, len(result.stderr.splitlines())), result.stderr)
        self.assertIn('needs npm 11 or newer (this is 10.9.2)', result.stderr)
        self.assertEqual(({}, False), (tree(self.home), (self.person / 'config.lock.json').exists()))

    def test_no_config_or_no_installer_is_one_line(self):
        (self.person / 'config.json').unlink()
        self.assertEqual(1, len(self.npx().stderr.splitlines()))
        (self.person / 'config.json').write_text(json.dumps({'apps': {}, 'plugins': []}))
        result = self.npx()
        self.assertEqual((1, 1), (result.returncode, len(result.stderr.splitlines())))
        self.assertIn('names no installer', result.stderr)

    def test_init_writes_a_folder_with_this_package_and_fetches_nothing(self):
        (self.person / 'config.json').unlink()
        (self.home / '.claude').mkdir()
        (self.home / '.claude/CLAUDE.md').write_text('# Mine\n')
        result = self.npx('init')
        self.assertEqual(0, result.returncode, result.stderr)
        config = json.loads((self.person / 'config.json').read_text())
        self.assertEqual(VERSION, config['installer']['version'])
        self.assertIn('claude-code', config['apps'])
        self.assertEqual('# Mine\n', (self.person / 'rules.md').read_text())
        again = self.npx('init')
        self.assertEqual((1, ['ai-dotfiles: config.json is already here; init writes a new folder only']),
                         (again.returncode, again.stderr.splitlines()))

    def test_this_repo_packed_is_an_installer_that_places_the_core(self):
        self.configure(installer={'source': str(ROOT), 'version': VERSION}, plugins=[], features=['small-commits'])
        result = self.npx()
        self.assertEqual(0, result.returncode, result.stderr)
        share = self.home / f'.local/share/ai-dotfiles/{VERSION}'
        self.assertTrue((share / 'features/small-commits/feature.json').is_file())
        self.assertTrue((self.home / '.local/bin/ai-dotfiles').is_symlink())
        self.assertEqual(0, self.npx('check').returncode)


if __name__ == '__main__':
    unittest.main()
