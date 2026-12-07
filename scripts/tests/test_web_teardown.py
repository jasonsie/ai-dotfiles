"""web-teardown: tests through the command, the one seam (spec #143).

Each test runs `web-teardown` as the agent or the owner would, in a throwaway home whose path holds
spaces and non-ASCII characters, with fake npm and a stub agent-browser on PATH, and checks only what
the command prints and writes. The end-to-end tests need the pinned tools (WEB_TEARDOWN_TEST_TOOLS, or
the tools folder of the real home) and skip without them.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown.py' -v
"""
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

from support import ROOT

SKILL = ROOT / 'skills/web-teardown'
SCRIPT = SKILL / 'scripts/web_teardown.py'
PINS = json.loads((SKILL / 'scripts/pins.json').read_text())
FIXTURES = Path(__file__).parent / 'fixtures/web-teardown'
REAL_HOME = str(Path.home())
BROWSER = 'chrome-158.0.8127.88'
SECRETS = ('SECRET-ALGOLIA-KEY', 'SECRET-SKU-1', 'SECRET-SKU-2', 'SECRET-SKU-3', 'SECRET-SKU-4', 'SECRET-ERROR-MESSAGE', 'SECRET-CART-ID',
           'SECRET-EMAIL', 'SECRET-TRPC-INPUT', 'SECRET-WS-TOKEN', 'SECRET-CRUMB-VALUE', 'SECRET-A11Y-NAME', 'SECRET-SOURCE-VALUE', 'SECRET-SESSION-VALUE-123', 'SECRET-GA-VALUE', 'SECRET-TRACKING-456', 'SECRET-QUERY-TOKEN-789', 'SECRET-BEARER-ABC',
           'SECRET-CSRF-DEF', 'SECRET-BODY-VALUE', 'SECRET-E2E-SESSION', 'SECRET-E2E-TOKEN', 'SECRET-E2E-BEARER')


def real_tools():
    """The pinned tools for the end-to-end tests: WEB_TEARDOWN_TEST_TOOLS, else the real home's."""
    folder = Path(os.environ.get('WEB_TEARDOWN_TEST_TOOLS') or Path(REAL_HOME) / '.local/share/web-teardown/tools')
    receipt = folder / 'installed.json'
    if not receipt.is_file():
        return None
    data = json.loads(receipt.read_text())
    pinned = all(data.get('npm', {}).get(name) == pin for name, pin in PINS['npm'].items()) \
        and data.get('fingerprints') == PINS['fingerprints']['commit']
    browser = folder / data.get('browser_executable', 'missing')
    return folder if pinned and browser.is_file() and (folder / 'node_modules/.bin/agent-browser').exists() else None


TOOLS = real_tools()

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
    (package / 'package.json').write_text(json.dumps({'name': name, 'version': version, 'bin': {name: f'bin/{name}'}}))
    (package / 'bin').mkdir(exist_ok=True)
    shutil.copy(os.environ['STUB_SOURCE'], package / 'bin' / name)
    (package / 'bin' / name).chmod(0o755)
    if name not in os.environ.get('FAKE_NPM_NO_LINK', '').split(','):  # npm skips a bin two packages claim
        bin_dir = prefix / 'node_modules/.bin'
        bin_dir.mkdir(parents=True, exist_ok=True)
        link = bin_dir / name
        if link.is_symlink() or link.exists():
            link.unlink()
        link.symlink_to(f'../{name}/bin/{name}')
'''

STUB_AGENT_BROWSER = r'''#!/usr/bin/env python3
"""Stub agent-browser: logs each call; `install` lays down a fake Chrome for Testing."""
import json, os, shutil, sys
from pathlib import Path
args = sys.argv[1:]
keep = {k: v for k, v in os.environ.items() if k.startswith('AGENT_BROWSER_')}
with open(os.environ['FAKE_LOG'], 'a') as log:
    log.write(json.dumps(['agent-browser', args, keep, sys.argv[0]]) + '\n')
version = json.loads((Path(__file__).resolve().parents[1] / 'package.json').read_text())['version']
plain = [a for a in args if a not in ('--json', '--content-boundaries')]
if Path(sys.argv[0]).name == 'har-to-openapi':  # writes its input as its output, for the tests to read
    Path(args[args.index('-o') + 1]).write_text(Path(args[0]).read_text())
    sys.exit(0)
if os.environ.get('STUB_SCRIPT'):  # scripted answers, one per call, in order: {command: [data, ...]}
    key = next((name for name in ('state', 'focus', 'wall') if plain[:1] == ['eval'] and f'web-teardown {name}' in ' '.join(plain)),
               ' '.join(plain))
    queue = Path(os.environ['FAKE_LOG'] + '.script.json')
    queues = json.loads((queue if queue.exists() else Path(os.environ['STUB_SCRIPT'])).read_text())
    if queues.get(key):
        answer = queues[key].pop(0)
        queue.write_text(json.dumps(queues))
        print(json.dumps({'success': True, 'data': answer, 'error': None}))
        sys.exit(0)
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
elif plain[:2] == ['trace', 'stop']:
    if os.environ.get('STUB_TRACE'):
        shutil.copy(os.environ['STUB_TRACE'], plain[2])
    else:
        Path(plain[2]).write_text('{"traceEvents": []}')
elif plain[:1] == ['eval'] and '--stdin' in plain:
    script = sys.stdin.read()
    known = json.loads(Path(os.environ['STUB_GLOBALS']).read_text()) if os.environ.get('STUB_GLOBALS') else {}
    found = {chain: value for chain, value in known.items() if json.dumps(chain) in script}
    print(json.dumps({'success': True, 'data': {'result': found}, 'error': None}))
elif plain[:1] == ['eval'] and '__wt' in plain[1]:
    found = json.loads(Path(os.environ['STUB_PAGE_LOG']).read_text()) if os.environ.get('STUB_PAGE_LOG') else None
    print(json.dumps({'success': True, 'data': {'result': found}, 'error': None}))
elif plain[:1] == ['eval'] and 'fetch(' in plain[1] and os.environ.get('STUB_FETCH'):  # answers by address
    import re
    wanted = json.loads(re.search(r'fetch\((".*?")', plain[1]).group(1))
    table = json.loads(Path(os.environ['STUB_FETCH']).read_text())
    answer = table.get(wanted, {'status': 404, 'type': 'text/html', 'text': 'not found'})
    print(json.dumps({'success': True, 'data': {'result': answer}, 'error': None}))
elif plain[:1] == ['eval'] and 'fetch(' in plain[1]:
    found = Path(os.environ['STUB_MAP']).read_text() if os.environ.get('STUB_MAP') else None
    print(json.dumps({'success': True, 'data': {'result': {'status': 200 if found else 404, 'text': found}}, 'error': None}))
elif plain[:1] == ['eval']:
    html = Path(os.environ['STUB_HTML']).read_text()
    print(json.dumps({'success': True, 'data': {'result': html}, 'error': None}))
elif '--unpack' in plain:
    out = Path(plain[plain.index('-o') + 1])
    out.mkdir(parents=True, exist_ok=True)
    (out / 'module-1.js').write_text('export default 1')
elif plain[:2] == ['get', 'url']:
    print(os.environ.get('STUB_URL', 'about:blank'))
elif plain[:2] == ['react', 'tree']:
    text = Path(os.environ['STUB_REACT_TREE']).read_text() if os.environ.get('STUB_REACT_TREE') else '# React component tree\n'
    print(json.dumps({'success': True, 'data': {'tree': text}, 'error': None}))
elif plain[:2] == ['react', 'suspense']:
    text = Path(os.environ['STUB_SUSPENSE']).read_text() if os.environ.get('STUB_SUSPENSE') else ''
    print(json.dumps({'success': True, 'data': {'report': text}, 'error': None}))
elif plain[:1] == ['a11y']:
    print(Path(os.environ['STUB_A11Y']).read_text() if os.environ.get('STUB_A11Y') else '{"success": true, "data": {}}')
elif plain[:1] == ['vitals']:
    print(Path(os.environ['STUB_VITALS']).read_text() if os.environ.get('STUB_VITALS') else '{"success": true, "data": {}}')
elif plain[:1] == ['cookies']:
    jar = json.loads(Path(os.environ['STUB_COOKIES']).read_text()) if os.environ.get('STUB_COOKIES') else []
    print(json.dumps({'success': True, 'data': {'cookies': jar}, 'error': None}))
else:
    print('Done')
'''


class Teardown(unittest.TestCase):
    """A throwaway home, fake npm and a stub agent-browser, and the command run in a work folder."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='web-teardown 空間 ')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.addCleanup(self.unlink_sockets, self.root)  # a test may set up again, with another home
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
        self.env['WEB_TEARDOWN_FINGERPRINTS_URL'] = self.upstream().as_uri()

    def unlink_sockets(self, home):
        """A run no test ended leaves its short socket link outside this home."""
        for base in {Path('/tmp'), Path(tempfile.gettempdir())}:
            for link in base.glob('wt-*'):
                try:
                    if os.readlink(link).startswith(f'{home}{os.sep}'):
                        link.unlink()
                except OSError:  # not a link, or another run deleted it
                    continue

    def upstream(self):
        """webappanalyzer's layout at the pinned commit, holding the tiny fixture fingerprints."""
        pin = PINS['fingerprints']
        src = self.root / 'upstream' / pin['repo'] / pin['commit'] / 'src'
        (src / 'technologies').mkdir(parents=True)
        everything = (FIXTURES / 'fingerprints/technologies.json').read_text()
        for letter in '_abcdefghijklmnopqrstuvwxyz':
            (src / 'technologies' / f'{letter}.json').write_text(everything if letter == '_' else '{}')
        shutil.copy(FIXTURES / 'fingerprints/categories.json', src / 'categories.json')
        return self.root / 'upstream'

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

    def start(self, *args, url='https://example.com/'):
        """Tools installed, then a run started; its private folder."""
        if not (self.tools / 'installed.json').exists():
            self.install_tools()
        code, out, err = self.run_cmd('start', url, *args)
        self.assertEqual(code, 0, out + err)
        return self.state / 'runs' / (self.state / 'current').read_text().strip()

    def notes(self, run):
        return json.loads((run / 'run.json').read_text())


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
        self.assertIn(f"fingerprints at {PINS['fingerprints']['commit'][:12]}", out)
        self.assertIn('--yes', out + err)
        self.assertEqual(self.calls(), [], 'nothing runs before the OK')
        self.assertFalse(self.tools.exists())

    def test_install_puts_the_pins_and_the_browser_in_the_tools_folder(self):
        self.install_tools()
        npm = self.calls('npm')
        self.assertEqual(len(npm), len(PINS['npm']), 'one install per pinned package')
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
        self.assertEqual(len(self.calls('npm')), len(PINS['npm']) + 1, 'only the moved pin is installed again')
        self.assertEqual(self.run_cmd('tools', 'check')[0], 0)

    def test_install_fetches_the_fingerprints_at_their_pinned_commit(self):
        self.install_tools()
        folder = self.tools / 'fingerprints'
        self.assertEqual(len(list((folder / 'technologies').glob('*.json'))), 27)
        self.assertTrue((folder / 'categories.json').is_file())
        receipt = json.loads((self.tools / 'installed.json').read_text())
        self.assertEqual(receipt['fingerprints'], PINS['fingerprints']['commit'])

    def test_fingerprints_from_another_commit_are_reported_and_fetched_again(self):
        self.install_tools()
        receipt = self.tools / 'installed.json'
        data = json.loads(receipt.read_text())
        data['fingerprints'] = '0' * 40
        receipt.write_text(json.dumps(data))
        code, out, err = self.run_cmd('tools', 'check')
        self.assertEqual(code, 1)
        self.assertIn('fingerprints', out + err)
        npm_calls = len(self.calls('npm'))
        self.install_tools()
        self.assertEqual(len(self.calls('npm')), npm_calls, 'only the fingerprints are fetched again')
        self.assertEqual(self.run_cmd('tools', 'check')[0], 0)

    def test_a_browser_agent_browser_already_had_is_copied_not_taken(self):
        theirs = self.home / '.agent-browser/browsers' / BROWSER
        (theirs / 'Google Chrome for Testing.app/Contents/MacOS').mkdir(parents=True)
        (theirs / 'Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing').write_text('#!/bin/sh\n')
        self.install_tools()
        self.assertTrue(theirs.is_dir(), 'another agent-browser user keeps its browser')
        self.assertTrue((self.tools / 'browsers' / BROWSER).is_dir())

    def test_a_command_npm_left_unlinked_is_found_by_its_package(self):
        self.env['FAKE_NPM_NO_LINK'] = 'wakaru'
        self.install_tools()
        self.assertFalse((self.tools / 'node_modules/.bin/wakaru').exists())
        self.assertEqual(self.run_cmd('tools', 'check')[0], 0)

    def test_remove_previews_then_deletes_the_tools_folder(self):
        self.install_tools()
        code, out, _ = self.run_cmd('tools', 'remove')
        self.assertEqual(code, 2)
        self.assertIn(str(self.tools), out)
        self.assertTrue(self.tools.exists())
        self.assertEqual(self.run_cmd('tools', 'remove', '--yes')[0], 0)
        self.assertFalse(self.tools.exists())


class RunTest(Teardown):
    """`start`, `ab` and `end`: a run's private folder, the pinned browser kept inside it, and its end."""

    def test_start_needs_the_tools(self):
        code, _, err = self.run_cmd('start', 'https://example.com/')
        self.assertEqual(code, 2)
        self.assertIn('web-teardown tools install', err)
        self.assertFalse(self.state.exists())

    def test_start_makes_an_owner_only_run_folder_with_its_notes(self):
        run = self.start()
        today = date.today().isoformat()
        self.assertEqual(run.name, f'example.com-{today}')
        for folder in (self.state, run):
            self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
        notes = self.notes(run)
        self.assertEqual(notes['url'], 'https://example.com/')
        self.assertEqual(notes['pages'], ['https://example.com/'])
        self.assertEqual(notes['report_dir'], str(self.work / 'web-teardown/example.com' / today))
        self.assertEqual(notes['status'], 'in progress')
        index = json.loads((self.state / 'index.json').read_text())
        self.assertEqual(index[run.name]['report_dir'], notes['report_dir'])

    def test_start_takes_the_report_folder_and_pages(self):
        run = self.start('--report-dir', 'notes/site', '--page', 'https://example.com/a', '--page',
                         'https://example.com/b')
        notes = self.notes(run)
        self.assertEqual(notes['report_dir'], str(self.work / 'notes/site'))
        self.assertEqual(notes['pages'], ['https://example.com/a', 'https://example.com/b'])

    def test_start_says_when_the_report_folder_is_inside_a_git_repo(self):
        (self.work / '.git').mkdir()
        self.install_tools()
        code, out, _ = self.run_cmd('start', 'https://example.com/')
        self.assertEqual(code, 0)
        self.assertIn('git repo', out)

    def test_one_run_at_a_time_and_a_second_run_that_day_gets_a_suffix(self):
        first = self.start()
        code, _, err = self.run_cmd('start', 'https://example.com/')
        self.assertEqual(code, 2)
        self.assertIn('web-teardown end', err)
        self.assertEqual(self.run_cmd('end')[0], 0)
        second = self.start()
        self.assertEqual(second.name, f'{first.name}-2')

    def test_ab_runs_the_pinned_browser_inside_the_run_folder(self):
        run = self.start()
        code, out, _ = self.run_cmd('ab', 'open', 'https://example.com/')
        self.assertEqual(code, 0)
        _, args, env, argv0 = self.calls('agent-browser')[-1]
        self.assertEqual(Path(argv0).resolve(), (self.tools / 'node_modules/agent-browser/bin/agent-browser').resolve())
        self.assertEqual(args, ['--content-boundaries', 'open', 'https://example.com/'])
        for name in ('PROFILE', 'SOCKET_DIR', 'DOWNLOAD_PATH', 'FLOWS_DIR', 'SCREENSHOT_DIR'):
            self.assertTrue(Path(env[f'AGENT_BROWSER_{name}']).resolve().is_relative_to(run), name)
        socket = Path(env['AGENT_BROWSER_SOCKET_DIR']) / 'web-teardown.sock'
        self.assertLess(len(str(socket).encode()), 104, 'a Unix socket path past the limit is refused')
        self.assertTrue(Path(env['AGENT_BROWSER_EXECUTABLE_PATH']).is_relative_to(self.tools / 'browsers'))
        self.assertIn('--disable-crash-reporter', env['AGENT_BROWSER_ARGS'])

    def test_ab_refuses_without_a_run(self):
        self.install_tools()
        code, _, err = self.run_cmd('ab', 'open', 'https://example.com/')
        self.assertEqual(code, 2)
        self.assertIn('web-teardown start', err)

    def test_end_closes_the_browser_and_deletes_its_profile_and_sockets(self):
        run = self.start()
        self.run_cmd('ab', 'open', 'https://example.com/')
        (run / 'browser/sockets/web-teardown.target').write_text('{"url": "https://example.com/"}')
        link = Path(self.calls('agent-browser')[-1][2]['AGENT_BROWSER_SOCKET_DIR'])
        code, _, _ = self.run_cmd('end')
        self.assertFalse(link.is_symlink(), 'the short link to the socket folder goes too')
        self.assertEqual(code, 0)
        self.assertEqual(self.calls('agent-browser')[-1][1][-1], 'close')
        self.assertFalse((run / 'browser/profile').exists())
        self.assertFalse((run / 'browser/sockets').exists())
        self.assertEqual(self.notes(run)['status'], 'ended')
        self.assertFalse((self.state / 'current').exists())


class CaptureTest(Teardown):
    """`capture`: the baseline pass on each named page, against the stub browser."""

    def setUp(self):
        super().setUp()
        fixture = FIXTURES / 'security-headers'
        self.env.update(STUB_HAR=str(fixture / 'first.har'), STUB_HTML=str(fixture / 'rendered.html'),
                        STUB_URL='https://shop.example/')

    def test_capture_records_each_pages_first_load_and_rendered_snapshot(self):
        run = self.start(url='https://shop.example/')
        code, out, err = self.run_cmd('capture')
        self.assertEqual(code, 0, out + err)
        page = run / 'capture/p01'
        entries = json.loads((page / 'first.har').read_text())['log']['entries']
        self.assertEqual(entries[0]['request']['url'], 'https://shop.example/')
        self.assertIn('rendered cart', (page / 'rendered.html').read_text())
        self.assertTrue((page / 'cookies.json').is_file())
        pages = json.loads((run / 'capture/pages.json').read_text())
        self.assertEqual([(p['page'], p['url']) for p in pages], [('p01', 'https://shop.example/')])
        steps = [' '.join(call[1]) for call in self.calls('agent-browser')]
        recording = steps.index('network har start')
        self.assertLess(recording, steps.index('open https://shop.example/'))
        self.assertLess(steps.index('open https://shop.example/'),
                        next(i for i, step in enumerate(steps) if step.startswith('network har stop')))

    def test_capture_takes_more_pages_and_adds_them_to_the_run(self):
        run = self.start(url='https://shop.example/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        self.assertEqual(self.run_cmd('capture', 'https://shop.example/cart')[0], 0)
        self.assertEqual(self.notes(run)['pages'], ['https://shop.example/', 'https://shop.example/cart'])
        self.assertTrue((run / 'capture/p02/first.har').is_file())
        pages = json.loads((run / 'capture/pages.json').read_text())
        self.assertEqual([p['page'] for p in pages], ['p01', 'p02'])

    def test_capture_refuses_without_a_run(self):
        self.install_tools()
        code, _, err = self.run_cmd('capture')
        self.assertEqual(code, 2)
        self.assertIn('web-teardown start', err)


class AnalyzeTest(Teardown):
    """`analyze`: numbered evidence from a capture, with nothing secret leaving the private folder."""

    def captured(self, fixture='security-headers', url='https://shop.example/'):
        """A run whose capture holds the fixture's traffic and rendered page; the run folder."""
        self.env.update(STUB_HAR=str(FIXTURES / fixture / 'first.har'), STUB_HTML=str(FIXTURES / fixture / 'rendered.html'),
                        STUB_URL=url)
        if (FIXTURES / fixture / 'cookies.json').is_file():
            self.env['STUB_COOKIES'] = str(FIXTURES / fixture / 'cookies.json')
        run = self.start(url=url)
        self.assertEqual(self.run_cmd('capture')[0], 0)
        return run

    def analyzed(self, run):
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        evidence = json.loads((run / 'evidence.json').read_text())
        markdown = (Path(self.notes(run)['report_dir']) / 'evidence.md').read_text()
        return evidence, markdown, out

    def item(self, items, kind, name):
        found = [i for i in items if i['kind'] == kind and i['name'] == name]
        self.assertEqual(len(found), 1, f'{kind} {name}: {found}')
        return found[0]

    def test_security_headers_become_numbered_evidence(self):
        evidence, markdown, _ = self.analyzed(self.captured())
        ids = [i['id'] for question in evidence['questions'].values() for i in question]
        self.assertEqual(ids, [f'E{n}' for n in range(1, len(ids) + 1)], 'one sequence across the questions')
        items = evidence['questions']['security-headers']
        self.assertIn("frame-ancestors 'none'", self.item(items, 'header', 'content-security-policy')['value'])
        self.assertIn('preload', self.item(items, 'header', 'strict-transport-security')['value'])
        self.assertFalse(self.item(items, 'header', 'x-frame-options')['present'])
        self.assertFalse(self.item(items, 'header', 'cross-origin-embedder-policy')['present'])
        self.assertEqual(self.item(items, 'meta', 'content-security-policy')['value'], 'upgrade-insecure-requests')
        session = self.item(items, 'cookie', 'session')
        self.assertEqual(session['value'], '<redacted>')
        self.assertEqual({k: session['flags'][k] for k in ('secure', 'httponly', 'samesite', 'persistent')},
                         {'secure': True, 'httponly': True, 'samesite': 'Lax', 'persistent': False})
        self.assertTrue(self.item(items, 'cookie', 'prefs')['flags']['persistent'])
        analytics = self.item(items, 'cookie', '_ga')  # only in the browser's cookie jar
        self.assertEqual((analytics['flags']['persistent'], analytics['flags']['httponly']), (True, False))
        self.assertEqual(self.item(items, 'cookie', '__Host-csrf')['flags']['prefix'], '__Host-')
        cors = self.item(items, 'cors', 'api.shop.example')
        self.assertEqual((cors['value'], cors['flags']['credentials']), ('https://shop.example', True))
        self.assertIn('| E1 |', markdown)
        self.assertIn('## Security headers', markdown)

    def test_no_secret_leaves_the_private_folder(self):
        run = self.captured()
        _, markdown, out = self.analyzed(run)
        text = (run / 'evidence.json').read_text() + markdown + out
        for secret in SECRETS:
            self.assertNotIn(secret, text)
        self.assertIn('token=<redacted>', text)
        self.assertIn('page=2', text, 'a query value that is not a credential stays')

    def test_a_site_without_them_shows_each_absence(self):
        evidence, _, _ = self.analyzed(self.captured('bare', 'http://bare.example/'))
        items = evidence['questions']['security-headers']
        headers = [i for i in items if i['kind'] == 'header']
        self.assertTrue(headers)
        self.assertFalse(any(i['present'] for i in headers))
        self.assertFalse([i for i in items if i['kind'] == 'cookie'])

    def test_analyze_needs_a_capture(self):
        self.install_tools()
        self.assertEqual(self.run_cmd('analyze')[0], 2)
        self.start()
        code, _, err = self.run_cmd('analyze')
        self.assertEqual(code, 2)
        self.assertIn('web-teardown capture', err)


class CleanupTest(Teardown):
    """`sweep` and `wipe`: the private data's life cycle; report folders are never deleted."""

    def ended_run(self, url, days_old=0, report=True):
        """A run started and ended `days_old` days ago, with a report folder holding a file."""
        run = self.start(url=url)
        self.assertEqual(self.run_cmd('end')[0], 0)
        notes = self.notes(run)
        notes['started'] = (datetime.now() - timedelta(days=days_old)).isoformat(timespec='seconds')
        (run / 'run.json').write_text(json.dumps(notes))
        (run / 'capture').mkdir(exist_ok=True)
        (run / 'capture/raw.har').write_text('{"secret": "SECRET-RAW-VALUE"}')
        if report:
            Path(notes['report_dir']).mkdir(parents=True, exist_ok=True)
            (Path(notes['report_dir']) / 'report.md').write_text('# report')
        return run

    def test_sweep_deletes_old_runs_and_leftover_profiles_and_keeps_the_run_in_progress(self):
        old = self.ended_run('https://old.example/')
        recent = self.ended_run('https://recent.example/', days_old=2)
        current = self.start(url='https://current.example/')
        notes = self.notes(old)
        notes['started'] = (datetime.now() - timedelta(days=20)).isoformat(timespec='seconds')
        (old / 'run.json').write_text(json.dumps(notes))
        (recent / 'browser/profile').mkdir(parents=True)  # left by a run that crashed
        code, out, _ = self.run_cmd('sweep')
        self.assertEqual(code, 0)
        self.assertFalse(old.exists())
        self.assertTrue((recent / 'capture/raw.har').exists())
        self.assertFalse((recent / 'browser/profile').exists())
        self.assertTrue((current / 'browser/profile').exists(), 'the run in progress keeps its browser')
        self.assertIn(old.name, out)

    def test_start_sweeps_first(self):
        old = self.ended_run('https://old.example/', days_old=15)
        self.start(url='https://new.example/')
        self.assertFalse(old.exists())

    def test_wipe_lists_everything_and_deletes_nothing_without_yes(self):
        first = self.ended_run('https://a.example/')
        second = self.ended_run('https://b.example/')
        code, out, _ = self.run_cmd('wipe')
        self.assertEqual(code, 2)
        for run in (first, second):
            self.assertTrue(run.exists())
            self.assertIn(run.name, out)
            self.assertIn(self.notes(run)['report_dir'], out)
        self.assertIn('transcripts', out)
        self.assertIn('--yes', out)

    def test_wipe_deletes_the_private_root_and_leaves_reports(self):
        run = self.ended_run('https://a.example/')
        report = Path(self.notes(run)['report_dir'])
        self.start(url='https://b.example/')
        code, out, _ = self.run_cmd('wipe', '--yes')
        self.assertEqual(code, 0)
        self.assertFalse(self.state.exists())
        self.assertTrue((report / 'report.md').exists())
        self.assertIn(str(report), out)
        closes = [call for call in self.calls('agent-browser') if call[1][-1:] == ['close']]
        self.assertTrue(closes, 'the browser the skill started is closed first')

    def test_wipe_of_one_site_deletes_only_its_runs(self):
        mine = self.ended_run('https://a.example/')
        mine_again = self.ended_run('https://a.example/')
        theirs = self.ended_run('https://b.example/')
        code, _, _ = self.run_cmd('wipe', 'a.example', '--yes')
        self.assertEqual(code, 0)
        self.assertFalse(mine.exists() or mine_again.exists())
        self.assertTrue(theirs.exists())
        index = json.loads((self.state / 'index.json').read_text())
        self.assertEqual(sorted(index), [theirs.name])


class RenderingTest(Teardown):
    """The rendering answer: the server's HTML against the rendered page, framework markers, React, page speed."""

    def captured(self, name, url, *start_args, react=False):
        folder = FIXTURES / 'rendering'
        self.env.update(STUB_HAR=str(folder / f'{name}.har'), STUB_HTML=str(folder / f'{name}.html'), STUB_URL=url,
                        STUB_VITALS=str(folder / 'vitals.json'))
        if react:
            self.env.update(STUB_REACT_TREE=str(folder / 'react-tree.txt'), STUB_SUSPENSE=str(folder / 'suspense.md'))
        if not (self.tools / 'installed.json').exists():
            self.install_tools()
        code, out, err = self.run_cmd('start', url, *start_args)
        self.assertEqual(code, 0, out + err)
        run = self.state / 'runs' / (self.state / 'current').read_text().strip()
        self.assertEqual(self.run_cmd('capture')[0], 0)
        return run

    def rendering(self, run):
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        return json.loads((run / 'evidence.json').read_text())['questions']['rendering']

    def markers(self, items):
        return {i['name'] for i in items if i['kind'] == 'marker'}

    def coverage(self, items):
        return next(i for i in items if i['kind'] == 'text')['flags']['ratio']

    def test_capture_reads_the_react_tree_suspense_and_page_speed_with_the_hook_installed(self):
        run = self.captured('ssr', 'https://docs.example/', react=True)
        page = run / 'capture/p01'
        for name in ('react-tree.txt', 'suspense.md', 'vitals.json'):
            self.assertTrue((page / name).is_file(), name)
        self.assertEqual(self.calls('agent-browser')[-1][2]['AGENT_BROWSER_ENABLE'], 'react-devtools')

    def test_a_mobile_pass_emulates_a_phone_before_each_page_loads(self):
        run = self.captured('ssr', 'https://docs.example/', '--mobile')
        self.assertTrue(self.notes(run)['mobile'])
        steps = [' '.join(call[1]) for call in self.calls('agent-browser')]
        device = next(i for i, step in enumerate(steps) if step.startswith('set device'))
        self.assertLess(device, steps.index('open https://docs.example/'))

    def test_a_server_rendered_page_with_hydration_data(self):
        items = self.rendering(self.captured('ssr', 'https://docs.example/'))
        self.assertIn('next-data', self.markers(items))
        self.assertGreaterEqual(self.coverage(items), 0.9)
        self.assertIn('x-nextjs-cache', {i['name'] for i in items if i['kind'] == 'cache-hint'})

    def test_a_client_rendered_shell(self):
        items = self.rendering(self.captured('csr', 'https://app.example/'))
        self.assertIn('empty-shell', self.markers(items))
        self.assertLess(self.coverage(items), 0.1)

    def test_streamed_server_components(self):
        items = self.rendering(self.captured('streamed', 'https://shop.example/'))
        self.assertLessEqual({'next-flight', 'streamed-suspense', 'rsc-request'}, self.markers(items))

    def test_islands(self):
        self.assertIn('astro-island', self.markers(self.rendering(self.captured('islands', 'https://blog.example/'))))

    def test_react_tree_suspense_and_page_speed_become_evidence(self):
        items = self.rendering(self.captured('ssr', 'https://docs.example/', react=True))
        react = next(i for i in items if i['kind'] == 'react')['flags']
        self.assertEqual((react['components'], react['compiler_memoized']), (5, 1))
        self.assertEqual((react['suspense_boundaries'], react['dynamic'], react['static']), (2, 1, 1))
        speed = next(i for i in items if i['kind'] == 'vitals')['flags']
        self.assertEqual((speed['fcp_ms'], speed['lcp_ms'], speed['ttfb_ms']), (228.0, 240, 24.5))
        self.assertIsNone(speed['hydration'])


class ServedCodeTest(Teardown):
    """Code evidence from the served JavaScript and its source maps, and `unpack` on request."""

    def captured(self):
        folder = FIXTURES / 'served-code'
        self.env.update(STUB_HAR=str(folder / 'first.har'), STUB_HTML=str(folder / 'rendered.html'),
                        STUB_URL='https://shop.example/', STUB_MAP=str(folder / 'app.map'))
        run = self.start(url='https://shop.example/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        return run

    def evidence(self):
        run = self.captured()
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        text = (run / 'evidence.json').read_text()
        return run, json.loads(text)['questions'], text + out

    def test_capture_fetches_each_referenced_source_map_once(self):
        run, _, _ = self.evidence()
        maps = json.loads((run / 'capture/p01/maps.json').read_text())
        self.assertEqual([(m['script'], m['map']) for m in maps],
                         [('https://shop.example/static/app.3f9a.js', 'https://shop.example/static/app.3f9a.js.map')])
        self.assertTrue((run / 'capture/p01' / maps[0]['file']).is_file())

    def test_libraries_routes_and_api_paths_come_from_the_served_code(self):
        _, questions, _ = self.evidence()
        libraries = {i['name']: i['value'] for i in questions['stack-and-hosting'] if i['kind'] == 'library'}
        self.assertEqual(libraries.get('React DOM'), '18.3.1')
        self.assertEqual(libraries.get('Sentry'), '7.99.0')
        self.assertEqual(libraries.get('jQuery'), '3.7.1')
        self.assertLessEqual({'Redux', 'TanStack Query'}, set(libraries))
        routes = {i['name'] for i in questions['routing'] if i['kind'] == 'route-string'}
        self.assertLessEqual({'/products/:id', '/account', '/cart'}, routes)
        api = [i for i in questions['api'] if i['kind'] == 'api-path']
        self.assertLessEqual({'/api/v1/products', '/graphql', 'https://api.shop.example/v1/cart'}, {i['name'] for i in api})
        where = next(i for i in api if i['name'] == '/graphql')['source']
        self.assertEqual((where['request'], where['line']), ('GET https://shop.example/static/app.3f9a.js', 6))

    def test_a_source_map_is_summarized_and_its_sources_stay_private(self):
        _, questions, text = self.evidence()
        summary = next(i for i in questions['stack-and-hosting'] if i['kind'] == 'source-map')
        self.assertEqual(summary['flags']['sources'], 5)
        self.assertLessEqual({'react-dom', '@tanstack/query-core'}, set(summary['flags']['packages']))
        self.assertIn('src/pages', summary['value'])
        self.assertNotIn('SECRET-SOURCE-VALUE', text)

    def test_unpack_runs_wakaru_on_one_served_bundle_inside_the_run_folder(self):
        run, _, _ = self.evidence()
        code, out, err = self.run_cmd('unpack', 'https://shop.example/static/app.3f9a.js')
        self.assertEqual(code, 0, out + err)
        _, args, _, argv0 = self.calls('agent-browser')[-1]
        self.assertEqual(Path(argv0).resolve(), (self.tools / 'node_modules/wakaru/bin/wakaru').resolve())
        bundle = Path(args[0])
        self.assertTrue(bundle.is_relative_to(run) and bundle.is_file())
        self.assertIn('--unpack', args)
        self.assertTrue(Path(args[args.index('-o') + 1]).is_relative_to(run))
        self.assertIn('1 file', out)


class AccessibilityTest(Teardown):
    """The accessibility answer: the axe audit's rules and impacts, landmarks, headings and ARIA."""

    def items(self):
        folder = FIXTURES / 'accessibility'
        self.env.update(STUB_HAR=str(FIXTURES / 'security-headers/first.har'), STUB_HTML=str(folder / 'rendered.html'),
                        STUB_URL='https://shop.example/', STUB_A11Y=str(folder / 'a11y.json'))
        run = self.start(url='https://shop.example/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        self.assertTrue((run / 'capture/p01/a11y.json').is_file())
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        text = (run / 'evidence.json').read_text()
        self.assertNotIn('SECRET-A11Y-NAME', text + out, 'the audit keeps rules and counts, not page content')
        return json.loads(text)['questions']['accessibility']

    def test_the_audit_and_the_page_structure_become_evidence(self):
        items = self.items()
        rules = {i['name']: i for i in items if i['kind'] == 'violation'}
        self.assertEqual((rules['color-contrast']['flags']['impact'], rules['color-contrast']['flags']['nodes']),
                         ('serious', 4))
        self.assertEqual(rules['image-alt']['flags']['impact'], 'critical')
        self.assertEqual(next(i for i in items if i['kind'] == 'incomplete')['name'], 'aria-valid-attr-value')
        structure = {i['name']: i for i in items if i['kind'] == 'structure'}
        self.assertEqual(structure['landmarks']['flags'], {'header': 1, 'nav': 1, 'main': 1, 'footer': 1})
        self.assertEqual(structure['headings']['value'], 'h1 Shop > h3 Deals (skips a level) > h2 Cart')
        self.assertEqual(structure['images-without-alt']['flags']['count'], 1)
        self.assertEqual(structure['language']['value'], 'en')
        self.assertEqual(structure['aria']['flags']['roles'], ['dialog'])


class StackTest(Teardown):
    """Stack and hosting: fingerprints over headers, cookies, meta, scripts, HTML, URL and globals."""

    def questions(self):
        folder = FIXTURES / 'stack'
        self.env.update(STUB_HAR=str(folder / 'first.har'), STUB_HTML=str(folder / 'rendered.html'),
                        STUB_URL='https://shop.example/', STUB_COOKIES=str(folder / 'cookies.json'),
                        STUB_GLOBALS=str(folder / 'globals.json'))
        run = self.start(url='https://shop.example/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        text = (run / 'evidence.json').read_text()
        for secret in SECRETS:
            self.assertNotIn(secret, text + out)
        return run, json.loads(text)['questions']['stack-and-hosting']

    def test_capture_reads_once_the_globals_the_fingerprints_name(self):
        run, _ = self.questions()
        self.assertEqual(json.loads((run / 'capture/p01/globals.json').read_text()), {'WidgetKit.version': '2.4.1'})
        self.assertEqual(len([call for call in self.calls('agent-browser') if '--stdin' in call[1]]), 1)

    def test_technologies_carry_version_categories_and_the_signal_matched(self):
        _, items = self.questions()
        found = {i['name']: i for i in items if i['kind'] == 'technology'}
        server = found['Acme Server']
        self.assertEqual((server['value'], server['flags']['categories'], server['flags']['signals']),
                         ('2.1', ['Web servers'], ['header server']))
        self.assertEqual(server['source']['request'], 'GET https://shop.example/')
        self.assertEqual(found['Acme CMS']['value'], '5.2')
        self.assertEqual(found['Acme Lang']['flags']['signals'], ['implied by Acme CMS'])
        self.assertEqual(found['Acme Lang']['flags']['confidence'], 50)
        self.assertEqual((found['Widget Kit']['value'], found['Widget Kit']['flags']['signals']),
                         ('2.4.1', ['global WidgetKit.version']))
        self.assertEqual(found['Pro App']['value'], 'Pro')
        self.assertEqual(found['Crumb Sessions']['flags']['signals'], ['cookie crumb_sid'])
        self.assertEqual(found['Glob Cookie']['flags']['signals'], ['cookie _gx_123'])
        self.assertEqual(found['Path Shop']['flags']['signals'], ['url'])
        self.assertEqual(found['Root Marker']['flags']['signals'], ['html'])
        self.assertEqual(found['Maybe Thing']['flags']['confidence'], 50)
        self.assertLessEqual({'script https://cdn.beacon.example/b.js', 'request host collect.beacon.example'},
                             set(found['Beacon Analytics']['flags']['signals']))
        self.assertLessEqual({'Needs Shop Plugin', 'Cart Addon'}, set(found))
        for absent in ('Old Widget', 'Orphan Plugin', 'Dom Only', 'Missing Platform'):
            self.assertNotIn(absent, found, 'excluded, a requirement unmet, a DOM rule, no match')

    def test_third_party_hosts_are_grouped_by_service_where_known(self):
        _, items = self.questions()
        hosts = {i['name']: i for i in items if i['kind'] == 'third-party'}
        self.assertEqual(set(hosts), {'cdn.beacon.example', 'collect.beacon.example', 'fonts.unknown.example'})
        self.assertEqual(hosts['collect.beacon.example']['value'], 'Beacon Analytics')
        self.assertEqual(hosts['collect.beacon.example']['flags']['requests'], 2)
        self.assertEqual(hosts['fonts.unknown.example']['value'], 'unknown service')

    def test_hosting_markers_name_the_server_and_the_edge(self):
        _, items = self.questions()
        hosting = {i['name']: i['value'] for i in items if i['kind'] == 'hosting'}
        self.assertEqual(hosting['server'], 'AcmeServer/2.1')
        self.assertEqual(hosting['via'], '1.1 varnish')
        self.assertEqual(hosting['cf-ray'], 'Cloudflare, edge SJC')


class ApiTest(Teardown):
    """The API answer by style, every value cut to its shape, and openapi.yaml from redacted traffic."""

    def analyzed(self):
        folder = FIXTURES / 'api'
        self.env.update(STUB_HAR=str(folder / 'first.har'), STUB_HTML=str(FIXTURES / 'bare/rendered.html'),
                        STUB_URL='https://shop.example/', STUB_PAGE_LOG=str(folder / 'page-log.json'))
        run = self.start(url='https://shop.example/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        report = Path(self.notes(run)['report_dir'])
        written = (run / 'evidence.json').read_text() + (report / 'evidence.md').read_text() + out
        if (report / 'openapi.yaml').exists():
            written += (report / 'openapi.yaml').read_text()
        for secret in SECRETS:
            self.assertNotIn(secret, written)
        items = json.loads((run / 'evidence.json').read_text())['questions']['api']
        return run, report, out, items

    def kind(self, items, kind):
        return {i['name']: i for i in items if i['kind'] == kind}

    def test_the_page_recorder_is_registered_and_its_log_kept(self):
        run, _, _, _ = self.analyzed()
        scripts = {call[2].get('AGENT_BROWSER_INIT_SCRIPTS') for call in self.calls('agent-browser')
                   if call[2].get('AGENT_BROWSER_SESSION')}  # the browser calls, not install or har-to-openapi
        self.assertEqual(len(scripts), 1)
        self.assertTrue(Path(scripts.pop()).is_file())
        log = json.loads((run / 'capture/p01/page-log.json').read_text())
        self.assertEqual(log['ws'][0]['sent'], 3)

    def test_each_api_style_in_the_capture_is_named_and_telemetry_counted_apart(self):
        _, _, _, items = self.analyzed()
        styles = self.kind(items, 'style')
        self.assertEqual(set(styles), {'REST', 'GraphQL', 'tRPC', 'gRPC-web', 'WebSocket', 'server-sent events'})
        self.assertEqual(styles['REST']['flags']['calls'], 5)
        telemetry = self.kind(items, 'telemetry')
        self.assertEqual(telemetry['www.google-analytics.com']['flags']['calls'], 1)
        self.assertEqual(telemetry['shop.example']['flags']['calls'], 1, "Cloudflare's /cdn-cgi/ calls are noise")
        self.assertIn('POST abc-dsn.algolia.net/{id}/indexes/*/queries', self.kind(items, 'endpoint'))
        self.assertFalse(any('collect' in name for name in self.kind(items, 'endpoint')))

    def test_rest_endpoints_with_pagination_versioning_naming_and_error_shapes(self):
        _, _, _, items = self.analyzed()
        endpoints = self.kind(items, 'endpoint')
        one = endpoints['GET api.shop.example/v1/products/{id}']
        self.assertEqual((one['flags']['calls'], one['flags']['statuses']), (2, [200, 404]))
        self.assertEqual(one['value'], '{id: number, name: string, variants: [{sku: string}]}')
        listing = endpoints['GET api.shop.example/v1/products']
        self.assertEqual((listing['flags']['query'], listing['flags']['pagination']), (['page', 'per_page'], 'page number'))
        self.assertTrue(listing['value'].startswith('{items: [{id: number, name: string, unit_price: number'))
        created = endpoints['POST api.shop.example/v1/cart-items']
        self.assertEqual(created['flags']['request'], '{sku: string, quantity: number}')
        errors = self.kind(items, 'error-shape')
        self.assertEqual(errors['404 GET api.shop.example/v1/products/{id}']['value'],
                         '{error: {code: string, message: string}}')
        conventions = self.kind(items, 'convention')
        self.assertEqual(conventions['versioning']['value'], 'path (v1)')
        self.assertEqual(conventions['pagination']['value'], 'page number')
        self.assertEqual(conventions['path naming']['value'], 'kebab-case')
        self.assertEqual(conventions['field naming']['value'], 'snake_case')

    def test_graphql_operations_trpc_procedures_and_grpc_web_methods(self):
        _, _, _, items = self.analyzed()
        operations = self.kind(items, 'graphql-operation')
        self.assertEqual(set(operations), {'CartQuery', 'Viewer', 'AddToCart'})
        self.assertEqual((operations['CartQuery']['value'], operations['CartQuery']['flags']['variables']),
                         ('query', '{id: string}'))
        self.assertEqual(operations['Viewer']['flags']['persisted'], 'abc123def456')
        self.assertEqual((operations['AddToCart']['value'], operations['AddToCart']['flags']['batch']), ('mutation', True))
        procedures = self.kind(items, 'trpc-procedure')
        self.assertEqual(set(procedures), {'post.byId', 'post.list'})
        self.assertEqual((procedures['post.byId']['value'], procedures['post.byId']['flags']['input']),
                         ('query, batched', '{id: string}'))
        self.assertIn('shop.v1.CartService/GetCart', self.kind(items, 'grpc-web-method'))

    def test_websockets_and_event_streams_come_from_the_page_recorder(self):
        _, _, _, items = self.analyzed()
        socket = self.kind(items, 'websocket')['wss://shop.example/socket?token=<redacted>']
        self.assertIn('graphql-transport-ws', socket['value'])
        self.assertEqual((socket['flags']['sent'], socket['flags']['received']), (3, 5))
        self.assertIn('{type: string, payload: {authToken: string}}', socket['flags']['shapes'])
        stream = self.kind(items, 'event-stream')['https://shop.example/events']
        self.assertEqual(stream['value'], 'message 4, price 2')
        self.assertEqual(stream['flags']['shapes'], ['{sku: string, price: number}'])

    def test_openapi_comes_from_redacted_traffic_without_examples(self):
        _, report, out, _ = self.analyzed()
        call = next(c for c in self.calls('agent-browser') if Path(c[3]).name == 'har-to-openapi')
        args = call[1]
        self.assertEqual(args[args.index('--examples') + 1], 'none')
        self.assertIn('--include-inference-evidence', args)
        self.assertIn('openapi.yaml', out)
        given = json.loads((report / 'openapi.yaml').read_text())  # the stub writes its input
        urls = [e['request']['url'] for e in given['log']['entries']]
        self.assertIn('https://shop.example/graphql', urls)
        self.assertFalse(any('google-analytics' in u or 'grpc' in u or 'events' in u for u in urls))
        listing = next(e for e in given['log']['entries'] if '/v1/products?' in e['request']['url'])
        self.assertEqual(json.loads(listing['response']['content']['text'])['items'][0]['created_at'], '1970-01-01T00:00:00Z')
        self.assertNotIn('Bearer', json.dumps(given))

    def test_the_openapi_step_is_skipped_without_har_to_openapi(self):
        folder = FIXTURES / 'api'
        self.env.update(STUB_HAR=str(folder / 'first.har'), STUB_HTML=str(FIXTURES / 'bare/rendered.html'),
                        STUB_URL='https://shop.example/')
        run = self.start(url='https://shop.example/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        shutil.rmtree(self.tools / 'node_modules/har-to-openapi')
        (self.tools / 'node_modules/.bin/har-to-openapi').unlink()
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        self.assertIn('openapi.yaml skipped', out)
        self.assertFalse((Path(self.notes(run)['report_dir']) / 'openapi.yaml').exists())


class JourneyTest(Teardown):
    """Journeys: steps the agent or the owner takes, each with the requests it caused and the change it made."""

    def walk(self):
        self.env.update(STUB_HAR=str(FIXTURES / 'bare/first.har'), STUB_HTML=str(FIXTURES / 'bare/rendered.html'),
                        STUB_URL='https://shop.example/')
        run = self.start(url='https://shop.example/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        self.env['STUB_SCRIPT'] = str(FIXTURES / 'journey/script.json')
        for args in (('journey', 'search to cart'), ('step', 'begin', 'search for shoes'), ('step', 'end'),
                     ('step', 'begin', 'add to cart'), ('step', 'end')):
            code, out, err = self.run_cmd(*args)
            self.assertEqual(code, 0, out + err)
        return run

    def test_start_records_the_journeys_to_walk(self):
        run = self.start('--journey', 'search to cart', '--journey', 'checkout')
        self.assertEqual(self.notes(run)['planned_journeys'], ['search to cart', 'checkout'])

    def test_a_step_needs_an_open_journey_and_comes_one_at_a_time(self):
        self.start()
        self.assertEqual(self.run_cmd('step', 'begin', 'look around')[0], 2)
        self.assertEqual(self.run_cmd('journey', 'browse')[0], 0)
        self.assertEqual(self.run_cmd('step', 'end')[0], 2)
        self.assertEqual(self.run_cmd('step', 'begin', 'look around')[0], 0)
        self.assertEqual(self.run_cmd('step', 'begin', 'look again')[0], 2)

    def test_an_owner_step_needs_the_browser_window(self):
        self.start()
        self.run_cmd('journey', 'checkout')
        code, _, err = self.run_cmd('step', 'begin', 'pay', '--by', 'owner')
        self.assertEqual(code, 2)
        self.assertIn('--headed', err)

    def test_a_headed_run_shows_the_browser_window(self):
        self.start('--headed')
        self.run_cmd('journey', 'checkout')
        self.assertEqual(self.run_cmd('step', 'begin', 'pay', '--by', 'owner')[0], 0)
        browser = [call[2] for call in self.calls('agent-browser') if call[2].get('AGENT_BROWSER_SESSION')]
        self.assertTrue(browser and all(env.get('AGENT_BROWSER_HEADED') == '1' for env in browser))

    def test_each_step_keeps_its_requests_privately_and_writes_no_flow_file(self):
        run = self.walk()
        self.assertTrue((run / 'capture/journeys/j01/s02/requests.json').is_file())
        self.assertEqual(list((run / 'browser/flows').iterdir()), [])
        self.assertFalse(any('flow' in arg for call in self.calls('agent-browser') if 'eval' not in call[1]
                             for arg in call[1]), 'no flow command; a script run in the page may say overflow')

    def test_the_flows_answer_shows_each_step_and_its_change(self):
        run = self.walk()
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        text = (run / 'evidence.json').read_text()
        for secret in SECRETS:
            self.assertNotIn(secret, text + out)
        items = json.loads(text)['questions']['flows']
        journey = next(i for i in items if i['kind'] == 'journey')
        self.assertEqual((journey['name'], journey['value']), ('j01 search to cart', '2 steps: search for shoes → add to cart'))
        self.assertEqual(journey['flags']['pages'], ['/', '/search?q=shoes', '/cart'])
        search, add = [i for i in items if i['kind'] == 'step']
        self.assertEqual(search['name'], 'j01/s01 search for shoes')
        self.assertEqual((search['flags']['navigation'], search['flags']['api'], search['flags']['telemetry']),
                         ('client-side (pushState)', ['GET api.shop.example/v1/search'], 1))
        self.assertEqual((search['flags']['cookies added'], search['flags']['storage added']), (['cart_session'], ['local: recent']))
        self.assertEqual(search['flags']['text change'], '+1,300 characters')
        self.assertEqual((add['flags']['navigation'], add['flags']['api'], add['flags']['documents']),
                         ('full load', ['POST /graphql (GraphQL)'], 1))
        self.assertEqual(add['flags']['title'], 'Search → Cart')


class RoutingTest(Teardown):
    """Routing: manifests, the route table, kinds of address, navigation types and chunks per route."""

    def items(self, journey=False):
        folder = FIXTURES / 'routing'
        self.env.update(STUB_HAR=str(folder / 'first.har'), STUB_HTML=str(folder / 'rendered.html'),
                        STUB_URL='https://shop.example/', STUB_PAGE_LOG=str(folder / 'page-log.json'))
        run = self.start(url='https://shop.example/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        if journey:
            self.env['STUB_SCRIPT'] = str(FIXTURES / 'journey/script.json')
            for args in (('journey', 'search to cart'), ('step', 'begin', 'search for shoes'), ('step', 'end'),
                         ('step', 'begin', 'add to cart'), ('step', 'end')):
                self.assertEqual(self.run_cmd(*args)[0], 0)
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        items = json.loads((run / 'evidence.json').read_text())['questions']['routing']
        return {(i['kind'], i['name']): i for i in items}

    def test_manifests_make_the_route_table_with_chunks_prerendering_and_data(self):
        found = self.items()
        self.assertEqual(found[('manifest', 'Next.js build manifest')]['value'], '4 routes')
        self.assertEqual(found[('manifest', 'Next.js SSG manifest')]['value'], '2 routes')
        self.assertEqual(found[('manifest', 'Next.js data requests')]['value'], '1 requests')
        product = found[('route', '/product/[id]')]['flags']
        self.assertEqual((product['kind'], product['chunks'], product['observed'], product['data']), ('/product/*', 3, True, True))
        self.assertTrue(found[('route', '/about')]['flags']['prerendered'])
        self.assertTrue(found[('route', '/blog/[...slug]')]['flags']['observed'], 'a catch-all serves every address below it')
        self.assertNotIn(('route', '/_app'), found)

    def test_addresses_group_into_kinds_with_numbers_and_slugs_alike(self):
        kinds = {name: item for (kind, name), item in self.items().items() if kind == 'address-kind'}
        self.assertEqual(kinds['/product/*']['value'], '3 addresses')
        self.assertEqual(kinds['/docs/*']['value'], '5 addresses', 'five literal siblings are one kind')
        self.assertEqual(kinds['/search?q=*']['value'], '2 addresses')
        self.assertEqual(kinds['/blog/*']['value'], '2 addresses', 'a two-word leaf beside slugs is a slug')
        self.assertIn('/blog/archive', kinds)
        self.assertLessEqual({'/blog/*', '/blog/*/*/hello', '/u/*', '/item/*', '/about', '/en-us/about', '/'}, set(kinds))
        self.assertFalse(any('other.example' in name for name in kinds))

    def test_navigation_types_and_the_scripts_a_client_side_step_loaded(self):
        found = self.items(journey=True)
        self.assertEqual(found[('navigation', 'history calls on load')]['value'], 'replaceState 1')
        self.assertEqual(found[('navigation', 'journey steps')]['value'], 'client-side 1, full load 1')
        self.assertIn('search.js', found[('chunks', 'j01/s01 search for shoes')]['value'])


class ExtraChecksTest(Teardown):
    """The extra checks: gated in code; one schema request per GraphQL endpoint; each API-doc address once."""

    def checked(self, answers):
        self.env.update(STUB_HAR=str(FIXTURES / 'api/first.har'), STUB_HTML=str(FIXTURES / 'bare/rendered.html'),
                        STUB_URL='https://shop.example/', STUB_FETCH=str(FIXTURES / 'checks' / answers))
        run = self.start('--extra-checks', url='https://shop.example/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        for args in (('checks',), ('checks',), ('analyze',)):
            code, out, err = self.run_cmd(*args)
            self.assertEqual(code, 0, out + err)
        return run, json.loads((run / 'evidence.json').read_text())['questions']['api']

    def fetched(self, address):
        return sum(1 for call in self.calls('agent-browser') if 'eval' in call[1] and f'fetch({json.dumps(address)}' in call[1][-1])

    def test_the_checks_refuse_unless_the_owner_said_yes(self):
        self.env.update(STUB_HAR=str(FIXTURES / 'api/first.har'), STUB_HTML=str(FIXTURES / 'bare/rendered.html'))
        run = self.start(url='https://shop.example/')
        self.assertFalse(self.notes(run)['extra_checks'])
        self.assertEqual(self.run_cmd('capture')[0], 0)
        code, _, err = self.run_cmd('checks')
        self.assertEqual(code, 2)
        self.assertIn('--extra-checks', err)
        self.assertEqual(self.fetched('https://shop.example/graphql'), 0)

    def test_one_schema_request_per_endpoint_and_each_doc_address_once(self):
        run, items = self.checked('fetch-on.json')
        self.assertTrue(self.notes(run)['extra_checks'])
        self.assertEqual(self.fetched('https://shop.example/graphql'), 1, 'checks run twice, one request')
        for origin in ('https://shop.example', 'https://api.shop.example'):
            self.assertEqual(self.fetched(origin + '/openapi.json'), 1)
            self.assertEqual(self.fetched(origin + '/swagger.json'), 1)
        schema = next(i for i in items if i['kind'] == 'schema')
        self.assertEqual(schema['value'], 'introspection on: 5 types; 3 query fields, 1 mutation fields, 0 subscription fields')
        self.assertEqual(schema['flags']['query fields'], ['cart', 'product', 'viewer'])
        docs = {i['name']: i['value'] for i in items if i['kind'] == 'api-docs'}
        self.assertTrue(docs['addresses tried'].endswith('tried, 1 found'))
        self.assertEqual(docs['https://shop.example/openapi.json'], "OpenAPI 3.0.3 'Shop API' 1.4: 3 paths")

    def test_a_refused_schema_request_is_recorded_not_worked_around(self):
        _, items = self.checked('fetch-off.json')
        schema = next(i for i in items if i['kind'] == 'schema')
        self.assertEqual(schema['value'], 'introspection off: GraphQL introspection is not allowed')
        self.assertEqual(self.fetched('https://shop.example/graphql'), 1)


class CrawlTest(Teardown):
    """The crawl: gated; one page per kind of address from links, manifests, sitemaps and robots.txt."""

    def crawled(self, *start_args, analyze=False):
        self.env.update(STUB_HAR=str(FIXTURES / 'bare/first.har'), STUB_HTML=str(FIXTURES / 'routing/rendered.html'),
                        STUB_URL='https://shop.example/', STUB_FETCH=str(FIXTURES / 'crawl/fetch.json'))
        run = self.start('--extra-checks', *start_args, url='https://shop.example/')
        for args in (('capture',), ('crawl',)) + ((('analyze',),) if analyze else ()):
            code, out, err = self.run_cmd(*args)
            self.assertEqual(code, 0, out + err)
        log = json.loads((run / 'crawl/log.json').read_text())
        return run, log, json.loads((run / 'capture/pages.json').read_text())

    def test_the_crawl_refuses_unless_the_owner_said_yes(self):
        self.start()
        code, _, err = self.run_cmd('crawl')
        self.assertEqual(code, 2)
        self.assertIn('--extra-checks', err)

    def test_one_page_per_kind_until_no_new_kind_turns_up(self):
        _, log, pages = self.crawled()
        kinds = [entry['kind'] for entry in log['visited']]
        self.assertEqual(len(kinds), len(set(kinds)), 'one page per kind')
        self.assertEqual((log['stopped'], len(kinds), len(pages)), ('no new kinds', 13, 14))
        self.assertLessEqual({'/admin', '/careers', '/blog/*/*/news', '/product/*', '/docs/*'}, set(kinds),
                             'robots.txt is read, not obeyed; sitemaps and their index are followed')
        self.assertEqual((log['sources']['robots.txt'], log['sources']['sitemap.xml']), (1, 3))

    def test_the_budget_caps_the_pages(self):
        _, log, pages = self.crawled('--crawl-budget', '3')
        self.assertEqual((len(log['visited']), log['stopped'], len(pages)), (3, 'budget spent (3 pages)', 4))

    def test_the_owner_can_stop_it(self):
        self.env.update(STUB_HAR=str(FIXTURES / 'bare/first.har'), STUB_HTML=str(FIXTURES / 'routing/rendered.html'))
        run = self.start('--extra-checks', url='https://shop.example/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        self.assertEqual(self.run_cmd('crawl', '--stop')[0], 0)
        self.assertEqual(self.run_cmd('crawl')[0], 0)
        log = json.loads((run / 'crawl/log.json').read_text())
        self.assertEqual((log['stopped'], log['visited']), ('stopped by the owner', []))
        self.assertFalse((run / 'crawl/stop').exists(), 'the next crawl runs')

    def test_the_routing_answer_lists_what_the_crawl_found(self):
        run, _, _ = self.crawled('--crawl-budget', '2', analyze=True)
        items = json.loads((run / 'evidence.json').read_text())['questions']['routing']
        summary = next(i for i in items if i['kind'] == 'crawl')
        self.assertEqual(summary['value'], '2 pages, one per kind, of 13 kinds found; budget spent (2 pages)')
        kinds = {i['name']: i for i in items if i['kind'] == 'address-kind'}
        self.assertIn('/careers', kinds)
        self.assertEqual(sum(1 for i in kinds.values() if i['flags'].get('crawled')), 2)


class FixtureSite:
    """A local site with known headers and cookies, whose page renders after a fetch."""

    PAGE = (b'<!DOCTYPE html><html><head><title>Fixture shop</title></head><body><div id="app">server</div>'
            b'<script>fetch("/api/cart?token=SECRET-E2E-TOKEN", {headers: {Authorization: "Bearer SECRET-E2E-BEARER"}})'
            b'.then(r => r.json()).then(d => { document.getElementById("app").textContent = "rendered " + d.items; });'
            b'fetch("/graphql", {method: "POST", headers: {"content-type": "application/json"}, '
            b'body: JSON.stringify({query: "query Cart { cart { items } }"})});'
            b'</script>' + b''.join(b'<a href="/item/%d">item</a>' % n for n in range(1, 13)) +
            b'<a href="/about">about</a><a href="/help">help</a><button id="add" onclick="history.pushState({}, \'\', \'/cart\'); '
            b'fetch(\'/api/add\', {method: \'POST\'})">Add</button></body></html>')

    SCHEMA = {'data': {'__schema': {'queryType': {'name': 'Query'}, 'mutationType': None, 'subscriptionType': None,
                                    'types': [{'kind': 'OBJECT', 'name': 'Query', 'fields': [{'name': 'cart'}]}]}}}
    DOC = {'openapi': '3.1.0', 'info': {'title': 'Fixture API', 'version': '1'}, 'paths': {'/api/cart': {}}}

    def __init__(self):
        page, site = self.PAGE, self
        self.introspection = True

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == '/':
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/html; charset=utf-8')
                    self.send_header('Content-Security-Policy',
                                     "default-src 'self'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
                    self.send_header('X-Content-Type-Options', 'nosniff')
                    self.send_header('Referrer-Policy', 'no-referrer')
                    self.send_header('Set-Cookie', 'session=SECRET-E2E-SESSION; Path=/; HttpOnly; SameSite=Strict')
                    self.end_headers()
                    self.wfile.write(page)
                elif self.path.startswith(('/item/', '/about', '/help')):
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/html; charset=utf-8')
                    self.end_headers()
                    self.wfile.write(b'<html><body><a href="/item/99">next</a><a href="/about">about</a></body></html>')
                elif self.path == '/openapi.json':
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.end_headers()
                    self.wfile.write(json.dumps(site.DOC).encode())
                elif self.path.startswith('/api/cart'):
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Access-Control-Allow-Origin', '*')
                    self.end_headers()
                    self.wfile.write(b'{"items": 3}')
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get('Content-Length') or 0)).decode()
                if self.path == '/graphql' and '__schema' in body:
                    answer = site.SCHEMA if site.introspection else {'errors': [{'message': 'introspection is disabled'}]}
                elif self.path == '/graphql':
                    answer = {'data': {'cart': {'items': 3}}}
                else:
                    answer = {'ok': self.path == '/api/add'}
                self.send_response(200 if self.path in ('/graphql', '/api/add') else 404)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(answer).encode())

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.httpd.server_address[1]}'

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@unittest.skipUnless(TOOLS, 'needs the pinned tools: web-teardown tools install, or WEB_TEARDOWN_TEST_TOOLS')
class EndToEndTest(Teardown):
    """A real run with the pinned agent-browser and Chrome for Testing, against a local site."""

    def setUp(self):
        super().setUp()
        self.tools.parent.mkdir(parents=True)
        self.tools.symlink_to(TOOLS, target_is_directory=True)
        self.site = FixtureSite()
        self.addCleanup(self.site.close)

    def test_a_run_on_a_local_site(self):
        code, out, err = self.run_cmd('start', self.site.url + '/')
        self.assertEqual(code, 0, out + err)
        run = self.state / 'runs' / (self.state / 'current').read_text().strip()
        self.addCleanup(self.run_cmd, 'end')
        code, out, err = self.run_cmd('capture')
        self.assertEqual(code, 0, out + err)
        self.assertIn('rendered 3', (run / 'capture/p01/rendered.html').read_text())
        self.assertTrue((run / 'capture/p01/globals.json').is_file())
        entries = json.loads((run / 'capture/p01/first.har').read_text())['log']['entries']
        document = next(e for e in entries if e.get('_resourceType') == 'Document')
        self.assertIn('frame-ancestors', json.dumps(document['response']['headers']))
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        evidence = (run / 'evidence.json').read_text()
        markdown = (Path(json.loads((run / 'run.json').read_text())['report_dir']) / 'evidence.md').read_text()
        items = json.loads(evidence)['questions']['security-headers']
        csp = next(i for i in items if i['kind'] == 'header' and i['name'] == 'content-security-policy')
        self.assertIn("frame-ancestors 'none'", csp['value'])
        session = next(i for i in items if i['kind'] == 'cookie' and i['name'] == 'session')
        self.assertTrue(session['flags']['httponly'])
        for secret in SECRETS:
            self.assertNotIn(secret, evidence + markdown + out)
        self.assertEqual(self.run_cmd('end')[0], 0)
        self.assertFalse((run / 'browser/profile').exists())

    def test_a_journey_step_on_a_local_site(self):
        self.assertEqual(self.run_cmd('start', self.site.url + '/')[0], 0)
        run = self.state / 'runs' / (self.state / 'current').read_text().strip()
        self.addCleanup(self.run_cmd, 'end')
        for args in (('capture',), ('journey', 'add to cart'), ('step', 'begin', 'press Add'), ('ab', 'click', '#add'),
                     ('step', 'end'), ('analyze',)):
            code, out, err = self.run_cmd(*args)
            self.assertEqual(code, 0, out + err)
        flows = json.loads((run / 'evidence.json').read_text())['questions']['flows']
        step = next(i for i in flows if i['kind'] == 'step')
        self.assertEqual(step['flags']['navigation'], 'client-side (pushState)')
        self.assertIn('POST /api/add', step['flags']['api'])

    def test_extra_checks_on_a_local_site_with_introspection_on_and_off(self):
        for introspection, expected in ((True, 'introspection on'), (False, 'introspection off')):
            self.site.introspection = introspection
            self.assertEqual(self.run_cmd('start', self.site.url + '/', '--extra-checks')[0], 0)
            run = self.state / 'runs' / (self.state / 'current').read_text().strip()
            for args in (('capture',), ('checks',), ('analyze',)):
                code, out, err = self.run_cmd(*args)
                self.assertEqual(code, 0, out + err)
            items = json.loads((run / 'evidence.json').read_text())['questions']['api']
            self.assertTrue(next(i for i in items if i['kind'] == 'schema')['value'].startswith(expected))
            docs = [i for i in items if i['kind'] == 'api-docs' and i['name'].endswith('/openapi.json')]
            self.assertEqual(docs[0]['value'], "OpenAPI 3.1.0 'Fixture API' 1: 1 paths")
            self.assertEqual(self.run_cmd('end')[0], 0)

    def test_a_crawl_opens_one_page_per_kind_within_the_budget(self):
        for budget, visited in ((None, 3), ('1', 1)):
            self.assertEqual(self.run_cmd('start', self.site.url + '/', '--extra-checks')[0], 0)
            run = self.state / 'runs' / (self.state / 'current').read_text().strip()
            for args in (('capture',), ('crawl',) + (('--budget', budget) if budget else ())):
                code, out, err = self.run_cmd(*args)
                self.assertEqual(code, 0, out + err)
            log = json.loads((run / 'crawl/log.json').read_text())
            self.assertEqual(len(log['visited']), visited)
            self.assertEqual(len({entry['kind'] for entry in log['visited']}), visited)
            self.assertEqual(len(json.loads((run / 'capture/pages.json').read_text())), 1 + visited)
            self.assertEqual(self.run_cmd('end')[0], 0)

    def test_wipe_leaves_nothing_behind(self):
        began = datetime.now().timestamp() - 1
        self.assertEqual(self.run_cmd('start', self.site.url + '/')[0], 0)
        self.assertEqual(self.run_cmd('capture')[0], 0)
        self.assertEqual(self.run_cmd('wipe', '--yes')[0], 0)
        self.assertFalse(self.state.exists())
        host = self.site.url.split('//', 1)[1].encode()
        places = [self.home / '.agent-browser', Path(tempfile.gettempdir()), Path('/tmp')]
        found = []
        for place in places:
            for path in (place.rglob('*') if place.is_dir() else []):
                try:
                    if path.is_file() and not path.is_symlink() and path.stat().st_mtime >= began \
                            and host in path.read_bytes():
                        found.append(str(path))
                except OSError:
                    continue
        self.assertEqual(found, [])
        links = [p for p in Path(tempfile.gettempdir()).glob('wt-*') if p.is_symlink()]
        self.assertFalse([p for p in links if str(self.state) in os.readlink(p)])


if __name__ == '__main__':
    unittest.main()
