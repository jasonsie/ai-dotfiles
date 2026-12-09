"""`inspect code`, `timeline` and `why` on a chunk a journey step loaded first."""
import unittest

from web_teardown_run import SITE, Run, document, script


class StepChunk(unittest.TestCase):
    def setUp(self):
        self.teardown = Run(self)
        self.teardown.page('/', [
            document(f'{SITE}/', '<html><head><script src="/main.js"></script></head><body></body></html>'),
            script(f'{SITE}/main.js', 'open=()=>import("./cart-panel.js")')])
        self.step = self.teardown.step('open the cart', [
            script(f'{SITE}/cart-panel.js', 'export const cartPanel = () => "lazy-marker"', at=9)])
        self.teardown.analyze()

    def test_code_reads_a_chunk_first_loaded_during_a_step(self):
        shown = self.teardown.command('inspect', 'code', 'cart-panel.js', '--find', 'lazy-marker')
        self.assertIn(f'journey step {self.step}', shown)
        self.assertIn('cartPanel', shown)

    def test_timeline_of_a_step(self):
        shown = self.teardown.command('inspect', 'timeline', self.step)
        self.assertIn('open the cart', shown)
        self.assertIn('cart-panel.js <- dynamic import in /main.js', shown)

    def test_why_walks_from_a_step_chunk_back_to_the_document(self):
        shown = self.teardown.command('inspect', 'why', 'cart-panel.js')
        self.assertIn(f'journey step {self.step}', shown)
        self.assertIn('2. /main.js', shown)
        self.assertIn('navigation', shown)

    def test_why_names_the_page_the_step_began_on(self):
        teardown = Run(self)
        for number in (1, 2):
            teardown.page(f'/item/{number}', [document(f'{SITE}/item/{number}', '<html><body></body></html>')])
        teardown.step('buy', [script(f'{SITE}/buy.js', 'buy()', at=9)], path='/item/2')
        teardown.analyze()
        self.assertIn('taken on p02', teardown.command('inspect', 'why', 'buy.js'))

    def test_an_unknown_step_is_refused(self):
        shown = self.teardown.command('inspect', 'timeline', 'j09/s01', code=2)
        self.assertIn(self.step, shown)


if __name__ == '__main__':
    unittest.main()
