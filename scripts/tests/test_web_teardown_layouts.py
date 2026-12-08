"""Templates by layout, trimmed request graphs and transfer-cache links, through the command: no
browser and no tools. Each test writes by hand what a capture records, then runs `analyze` on it.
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


def docs(content):
    return (f'<body><app-root><header><nav></nav></header><main><doc-page><doc-viewer>{content}'
            '</doc-viewer></doc-page></main></app-root></body>')


GUIDE = docs('<h1>Signals</h1><doc-callout><p>A note</p></doc-callout>')
REFERENCE = docs('<h1>signal()</h1><section><table></table></section>')
PRICING = ('<body><app-root><header></header><main><price-table><div class="plans"></div></price-table>'
           '</main></app-root></body>')
PLAIN = '<body><main><h1>About</h1><p>words</p></main></body>'


def entry(address, resource, text='', method='GET', at=0):
    return {'startedDateTime': f'2026-01-02T10:00:00.{at:03d}Z', 'time': 5, '_resourceType': resource,
            'request': {'method': method, 'url': address, 'headers': []},
            'response': {'status': 200, 'headers': [], 'content': {'size': len(text), 'text': text}, 'bodySize': len(text)}}


class Run(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='web-teardown 空間 ')
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.run_folder = self.home / '.local/state/web-teardown/runs/studied.invalid-2026-01-02'
        self.report = self.home / 'report'
        self.pages = []

    def page(self, path, rendered, server=None, entries=(), trace=None, log=None, site=SITE):
        address = path if '://' in path else site + path
        page = f'p{len(self.pages) + 1}'
        folder = self.run_folder / 'capture' / page
        folder.mkdir(parents=True)
        document = entry(address, 'Document', rendered if server is None else server)
        (folder / 'first.har').write_text(json.dumps({'log': {'entries': [document, *entries]}}))
        (folder / 'rendered.html').write_text(rendered)
        for name, value in (('trace-summary', trace), ('page-log', log)):
            if value is not None:
                (folder / f'{name}.json').write_text(json.dumps(value))
        self.pages.append({'page': page, 'url': address, 'final_url': address, 'problems': []})
        return address

    def command(self, *args):
        done = subprocess.run([sys.executable, str(SCRIPT), *args, '--run', self.run_folder.name], capture_output=True,
                              text=True, timeout=60, env={'HOME': str(self.home), 'PATH': os.defpath,
                                                          'LANG': 'en_US.UTF-8'})
        self.assertEqual((done.returncode, done.stderr), (0, ''), done.stdout)
        return done.stdout

    def analyze(self):
        (self.run_folder / 'run.json').write_text(json.dumps({
            'run': self.run_folder.name, 'url': SITE + '/', 'host': 'studied.invalid',
            'started': '2026-01-02T10:00:00+00:00', 'report_dir': str(self.report)}))
        (self.run_folder / 'capture/pages.json').write_text(json.dumps(self.pages))
        self.command('analyze')
        return json.loads((self.run_folder / 'evidence.json').read_text())

    def written(self):
        """Everything a reader of the run gets: the report folder and the agent's evidence."""
        files = [*self.report.rglob('*.md'), *self.report.rglob('*.yaml'), self.run_folder / 'evidence.json']
        return '\n'.join(path.read_text() for path in files)


class Layouts(Run):
    def test_kinds_of_address_that_share_a_layout_are_one_template(self):
        self.page('/guide/signals', GUIDE)
        self.page('/pricing', PRICING)
        self.page('/api/core/signal', REFERENCE)
        found = self.analyze()
        self.assertEqual(found['run']['templates'], [
            {'template': '/guide/signals (+1 kind)', 'pages': ['p1', 'p3'],
             'kinds': {'/guide/signals': ['p1'], '/api/core/signal': ['p3']}},
            {'template': '/pricing', 'pages': ['p2'], 'kinds': {'/pricing': ['p2']}}])
        table = (self.report / 'evidence.md').read_text()
        self.assertIn('| /guide/signals (+1 kind) | /guide/signals (p1); /api/core/signal (p3) | p1 p3 |', table)
        self.assertTrue((self.report / 'anatomy/p1/timeline.md').is_file())
        self.assertFalse((self.report / 'anatomy/p3').exists())
        self.assertIn("the template's pages: p1, p3", self.command('inspect', 'anatomy', '/api/core/signal'))
        merged = [item for items in found['questions'].values() for item in items
                  if item.get('template') == '/guide/signals (+1 kind)']
        self.assertTrue(merged and all(item['pages'] == 2 for item in merged))

    def test_too_little_structure_or_another_host_keeps_kinds_apart(self):
        self.page('/about', PLAIN)
        self.page('/terms', PLAIN)
        self.page('/guide/signals', GUIDE)
        self.page('/guide/signals', GUIDE, site='https://docs.studied.invalid')
        templates = self.analyze()['run']['templates']
        self.assertEqual([t['pages'] for t in templates], [['p1'], ['p2'], ['p3'], ['p4']])


if __name__ == '__main__':
    unittest.main()
