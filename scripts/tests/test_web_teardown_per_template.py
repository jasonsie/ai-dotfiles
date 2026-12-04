"""web-teardown: evidence merged per page template, and the fixes from the first acceptance run
(ticket #176), tested through the command as the rest are.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_per_template.py' -v
"""
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import unittest

from test_web_teardown import FIXTURES, PINS, TOOLS, Teardown

PER_TEMPLATE = FIXTURES / 'per-template'
SECRETS = ('SECRET-PT-SESSION', 'SECRET-PT-TOKEN', 'SECRET-PT-E2E')
SHOP = 'https://shop.example'


class Analyzed(Teardown):
    def setUp(self):
        super().setUp()
        self.env.update(STUB_HAR=str(PER_TEMPLATE / 'product.har'), STUB_HTML=str(PER_TEMPLATE / 'product.html'),
                        STUB_URL='')  # each page lands where it was asked for

    def captured(self, *paths, start=()):
        """A run that captured these pages, each with the product page's traffic under its own address."""
        pages = [path if path.startswith('https://') else SHOP + path for path in paths]
        run = self.start(*start, *[arg for page in pages for arg in ('--page', page)], url=pages[0])
        self.command('capture')
        for number, page in enumerate(pages, 1):
            for name in ('first.har', 'second.har'):
                har = run / f'capture/p{number:02d}' / name
                har.write_text(har.read_text().replace(SHOP + '/product/1"', page + '"'))
        return run

    def command(self, *args):
        code, out, err = self.run_cmd(*args)
        self.assertEqual(code, 0, out + err)
        return out

    def analyze(self, run):
        """The evidence JSON and Markdown; no planted secret in either, or in the command's output."""
        out = self.command('analyze')
        text = (run / 'evidence.json').read_text()
        markdown = (Path(self.notes(run)['report_dir']) / 'evidence.md').read_text()
        for secret in SECRETS:
            self.assertNotIn(secret, text + markdown + out)
        return json.loads(text), markdown


def edit_document(run, page, change):
    """Rewrite the response headers of one captured page's document."""
    path = run / f'capture/{page}/first.har'
    har = json.loads(path.read_text())
    response = har['log']['entries'][0]['response']
    response['headers'] = change(response['headers'])
    path.write_text(json.dumps(har))


class TemplateEvidenceTest(Analyzed):
    def test_twenty_one_pages_of_one_template_give_one_item_per_template_not_twenty_one(self):
        run = self.captured('/product/1')
        alone, _ = self.analyze(run)
        self.command('end')
        run = self.captured(*[f'/product/{n}' for n in range(1, 22)])
        edit_document(run, 'p07', lambda headers: [h for h in headers if h['name'] != 'strict-transport-security'])
        evidence, markdown = self.analyze(run)
        for question in ('security-headers', 'caching', 'rendering', 'seo', 'accessibility'):
            self.assertEqual(len(evidence['questions'][question]), len(alone['questions'][question]), question)
        headers = {i['name']: i for i in evidence['questions']['security-headers'] if i['kind'] == 'header'}
        nosniff = headers['x-content-type-options']
        self.assertEqual((nosniff['template'], nosniff['pages'], nosniff.get('differs')), ('/product/*', 21, None))
        hsts = headers['strict-transport-security']
        self.assertEqual((hsts['present'], hsts['value'], hsts['pages']), (True, 'max-age=63072000', 21))
        self.assertEqual([(d['page'], d['present'], d['value']) for d in hsts['differs']], [('p07', False, None)])
        self.assertEqual(evidence['run']['templates'],
                         [{'template': '/product/*', 'pages': [f'p{n:02d}' for n in range(1, 22)]}])
        ids = [i['id'] for items in evidence['questions'].values() for i in items]
        self.assertEqual(ids, [f'E{n}' for n in range(1, len(ids) + 1)], 'one unbroken sequence')
        row = next(line for line in markdown.splitlines() if 'strict-transport-security' in line)
        self.assertIn('/product/* ×21', row)
        self.assertIn('differs on p07: (absent)', row)
        self.assertEqual(sum('x-content-type-options' in line for line in markdown.splitlines()), 1)

    def test_templates_stay_apart_and_what_only_some_pages_have_names_them(self):
        run = self.captured('/product/1', '/product/2', '/product/3', '/about')
        edit_document(run, 'p02', lambda headers: headers + [{'name': 'content-security-policy-report-only',
                                                              'value': "default-src 'self'"}])
        edit_document(run, 'p03', lambda headers: headers + [{'name': 'content-security-policy-report-only',
                                                              'value': "default-src 'none'"}])
        evidence, _ = self.analyze(run)
        items = evidence['questions']['security-headers']
        nosniff = [(i['page'], i.get('template'), i.get('pages')) for i in items if i['name'] == 'x-content-type-options']
        self.assertEqual(nosniff, [('p01', '/product/*', 3), ('p04', None, None)])
        report_only = next(i for i in items if i['name'] == 'content-security-policy-report-only')
        self.assertEqual((report_only['pages'], report_only['on']), (2, ['p02', 'p03']))
        self.assertEqual([(d['page'], d['value']) for d in report_only['differs']], [('p03', "default-src 'none'")])


class TwoHostsTest(Analyzed):
    HELP = 'https://help.shop.example'

    def test_another_hosts_pages_are_their_own_template_named_with_the_host(self):
        evidence, _ = self.analyze(self.captured('/product/1', '/product/2', self.HELP + '/product/3',
                                                 self.HELP + '/product/4'))
        self.assertEqual([(t['template'], t['pages']) for t in evidence['run']['templates']],
                         [('/product/*', ['p01', 'p02']), ('help.shop.example/product/*', ['p03', 'p04'])])

    def test_each_origins_discovery_files_are_kept_apart(self):
        answers = self.root / 'fetch.json'
        answers.write_text(json.dumps({
            f'{origin}/robots.txt': {'status': 200, 'type': 'text/plain', 'text': 'User-agent: *\n' + rules}
            for origin, rules in ((SHOP, 'Disallow: /cart\n'), (self.HELP, 'Disallow: /a\nDisallow: /b\n'))}))
        self.env['STUB_FETCH'] = str(answers)
        evidence, _ = self.analyze(self.captured('/product/1', self.HELP + '/product/3'))
        robots = [i['value'] for i in evidence['questions']['seo'] if i['kind'] == 'discovery' and i['name'] == 'robots.txt']
        self.assertEqual(robots, ['1 user-agent group; 1 Disallow and 0 Allow rules',
                                  '1 user-agent group; 2 Disallow and 0 Allow rules'])


class AddressKindTest(Analyzed):
    """Identifier-like segments name one thing among many, as numbers and slugs do."""

    def kinds(self, paths):
        """The kinds of address the routing answer files for a page that links to these paths."""
        html = self.root / 'links.html'
        html.write_text('<html><body>' + ''.join(f'<a href="{path}">x</a>' for path in paths) + '</body></html>')
        self.env['STUB_HTML'] = str(html)
        evidence, _ = self.analyze(self.captured('/product/1'))
        return {i['name']: i['value'] for i in evidence['questions']['routing'] if i['kind'] == 'address-kind'
                and i['name'] != '/product/*'}

    def test_pascal_camel_and_constant_case_segments_are_variables(self):
        kinds = self.kinds(['/lib/combobox/COMBOBOX_POPUP', '/lib/combobox/Combobox', '/lib/combobox/LISTBOX',
                            '/lib/router/provideRouter', '/lib/router/RouterOutlet', '/pricing', '/en-US/About',
                            '/guides/getting_started'])
        self.assertEqual(kinds, {'/lib/combobox/*': '3 addresses', '/lib/router/*': '2 addresses',
                                 '/pricing': '1 address', '/en-us/*': '1 address',
                                 '/guides/getting_started': '1 address'})

    def test_the_angular_api_reference_is_a_handful_of_kinds(self):
        paths = (PER_TEMPLATE / 'angular-api.txt').read_text().split()
        self.assertGreater(len(paths), 100)
        kinds = self.kinds(paths)
        self.assertLessEqual(len(kinds), 8, kinds)
        self.assertEqual(sum(int(value.split()[0]) for value in kinds.values()), len(paths))
        self.assertIn('/api/*/*', kinds)

    def test_links_resolve_against_the_pages_base_address(self):
        html = self.root / 'based.html'
        html.write_text('<html><head><base href="/"></head><body><a href="guide/aria">x</a></body></html>')
        self.env['STUB_HTML'] = str(html)
        evidence, _ = self.analyze(self.captured('/lib/toolbar/Toolbar'))
        kinds = {i['name'] for i in evidence['questions']['routing'] if i['kind'] == 'address-kind'}
        self.assertEqual(kinds, {'/lib/toolbar/*', '/guide/aria'})

    def test_sections_under_a_locale_stay_apart(self):
        kinds = self.kinds([f'/en/{section}/Item{n}' for section in ('products', 'blog', 'careers', 'help', 'events')
                            for n in (1, 2)])
        self.assertEqual(sorted(kinds), ['/en/blog/*', '/en/careers/*', '/en/events/*', '/en/help/*', '/en/products/*'])


class HostNameFingerprintTest(Analyzed):
    """A rule that matches a script's address only through the site's own host name says little."""

    SITE = 'https://hostish.example/'

    def upstream(self):
        root = super().upstream()
        pin = PINS['fingerprints']
        src = root / pin['repo'] / pin['commit'] / 'src/technologies'
        (src / '_.json').write_text((PER_TEMPLATE / 'technologies.json').read_text())
        return root

    def technologies(self, *scripts):
        entry = lambda kind, url, text: {  # noqa: E731
            '_resourceType': kind, 'request': {'method': 'GET', 'url': url, 'headers': []},
            'response': {'status': 200, 'headers': [], 'content': {'mimeType': 'text/html' if kind == 'Document'
                                                                    else 'application/javascript', 'text': text}}}
        html = ('<html><head><meta name="generator" content="Real 1">'
                + ''.join(f'<script src="{url}"></script>' for url in scripts) + '</head></html>')
        har, page = self.root / 'site.har', self.root / 'site.html'
        har.write_text(json.dumps({'log': {'entries': [entry('Document', self.SITE, html),
                                                       *(entry('Script', url, '') for url in scripts)]}}))
        page.write_text(html)
        self.env.update(STUB_HAR=str(har), STUB_HTML=str(page))
        run = self.start(url=self.SITE)
        self.command('capture')
        evidence, _ = self.analyze(run)
        return {i['name']: i for i in evidence['questions']['stack-and-hosting'] if i['kind'] == 'technology'}

    def test_a_match_in_the_sites_own_host_name_alone_is_weak_and_rules_nothing_out(self):
        found = self.technologies(self.SITE + 'chunk-AbC.js', self.SITE + 'js/pathlib.min.js',
                                  'https://tags.vendor.example/tag.js')
        hostish = found['Hostish JS']['flags']
        self.assertEqual((hostish.get('weak'), hostish['confidence']), (True, 25))
        self.assertIn('Real Framework', found, 'a weak match excludes no other technology')
        for name in ('Real Framework', 'Path Lib', 'Vendor Tags'):
            self.assertNotIn('weak', found[name]['flags'], name)
        self.assertEqual(found['Vendor Tags']['flags']['confidence'], 100, "a vendor's host is its signature")

    def test_a_later_script_that_matches_by_its_path_counts_in_full(self):
        found = self.technologies(self.SITE + 'chunk-AbC.js', self.SITE + 'js/hostish-1.2.js')
        hostish = found['Hostish JS']
        self.assertEqual((hostish['value'], hostish['flags']['confidence']), ('1.2', 100))
        self.assertNotIn('weak', hostish['flags'])


class MultilingualHintTest(Analyzed):
    """A library or a bundle is a way to translate; the site is multilingual only once a second locale shows."""

    def hint(self, head, lang='en'):
        page = self.root / 'page.html'
        page.write_text(f'<html lang="{lang}"><head>{head}</head><body>Hello</body></html>')
        har = self.root / 'site.har'
        har.write_text(json.dumps({'log': {'entries': [
            {'_resourceType': 'Script', 'request': {'method': 'GET', 'url': SHOP + '/main.js', 'headers': []},
             'response': {'status': 200, 'headers': [], 'content': {'mimeType': 'application/javascript',
                                                                    'text': 'const t = $localize`:@@greeting:Hello`;'}}}]}}))
        self.env.update(STUB_HAR=str(har), STUB_HTML=str(page))
        evidence, _ = self.analyze(self.captured('/'))
        return next(i['value'] for i in evidence['questions']['internationalization'] if i['name'] == 'candidate-approach')

    def test_one_locale_with_a_library_is_not_called_multilingual(self):
        hint = self.hint('<meta property="og:locale" content="en_US">')
        self.assertFalse(hint.startswith('multilingual'), hint)
        self.assertEqual(hint, 'not shown to be multilingual (one locale seen: en-us): an i18n library (Angular i18n)')

    def test_a_second_locale_makes_it_multilingual(self):
        hint = self.hint('<meta property="og:locale" content="en_US">'
                         '<meta property="og:locale:alternate" content="en_GB">', lang='en-US')
        self.assertEqual(hint, 'multilingual: an i18n library (Angular i18n)')


class RunBlockTest(Analyzed):
    def test_the_run_block_names_the_fingerprints_commit(self):
        evidence, _ = self.analyze(self.captured('/product/1'))
        self.assertEqual(evidence['run']['tools']['fingerprints'], PINS['fingerprints']['commit'])


class CrawlReuseTest(Analyzed):
    """The crawl reads the discovery files the capture kept, and opens each new page once."""

    def crawled(self):
        self.env.update(STUB_HAR=str(FIXTURES / 'bare/first.har'), STUB_HTML=str(FIXTURES / 'routing/rendered.html'),
                        STUB_URL='https://shop.example/', STUB_FETCH=str(FIXTURES / 'crawl/fetch.json'))
        run = self.start('--extra-checks', '--crawl-budget', '3', url='https://shop.example/')
        self.command('capture')
        self.before = len(self.calls('agent-browser'))
        self.command('crawl')
        return run

    def steps(self, calls):
        return [' '.join(call[1]) for call in calls]

    def test_the_discovery_files_are_asked_for_once(self):
        run = self.crawled()
        asked = [step for step in self.steps(self.calls('agent-browser')) if 'fetch("https://shop.example/' in step]
        for name in ('robots.txt', 'sitemap.xml', 'sitemap-index.xml', 'sitemap-blog.xml'):
            self.assertEqual(sum(f'/{name}"' in step for step in asked), 1, name)
        log = json.loads((run / 'crawl/log.json').read_text())
        self.assertEqual((log['sources']['robots.txt'], log['sources']['sitemap.xml']), (1, 3))

    def test_crawled_pages_load_once_and_report_no_missing_second_load(self):
        run = self.crawled()
        steps = self.steps(self.calls('agent-browser')[self.before:])
        self.assertEqual(sum(step == 'network har start' for step in steps), 3, 'one load per crawled page')
        pages = json.loads((run / 'capture/pages.json').read_text())
        self.assertEqual([p['loads'] for p in pages], [['first', 'second']] + [['first']] * 3)
        self.assertEqual([p['problems'] for p in pages[1:]], [[]] * 3)
        evidence, _ = self.analyze(run)
        second = [i for i in evidence['questions']['caching'] if i['kind'] == 'second-load']
        self.assertEqual({i['page'] for i in second}, {'p01'})
        self.assertTrue(all(i['present'] for i in second))


class CatalogSite:
    """A local shop of one product template and one other page, counting what it is asked for."""

    def __init__(self):
        self.asked = Counter()
        site = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                site.asked[self.path] += 1
                if self.path == '/robots.txt':
                    kind, body = 'text/plain', 'User-agent: *\nDisallow:\n'
                elif self.path == '/sitemap.xml':
                    found = [f'/product/{n}' for n in range(1, 9)] + ['/about']
                    kind, body = 'application/xml', ('<urlset>' + ''.join(f'<url><loc>{site.url}{path}</loc></url>'
                                                                          for path in found) + '</urlset>')
                elif self.path.startswith(('/product/', '/about')):
                    kind, body = 'text/html; charset=utf-8', (f'<!DOCTYPE html><html lang="en"><head><title>{self.path}'
                                                              '</title></head><body><main><h1>Shop</h1></main></body></html>')
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header('Content-Type', kind)
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('Set-Cookie', 'session=SECRET-PT-E2E; Path=/; HttpOnly')
                self.end_headers()
                self.wfile.write(body.encode())

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.httpd.server_address[1]}'

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@unittest.skipUnless(TOOLS, 'needs the pinned tools: web-teardown tools install, or WEB_TEARDOWN_TEST_TOOLS')
class PerTemplateEndToEndTest(Analyzed):
    """A real run with the pinned agent-browser and Chrome for Testing, against a local shop."""

    def setUp(self):
        Teardown.setUp(self)
        self.tools.parent.mkdir(parents=True)
        self.tools.symlink_to(TOOLS, target_is_directory=True)
        self.site = CatalogSite()
        self.addCleanup(self.site.close)

    def test_a_crawled_catalog_reads_per_template_and_asks_the_site_once(self):
        pages = [f'{self.site.url}/product/{n}' for n in (1, 2, 3)]
        self.command('start', pages[0], '--extra-checks', *[arg for page in pages for arg in ('--page', page)])
        run = self.state / 'runs' / (self.state / 'current').read_text().strip()
        self.addCleanup(self.run_cmd, 'end')
        self.command('capture')
        self.command('crawl')
        evidence, markdown = self.analyze(run)
        self.assertEqual((self.site.asked['/robots.txt'], self.site.asked['/sitemap.xml']), (1, 1))
        self.assertEqual(self.site.asked['/product/1'] - self.site.asked['/about'], 1,
                         'a crawled page skips the return visit')
        nosniff = [i for i in evidence['questions']['security-headers'] if i['name'] == 'x-content-type-options']
        self.assertEqual([(i.get('template'), i.get('pages')) for i in nosniff], [('/product/*', 3), (None, None)])
        self.assertIn('| /product/* | p01 p02 p03 |', markdown)
        self.assertEqual(evidence['run']['tools']['fingerprints'], PINS['fingerprints']['commit'])


if __name__ == '__main__':
    unittest.main()
