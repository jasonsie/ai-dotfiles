"""The plan's guards (#321): a shadowed rules file, a moved app folder and a hidden default model.

Run: python3 -m unittest discover -s scripts/tests -p 'test_installer_guards.py' -v
"""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from test_installer_run import Folders, apps, run


class Guarded(Folders):

    def setUp(self):
        super().setUp()
        controlled = mock.patch.dict(os.environ, {}, clear=True)
        controlled.start()
        self.addCleanup(controlled.stop)
        self.write_config(apps=('claude-code', 'codex', 'pi'))
        (self.person / 'rules.md').write_text('Be brief.\n')

    def override(self, folder, text):
        (self.home / folder).mkdir(parents=True, exist_ok=True)
        (self.home / folder / 'AGENTS.override.md').write_text(text)


class Warned(Guarded):

    def warnings(self):
        return list(self.plan().warnings)

    def test_nothing_to_say_when_nothing_applies(self):
        self.override('.codex', '  \n')  # an empty override hides nothing
        os.environ['CODEX_HOME'] = str(self.home / '.codex')
        os.environ['PI_CODING_AGENT_DIR'] = ''

        self.assertEqual(self.warnings(), [])
        self.assertNotIn('warning', run.render(self.plan()))

    def test_an_override_with_content_is_named_and_the_rules_file_is_still_written(self):
        self.override('.codex', 'mine\n')
        self.override('.pi/agent', 'mine\n')

        self.assertEqual(self.warnings(), [
            'Codex: ~/.codex/AGENTS.override.md hides ~/.codex/AGENTS.md; the rules take effect once it is empty or gone',
            'Pi: ~/.pi/agent/AGENTS.override.md hides ~/.pi/agent/AGENTS.md; the rules take effect once it is removed'])
        self.apply()
        self.assertEqual((self.home / '.codex/AGENTS.md').read_text(), 'Be brief.\n')

    def test_an_empty_override_hides_the_rules_of_an_app_that_takes_the_first_file_there(self):
        self.override('.pi/agent', '')

        self.assertEqual(self.warnings(), [
            'Pi: ~/.pi/agent/AGENTS.override.md hides ~/.pi/agent/AGENTS.md; the rules take effect once it is removed'])

    def test_a_plan_with_nothing_to_do_still_warns(self):
        self.apply()
        self.override('.codex', 'mine\n')

        self.assertEqual(self.records(), [])
        self.assertRegex(run.render(self.plan()), r'^nothing to do\n(.*\n)*warning  Codex: ')

    def test_an_override_says_nothing_without_a_rules_file_to_write(self):
        (self.person / 'rules.md').unlink()
        self.override('.codex', 'mine\n')

        self.assertEqual(self.warnings(), [])

    def test_a_folder_variable_pointing_elsewhere_is_named_with_where_the_installer_writes(self):
        os.environ['CLAUDE_CONFIG_DIR'] = '/elsewhere/claude'
        os.environ['CODEX_HOME'] = '~/other'
        os.environ['PI_CODING_AGENT_DIR'] = str(self.home / '.pi')

        self.assertEqual(self.warnings(), [
            'Claude Code: CLAUDE_CONFIG_DIR is /elsewhere/claude, but the installer writes ~/.claude and ~/.claude.json',
            'Codex: CODEX_HOME is ~/other, but the installer writes ~/.codex',
            f'Pi: PI_CODING_AGENT_DIR is {self.home / ".pi"}, but the installer writes ~/.pi/agent'])

    def test_a_variable_of_an_app_not_named_says_nothing(self):
        self.write_config(apps=('claude-code',))
        os.environ['CODEX_HOME'] = '/elsewhere'

        self.assertEqual(self.warnings(), [])


class Hidden(Guarded):
    FILE = '.pi/agent/settings.json'

    def want(self, name='big', mode='enforce', **others):
        keys = {'defaultProvider': 'acme', 'defaultModel': name, **others}
        self.write_raw({'apps': {'pi': {'settings': {key: {mode: value} for key, value in keys.items()}}},
                        'plugins': []})

    def settings_file(self, **data):
        (self.home / '.pi/agent').mkdir(parents=True, exist_ok=True)
        (self.home / self.FILE).write_text(json.dumps(data))

    def settings(self):
        return json.loads((self.home / self.FILE).read_text())

    def blocked(self):
        return [record.detail for record in self.plan().records if record.action == 'blocked']

    def test_a_default_the_enabled_patterns_leave_out_is_blocked_and_the_rest_applies(self):
        self.settings_file(enabledModels=['acme/small'])
        self.want(quietStartup=True)

        self.assertEqual(self.blocked(), ['settings keys not written: defaultProvider, defaultModel; '
                                          'enabledModels leaves out acme/big, so it would be hidden'])
        self.apply()
        self.assertEqual(self.settings(), {'enabledModels': ['acme/small'], 'quietStartup': True})
        self.assertEqual((self.home / '.pi/agent/AGENTS.md').read_text(), 'Be brief.\n')
        self.assertNotIn('defaultModel', self.receipt()['settings']['pi']['keys'])

    def test_a_default_mode_key_that_would_fill_a_hidden_value_is_blocked_too(self):
        self.settings_file(enabledModels=['acme/small'])
        self.want(mode='default')

        self.assertEqual(len(self.blocked()), 1)
        self.apply()
        self.assertEqual(self.settings(), {'enabledModels': ['acme/small']})

    def test_what_the_merge_leaves_decides_not_what_the_file_held(self):
        self.settings_file(enabledModels=['acme/small'])
        self.want(enabledModels=['acme/big'])

        self.assertEqual(self.blocked(), [])

    HIDDEN = ('Pi: enabledModels leaves out acme/big, the default already in ~/.pi/agent/settings.json, '
              'so it would be hidden')

    def patterns(self, *patterns):
        self.write_raw({'apps': {'pi': {'settings': {'enabledModels': {'enforce': list(patterns)}}}}, 'plugins': []})

    def warnings(self):
        return list(self.plan().warnings)

    def test_patterns_that_hide_the_files_default_warn_on_every_run_and_are_written(self):
        self.settings_file(defaultProvider='acme', defaultModel='big')
        self.patterns('acme/small')

        self.assertEqual((self.warnings(), self.blocked()), ([self.HIDDEN], []))
        self.apply()
        self.assertEqual(self.settings(), {'defaultProvider': 'acme', 'defaultModel': 'big',
                                           'enabledModels': ['acme/small']})
        self.assertEqual((self.records(), self.warnings()), ([], [self.HIDDEN]))

    def test_a_written_default_hidden_later_by_hand_is_named(self):
        self.settings_file()
        self.want()
        self.apply()
        self.settings_file(**self.settings(), enabledModels=['acme/small'])

        self.assertEqual((self.records(), self.warnings()), ([], [self.HIDDEN]))

    def test_a_commented_file_with_a_hidden_default_warns(self):
        (self.home / '.pi/agent').mkdir(parents=True)
        (self.home / self.FILE).write_text('{\n // mine\n "defaultProvider": "acme", "defaultModel": "big", '
                                           '"enabledModels": ["acme/small"]\n}')
        self.want()

        self.assertEqual((self.blocked(), self.warnings()), ([], [self.HIDDEN]))

    def test_an_empty_settings_file_stops_nothing(self):
        (self.home / '.pi/agent').mkdir(parents=True)
        (self.home / self.FILE).write_text('  \n')
        self.patterns('acme/small')

        self.assertEqual(self.warnings(), [])
        self.apply()
        self.assertEqual(self.settings(), {'enabledModels': ['acme/small']})

    def test_patterns_that_take_the_files_default_in_say_nothing(self):
        self.settings_file(defaultProvider='acme', defaultModel='big')
        self.patterns('acme/*')

        self.assertEqual(self.warnings(), [])

    def test_patterns_that_are_not_a_list_are_none(self):
        for patterns in (5, True):
            with self.subTest(patterns=patterns):
                self.settings_file(defaultProvider='acme', defaultModel='big', enabledModels=patterns)
                self.want()  # the file holds the default: only the warning's route reads the patterns
                self.assertEqual((self.blocked(), self.warnings()), ([], []))
                self.want('other')  # a default about to be written: the block's route reads them too
                self.assertEqual((self.blocked(), self.warnings()), ([], []))

    def test_a_model_with_no_provider_is_neither_blocked_nor_named(self):
        self.settings_file(enabledModels=['acme/small'])
        self.write_raw({'apps': {'pi': {'settings': {'defaultModel': {'enforce': 'big'}}}}, 'plugins': []})

        self.assertEqual((self.blocked(), self.warnings()), ([], []))

    def test_patterns_that_take_the_default_in(self):
        for pattern in ('acme/big', 'big', 'ACME/*', 'acme/big:high', 'bi', 'ACME/bi', 'Big Model'):
            with self.subTest(pattern=pattern):
                self.settings_file(enabledModels=['other/x', pattern])
                self.want()

                self.assertEqual(self.blocked(), [])

    def test_a_commented_settings_file_holding_the_default_is_not_blocked(self):
        (self.home / '.pi/agent').mkdir(parents=True)
        (self.home / self.FILE).write_text('{\n // mine\n "defaultProvider": "acme", "defaultModel": "big", '
                                           '"enabledModels": ["acme/big"]\n}')
        self.want()

        self.assertEqual(self.blocked(), [])

    def test_a_part_of_another_providers_model_does_not_take_the_default_in(self):
        self.settings_file(enabledModels=['other/bi'])
        self.want()

        self.assertEqual(len(self.blocked()), 1)

    def test_a_key_written_before_keeps_its_value_and_its_claim(self):
        self.settings_file()
        self.want('small')
        self.apply()
        claim = self.receipt()['settings']['pi']
        self.settings_file(**self.settings(), enabledModels=['acme/small'])
        self.want('big')

        self.assertEqual(len(self.blocked()), 1)
        self.apply()
        self.assertEqual(self.settings()['defaultModel'], 'small')
        self.assertEqual(self.receipt()['settings']['pi'], claim)


class Declared(unittest.TestCase):

    def test_a_default_scope_on_settings_that_are_not_json_is_refused(self):
        scope = {'provider': 'p', 'name': 'n', 'within': 'w'}
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(apps, 'DECLARATIONS', Path(folder)):
            Path(folder, 'x.json').write_text(json.dumps(
                {'name': 'X', 'settings': {'path': '~/x.toml', 'format': 'toml'}, 'default_scope': scope}))

            with self.assertRaisesRegex(ValueError, 'default_scope'):
                apps.declared()


if __name__ == '__main__':
    unittest.main()
