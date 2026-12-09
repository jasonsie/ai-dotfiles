"""URL secrets the token rule of #291 still missed: known prefixes, encoded values, signed-URL parts, header
values that hold URLs, hash routes (#296). Hand-written addresses; no browser."""
import sys
import unittest
from urllib.parse import quote

from support import ROOT

sys.path.insert(0, str(ROOT / 'skills/web-teardown/scripts'))
from teardown import redact  # noqa: E402

H = 'https://a.invalid'
KNOWN = {
    'AWS access key id': 'AKIAIOSFODNN7EXAMPLE',
    'AWS temporary key id': 'ASIAIOSFODNN7EXAMPLE',
    'a lowercase AWS key id': 'akiaiosfodnn7example',
    'Google OAuth access token': 'ya29.a0AfH6SMBxFixtureOnlyTokenValue',
    'GitHub token': 'ghp_' + 'a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8',
    'GitHub OAuth token': 'gho_' + 'a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8',
    'Slack token': 'xox' + 'b-123456789012-1234567890123-fixtureonlyvalue',  # split so a push scan does not read it as one
    'Stripe live key': 'sk_live_' + 'fixtureonlyvalue12345678',
    'Stripe restricted live key': 'rk_live_' + 'fixtureonlyvalue12345678',
    'Google API key': 'AIza' + 'SyFixtureOnlyValue0123456789abcdefgh',
}


class KnownPrefixes(unittest.TestCase):
    def test_a_known_credential_format_is_blanked_in_a_path_and_a_query_value_whatever_its_case(self):
        for name, token in KNOWN.items():
            with self.subTest(name):
                self.assertEqual(redact.url(f'{H}/v1/keys/{token}/use'), f'{H}/v1/keys/<token>/use')
                self.assertEqual(redact.url(f'{H}/use?ref={token}&page=2'), f'{H}/use?ref=<redacted>&page=2')

    def test_words_that_only_start_alike_stay_readable(self):
        for address in (f'{H}/blog/akin-to-sk-live-streams', f'{H}/wiki/Akia_Kurosawa', f'{H}/docs/ghp_guide',
                        f'{H}/tags/xoxo-and-more', f'{H}/p/ya29-pictures'):
            self.assertEqual(redact.url(address), address)


BASE64 = 'qL9xK2mP7vR4tY8nB3wZ6cD1fG5hJ0sA+Vb/Xe2Uq=='


class Encoded(unittest.TestCase):
    def test_a_percent_encoded_base64_value_is_blanked_in_a_path_and_a_query(self):
        encoded = quote(BASE64, safe='')
        self.assertEqual(redact.url(f'{H}/v1/s/{encoded}/use'), f'{H}/v1/s/<token>/use')
        self.assertEqual(redact.url(f'{H}/use?ref={encoded}&page=2'), f'{H}/use?ref=<redacted>&page=2')
        self.assertEqual(redact.url(f'{H}/use?ref={BASE64.replace("+", "%2B")}'), f'{H}/use?ref=<redacted>')

    def test_a_percent_encoded_token_is_checked_as_it_decodes(self):
        encoded = quote('Zk3nQ9xLp2VwT7sYb4HdR8mC', safe='').replace('Z', '%5A')
        self.assertEqual(redact.url(f'{H}/e/{encoded}'), f'{H}/e/<token>')

    def test_a_path_that_holds_slashes_and_digits_is_not_base64(self):
        for address in (f'{H}/go?next=%2FProducts%2FItem123%2FReviews%2FLatest', f'{H}/go?next=/Products/Item123/Reviews/Latest'):
            self.assertEqual(redact.url(address), f'{H}/go?next=%2FProducts%2FItem123%2FReviews%2FLatest')  # re-encoded, kept


class SignedUrls(unittest.TestCase):
    def test_the_key_id_of_a_signed_url_is_blanked_by_name_and_the_rest_stays(self):
        signed = (f'{H}/bucket/file.png?X-Amz-Algorithm=AWS4-HMAC-SHA256'
                  '&X-Amz-Credential=ZZZZFIXTUREKEY01%2F20260101%2Fus-east-1%2Fs3%2Faws4_request'
                  '&X-Amz-Date=20260101T000000Z&X-Amz-Expires=300&X-Amz-SignedHeaders=host&X-Amz-Signature=abc')
        self.assertEqual(redact.url(signed), f'{H}/bucket/file.png?X-Amz-Algorithm=AWS4-HMAC-SHA256'
                                             '&X-Amz-Credential=<redacted>&X-Amz-Date=20260101T000000Z&X-Amz-Expires=300'
                                             '&X-Amz-SignedHeaders=host&X-Amz-Signature=<redacted>')
        self.assertEqual(redact.url(f'{H}/o?X-Goog-Credential=svc%40p.iam%2F20260101%2Fauto%2Fstorage%2Fgoog4_request'),
                         f'{H}/o?X-Goog-Credential=<redacted>')

    def test_a_security_token_of_a_signed_url_is_blanked(self):
        self.assertEqual(redact.url(f'{H}/o?X-Amz-Security-Token=short&page=2'), f'{H}/o?X-Amz-Security-Token=<redacted>&page=2')


TOKEN = 'Zk3nQ9xLp2VwT7sYb4HdR8mC'


class HeaderValues(unittest.TestCase):
    def test_an_address_in_a_header_value_goes_through_the_address_rule(self):
        cases = {
            'Content-Security-Policy': (f"default-src 'self'; report-uri {H}/csp?token={TOKEN}&v=2",
                                        f"default-src 'self'; report-uri {H}/csp?token=<redacted>&v=2"),
            'Report-To': (f'{{"group":"g","endpoints":[{{"url":"{H}/r/{TOKEN}"}}]}}',
                          f'{{"group":"g","endpoints":[{{"url":"{H}/r/<token>"}}]}}'),
            'Link': (f'<{H}/next?page=2&sid={TOKEN}>; rel="next"', f'<{H}/next?page=2&sid=<redacted>>; rel="next"'),
            'Refresh': (f'0; url={H}/cb?code={TOKEN}', f'0; url={H}/cb?code=<redacted>'),
            'Location': (f'{H}/done#/s/{TOKEN}', f'{H}/done#/s/<token>'),
            'Content-Location': (f'/v1/items/{TOKEN}?v=2', '/v1/items/<token>?v=2'),
        }
        for name, (written, shown) in cases.items():
            with self.subTest(name):
                self.assertEqual(redact.header(name, written), shown)

    def test_a_plain_header_value_is_untouched(self):
        for name, value in (('Cache-Control', 'public, max-age=60'), ('Link', f'<{H}/css/site.css>; rel=preload'),
                            ('Location', '/login')):
            self.assertEqual(redact.header(name, value), value)


class Routes(unittest.TestCase):
    def test_a_token_in_a_hash_route_is_blanked_and_the_route_stays_readable(self):
        self.assertEqual(redact.url(f'{H}/#/s/{TOKEN}'), f'{H}/#/s/<token>')
        self.assertEqual(redact.url(f'{H}/app#/docs/intro'), f'{H}/app#/docs/intro')

    def test_a_token_after_a_colon_in_a_fragment_is_blanked(self):
        self.assertEqual(redact.url(f'{H}/cb#k:{TOKEN}'), f'{H}/cb#k:<token>')

    def test_a_token_after_a_semicolon_in_a_segment_is_blanked(self):
        self.assertEqual(redact.url(f'{H}/x;{TOKEN}/y'), f'{H}/x;<token>/y')

    def test_a_hashed_asset_name_stays_readable(self):
        for address in (f'https://fonts.gstatic.invalid/s/inter/v13/{TOKEN}.woff2',
                        f'{H}/assets/{TOKEN}.js', f'{H}/static/css/main.{TOKEN}.chunk.css'):
            self.assertEqual(redact.url(address), address)


if __name__ == '__main__':
    unittest.main()
