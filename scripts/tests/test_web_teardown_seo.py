"""web-teardown, the SEO answer (ticket #157): tests through the command, as the harness in
test_web_teardown.py runs it.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_seo.py' -v
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import unittest

from test_web_teardown import FIXTURES, TOOLS, Teardown

SEO = FIXTURES / 'seo'
SEO_SECRETS = ('SECRET-SEO-TOKEN', 'SECRET-SEO-SIG', 'SECRET-SEO-ROBOTS', 'SECRET-SEO-SITEMAP', 'SECRET-SKU-SEO')


class SeoTest(Teardown):
    """The SEO answer: each page's tags in both views, and the public discovery files."""

    def captured(self, name='shop', url='https://shop.example/mugs', *start_args, pages=(), files='discovery'):
        self.env.update(STUB_HAR=str(SEO / f'{name}.har'), STUB_HTML=str(SEO / f'{name}.html'), STUB_URL=url,
                        STUB_FETCH=str(SEO / f'{files}.json'))
        run = self.start(*start_args, url=url)
        for page in pages:
            self.assertEqual(self.run_cmd('capture', page)[0], 0)
        self.assertEqual(self.run_cmd('capture')[0], 0)
        return run

    def fetched(self, address):
        return sum(1 for call in self.calls('agent-browser')
                   if 'eval' in call[1] and f'fetch({json.dumps(address)}' in call[1][-1])

    def analyzed(self, run):
        code, out, err = self.run_cmd('analyze')
        self.assertEqual(code, 0, out + err)
        evidence = (run / 'evidence.json').read_text()
        markdown = (Path(self.notes(run)['report_dir']) / 'evidence.md').read_text()
        return json.loads(evidence)['questions'].get('seo', []), evidence + markdown + out

    def test_robots_and_sitemap_are_fetched_once_per_run_and_kept_privately(self):
        run = self.captured(pages=['https://shop.example/mugs/2'])
        self.assertEqual(self.run_cmd('capture')[0], 0)
        for address in ('https://shop.example/robots.txt', 'https://shop.example/sitemap.xml'):
            self.assertEqual(self.fetched(address), 1, address)
        kept = run / 'capture/discovery'
        self.assertIn('Disallow: /private/', (kept / 'robots.txt').read_text())
        self.assertIn('<urlset', (kept / 'sitemap.xml').read_text())
        self.assertEqual(oct(kept.stat().st_mode & 0o777), '0o700')

    def tag(self, items, name, page='p01'):
        found = [i for i in items if i['kind'] == 'tag' and i['name'] == name and i['page'] == page]
        self.assertEqual(len(found), 1, f'{name}: {found}')
        return found[0]

    def test_each_pages_tags_are_read_from_the_rendered_and_the_javascript_off_view(self):
        items, everything = self.analyzed(self.captured())
        title = self.tag(items, 'title')
        self.assertEqual(title['value'], 'Fixture Shop | Mugs (3 items)')
        self.assertEqual(title['flags'], {'length': 29, 'js_off': 'different', 'js_off_value': 'Fixture Shop | Mugs'})
        description = self.tag(items, 'description')
        self.assertEqual(description['value'], 'Handmade ceramic mugs, shipped in two days.')
        self.assertEqual(description['flags']['js_off'], 'same')
        robots = self.tag(items, 'robots')
        self.assertEqual((robots['value'], robots['flags']['js_off']), ('index, follow', 'same'))
        header = next(i for i in items if i['kind'] == 'header')
        self.assertEqual((header['name'], header['value']), ('x-robots-tag', 'noarchive'))
        h1 = self.tag(items, 'h1')
        self.assertEqual(h1['value'], 'Mugs; Sale')
        self.assertEqual(h1['flags'], {'count': 2, 'js_off': 'different', 'only_rendered': ['Sale']})

    def test_social_cards_structured_data_and_alternates_show_what_only_the_rendered_page_holds(self):
        items, everything = self.analyzed(self.captured())
        graph = self.tag(items, 'open-graph')
        self.assertEqual(graph['value'], 'og:image, og:title, og:type, og:url')
        self.assertEqual(graph['flags'], {'js_off': 'different', 'only_rendered': ['og:image'],
                                          'image': 'https://cdn.shop.example/mug.png?sig=<redacted>'})
        card = self.tag(items, 'twitter-card')
        self.assertEqual(card['value'], 'summary_large_image')
        self.assertEqual(card['flags'], {'properties': ['twitter:card'], 'js_off': 'different', 'js_off_value': 'summary'})
        data = self.tag(items, 'structured-data')
        self.assertEqual(data['value'], 'BreadcrumbList, Offer, Product')
        self.assertEqual(data['flags'], {'blocks': 1, 'js_off': 'missing'})
        self.assertEqual(self.tag(items, 'hreflang')['value'], 'en, de')
        self.assertNotIn('SECRET-SKU-SEO', everything, 'structured data shows its types, never its values')

    def test_what_the_server_sends_is_set_against_the_rendered_text(self):
        items, _ = self.analyzed(self.captured())
        content = next(i for i in items if i['kind'] == 'content')
        self.assertEqual(content['flags'], {'server_chars': 339, 'rendered_chars': 545, 'ratio': 0.62})
        self.assertIn('339 of 545', content['value'])

    def test_an_empty_shell_leaves_a_crawler_without_javascript_with_nothing(self):
        items, _ = self.analyzed(self.captured('shell', 'https://app.example/private/home'))
        title = self.tag(items, 'title')
        self.assertEqual((title['value'], title['flags']['js_off']), ('App | Dashboard', 'different'))
        self.assertEqual(self.tag(items, 'robots')['flags']['js_off'], 'missing')
        self.assertFalse(self.tag(items, 'description')['present'])
        content = next(i for i in items if i['kind'] == 'content')
        self.assertEqual(content['flags']['ratio'], 0.0)

    def discovery(self, items, name):
        found = [i for i in items if i['kind'] == 'discovery' and i['name'] == name]
        self.assertEqual(len(found), 1, f'{name}: {found}')
        return found[0]

    def test_robots_txt_becomes_rules_agents_and_sitemap_lines(self):
        items, everything = self.analyzed(self.captured())
        robots = self.discovery(items, 'robots.txt')
        self.assertEqual(robots['page'], '')
        self.assertEqual(robots['value'], '2 user-agent groups; 4 Disallow and 1 Allow rules')
        self.assertEqual(robots['flags'], {
            'status': 200, 'type': 'text/plain', 'bytes': 204, 'agents': ['*', 'GPTBot'], 'blocked_agents': ['GPTBot'],
            'crawl_delay': True,
            'sitemaps': ['https://shop.example/sitemap.xml'], 'examples': ['/private/', '/cart?token=<redacted>', '/*.json$']})
        self.assertNotIn('SECRET-SEO-ROBOTS', everything)

    def test_sitemap_xml_becomes_its_size_its_kinds_of_address_and_examples(self):
        items, everything = self.analyzed(self.captured())
        sitemap = self.discovery(items, 'sitemap.xml')
        self.assertEqual(sitemap['value'], 'urlset: 6 addresses')
        self.assertEqual(sitemap['flags'], {
            'status': 200, 'type': 'application/xml', 'bytes': 555, 'format': 'urlset', 'addresses': 6, 'lastmod': 5,
            'kinds': ['/mugs/*', '/about?session=*'],
            'examples': ['https://shop.example/mugs/1', 'https://shop.example/about?session=<redacted>']})
        self.assertNotIn('SECRET-SEO-SITEMAP', everything)

    def test_a_sitemap_index_is_followed_to_the_first_party_sitemaps_it_names(self):
        run = self.captured(files='discovery-index')
        items, everything = self.analyzed(run)
        index = self.discovery(items, 'sitemap_index.xml')
        self.assertEqual(index['value'], 'sitemapindex: 3 sitemaps')
        self.assertEqual(self.discovery(items, 'sitemaps/products.xml')['value'], 'urlset: 2 addresses')
        self.assertEqual(self.discovery(items, 'sitemaps/pages.xml')['value'], 'urlset: 1 addresses')
        self.assertEqual(self.fetched('https://cdn.shop.example/sitemaps/other.xml'), 0, 'another origin is not asked')
        self.assertNotIn('SECRET-SEO-CHILD', everything)

    def test_a_file_the_site_does_not_serve_is_an_absence(self):
        items, _ = self.analyzed(self.captured('shell', 'https://app.example/private/home'))
        sitemap = self.discovery(items, 'sitemap.xml')
        self.assertFalse(sitemap['present'])
        self.assertEqual(sitemap['flags'], {'status': 404, 'type': 'text/html', 'bytes': 9})

    def test_a_page_nothing_blocks_is_indexable(self):
        items, _ = self.analyzed(self.captured())
        hint = next(i for i in items if i['kind'] == 'hint' and i['page'] == 'p01')
        self.assertEqual((hint['name'], hint['value']), ('indexability', 'indexable'))

    def test_robots_txt_rules_follow_the_longest_match_and_patterns(self):
        for address, expected in (('https://shop.example/private/help', 'indexable'),
                                  ('https://shop.example/data.json', 'not indexable: robots.txt disallows it for every crawler')):
            with self.subTest(address):
                self.setUp()
                items, _ = self.analyzed(self.captured('shop', address))
                hint = next(i for i in items if i['kind'] == 'hint')
                self.assertEqual(hint['value'], expected)

    def test_a_page_robots_txt_and_a_meta_tag_block_is_not_indexable(self):
        items, _ = self.analyzed(self.captured('shell', 'https://app.example/private/home'))
        hint = next(i for i in items if i['kind'] == 'hint' and i['page'] == 'p01')
        self.assertEqual(hint['value'], 'not indexable: robots.txt disallows it for every crawler; '
                         'a robots meta tag says noindex, but only once scripts have run')

    def test_the_canonical_link_keeps_its_address_but_not_a_credential(self):
        items, everything = self.analyzed(self.captured())
        canonical = self.tag(items, 'canonical')
        self.assertEqual(canonical['value'], 'https://shop.example/mugs?utm_source=mail&token=<redacted>')
        for secret in SEO_SECRETS:
            self.assertNotIn(secret, everything)


class SeoSite:
    """A local site whose scripts change the title and add a social image after the server's HTML."""

    PAGE = (b'<!DOCTYPE html><html lang="en"><head><title>Server title</title>'
            b'<meta name="description" content="A fixture page.">'
            b'<link rel="canonical" href="/?token=SECRET-SEO-TOKEN"></head><body><h1>Fixture</h1>'
            b'<script>document.title = "Rendered title"; const m = document.createElement("meta"); '
            b'm.setAttribute("property", "og:image"); m.setAttribute("content", "/card.png?sig=SECRET-SEO-SIG"); '
            b'document.head.appendChild(m);</script></body></html>')

    def __init__(self):
        page = self.PAGE
        origin = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                files = {'/': ('text/html; charset=utf-8', page),
                         '/robots.txt': ('text/plain', f'User-agent: *\nDisallow: /admin/\nSitemap: {origin.url}/sitemap.xml\n'.encode()),
                         '/sitemap.xml': ('application/xml', f'<urlset><loc>{origin.url}/</loc><loc>{origin.url}/admin/x</loc></urlset>'.encode())}
                kind, body = files.get(self.path, (None, b''))
                self.send_response(200 if kind else 404)
                if kind:
                    self.send_header('Content-Type', kind)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.httpd.server_address[1]}'

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@unittest.skipUnless(TOOLS, 'needs the pinned tools: web-teardown tools install, or WEB_TEARDOWN_TEST_TOOLS')
class SeoEndToEndTest(Teardown):
    """A real run with the pinned agent-browser and Chrome for Testing, against a local site."""

    def setUp(self):
        super().setUp()
        self.tools.parent.mkdir(parents=True)
        self.tools.symlink_to(TOOLS, target_is_directory=True)
        self.site = SeoSite()
        self.addCleanup(self.site.close)

    def test_the_seo_answer_on_a_local_site(self):
        self.assertEqual(self.run_cmd('start', self.site.url + '/')[0], 0)
        run = self.state / 'runs' / (self.state / 'current').read_text().strip()
        self.addCleanup(self.run_cmd, 'end')
        for args in (('capture',), ('analyze',)):
            code, out, err = self.run_cmd(*args)
            self.assertEqual(code, 0, out + err)
        self.assertIn('Disallow: /admin/', (run / 'capture/discovery/robots.txt').read_text())
        evidence = (run / 'evidence.json').read_text()
        markdown = (Path(self.notes(run)['report_dir']) / 'evidence.md').read_text()
        items = json.loads(evidence)['questions']['seo']
        by = {(i['kind'], i['name']): i for i in items}
        self.assertEqual(by['tag', 'title']['value'], 'Rendered title')
        self.assertEqual(by['tag', 'title']['flags']['js_off_value'], 'Server title')
        self.assertEqual((by['tag', 'open-graph']['value'], by['tag', 'open-graph']['flags']['js_off']), ('og:image', 'missing'))
        self.assertEqual(by['discovery', 'sitemap.xml']['flags']['addresses'], 2)
        self.assertEqual(by['hint', 'indexability']['value'], 'indexable')
        for secret in SEO_SECRETS:
            self.assertNotIn(secret, evidence + markdown)
        self.assertEqual(self.run_cmd('end')[0], 0)


if __name__ == '__main__':
    unittest.main()
