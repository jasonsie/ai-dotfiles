"""web-teardown's load timeline (#174): what each template's first page asked for, and what triggered it.

Through the command, as test_web_teardown does: hand-made recordings, a trace and a recorder log stand in for
the browser. The end-to-end test needs the pinned tools and serves its own site.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_timeline.py' -v
"""
import json
from pathlib import Path
import unittest

from test_web_teardown import FIXTURES, Teardown

FIXTURE = FIXTURES / 'timeline'
SHOP = 'https://shop.example'


class TraceCaptureTest(Teardown):
    """`capture`: one trace on each template's first page, kept only as a summary."""

    def setUp(self):
        super().setUp()
        self.env.update(STUB_HAR=str(FIXTURE / 'first.har'), STUB_HTML=str(FIXTURE / 'rendered.html'),
                        STUB_TRACE=str(FIXTURE / 'trace.json'), STUB_URL=SHOP + '/')

    def test_the_first_load_is_traced_and_summarized(self):
        run = self.start(url=SHOP + '/')
        code, out, err = self.run_cmd('capture')
        self.assertEqual(code, 0, out + err)
        steps = [' '.join(call[1]) for call in self.calls('agent-browser')]
        began = steps.index('trace start')
        stopped = next(i for i, step in enumerate(steps) if step.startswith('trace stop'))
        self.assertLess(steps.index('network har start'), began)
        self.assertLess(began, steps.index(f'open {SHOP}/'))
        self.assertLess(steps.index(f'open {SHOP}/'), stopped)
        summary = json.loads((run / 'capture/p01/trace-summary.json').read_text())
        requests = {r['url']: r for r in summary['requests']}
        main = requests[SHOP + '/main.js']
        self.assertEqual(main['initiator'], {'type': 'parser', 'fetch_type': 'script', 'url': SHOP + '/',
                                             'line': 6, 'column': 11}, 'lines and columns count from 1')
        self.assertEqual((main['priority'], main['render_blocking'], main['transfer']), ('High', 'non_blocking', 1100))
        self.assertEqual(summary['evaluations'], [{'url': SHOP + '/main.js', 'ms': 57.0}])
        self.assertEqual(summary['long_tasks'], [{'start_ms': 189.0, 'ms': 62.0}],
                         'only the page\'s main thread, only past 50 ms')
        self.assertEqual(summary['paint'], {'first_contentful_paint': 145.0, 'largest_contentful_paint': 200.0,
                                            'dom_content_loaded': 255.0, 'load': 345.0})

    def test_the_raw_trace_never_stays_on_disk(self):
        run = self.start(url=SHOP + '/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        kept = [p for p in self.state.rglob('*') if p.is_file() and 'traceEvents' in p.read_text(errors='replace')]
        self.assertEqual(kept, [])
        self.assertTrue((run / 'capture/p01/trace-summary.json').is_file())

    def test_a_trace_that_cannot_be_read_is_deleted_and_noted(self):
        broken = self.root / 'broken.json'
        broken.write_text('{"traceEvents": [ SECRET-TIMELINE-BODY')
        self.env['STUB_TRACE'] = str(broken)
        run = self.start(url=SHOP + '/')
        code, out, err = self.run_cmd('capture')
        self.assertEqual(code, 0, out + err)
        self.assertIn('trace', out)
        self.assertNotIn('SECRET', out + err)
        self.assertEqual([p for p in self.state.rglob('*') if p.is_file() and 'traceEvents' in p.read_text(errors='replace')], [])
        self.assertFalse((run / 'capture/p01/trace-summary.json').exists())

    def test_only_a_templates_first_page_is_traced(self):
        pages = [SHOP + path for path in ('/', '/product/1', '/product/2', '/about')]
        run = self.start(*[word for page in pages for word in ('--page', page)], url=SHOP + '/')
        self.assertEqual(self.run_cmd('capture')[0], 0)
        traced = sorted(p.parent.name for p in run.glob('capture/*/trace-summary.json'))
        self.assertEqual(traced, ['p01', 'p02', 'p04'])


if __name__ == '__main__':
    unittest.main()
