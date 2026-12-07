"""web-teardown, depth one (#238): sign-in walls, card counts, image facts, inline code search and the
tests' own socket links. Through the command, like test_web_teardown.py, whose harness this shares.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_depth_one.py' -v
"""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import functools
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest

from test_web_teardown import FIXTURES, TOOLS, Teardown

DEPTH = FIXTURES / 'depth-one'


def socket_links(under):
    """The socket links the command made that point into a folder."""
    found = []
    for base in {Path('/tmp'), Path(tempfile.gettempdir())}:
        for link in base.glob('wt-*'):
            try:
                if os.readlink(link).startswith(str(under)):
                    found.append(link)
            except OSError:
                continue
    return found


class Depth(Teardown):
    """A captured shop page, then a journey whose evals answer as scripted."""

    def captured(self, **env):
        self.env.update(STUB_HAR=str(FIXTURES / 'bare/first.har'), STUB_HTML=str(FIXTURES / 'bare/rendered.html'),
                        STUB_URL='https://shop.example/', **env)
        self.run_folder = self.start(url='https://shop.example/')
        self.do('capture')

    def do(self, *args):
        code, out, err = self.run_cmd(*args)
        self.assertEqual(code, 0, out + err)
        self.assert_no_secret(out + err)
        return out

    def scripted(self, answers):
        path = self.root / 'script.json'
        path.write_text(json.dumps(answers))
        self.env['STUB_SCRIPT'] = str(path)
        queue = Path(f'{self.log}.script.json')
        queue.unlink(missing_ok=True)

    def walked(self, *labels):
        self.do('journey', 'browse')
        for label in labels:
            self.do('step', 'begin', label)
            self.do('step', 'end')

    def analyzed(self, question):
        out = self.do('analyze')
        text = (self.run_folder / 'evidence.json').read_text()
        report = Path(self.notes(self.run_folder)['report_dir'])
        self.assert_no_secret(text + out + ''.join(p.read_text() for p in report.rglob('*') if p.is_file()))
        return json.loads(text)['questions'].get(question, [])

    def assert_no_secret(self, text):
        self.assertNotIn('SECRET-', text)


def seen(**changes):
    """The page's state as a step reads it."""
    return {'result': {'url': 'https://shop.example/', 'title': 'Shop', 'origin': 1.0, 'text': 500, 'nav': [],
                       'local': [], 'session': [], **changes}}


WALL = {'container': 'role=dialog', 'password': 1, 'email': 1, 'provider': 2, 'scroll_locked': True,
        'clicks_intercepted': True}


class SignInWallTest(Depth):
    """A dialog with a sign-in form that blocks the page is an evidence item."""

    def test_a_wall_that_appears_during_a_step_blocks_the_journey(self):
        self.captured()
        self.scripted({'state': [seen(), seen(wall=WALL), seen(wall=WALL), seen(wall=WALL)]})
        self.walked('scroll the feed', 'open a pin')
        items = self.analyzed('flows')
        first, second = [i for i in items if i['kind'] == 'wall']
        self.assertEqual((first['name'], first['value']),
                         ('j01/s01 scroll the feed', 'blocked by sign-in: a dialog with a sign-in form appeared during '
                          'the step (scroll locked, clicks intercepted)'))
        self.assertEqual(first['flags'], {'container': 'role=dialog', 'password fields': 1, 'email fields': 1,
                                          'provider buttons': 2, 'scroll locked': True, 'clicks intercepted': True})
        self.assertIn('already up when the step began', second['value'])
        journey = next(i for i in items if i['kind'] == 'journey')
        self.assertEqual(journey['flags']['blocked by sign-in'], ['j01/s01', 'j01/s02'])
        self.assertIn('blocked by sign-in', next(i for i in items if i['kind'] == 'step')['value'])

    def test_a_wall_up_after_a_load_is_filed_under_that_page(self):
        self.captured(STUB_SCRIPT=self.answers({'wall': [{'result': {**WALL, 'clicks_intercepted': False}}]}))
        wall, = [i for i in self.analyzed('flows') if i['kind'] == 'wall']
        self.assertEqual((wall['page'], wall['value']), ('p01', 'blocked by sign-in: a dialog with a sign-in form was '
                                                         'up after the load (scroll locked)'))

    def test_no_wall_no_item(self):
        self.captured()
        self.scripted({'state': [seen(), seen(wall=None)]})
        self.walked('look')
        items = self.analyzed('flows')
        self.assertNotIn('wall', [i['kind'] for i in items])
        self.assertNotIn('blocked by sign-in', json.dumps(items))

    def answers(self, queues):
        path = self.root / 'load-script.json'
        path.write_text(json.dumps(queues))
        return str(path)


def feed(cards, rows=0, secret_class=False):
    """A page's HTML holding cards with images, and plain table-like rows."""
    card = '<li class="card"><img src="/i/SECRET-CARD-{n}.jpg"><p>SECRET-CARD-TEXT</p></li>'
    row = '<div class="row"><b>a</b><i>b</i></div>'
    extra = '<section class="u-user@SECRET-MAIL.example"><h2>x</h2><p>y</p></section>' * 6 if secret_class else ''
    return {'result': f'<html><body><ul>{"".join(card.format(n=n) for n in range(cards))}</ul>'
                      f'<div>{row * rows}</div>{extra}</body></html>'}


SNAPSHOT = 'eval document.documentElement.outerHTML'


class CardCountTest(Depth):
    """Each step carries the count of every repeated structure before and after it."""

    def test_a_feed_that_grows_and_a_list_that_stays_flat(self):
        self.captured()
        self.scripted({SNAPSHOT: [feed(24, rows=20), feed(48, rows=20), feed(48, rows=20), feed(48, rows=20)]})
        self.walked('scroll', 'scroll again')
        first, second = [i for i in self.analyzed('flows') if i['kind'] == 'step']
        self.assertEqual(first['flags']['cards'], ['li.card 24 → 48', 'div.row 20 → 20'])
        self.assertIn('li.card 24 → 48', first['value'])
        self.assertEqual(second['flags']['cards'], ['li.card 48 → 48', 'div.row 20 → 20'])
        self.assertNotIn('li.card', second['value'])

    def test_a_structure_that_first_appears_counts_from_what_stood_there(self):
        self.captured()
        self.scripted({SNAPSHOT: [feed(1), feed(6, secret_class=True)]})
        self.walked('load more')
        step, = [i for i in self.analyzed('flows') if i['kind'] == 'step']
        self.assertEqual(step['flags']['cards'], ['li.card 1 → 6', 'section.<redacted> 0 → 6'])
        self.assertNotIn('SECRET', (self.run_folder / 'capture/journeys/j01/s01/after.json').read_text())

    def test_a_step_without_a_snapshot_says_nothing_of_cards(self):
        self.captured()
        self.scripted({SNAPSHOT: [{'result': None}, {'result': None}]})
        self.walked('look')
        step, = [i for i in self.analyzed('flows') if i['kind'] == 'step']
        self.assertNotIn('cards', {k for k, v in step['flags'].items() if v})


class ImageFactsTest(Depth):
    """Per page: the body's <img> attributes, each image response's content type and the LCP element."""

    def facts(self, **env):
        self.env.update(STUB_HAR=str(DEPTH / 'images.har'), STUB_HTML=str(DEPTH / 'images.html'),
                        STUB_URL='https://shop.example/', **env)
        self.run_folder = self.start(url='https://shop.example/')
        self.do('capture')
        return {i['kind']: i for i in self.analyzed('rendering') if i['kind'] in ('images', 'image-types', 'lcp-element')}

    def test_the_body_images_attributes_are_counted(self):
        images = self.facts()['images']
        self.assertEqual(images['value'], '5 <img> in the rendered body (those in noscript or template left out)')
        self.assertEqual(images['flags'], {
            'loading': ['eager 1', 'lazy 2', 'other 1', 'unset 1'], 'decoding': ['async 2', 'unset 3'],
            'fetchpriority': ['high 1', 'unset 4'], 'srcset': 2, 'srcset widths': 1, 'srcset densities': 1,
            'sizes': 1, 'width and height': 1, 'width or height only': 1, 'inline placeholder colour': 2,
            'in picture': 1})

    def test_each_image_response_is_listed_with_its_content_type(self):
        types = self.facts()['image-types']
        self.assertEqual(types['value'], '6 image responses: image/jpeg 2, image/avif 1, image/gif 1, image/webp 1, text/html 1')
        report = Path(self.notes(self.run_folder)['report_dir'])
        listed = (report / 'anatomy/p01/images.md').read_text()
        self.assertIn('| https://img.shop.example/hero.webp?token=<redacted> | image/webp | 200 | 52000 |', listed)
        self.assertIn('| https://shop.example/missing.png | text/html | 404 | 200 |', listed)
        self.assertIn('data: URL', listed)  # the inline placeholder image, named but never quoted
        self.assertNotIn('SECRETDATAURL', listed)

    def test_the_largest_contentful_paint_element_is_named(self):
        lcp = self.facts(STUB_PAGE_LOG=str(DEPTH / 'images-log.json'))['lcp-element']
        self.assertEqual(lcp['value'], 'img.hero, painted at 612 ms on the first load')
        self.assertEqual(lcp['flags'], {'address': 'https://img.shop.example/hero.webp?token=<redacted>',
                                        'loading': 'eager', 'fetchpriority': 'high', 'area': 320000})

    def test_a_page_without_images_or_a_reading_says_nothing(self):
        self.captured()
        kinds = {i['kind'] for i in self.analyzed('rendering')}
        self.assertFalse(kinds & {'images', 'image-types', 'lcp-element'})


class InlineCodeTest(Depth):
    """`inspect code <page>` reads the inline scripts, the inline <style> blocks and the server's markup."""

    def setUp(self):
        super().setUp()
        self.env.update(STUB_HAR=str(DEPTH / 'markup.har'), STUB_HTML=str(DEPTH / 'markup.html'),
                        STUB_URL='https://shop.example/')
        self.run_folder = self.start(url='https://shop.example/')
        self.do('capture')
        self.do('analyze')

    def find(self, text, expect=0, context='0'):
        code, out, err = self.run_cmd('inspect', 'code', '/', '--find', text, '--context', context)
        self.assertEqual(code, expect, out + err)
        shown = (out + err).replace(text, '')  # the asker's own words may come back
        self.assert_no_secret(shown)
        return out if not expect else err

    def lines(self, out):
        return [line for line in out.splitlines() if ' | ' in line]

    def test_an_inline_stylesheet_is_searched_with_numbered_lines(self):
        out = self.find('column-count')
        self.assertIn('found 1 time (inline scripts 0, inline <style> 1, markup 0)', out)
        self.assertIn('inline <style>: line 5', out)
        self.assertEqual(self.lines(out), ['> 5 |   .grid { column-count: 4 }'])

    def test_the_server_markup_is_searched_as_written(self):
        out = self.find('class="shiki')
        self.assertIn('server HTML markup: line 10', out)
        self.assertIn('<pre class="shiki github-dark"><code><span style="color:#369">const</span> a &amp; b', out)

    def test_each_kind_is_counted_apart(self):
        self.assertIn('found 3 times (inline scripts 1, inline <style> 1, markup 1)', self.find('grid'))

    def test_values_in_the_markup_never_come_out(self):
        for text in ('<meta', '<input', 'data-props', '<textarea', 'card ', 'nonce', '<form'):
            self.assertIn('<', self.find(text, context='3'))

    def test_addresses_in_the_markup_are_redacted_as_addresses(self):
        out = self.find('<a href')
        self.assertIn('<a href="/go?x-shop-api-key=<redacted>">go</a>', out)
        for text in ('SECRET-MARKUP-LINK', 'SECRET-MARKUP-SRCSET', 'SECRET-MARKUP-PASSWORD'):
            self.assertIn('is not in', self.find(text, expect=2))

    def test_state_data_and_masked_values_are_not_searched(self):
        for text in ('SECRET-MARKUP-STATE', 'SECRET-MARKUP-JSON', 'SECRET-MARKUP-HIDDEN', 'SECRET-MARKUP-PROPS',
                     'SECRET-MARKUP-CSRF', 'SECRET-MARKUP-ATTR', 'SECRET-MARKUP-TYPED', 'SECRET-MARKUP-NONCE'):
            self.assertIn('is not in', self.find(text, expect=2))


class QuietFiles(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@unittest.skipUnless(TOOLS, 'needs the pinned tools: web-teardown tools install, or WEB_TEARDOWN_TEST_TOOLS')
class RealBrowser(Depth):
    """The checks that run in the page, in the pinned Chrome, against the depth-one fixtures served locally."""

    def setUp(self):
        super().setUp()
        self.tools.parent.mkdir(parents=True)
        self.tools.symlink_to(TOOLS, target_is_directory=True)
        server = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(QuietFiles, directory=str(DEPTH)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f'http://127.0.0.1:{server.server_address[1]}'

    def opened(self, page):
        self.do('start', f'{self.url}/{page}')
        self.run_folder = self.state / 'runs' / (self.state / 'current').read_text().strip()
        self.addCleanup(self.run_cmd, 'end')
        self.do('capture')


class RealWallTest(RealBrowser):
    def test_only_a_dialog_that_blocks_the_page_is_a_wall(self):
        self.opened('walls.html')  # a fixed header with a sign-in form is no wall
        self.do('journey', 'walls')
        for name in ('wall', 'popover', 'news', 'modal'):
            self.do('step', 'begin', name)
            self.do('ab', 'eval', f'document.getElementById("{name}").click()')
            self.do('step', 'end')
        walls = [i for i in self.analyzed('flows') if i['kind'] == 'wall']
        self.assertEqual([(i['name'], i['flags']['container'], i['flags']['scroll locked'],
                           i['flags']['clicks intercepted']) for i in walls],
                         [('j01/s01 wall', 'role=dialog', True, True), ('j01/s04 modal', 'dialog', False, True)])


class RealPaintTest(RealBrowser):
    def test_the_pages_largest_paint_and_its_image_are_recorded(self):
        self.opened('paint.html')
        items = {i['kind']: i for i in self.analyzed('rendering')}
        self.assertRegex(items['lcp-element']['value'], r'^img#big, painted at \d+ ms on the first load$')
        self.assertEqual(items['lcp-element']['flags']['address'], f'{self.url}/big.png')
        self.assertEqual(items['lcp-element']['flags']['fetchpriority'], 'high')
        self.assertIn('image/png 1', items['image-types']['value'])


class SocketLinkTest(unittest.TestCase):
    """The harness deletes the socket links its runs made, as `end` and `wipe` do."""

    def test_a_run_left_in_progress_leaves_no_link(self):
        seen = {}

        class Unfinished(Teardown):
            def runTest(self):
                self.start()
                self.run_cmd('ab', 'open', 'https://example.com/')
                seen.update(root=self.root, made=len(socket_links(self.root)))

        result = unittest.TextTestRunner(stream=io.StringIO()).run(Unfinished())
        self.assertTrue(result.wasSuccessful(), result.failures + result.errors)
        self.assertEqual(seen['made'], 1, 'the run made its link')
        self.assertEqual(socket_links(seen['root']), [])

    def test_a_test_that_sets_up_twice_leaves_no_link_from_either_home(self):
        homes = []

        class Twice(Teardown):
            def runTest(self):
                for again in (False, True):
                    if again:
                        self.setUp()
                    self.start()
                    self.run_cmd('ab', 'open', 'https://example.com/')
                    homes.append(self.root)

        result = unittest.TextTestRunner(stream=io.StringIO()).run(Twice())
        self.assertTrue(result.wasSuccessful(), result.failures + result.errors)
        self.assertEqual([socket_links(home) for home in homes], [[], []])


if __name__ == '__main__':
    unittest.main()
