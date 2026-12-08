"""What a run records of each page's loads, and the evidence `analyze` makes of it: no browser, no tools.

Runs are hand-written in a throwaway home. The capture's own browser calls are answered by a stand-in.
"""
import contextlib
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

SCRIPTS = ROOT / 'skills/web-teardown/scripts'
sys.path.insert(0, str(SCRIPTS))
from teardown import browser, capture, crawl  # noqa: E402

SITE = 'https://fixture.invalid'
RUN = 'fixture.invalid-2026-01-02'
ASSET = f'{SITE}/app.js'


def entry(url, kind='Document', mime='text/html', text='<p>hello</p>'):
    return {'startedDateTime': '2026-01-02T00:00:00.000Z', 'time': 5, '_resourceType': kind,
            'request': {'method': 'GET', 'url': url, 'headers': []},
            'response': {'status': 200, 'headers': [{'name': 'cache-control', 'value': 'max-age=60'}],
                         'content': {'mimeType': mime, 'text': text, 'size': len(text)}, 'bodySize': len(text)}}


def har(url):
    return {'log': {'entries': [entry(url), entry(ASSET, 'Script', 'text/javascript', 'let a')]}}


class Browser:
    """Answers the capture's agent-browser calls; `trace` names what the trace does: ok, no-start or empty."""

    def __init__(self, trace='ok'):
        self.trace, self.url = trace, 'about:blank'

    def __call__(self, run, args, timeout=90, stdin=None):
        code, out, err = 0, '', ''
        if args[0] == 'open':
            self.url = args[1]
        elif args[:2] == ['trace', 'start'] and self.trace == 'no-start':
            code, err = 1, f'cannot trace in {run}/browser for {SITE}/?token=FAKE-TOKEN'
        elif args[:2] == ['trace', 'stop']:
            sent = {'name': 'ResourceSendRequest', 'ts': 1000, 'pid': 1, 'tid': 1,
                    'args': {'data': {'url': self.url, 'resourceType': 'Document', 'requestId': 'r'}}}
            Path(args[2]).write_text(json.dumps({'traceEvents': [] if self.trace == 'empty' else [sent]}))
        elif args[:3] == ['network', 'har', 'stop']:
            Path(args[3]).write_text(json.dumps(har(self.url)))
        elif args == ['get', 'url']:
            out = self.url + '\n'
        elif args[:2] == ['--json', 'eval']:
            result = None
            if args[2] == capture.CACHE_STATE:
                result = {'resources': [{'name': ASSET, 'type': 'script', 'transfer': 0, 'delivery': 'cache'}],
                          'workers': [], 'caches': []}
            elif 'outerHTML' in args[2]:
                result = '<a href="/about">About</a>'
            out = json.dumps({'data': {'result': result}})
        else:
            code = 1
        return subprocess.CompletedProcess(args, code, out, err)


class Case(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='web-teardown 空間 ')
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.state = self.home / '.local/state/web-teardown'
        self.run_folder = self.state / 'runs' / RUN
        (self.run_folder / 'capture').mkdir(parents=True)
        (self.run_folder / 'browser/profile').mkdir(parents=True)
        (self.state / 'current').write_text(RUN + '\n')
        self.report = self.home / 'report'
        self.notes(pages=[f'{SITE}/'])

    def notes(self, pages, **more):
        (self.run_folder / 'run.json').write_text(json.dumps({
            'run': RUN, 'url': f'{SITE}/', 'host': 'fixture.invalid', 'pages': pages,
            'report_dir': str(self.report), 'started': '2026-01-02T00:00:00', **more}))

    def page(self, number, path='/', record=None, **recorded):
        """One captured page, hand-written; each keyword is a file it kept, named with _ for -."""
        name = f'p{number:02d}'
        folder = self.run_folder / 'capture' / name
        folder.mkdir()
        files = {'first.har': har(SITE + path),
                 **{key.replace('_', '-') + '.json': value for key, value in recorded.items()}}
        for file, value in files.items():
            (folder / file).write_text(json.dumps(value))
        index = self.run_folder / 'capture/pages.json'
        pages = json.loads(index.read_text()) if index.is_file() else []
        pages.append({'page': name, 'url': SITE + path, 'final_url': SITE + path, 'files': sorted(files),
                      'problems': [], **(record or {})})
        index.write_text(json.dumps(pages))

    def capturing(self, call, trace='ok'):
        with mock.patch.dict(os.environ, {'HOME': str(self.home)}), \
                mock.patch.object(browser, 'run', Browser(trace)), contextlib.redirect_stdout(io.StringIO()):
            return call()

    def pages(self):
        return json.loads((self.run_folder / 'capture/pages.json').read_text())

    def analyze(self):
        done = subprocess.run([sys.executable, str(SCRIPTS / 'web_teardown.py'), 'analyze'], capture_output=True,
                              text=True, timeout=60,
                              env={'HOME': str(self.home), 'PATH': os.defpath, 'LANG': 'en_US.UTF-8'})
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads((self.run_folder / 'evidence.json').read_text())['questions']

    def items(self, question, kind, name=None):
        return [item for item in self.analyze().get(question, [])
                if item['kind'] == kind and name in (None, item['name'])]


class SecondLoad(Case):
    def test_a_crawled_page_records_its_second_load_too(self):
        self.notes(pages=[f'{SITE}/'], extra_checks=True)
        self.capturing(lambda: capture.capture([]))
        self.capturing(lambda: crawl.crawl(1, False))
        self.assertEqual([page['loads'] for page in self.pages()], [['first', 'second']] * 2)
        found = self.items('caching', 'second-load', 'all')
        self.assertEqual([(item['page'], item['value']) for item in found],
                         [('p01', '1 from cache'), ('p02', '1 from cache')])


if __name__ == '__main__':
    unittest.main()
