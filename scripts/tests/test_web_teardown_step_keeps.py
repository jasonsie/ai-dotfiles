"""What `step end` keeps of a step's traffic, with the browser's answers written by hand."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from support import ROOT

sys.path.insert(0, str(ROOT / 'skills/web-teardown/scripts'))
from teardown import browser, journeys, runs  # noqa: E402

SOCKET = 'wss://shop.invalid/live'


class Browser:
    """The answers `step begin` and `step end` ask the browser for."""

    def __init__(self):
        self.asked, self.sends = [], [{'url': SOCKET, 'data': 'before the step'}]
        self.missed = {SOCKET: 4}  # sends the recorder's full log turned away
        self.frames, self.address, self.nav = [], 'https://shop.invalid/', []

    def __call__(self, run, args, timeout=90, stdin=None):
        self.asked.append(args)
        answer = {}
        if args[:2] == ['--json', 'eval']:
            answer = {'result': {'url': self.address, 'origin': 1, 'sends': list(self.sends), 'missed': dict(self.missed),
                                 'frames': [dict(frame) for frame in self.frames], 'nav': [dict(n) for n in self.nav]}}
        elif args[1:] == ['cookies']:
            answer = {'cookies': []}
        elif args[:3] == ['network', 'har', 'stop']:
            sent = {'method': 'PUT', 'url': 'https://shop.invalid/api/me',
                    'postData': {'text': '{"password": "hunter2"}'}}
            Path(args[3]).write_text(json.dumps({'log': {'entries': [{'request': sent, 'response': {}}]}}))
        return subprocess.CompletedProcess(args, 0, json.dumps({'data': answer}), '')


class StepKeeps(unittest.TestCase):
    def test_a_step_records_its_traffic_and_socket_sends(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, HOME=home):
            run = Path(home).resolve() / '.local/state/web-teardown/runs/fixture'
            run.mkdir(parents=True)
            (run.parent.parent / 'current').write_text('fixture\n')
            runs.save_notes(run, {'run': 'fixture', 'url': 'https://shop.invalid/'})
            fake = Browser()
            with mock.patch.object(browser, 'run', fake), redirect_stdout(io.StringIO()):
                journeys.journey('save')
                journeys.begin('type', 'agent')
                self.assertIn(['network', 'har', 'start'], fake.asked)
                fake.sends.append({'url': f'{SOCKET}?password=hunter2', 'data': '{"password": "hunter2", "op": "x"}'})
                fake.missed[SOCKET] = 7
                journeys.end()
            step = run / 'capture/journeys/j01/s01'
            sends = json.loads((step / 'sends.json').read_text())
            self.assertEqual(len(sends), 1)
            self.assertIn('op', sends[0]['data'])
            self.assertNotIn('hunter2', (step / 'sends.json').read_text() + (step / 'step.har').read_text())
            self.assertEqual(json.loads((step / 'step.json').read_text())['sends_missed'], {SOCKET: 3})
            self.assertNotIn('sends', json.loads((step / 'after.json').read_text()))

    def test_the_state_files_keep_no_password_in_a_frame_or_socket_address(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, HOME=home):
            run = Path(home).resolve() / '.local/state/web-teardown/runs/fixture'
            run.mkdir(parents=True)
            (run.parent.parent / 'current').write_text('fixture\n')
            runs.save_notes(run, {'run': 'fixture', 'url': 'https://shop.invalid/'})
            fake = Browser()
            fake.missed = {f'{SOCKET}?password=hunter2': 4}
            fake.frames = [{'src': 'https://pay.invalid/e?password=hunter2', 'sandbox': None}]
            with mock.patch.object(browser, 'run', fake), redirect_stdout(io.StringIO()):
                journeys.journey('save')
                journeys.begin('type', 'agent')
                fake.missed[f'{SOCKET}?password=hunter2'] = 7
                journeys.end()
            step = run / 'capture/journeys/j01/s01'
            for name in ('before.json', 'after.json'):
                self.assertNotIn('hunter2', (step / name).read_text(), name)
            self.assertEqual(json.loads((step / 'step.json').read_text())['sends_missed'],
                             {f'{SOCKET}?password=<redacted>': 3})

    def test_the_state_files_keep_no_password_in_the_page_address_or_history(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, HOME=home):
            run = Path(home).resolve() / '.local/state/web-teardown/runs/fixture'
            run.mkdir(parents=True)
            (run.parent.parent / 'current').write_text('fixture\n')
            runs.save_notes(run, {'run': 'fixture', 'url': 'https://shop.invalid/'})
            fake = Browser()
            fake.address = 'https://shop.invalid/login?password=hunter2'
            fake.nav = [{'type': 'push', 'url': '/next?password=hunter2'}]
            with mock.patch.object(browser, 'run', fake), redirect_stdout(io.StringIO()):
                journeys.journey('save')
                journeys.begin('type', 'agent')
                journeys.end()
            step = run / 'capture/journeys/j01/s01'
            for name in ('before.json', 'after.json'):
                self.assertNotIn('hunter2', (step / name).read_text(), name)
            self.assertIn('/login', json.loads((step / 'before.json').read_text())['url'])


if __name__ == '__main__':
    unittest.main()
