"""Follow-ups of the layouts and step-calls reviews (#282): hand-written runs, no browser."""
import json
import sys
import unittest

from support import ROOT
from test_web_teardown_layouts import GUIDE, PLAIN, PRICING, REFERENCE, Run, docs, utility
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


    def four_kinds(self):
        self.page('/guide/signals', GUIDE)
        self.page('/api/core/signal', REFERENCE)
        self.page('/tutorials/one', docs('<h1>One</h1><doc-tabs><p>t</p></doc-tabs>'))
        self.page('/blog/two', docs('<h1>Two</h1><doc-quote><p>q</p></doc-quote>'))
        found = self.analyze()
        self.assertEqual(len(found['run']['templates']), 1)

    def test_kinds_of_one_template_are_named_and_not_counted_as_templates(self):
        self.four_kinds()
        text = (self.report / 'design/components.md').read_text()
        self.assertNotIn('On most templates', text)
        headings = [line for line in text.splitlines() if line.startswith('## Template')]
        self.assertEqual(len(headings), 4)
        for heading, kind in zip(headings, ('/guide/signals', '/api/core/signal', '/tutorials/one', '/blog/two')):
            self.assertIn(f'kind `{kind}`', heading)

    def test_inspect_says_how_many_sections_and_templates(self):
        self.four_kinds()
        self.assertIn('in 4 sections of 1 template', self.command('inspect', 'design', 'components'))
        self.assertIn('in 4 sections of 1 template', self.command('inspect', 'design'))

    def test_kinds_with_the_same_components_are_one_section_naming_the_template_once(self):
        self.page('/guide/signals', GUIDE)
        self.page('/tutorials/signals', GUIDE)
        self.analyze()
        drafted = json.loads((self.run_folder / 'design/components.json').read_text())['components']['templates']
        self.assertEqual([(t['templates'], t['kinds']) for t in drafted],
                         [(['/guide/signals (+1 kind)'], ['/guide/signals', '/tutorials/signals'])])
        shown = self.command('inspect', 'design', 'components')
        self.assertIn('/guide/signals (+1 kind) kinds /guide/signals, /tutorials/signals (p1): 7 components', shown)


class PageChunkTotal(unittest.TestCase):
    def test_the_evidence_counts_every_deferred_block_of_a_page_script(self):
        teardown = StepRun(self)
        blocks = ''.join(f'function V{n}(rf){{ɵɵdefer({n},0);}}\n' for n in range(55))
        teardown.page('/', [document(f'{SITE}/', '<html><body><script src="/many.js"></script></body></html>'),
                            script(f'{SITE}/many.js', blocks)])
        found = teardown.analyze()
        items = [item for question in found.values() for item in question if item.get('kind') == 'deferred']
        self.assertEqual([item['flags']['blocks'] for item in items], [55])
        self.assertIn('55 deferred blocks', items[0]['value'])


    def deferred_blocks(self, defers, lazies):
        teardown = StepRun(self)
        code = ''.join(f'function V{n}(rf){{ɵɵdefer({n},0);}}\n' for n in range(defers))
        code += ''.join(f'const L{n}=React.lazy(()=>import("./c{n}.js"));\n' for n in range(lazies))
        teardown.page('/', [document(f'{SITE}/', '<html><body><script src="/many.js"></script></body></html>'),
                            script(f'{SITE}/many.js', code)])
        found = teardown.analyze()
        return [item['flags']['blocks'] for question in found.values() for item in question if item.get('kind') == 'deferred']

    def test_a_short_list_is_counted_as_it_is(self):
        self.assertEqual(self.deferred_blocks(10, 0), [10])

    def test_lazy_components_are_not_deferred_blocks(self):
        self.assertEqual(self.deferred_blocks(5, 20), [5])

    def test_past_the_kept_list_only_deferred_blocks_are_counted(self):
        self.assertEqual(self.deferred_blocks(30, 30), [30])


class ProductReadsEachKind(Run):
    def test_a_kind_with_many_results_shows_a_result_list_beside_a_kind_with_few(self):
        hits = lambda count: ''.join(f'<div class="hit"><img src="{n}.png"><h3>Hit {n}</h3><p>words</p></div>'
                                     for n in range(count))
        self.page('/guide/signals', docs('<h1>Signals</h1><section>' + hits(3) + '</section>'))
        self.page('/search?q=signals', docs('<h1>Results</h1><section>' + hits(9) + '</section>'))
        found = self.analyze()
        self.assertEqual(len(found['run']['templates']), 1)
        written = json.loads((self.run_folder / 'design/components.json').read_text())['components']
        self.assertEqual(list(written), ['templates'])  # each kind's own draft is for product, not a second copy on disk
        product = json.loads((self.run_folder / 'design/product.json').read_text())['product']
        markers = {m['marker'] for ranked in product['ranking'] if ranked['type'] == 'search' for m in ranked['markers']}
        self.assertIn('result-list', markers)


class SharedPartsCountTemplates(Run):
    def test_parts_shared_across_four_templates_count_templates_not_kinds(self):
        self.page('/guide/signals', GUIDE)
        self.page('/api/core/signal', REFERENCE)
        self.page('/tutorials/one', docs('<h1>One</h1><doc-tabs><p>t</p></doc-tabs>'))
        self.page('/shoes/red', utility('<div><h1>Ship faster</h1><p>words</p><a>Start</a></div>'))
        self.page('/pricing', PRICING)
        self.page('/about', PLAIN)
        found = self.analyze()
        self.assertEqual(len(found['run']['templates']), 4)
        text = (self.report / 'design/components.md').read_text()
        rows = {line.split('|')[2].strip(): line.split('|')[1].strip() for line in text.splitlines()
                if line.startswith('| ') and ' of ' in line.split('|')[1]}
        self.assertEqual(rows['main'], '4 of 4')
        self.assertEqual(rows['header'], '3 of 4')
        self.assertNotIn('of 6', text)
        self.assertIn('in 6 sections of 4 templates', self.command('inspect', 'design', 'components'))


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


class StepStateScrubbing(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT / 'skills/web-teardown/scripts'))
        self.addCleanup(sys.path.remove, str(ROOT / 'skills/web-teardown/scripts'))
        from teardown import journeys
        self.journeys = journeys

    def test_a_state_before_a_step_keeps_no_frame_or_socket_secret(self):
        state = {'origin': 1, 'frames': [{'src': 'https://pay.invalid/embed?password=abc123&lang=en', 'sandbox': None}],
                 'missed': {'wss://live.invalid/ws?password=abc123': 2}}
        self.journeys.scrub_state(state)
        self.assertNotIn('abc123', json.dumps(state))
        self.assertIn('lang=en', state['frames'][0]['src'])

    def test_sends_the_recorder_missed_before_a_step_are_still_taken_off(self):
        address = 'wss://live.invalid/ws?password=abc123'
        before = {'origin': 1, 'missed': {address: 2}}
        after = {'origin': 1, 'missed': {address: 5}}
        self.journeys.scrub_state(before)
        self.assertEqual(list(self.journeys.turned_away(before, after).values()), [3])
        self.assertNotIn('abc123', json.dumps(before))


if __name__ == '__main__':
    unittest.main()
