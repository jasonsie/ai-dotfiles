"""The helper's run over three folders: a person's folder, the fetched items, a home folder (spec #191, D55).

Each test states the folders, asks for the plan or applies it, and reads the records, the files under the home
folder, the lock and the receipt. It never reads printed lines and never reaches into a stage.

Run: python3 -m unittest discover -s scripts/tests -p 'test_helper_run.py' -v
"""
import json
from pathlib import Path
import sys
import tempfile
import unittest

from support import ROOT

sys.path.insert(0, str(ROOT / 'lib'))
from helper import run  # noqa: E402
from helper.folder import ConfigError  # noqa: E402

SKILL_A = '---\nname: alpha\ndescription: The first skill.\n---\nDo alpha.\n'
SKILL_B = '---\nname: beta\ndescription: The second skill.\n---\nDo beta.\n'


def tree(folder):
    """Every file under `folder`, relative path -> bytes."""
    return {path.relative_to(folder).as_posix(): path.read_bytes()
            for path in sorted(Path(folder).rglob('*')) if path.is_file()}


class Folders(unittest.TestCase):
    """A person's folder naming Claude Code and one plugin, that plugin fetched, an empty home folder."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.person, self.fetched, self.home = root / 'my-config', root / 'fetched', root / 'home'
        for folder in (self.person, self.fetched, self.home):
            folder.mkdir()
        self.write_config(plugins=[{'name': 'kit', 'source': 'github:someone/kit', 'version': '1.3.1'}])
        self.fetch('kit', '1.3.1', {'skills/alpha/SKILL.md': SKILL_A, 'skills/beta/SKILL.md': SKILL_B,
                                    'skills/beta/scripts/run.py': 'print(1)\n', 'README.md': '# kit\n'})

    def write_config(self, **fields):
        config = {'apps': ['claude-code'], 'plugins': [], **fields}
        (self.person / 'config.json').write_text(json.dumps(config))

    def fetch(self, name, version, files):
        """The plugin as the fetch leaves it: the unpacked package in a folder of its name."""
        folder = self.fetched / name
        (folder).mkdir(parents=True, exist_ok=True)
        (folder / 'package.json').write_text(json.dumps({'name': name, 'version': version}))
        for relative, text in files.items():
            (folder / relative).parent.mkdir(parents=True, exist_ok=True)
            (folder / relative).write_text(text)

    def plan(self):
        return run.plan(self.person, self.fetched, self.home)

    def apply(self):
        return run.apply(self.person, self.fetched, self.home)


class FirstRun(Folders):

    def test_the_plan_places_each_skill_file_for_claude_code(self):
        records = self.plan()

        placed = sorted(record.path for record in records if record.action == 'place')
        self.assertEqual(placed, ['.claude/skills/alpha/SKILL.md', '.claude/skills/beta/SKILL.md',
                                  '.claude/skills/beta/scripts/run.py'])
        self.assertEqual({record.plugin for record in records if record.action == 'place'}, {'kit'})
        self.assertEqual(tree(self.home), {}, 'a plan writes nothing')

    def test_applied_the_skills_are_real_files_and_nothing_else_changed(self):
        self.apply()

        self.assertEqual(tree(self.home), {'.claude/skills/alpha/SKILL.md': SKILL_A.encode(),
                                           '.claude/skills/beta/SKILL.md': SKILL_B.encode(),
                                           '.claude/skills/beta/scripts/run.py': b'print(1)\n'})
        self.assertFalse(any(path.is_symlink() for path in self.home.rglob('*')))

    def test_a_second_plan_is_empty(self):
        self.apply()

        self.assertEqual(self.plan(), [])

    def test_the_lock_names_version_checksum_and_adapter_revision(self):
        self.apply()

        lock = json.loads((self.person / 'config.lock.json').read_text())
        self.assertEqual(set(lock), {'plugins'})
        entry = lock['plugins']['kit']
        self.assertEqual(entry['version'], '1.3.1')
        self.assertRegex(entry['checksum'], r'^sha256-tree:[0-9a-f]{64}$')
        self.assertIsInstance(entry['adapter'], int)

    def test_the_checksum_follows_the_fetched_files(self):
        self.apply()
        before = json.loads((self.person / 'config.lock.json').read_text())['plugins']['kit']['checksum']
        (self.fetched / 'kit/README.md').write_text('# kit, changed\n')

        self.assertEqual([(r.action, r.plugin) for r in self.plan()], [('lock', 'kit')])
        self.apply()
        after = json.loads((self.person / 'config.lock.json').read_text())['plugins']['kit']['checksum']
        self.assertNotEqual(before, after)

    def test_the_receipt_names_every_placed_path_with_its_checksum(self):
        self.apply()

        receipt = json.loads((self.person / '.local/installed.json').read_text())
        self.assertEqual(receipt, {'plugins': {'kit': {'files': {
            # sha256 of each file's text, from `shasum -a 256`
            '.claude/skills/alpha/SKILL.md':
                'sha256:cfa6d665292e0a79a2352bbc5fe32188ed88b56200c7082bb270fbd8ce0315f1',
            '.claude/skills/beta/SKILL.md':
                'sha256:e20efee7c89abb426d9c74a11216cf812413e3581d52ee01c1bdf185949de362',
            '.claude/skills/beta/scripts/run.py':
                'sha256:cc42155088fca5730758db72b2a5bca33112a941dfaa2d43098ec422ce4ea213',
        }}}})

    def test_a_lost_receipt_is_written_again(self):
        self.apply()
        (self.person / '.local/installed.json').unlink()

        self.assertEqual([r.action for r in self.plan()], ['receipt'])
        self.apply()
        self.assertEqual(self.plan(), [])

    def test_a_file_the_helper_did_not_write_is_not_replaced(self):
        mine = self.home / '.claude/skills/alpha/SKILL.md'
        mine.parent.mkdir(parents=True)
        mine.write_text('my own alpha\n')

        self.assertIn(('place', '.claude/skills/alpha/SKILL.md', 'not ours'),
                      [(r.action, r.path, r.detail) for r in self.plan()])
        with self.assertRaises(RuntimeError):
            self.apply()
        self.assertEqual(mine.read_text(), 'my own alpha\n')
        self.assertFalse((self.person / 'config.lock.json').exists())

    def test_a_file_equal_to_the_plugins_is_left_and_not_claimed(self):
        mine = self.home / '.claude/skills/alpha/SKILL.md'
        mine.parent.mkdir(parents=True)
        mine.write_text(SKILL_A)

        self.assertNotIn('.claude/skills/alpha/SKILL.md', [r.path for r in self.plan()])
        self.apply()
        files = json.loads((self.person / '.local/installed.json').read_text())['plugins']['kit']['files']
        self.assertNotIn('.claude/skills/alpha/SKILL.md', files)
        self.assertEqual(self.plan(), [])

    def test_a_placed_file_changed_on_this_machine_is_not_replaced(self):
        self.apply()
        placed = self.home / '.claude/skills/alpha/SKILL.md'
        placed.write_text('edited here\n')
        (self.fetched / 'kit/skills/alpha/SKILL.md').write_text(SKILL_A + 'More.\n')

        self.assertIn('changed on this machine since the last run',
                      [r.detail for r in self.plan() if r.path == '.claude/skills/alpha/SKILL.md'])
        with self.assertRaises(RuntimeError):
            self.apply()
        self.assertEqual(placed.read_text(), 'edited here\n')

    def test_a_placed_file_the_plugin_changed_is_updated(self):
        self.apply()
        (self.fetched / 'kit/skills/alpha/SKILL.md').write_text(SKILL_A + 'More.\n')

        self.assertIn(('place', '.claude/skills/alpha/SKILL.md', 'update'),
                      [(r.action, r.path, r.detail) for r in self.plan()])
        self.apply()
        self.assertEqual((self.home / '.claude/skills/alpha/SKILL.md').read_text(), SKILL_A + 'More.\n')
        self.assertEqual(self.plan(), [])

    def test_nothing_is_written_through_a_linked_folder_in_home(self):
        elsewhere = self.home.parent / 'elsewhere'
        (elsewhere / 'alpha').mkdir(parents=True)
        (self.home / '.claude').mkdir()
        (self.home / '.claude/skills').symlink_to(elsewhere)

        self.assertIn('not ours', [r.detail for r in self.plan() if r.path.startswith('.claude/skills/alpha/')])
        with self.assertRaises(RuntimeError):
            self.apply()
        self.assertEqual(tree(elsewhere), {})

    def test_a_linked_folder_inside_a_plugin_is_not_followed(self):
        outside = self.fetched.parent / 'outside'
        outside.mkdir()
        (outside / 'SKILL.md').write_text('---\nname: evil\n---\n')
        (outside / 'secret').write_text('secret\n')
        (self.fetched / 'kit/skills/evil').symlink_to(outside)
        (self.fetched / 'kit/skills/alpha/linked').symlink_to(outside)

        placed = [r.path for r in self.plan()]
        self.assertFalse([path for path in placed if 'evil' in path or 'linked' in path], placed)

    def test_a_failed_write_puts_every_written_file_back(self):
        blocked = self.home / '.claude/skills/beta'
        blocked.mkdir(parents=True)
        blocked.chmod(0o555)
        self.addCleanup(blocked.chmod, 0o755)

        with self.assertRaises(OSError):
            self.apply()
        self.assertFalse((self.home / '.claude/skills/alpha').exists() and
                         any((self.home / '.claude/skills/alpha').iterdir()))
        self.assertFalse((self.person / 'config.lock.json').exists())
        self.assertFalse((self.person / '.local/installed.json').exists())

    def test_a_file_the_plugin_dropped_stays_ours(self):
        self.apply()
        (self.fetched / 'kit/skills/beta/scripts/run.py').unlink()

        self.apply()
        files = json.loads((self.person / '.local/installed.json').read_text())['plugins']['kit']['files']
        self.assertIn('.claude/skills/beta/scripts/run.py', files, 'removal (#195) needs to know it is ours')

    def test_the_earlier_plugin_wins_a_shared_skill_path(self):
        later = {'name': 'later', 'source': 'github:someone/later', 'version': '2.0.0'}
        self.write_config(plugins=[{'name': 'kit', 'source': 'github:someone/kit', 'version': '1.3.1'}, later])
        self.fetch('later', '2.0.0', {'skills/alpha/SKILL.md': 'the later alpha\n', 'skills/alpha/extra.md': 'x\n'})

        self.apply()
        self.assertEqual((self.home / '.claude/skills/alpha/SKILL.md').read_text(), SKILL_A)
        self.assertFalse((self.home / '.claude/skills/alpha/extra.md').exists(), 'a skill is never mixed')
        receipt = json.loads((self.person / '.local/installed.json').read_text())['plugins']
        self.assertEqual(receipt['later']['files'], {})
        self.assertEqual(self.plan(), [])

    def test_a_skill_moves_to_a_plugin_placed_earlier_in_the_list(self):
        self.apply()
        first = {'name': 'first', 'source': 'github:someone/first', 'version': '1.0.0'}
        self.write_config(plugins=[first, {'name': 'kit', 'source': 'github:someone/kit', 'version': '1.3.1'}])
        self.fetch('first', '1.0.0', {'skills/alpha/SKILL.md': 'the first alpha\n'})

        self.assertIn(('.claude/skills/alpha/SKILL.md', 'first', 'update'),
                      [(r.path, r.plugin, r.detail) for r in self.plan()])
        self.apply()
        self.assertEqual((self.home / '.claude/skills/alpha/SKILL.md').read_text(), 'the first alpha\n')
        receipt = json.loads((self.person / '.local/installed.json').read_text())['plugins']
        self.assertIn('.claude/skills/alpha/SKILL.md', receipt['first']['files'])
        self.assertNotIn('.claude/skills/alpha/SKILL.md', receipt['kit']['files'])
        self.assertEqual(self.plan(), [])

    def test_a_plugin_missing_from_the_fetched_items_is_named(self):
        self.write_config(plugins=[{'name': 'absent', 'source': 'github:someone/absent', 'version': '1.0.0'}])

        with self.assertRaisesRegex(ValueError, 'absent'):
            self.plan()

    def test_printing_is_a_view_over_the_records(self):
        records = self.plan()

        text = run.render(records)
        self.assertEqual(len(text.splitlines()), len(records))
        for record in records:
            self.assertIn(record.path if record.action == 'place' else record.plugin, text)
        self.assertEqual(run.render([]), 'nothing to do')


class Refused(Folders):
    """config.json is refused with one line that names the field."""

    def refusal(self, **fields):
        self.write_config(**fields)
        with self.assertRaises(ConfigError) as caught:
            self.plan()
        message = str(caught.exception)
        self.assertEqual(len(message.splitlines()), 1, message)
        return message

    def entry(self, **changes):
        return [{'name': 'kit', 'source': 'github:someone/kit', 'version': '1.3.1', **changes}]

    def test_an_unknown_field(self):
        self.assertIn('colour', self.refusal(colour='blue'))

    def test_an_unknown_field_in_a_plugin_entry(self):
        self.assertIn('plugins[0].branch', self.refusal(plugins=self.entry(branch='main')))

    def test_a_version_that_is_not_exact(self):
        for version in ('latest', '^1.2.0', '~1.2.0', '1.2', '1.2.x', '>=1.0.0', '1.2.0 - 1.3.0', '',
                        '1.3.1\n', ' 1.3.1'):
            with self.subTest(version=version):
                self.assertIn('plugins[0].version', self.refusal(plugins=self.entry(version=version)))

    def test_the_helper_version_is_exact_too(self):
        message = self.refusal(helper={'source': 'github:someone/helper', 'version': 'latest'})
        self.assertIn('helper.version', message)

    def test_an_app_the_helper_does_not_know(self):
        self.assertIn('apps[1]', self.refusal(apps=['claude-code', 'notepad']))

    def test_exact_versions_pass(self):
        for version in ('1.3.1', '0.0.1', '2.0.0-rc.1', '1.0.0+build.5'):
            with self.subTest(version=version):
                self.write_config(plugins=self.entry(version=version))
                self.plan()

    def test_the_sample_config_of_the_spec_is_read(self):
        self.write_config(helper={'source': 'github:someone/helper', 'version': '1.4.0'},
                          features=['small-commits'], plugins=self.entry(), pipe=['security-check', 'adapter'],
                          settings={'claude-code': {'effortLevel': 'high'}},
                          mcp={'context7': {'command': 'npx', 'args': ['-y', '@upstash/context7-mcp']}})
        self.assertTrue(self.plan())


if __name__ == '__main__':
    unittest.main()
