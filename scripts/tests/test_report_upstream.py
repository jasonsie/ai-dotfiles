import unittest
from unittest import mock

import json

from support import ROOT, load

report = load('upstream/report-upstream.py')

DIFF = '''diff --git a/docs/upstream/codex/docs/config.md b/docs/upstream/codex/docs/config.md
--- a/docs/upstream/codex/docs/config.md
+++ b/docs/upstream/codex/docs/config.md
@@ -3 +3,2 @@
-sandbox_mode = "workspace-write"
+sandbox_mode = "workspace-write-v2"
+The model picks a sandbox for you.
diff --git a/docs/upstream/claude/skills.md b/docs/upstream/claude/skills.md
--- a/docs/upstream/claude/skills.md
+++ b/docs/upstream/claude/skills.md
@@ -9,0 +10 @@
+Claude Code now also reads `~/.agents/skills`.
diff --git a/docs/upstream/pi/themes.md b/docs/upstream/pi/themes.md
--- a/docs/upstream/pi/themes.md
+++ b/docs/upstream/pi/themes.md
@@ -1 +1 @@
-Dark theme
+Dark themes
'''


class ReportUpstreamTest(unittest.TestCase):
    def test_parse_diff_keeps_changed_lines_per_file(self):
        files = report.parse_diff(DIFF)
        added, removed = files['docs/upstream/codex/docs/config.md']
        self.assertEqual(removed, ['sandbox_mode = "workspace-write"'])
        self.assertEqual(len(added), 2)
        self.assertEqual(len(files), 3)

    def test_setup_section_flags_only_watched_names(self):
        keys = ['sandbox_mode', 'model', 'effortLevel']
        lines = report.section_setup(report.parse_diff(DIFF), keys)
        self.assertEqual(len(lines), 2)
        self.assertIn('`sandbox_mode`', lines[1])
        self.assertNotIn('`model`', lines[1])  # "The model picks…" is prose, not the key
        self.assertIn('`.agents/skills`', lines[0])

    def test_page_counts_per_tool(self):
        counts = report.page_counts('M\tdocs/upstream/codex/a.md\nA\tdocs/upstream/pi/b.md\n'
                                    'D\tdocs/upstream/pi/c.md\nR100\tdocs/upstream/pi/d.md\tdocs/upstream/pi/e.md\n')
        self.assertEqual(counts, {'codex': {'A': 0, 'D': 0, 'M': 1}, 'pi': {'A': 1, 'D': 1, 'M': 1}})

    def test_new_skills_ignore_a_first_snapshot(self):
        before = {'mattpocock/skills': ['grilling']}
        after = {'mattpocock/skills': ['grilling', 'tdd'], 'anthropics/skills': ['pdf']}
        self.assertEqual(report.new_skills(before, after), {'mattpocock/skills': ['tdd']})

    def test_every_settings_key_the_installer_sets_is_watched(self):
        declared = [json.loads(path.read_text()) for path in (ROOT / 'lib/installer/apps').glob('*.json')]
        keys = {key for app in declared for keys in app.get('feature_settings', {}).values() for key in keys}
        self.assertTrue(keys)
        self.assertLessEqual(keys, set(report.WATCHED_KEYS))

    def skills_report(self, path, texts):
        lock = {'skills': {'demo': {'repo': 'o/r', 'path': path, 'commit': 'abcdef1234'}}}
        fake = lambda repo, p, ref=None: texts[p][0 if ref else 1]
        with mock.patch.object(report, 'upstream_text', fake):
            return '\n'.join(report.section_skills(lock, {}))

    def test_skills_string_path_unchanged(self):
        out = self.skills_report('a.md', {'a.md': ('x\n', 'x\n')})
        self.assertIn('unchanged upstream', out)
        self.assertNotIn('<details>', out)

    def test_skills_string_path_changed(self):
        out = self.skills_report('a.md', {'a.md': ('x\n', 'y\n')})
        self.assertIn('**changed upstream** (`a.md`)', out)
        self.assertIn('-x', out)
        self.assertIn('+y', out)

    def test_skills_list_path_all_unchanged(self):
        out = self.skills_report(['a.md', 'b.md'], {'a.md': ('x', 'x'), 'b.md': ('y', 'y')})
        self.assertIn('unchanged upstream', out)

    def test_skills_list_path_one_changed(self):
        out = self.skills_report(['a.md', 'b.md'], {'a.md': ('x', 'x'), 'b.md': ('y\n', 'z\n')})
        self.assertIn('(`b.md`)', out)
        self.assertNotIn('`a.md`', out)
        self.assertEqual(out.count('<details>'), 1)

    def test_skills_path_removed_upstream(self):
        out = self.skills_report(['a.md', 'b.md', 'c.md'],
                                 {'a.md': ('x', 'x'), 'b.md': ('y\n', 'z\n'), 'c.md': ('w', None)})
        self.assertIn('**changed upstream** (`b.md`); **removed upstream** (`c.md`)', out)
        self.assertEqual(out.count('<details>'), 1)

    def test_skills_long_diff_is_capped(self):
        pinned = ''.join(f'{i}\n' for i in range(100))
        out = self.skills_report('a.md', {'a.md': (pinned, pinned.replace('\n', ' x\n'))})
        self.assertIn('more lines; compare upstream', out)
        self.assertIn('-0\n', out)
        self.assertNotIn('+99 x', out)

    def test_skills_path_missing_at_pin_fails(self):
        with self.assertRaises(ValueError):
            self.skills_report('a.md', {'a.md': (None, 'x')})

    def test_upstream_text_404_is_none_other_errors_raise(self):
        error = report.subprocess.CalledProcessError
        with mock.patch.object(report, 'gh_json', side_effect=error(1, 'gh', stderr='gh: Not Found (HTTP 404)')):
            self.assertIsNone(report.upstream_text('o/r', 'a.md'))
        with mock.patch.object(report, 'gh_json', side_effect=error(1, 'gh', stderr='gh: Bad credentials (HTTP 401)')):
            with self.assertRaises(error):
                report.upstream_text('o/r', 'a.md')


if __name__ == '__main__':
    unittest.main()
