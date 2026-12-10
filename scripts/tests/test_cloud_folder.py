"""A cloud session runs the one command on a person's folder (#212), simulated: scripts/cloud/setup.sh over a copy
of the repo, then the SessionStart hook it left in the VM's settings, as the session runs it. The folder is a local
git repository and every source in it a local folder, so no network.

Run: python3 -m unittest discover -s scripts/tests -p 'test_cloud_folder.py' -v
"""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from support import ROOT

sys.path.insert(0, str(ROOT / 'scripts'))
import cloud_session

NODE = shutil.which('node') and shutil.which('npm') and shutil.which('npx')
VERSION = json.loads((ROOT / 'package.json').read_text())['version']
LOCAL_ONLY = set(json.loads((ROOT / 'config/cloud.json').read_text())['local_only'])
RULES = 'These are the rules of my own folder.\n'


def skill(name):
    return f'---\nname: {name}\ndescription: The {name} skill.\n---\nDo {name}.\n'


@unittest.skipUnless(NODE, 'needs node, npm and npx')
class CloudFolder(unittest.TestCase):

    def setUp(self):
        self.temp = Path(tempfile.mkdtemp(prefix='cloud folder '))
        self.addCleanup(shutil.rmtree, self.temp, ignore_errors=True)
        self.checkout = self.temp / 'ai-dotfiles'
        for folder in ('bin', 'scripts', 'lib', 'config', 'skills', 'features', 'docs/upstream'):
            shutil.copytree(ROOT / folder, self.checkout / folder, ignore=shutil.ignore_patterns('__pycache__'))
        for file in ('package.json', 'install.sh'):
            shutil.copy2(ROOT / file, self.checkout / file)
        shutil.rmtree(self.checkout / 'lib/install', ignore_errors=True)  # neither step needs the old installer
        for file in ('ai-clis.json', 'cli-settings.json', 'plugins.json', 'mcp-servers.json', 'global-agents.md'):
            (self.checkout / 'config' / file).unlink(missing_ok=True)
        self.home, self.clone = self.temp / 'root', self.temp / 'my-folder'
        self.home.mkdir()
        stubs = self.temp / 'stubs'  # no plugin of config/cloud.json is cloned: its git fails
        stubs.mkdir()
        (stubs / 'git').write_text('#!/bin/sh\nexit 128\n')
        (stubs / 'git').chmod(0o755)
        tools = self.temp / 'tools'
        tools.mkdir()
        (tools / 'python3').symlink_to(sys.executable)
        for name in ('node', 'npm', 'npx', 'git'):
            (tools / name).symlink_to(shutil.which(name))
        base = {key: value for key, value in os.environ.items() if not key.startswith(('AI_', 'CLAUDE', 'GIT_'))}
        base |= {'HOME': str(self.home), 'npm_config_offline': 'true'}
        self.setup_env = {**base, 'PATH': f'{stubs}:{tools}:/usr/bin:/bin', 'PYTHON': sys.executable,
                          'AI_PLUGINS_DIR': str(self.temp / 'plugins'), 'AI_DOTFILES_BIN': str(self.temp / 'bin'),
                          'AI_DOTFILES_REPORT': str(self.temp / 'setup.txt'), 'CLAUDE_CODE_REMOTE': 'true'}
        self.session_env = {**base, 'PATH': f'{tools}:/usr/bin:/bin', 'CLAUDE_CODE_REMOTE': 'true',
                            'AI_DOTFILES_FOLDER_DIR': str(self.clone)}
        self.folder = self.person_folder()

    def person_folder(self):
        """A person's folder as a git repository: rules, one plugin inside it, the core's features."""
        folder = self.temp / 'their repo'
        kit = folder / 'kit'
        for name in ('alpha', 'approve'):
            (kit / 'skills' / name).mkdir(parents=True)
            (kit / 'skills' / name / 'SKILL.md').write_text(skill(name))
        (kit / 'package.json').write_text(json.dumps({'name': 'kit', 'version': '1.0.0'}))
        (folder / 'rules.md').write_text(RULES)
        (folder / 'config.json').write_text(json.dumps({
            'installer': {'source': str(self.checkout), 'version': VERSION}, 'apps': {'claude-code': {}},
            'features': ['small-commits', 'worktree-guard', 'git', 'herdr-title'],
            'plugins': [{'name': 'kit', 'source': './kit', 'version': '1.0.0'}]}))
        git = ['git', '-C', str(folder), '-c', 'user.name=t', '-c', 'user.email=t@example.com',
               '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null']
        for step in (['init', '--quiet'], ['add', '-A'], ['commit', '--quiet', '-m', 'folder']):
            subprocess.run(git + step, check=True, capture_output=True)
        return folder

    def setup_vm(self):
        run = subprocess.run(['bash', str(self.checkout / 'scripts/cloud/setup.sh')], env=self.setup_env,
                             capture_output=True, text=True, timeout=300)
        self.assertEqual(0, run.returncode, run.stdout + run.stderr)
        return (self.temp / 'setup.txt').read_text()

    def settings(self):
        return json.loads((self.home / '.claude/settings.json').read_text())

    def folder_hooks(self):
        return [hook for group in self.settings()['hooks'].get('SessionStart', []) for hook in group['hooks']
                if 'cloud_session.py' in hook['command']]

    def start_session(self, folder=None, **extra):
        """The hook as the session runs it. Its stdin stays open, so a command that waited for a key would hang."""
        [hook] = self.folder_hooks()
        env = {**self.session_env, **({'AI_DOTFILES_FOLDER': str(folder)} if folder else {}), **extra}
        read, write = os.pipe()
        try:
            run = subprocess.run(['bash', '-c', hook['command']], env=env, stdin=read, capture_output=True,
                                 text=True, timeout=hook['timeout'], cwd=self.temp)
        finally:
            os.close(read)
            os.close(write)
        self.assertEqual(0, run.returncode, run.stderr)
        return json.loads(run.stdout) if run.stdout else None

    def gate_entries(self):
        return [hook['command'] for group in self.settings()['hooks'].get('PreToolUse', []) for hook in group['hooks']
                if 'ai-dotfiles hook pre' in hook['command']]

    def skills(self):
        return {path.name for path in (self.home / '.claude/skills').iterdir()}

    def usable(self):
        """What the cloud setup installed is all there: the command and the hook that tries again."""
        self.assertTrue((self.temp / 'bin/ai-dotfiles').is_symlink())
        self.assertEqual(1, len(self.folder_hooks()))

    def test_the_setup_leaves_one_session_start_hook_and_names_the_variable(self):
        report = self.setup_vm()
        self.assertIn('ok   folder', report)
        self.assertIn('AI_DOTFILES_FOLDER', report)
        self.assertTrue(report.splitlines()[-1].startswith('info env        CLAUDE_CODE_PLUGIN_DIRS='), report)
        self.setup_vm()
        self.assertEqual(1, len(self.folder_hooks()))

    def test_the_folder_is_cloned_and_the_command_runs_to_its_end(self):
        self.setup_vm()
        reply = self.start_session(self.folder)['hookSpecificOutput']
        log = Path(f'{self.clone}.log').read_text()
        self.assertTrue((self.clone / 'config.json').is_file(), log)
        self.assertTrue((self.clone / '.local/installed.json').is_file(), log)
        self.assertEqual(('SessionStart', True), (reply['hookEventName'], reply.get('reloadSkills')), reply)
        self.assertIn(RULES.strip(), reply['additionalContext'])
        self.assertEqual(RULES, (self.home / '.claude/CLAUDE.md').read_text(), log)
        self.assertEqual(skill('alpha'), (self.home / '.claude/skills/alpha/SKILL.md').read_text())
        self.assertEqual(1, len(self.gate_entries()), "the commit gate's door entry")
        self.assertIn('small-commits', self.skills())
        self.assertEqual(set(), self.skills() & LOCAL_ONLY, 'skills a cloud session cannot run')
        self.assertEqual(1, len(self.folder_hooks()), 'the run keeps the hook that started it')
        # A restored or rebuilt VM starts Claude Code again.
        again = self.start_session(self.folder)['hookSpecificOutput']
        self.assertNotIn('failed', again['additionalContext'])

    def test_a_folder_that_cannot_be_cloned_is_said_and_the_session_stays_usable(self):
        self.setup_vm()
        missing = self.temp / 'no such repo'
        reply = self.start_session(missing)
        self.assertIn(f'could not clone {missing}', reply['systemMessage'])
        self.assertIn(f'could not clone {missing}', reply['hookSpecificOutput']['additionalContext'])
        self.assertFalse(self.clone.exists())
        self.usable()

    def test_a_clone_stopped_half_way_is_not_used_again(self):
        self.setup_vm()
        half = self.temp / 'tools/git'
        real = os.readlink(half)
        half.unlink()
        half.write_text('#!/bin/sh\nfor last; do :; done\nmkdir -p "$last/.git"\nexit 128\n')
        half.chmod(0o755)
        self.assertIn('could not clone', self.start_session(self.folder)['systemMessage'])
        self.assertFalse(self.clone.exists())
        half.unlink()
        half.symlink_to(real)
        self.assertNotIn('systemMessage', self.start_session(self.folder))

    def test_a_password_in_the_address_reaches_neither_the_reply_nor_the_log(self):
        self.setup_vm()
        git = self.temp / 'tools/git'
        git.unlink()
        git.write_text('#!/bin/sh\nshift 5\necho "fatal: unable to access \'$1/\'" >&2\nexit 128\n')
        git.chmod(0o755)
        for address in ('https://user:SECRETTOKEN@host.invalid/x/y', 'https://SECRETTOKEN@host.invalid/x/y',
                        'https://user:SECRET@TOKEN@host.invalid/x/y', 'SECRETTOKEN@host.invalid:x/y'):
            with self.subTest(address=address):
                reply = self.start_session(address)
                log = Path(f'{self.clone}.log').read_text()
                self.assertNotIn('SECRET', json.dumps(reply) + log)
                self.assertNotIn('TOKEN@', json.dumps(reply) + log)
                self.assertIn('could not clone', reply['systemMessage'])
                self.assertIn('host.invalid', reply['systemMessage'])
                self.assertIn('fatal: unable to access', log)

    def test_a_plugin_that_cannot_be_fetched_is_said_and_the_session_stays_usable(self):
        self.setup_vm()
        shutil.rmtree(self.folder / 'kit')
        subprocess.run(['git', '-C', str(self.folder), '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                        '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null', 'commit', '--quiet', '-am',
                        'no kit'], check=True, capture_output=True)
        reply = self.start_session(self.folder)
        self.assertIn('could not fetch', reply['systemMessage'])
        self.assertIn('kit', reply['systemMessage'])
        self.usable()

    def test_without_the_variable_the_session_is_told_what_it_lacks_and_how_to_set_it(self):
        self.setup_vm()
        for extra in ({}, {'AI_DOTFILES_FOLDER': '  '}):
            with self.subTest(extra):
                reply = self.start_session(**extra)
                message = reply['systemMessage']
                self.assertEqual(message, reply['hookSpecificOutput']['additionalContext'])
                self.assertEqual(1, len(message.splitlines()))
                self.assertIn('no rules, settings or skills', message)
                self.assertIn('AI_DOTFILES_FOLDER=<git URL', message)
        self.assertFalse(self.clone.exists())

    def test_off_the_cloud_the_hook_does_nothing(self):
        self.setup_vm()
        self.assertIsNone(self.start_session(CLAUDE_CODE_REMOTE='false'))
        self.assertIsNone(self.start_session(self.folder, CLAUDE_CODE_REMOTE='false'))
        self.assertFalse(self.clone.exists())


class TimeoutStop(unittest.TestCase):
    """The kill at a timeout, with stand-in commands and short waits."""

    def setUp(self):
        self.temp = Path(tempfile.mkdtemp(prefix='cloud stop '))
        self.addCleanup(shutil.rmtree, self.temp, ignore_errors=True)
        self.log = self.temp / 'log'

    def test_a_command_gone_at_the_timeout_leaves_no_half_clone_and_says_the_timeout(self):
        stub = self.temp / 'git'
        stub.write_text('#!/bin/sh\nfor last; do :; done\nmkdir -p "$last/.git"\nexec sleep 30\n')
        stub.chmod(0o755)
        clone, real = self.temp / 'clone', os.killpg

        def gone(group, number):
            real(group, signal.SIGKILL)
            raise ProcessLookupError(3, 'No such process')

        with mock.patch.dict(os.environ, {'PATH': f'{self.temp}:/usr/bin:/bin'}), \
                mock.patch.object(cloud_session, 'CLONE_TIMEOUT', 1), mock.patch.object(os, 'killpg', gone):
            failed = cloud_session.set_up('the address', clone, self.log)
        self.assertEqual('could not clone the address: ai-dotfiles: stopped after 1 seconds', failed)
        self.assertFalse(clone.exists())

    def test_the_clone_does_not_keep_the_token_of_its_address(self):
        clone, real = self.temp / 'clone', cloud_session.finished
        address = 'https://user:SECRETTOKEN@host.invalid/x/y'

        def fake(command, log, timeout, **options):
            if command[:2] == ['git', 'clone']:  # a clone as git leaves it: the address as given, in .git/config
                subprocess.run(['git', 'init', '-q', command[-1]], check=True)
                subprocess.run(['git', '-C', command[-1], 'remote', 'add', 'origin', command[-2]], check=True)
                return True
            return real(command, log, timeout, **options) if command[0] == 'git' else True

        with mock.patch.object(cloud_session, 'finished', fake):
            self.assertEqual('', cloud_session.set_up(address, clone, self.log))
        self.assertNotIn('SECRET', (clone / '.git/config').read_text())
        url = subprocess.run(['git', '-C', str(clone), 'remote', 'get-url', 'origin'], capture_output=True,
                             text=True, check=True).stdout.strip()
        self.assertEqual('https://host.invalid/x/y', url)

    def test_an_address_with_no_login_or_an_ssh_user_is_left_as_it_is(self):
        for address in ('https://host.invalid/x/y', 'git@host.invalid:x/y', 'ssh://git@host.invalid/x/y'):
            with self.subTest(address=address):
                clone, calls = self.temp / 'clone', []
                subprocess.run(['git', 'init', '-q', str(clone)], check=True)
                subprocess.run(['git', '-C', str(clone), 'remote', 'add', 'origin', address], check=True)

                def fake(command, log, timeout, **options):
                    calls.append(command)
                    return True

                with mock.patch.object(cloud_session, 'finished', fake):
                    cloud_session.set_up(address, clone, self.log)
                self.assertFalse([call for call in calls if 'set-url' in call])
                shutil.rmtree(clone)

    def test_a_clone_left_by_an_earlier_start_loses_its_token_and_a_failure_is_logged(self):
        clone = self.temp / 'clone'
        subprocess.run(['git', 'init', '-q', str(clone)], check=True)
        subprocess.run(['git', '-C', str(clone), 'remote', 'add', 'origin',
                        'https://old:SECRETTOKEN@host.invalid/a@b'], check=True)
        calls = []

        def fake(command, log, timeout, **options):
            calls.append(command)
            return 'set-url' not in command

        with mock.patch.object(cloud_session, 'finished', fake):  # the variable's address holds no login
            self.assertEqual('', cloud_session.set_up('https://host.invalid/x/y', clone, self.log))
        self.assertEqual([['git', '-C', str(clone), 'remote', 'set-url', 'origin', 'https://host.invalid/a@b']],
                         [call for call in calls if 'set-url' in call])
        self.assertIn('could not take the login out', self.log.read_text())
        self.assertNotIn('SECRET', self.log.read_text())

    def test_term_is_sent_first_and_kill_only_after_a_wait(self):
        sent, real = [], os.killpg

        def record(group, number):
            sent.append(number)
            real(group, number)

        with self.log.open('w') as out, mock.patch.object(cloud_session, 'STOP_WAIT', 0.2, create=True), \
                mock.patch.object(os, 'killpg', record):
            self.assertFalse(cloud_session.finished(['/bin/sh', '-c', 'trap "" TERM; sleep 30'], out, 0.5))
        self.assertEqual([signal.SIGTERM, signal.SIGKILL], sent)


class Register(unittest.TestCase):

    def test_off_the_cloud_it_writes_nothing_and_says_why(self):
        with tempfile.TemporaryDirectory() as home:
            env = {key: value for key, value in os.environ.items() if key != 'CLAUDE_CODE_REMOTE'}
            run = subprocess.run([sys.executable, str(ROOT / 'scripts/cloud_session.py'), 'register'],
                                 env={**env, 'HOME': home}, capture_output=True, text=True, timeout=30)
            self.assertNotEqual(0, run.returncode)
            self.assertEqual(1, len(run.stderr.splitlines()), run.stderr)
            self.assertIn('CLAUDE_CODE_REMOTE', run.stderr)
            self.assertFalse((Path(home) / '.claude').exists())


if __name__ == '__main__':
    unittest.main()
