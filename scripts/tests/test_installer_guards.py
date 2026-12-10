"""The plan's guards (#321): a shadowed rules file, a moved app folder and a hidden default model.

Run: python3 -m unittest discover -s scripts/tests -p 'test_installer_guards.py' -v
"""
import os
import unittest
from unittest import mock

from test_installer_run import Folders, run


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
            'Codex: ~/.codex/AGENTS.override.md hides ~/.codex/AGENTS.md; the rules take effect once it is empty',
            'Pi: ~/.pi/agent/AGENTS.override.md hides ~/.pi/agent/AGENTS.md; the rules take effect once it is empty'])
        self.apply()
        self.assertEqual((self.home / '.codex/AGENTS.md').read_text(), 'Be brief.\n')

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
            'Claude Code: CLAUDE_CONFIG_DIR is /elsewhere/claude, but the installer writes ~/.claude',
            'Codex: CODEX_HOME is ~/other, but the installer writes ~/.codex',
            f'Pi: PI_CODING_AGENT_DIR is {self.home / ".pi"}, but the installer writes ~/.pi/agent'])

    def test_a_variable_of_an_app_not_named_says_nothing(self):
        self.write_config(apps=('claude-code',))
        os.environ['CODEX_HOME'] = '/elsewhere'

        self.assertEqual(self.warnings(), [])


if __name__ == '__main__':
    unittest.main()
