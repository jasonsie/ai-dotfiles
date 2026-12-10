"""lib/installer/settings_file.py: settings keys edited line by line in a TOML file, comments and layout kept."""
import sys
import tomllib
import unittest

from support import ROOT

sys.path.insert(0, str(ROOT / 'lib/installer'))
from settings_file import merge_toml, set_dotted  # noqa: E402

CODEX = {'approval_policy': 'on-request', 'sandbox_mode': 'workspace-write', 'model': 'm'}


class TomlTest(unittest.TestCase):
    def test_toml_upserts_header_and_keeps_tables(self):
        before = '''# comment kept
model = "old"
model_reasoning_effort = "high"

[projects."/home/test/repo"]
trust_level = "trusted"

[mcp_servers.mine]
command = "x"
'''
        result = merge_toml(before, CODEX)
        parsed = tomllib.loads(result)
        self.assertEqual(parsed['model'], 'm')
        self.assertEqual(parsed['model_reasoning_effort'], 'high')
        self.assertEqual(parsed['sandbox_mode'], 'workspace-write')
        self.assertIn('/home/test/repo', parsed['projects'])
        self.assertEqual(parsed['mcp_servers']['mine']['command'], 'x')
        self.assertTrue(result.startswith('# comment kept\n'))
        self.assertEqual(merge_toml(result, CODEX), result)

    def test_toml_upserts_inside_a_table_and_rejects_deeper_keys(self):
        before = '''model = "m"

[tui]
pet = "disabled"

[tui.nux]
x = 1

[mcp_servers.mine]
command = "x"
'''
        items = ['current-dir', 'git-branch']
        result = merge_toml(before, {'tui.status_line': items})
        parsed = tomllib.loads(result)
        self.assertEqual(parsed['tui'], {'pet': 'disabled', 'status_line': items, 'nux': {'x': 1}})
        self.assertEqual(parsed['mcp_servers']['mine']['command'], 'x')
        self.assertIn('\n[tui]\npet = "disabled"\nstatus_line = ["current-dir", "git-branch"]\n\n[tui.nux]\n', result)
        self.assertEqual(merge_toml(result, {'tui.status_line': items}), result)
        changed = merge_toml(result, {'tui.status_line': ['model']})
        self.assertEqual(tomllib.loads(changed)['tui']['status_line'], ['model'])
        added = merge_toml('model = "m"\n', {'tui.status_line': items})
        self.assertEqual(tomllib.loads(added)['tui']['status_line'], items)
        self.assertTrue(added.endswith('\n[tui]\nstatus_line = ["current-dir", "git-branch"]\n'))
        with self.assertRaisesRegex(ValueError, 'one table deep'):
            merge_toml('', {'a.b.c': True})


class DottedTest(unittest.TestCase):
    def test_a_scalar_on_the_way_to_a_key_becomes_an_object(self):
        data = {'tui': 'plain', 'kept': 1}
        set_dotted(data, 'tui.status_line', ['model'])
        self.assertEqual(data, {'tui': {'status_line': ['model']}, 'kept': 1})


if __name__ == '__main__':
    unittest.main()
