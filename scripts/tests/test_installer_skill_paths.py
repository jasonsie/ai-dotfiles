"""A plugin's manifest `skills` paths (plugins/manifest-reference.md): skill folders or folders of them, added to
the default `skills/`; a path that leaves the plugin or is missing blocks the plugin.

Run: python3 -m unittest discover -s scripts/tests -p 'test_installer_skill_paths.py' -v
"""
import json
import shutil
import unittest

from test_installer_run import Folders


def skill(name):
    return f'---\nname: {name}\ndescription: Does {name}.\n---\nDo {name}.\n'


class ManifestSkills(Folders):

    def nested(self, listed, **files):
        shutil.rmtree(self.fetched / 'kit', ignore_errors=True)
        self.fetch('kit', '1.3.1', {'.claude-plugin/plugin.json': json.dumps({'name': 'kit', 'skills': listed}),
                                    'skills/engineering/tdd/SKILL.md': skill('tdd'),
                                    'skills/engineering/tdd/notes.md': 'notes\n',
                                    'skills/in-progress/draft/SKILL.md': skill('draft'), **files})

    def placed(self):
        return sorted(record.path for record in self.records()
                      if record.action == 'place' and record.plugin != 'which-skill')

    def test_listed_skill_folders_are_placed_and_unlisted_ones_are_not(self):
        self.nested(['./skills/engineering/tdd'])
        self.assertEqual(['.claude/skills/tdd/SKILL.md', '.claude/skills/tdd/notes.md'], self.placed())
        self.apply()
        listing = (self.home / '.claude/skills/which-skill/SKILL.md').read_text()
        self.assertIn('| `tdd` | Does tdd. |', listing)
        self.assertEqual([], self.records())

    def test_listed_folders_of_skills_add_to_the_default_scan(self):
        self.nested('./extra', **{'skills/plain/SKILL.md': skill('plain'), 'extra/more/SKILL.md': skill('more')})
        self.assertEqual(['.claude/skills/more/SKILL.md', '.claude/skills/plain/SKILL.md'], self.placed())

    def test_a_path_listing_the_default_scan_places_each_skill_once(self):
        self.nested(['./skills/', './skills/plain'], **{'skills/plain/SKILL.md': skill('plain')})
        self.assertEqual(['.claude/skills/plain/SKILL.md'], self.placed())

    def test_the_default_layout_is_unchanged_without_the_field(self):
        self.assertEqual(['.claude/skills/alpha/SKILL.md', '.claude/skills/beta/SKILL.md',
                          '.claude/skills/beta/scripts/run.py'], self.placed())

    def test_a_bad_path_or_a_name_held_twice_blocks_the_plugin_in_one_line(self):
        twice = {'skills/tdd/SKILL.md': skill('tdd')}
        for listed, files, why in ((['./../outside'], {}, 'leaves the plugin'),
                                   (['/etc'], {}, 'does not start with "./"'),
                                   (['./skills/gone'], {}, 'is not a folder in the plugin'),
                                   ([3], {}, 'is not a path'),
                                   (['./skills/engineering/tdd'], twice, 'two skills are named tdd')):
            with self.subTest(listed=listed):
                self.nested(listed, **files)
                blocked = [record for record in self.records() if record.action == 'blocked']
                self.assertEqual(1, len(blocked))
                self.assertIn(why, blocked[0].detail)
                self.assertEqual([], self.placed())


if __name__ == '__main__':
    unittest.main()
