"""A token in a URL path, or behind an innocent name, is blanked at the report boundary (#291)."""
import json
import sys
import unittest

from support import ROOT
from web_teardown_run import SITE, Run, document, entry

sys.path.insert(0, str(ROOT / 'skills/web-teardown/scripts'))
from teardown import redact  # noqa: E402

JWT = 'eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTYifQ.c2lnbmF0dXJlLXZhbHVlLXg'
OPAQUE = 'Zk3nQ9xLp2VwT7sYb4HdR8mC'  # 24 characters of letters and digits, mixed case
HEX = '9f86d081884c7d659a2feaa0c55ad015'


class Redacts(unittest.TestCase):
    def test_a_jwt_in_a_path_or_a_query_value_is_blanked_keeping_the_path_readable(self):
        self.assertEqual(redact.url(f'wss://live.invalid/ws/{JWT}'), 'wss://live.invalid/ws/<token>')
        self.assertEqual(redact.url(f'https://shop.invalid/y/{JWT}?page=2'), 'https://shop.invalid/y/<token>?page=2')
        self.assertEqual(redact.url(f'https://shop.invalid/api?t={JWT}&page=2'),
                         'https://shop.invalid/api?t=<redacted>&page=2')

    def test_a_long_mixed_segment_or_value_is_blanked_whatever_its_name(self):
        self.assertEqual(redact.url(f'https://pay.invalid/embed/{OPAQUE}/card'), 'https://pay.invalid/embed/<token>/card')
        self.assertEqual(redact.url(f'https://pay.invalid/e?ref={OPAQUE}&q=signals'),
                         'https://pay.invalid/e?ref=<redacted>&q=signals')
        self.assertEqual(redact.url(f'https://pay.invalid/files/{HEX}'), 'https://pay.invalid/files/<token>')

    def test_the_names_the_issue_lists_are_blanked(self):
        for name in ('token', 'access_token', 'id_token', 'session', 'sid', 'sig', 'signature', 'key', 'api_key', 'auth',
                     'code', 'state'):
            self.assertEqual(redact.url(f'https://a.invalid/x?{name}=abc&page=2'),
                             'https://a.invalid/x?' + name + '=<redacted>&page=2', name)

    def test_ordinary_paths_and_queries_are_unchanged(self):
        for address in ('https://a.invalid/guide/signals', 'https://a.invalid/v1/users/123',
                        'https://a.invalid/blog/how-to-build-a-react-app-in-2024-step-by-step',
                        'https://a.invalid/orders/123e4567-e89b-12d3-a456-426614174000',
                        'https://a.invalid/assets/main-5f2a8c9d1e3b4a67c0d9.js',
                        'https://a.invalid/search?q=signals&page=2', 'https://a.invalid/#/docs/intro'):
            self.assertEqual(redact.url(address), address)

    def test_a_word_that_holds_eyJ_is_not_a_jwt(self):
        for address in ('https://a.invalid/img/hockeyJersey.front.jpg', 'https://a.invalid/s?q=surveyJourney.json',
                        'https://a.invalid/audio/heyJudeSong.mp3'):
            self.assertEqual(redact.url(address), address)
        self.assertEqual(redact.url(f'https://a.invalid/auth/Bearer-{JWT}'), 'https://a.invalid/auth/<token>')

    def test_a_token_inside_a_segment_after_a_semicolon_equals_or_colon_is_blanked(self):
        self.assertEqual(redact.url(f'https://a.invalid/app;jsessionid={HEX.upper()}/home'),
                         'https://a.invalid/app;jsessionid=<redacted>/home')
        self.assertEqual(redact.url(f'https://a.invalid/s/share:{OPAQUE}'), 'https://a.invalid/s/share:<token>')
        self.assertEqual(redact.url(f'https://a.invalid/s?ref=share:{OPAQUE}'), 'https://a.invalid/s?ref=share%3A<redacted>')
        self.assertEqual(redact.url('https://a.invalid/dl/report.pdf;v=2'), 'https://a.invalid/dl/report.pdf;v=2')

    def test_a_mixed_case_uuid_is_an_id_and_a_dashless_one_is_a_token(self):
        uuid = '123E4567-e89b-12D3-a456-426614174000'
        self.assertEqual(redact.url(f'https://a.invalid/orders/{uuid}'), f'https://a.invalid/orders/{uuid}')
        self.assertEqual(redact.url(f'https://a.invalid/orders/{uuid.replace("-", "")}'), 'https://a.invalid/orders/<token>')

    def test_a_long_word_with_no_digit_is_not_a_token(self):
        address = 'https://a.invalid/settings/NotificationPreferencesPage'
        self.assertEqual(redact.url(address), address)

    def test_a_token_after_a_fragment_mark_is_blanked(self):
        self.assertEqual(redact.url(f'https://a.invalid/done#{JWT}'), 'https://a.invalid/done#<token>')


class Report(unittest.TestCase):
    """The same boundary, end to end: a step's socket, frame, history and call addresses."""

    def test_no_report_file_or_evidence_keeps_a_token_in_an_address(self):
        run = Run(self)
        run.page('/', [document(f'{SITE}/', '<html><body><h1>x</h1></body></html>')])
        socket = f'wss://live.invalid/ws/{JWT}?access_token=SEKRITA'
        api = f'{SITE}/api/items?t={JWT}&page=2'
        step = run.step('open', [entry(api)], sends=[{'url': socket, 'data': '{"type":"hello"}'}],
                        frames=[{'src': f'https://pay.invalid/embed/{OPAQUE}', 'sandbox': None, 'allow': None}])
        folder = run.folder / 'capture/journeys' / step
        after = json.loads((folder / 'after.json').read_text())
        after['nav'] = [{'type': 'pushState', 'url': f'{SITE}/y/{JWT}'}]
        (folder / 'after.json').write_text(json.dumps(after))
        run.analyze()
        written = run.written()
        for secret in (JWT, JWT.split('.')[1], OPAQUE, 'SEKRITA'):
            self.assertNotIn(secret, written)
        self.assertIn('/ws/<token>', written)
        self.assertIn('/api/items?', written)
        self.assertIn('page=2', written)


if __name__ == '__main__':
    unittest.main()
