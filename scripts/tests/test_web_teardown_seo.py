"""web-teardown, the SEO answer (ticket #157): tests through the command, as the harness in
test_web_teardown.py runs it.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_seo.py' -v
"""
import json
from pathlib import Path
import unittest

from test_web_teardown import FIXTURES, TOOLS, Teardown

SEO = FIXTURES / 'seo'
SEO_SECRETS = ('SECRET-SEO-TOKEN', 'SECRET-SEO-SIG', 'SECRET-SEO-ROBOTS', 'SECRET-SEO-SITEMAP', 'SECRET-SKU-SEO')


class SeoTest(Teardown):
    """The SEO answer: each page's tags in both views, and the public discovery files."""

    def captured(self, name='shop', url='https://shop.example/mugs', *start_args, pages=()):
        self.env.update(STUB_HAR=str(SEO / f'{name}.har'), STUB_HTML=str(SEO / f'{name}.html'), STUB_URL=url,
                        STUB_FETCH=str(SEO / 'discovery.json'))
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


if __name__ == '__main__':
    unittest.main()
