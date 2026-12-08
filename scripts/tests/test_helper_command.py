"""The installer's command (#208): run, check, needed and record over the three folders.

Run: python3 -m unittest discover -s scripts/tests -p 'test_helper_command.py' -v
"""
import contextlib
import io
import json
import unittest

from test_helper_run import Folders, tree
from helper import command, run  # noqa: E402  (test_helper_run puts lib/ on the path)


class Command(Folders):

    def command(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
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

    def test_a_bad_config_is_one_line_and_a_failure(self):
        self.write_raw({'apps': {}, 'plugins': [], 'unknown': 1})
        status, out, err = self.command('check')
        self.assertEqual((1, ''), (status, out))
        self.assertEqual(1, len(err.splitlines()))
        self.assertIn('unknown field "unknown"', err)


if __name__ == '__main__':
    unittest.main()
