"""The installer on Linux (#211): `npx ai-dotfiles` itself over folder sources, every app and core feature named,
and no declared path that only macOS has. CI runs this on Linux; it runs on macOS too.

Run: python3 -m unittest discover -s scripts/tests -p 'test_installer_linux.py' -v
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from support import ROOT
from test_installer_run import SKILL_A
from installer import apps  # noqa: E402  (test_installer_run puts lib/ on the path)

VERSION = json.loads((ROOT / 'package.json').read_text())['version']
FEATURES = sorted(json.loads((ROOT / 'lib/installer/core.json').read_text())['features'])


def declared_paths(app):
    """Every path an app's declaration names, from the home folder."""
    return [*(read.path for read in app.reads), *(where.path for where in (app.mcp, app.hooks) if where)]


class DeclaredPaths(unittest.TestCase):

    def test_no_app_is_declared_in_a_folder_only_macos_has(self):
        for app in apps.declared().values():
            self.assertEqual([], [path for path in declared_paths(app) if path.startswith('Library/')], app.id)


@unittest.skipUnless(shutil.which('npx'), 'needs node and npm')
class WholeRun(unittest.TestCase):

    def test_npx_sets_up_every_app_from_folder_sources_and_check_then_passes(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        person, home, kit = root / 'my-config', root / 'home', root / 'kit'
        (kit / 'skills/alpha').mkdir(parents=True)
        (kit / 'package.json').write_text(json.dumps({'name': 'kit', 'version': '1.3.1'}))
        (kit / 'skills/alpha/SKILL.md').write_text(SKILL_A)
        for kind in ('commands', 'agents'):  # so that every folder a declaration names gets a file
            (kit / kind).mkdir()
            (kit / kind / 'beta.md').write_text('---\nname: beta\ndescription: Beta.\n---\nDo beta.\n')
        person.mkdir()
        home.mkdir()
        (person / 'rules.md').write_text('Be brief.\n')
        (person / 'config.json').write_text(json.dumps({
            'installer': {'source': str(ROOT), 'version': VERSION},
            'apps': {name: {'settings': {'probe': {'enforce': 'on'}}} if any(r.kind == 'settings' for r in app.reads)
                     else {} for name, app in apps.declared().items()},
            'features': FEATURES,
            'plugins': [{'name': 'kit', 'source': str(kit), 'version': '1.3.1'}],
            'mcp': {'docs': {'command': 'docs-server', 'args': []}}}))
        # PATH holds these programs alone: the run needs none that only macOS has, and finds no app's own command,
        # so each app's files are written on any machine alike.
        tools = root / 'tools'
        tools.mkdir()
        for tool in ('node', 'npm', 'npx', 'git', 'sh', 'tar', 'gzip', 'uname', 'dirname', 'env'):
            (tools / tool).symlink_to(shutil.which(tool))
        (tools / 'python3').symlink_to(sys.executable)
        env = {'PATH': str(tools), 'HOME': str(home), 'npm_config_offline': 'true',
               'npm_config_cache': str(root / 'npm-cache'), 'npm_config_update_notifier': 'false'}
        if 'LD_LIBRARY_PATH' in os.environ:  # CI's Python on Linux loads its own library through it
            env['LD_LIBRARY_PATH'] = os.environ['LD_LIBRARY_PATH']

        def npx(*argv):
            return subprocess.run([str(tools / 'npx'), '--yes', f'--package={ROOT}', '--', 'ai-dotfiles', *argv],
                                  cwd=person, env=env, capture_output=True, text=True, timeout=300)

        ran = npx()
        self.assertEqual(0, ran.returncode, ran.stdout + ran.stderr)
        for app in apps.declared().values():
            self.assertEqual([], [path for path in declared_paths(app) if not (home / path).exists()], app.id)
        self.assertTrue((home / '.local/bin/ai-dotfiles').resolve().is_file())
        check = npx('check')
        self.assertEqual(0, check.returncode, check.stdout + check.stderr)


if __name__ == '__main__':
    unittest.main()
