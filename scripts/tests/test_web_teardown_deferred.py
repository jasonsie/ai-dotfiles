"""A `@defer` block's trigger and the chunk it loads, in scripts.md and `inspect code`."""
import unittest

from web_teardown_run import SITE, Run, document, script

MAIN = ('const Cart_Defer_0_DepsFn=()=>[import("./chunk-cart.js").then(m=>m.Cart)];\n'
        'function Cart_Template(rf,ctx){if(rf&1){ɵɵdefer(1,0,Cart_Defer_0_DepsFn);ɵɵdeferOnIdle();}'
        'if(rf&2){ɵɵdeferWhen(ctx.cartOpen()&&!ctx.busy);}}\n'
        'function Promo_Template(rf,ctx){if(rf&1){ɵɵdefer(4,3,function(){return[import("./chunk-promo.js")]});}'
        'if(rf&2){ɵɵdeferWhen(ctx.code==="Fixture-Value-9x7");}}\n')


class Deferred(unittest.TestCase):
    def setUp(self):
        self.teardown = Run(self)
        self.page = self.teardown.page('/', [
            document(f'{SITE}/', '<html><head><script src="/main.js"></script></head><body></body></html>'),
            script(f'{SITE}/main.js', MAIN),
            script(f'{SITE}/chunk-cart.js', 'export const Cart = "cart-marker"', at=3)])
        self.teardown.analyze()

    def test_scripts_md_shows_the_condition_and_the_chunk(self):
        written = (self.teardown.report / f'anatomy/{self.page}/scripts.md').read_text()
        row = next(line for line in written.splitlines() if 'chunk-cart.js' in line and '@defer' in line)
        self.assertIn('on idle', row)
        self.assertIn('when ctx.cartOpen()&&!ctx.busy', row)
        promo = next(line for line in written.splitlines() if 'chunk-promo.js' in line and '@defer' in line)
        self.assertIn('when (a condition holding a value, not shown)', promo)

    def test_inspect_code_lists_the_blocks_of_the_file(self):
        shown = self.teardown.command('inspect', 'code', 'main.js', '--find', 'Cart_Template')
        self.assertIn('deferred blocks in this file', shown)
        self.assertIn('line 2: Angular @defer block; on idle, when ctx.cartOpen()&&!ctx.busy; loads https://shop.invalid/chunk-cart.js', shown)

    def test_inspect_code_says_what_loads_a_deferred_chunk(self):
        shown = self.teardown.command('inspect', 'code', 'chunk-cart.js', '--find', 'cart-marker')
        self.assertIn('loaded by a deferred block: main.js line 2 (on idle, when ctx.cartOpen()&&!ctx.busy)', shown)

    def test_no_value_of_the_code_leaks(self):
        shown = self.teardown.command('inspect', 'code', 'main.js', '--find', 'Promo_Template')
        self.assertIn('when (a condition holding a value, not shown)', shown)
        self.assertNotIn('Fixture-Value-9x7', self.teardown.written())


if __name__ == '__main__':
    unittest.main()
