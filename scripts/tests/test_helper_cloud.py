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


if __name__ == '__main__':
    unittest.main()
