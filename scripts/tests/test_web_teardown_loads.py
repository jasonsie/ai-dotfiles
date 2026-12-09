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
PRIVATE = ('/Users/fixture-person', 'person@fixture.invalid', 'FAKE-PASSWORD', 'FAKE-TOKEN')
TOOL_SAID = (f'Error: spawn {PRIVATE[0]}/.local/share/tools/chrome ENOENT for {PRIVATE[1]} password={PRIVATE[2]} '
             f'at {SITE}/?token={PRIVATE[3]}')


def entry(url, kind='Document', mime='text/html', text='<p>hello</p>'):
    return {'startedDateTime': '2026-01-02T00:00:00.000Z', 'time': 5, '_resourceType': kind,
            'request': {'method': 'GET', 'url': url, 'headers': []},
            'response': {'status': 200, 'headers': [{'name': 'cache-control', 'value': 'max-age=60'}],
                         'content': {'mimeType': mime, 'text': text, 'size': len(text)}, 'bodySize': len(text)}}


def har(url):
    return {'log': {'entries': [entry(url), entry(ASSET, 'Script', 'text/javascript', 'let a')]}}


class Browser:
    """Answers the capture's agent-browser calls; `trace` names what the trace does: ok, no-start, slow-start,
    no-stop, slow-stop, garbled or empty. A failing call says TOOL_SAID."""

    def __init__(self, trace='ok'):
        self.trace, self.url = trace, 'about:blank'

    def __call__(self, run, args, timeout=90, stdin=None):
        code, out, err = 0, '', ''
        if args[0] == 'open':
            self.url = args[1]
        elif args[:2] == ['trace', 'start']:
            if self.trace in ('no-start', 'slow-start'):
                code, err = (1 if self.trace == 'no-start' else 124), TOOL_SAID
        elif args[:2] == ['trace', 'stop']:
            sent = {'name': 'ResourceSendRequest', 'ts': 1000, 'pid': 1, 'tid': 1,
                    'args': {'data': {'url': self.url, 'resourceType': 'Document', 'requestId': 'r'}}}
            if self.trace in ('no-stop', 'slow-stop'):
                code, err = (1 if self.trace == 'no-stop' else 124), TOOL_SAID
            elif self.trace == 'garbled':
                Path(args[2]).write_text('{"traceEvents": [')
            else:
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


TRACED = {'document': f'{SITE}/', 'requests': [
    {'url': f'{SITE}/', 'method': 'GET', 'start_ms': 0, 'preload': False, 'initiator': None}],
    'evaluations': [], 'long_tasks': [], 'paint': {}}
NOTHING = {'document': None, 'requests': [], 'evaluations': [], 'long_tasks': [], 'paint': {}}


class Traces(Case):
    def test_every_page_is_traced_not_only_its_templates_first(self):
        self.notes(pages=[f'{SITE}/item/1', f'{SITE}/item/2'])
        self.capturing(lambda: capture.capture([]))
        for page in self.pages():
            self.assertIn('trace-summary.json', page['files'])
            self.assertNotIn('untraced', page)

    def test_the_capture_keeps_why_a_page_has_no_trace(self):
        for trace, key, reason in (
                ('no-start', 'no-start', 'the tool could not start the trace'),
                ('slow-start', 'timed-out', 'the trace timed out'),
                ('no-stop', 'no-stop', 'the tool could not stop the trace'),
                ('slow-stop', 'timed-out', 'the trace timed out'),
                ('garbled', 'unreadable', 'the trace file was unreadable'),
                ('empty', 'no-document', "the trace holds no request for the page's document")):
            with self.subTest(trace=trace):
                self.capturing(lambda: capture.capture([]), trace)
                [page] = self.pages()
                self.assertEqual(page['untraced'], key)
                self.assertIn(f'{reason}, so triggers are only inferred', page['problems'])
                self.assertEqual(page.get('untraced_said'), TOOL_SAID if trace.startswith(('no-', 'slow-')) else None)

    def test_what_the_tool_said_about_a_failed_trace_stays_in_the_private_folder(self):
        for trace in ('no-start', 'no-stop'):
            with self.subTest(trace=trace):
                self.capturing(lambda: capture.capture([]), trace)
                questions = self.analyze()
                [missing] = [item for item in questions['rendering'] if item['kind'] == 'trace']
                self.assertIn('not traced: the tool could not st', missing['value'])
                shown = '\n'.join([(self.run_folder / 'evidence.json').read_text(),
                                   (self.report / 'evidence.md').read_text(),
                                   (self.report / 'anatomy/p01/timeline.md').read_text()])
                for private in PRIVATE:
                    self.assertNotIn(private, shown)
                    self.assertIn(private, self.pages()[0]['untraced_said'])

    def test_a_failed_trace_leaves_no_earlier_summary_behind(self):
        self.capturing(lambda: capture.capture([]))
        self.capturing(lambda: capture.capture([]), 'no-start')
        self.assertNotIn('trace-summary.json', self.pages()[0]['files'])

    def test_a_page_with_no_trace_says_so_in_its_evidence_with_the_reason(self):
        self.page(1, '/', trace_summary=TRACED)
        self.page(2, '/about', record={'untraced': 'no-stop', 'untraced_said': TOOL_SAID})
        questions = self.analyze()
        [missing] = [item for item in questions['rendering'] if item['kind'] == 'trace']
        self.assertEqual((missing['page'], missing['flags']), ('p02', {'traced': False}))
        self.assertEqual(missing['value'], 'not traced: the tool could not stop the trace; its triggers are inferred, '
                         'not measured')
        timelines = {item['page']: item['flags'] for item in questions['rendering'] if item['kind'] == 'timeline'}
        self.assertNotIn('untraced', timelines['p01'])
        self.assertEqual(timelines['p02']['untraced'], 'the tool could not stop the trace')
        markdown = (self.report / 'anatomy/p02/timeline.md').read_text()
        self.assertIn('Not traced (the tool could not stop the trace)', markdown)

    def test_a_reason_outside_the_list_is_never_quoted(self):
        self.page(1, '/', record={'untraced': f'the trace did not stop: {TOOL_SAID}'})
        [missing] = self.items('rendering', 'trace')
        self.assertIn('not traced: the capture kept a reason this version does not know;', missing['value'])
        shown = (self.run_folder / 'evidence.json').read_text() + (self.report / 'anatomy/p01/timeline.md').read_text()
        for private in PRIVATE:
            self.assertNotIn(private, shown)

    def test_an_older_capture_without_a_reason_still_says_why_it_can(self):
        self.page(1, '/')
        self.page(2, '/about', trace_summary=NOTHING)
        found = {item['page']: item['value'] for item in self.items('rendering', 'trace')}
        self.assertIn('kept no trace of this load and no reason (an older capture', found['p01'])
        self.assertIn("no request for the page's document", found['p02'])

    def test_an_unreadable_trace_summary_is_not_blamed_on_an_older_capture(self):
        self.page(1, '/', trace_summary=TRACED)
        (self.run_folder / 'capture/p01/trace-summary.json').write_text('{"document":')
        [missing] = self.items('rendering', 'trace')
        self.assertEqual(missing['value'], "not traced: the page's trace summary was unreadable; its triggers are "
                         'inferred, not measured')


def traced(fcp=300, tasks=()):
    return {**TRACED, 'paint': {} if fcp is None else {'first_contentful_paint': fcp},
            'long_tasks': [{'start_ms': start, 'ms': ms} for start, ms in tasks]}


def log(measures=(), removed=0, last=None, marks=()):
    entries = [{'type': kind, 'name': name, 'end': end}
               for kind, found in (('measure', measures), ('mark', marks)) for name, end in found]
    return {'calls': [], 'hydration': {'marks': entries, 'removed': removed, 'last': last}}


class Readiness(Case):
    def one(self, kind):
        [item] = self.items('rendering', kind)
        return item

    def test_hydration_ends_at_the_pages_last_own_signal(self):
        self.page(1, trace_summary=traced(), page_log=log(
            measures=[('Next.js-before-hydration', 200), ('Next.js-hydration', 900), ('hydrate-start', 2000),
                      ('query-dehydrate', 3000)], removed=18, last=850))
        item = self.one('hydration-end')
        self.assertEqual(item['flags'], {'measured': True, 'end_ms': 900})
        self.assertEqual(item['value'], "900 ms: the page's own Next.js-hydration ends at 900 ms; "
                         'the last of 18 ngh annotations removed left the DOM at 850 ms')

    def test_a_mark_is_a_point_and_not_a_measured_end(self):
        self.page(1, trace_summary=traced(), page_log=log(marks=[('hydration', 120)]))
        found = {item['kind']: item for item in self.analyze()['rendering']}
        self.assertEqual(found['hydration-end']['flags'], {'measured': False})
        self.assertEqual(found['hydration-end']['value'], "not measured: the page's own hydration marked at 120 ms, "
                         'a point and not a measured end')
        self.assertNotIn('looks_ready_ms', found['input-delay']['flags'])
        self.assertNotIn('hydration ends', found['input-delay']['value'])

    def test_a_measure_ends_hydration_and_a_later_mark_does_not_move_it(self):
        self.page(1, page_log=log(measures=[('hydration', 700)], marks=[('hydrated', 950)]))
        item = self.one('hydration-end')
        self.assertEqual(item['flags'], {'measured': True, 'end_ms': 700})
        self.assertEqual(item['value'], "700 ms: the page's own hydration ends at 700 ms; "
                         "the page's own hydrated marked at 950 ms")

    def test_an_older_record_without_an_entry_type_reads_as_a_mark(self):
        self.page(1, page_log={'calls': [], 'hydration': {'marks': [{'name': 'hydration', 'end': 120}],
                                                         'removed': 0, 'last': None}})
        item = self.one('hydration-end')
        self.assertEqual(item['flags'], {'measured': False})
        self.assertIn('hydration marked at 120 ms', item['value'])

    def test_an_early_input_waits_out_the_long_tasks_around_it(self):
        self.page(1, trace_summary=traced(tasks=[(100, 60), (250, 200), (600, 300)]),
                  page_log=log(removed=2, last=880))
        item = self.one('input-delay')
        self.assertEqual(item['flags'], {'measured': True, 'fcp_ms': 300, 'wait_ms': 150, 'long_tasks': 2,
                                         'busy_ms': 450, 'longest_wait_ms': 300, 'last_task_end_ms': 900,
                                         'looks_ready_ms': 580})
        self.assertIn('an input at first contentful paint (300 ms) waits 150 ms', item['value'])
        self.assertIn('hydration ends at 880 ms, 580 ms after that paint', item['value'])

    def test_a_page_with_no_signal_and_no_long_task_claims_no_hydration(self):
        self.page(1, trace_summary=traced(), page_log=log())
        questions = self.analyze()
        found = {item['kind']: item for item in questions['rendering']}
        self.assertEqual(found['hydration-end']['flags'], {'measured': False})
        self.assertIn('not seen', found['hydration-end']['value'])
        self.assertIn('no long task from first contentful paint (300 ms) on', found['input-delay']['value'])
        self.assertNotIn('looks_ready_ms', found['input-delay']['flags'])

    def test_what_was_not_recorded_is_not_measured_and_says_why(self):
        self.page(1, record={'untraced': 'no-start'})
        self.page(2, '/about', page_log={'calls': []}, trace_summary=traced(fcp=None))
        questions = self.analyze()['rendering']
        for page, hydration, delay in (('p01', 'the page recorder kept no log', 'no load trace (the tool could not start the trace)'),
                                       ('p02', 'recorded no hydration signals', 'no first contentful paint')):
            found = {item['kind']: item for item in questions if item['page'] == page}
            self.assertIn(hydration, found['hydration-end']['value'])
            self.assertIn(delay, found['input-delay']['value'])
            self.assertEqual(found['input-delay']['flags'], {'measured': False})

    def test_a_malformed_recorded_value_is_skipped_not_fatal(self):
        self.page(1, trace_summary=traced(), page_log={'calls': [], 'hydration': {
            'marks': [{'type': 'measure', 'name': 'hydration'}, 'hydration', {'type': 'measure', 'name': 'hydrated', 'end': 400}],
            'removed': 3, 'last': 'soon'}})
        self.page(2, '/about', trace_summary={**TRACED, 'paint': None}, page_log={'calls': [], 'hydration': []})
        found = {(item['page'], item['kind']): item for item in self.analyze()['rendering']}
        self.assertEqual(found['p01', 'hydration-end']['flags'], {'measured': True, 'end_ms': 400})
        self.assertIn('recorded no hydration signals', found['p02', 'hydration-end']['value'])
        self.assertIn('no first contentful paint', found['p02', 'input-delay']['value'])

    def test_an_item_names_only_a_file_the_page_kept(self):
        self.page(1)
        self.page(2, '/about', page_log=log(), trace_summary=traced())
        found = {(item['page'], item['kind']): item['source']['file'] for item in self.analyze()['rendering']
                 if item['kind'] in ('hydration-end', 'input-delay')}
        self.assertEqual(found, {('p01', 'hydration-end'): 'pages.json', ('p01', 'input-delay'): 'pages.json',
                                 ('p02', 'hydration-end'): 'page-log.json',
                                 ('p02', 'input-delay'): 'trace-summary.json'})

    def test_a_mark_name_carrying_a_secret_is_not_quoted(self):
        self.page(1, page_log=log(measures=[('hydrate https://fixture.invalid/?token=FAKE-TOKEN', 40)],
                                  marks=[('hydrated person@fixture.invalid', 50)]))
        shown = json.dumps(self.analyze())
        for private in ('FAKE-TOKEN', 'person@fixture.invalid'):
            self.assertNotIn(private, shown)


if __name__ == '__main__':
    unittest.main()
