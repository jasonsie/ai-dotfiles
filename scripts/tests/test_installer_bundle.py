"""A bundle's items as the run takes them (#210): checked against the bundle's record and the lock.

Run: python3 -m unittest discover -s scripts/tests -p 'test_installer_bundle.py' -v
"""
import json
import shutil
import unittest

import test_installer_command
from test_installer_run import SKILL_B, Folders, tree

KIT = {'name': 'kit', 'source': 'github:someone/kit', 'version': '1.3.1'}
TOOL = {'name': 'tool', 'source': 'github:someone/tool', 'version': '0.1.0'}


class Sealed(Folders):
    """The folders of a run from an unpacked bundle: two plugins, sealed as `pack` seals them."""

    command = test_installer_command.Command.command
    fetched_by_npx = False

    def setUp(self):
        super().setUp()
        self.unpacked = self.home.parent / 'unpacked'
        shutil.move(self.fetched, self.unpacked / 'plugins')
        self.fetched = self.unpacked / 'plugins'
        (self.unpacked / 'install.sh').write_text('#!/bin/sh\n')
        self.fetch('tool', '0.1.0', {'skills/gamma/SKILL.md': SKILL_B.replace('beta', 'gamma')})
        self.name(KIT, TOOL)
        self.seal()

    def name(self, *plugins, **fields):
        self.write_config(plugins=list(plugins), installer={'source': 'x', 'version': '1.0.0'}, **fields)

    def seal(self):
        self.command('record')
        self.command('seal')

    def actions(self, plugin):
        return [record.action for record in self.records() if record.plugin == plugin]

    def detail(self, plugin):
        [found] = [record.detail for record in self.records() if (record.plugin, record.action) == (plugin, 'blocked')]
        return found

    def skills(self):
        return sorted({path.split('/')[2] for path in tree(self.home)})


class Items(Sealed):

    def test_an_untouched_bundle_installs_each_plugin(self):
        self.apply()
        self.assertEqual(['alpha', 'beta', 'gamma'], self.skills())
        self.assertEqual([], self.records())

    def test_what_finder_writes_in_a_plugin_is_not_an_alteration(self):
        (self.fetched / 'kit/skills/.DS_Store').write_bytes(b'\0')
        self.apply()
        self.assertEqual(['alpha', 'beta', 'gamma'], self.skills())

    def test_an_altered_item_is_blocked_and_the_rest_installs(self):
        (self.fetched / 'kit/skills/alpha/SKILL.md').write_text('altered\n')
        self.assertIn('not the ones the fetch recorded', self.detail('kit'))
        self.apply()
        self.assertEqual(['gamma'], self.skills())
        self.assertNotIn('kit', self.lock()['plugins'])

    def test_an_item_the_bundle_records_no_checksum_for_is_blocked(self):
        (self.fetched / 'checksums.json').write_text('{}')
        self.assertIn('the bundle records no checksum for it', self.detail('kit'))

    def test_an_item_that_differs_from_the_lock_at_its_version_is_blocked(self):
        self.apply()
        shutil.rmtree(self.home)
        shutil.rmtree(self.person / '.local')  # another machine: the lock travels, the receipt does not
        self.home.mkdir()
        locked = self.lock()['plugins']['kit']
        (self.fetched / 'kit/skills/alpha/SKILL.md').write_text('changed release\n')
        self.seal()  # the bundle's record agrees with the files; the lock does not
        self.assertIn('differ from the ones the lock records for 1.3.1', self.detail('kit'))
        self.apply()
        self.assertEqual(locked, self.lock()['plugins']['kit'])
        self.assertEqual(['gamma'], self.skills())

    def test_leaving_the_security_check_out_of_the_pipe_does_not_leave_the_checksums_out(self):
        self.name(KIT, TOOL, pipe=['adapter'])
        (self.fetched / 'kit/skills/alpha/SKILL.md').write_text('altered\n')
        self.assertIn('not the ones the fetch recorded', self.detail('kit'))

    def test_a_missing_item_is_one_record(self):
        shutil.rmtree(self.fetched / 'kit')
        self.assertEqual(['not fetched'], self.actions('kit'))
        self.apply()
        self.assertEqual(['gamma'], self.skills())

    def test_a_version_the_bundle_does_not_hold_is_a_missing_item(self):
        self.name({**KIT, 'version': '1.4.0'}, TOOL, pipe=['adapter'])
        self.assertEqual(['not fetched'], self.actions('kit'))


class Installer(Sealed):
    """The installer is an item too: install.sh stops on one that is not the one sealed."""

    def refused(self):
        status, _, err = self.command('run')
        self.assertEqual((1, 1, {}), (status, len(err.splitlines()), tree(self.home)))
        return err

    def test_an_altered_installer_stops_the_run(self):
        (self.unpacked / 'install.sh').write_text('#!/bin/sh\necho more\n')
        self.assertIn('differs from the one the bundle records: install.sh is changed', self.refused())

    def test_a_file_removed_from_the_installer_is_named(self):
        (self.unpacked / 'install.sh').unlink()
        self.assertIn('install.sh is missing', self.refused())

    def test_a_file_added_to_the_installer_stops_the_run(self):
        (self.unpacked / 'added.py').write_text('x = 1\n')
        self.assertIn('differs from the one the bundle records: added.py is extra', self.refused())

    def test_what_finder_writes_is_not_an_alteration(self):
        (self.unpacked / '.DS_Store').write_bytes(b'\0')
        self.assertEqual(0, self.command('run')[0])

    def test_another_installer_version_than_the_bundle_holds_stops_the_run(self):
        self.write_config(plugins=[KIT], installer={'source': 'x', 'version': '1.1.0'})
        self.assertIn('the bundle holds installer 1.0.0; config.json names 1.1.0', self.refused())

    def test_a_run_with_no_record_is_refused(self):
        (self.fetched / 'bundle.json').unlink()
        (self.fetched / 'kit/skills/alpha/SKILL.md').write_text('altered\n')
        self.assertIn('bundle.json is missing', self.refused())

    def test_a_record_that_cannot_be_read_is_one_line(self):
        (self.fetched / 'bundle.json').write_text(json.dumps([]))
        self.assertIn('is not a bundle record', self.refused())


class Named(Folders):

    command = test_installer_command.Command.command
    fetched_by_npx = False

    def test_named_lists_every_plugin_also_one_that_exists(self):
        status, before, _ = self.command('named')
        self.apply()
        self.assertEqual((0, before, ''), self.command('named'))
        self.assertEqual((0, 'kit'), (status, json.loads(before)['name']))


if __name__ == '__main__':
    unittest.main()
