from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from support import ROOT, load
import installer

launchd = load('install/launchd.py')

LABEL = 'com.ai-dotfiles.daily-log-day'
OLD = plistlib.dumps({  # as this step wrote it until daily-log moved to its own plugin
    'Label': LABEL, 'ai-dotfiles': 'daily-log day',
    'ProgramArguments': ['/home/.local/bin/daily-log', 'day', '--write'],
    'StartCalendarInterval': {'Hour': 4, 'Minute': 0},
})
FOREIGN = {  # what may sit at the plist's path and is not ours
    'another label, no marker': plistlib.dumps({'Label': 'com.example.other', 'ProgramArguments': ['/bin/true']}),
    'our label, no marker': plistlib.dumps({'Label': LABEL, 'ProgramArguments': ['/bin/true']}),
    'our marker, another label': plistlib.dumps({'Label': 'com.example.other', 'ai-dotfiles': 'daily-log day'}),
    'another marker value': plistlib.dumps({'Label': LABEL, 'ai-dotfiles': 'something else'}),
    'a list': plistlib.dumps([LABEL]),
    'an empty file': b'',
    'text': b'hello',
    'truncated xml': b'<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict>',
}


class LaunchdTest(unittest.TestCase):
    """The step only takes away the daily-log pass it scheduled; the daily-log plugin schedules its own."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='launchd 空間 ')
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name).resolve()
        self.plist = self.home / 'Library/LaunchAgents' / f'{LABEL}.plist'
        self.log = self.home / 'Library/Logs/ai-dotfiles/daily-log-day.log'
        self.calls = []  # every command handed to subprocess.run: none may reach the real launchctl
        self.plist_there = []  # whether the plist existed at each call
        self.statuses = {}  # launchctl verb -> the exit status to fake
        self.output = ''
        for patcher in (patch.object(launchd.subprocess, 'run', self.launchctl),
                        patch.object(launchd.sys, 'platform', 'darwin')):  # CI is Linux
            patcher.start()
            self.addCleanup(patcher.stop)

    def launchctl(self, command, **kwargs):
        self.calls.append(command)
        self.plist_there.append(self.plist.exists())
        return subprocess.CompletedProcess(command, self.statuses.get(command[1], 0), '', '')

    def old_agent(self):
        self.plist.parent.mkdir(parents=True, exist_ok=True)
        self.plist.write_bytes(OLD)
        self.log.parent.mkdir(parents=True, exist_ok=True)
        self.log.write_text('yesterday\n')

    def install(self, apply=False, uninstall=False):
        out = io.StringIO()
        try:
            with redirect_stdout(out):
                return launchd.install(self.home, apply, uninstall)
        finally:
            self.output = out.getvalue()

    def backups(self):
        return sorted((self.home / installer.STATE / 'launchd').glob('backup-*'))

    def real_home(self):
        """Make the temp home the folder launchd.load takes for the user's own (the user database's, not $HOME)."""
        patcher = patch.object(launchd, 'real_home', return_value=self.home)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, 'argv', ['launchd.py', *args]), redirect_stdout(out), redirect_stderr(err):
            status = launchd.main()
        return status, out.getvalue(), err.getvalue()

    def test_the_real_home_comes_from_the_user_database_not_the_environment(self):
        with patch.dict(os.environ, {'HOME': str(self.home)}):
            self.assertNotEqual(launchd.real_home(), self.home)
            self.assertFalse(launchd.unload(self.home))
        self.assertEqual(self.calls, [])

    def test_nothing_scheduled_means_nothing_to_do(self):
        for apply in (False, True):
            for uninstall in (False, True):
                self.assertEqual(self.install(apply, uninstall), 0)
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertEqual(self.calls, [])

    def test_the_old_agent_goes_with_a_backup_the_log_stays_and_a_second_run_does_nothing(self):
        self.old_agent()
        for uninstall in (False, True):
            self.assertEqual(self.install(uninstall=uninstall), 1)
            self.assertEqual(self.output, f'Would remove: {self.plist}\n')
        self.assertTrue(self.plist.exists())
        self.assertEqual(self.install(apply=True), 1)
        self.assertIn(f'Remove: {self.plist}', self.output)
        self.assertFalse(self.plist.exists())
        (backup,) = self.backups()
        self.assertEqual((backup / 'Library/LaunchAgents' / self.plist.name).read_bytes(), OLD)
        self.assertEqual(self.log.read_text(), 'yesterday\n')
        for uninstall in (False, True):
            self.assertEqual(self.install(apply=True, uninstall=uninstall), 0)
            self.assertEqual(self.output, '')
        self.assertEqual(list(self.plist.parent.iterdir()), [])  # nothing scheduled in its place

    def test_a_plist_it_did_not_write_is_left_alone(self):
        self.plist.parent.mkdir(parents=True)
        for what, data in FOREIGN.items():
            with self.subTest(what):
                self.plist.write_bytes(data)
                for apply, uninstall in ((False, False), (True, False), (True, True)):
                    self.assertEqual(self.install(apply, uninstall), 0)
                    self.assertIn('not the old daily-log pass; left alone', self.output)
                self.assertEqual(self.plist.read_bytes(), data)
        self.assertFalse((self.home / installer.STATE).exists())
        self.assertEqual(self.calls, [])

    def test_a_symlink_or_a_folder_in_its_place_is_left_alone(self):
        real = self.home / 'elsewhere.plist'
        real.write_bytes(OLD)  # even a copy of the old file
        self.plist.parent.mkdir(parents=True)
        self.plist.symlink_to(real)
        self.assertEqual(self.install(apply=True), 0)
        self.assertEqual((self.plist.readlink(), real.read_bytes()), (real, OLD))
        self.plist.unlink()
        self.plist.mkdir()
        self.assertEqual(self.install(apply=True), 0)
        self.assertTrue(self.plist.is_dir())
        self.assertEqual(self.calls, [])

    def test_off_macos_nothing_is_removed(self):
        """A cloud session's VM is Linux: no launchd, so the step steps aside instead of failing."""
        self.old_agent()
        with patch.object(launchd.sys, 'platform', 'linux'):
            self.assertEqual(self.install(apply=True), 0)
            self.assertEqual(self.output, 'launchd: not macOS; nothing to remove\n')
        self.assertTrue(self.plist.exists())
        self.assertEqual(self.calls, [])

    def test_in_the_real_home_the_job_is_booted_out_before_its_file_goes(self):
        self.old_agent()
        self.real_home()
        self.statuses = {'bootout': 3}  # not loaded: no error
        self.assertEqual(self.install(apply=True), 1)
        self.assertEqual(self.calls, [['launchctl', 'bootout', f'gui/{os.getuid()}/{LABEL}']])
        self.assertEqual(self.plist_there, [True])
        self.assertFalse(self.plist.exists())
        self.assertEqual(self.install(apply=True), 0)
        self.assertEqual(len(self.calls), 1)

    def test_a_preview_or_another_home_never_runs_launchctl(self):
        self.old_agent()
        self.assertEqual(self.install(apply=True), 1)
        self.old_agent()
        self.real_home()
        self.assertEqual(self.install(), 1)
        self.assertEqual(self.calls, [])

    def test_main_ends_with_the_count_the_healthcheck_reads_and_takes_no_target(self):
        self.old_agent()
        home = str(self.home)
        for args, count, there in ((['--dry-run'], 1, True), ([], 1, False), ([], 0, False)):
            with self.subTest(args, there=there):
                status, out, err = self.run_main('--home', home, *args)
                self.assertEqual((status, err, out.splitlines()[-1]), (0, '', f'launchd: {count} changes'))
                self.assertEqual(self.plist.exists(), there)
        with self.assertRaises(SystemExit):
            self.run_main('--home', home, '--target', 'claude')
        self.assertEqual(self.calls, [])

    def test_the_step_has_no_healthcheck_lines(self):
        self.assertFalse(hasattr(launchd, 'checks'))

    def test_the_source_names_no_machine_path(self):
        source = (ROOT / 'lib/install/launchd.py').read_text()
        self.assertNotRegex(source, r'/Users/[A-Za-z]|/opt/homebrew|/usr/local/Cellar')


if __name__ == '__main__':
    unittest.main()
