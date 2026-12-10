"""The run in a cloud session (#212): the skills config/cloud.json keeps local, and the features that do not run
there, stay out. The cloud setup says it is one with AI_DOTFILES_CLOUD=1.

Run: python3 -m unittest discover -s scripts/tests -p 'test_installer_cloud.py' -v
"""
import json
import os
import unittest
from unittest import mock

import test_installer_run
from test_installer_run import SKILL_A, SKILL_B
from installer import run  # noqa: E402  (test_installer_run puts lib/ on the path)

LOCAL = '---\nname: approve\ndescription: Lands a branch.\n---\nApprove.\n'


class Cloud(test_installer_run.Folders):

    def setUp(self):
        super().setUp()
        patch = mock.patch.dict(os.environ, {'AI_DOTFILES_CLOUD': '1'})
        patch.start()
        self.addCleanup(patch.stop)
        self.write_config(plugins=[{'name': 'kit', 'source': 'github:someone/kit', 'version': '1.3.1'}],
                          features=['small-commits', 'worktree-guard', 'git', 'herdr-title'],
                          installer={'source': 'github:someone/installer', 'version': '1.4.0'})
        self.fetch('kit', '1.3.1', {'skills/alpha/SKILL.md': SKILL_A, 'skills/approve/SKILL.md': LOCAL,
                                    'skills/beta/SKILL.md': SKILL_B})

    def skills(self):
        return sorted(path.name for path in (self.home / '.claude/skills').iterdir())

    def test_the_skills_kept_local_are_absent_from_plugins_the_core_and_which_skill(self):
        self.apply()
        self.assertEqual(['alpha', 'beta', 'small-commits', 'which-skill'], self.skills())
        self.assertNotIn('approve', (self.home / '.claude/skills/which-skill/SKILL.md').read_text())

    def test_the_plan_names_each_skill_it_leaves_out(self):
        left = [record.detail for record in self.records()
                if record.action == 'not carried' and record.plugin == 'kit']
        self.assertEqual(['its skill approve stays out of a cloud session'], left)

    def test_only_the_features_a_cloud_session_runs_are_placed(self):
        self.apply()
        core = self.home / '.local/share/ai-dotfiles/1.4.0'
        self.assertTrue((core / 'features/small-commits/feature.json').is_file())
        self.assertEqual([], [path for path in ('features/worktree-guard', 'features/git', 'features/herdr-title')
                              if (core / path).exists()])
        self.assertEqual(['small-commits'], self.receipt()['core']['features'])
        hooks = json.loads((self.home / '.claude/settings.json').read_text())['hooks']
        self.assertEqual(['PreToolUse'], sorted(hooks))

    def test_a_second_run_there_is_empty_and_needs_no_plugin(self):
        self.apply()
        self.assertEqual([], self.records())
        self.assertEqual([], run.needed(self.person))

    def test_anywhere_else_nothing_is_left_out(self):
        del os.environ['AI_DOTFILES_CLOUD']
        self.apply()
        self.assertIn('approve', self.skills())
        self.assertIn('worktree-guard', self.skills())


class PiExtensions(test_installer_run.Folders):
    """Pi has no hook file: the core links the files its extensions folder loads."""

    HOOKS, FOOTER = '.pi/agent/extensions/ai-dotfiles-hooks.ts', '.pi/agent/extensions/ai-dotfiles-statusline.ts'

    def setUp(self):
        super().setUp()
        self.core = self.home / '.local/share/ai-dotfiles/1.4.0'

    def name(self, *features, apps=('pi',)):
        self.write_config(apps=list(apps), features=list(features),
                          installer={'source': 'github:someone/installer', 'version': '1.4.0'})

    def target(self, path):
        return os.readlink(self.home / path)

    def extension_records(self):
        return {record.path: record.detail for record in self.records() if '.pi/agent/extensions' in record.path}

    def test_each_extension_follows_what_the_features_ask_for(self):
        self.name('small-commits')
        self.apply()
        self.assertEqual(str(self.core / 'scripts/agent_hooks.ts'), self.target(self.HOOKS))
        self.assertFalse((self.home / self.FOOTER).is_symlink())
        self.name('statusline')
        self.apply()
        self.assertEqual(str(self.core / 'features/statusline/statusline.ts'), self.target(self.FOOTER))
        self.assertFalse((self.home / self.HOOKS).is_symlink(), 'no named feature hooks into Pi any more')

    def test_without_pi_among_the_apps_its_extensions_are_not_touched(self):
        self.name('small-commits', 'statusline', apps=('claude-code',))
        self.assertEqual({}, self.extension_records())


OWN_SKILLS = ('collect-docs', 'herdr', 'house-style', 'learn', 'onboard', 'portable-plugin', 'tutor',
              'web-teardown')
FOLDERS = ('.claude/skills', '.agents/skills', '.gemini/config/skills')


class OwnSkills(test_installer_run.Folders):
    """This repo's own skills are core features, one each; web-teardown also gets its command (D45)."""

    COMMAND = '.local/bin/web-teardown'

    def setUp(self):
        super().setUp()
        self.core = self.home / '.local/share/ai-dotfiles/1.4.0'
        self.name(*OWN_SKILLS)

    def name(self, *features):
        self.write_config(apps=['claude-code', 'codex', 'antigravity'], features=list(features),
                          installer={'source': 'github:someone/installer', 'version': '1.4.0'})

    def test_each_skill_is_linked_from_every_skill_folder_and_web_teardown_gets_its_command(self):
        self.apply()
        for folder in FOLDERS:
            for skill in OWN_SKILLS:
                with self.subTest(folder=folder, skill=skill):
                    self.assertEqual(str(self.core / 'skills' / skill), os.readlink(self.home / folder / skill))
                    self.assertTrue((self.home / folder / skill / 'SKILL.md').is_file())
        self.assertEqual(str(self.core / 'skills/web-teardown/scripts/web_teardown.py'),
                         os.readlink(self.home / self.COMMAND))
        self.assertTrue(os.access(self.home / self.COMMAND, os.X_OK))
        self.assertTrue((self.core / 'skills/web-teardown/scripts/pins.json').is_file())
        self.assertEqual([], self.records())

    def test_the_command_goes_with_its_feature(self):
        self.apply()
        self.name('herdr')
        self.apply()
        self.assertFalse((self.home / self.COMMAND).is_symlink())
        self.assertTrue((self.home / '.local/bin/ai-dotfiles').is_symlink())

    def test_only_the_skills_the_cloud_runs_are_placed_there_and_not_web_teardown_or_its_command(self):
        with mock.patch.dict(os.environ, {'AI_DOTFILES_CLOUD': '1'}):
            self.apply()
        self.assertEqual(['house-style', 'learn', 'onboard', 'tutor', 'which-skill'],
                         sorted(path.name for path in (self.home / '.claude/skills').iterdir()))
        self.assertFalse((self.home / self.COMMAND).is_symlink())

    def test_the_command_link_and_an_extension_are_not_called_core_skills(self):
        self.write_config(apps=['pi'], features=['web-teardown', 'small-commits'],
                          installer={'source': 'github:someone/installer', 'version': '1.4.0'})
        details = {record.path: record.detail for record in self.records() if record.action == 'link'}
        self.assertNotIn('core skill', details[self.COMMAND])
        self.assertNotIn('core skill', details['.pi/agent/extensions/ai-dotfiles-hooks.ts'])
        self.assertIn('core skill', details['.agents/skills/web-teardown'])


if __name__ == '__main__':
    unittest.main()
