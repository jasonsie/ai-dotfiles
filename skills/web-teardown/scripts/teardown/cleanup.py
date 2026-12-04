"""The private data's life cycle: the sweep every run starts with, and the owner's wipe.

Sweep deletes run folders older than KEEP_DAYS and the browser left by any run no longer in
progress. Wipe deletes the whole private root, or one site's runs (its host with or without `www.`,
on any port unless one is named), only after the owner's OK (--yes); without it, it lists what it
would delete. Report folders are the owner's: wipe lists the ones it knows and never deletes them.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import json
from pathlib import Path
import shutil
from urllib.parse import urlparse, urlsplit

from . import Refusal, browser, runs
from .paths import human, size, state_root

KEEP_DAYS = 14
DEFAULT_PORTS = {'http': 80, 'https': 443}
TRANSCRIPTS = ("The CLIs' own session transcripts keep what the agent read during a run; "
               'wipe cannot reach them.')


def all_runs() -> list[Path]:
    folder = state_root() / 'runs'
    return sorted(p for p in folder.iterdir() if (p / 'run.json').is_file()) if folder.is_dir() else []


def started(run: Path) -> datetime:
    try:
        return datetime.fromisoformat(runs.notes(run)['started'])
    except (KeyError, ValueError, OSError):
        return datetime.fromtimestamp(run.stat().st_mtime)


def drop_browser(run: Path) -> bool:
    """Delete a run's browser profile, sockets and socket link; True when anything was there."""
    found = False
    for name in ('profile', 'sockets'):
        folder = run / 'browser' / name
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
            found = True
    link = browser.socket_link(run)
    if link.is_symlink():
        link.unlink()
        found = True
    return found


def sweep(quiet: bool = False) -> int:
    in_progress = runs.current()
    cutoff = datetime.now() - timedelta(days=KEEP_DAYS)
    deleted, cleared = [], []
    for run in all_runs():
        if run == in_progress:
            continue
        if started(run) < cutoff:
            drop_browser(run)
            shutil.rmtree(run, ignore_errors=True)
            deleted.append(run.name)
        elif drop_browser(run):
            cleared.append(run.name)
    if deleted:
        print(f"sweep: deleted runs older than {KEEP_DAYS} days: {', '.join(deleted)}")
    if cleared:
        print(f"sweep: deleted browser sessions left by: {', '.join(cleared)}")
    if not (deleted or cleared or quiet):
        print('sweep: nothing to delete')
    return 0


def host_of(site: str) -> str:
    return urlparse(site).netloc if '://' in site else site


def host_and_port(netloc: str) -> tuple[str, int | None]:
    """A host without its `www.`, and the port when one is written."""
    parts = urlsplit(f'//{netloc}')
    try:
        port = parts.port
    except ValueError:
        raise Refusal(f'not a host: {netloc}') from None
    return (parts.hostname or '').removeprefix('www.'), port


def is_of_site(netloc: str | None, scheme: str | None, site: str) -> bool:
    """Whether a run's host belongs to the named site: www or not, and on any port unless one is named.
    A run that wrote no port ran on its scheme's default one.
    """
    if not netloc:
        return False
    host, port = host_and_port(netloc)
    wanted_host, wanted_port = host_and_port(site)
    return host == wanted_host and wanted_port in (None, port or DEFAULT_PORTS.get(scheme))


def run_is_of_site(run: Path, site: str) -> bool:
    notes = runs.notes(run)
    return is_of_site(notes.get('host'), urlsplit(notes.get('url', '')).scheme, site)


def wipe(site: str | None, yes: bool) -> int:
    index_path = state_root() / 'index.json'
    index = json.loads(index_path.read_text()) if index_path.is_file() else {}
    host = host_of(site) if site else None
    chosen = [run for run in all_runs() if host is None or run_is_of_site(run, host)]
    reports = sorted({entry['report_dir'] for name, entry in index.items()
                      if host is None or is_of_site(entry.get('host'), entry.get('scheme'), host)})
    if host is not None and not chosen and not reports:
        raise Refusal(f'no runs of {host} to delete')
    what = f'every run of {host}' if host else f'the private root {state_root()}'
    print(f'web-teardown wipe deletes {what}:')
    for run in chosen:
        print(f'  - {run.name} ({human(size(run))})')
    if not chosen:
        print('  - no run folders')
    print('It never deletes report folders; these stay, delete them yourself if you want them gone:')
    for report in reports or ['(none recorded)']:
        print(f'  - {report}')
    print(TRANSCRIPTS)
    if not yes:
        print('Nothing deleted. Rerun with --yes once the owner agrees.')
        return 2
    for run in chosen:  # close every browser the skill started before its folder goes
        if (run / 'browser/sockets').exists():
            try:
                browser.run(run, ['close'], timeout=30)
            except Refusal:
                pass  # no tools, so no browser of ours is running
        drop_browser(run)
    if host is None:
        shutil.rmtree(state_root(), ignore_errors=True)
        print(f'deleted {state_root()}')
        return 0
    in_progress = runs.current()
    for run in chosen:
        shutil.rmtree(run, ignore_errors=True)
        index.pop(run.name, None)
        if run == in_progress:
            (state_root() / 'current').unlink(missing_ok=True)
    for name in [name for name, entry in index.items()
                 if is_of_site(entry.get('host'), entry.get('scheme'), host)]:
        index.pop(name)
    index_path.write_text(json.dumps(index, indent=2, ensure_ascii=False) + '\n')
    print(f'deleted {len(chosen)} run(s) of {host}')
    return 0
