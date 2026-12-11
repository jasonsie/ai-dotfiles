"""The installer's command (#208): run, check, needed and record over the three folders.

Run: python3 -m unittest discover -s scripts/tests -p 'test_installer_command.py' -v
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import unittest
from unittest import mock

from support import ROOT
from test_installer_run import FAKE_APP, Folders, tree
from installer import command, run  # noqa: E402  (test_installer_run puts lib/ on the path)


class Command(Folders):

    fetched_by_npx = True  # the mark npx puts on the folder it fetched into

    def command(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        mark = {'AI_DOTFILES_FETCHED': str(self.fetched.parent)} if self.fetched_by_npx else {}
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.dict(os.environ, mark):
            status = command.main([*argv, '--person', str(self.person), '--fetched', str(self.fetched),
                                   '--home', str(self.home)])
        return status, out.getvalue(), err.getvalue()

    def state(self):
        return tree(self.home, index=True), tree(self.person, index=True)

    def test_check_writes_nothing_and_fails_while_the_plan_is_not_empty(self):
        before = self.state()
        status, out, _ = self.command('check')
        self.assertEqual(1, status)
        self.assertIn('skills/alpha/SKILL.md', out)
        self.assertEqual(before, self.state())

    def test_run_writes_the_plan_and_check_then_passes(self):
        status, _, _ = self.command('run')
        self.assertEqual(0, status)
        self.assertTrue((self.home / '.claude/skills/alpha/SKILL.md').is_file())
        before = self.state()
        status, out, _ = self.command('check')
        self.assertEqual((0, before), (status, self.state()))
        self.assertTrue(out.startswith('nothing to do'))

    def test_check_passes_with_a_commented_settings_file_when_no_keys_are_named(self):
        settings = self.home / '.gemini/settings.json'
        settings.parent.mkdir(parents=True)
        settings.write_text('{\n  // my banner\n  "ui": {"hideBanner": true}\n}\n')
        self.write_config(apps=['gemini'], plugins=[{'name': 'kit', 'source': 'github:someone/kit', 'version': '1.3.1'}])
        self.assertEqual(0, self.command('run')[0])
        status, out, _ = self.command('check')
        self.assertEqual((0, True), (status, out.startswith('nothing to do')), out)
        self.assertIn('// my banner', settings.read_text())

    def test_run_fails_and_names_a_file_changed_since_the_plan(self):
        render, mine = run.render, self.home / '.claude/skills/alpha/SKILL.md'

        def changed_after_the_plan(plan):
            mine.parent.mkdir(parents=True)
            mine.write_text('written meanwhile')
            return render(plan)

        with mock.patch.object(run, 'render', changed_after_the_plan):
            status, _, err = self.command('run')

        self.assertEqual((1, ['ai-dotfiles: ~/.claude/skills/alpha/SKILL.md changed since the plan; run again']),
                         (status, err.splitlines()))
        self.assertEqual('written meanwhile', mine.read_text())

    def test_a_failed_run_prints_what_was_not_put_back(self):
        error = OSError('disk full')
        error.add_note('not put back: /somewhere/settings.json')

        with mock.patch.object(run, 'apply', side_effect=error):
            status, _, err = self.command('run')

        self.assertEqual((1, ['ai-dotfiles: disk full', 'ai-dotfiles: not put back: /somewhere/settings.json']),
                         (status, err.splitlines()))

    def interrupted_while_writing(self, save=None):
        """A run stopped by Ctrl-C at its second skill file; `save` is what an app puts in the first one first."""
        write, written = run.write_bytes, []

        def writing(target, data, mode):
            if target.suffix == '.md' and written:
                if save:
                    written[0].write_text(save)
                raise KeyboardInterrupt
            write(target, data, mode)
            if target.suffix == '.md':
                written.append(target)

        with mock.patch.object(run, 'write_bytes', writing):
            status, _, err = self.command('run')
        return status, err.split('\n'), written[0]

    def test_ctrl_c_during_the_wait_says_nothing_was_written(self):
        self.mine_at_alpha()
        apply = run.apply

        def interrupt():
            raise KeyboardInterrupt

        with mock.patch.object(run, 'apply', lambda plan: apply(plan, ask=interrupt)):
            status, _, err = self.command('run')

        self.assertEqual((130, ['stopped; nothing written']), (status, err.strip().splitlines()))

    def test_ctrl_c_while_planning_says_nothing_was_written(self):
        def planning(*args):
            raise KeyboardInterrupt

        with mock.patch.object(run, 'plan', planning):
            status, _, err = self.command('run')

        self.assertEqual((130, ['stopped; nothing written']), (status, err.strip().splitlines()))

    def test_ctrl_c_during_the_writes_says_they_are_put_back(self):
        status, err, first = self.interrupted_while_writing()

        self.assertEqual((130, ['', 'stopped; what was written is put back', '']), (status, err))
        self.assertFalse(first.exists())

    def test_ctrl_c_during_the_writes_names_what_was_not_put_back(self):
        status, err, first = self.interrupted_while_writing(save='saved meanwhile')

        self.assertEqual((130, 'stopped; not everything is put back',
                          f'ai-dotfiles: not put back: ~/{first.relative_to(self.home)} (changed during the run)'), (status, err[1], err[2]))
        self.assertEqual('saved meanwhile', first.read_text())

    def test_a_second_ctrl_c_while_putting_back_does_not_say_it_was(self):
        with mock.patch.object(run, 'put_back', side_effect=KeyboardInterrupt):
            status, err, _ = self.interrupted_while_writing()

        self.assertEqual((130, 'stopped while putting back; not everything is as it was'), (status, err[1]))

    def run_with_pi(self, script, running=None):
        """`run` adding one MCP server through a fake `pi` command; `running` stands in for run.run_command."""
        fake = self.bin / 'pi'
        fake.write_text(script)
        fake.chmod(0o755)
        self.write_config(apps=['pi'], mcp={'context7': {'command': 'npx'}})
        with mock.patch.dict(os.environ, {'PATH': str(self.bin)}), \
                mock.patch.object(run, 'run_command', running or run.run_command):
            status, _, err = self.command('run')
        return status, err.strip().splitlines()

    def interrupted_in_the_command(self, undo_fails=False, before_it_writes=False):
        real = run.run_command

        def running(plan, command):
            if command[2] == 'remove' and undo_fails:
                raise subprocess.CalledProcessError(1, command)
            if command[2] == 'add' and before_it_writes:
                raise KeyboardInterrupt  # the server is absent, so the undo `remove` fails too
            real(plan, command)
            if command[2] == 'add':
                raise KeyboardInterrupt  # after the app wrote its file

        fake = FAKE_APP.format(python=sys.executable, file='.pi/agent/mcp.json', form='json')
        status, err = self.run_with_pi(fake, running)
        calls = [json.loads(line)[2] for line in (self.home / '.calls').read_text().splitlines()]
        return status, err, calls, self.home.joinpath('.pi/agent/mcp.json').read_text() if self.home.joinpath('.pi/agent/mcp.json').exists() else ''

    def test_ctrl_c_inside_an_apps_command_runs_its_undo(self):
        status, err, calls, held = self.interrupted_in_the_command()

        self.assertEqual((130, ['stopped; what was written is put back'], ['add', 'remove']), (status, err, calls))
        self.assertNotIn('context7', held)

    def test_ctrl_c_before_an_apps_command_wrote_leaves_nothing_stuck(self):
        status, err, calls, held = self.interrupted_in_the_command(before_it_writes=True)

        self.assertEqual((130, ['stopped; what was written is put back'], ['remove']), (status, err, calls))
        self.assertNotIn('context7', held)

    def test_ctrl_c_inside_an_apps_command_names_it_when_the_undo_fails(self):
        status, err, _, _ = self.interrupted_in_the_command(undo_fails=True)

        self.assertEqual((130, 'stopped; not everything is put back'), (status, err[0]))
        self.assertRegex(err[1], r'^ai-dotfiles: not put back: `pi mcp add .*context7.*` \(stopped while it ran\)$')

    def test_a_failing_apps_command_is_one_line_and_everything_goes_back(self):
        status, err = self.run_with_pi('#!/bin/sh\necho first >&2\necho "no such option" >&2\nexit 2\n')

        self.assertEqual((1, 1), (status, len(err)), err)
        self.assertRegex(err[0], r'^ai-dotfiles: pi mcp add .* failed: no such option$')
        self.assertEqual({}, tree(self.home, index=True))

    def test_a_file_both_merged_and_rewritten_by_an_apps_command_is_put_back(self):
        settings = self.home / '.gemini/settings.json'
        settings.parent.mkdir(parents=True)
        settings.write_text('{\n    "ui": {"hideBanner": true}\n}\n')
        before = settings.read_bytes()
        gemini = self.bin / 'gemini'  # rewrites the whole file, as the real one does, so remove reformats it
        gemini.write_text(FAKE_APP.format(python=sys.executable, file='.gemini/settings.json', form='json'))
        gemini.chmod(0o755)
        (self.bin / 'pi').write_text('#!/bin/sh\nexit 2\n')
        (self.bin / 'pi').chmod(0o755)
        self.write_config(apps=['gemini', 'pi'], settings={'gemini': {'model': {'name': 'x'}}},
                          mcp={'context7': {'command': 'npx'}})

        with mock.patch.dict(os.environ, {'PATH': str(self.bin)}):
            status, _, err = self.command('run')

        self.assertEqual((1, 1), (status, len(err.splitlines())), err)
        self.assertEqual(before, settings.read_bytes())

    def test_run_writes_what_the_run_called_directly_writes(self):
        self.command('run')
        written = self.state()
        for folder in (self.home, self.person):
            for path in sorted(folder.rglob('*'), reverse=True):
                path.rmdir() if path.is_dir() else path.unlink()
        self.write_config(plugins=[{'name': 'kit', 'source': 'github:someone/kit', 'version': '1.3.1'}])
        run.apply(self.plan(), ask=None)
        self.assertEqual(written, self.state())

    def test_needed_names_each_plugin_to_fetch_and_none_that_exists(self):
        _, out, _ = self.command('needed')
        self.assertEqual([{'name': 'kit', 'source': 'github:someone/kit', 'version': '1.3.1', 'tag': None}],
                         [json.loads(line) for line in out.splitlines()])
        self.command('run')
        self.assertEqual((0, '', ''), self.command('needed'))

    def test_record_writes_each_items_tree_checksum(self):
        self.command('record')
        self.assertEqual({'kit': run.tree_checksum(self.fetched / 'kit')},
                         json.loads((self.fetched / 'checksums.json').read_text()))
        status, out, _ = self.command('check')
        self.assertEqual(1, status)
        self.assertNotIn('blocked', out)

    def test_init_prints_its_report_and_refuses_a_folder_with_a_config(self):
        status, _, err = self.command('init')
        self.assertEqual((1, ['ai-dotfiles: config.json is already here; init writes a new folder only']),
                         (status, err.splitlines()))
        (self.person / 'config.json').unlink()
        status, out, _ = self.command('init')
        self.assertEqual(0, status)
        self.assertTrue(out.startswith('apps '))
        self.assertTrue((self.person / 'config.json').is_file())

    def test_a_bad_config_is_one_line_and_a_failure(self):
        self.write_raw({'apps': {}, 'plugins': [], 'unknown': 1})
        status, out, err = self.command('check')
        self.assertEqual((1, ''), (status, out))
        self.assertEqual(1, len(err.splitlines()))
        self.assertIn('unknown field "unknown"', err)


class InstallScript(Folders):
    """install.sh run from a person's folder, the fetched items beside it in plugins/, marked as npx marks its own
    temporary folder."""

    def setUp(self):
        super().setUp()
        self.bundle = self.home.parent / 'bundle'
        self.bundle.mkdir()
        shutil.copy2(ROOT / 'install.sh', self.bundle / 'install.sh')
        (self.bundle / 'lib').symlink_to(ROOT / 'lib')
        shutil.copytree(self.fetched, self.bundle / 'plugins')
        self.fakes = self.home.parent / 'fakes'
        self.fakes.mkdir()

    def fake(self, name, script):
        (self.fakes / name).write_text(f'#!/bin/sh\n{script}\n')
        (self.fakes / name).chmod(0o755)

    def install(self, *argv, fetched_by_npx=True):
        env = {**os.environ, 'HOME': str(self.home), 'PATH': f'{self.fakes}{os.pathsep}{os.environ["PATH"]}'}
        if fetched_by_npx:
            env['AI_DOTFILES_FETCHED'] = str(self.bundle)
        return subprocess.run(['sh', str(self.bundle / 'install.sh'), *argv], cwd=self.person, env=env,
                              capture_output=True, text=True)

    def test_it_runs_the_plan_over_the_items_beside_it(self):
        checked = self.install('check')
        self.assertEqual(1, checked.returncode, checked.stderr)
        self.assertIn('skills/alpha/SKILL.md', checked.stdout)
        self.assertEqual({}, tree(self.home))
        self.assertEqual(0, self.install().returncode)
        self.assertTrue((self.home / '.claude/skills/alpha/SKILL.md').is_file())
        self.assertEqual(0, self.install('check').returncode)

    def test_by_hand_without_a_bundle_record_it_refuses_in_one_line(self):
        for argv in ((), ('check',)):
            result = self.install(*argv, fetched_by_npx=False)
            self.assertEqual((1, '', 1), (result.returncode, result.stdout, len(result.stderr.splitlines())))
            self.assertIn('bundle.json is missing', result.stderr)
        self.assertEqual(({}, False), (tree(self.home), (self.person / 'config.lock.json').exists()))

    def test_a_mark_naming_another_folder_does_not_count(self):
        env = {**os.environ, 'HOME': str(self.home), 'AI_DOTFILES_FETCHED': str(self.person)}
        result = subprocess.run(['sh', str(self.bundle / 'install.sh')], cwd=self.person, env=env,
                                capture_output=True, text=True)
        self.assertEqual((1, {}), (result.returncode, tree(self.home)))

    def test_without_python_3_11_it_says_so_in_one_line_and_writes_nothing(self):
        self.fake('python3', 'exit 1')
        result = self.install()
        self.assertNotEqual(0, result.returncode)
        self.assertEqual(['ai-dotfiles: needs Python 3.11 or newer as python3; nothing was installed'],
                         result.stderr.splitlines())
        self.assertEqual(({}, False), (tree(self.home), (self.person / 'config.lock.json').exists()))

    def test_on_windows_it_says_so_in_one_line(self):
        self.fake('uname', 'echo MINGW64_NT-10.0')
        result = self.install()
        self.assertEqual((1, ['ai-dotfiles: Windows is not supported; run it in WSL']),
                         (result.returncode, result.stderr.splitlines()))


if __name__ == '__main__':
    unittest.main()
