"""Follow-ups of the layouts and step-calls reviews (#282): hand-written runs, no browser."""
import json
import unittest

from test_web_teardown_layouts import GUIDE, REFERENCE, Run
from web_teardown_run import SITE, Run as StepRun, document, script


class MergedTemplateComponents(Run):
    def test_each_kind_of_a_merged_template_is_read_for_its_components(self):
        self.page('/guide/signals', GUIDE)
        self.page('/api/core/signal', REFERENCE)
        found = self.analyze()
        self.assertEqual([t['pages'] for t in found['run']['templates']], [['p1', 'p2']])
        drafted = json.loads((self.run_folder / 'design/components.json').read_text())['components']['templates']
        by_page = {t['page']: {row['name'] for row in t['components']} for t in drafted}
        self.assertEqual(sorted(by_page), ['p1', 'p2'])
        self.assertIn('doc-callout', ' '.join(by_page['p1']))
        self.assertNotIn('doc-callout', ' '.join(by_page['p2']))
        self.assertEqual([t['kinds'] for t in drafted], [['/guide/signals'], ['/api/core/signal']])
        self.assertIn('p2', (self.report / 'design/components.md').read_text())


class StepChunkTotal(unittest.TestCase):
    def test_more_blocks_than_the_analysis_keeps_are_counted_in_full(self):
        teardown = StepRun(self)
        teardown.page('/', [document(f'{SITE}/', '<html></html>')])
        blocks = ''.join(f'function V{n}(rf){{ɵɵdefer({n},0);}}\n' for n in range(55))
        teardown.step('open', [script(f'{SITE}/many.js', blocks, at=9)])
        teardown.analyze()
        shown = teardown.command('inspect', 'code', 'many.js', '--find', 'V0(')
        self.assertIn('… 43 more, not shown', shown)


if __name__ == '__main__':
    unittest.main()
