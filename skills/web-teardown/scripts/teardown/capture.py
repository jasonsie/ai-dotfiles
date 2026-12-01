"""The baseline pass: the same loads and snapshots on every page a run names.

For each page: a first load with its traffic recorded as HAR (text bodies embedded), then the
rendered page's HTML and the browser's cookie jar, which carries each cookie's flags: the HAR holds
no Set-Cookie headers. Later passes add loads and audits beside these. The capture folder is the
analyzer's only input: capture/pages.json lists the pages, capture/<page>/ holds each page's files.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlparse

from . import Refusal, browser, runs
from .paths import private_folder
from .questions.rendering import DEVICE


def capture(given: list[str]) -> int:
    run = runs.require_current()
    data = runs.notes(run)
    for url in given:
        if urlparse(url).scheme not in ('http', 'https'):
            raise Refusal(f'not a web address: {url}')
        if url not in data['pages']:
            data['pages'].append(url)
    runs.save_notes(run, data)
    folder = private_folder(run / 'capture')
    index_path = folder / 'pages.json'
    index = {p['page']: p for p in json.loads(index_path.read_text())} if index_path.is_file() else {}
    failed = 0
    for url in given or data['pages']:
        page = f"p{data['pages'].index(url) + 1:02d}"
        record = {'page': page, 'url': url, **first_load(run, private_folder(folder / page), url,
                                                          data.get('mobile', False))}
        index[page] = record
        index_path.write_text(json.dumps([index[k] for k in sorted(index)], indent=2, ensure_ascii=False) + '\n')
        failed += 'first.har' not in record['files']
        notes = '; '.join(record['problems']) or 'ok'
        print(f'{page} {url}: {notes}')
    print('next: web-teardown analyze')
    return 1 if failed else 0


def first_load(run: Path, folder: Path, url: str, mobile: bool) -> dict:
    """A page's first load with its traffic recorded, then its rendered HTML, cookies, React tree and speed."""
    problems = []
    browser.run(run, ['open', 'about:blank'])  # launches the browser with nothing loaded yet
    if mobile:
        browser.run(run, ['set', 'device', DEVICE])
    browser.run(run, ['network', 'har', 'start'])
    opened = browser.run(run, ['open', url], timeout=120)
    if opened.returncode != 0:
        problems.append('the page did not open: ' + last_line(opened.stderr or opened.stdout))
    if browser.run(run, ['wait', '--load', 'networkidle'], timeout=45).returncode != 0:
        problems.append('the network never went quiet; the recording holds what had loaded')
    har = folder / 'first.har'
    browser.run(run, ['network', 'har', 'stop', str(har)])
    if not har.is_file():
        problems.append('no traffic was recorded')
    snapshot = browser.run(run, ['--json', 'eval', 'document.documentElement.outerHTML'])
    try:
        (folder / 'rendered.html').write_text(json.loads(snapshot.stdout)['data']['result'])
    except (ValueError, KeyError, TypeError):
        problems.append('no rendered snapshot')
    jar = browser.run(run, ['--json', 'cookies'])
    try:
        cookies = json.loads(jar.stdout)['data']['cookies']
        (folder / 'cookies.json').write_text(json.dumps(cookies, indent=1, ensure_ascii=False) + '\n')
    except (ValueError, KeyError, TypeError):
        problems.append("no cookie jar read")
    for name, command, key in (('react-tree.txt', ['react', 'tree'], 'tree'),
                               ('suspense.md', ['react', 'suspense'], 'report')):
        try:
            (folder / name).write_text(json.loads(browser.run(run, ['--json', *command]).stdout)['data'][key])
        except (ValueError, KeyError, TypeError):
            pass  # a page without React has neither
    try:
        speed = json.loads(browser.run(run, ['--json', 'vitals'], timeout=60).stdout)['data']
        speed.pop('lifecycle', None)
        (folder / 'vitals.json').write_text(json.dumps(speed, indent=1) + '\n')
    except (ValueError, KeyError, TypeError):
        problems.append('no page-speed reading')
    final = last_line(browser.run(run, ['get', 'url']).stdout)
    files = sorted(p.name for p in folder.iterdir())
    return {'final_url': final or url, 'loads': ['first'], 'device': DEVICE if mobile else 'desktop',
            'files': files, 'problems': problems}


def last_line(text: str) -> str:
    lines = [line.strip() for line in (text or '').splitlines() if line.strip()]
    return lines[-1] if lines else ''
