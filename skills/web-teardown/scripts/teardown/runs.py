"""Runs: one teardown of one site, from `start` to `end`. One run is in progress at a time.

A run's private folder (owner-only, under the private root) holds its notes (run.json), the
browser's folders (browser/) and the capture (capture/). The runs index records each run's report
folder, so wipe can list report folders it never deletes. `current` names the run in progress.
"""
from __future__ import annotations

from datetime import date, datetime
import json
from pathlib import Path
import re
import shutil
from urllib.parse import urlparse

from . import Refusal, tools
from .paths import private_folder, state_root

BROWSER_FOLDERS = ('profile', 'sockets', 'downloads', 'flows', 'screenshots')


def slug(host: str) -> str:
    return re.sub(r'[^A-Za-z0-9.-]+', '-', host).strip('-') or 'site'


def current() -> Path | None:
    """The run in progress, or None."""
    pointer = state_root() / 'current'
    if not pointer.is_file():
        return None
    run = state_root() / 'runs' / pointer.read_text().strip()
    return run if (run / 'run.json').is_file() else None


def require_current() -> Path:
    run = current()
    if run is None:
        raise Refusal('no run in progress; start one with `web-teardown start <url>`')
    return run


def notes(run: Path) -> dict:
    return json.loads((run / 'run.json').read_text())


def save_notes(run: Path, data: dict) -> None:
    (run / 'run.json').write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')


def require_budget(pages: int) -> None:
    if pages < 1:
        raise Refusal(f'the crawl budget is a number of pages, at least 1, not {pages}')


def start(url: str, report_dir: str | None, pages: list[str] | None, *, mobile: bool = False,
          journeys: list[str] | None = None, headed: bool = False, extra_checks: bool = False,
          crawl_budget: int = 50, sign_in: bool = False, focus: str | None = None) -> int:
    parsed = urlparse(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname:
        raise Refusal(f'not a web address: {url}')
    require_budget(crawl_budget)
    headed = headed or sign_in  # the owner signs in in a window
    journeys = ['sign-in', *(journeys or [])] if sign_in and 'sign-in' not in (journeys or []) else journeys
    problems = tools.problems()
    if problems:
        raise Refusal('the tools are not ready (' + '; '.join(problems) + '): run `web-teardown tools install`')
    running = current()
    if running is not None:
        raise Refusal(f'run {running.name} is in progress; finish it with `web-teardown end` first')
    from . import cleanup  # cleanup needs runs; import here to keep the two modules apart

    cleanup.sweep(quiet=True)
    host = slug(parsed.netloc)
    today = date.today().isoformat()
    runs = private_folder(state_root() / 'runs')
    name, n = f'{host}-{today}', 1
    while (runs / name).exists():
        n += 1
        name = f'{host}-{today}-{n}'
    run = private_folder(runs / name)
    for folder in BROWSER_FOLDERS:
        private_folder(run / 'browser' / folder)
    report = (Path(report_dir).expanduser() if report_dir else Path('web-teardown') / host / today)
    report = (Path.cwd() / report).resolve() if not report.is_absolute() else report
    installed = tools.receipt()
    save_notes(run, {
        'version': 1, 'run': name, 'url': url, 'host': parsed.netloc, 'pages': pages or [url],
        'report_dir': str(report), 'started': datetime.now().isoformat(timespec='seconds'),
        'status': 'in progress', 'sign_in': sign_in, 'signed_in': False, 'extra_checks': extra_checks, 'mobile': mobile, 'headed': headed,
        'planned_journeys': journeys or [], 'crawl_budget': crawl_budget, 'focus': focus,
        'tools': {**installed.get('npm', {}), 'browser': installed.get('browser')},
    })
    index_path = state_root() / 'index.json'
    index = json.loads(index_path.read_text()) if index_path.is_file() else {}
    index[name] = {'host': parsed.netloc, 'scheme': parsed.scheme, 'report_dir': str(report)}
    index_path.write_text(json.dumps(index, indent=2, ensure_ascii=False) + '\n')
    (state_root() / 'current').write_text(name + '\n')
    print(f'run {name} started')
    print(f'report folder: {report}')
    if journeys:
        print('journeys to walk after the capture: ' + '; '.join(journeys))
    if sign_in:
        print('sign-in: the owner signs in in the browser window, on the same fresh profile the run records; the agent '
              'never types or reads the password. Ask the owner for a test account rather than their own.')
    print(f"extra checks: {'on, by the owner' if extra_checks else 'off'}")
    if focus:
        print(f'focus: {focus}')
    repo = next((p for p in (report, *report.parents) if (p / '.git').exists()), None)
    if repo is not None:
        print(f'note: the report folder is inside the git repo at {repo}; its files stay untracked until '
              'you commit them')
    print('next: web-teardown capture')
    return 0


def end() -> int:
    """Close the run's browser, delete its profile and sockets, and mark the run ended."""
    from . import browser  # browser needs runs; import here to keep the two modules apart

    run = require_current()
    try:
        browser.run(run, ['close'])
    except Refusal:
        pass  # no tools, so no browser to close; the folders still go
    for folder in ('profile', 'sockets'):  # the socket folder keeps the last address visited
        shutil.rmtree(run / 'browser' / folder, ignore_errors=True)
    link = browser.socket_link(run)
    if link.is_symlink():
        link.unlink()
    data = notes(run)
    data.update(status='ended', ended=datetime.now().isoformat(timespec='seconds'))
    save_notes(run, data)
    (state_root() / 'current').unlink(missing_ok=True)
    print(f'run {run.name} ended; its browser session is deleted, its capture kept for follow-ups')
    return 0
