"""web-teardown: tests through the command, the one seam (spec #143).

Each test runs `web-teardown` as the agent or the owner would, in a throwaway home whose path holds
spaces and non-ASCII characters, with fake npm and a stub agent-browser on PATH, and checks only what
the command prints and writes. The end-to-end tests need the pinned tools (WEB_TEARDOWN_TEST_TOOLS, or
the tools folder of the real home) and skip without them.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown.py' -v
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from support import ROOT

SKILL = ROOT / 'skills/web-teardown'
SCRIPT = SKILL / 'scripts/web_teardown.py'
PINS = json.loads((SKILL / 'scripts/pins.json').read_text())
FIXTURES = Path(__file__).parent / 'fixtures/web-teardown'
REAL_HOME = str(Path.home())
BROWSER = 'chrome-158.0.8127.88'

FAKE_NPM = r'''#!/usr/bin/env python3
"""Fake npm: `npm install --prefix <dir> <pkg>@<version> ...` installs a stub package."""
import json, os, shutil, sys
from pathlib import Path
args = sys.argv[1:]
with open(os.environ['FAKE_LOG'], 'a') as log:
    log.write(json.dumps(['npm', *args]) + '\n')
prefix = Path(args[args.index('--prefix') + 1])
for spec in (a for a in args[1:] if '@' in a and not a.startswith('-')):
    name, version = spec.rsplit('@', 1)
    package = prefix / 'node_modules' / name
    package.mkdir(parents=True, exist_ok=True)
    (package / 'package.json').write_text(json.dumps({'name': name, 'version': version}))
    bin_dir = prefix / 'node_modules/.bin'
    bin_dir.mkdir(parents=True, exist_ok=True)
    stub = bin_dir / name
    shutil.copy(os.environ['STUB_SOURCE'], stub)
    stub.chmod(0o755)
'''

STUB_AGENT_BROWSER = r'''#!/usr/bin/env python3
"""Stub agent-browser: logs each call; `install` lays down a fake Chrome for Testing."""
import json, os, shutil, sys
from pathlib import Path
args = sys.argv[1:]
keep = {k: v for k, v in os.environ.items() if k.startswith('AGENT_BROWSER_')}
with open(os.environ['FAKE_LOG'], 'a') as log:
    log.write(json.dumps(['agent-browser', args, keep, sys.argv[0]]) + '\n')
version = json.loads((Path(__file__).resolve().parents[1] / 'agent-browser/package.json').read_text())['version']
plain = [a for a in args if a not in ('--json', '--content-boundaries')]
if plain == ['--version']:
    print(f'agent-browser {version}')
elif plain[:1] == ['install']:
    app = Path.home() / '.agent-browser/browsers/chrome-158.0.8127.88'
    exe = app / 'Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_text('#!/bin/sh\n')
    exe.chmod(0o755)
    print('Chrome 158.0.8127.88 installed successfully')
    print(f'  Location: {app}')
elif plain[:3] == ['network', 'har', 'stop']:
    shutil.copy(os.environ['STUB_HAR'], plain[3])
    print(f'HAR saved to {plain[3]}')
elif plain[:1] == ['eval']:
    html = Path(os.environ['STUB_HTML']).read_text()
    print(json.dumps({'success': True, 'data': {'result': html}, 'error': None}))
elif plain[:2] == ['get', 'url']:
    print(os.environ.get('STUB_URL', 'about:blank'))
else:
    print('Done')
'''


class Teardown(unittest.TestCase):
    """A throwaway home, fake npm and a stub agent-browser, and the command run in a work folder."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='web-teardown 空間 ')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.home = self.root / 'home'
        self.work = self.root / 'work'
        fake_bin = self.root / 'bin'
        for folder in (self.home, self.work, fake_bin):
            folder.mkdir()
        self.log = self.root / 'calls.log'
        stub = self.root / 'agent-browser-stub'
        stub.write_text(STUB_AGENT_BROWSER)
        npm = fake_bin / 'npm'
        npm.write_text(FAKE_NPM)
        npm.chmod(0o755)
        self.env = {'HOME': str(self.home), 'PATH': f'{fake_bin}{os.pathsep}/usr/bin{os.pathsep}/bin',
                    'LANG': 'en_US.UTF-8', 'FAKE_LOG': str(self.log), 'STUB_SOURCE': str(stub)}
        self.tools = self.home / '.local/share/web-teardown/tools'
        self.state = self.home / '.local/state/web-teardown'

    def run_cmd(self, *args, stdin=''):
        """(exit status, stdout, stderr) of one call; no machine path may show in its output."""
        done = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.work, env=self.env, input=stdin,
                              capture_output=True, text=True, timeout=120)
        self.assertNotIn(REAL_HOME, done.stdout + done.stderr)
        return done.returncode, done.stdout, done.stderr

    def calls(self, tool=None):
        """The fake npm and stub agent-browser calls so far, oldest first."""
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        return [call for call in map(json.loads, lines) if tool is None or call[0] == tool]

    def install_tools(self):
        code, out, err = self.run_cmd('tools', 'install', '--yes')
        self.assertEqual(code, 0, out + err)


class ToolsTest(Teardown):
    """`tools install`, `check` and `remove`: the pinned tools in their own folder."""

    def test_check_names_what_is_missing_and_the_fix(self):
        code, out, err = self.run_cmd('tools', 'check')
        self.assertEqual(code, 1)
        self.assertIn('agent-browser', out + err)
        self.assertIn('web-teardown tools install', out + err)

    def test_install_says_what_it_downloads_and_waits_for_an_ok(self):
        code, out, err = self.run_cmd('tools', 'install')
        self.assertEqual(code, 2)
        self.assertIn(f"agent-browser {PINS['npm']['agent-browser']}", out)
        self.assertIn('Chrome for Testing', out)
        self.assertIn('--yes', out + err)
        self.assertEqual(self.calls(), [], 'nothing runs before the OK')
        self.assertFalse(self.tools.exists())

    def test_install_puts_the_pins_and_the_browser_in_the_tools_folder(self):
        self.install_tools()
        npm = self.calls('npm')
        self.assertEqual(len(npm), 1)
        self.assertIn(f"agent-browser@{PINS['npm']['agent-browser']}", npm[0])
        self.assertIn(str(self.tools), npm[0])
        exe = self.tools / 'browsers' / BROWSER / 'Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'
        self.assertTrue(exe.is_file())
        self.assertFalse((self.home / '.agent-browser').exists(), 'the download is moved out, nothing left behind')
        self.assertEqual(self.run_cmd('tools', 'check')[0], 0)

    def test_install_again_changes_nothing(self):
        self.install_tools()
        before = len(self.calls())
        code, out, _ = self.run_cmd('tools', 'install', '--yes')
        self.assertEqual(code, 0)
        self.assertEqual(len(self.calls()), before)
        self.assertIn('already', out)

    def test_a_moved_pin_is_reported_and_reinstalled(self):
        self.install_tools()
        receipt = self.tools / 'installed.json'
        data = json.loads(receipt.read_text())
        data['npm']['agent-browser'] = '0.1.0'
        receipt.write_text(json.dumps(data))
        code, out, err = self.run_cmd('tools', 'check')
        self.assertEqual(code, 1)
        self.assertIn('0.1.0', out + err)
        self.install_tools()
        self.assertEqual(len(self.calls('npm')), 2)
        self.assertEqual(self.run_cmd('tools', 'check')[0], 0)

    def test_a_browser_agent_browser_already_had_is_copied_not_taken(self):
        theirs = self.home / '.agent-browser/browsers' / BROWSER
        (theirs / 'Google Chrome for Testing.app/Contents/MacOS').mkdir(parents=True)
        (theirs / 'Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing').write_text('#!/bin/sh\n')
        self.install_tools()
        self.assertTrue(theirs.is_dir(), 'another agent-browser user keeps its browser')
        self.assertTrue((self.tools / 'browsers' / BROWSER).is_dir())

    def test_remove_previews_then_deletes_the_tools_folder(self):
        self.install_tools()
        code, out, _ = self.run_cmd('tools', 'remove')
        self.assertEqual(code, 2)
        self.assertIn(str(self.tools), out)
        self.assertTrue(self.tools.exists())
        self.assertEqual(self.run_cmd('tools', 'remove', '--yes')[0], 0)
        self.assertFalse(self.tools.exists())


if __name__ == '__main__':
    unittest.main()
