"""The run in a cloud session (#212): the skills config/cloud.json keeps local, and the features that do not run
there, stay out. The cloud setup says it is one with AI_DOTFILES_CLOUD=1.

Run: python3 -m unittest discover -s scripts/tests -p 'test_helper_cloud.py' -v
"""
import json
import os
import unittest
from unittest import mock

import test_helper_run
from test_helper_run import SKILL_A, SKILL_B
from helper import run  # noqa: E402  (test_helper_run puts lib/ on the path)

LOCAL = '---\nname: approve\ndescription: Lands a branch.\n---\nApprove.\n'


class Cloud(test_helper_run.Folders):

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
        self.assertEqual([], [path for path in ('skills/worktree-guard', 'skills/git', 'features/herdr-title')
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


class Beside(test_helper_run.Folders):
    """Beside today's installer, whose links into its checkout sit where the helper would write: the person's folder
    wins, and only a link into the checkout AI_DOTFILES_REPLACE_LINKS names is set aside."""

    def setUp(self):
        super().setUp()
        self.checkout = self.home.parent / 'checkout'
        (self.checkout / 'skills/alpha').mkdir(parents=True)
        (self.checkout / 'skills/alpha/SKILL.md').write_text('the checkout alpha\n')
        (self.checkout / 'rules.md').write_text('the checkout rules\n')
        (self.person / 'rules.md').write_text('my rules\n')
        (self.home / '.claude/skills').mkdir(parents=True)
        self.alpha = self.home / '.claude/skills/alpha'
        self.rules = self.home / '.claude/CLAUDE.md'
        self.alpha.symlink_to(self.checkout / 'skills/alpha')
        self.rules.symlink_to(self.checkout / 'rules.md')
        patch = mock.patch.dict(os.environ, {'AI_DOTFILES_REPLACE_LINKS': str(self.checkout)})
        patch.start()
        self.addCleanup(patch.stop)

    def untouched(self):
        self.assertEqual('the checkout alpha\n', (self.checkout / 'skills/alpha/SKILL.md').read_text())
        self.assertEqual('the checkout rules\n', (self.checkout / 'rules.md').read_text())

    def test_the_persons_files_take_the_places_of_the_links_and_the_checkout_is_not_written(self):
        self.apply()
        self.assertEqual((False, 'my rules\n'), (self.rules.is_symlink(), self.rules.read_text()))
        self.assertEqual((False, SKILL_A), (self.alpha.is_symlink(), (self.alpha / 'SKILL.md').read_text()))
        self.untouched()
        self.assertEqual([], self.records())

    def test_a_link_leading_elsewhere_still_stops_the_run(self):
        self.rules.unlink()
        self.rules.symlink_to(self.person / 'rules.md')
        with self.assertRaises(RuntimeError):
            self.apply()
        self.assertTrue(self.alpha.is_symlink())

    def test_a_failed_write_puts_the_links_back(self):
        plan = self.plan()
        with mock.patch.object(run, 'write_json', side_effect=OSError('disk full')), self.assertRaises(OSError):
            run.apply(plan, ask=None)
        self.assertEqual((True, True), (self.rules.is_symlink(), self.alpha.is_symlink()))
        self.untouched()


class CoreLinks(test_helper_run.Folders):
    """The core's links where today's installer linked its checkout: they are set in place of those links."""

    def setUp(self):
        super().setUp()
        self.checkout = self.home.parent / 'checkout'
        for folder in ('features/small-commits', 'scripts', 'skills'):
            (self.checkout / folder).mkdir(parents=True)
        (self.checkout / 'features/small-commits/SKILL.md').write_text('the checkout skill\n')
        (self.checkout / 'scripts/ai-dotfiles').write_text('the checkout command\n')
        self.write_config(apps=['claude-code'], features=['small-commits'],
                          installer={'source': 'github:someone/installer', 'version': '1.4.0'})
        self.skill = self.home / '.claude/skills/small-commits'
        self.command = self.home / '.local/bin/ai-dotfiles'
        self.link(self.skill, self.checkout / 'features/small-commits')
        self.link(self.command, self.checkout / 'scripts/ai-dotfiles')
        self.core = self.home / '.local/share/ai-dotfiles/1.4.0'
        patch = mock.patch.dict(os.environ, {'AI_DOTFILES_REPLACE_LINKS': str(self.checkout)})
        patch.start()
        self.addCleanup(patch.stop)

    def link(self, path, target):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        path.symlink_to(target)

    def untouched(self):
        self.assertEqual(['SKILL.md'], os.listdir(self.checkout / 'features/small-commits'))
        self.assertEqual(['ai-dotfiles'], os.listdir(self.checkout / 'scripts'))
        self.assertEqual('the checkout command\n', (self.checkout / 'scripts/ai-dotfiles').read_text())

    def actions(self):
        return {record.path: (record.action, record.detail) for record in self.records()
                if record.path in ('.claude/skills/small-commits', '.local/bin/ai-dotfiles')}

    def test_the_core_links_take_the_places_of_the_old_links_and_the_checkout_is_not_written(self):
        planned = self.actions()
        self.assertEqual(['link', 'link'], [action for action, _ in planned.values()])
        self.assertTrue(all("in place of the old installer's link" in detail for _, detail in planned.values()))
        self.apply()
        self.assertEqual(str(self.core / 'features/small-commits'), os.readlink(self.skill))
        self.assertEqual(str(self.core / 'scripts/ai-dotfiles'), os.readlink(self.command))
        self.untouched()
        self.assertEqual([], self.records())

    def test_a_link_to_the_checkout_above_the_skill_is_replaced_and_not_written_through(self):
        skills = self.home / '.claude/skills'
        self.skill.unlink()
        skills.rmdir()
        skills.symlink_to(self.checkout / 'skills')
        self.apply()
        self.assertFalse(skills.is_symlink())
        self.assertEqual(str(self.core / 'features/small-commits'), os.readlink(self.skill))
        self.assertEqual([], os.listdir(self.checkout / 'skills'))

    def test_a_core_link_leading_elsewhere_is_still_left(self):
        self.link(self.command, self.person / 'rules.md')
        action, detail = self.actions()['.local/bin/ai-dotfiles']
        self.assertEqual('left', action)
        self.assertIn("not the helper's", detail)

    def test_without_the_variable_the_old_links_are_left_as_they_are(self):
        del os.environ['AI_DOTFILES_REPLACE_LINKS']
        self.assertEqual(['left', 'left'], [action for action, _ in self.actions().values()])

    def test_a_failed_write_puts_the_core_links_back(self):
        plan = self.plan()
        with mock.patch.object(run, 'write_json', side_effect=OSError('disk full')), self.assertRaises(OSError):
            run.apply(plan, ask=None)
        self.assertEqual(str(self.checkout / 'features/small-commits'), os.readlink(self.skill))
        self.assertEqual(str(self.checkout / 'scripts/ai-dotfiles'), os.readlink(self.command))
        self.untouched()

    def test_a_failed_write_puts_a_link_above_the_skill_back(self):
        skills = self.home / '.claude/skills'
        self.skill.unlink()
        skills.rmdir()
        skills.symlink_to(self.checkout / 'skills')
        plan = self.plan()
        with mock.patch.object(run, 'write_json', side_effect=OSError('disk full')), self.assertRaises(OSError):
            run.apply(plan, ask=None)
        self.assertEqual(str(self.checkout / 'skills'), os.readlink(skills))
        self.assertEqual([], os.listdir(self.checkout / 'skills'))


class PiExtensions(test_helper_run.Folders):
    """Pi has no hook file: the core links the files its extensions folder loads, in place of the old installer's."""

    HOOKS, FOOTER = '.pi/agent/extensions/ai-dotfiles-hooks.ts', '.pi/agent/extensions/ai-dotfiles-statusline.ts'
    RETIRED = '.pi/agent/extensions/ai-dotfiles-daily-log.ts'

    def setUp(self):
        super().setUp()
        self.checkout = self.home.parent / 'checkout'
        (self.checkout / 'scripts').mkdir(parents=True)
        for name in ('agent_hooks.ts', 'statusline.ts'):
            (self.checkout / 'scripts' / name).write_text(f'the checkout {name}\n')
        self.core = self.home / '.local/share/ai-dotfiles/1.4.0'
        for path, target in ((self.HOOKS, 'agent_hooks.ts'), (self.FOOTER, 'statusline.ts'),
                             (self.RETIRED, 'daily_log.ts')):
            link = self.home / path
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(self.checkout / 'scripts' / target)
        patch = mock.patch.dict(os.environ, {'AI_DOTFILES_REPLACE_LINKS': str(self.checkout)})
        patch.start()
        self.addCleanup(patch.stop)

    def name(self, *features, apps=('pi',)):
        self.write_config(apps=list(apps), features=list(features),
                          installer={'source': 'github:someone/installer', 'version': '1.4.0'})

    def target(self, path):
        return os.readlink(self.home / path)

    def extension_records(self):
        return {record.path: record.detail for record in self.records() if '.pi/agent/extensions' in record.path}

    def test_the_cores_copies_take_the_places_of_the_old_extension_links_and_the_retired_one_goes(self):
        self.name('small-commits', 'statusline')
        planned = self.extension_records()
        self.assertEqual({self.HOOKS, self.FOOTER, self.RETIRED}, set(planned))
        self.assertTrue(all("in place of the old installer's link" in detail for detail in planned.values()))
        self.apply()
        self.assertEqual(str(self.core / 'scripts/agent_hooks.ts'), self.target(self.HOOKS))
        self.assertEqual(str(self.core / 'scripts/statusline.ts'), self.target(self.FOOTER))
        self.assertTrue((self.home / self.HOOKS).is_file() and (self.home / self.FOOTER).is_file())
        self.assertFalse((self.home / self.RETIRED).is_symlink())
        self.assertEqual(['agent_hooks.ts', 'statusline.ts'], sorted(os.listdir(self.checkout / 'scripts')))
        self.assertEqual([], self.records())

    def test_each_extension_follows_what_the_features_ask_for(self):
        self.name('small-commits')
        self.apply()
        self.assertEqual(str(self.core / 'scripts/agent_hooks.ts'), self.target(self.HOOKS))
        self.assertEqual(str(self.checkout / 'scripts/statusline.ts'), self.target(self.FOOTER))
        self.name('statusline')
        self.apply()
        self.assertEqual(str(self.core / 'scripts/statusline.ts'), self.target(self.FOOTER))
        self.assertFalse((self.home / self.HOOKS).is_symlink(), 'no named feature hooks into Pi any more')

    def test_without_pi_among_the_apps_its_extensions_are_not_touched(self):
        self.name('small-commits', 'statusline', apps=('claude-code',))
        self.assertEqual({}, self.extension_records())

    def test_without_the_variable_the_old_extension_links_stay(self):
        del os.environ['AI_DOTFILES_REPLACE_LINKS']
        self.name('small-commits', 'statusline')
        self.apply()
        self.assertEqual(str(self.checkout / 'scripts/agent_hooks.ts'), self.target(self.HOOKS))
        self.assertTrue((self.home / self.RETIRED).is_symlink())


OWN_SKILLS = ('collect-docs', 'herdr', 'house-style', 'learn', 'onboard', 'portable-plugin', 'tutor',
              'web-teardown')
FOLDERS = ('.claude/skills', '.agents/skills', '.gemini/config/skills')


class OwnSkills(test_helper_run.Folders):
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

    def test_the_old_installers_links_to_them_are_replaced(self):
        checkout = self.home.parent / 'checkout'
        (checkout / 'skills/web-teardown/scripts').mkdir(parents=True)
        (checkout / 'skills/web-teardown/scripts/web_teardown.py').write_text('old\n')
        old = {f'{folder}/web-teardown': 'skills/web-teardown' for folder in FOLDERS}
        old[self.COMMAND] = 'skills/web-teardown/scripts/web_teardown.py'
        for path, target in old.items():
            (self.home / path).parent.mkdir(parents=True, exist_ok=True)
            (self.home / path).symlink_to(checkout / target)
        with mock.patch.dict(os.environ, {'AI_DOTFILES_REPLACE_LINKS': str(checkout)}):
            self.apply()
        for path in old:
            self.assertTrue(os.readlink(self.home / path).startswith(str(self.core)), path)
        self.assertEqual(['web_teardown.py'], os.listdir(checkout / 'skills/web-teardown/scripts'))

    def test_the_command_link_and_an_extension_are_not_called_core_skills(self):
        self.write_config(apps=['pi'], features=['web-teardown', 'small-commits'],
                          installer={'source': 'github:someone/installer', 'version': '1.4.0'})
        details = {record.path: record.detail for record in self.records() if record.action == 'link'}
        self.assertNotIn('core skill', details[self.COMMAND])
        self.assertNotIn('core skill', details['.pi/agent/extensions/ai-dotfiles-hooks.ts'])
        self.assertIn('core skill', details['.agents/skills/web-teardown'])


if __name__ == '__main__':
    unittest.main()
