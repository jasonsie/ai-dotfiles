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


class DeferredInAStepChunk(unittest.TestCase):
    def test_inspect_code_lists_the_blocks_of_a_chunk_a_step_loaded(self):
        teardown = Run(self)
        teardown.page('/', [
            document(f'{SITE}/', '<html><head><script type="module" src="/main.js"></script></head></html>'),
            script(f'{SITE}/main.js', 'function Zt(){return"NgDefer"}function a(){}'
                   'function Qe(i){Zt(i,"NgDefer")}export{Qe as d};open=()=>import("./route.js")')])
        teardown.step('open the account', [
            script(f'{SITE}/route.js', 'import{d as q}from"./main.js";\n'
                   'function View(rf){if(rf&1){q(1,0,()=>[import("./chunk-orders.js")]);ɵɵdeferOnIdle();}}', at=9),
            script(f'{SITE}/chunk-orders.js', 'export const Orders = "orders-marker"', at=10)])
        teardown.analyze()
        shown = teardown.command('inspect', 'code', 'route.js', '--find', 'View')
        self.assertIn('deferred blocks in this file', shown)
        self.assertIn('line 2: Angular @defer block; on idle; loads https://shop.invalid/chunk-orders.js', shown)
        shown = teardown.command('inspect', 'code', 'chunk-orders.js', '--find', 'orders-marker')
        self.assertIn('loaded by a deferred block: route.js line 2 (on idle)', shown)

    def test_a_step_chunks_extra_blocks_do_not_point_to_scripts_md(self):
        teardown = Run(self)
        teardown.page('/', [document(f'{SITE}/', '<html></html>')])
        blocks = ''.join(f'function V{n}(rf){{ɵɵdefer({n},0);}}\n' for n in range(14))
        teardown.step('open', [script(f'{SITE}/many.js', blocks, at=9)])
        teardown.analyze()
        shown = teardown.command('inspect', 'code', 'many.js', '--find', 'V0(')
        self.assertIn('2 more, not shown (a step’s scripts have no scripts.md)', shown)
        self.assertNotIn('scripts.md in the report folder', shown)


if __name__ == '__main__':
    unittest.main()
