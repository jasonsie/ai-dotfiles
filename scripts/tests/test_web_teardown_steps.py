"""`web-teardown analyze` over hand-written journey steps: no browser, no tools, no network.

Each test writes into a throwaway home what a step's snapshots would hold, then runs the command.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from support import ROOT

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

    def test_a_step_without_snapshots_has_no_counts(self):
        self.step(1, 'click', {'html': feed(8)})
        [step] = self.evidence('flows', 'step')
        self.assertIsNone(step['flags'].get('cards'))


if __name__ == '__main__':
    unittest.main()
