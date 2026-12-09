"""A hand-written web-teardown run in a throwaway home, for tests that drive the command.

No browser and no pinned tools: the files a capture would keep are written here, and `analyze` and
`inspect` read them.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from support import ROOT

SCRIPT = ROOT / 'skills/web-teardown/scripts/web_teardown.py'
SITE = 'https://shop.invalid'
RUN = 'shop.invalid-2026-01-02'


def entry(url, kind='Fetch', method='GET', status=200, text='', mime='application/json', sent=None, at=0):
    request = {'method': method, 'url': url, 'headers': []}
    if sent is not None:
        request['postData'] = {'mimeType': 'application/json', 'text': sent}
    return {'startedDateTime': f'2026-01-02T10:00:{at:02d}.000Z', '_resourceType': kind, 'time': 5,
            'request': request,
            'response': {'status': status, 'headers': [{'name': 'content-type', 'value': mime}], 'bodySize': len(text),
                         'content': {'mimeType': mime, 'size': len(text), 'text': text}}}


def document(url, html, at=0):
    return entry(url, 'Document', text=html, mime='text/html', at=at)


def script(url, code, at=1):
    return entry(url, 'Script', text=code, mime='text/javascript', at=at)


def har(entries):
    return {'log': {'entries': entries}}


class Run:
    def __init__(self, test, **notes):
        temp = tempfile.TemporaryDirectory(prefix='web-teardown 空間 ')
        test.addCleanup(temp.cleanup)
        self.test = test
        self.home = Path(temp.name).resolve()
        self.state = self.home / '.local/state/web-teardown'
        self.folder = self.state / 'runs' / RUN
        self.report = self.home / 'report'
        self.pages, self.journeys, self.notes = [], {}, notes
        (self.folder / 'capture').mkdir(parents=True)
        (self.state / 'current').write_text(RUN + '\n')
        self.save()

    def write(self, name, data):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else json.dumps(data))

    def save(self):
        self.write('run.json', {
            **self.notes, 'run': RUN, 'url': f'{SITE}/', 'host': 'shop.invalid', 'started': '2026-01-02T10:00:00',
            'report_dir': str(self.report), 'pages': [p['url'] for p in self.pages],
            'journeys': [{'id': j, 'name': 'fixture', 'steps': n} for j, n in self.journeys.items()]})
        self.write('capture/pages.json', self.pages)

    def page(self, path, entries, rendered='<html><body></body></html>'):
        """A captured page: its first load's entries and its rendered HTML."""
        number = f'p{len(self.pages) + 1:02d}'
        url = SITE + path
        self.pages.append({'page': number, 'url': url, 'final_url': url, 'files': ['first.har'], 'problems': []})
        self.write(f'capture/{number}/first.har', har(entries))
        self.write(f'capture/{number}/rendered.html', rendered)
        self.save()
        return number

    def step(self, label, entries, path='/', calls=(), sends=(), frames=(), journey='j01'):
        """A journey step as `step end` keeps it."""
        number = self.journeys[journey] = self.journeys.get(journey, 0) + 1
        step = f'{journey}/s{number:02d}'
        folder = f'capture/journeys/{step}'
        state = {'url': SITE + path, 'title': 'Shop', 'origin': 1, 'text': 0, 'nav': [], 'local': [], 'session': [],
                 'cookies': []}
        self.write(f'{folder}/step.json', {'journey': journey, 'name': 'fixture', 'step': step, 'label': label,
                                           'by': 'agent'})
        self.write(f'{folder}/before.json', state)
        self.write(f'{folder}/after.json', {**state, 'frames': list(frames)})
        self.write(f'{folder}/requests.json', [
            {'url': e['request']['url'], 'method': e['request']['method'], 'resourceType': e['_resourceType'],
             'status': e['response']['status'], 'mimeType': e['response']['content']['mimeType']} for e in entries])
        self.write(f'{folder}/step.har', har(entries))
        self.write(f'{folder}/calls.json', list(calls))
        self.write(f'{folder}/sends.json', list(sends))
        self.save()
        return step

    def command(self, *args, code=0):
        done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, timeout=60,
                              env={'HOME': str(self.home), 'PATH': os.defpath, 'LANG': 'en_US.UTF-8'})
        self.test.assertNotIn('Traceback', done.stderr)
        self.test.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def analyze(self):
        self.command('analyze')
        return json.loads((self.folder / 'evidence.json').read_text())['questions']

    def written(self):
        """Everything a reader of the run gets: the report folder and the evidence."""
        found = [p.read_text() for p in self.report.rglob('*') if p.is_file()]
        return ''.join(found + [(self.folder / 'evidence.json').read_text()])

    def product(self):
        return json.loads((self.folder / 'design/product.json').read_text())
