"""web-teardown, the design draft (ticket #186): the features, components, entities and product type
`analyze` drafts for the report, `inspect design` and `start --focus`, tested through the
`web-teardown` command only.

The fixtures under fixtures/web-teardown/design-draft/ are hand-made captures; every value that must
not leave the private folder starts with SECRET-.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_design_draft.py' -v
"""
import json
from pathlib import Path
import re
import unittest

from test_web_teardown import FIXTURES, Teardown

DRAFT = FIXTURES / 'design-draft'


class Drafted(Teardown):
    """A run captured from one fixture folder, then analyzed."""

    def fixture(self, name):
        folder = DRAFT / name
        self.env.update(STUB_HAR=str(folder / 'first.har'), STUB_HTML=str(folder / 'rendered.html'))
        for variable, file in (('STUB_PAGE_LOG', 'page-log.json'), ('STUB_REACT_TREE', 'react-tree.txt'),
                               ('STUB_COOKIES', 'cookies.json')):
            self.env.pop(variable, None)
            if (folder / file).is_file():
                self.env[variable] = str(folder / file)

    def drafted(self, name, url, *start):
        self.fixture(name)
        self.env['STUB_URL'] = url
        run = self.start(*start, url=url)
        for command in (('capture',), ('analyze',)):
            code, self.out, err = self.run_cmd(*command)
            self.assertEqual(code, 0, self.out + err)
        self.run_folder = run
        self.report = Path(self.notes(run)['report_dir'])
        self.assert_no_secret(self.out, *self.written())
        return run

    def written(self):
        files = [*(self.report / 'design').glob('*.md'), *(self.run_folder / 'design').glob('*.json'),
                 self.run_folder / 'evidence.json', self.report / 'evidence.md']
        return [path.read_text() for path in files if path.is_file()]

    def assert_no_secret(self, *texts):
        for text in texts:
            self.assertNotIn('SECRET-', text)

    def draft(self, part):
        return json.loads((self.run_folder / 'design' / f'{part}.json').read_text())

    def markdown(self, part):
        return (self.report / 'design' / f'{part}.md').read_text()


class FocusTest(Drafted):
    def test_focus_is_kept_in_the_run_notes_and_the_evidence(self):
        run = self.drafted('bare', 'https://thin.example/', '--focus', 'how the list stays fast')
        self.assertEqual(self.notes(run)['focus'], 'how the list stays fast')
        self.assertEqual(json.loads((run / 'evidence.json').read_text())['run']['focus'], 'how the list stays fast')

    def test_without_a_focus_the_run_records_none(self):
        run = self.drafted('bare', 'https://thin.example/')
        self.assertIsNone(json.loads((run / 'evidence.json').read_text())['run']['focus'])

    def test_start_help_says_what_focus_is_for(self):
        code, out, _ = self.run_cmd('start', '--help')
        self.assertEqual(code, 0)
        self.assertIn('--focus', out)
        self.assertIn('what the owner most wants to learn', ' '.join(out.split()))


if __name__ == '__main__':
    unittest.main()
