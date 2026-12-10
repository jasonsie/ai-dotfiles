"""URL secrets the token rule of #291 still missed: known prefixes, encoded values, signed-URL parts, header
values that hold URLs, hash routes (#296). Hand-written addresses; no browser."""
import sys
import unittest
from urllib.parse import quote

from support import ROOT
from web_teardown_run import SITE, Run, document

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


class LookAlikes(unittest.TestCase):
    def test_a_word_that_starts_like_a_known_format_but_has_no_vendor_length_stays(self):
        for address in (f'{H}/regions/asiapacificsustainability', f'{H}/x/akiapolaauhawaiibirdpage',
                        f'{H}/news/aizawl-municipal-corporation-election-results-2024',
                        f'{H}/people/aizawa-shota-my-hero-academia-character-profile',
                        f'{H}/r/ya29.release-notes-final', f'{H}/tv/xoxb-gossip-girl-episode-guide',
                        f'{H}/p/ghs_announcementsforeveryone2024', f'{H}/p/sk_live_demonstrationpagenow',
                        f'{H}/sales?region=AsiaPacificAndJapanSales'):
            with self.subTest(address):
                self.assertEqual(redact.url(address), address)

    def test_a_known_prefix_inside_a_word_or_a_longer_word_stays(self):
        for address in (f'{H}/blog/skyscraper_sk_live_demo', f'{H}/x/wakiakiosfodnn7example12',
                        f'{H}/x?w=wakiaIOSFODNN7EXAMPLE'):
            with self.subTest(address):
                self.assertEqual(redact.url(address), address)

    def test_words_joined_by_plus_are_not_base64(self):
        for address in (f'{H}/search/Nike+Air+Max+270+React+Black', f'{H}/maps/place/Empire+State+Building+350+5th+Ave',
                        f'{H}/image/l_text:Arial_60:Hello+World+2024+Edition+Big', f'{H}/tags/Notepad%2B%2B8Plugins2024Release'):
            with self.subTest(address):
                self.assertEqual(redact.url(address), address)

    def test_base64_needs_a_digit_and_both_cases(self):
        no_digit = 'qLxKmPvRtYnBwZcDfGhJsAbVXeUqLxKmPv+Ab='
        one_case = 'ql9xk2mp7vr4ty8nb3wz6cd1fg+hj0sa'
        for address in (f'{H}/s/{no_digit}', f'{H}/s/{one_case}'):
            self.assertEqual(redact.url(address), address)

    def test_a_percent_encoded_token_is_found_by_the_decoded_value_alone(self):
        decoded_only = quote('qL9xK2mP7vR4tY8nB3wZ6cD1fG5hJ0sA+Vb/Xe2Uq==', safe='')
        self.assertEqual(redact.url(f'{H}/v/{decoded_only}'), f'{H}/v/<token>')
        self.assertEqual(redact.url(f'{H}/v?x={decoded_only}'), f'{H}/v?x=<redacted>')
        self.assertEqual(redact.url(f'{H}/v/ref;{decoded_only}'), f'{H}/v/ref;<token>')


class CspSources(unittest.TestCase):
    def test_an_any_port_source_stays_and_a_bad_port_is_blanked(self):
        self.assertEqual(redact.header('Content-Security-Policy', "connect-src 'self' https://api.example.com:*; img-src https:"),
                         "connect-src 'self' https://api.example.com:*; img-src https:")
        self.assertEqual(redact.header('Content-Security-Policy', 'connect-src https://api.example.com:abc'),
                         'connect-src <redacted>')

    def test_a_directive_separator_and_a_comma_do_not_end_up_inside_an_address(self):
        self.assertEqual(redact.header('Content-Security-Policy', f"script-src {H}/lib.js?v=3; upgrade-insecure-requests"),
                         f"script-src {H}/lib.js?v=3; upgrade-insecure-requests")
        self.assertEqual(redact.header('Link', 'https://x.invalid/a,https://y.invalid/b'), 'https://x.invalid/a,https://y.invalid/b')

    def test_a_meta_policy_reaches_the_evidence_with_its_address_redacted(self):
        from teardown.questions import security_headers

        class Evidence:
            def __init__(self):
                self.items = []

            def add(self, question, **item):
                self.items.append(item)

        evidence = Evidence()
        html = (f'<meta http-equiv="Content-Security-Policy" content="default-src \'self\'; report-uri {H}/csp/{TOKEN}">')
        security_headers.analyze({'page': 1, 'url': f'{H}/'}, {'har': {'log': {'entries': []}}, 'rendered': html}, evidence)
        values = [item['value'] for item in evidence.items if item.get('kind') == 'meta']
        self.assertEqual(values, [f"default-src 'self'; report-uri {H}/csp/<token>"])


class HashRouteQueries(unittest.TestCase):
    def test_a_hash_route_query_is_read_as_a_query(self):
        self.assertEqual(redact.url(f'{H}/app#/reset?token=short1&tab=2'), f'{H}/app#/reset?token=<redacted>&tab=2')
        self.assertEqual(redact.url(f'{H}/#/s/{TOKEN}?ref={TOKEN}'), f'{H}/#/s/<token>?ref=<redacted>')
        self.assertEqual(redact.url(f'{H}/#/search?q=shoes'), f'{H}/#/search?q=shoes')

    def test_a_fragment_that_is_a_parameter_list_is_still_read_as_one(self):
        self.assertEqual(redact.url(f'{H}/cb#access_token=short1&next=/a?b'), f'{H}/cb#access_token=<redacted>&next=%2Fa%3Fb')


class NestedAddresses(unittest.TestCase):
    def test_a_token_in_a_path_or_url_held_by_a_value_is_blanked(self):
        cases = {
            f'{H}/#/login?redirect=%2Fs%2F{TOKEN}': f'{H}/#/login?redirect=%2Fs%2F<token>',
            f'{H}/#url=https://other.invalid/s/{TOKEN}?token=abc': f'{H}/#url=https%3A%2F%2Fother.invalid%2Fs%2F<token>%3Ftoken%3D<redacted>',
            f'{H}/x?next=https://b.invalid/s/{TOKEN}': f'{H}/x?next=https%3A%2F%2Fb.invalid%2Fs%2F<token>',
            f'{H}/x?return_to=/s/{TOKEN}&p=2': f'{H}/x?return_to=%2Fs%2F<token>&p=2',
            f'{H}/x?next=//user:pw@b.invalid/home': f'{H}/x?next=%2F%2Fb.invalid%2Fhome',
        }
        for written, shown in cases.items():
            with self.subTest(written):
                self.assertEqual(redact.url(written), shown)

    def test_an_ordinary_path_or_url_in_a_value_stays_as_written(self):
        for query in ('redirect=%2Fdashboard', 'next=%2Fproducts%2F123',
                      'url=https%3A%2F%2FCDN.example.invalid%3A443%2Fimg%2Flogo.png%3Fw%3D2'):
            with self.subTest(query):
                self.assertEqual(redact.url(f'{H}/x?{query}'), f'{H}/x?{query}')

    def test_base64_that_starts_with_a_slash_is_still_blanked_whole(self):
        self.assertEqual(redact.url(f'{H}/x?d=%2F9j%2F4AAQSkZJRgABAQAAAQABAAD%3D%3D'), f'{H}/x?d=<redacted>')


class NestingCap(unittest.TestCase):
    def test_a_long_redirect_loop_finishes_with_small_output(self):
        for depth in (400, 2000):
            with self.subTest(depth):
                address = f'{H}/x?next=' + '/login?next=' * depth + f'/s/{TOKEN}'
                shown = redact.url(address)
                self.assertLess(len(shown), 200)
                self.assertIn(redact.SECRET, shown)
                self.assertNotIn(TOKEN, shown)

    def test_three_addresses_deep_stay_readable_and_a_fourth_is_blanked(self):
        self.assertNotIn(redact.SECRET, redact.url(f'{H}/x?next=/a?next=/b?next=/c'))
        self.assertIn(redact.SECRET, redact.url(f'{H}/x?next=/a?next=/b?next=/c?next=/d'))

    def test_a_scheme_in_any_case_is_read_as_an_address(self):
        self.assertEqual(redact.url(f'{H}/x?next=HTTPS://b.invalid/s/{TOKEN}'),
                         f'{H}/x?next=https%3A%2F%2Fb.invalid%2Fs%2F<token>')


class NestingReport(unittest.TestCase):
    def test_analyze_writes_its_report_for_a_page_with_a_long_redirect_loop(self):
        run = Run(self)
        link = f'{SITE}/login?next=' + '/login?next=' * 400 + '/s/x'
        run.page('/', [document(f'{SITE}/', f'<html><body><a href="{link}">in</a></body></html>')],
                 rendered=f'<html><body><a href="{link}">in</a></body></html>')
        run.analyze()
        self.assertLess(len((run.folder / 'evidence.json').read_text()), 200_000)


class SessionIds(unittest.TestCase):
    def test_a_session_id_parameter_is_blanked_by_name_whatever_its_case(self):
        for name in ('jsessionid', 'JSESSIONID', 'PHPSESSID', 'sid', 'sessionid', 'session_id', 'ASPSESSIONIDQSBCTDRS'):
            with self.subTest(name):
                self.assertEqual(redact.url(f'{H}/x?{name}=short1&p=2'), f'{H}/x?{name}=<redacted>&p=2')

    def test_a_session_id_after_a_semicolon_in_a_path_or_route_is_blanked_by_name(self):
        for address, shown in ((f'{H}/cart;jsessionid=node01abcdefgh/view', f'{H}/cart;jsessionid=<redacted>/view'),
                               (f'{H}/a;v=1;PHPSESSID=abc?p=2', f'{H}/a;v=1;PHPSESSID=<redacted>?p=2'),
                               (f'{H}/#/cart;jsessionid=node01abcdefgh', f'{H}/#/cart;jsessionid=<redacted>')):
            with self.subTest(address):
                self.assertEqual(redact.url(address), shown)

    def test_names_that_only_hold_sid_stay(self):
        address = f'{H}/x;side=left;inside=2?sidebar=open&side=l&inside=1&outsideid=4'
        self.assertEqual(redact.url(address), address)


class MatrixRoutes(unittest.TestCase):
    def test_a_matrix_route_with_a_query_is_read_as_a_route(self):
        self.assertEqual(redact.url(f'{H}/#/s;k={TOKEN}?tab=2'), f'{H}/#/s;k=<token>?tab=2')
        self.assertEqual(redact.url(f'{H}/#!/s;k={TOKEN}'), f'{H}/#!/s;k=<token>')
        self.assertEqual(redact.url(f'{H}/#/heroes;id=15?tab=2'), f'{H}/#/heroes;id=15?tab=2')

    def test_a_matrix_parameter_is_still_blanked_by_its_name(self):
        self.assertEqual(redact.url(f'{H}/#/s;auth_token=short1;tab=2/x;sid=ab?p=1'),
                         f'{H}/#/s;auth_token=<redacted>;tab=2/x;sid=<redacted>?p=1')

    def test_a_parameter_list_that_looks_like_a_route_is_still_a_list(self):
        for fragment, shown in (('/cb&access_token=short1', '%2Fcb=&access_token=<redacted>'),
                                ('/access_token=short1', '%2Faccess_token=<redacted>'),
                                ('/a;b&access_token=short1', '%2Fa%3Bb=&access_token=<redacted>'),
                                ('v;x.api_key=short1', 'v%3Bx.api_key=<redacted>')):
            with self.subTest(fragment):
                self.assertEqual(redact.url(f'{H}/#{fragment}'), f'{H}/#{shown}')


class RawPlus(unittest.TestCase):
    def test_base64_with_a_raw_plus_in_a_query_is_blanked(self):
        value = 'qL9xK2mP7vR4tY8nB3wZ6cD1fG5hJ0sA+VbXe2UqRt5'
        self.assertEqual(redact.url(f'{H}/use?ref={value}&page=2'), f'{H}/use?ref=<redacted>&page=2')
        self.assertEqual(redact.url(f'{H}/#/use?ref={value}'), f'{H}/#/use?ref=<redacted>')

    def test_words_joined_by_plus_in_a_query_stay(self):
        for search in ('Nike+Air+Max+270+React+Black', 'Windows11+Professional+Activation', 'MacBookPro2024+Accessories',
                       'PlayStation5+DualSenseController', 'GalaxyS24Ultra+Smartphone', 'iPhone15ProMax+LeatherCase'):
            with self.subTest(search):
                self.assertEqual(redact.url(f'{H}/search?q={search}'), f'{H}/search?q={search}')

    def test_a_raw_value_stays_beside_its_own_name_across_an_empty_pair(self):
        value = 'qL9xK2mP7vR4tY8nB3wZ6cD1fG5hJ0sA+VbXe2UqRt5'
        self.assertEqual(redact.url(f'{H}/use?a=1&&b={value}'), f'{H}/use?a=1&b=<redacted>')


if __name__ == '__main__':
    unittest.main()
