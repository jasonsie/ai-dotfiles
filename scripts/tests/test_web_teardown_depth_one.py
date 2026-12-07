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


if __name__ == '__main__':
    unittest.main()
