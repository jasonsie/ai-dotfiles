"""Follow-ups of the layouts and step-calls reviews (#282): hand-written runs, no browser."""
import json
import unittest

from test_web_teardown_layouts import GUIDE, REFERENCE, Run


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


if __name__ == '__main__':
    unittest.main()
