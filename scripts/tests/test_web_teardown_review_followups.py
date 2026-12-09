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


def price_flags(test, offers):
    html = ('<html><body><script type="application/ld+json">'
            + json.dumps({'@type': 'Product', 'offers': offers}) + '</script></body></html>')
    run = StepRun(test)
    run.page('/p', [document(f'{SITE}/p', html)], rendered=html)
    return next(item for item in run.analyze()['seo'] if item['kind'] == 'price')['flags']


class Prices(unittest.TestCase):
    def test_indian_digit_grouping_is_read(self):
        flags = price_flags(self, [{'price': '₹1,23,456.00', 'priceCurrency': 'INR'},
                                   {'price': '12,34,567', 'priceCurrency': 'INR'}])
        self.assertEqual(flags['prices'], ['123456.00 INR (written "₹1,23,456.00")',
                                           '1234567 INR (written "12,34,567")'])
        self.assertIsNone(flags['ambiguous'])

    def test_a_currency_the_data_states_is_kept_and_the_contradicting_sign_noted(self):
        flags = price_flags(self, [{'price': '€5.00', 'priceCurrency': 'USD'}, {'price': '£5.00', 'priceCurrency': 'GBP'},
                                   {'price': '$5.00', 'priceCurrency': 'CAD'}])
        self.assertEqual(flags['prices'], ['5.00 USD (written "€5.00"; the text names EUR)',
                                           '5.00 GBP (written "£5.00")', '5.00 CAD (written "$5.00")'])
        self.assertEqual(flags['contradicted'], 1)


if __name__ == '__main__':
    unittest.main()
