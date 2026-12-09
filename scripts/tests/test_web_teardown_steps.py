"""`web-teardown analyze` over hand-written journey steps: no browser, no tools, no network.

Each test writes into a throwaway home what a step's snapshots would hold, then runs the command.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from support import ROOT

sys.path.insert(0, str(ROOT / 'skills/web-teardown/scripts'))
from teardown import page_probes  # noqa: E402

SCRIPT = ROOT / 'skills/web-teardown/scripts/web_teardown.py'
SITE = 'https://studied.invalid'


class Run(unittest.TestCase):
    """A throwaway home holding one run with one captured page."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='web-teardown 空間 ')
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        state = self.home / '.local/state/web-teardown'
        self.run_folder = state / 'runs/studied.invalid-2026-01-02'
        self.report = self.home / 'report'
        self.write('run.json', {'run': self.run_folder.name, 'url': f'{SITE}/', 'host': 'studied.invalid',
                                'pages': [f'{SITE}/'], 'started': '2026-01-02T10:00:00', 'report_dir': str(self.report)})
        self.write('capture/pages.json', [{'page': 'p01', 'url': f'{SITE}/', 'final_url': f'{SITE}/', 'files': [],
                                           'problems': []}])
        (state / 'current').write_text(self.run_folder.name + '\n')

    def write(self, name, content):
        path = self.run_folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content if isinstance(content, str) else json.dumps(content))

    def har(self, *entries):
        self.write('capture/p01/first.har', {'log': {'entries': list(entries)}})

    def step(self, number, label, before=None, after=None):
        """One walked step; `before` and `after` map a file kind ('html', 'wall.json') to its content."""
        folder = f'capture/journeys/j01/s{number:02d}'
        self.write(f'{folder}/step.json', {'journey': 'j01', 'name': 'browse', 'step': f'j01/s{number:02d}',
                                           'label': label, 'by': 'agent'})
        self.write(f'{folder}/requests.json', [])
        for side, files in (('before', before or {}), ('after', after or {})):
            self.write(f'{folder}/{side}.json', {'url': f'{SITE}/'})
            for kind, content in files.items():
                self.write(f'{folder}/{side}{"." if kind == "html" else "-"}{kind}', content)

    def command(self, *args):
        done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, timeout=60,
                              env={'HOME': str(self.home), 'PATH': os.defpath, 'LANG': 'en_US.UTF-8'})
        self.assertNotIn('Traceback', done.stderr)
        return done.returncode, done.stdout, done.stderr

    def evidence(self, question, kind=None):
        status, _, err = self.command('analyze')
        self.assertEqual(status, 0, err)
        found = json.loads((self.run_folder / 'evidence.json').read_text())['questions'].get(question, [])
        return [item for item in found if kind in (None, item['kind'])]


def feed(cards, plain=0):
    card = '<div class="card"><a href="/item"><img src="a.jpg"><h3>FIXTURE-CARD-TEXT</h3></a></div>'
    rows = '<li><p><b>x</b></p></li>' * plain
    return f'<html><body><main><div id="grid">{card * cards}</div><ul>{rows}</ul></main></body></html>'


def utility_page(cards):
    """A page styled by utility classes: the feed's cards share their first class with most of the page."""
    card = '<div class="relative group"><a href="/item"><img src="a.jpg"><h3>title</h3></a></div>'
    badge = '<div class="relative inline-flex"><span>new</span></div>'
    tab = '<div class="relative px-2"><a href="/tab">tab</a></div>'
    return (f'<html><body><header class="flex">{tab * 4}</header><aside class="flex">{badge * 300}</aside>'
            f'<main><div class="grid">{card * cards}</div></main></body></html>')


class CardCounts(Run):
    def test_each_step_counts_every_repeated_structure_before_and_after(self):
        self.step(1, 'scroll down', {'html': feed(24)}, {'html': feed(48, plain=5)})
        self.step(2, 'scroll again', {'html': feed(48, plain=5)}, {'html': feed(48, plain=5)})
        first, second = self.evidence('flows', 'step')
        self.assertEqual(first['flags']['cards'], ['div.card 24 → 48', 'li 0 → 5'])
        self.assertEqual(second['flags']['cards'], ['div.card 48 → 48', 'li 5 → 5'])
        self.assertNotIn('FIXTURE-CARD-TEXT', json.dumps([first, second]))

    def test_a_structure_below_the_repeat_threshold_on_one_side_is_still_counted(self):
        self.step(1, 'load more', {'html': feed(2)}, {'html': feed(8)})
        [step] = self.evidence('flows', 'step')
        self.assertEqual(step['flags']['cards'], ['div.card 2 → 8'])

    def test_a_structure_is_counted_among_its_siblings_not_by_its_first_class_across_the_page(self):
        self.step(1, 'scroll down', {'html': utility_page(24)}, {'html': utility_page(48)})
        self.step(2, 'scroll a virtualized feed', {'html': utility_page(48)}, {'html': utility_page(48)})
        first, second = self.evidence('flows', 'step')
        self.assertEqual(first['flags']['cards'], ['div.relative 24 → 48'])
        self.assertEqual(second['flags']['cards'], ['div.relative 48 → 48'])

    def test_a_step_without_snapshots_has_no_counts(self):
        self.step(1, 'click', {'html': feed(8)})
        [step] = self.evidence('flows', 'step')
        self.assertIsNone(step['flags'].get('cards'))


def wall(**changes):
    """What the page probe answers for one open dialog."""
    dialog = {'kind': 'dialog', 'password': 1, 'identifier': 1, 'providers': 2, 'signs_in': True,
              'covers': 0.4, 'blocked_points': 5, 'points': 5, **changes}
    return {'wall.json': {'scroll_locked': True, 'dialogs': [dialog]}}


class SignInWall(Run):
    def walls(self):
        return self.evidence('flows', 'sign-in-wall')

    def test_a_wall_that_appears_during_a_step_is_an_item_and_marks_the_step(self):
        self.step(1, 'scroll', {'wall.json': {'scroll_locked': False, 'dialogs': []}}, wall())
        [found] = self.walls()
        self.assertEqual(found['name'], 'j01/s01 scroll')
        self.assertEqual(found['value'], 'blocked by sign-in: a dialog with a sign-in form; scroll locked, '
                                         'clicks intercepted')
        self.assertEqual(found['flags'], {'password field': True, 'provider buttons': 2, 'scroll locked': True,
                                          'clicks intercepted': True})
        [step] = self.evidence('flows', 'step')
        self.assertEqual(step['flags']['blocked'], 'blocked by sign-in')

    def test_a_wall_already_there_when_the_step_began_is_not_the_steps_doing(self):
        self.step(1, 'scroll', wall(), wall())
        self.assertEqual(self.walls(), [])
        [step] = self.evidence('flows', 'step')
        self.assertEqual(step['flags']['blocked'], 'blocked by sign-in since before the step')

    def test_a_wall_after_a_load_is_an_item_of_its_page(self):
        self.write('capture/p01/wall.json', wall(password=0, identifier=0)['wall.json'])
        [found] = self.walls()
        self.assertEqual((found['page'], found['name']), ('p01', 'after the load'))
        self.assertEqual(found['source'], {'load': 'first', 'file': 'wall.json'})

    def test_what_does_not_ask_to_sign_in_or_does_not_block_is_no_wall(self):
        for what, changes, locked in (
                ('a newsletter box that says "Sign up for our newsletter" over an email field',
                 {'password': 0, 'providers': 0, 'identifier': 1, 'signs_in': False, 'signs_up': True}, True),
                ('a sign-in popover the page works around', {'blocked_points': 0}, False),
                ('a small sign-up box beside a locked app shell', {'blocked_points': 0, 'covers': 0.05}, True),
                ('a dialog without a form', {'password': 0, 'identifier': 0, 'providers': 0}, True)):
            with self.subTest(what):
                answer = wall(**changes)['wall.json']
                answer['scroll_locked'] = locked
                self.write('capture/p01/wall.json', answer)
                self.assertEqual(self.walls(), [])

    def test_an_email_field_beside_sign_in_words_is_a_wall(self):
        self.write('capture/p01/wall.json', wall(password=0, providers=0, signs_up=True)['wall.json'])
        [found] = self.walls()
        self.assertEqual(found['flags']['password field'], False)

    def test_the_probe_reads_sign_up_words_apart_from_sign_in_words(self):
        signs_in = re.compile(page_probes.SIGN_IN_WORDS, re.I)
        for text in ('Sign up for our newsletter', 'Signup and save 10%', 'Subscribe', 'Design in the open'):
            self.assertIsNone(signs_in.search(text), text)
        for text in ('Log in to continue', 'Already a member? Sign in', 'LOGIN', 'Signin'):
            self.assertIsNotNone(signs_in.search(text), text)
        self.assertIsNotNone(re.search(page_probes.SIGN_UP_WORDS, 'Sign up for our newsletter', re.I))
        self.assertIn(f'signs_in: /{page_probes.SIGN_IN_WORDS}/i', page_probes.WALL)
        self.assertNotIn('asks_sign_in', page_probes.WALL)


if __name__ == '__main__':
    unittest.main()
