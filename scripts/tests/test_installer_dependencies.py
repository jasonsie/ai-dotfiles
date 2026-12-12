"""A plugin's declared dependencies, checked in the plan against what config.json names.

Run: python3 -m unittest discover -s scripts/tests -p 'test_installer_dependencies.py' -v
"""
import json
import shutil
import unittest

from test_installer_run import SKILL_A, SKILL_B, Folders

from installer import run
from installer.requires import satisfies


class Ranges(unittest.TestCase):

    def test_the_forms_a_range_takes(self):
        cases = {('2.2.0', '^2.2'): True, ('2.9.1', '^2.2'): True, ('3.0.0', '^2.2'): False,
                 ('0.2.5', '^0.2.1'): True, ('0.3.0', '^0.2.1'): False, ('1.2.9', '~1.2'): True,
                 ('1.3.0', '~1.2'): False, ('2.2.7', '2.2'): True, ('2.3.0', '=2.2.0'): False,
                 ('2.4.0', '>=2.2 <3'): True, ('3.0.0', '>=2.2 <3'): False, ('2.4.0', '>= 2.2'): True,
                 ('2.4.0-beta', '^2.2'): False, ('2.4.0-beta', '>=2.4.0-alpha <3'): True,
                 ('2.1.0-beta', '^2.0.0-0'): False, ('2.0.0-alpha', '>=2.0.0-beta'): False,
                 ('2.0.0', '=2.0.0-beta'): False, ('2.0.0', '<=2.0.0-beta'): False,
                 ('2.0.0', '>2.0.0-beta'): True, ('2.0.0-rc.10', '>2.0.0-rc.9'): True,
                 ('2.0.0-1', '<2.0.0-alpha'): True, ('3.0.0-beta', '>=3.0.0-alpha <3'): False}
        for (version, spec), expected in cases.items():
            with self.subTest(version=version, spec=spec):
                self.assertIs(satisfies(version, spec), expected)

    def test_a_form_it_cannot_read_is_none(self):
        for spec in ('latest', '*', '2.x', '^1 || ^2', '1.0 - 2.0', '>=2.2-beta', ''):
            with self.subTest(spec=spec):
                self.assertIsNone(satisfies('2.0.0', spec))


class Dependencies(Folders):

    def setUp(self):
        super().setUp()
        self.fetch('clip', '2.1.0', {'skills/clip/SKILL.md': SKILL_B.replace('beta', 'clip')})

    def depends(self, *dependencies):
        self.manifest(json.dumps({'name': 'kit', 'dependencies': list(dependencies)}))

    def manifest(self, text):
        self.fetch('kit', '1.3.1', {'.claude-plugin/plugin.json': text, 'skills/alpha/SKILL.md': SKILL_A})

    def name(self, clip=None, clip_first=False):
        plugins = [{'name': 'kit', 'source': 'github:someone/kit', 'version': '1.3.1'}]
        if clip:
            entry = {'name': 'clip', 'source': 'github:someone/clip', 'version': clip}
            plugins.insert(0 if clip_first else 1, entry)
        self.write_config(plugins=plugins)

    def blocked(self):
        return {record.plugin: record.detail for record in self.records() if record.action == 'blocked'}

    def placed(self, skill='alpha'):
        return (self.home / f'.claude/skills/{skill}/SKILL.md').is_file()

    def test_a_dependency_not_named_blocks_the_plugin(self):
        self.depends({'name': 'clip', 'marketplace': 'm', 'version': '^2.2'})
        self.name()
        self.assertEqual(self.blocked(), {'kit': 'needs clip ^2.2; config.json does not name it; '
                                                 '1.3.1 not installed; nothing installed here'})
        self.apply()
        self.assertFalse(self.placed())

    def test_a_version_outside_the_range_blocks_and_the_rest_applies(self):
        self.depends({'name': 'clip', 'version': '>=2.2 <3'})
        self.name(clip='2.1.0', clip_first=True)
        self.assertIn('needs clip >=2.2 <3; 2.1.0 is installed', self.blocked()['kit'])
        self.apply()
        self.assertFalse(self.placed())
        self.assertTrue(self.placed('clip'))
        self.assertEqual(self.blocked().keys(), {'kit'})

    def test_a_version_in_range_is_placed_and_the_next_plan_is_empty(self):
        self.depends({'name': 'clip', 'version': '^2.1'}, 'clip@marketplace')
        self.name(clip='2.1.0', clip_first=True)
        self.apply()
        self.assertTrue(self.placed())
        self.assertEqual(self.records(), [])
        self.assertEqual(run.needed(self.person), [])

    def test_an_empty_version_means_any_and_a_repeat_is_recorded_once(self):
        self.depends({'name': 'clip', 'version': ''}, 'clip', {'name': 'clip'})
        self.name(clip='2.1.0', clip_first=True)
        self.apply()
        self.assertEqual(self.receipt()['plugins']['kit']['requires'], [['clip', None]])

    def test_no_declared_dependency_adds_nothing_to_the_receipt(self):
        self.apply()
        self.assertNotIn('requires', self.receipt()['plugins']['kit'])

    def test_what_cannot_be_read_blocks_with_the_reason(self):
        self.name(clip='2.1.0', clip_first=True)
        for declared, reason in (([{'name': 'clip', 'version': 'latest'}], 'needs clip latest: a range'),
                                 ([{'version': '^1'}], "its manifest's dependencies holds"),
                                 ([{'name': 'clip', 'version': 2}], "its manifest's dependencies holds"),
                                 ('clip', 'which is not a list')):
            with self.subTest(declared=declared):
                self.manifest(json.dumps({'name': 'kit', 'dependencies': declared}))
                self.assertIn(reason, self.blocked()['kit'])

    def test_an_installed_plugin_is_blocked_once_config_no_longer_meets_it(self):
        self.depends({'name': 'clip', 'version': '^2.1'})
        self.name(clip='2.1.0', clip_first=True)
        self.apply()
        self.name()
        self.assertIn('kit', [plugin.name for plugin in run.needed(self.person)])
        self.assertIn('does not name it; 1.3.1 not installed; 1.3.1 stays installed', self.blocked()['kit'])
        self.apply()
        self.assertIn('kit', self.blocked())
        self.assertTrue(self.placed())

    def test_a_dependency_listed_at_or_after_the_plugin_blocks_it(self):
        self.depends({'name': 'clip', 'version': '^2.1'})
        self.name(clip='2.1.0')
        self.assertEqual(self.blocked(), {'kit': 'needs clip ^2.1, which config.json lists after it; list clip first; '
                                                 '1.3.1 not installed; nothing installed here'})
        self.apply()
        self.assertFalse(self.placed())
        self.depends('kit')
        self.name()
        self.assertIn('needs kit, which config.json lists after it; list kit first', self.blocked()['kit'])
        self.apply()
        self.assertFalse(self.placed())

    def test_two_plugins_that_need_each_other_are_both_blocked(self):
        self.depends('clip')
        self.fetch('clip', '2.1.0', {'.claude-plugin/plugin.json': json.dumps({'name': 'clip', 'dependencies': ['kit']}),
                                     'skills/clip/SKILL.md': SKILL_B.replace('beta', 'clip')})
        self.name(clip='2.1.0')
        self.assertEqual(self.blocked().keys(), {'kit', 'clip'})
        self.apply()
        self.assertFalse(self.placed() or self.placed('clip'))
        self.assertEqual(self.blocked().keys(), {'kit', 'clip'})

    def test_a_reordered_config_makes_an_installed_plugin_needed_and_blocked(self):
        self.depends({'name': 'clip', 'version': '^2.1'})
        self.name(clip='2.1.0', clip_first=True)
        self.apply()
        self.name(clip='2.1.0')
        self.assertIn('kit', [plugin.name for plugin in run.needed(self.person)])
        self.assertIn('lists after it', self.blocked()['kit'])

    def test_a_dependency_not_fetched_blocks_the_plugin_on_this_run_and_the_next(self):
        self.depends({'name': 'clip', 'version': '^2.1'})
        self.name(clip='2.1.0', clip_first=True)
        shutil.rmtree(self.fetched / 'clip')
        for run_number in (1, 2):
            with self.subTest(run=run_number):
                self.assertIn('needs clip ^2.1; clip is not installed', self.blocked()['kit'])
                self.assertIn('not fetched', {record.action for record in self.records()})
                self.apply()
                self.assertFalse(self.placed())
                self.assertIn('kit', [plugin.name for plugin in run.needed(self.person)])

    def test_a_dependency_kept_at_an_old_version_counts_at_that_version(self):
        self.depends({'name': 'clip', 'version': '^2.2'})
        self.write_config(plugins=[{'name': 'clip', 'source': 'github:someone/clip', 'version': '2.1.0'}])
        self.apply()
        self.name(clip='2.2.0', clip_first=True)
        shutil.rmtree(self.fetched / 'clip')
        self.assertIn('needs clip ^2.2; 2.1.0 is installed', self.blocked()['kit'])
        self.apply()
        self.assertFalse(self.placed())
        self.assertTrue(self.placed('clip'))


class Reach(Folders):
    """A dependent goes only where its dependency does; apps that take no plugin are not counted."""

    def setUp(self):
        super().setUp()
        self.fetch('clip', '2.1.0', {'skills/clip/SKILL.md': SKILL_B.replace('beta', 'clip')})
        self.fetch('kit', '1.3.1', {'.claude-plugin/plugin.json': json.dumps({'name': 'kit', 'dependencies': ['clip']}),
                                    'skills/alpha/SKILL.md': SKILL_A})
        self.on_path('claude', 'codex', 'pi', 'herdr')

    def name(self, apps, clip_apps, kit_apps=None):
        self.write_config(apps=apps, plugins=[
            {'name': 'clip', 'source': 'github:someone/clip', 'version': '2.1.0', 'apps': clip_apps},
            {'name': 'kit', 'source': 'github:someone/kit', 'version': '1.3.1', **({'apps': kit_apps} if kit_apps else {})}])

    def blocked(self):
        return {record.plugin: record.detail for record in self.records() if record.action == 'blocked'}

    def test_a_dependent_going_to_an_app_its_dependency_does_not_is_blocked(self):
        self.name(['claude-code', 'codex'], ['claude-code'])
        self.assertIn('needs clip, which does not go to Codex', self.blocked()['kit'])
        self.apply()
        self.assertFalse((self.home / '.agents/skills/alpha/SKILL.md').exists())
        self.assertEqual(self.blocked().keys(), {'kit'})

    def test_a_folder_codex_shares_with_pi_reaches_pi_too(self):
        self.name(['claude-code', 'codex', 'pi'], ['codex'], ['pi'])
        self.assertEqual(self.blocked(), {})
        self.apply()
        self.assertTrue((self.home / '.agents/skills/alpha/SKILL.md').is_file())
        self.assertEqual(self.records(), [])

    def test_an_app_that_takes_no_plugin_is_not_counted(self):
        self.name(['claude-code', 'herdr'], ['claude-code'])
        self.assertEqual(self.blocked(), {})
        self.apply()
        self.assertTrue((self.home / '.claude/skills/alpha/SKILL.md').is_file())
        self.assertEqual(self.records(), [])

    def test_a_dependency_kept_at_fewer_apps_counts_at_those(self):
        self.name(['claude-code', 'codex'], ['claude-code'], ['claude-code'])
        self.apply()
        self.name(['claude-code', 'codex'], ['claude-code', 'codex'], ['codex'])
        shutil.rmtree(self.fetched / 'clip')
        self.assertIn('needs clip, which does not go to Codex', self.blocked()['kit'])
        self.apply()
        self.assertEqual(self.blocked().keys(), {'kit'})

    def test_a_block_for_reach_persists_on_the_next_runs(self):
        self.name(['claude-code', 'codex'], ['claude-code', 'codex'])
        self.apply()
        self.assertEqual(self.records(), [])
        self.name(['claude-code', 'codex'], ['claude-code'])
        shutil.rmtree(self.fetched / 'clip')
        self.fetch('clip', '2.1.0', {'skills/clip/SKILL.md': SKILL_B.replace('beta', 'clip')})
        self.assertIn('needs clip, which does not go to Codex', self.blocked()['kit'])
        self.apply()
        self.assertIn('needs clip, which does not go to Codex', self.blocked()['kit'])
        self.assertIn('kit', [plugin.name for plugin in run.needed(self.person)])

    def test_a_dependency_in_the_lock_but_not_the_receipt_is_not_installed_here(self):
        self.name(['claude-code'], ['claude-code'])
        self.apply()
        receipt_path = self.person / '.local/installed.json'
        receipt = json.loads(receipt_path.read_text())
        del receipt['plugins']['clip']
        receipt_path.write_text(json.dumps(receipt))
        shutil.rmtree(self.fetched / 'clip')
        self.assertIn('clip is not installed', self.blocked()['kit'])
        self.assertNotIn('does not go to', self.blocked()['kit'])


class ManifestName(Folders):
    """The plugin's manifest names it as config.json does, whatever its source."""

    def entry(self, **fields):
        self.write_config(plugins=[{'name': 'zkfy', 'source': 'github:someone/zkfy', 'version': '1.8.1', **fields}])

    def manifests(self, plugin_json=None, package_json=None):
        folder = self.fetched / 'zkfy'
        shutil.rmtree(folder, ignore_errors=True)
        self.fetch('zkfy', '1.8.1', {'skills/alpha/SKILL.md': SKILL_A})
        package_json = {'version': '1.8.1', **(package_json or {})}
        (folder / 'package.json').unlink()
        for path, data in (('.claude-plugin/plugin.json', plugin_json), ('package.json', package_json)):
            if data is not None:
                (folder / path).parent.mkdir(exist_ok=True)
                (folder / path).write_text(json.dumps(data))

    def blocked(self):
        return {record.plugin: record.detail for record in self.records() if record.action == 'blocked'}

    def test_a_different_name_blocks_for_every_kind_of_source(self):
        for fields in ({'tag': 'zkfy-release-1'}, {'source': 'file:../zkfy'}, {'source': 'zkfy-plugin'}):
            with self.subTest(fields=fields):
                self.entry(**fields)
                self.manifests({'name': 'zkfy2'})
                self.assertEqual(self.blocked(), {'zkfy': 'its manifest names it zkfy2; config.json calls it zkfy; '
                                                          '1.8.1 not installed; nothing installed here'})
                self.apply()
                self.assertFalse((self.home / '.claude/skills/alpha/SKILL.md').exists())

    def test_package_json_names_it_when_the_plugin_manifest_does_not_without_its_scope(self):
        self.entry()
        self.manifests(None, {'name': '@someone/zkfy2'})
        self.assertIn('its manifest names it zkfy2', self.blocked()['zkfy'])
        self.manifests({'version': '1'}, {'name': '@someone/zkfy'})
        self.assertEqual(self.blocked(), {})
        self.apply()
        self.assertEqual(self.records(), [])

    def test_the_plugin_manifest_wins_over_package_json(self):
        self.entry()
        self.manifests({'name': 'zkfy'}, {'name': 'other'})
        self.assertEqual(self.blocked(), {})

    def test_no_name_in_either_manifest_is_no_check(self):
        self.entry()
        self.manifests(None, None)
        self.assertEqual(self.blocked(), {})
        self.apply()
        self.assertTrue((self.home / '.claude/skills/alpha/SKILL.md').is_file())
        self.assertEqual(self.records(), [])


if __name__ == '__main__':
    unittest.main()
