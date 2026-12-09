"""What analyze reads again for a step's deferred blocks: only scripts the step itself loaded."""
import sys
import unittest
from unittest import mock

from support import ROOT
from web_teardown_run import SITE, Run, document, entry, script

sys.path.insert(0, str(ROOT / 'skills/web-teardown/scripts'))
from teardown import boot, script_roles, step_timeline  # noqa: E402

MAIN = 'boot()'
CHUNK = 'export const panel = 1'


class StepBlocksCost(unittest.TestCase):
    def read_by(self, *steps):
        teardown = Run(self)
        teardown.page('/', [document(f'{SITE}/', '<html></html>'), script(f'{SITE}/main.js', MAIN)])
        for entries in steps:
            teardown.step('act', entries)
        with mock.patch.object(boot, 'deferred', wraps=boot.deferred) as blocks, \
                mock.patch.object(boot, 'defer_functions', wraps=boot.defer_functions) as searched:
            step_timeline.analyze_run(teardown.folder, None)
        return [call.args[0] for call in blocks.call_args_list], [call.args[0] for call in searched.call_args_list]

    def test_a_step_with_no_new_script_reads_none(self):
        calls = [entry(f'{SITE}/api/cart', at=9)]
        self.assertEqual(self.read_by(calls, [script(f'{SITE}/main.js', MAIN, at=10)]), ([], []))

    def test_only_a_new_script_is_read_for_blocks_and_each_is_searched_once(self):
        blocks, searched = self.read_by([script(f'{SITE}/panel.js', CHUNK, at=9)],
                                        [script(f'{SITE}/other.js', 'other()', at=10)])
        self.assertEqual(blocks, [CHUNK, 'other()'])
        self.assertEqual(sorted(searched), sorted([MAIN, CHUNK, 'other()']))

    def test_a_bundle_that_gives_defer_names_has_its_exports_and_imports_read_once(self):
        runtime = 'function Zt(){return"NgDefer"}function Qe(i){Zt(i,"NgDefer")}export{Qe as d};'
        teardown = Run(self)
        teardown.page('/', [document(f'{SITE}/', '<html></html>'), script(f'{SITE}/main.js', runtime)])
        for n in (1, 2):
            teardown.step('act', [script(f'{SITE}/route{n}.js', f'import{{d as q}}from"./main.js";q(1,0,F{n});', at=n)])
        with mock.patch.object(script_roles, 'exported_by', wraps=script_roles.exported_by) as exports, \
                mock.patch.object(script_roles, 'imported', wraps=script_roles.imported) as imports:
            step_timeline.analyze_run(teardown.folder, None)
        self.assertEqual(sum(call.args[0].text == runtime for call in exports.call_args_list), 2)  # defers, triggers
        self.assertNotIn(runtime, [call.args[0].text for call in imports.call_args_list])
        found = (teardown.folder / 'anatomy/steps/j01-s02/scripts.json').read_text()
        self.assertIn('Angular @defer block', found)


if __name__ == '__main__':
    unittest.main()
