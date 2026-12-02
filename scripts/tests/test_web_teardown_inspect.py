"""web-teardown's inspect commands (#177): read a kept run's analysis and served code, briefly and redacted.

Through the command, as in test_web_teardown.py. The fixture folder holds the server's HTML, the
rendered page, the scripts, a recorder log, and traffic.json, from which the test builds the HAR the
stub records. The end-to-end test needs the pinned tools and serves its own site.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_inspect.py' -v
"""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import shutil
import unittest
from urllib.parse import urljoin

from test_web_teardown import FIXTURES, SECRETS, Teardown

SHOP_FIXTURE = FIXTURES / 'inspect/shop'
SHOP = 'https://shop.example'
PLANTED = ('SECRET-INSPECT', 'jane@secret-inspect.example', 'SECRETSIGNATURE00', 'Zk9xQ2pT4vBn7LsD1aHe3WmR8uYcF6gJ')


class Inspect(Teardown):
    """A run captured from the shop fixture, analyzed and ended, then inspected."""

    def traffic(self, changes=None):
        """The HAR the fixture's traffic.json describes; `changes` edits its entries first."""
        entries = json.loads((SHOP_FIXTURE / 'traffic.json').read_text())['entries']
        if changes:
            changes(entries)
        began = datetime(2026, 12, 2, 4, 0, tzinfo=timezone.utc)
        recorded = []
        for found in entries:
            text = (SHOP_FIXTURE / found['file']).read_text() if 'file' in found else found.get('body', '')
            headers = {'content-type': found['mime'], **found.get('headers', {})}
            recorded.append({
                '_resourceType': found['type'],
                'startedDateTime': (began + timedelta(milliseconds=found['at'])).isoformat(), 'time': 10,
                'request': {'method': found.get('method', 'GET'), 'url': urljoin(SHOP + '/', found['path']),
                            'headers': [{'name': k, 'value': v} for k, v in found.get('request_headers', {}).items()]},
                'response': {'status': found.get('status', 200),
                             'headers': [{'name': k, 'value': v} for k, v in headers.items()],
                             'content': {'size': len(text.encode()), 'mimeType': found['mime'], 'text': text}}})
        har = self.root / 'shop.har'
        har.write_text(json.dumps({'log': {'entries': recorded}}))
        return har

    def kept(self, *start_args, pages=(), changes=None):
        """An ended run of the shop's pages, analyzed."""
        self.env.update(STUB_HAR=str(self.traffic(changes)), STUB_HTML=str(SHOP_FIXTURE / 'rendered.html'),
                        STUB_PAGE_LOG=str(SHOP_FIXTURE / 'page-log.json'))
        self.run_folder = self.start(*start_args, url=SHOP + '/')
        for path in ('/', *pages):
            self.env['STUB_URL'] = SHOP + path
            code, out, err = self.run_cmd('capture', SHOP + path)
            self.assertEqual(code, 0, out + err)
        for command in ('analyze', 'end'):
            code, out, err = self.run_cmd(command)
            self.assertEqual(code, 0, out + err)

    def files(self):
        """Every file the run and its report hold, with its bytes."""
        report = Path(self.notes(self.run_folder)['report_dir'])
        return {str(p): p.read_bytes() for top in (self.run_folder, report) for p in top.rglob('*') if p.is_file()}

    def inspect(self, *args, expect=0):
        """One inspect call on the kept run: its output, or its refusal. It must change nothing."""
        before = self.files()
        code, out, err = self.run_cmd('inspect', *args, '--run', self.run_folder.name)
        self.assertEqual(code, expect, out + err)
        self.assertEqual(self.files(), before, 'inspect only reads')
        for secret in (*PLANTED, *SECRETS):
            self.assertNotIn(secret, out + err)
        return out if expect == 0 else err


class WhyTest(Inspect):
    """`inspect why`: the chain of what asked for a request, back to the document."""

    def test_a_request_is_walked_back_to_the_document(self):
        self.kept()
        out = self.inspect('why', SHOP + '/api/items?token=SECRET-INSPECT-QUERY&page=2')
        hops = [line for line in out.splitlines() if line[:2] in ('1.', '2.', '3.', '4.', '5.')]
        self.assertEqual([line.split()[1] for line in hops],
                         ['/api/items?token=<redacted>&page=2', '/chunk-lazy.js', '/chunk-feature.js', '/main.js', '/'])
        self.assertIn('fetch in /chunk-lazy.js:6:10 (observed)', out)
        self.assertIn('stack: /chunk-lazy.js:6:10 <- /chunk-feature.js:2:10', out)
        self.assertIn('dynamic import in /chunk-feature.js:2 (inferred)', out)
        self.assertIn('static import in /main.js:1 (inferred)', out)
        self.assertIn('parser in /:11 (inferred): <script type=module>', out)
        self.assertIn('navigation (observed)', out)

    def test_a_file_name_or_a_path_names_the_request(self):
        self.kept()
        for name in ('chunk-lazy.js', '/chunk-lazy.js', SHOP + '/chunk-lazy.js'):
            self.assertIn('1. /chunk-lazy.js  script', self.inspect('why', name))
        self.assertIn('1. /api/items?token=<redacted>&page=2', self.inspect('why', '/api/items'))

    def test_a_redirect_and_a_preflight_are_walked_through(self):
        self.kept()
        out = self.inspect('why', 'logo.png')
        self.assertIn('redirect in /old-logo.png (observed)', out)
        self.assertIn('2. /old-logo.png', out)
        self.assertIn('parser in /:9 (inferred)', out)
        prices = self.inspect('why', 'https://api.shop.example/v1/prices')
        self.assertIn('1. https://api.shop.example/v1/prices  fetch', prices)
        self.assertIn('address in code in /main.js:3 (inferred)', prices)

    def test_an_unknown_request_and_a_name_that_fits_several_are_refused(self):
        def more(entries):
            entries.append({'at': 500, 'path': '/vendor/chunk-lazy.js', 'type': 'Script', 'mime': 'text/javascript'})

        self.kept(changes=more)
        self.assertIn('no request for https://shop.example/nope.js', self.inspect('why', SHOP + '/nope.js', expect=2))
        refused = self.inspect('why', 'chunk-lazy.js', expect=2)
        self.assertIn('fits 2 addresses', refused)
        self.assertIn(SHOP + '/vendor/chunk-lazy.js', refused)
        self.assertIn('no page p09', self.inspect('why', 'main.js', '--page', 'p09', expect=2))
        refused = self.inspect('why', SHOP + '/gone?token=SECRET-INSPECT-ARGUMENT', expect=2)
        self.assertIn('/gone?token=<redacted>', refused)

    def test_addresses_that_differ_only_in_their_query_show_the_first_and_stay_short(self):
        def beacons(entries):
            for n in (1, 2):
                entries.append({'at': 500 + n, 'path': f'https://stats.test/collect?n={n}&dump=' + 'x' * 900,
                                'type': 'Ping', 'method': 'POST', 'mime': 'text/plain'})

        self.kept(changes=beacons)
        out = self.inspect('why', 'https://stats.test/collect')
        self.assertIn('1. POST https://stats.test/collect?…', out)
        self.assertIn('2 addresses differ only in their query', out)
        self.assertLess(max(map(len, out.splitlines())), 250)

    def test_a_run_that_was_not_analyzed_or_does_not_exist_is_refused(self):
        self.kept()
        shutil.rmtree(self.run_folder / 'anatomy')
        self.assertIn(f'web-teardown analyze --run {self.run_folder.name}', self.inspect('why', 'main.js', expect=2))
        code, _, err = self.run_cmd('inspect', 'why', 'main.js', '--run', 'nothing-here')
        self.assertEqual(code, 2)
        self.assertIn('no run named nothing-here', err)
        code, _, err = self.run_cmd('inspect', 'why', 'main.js')
        self.assertEqual(code, 2)
        self.assertIn('no run in progress', err)


if __name__ == '__main__':
    unittest.main()
