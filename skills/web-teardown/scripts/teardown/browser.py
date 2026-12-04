"""The pinned agent-browser, with every per-run file it writes kept inside the run's folder.

agent-browser's documented settings point the profile, sockets, downloads, flows and screenshots
into the run's browser/ folder; Chrome for Testing comes from the tools folder, with its crash
reporter off, since a crash report can hold the page's address. Calls the agent makes (`ab`) mark
page content untrusted (--content-boundaries); the capture's own calls read plain output.

agent-browser refuses a socket path past the Unix limit (about 104 bytes), which a run folder under
a long home passes, so it reaches the run's socket folder through a short link in the temp folder.
The link is named by a hash and holds nothing; the socket files, among them the last address
visited, stay in the run folder. `end` and wipe delete the link with the folder.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from . import Refusal, ab_guard, runs, tools

SESSION = 'web-teardown'
RECORDER = Path(__file__).resolve().parent.parent / 'recorder.js'


def environment(run: Path) -> dict[str, str]:
    if tools.problems():
        raise Refusal('the tools are not ready: run `web-teardown tools check`')
    folder = run / 'browser'
    # the owner's own AGENT_BROWSER_ settings could attach a run to their browser or load their sign-ins
    env = {name: value for name, value in os.environ.items() if not name.startswith('AGENT_BROWSER_')}
    env.update({
        'AGENT_BROWSER_PROFILE': str(folder / 'profile'),
        'AGENT_BROWSER_SOCKET_DIR': str(socket_link(run)),
        'AGENT_BROWSER_DOWNLOAD_PATH': str(folder / 'downloads'),
        'AGENT_BROWSER_FLOWS_DIR': str(folder / 'flows'),
        'AGENT_BROWSER_SCREENSHOT_DIR': str(folder / 'screenshots'),
        'AGENT_BROWSER_SESSION': SESSION,
        'AGENT_BROWSER_CONFIG': str(folder / 'config.json'),  # a named file replaces ~/.agent-browser/config.json
        'AGENT_BROWSER_NO_VERSION_CHECK': '1',
        'AGENT_BROWSER_EXECUTABLE_PATH': str(tools.browser_executable()),
        'AGENT_BROWSER_ARGS': '--disable-crash-reporter',
        'AGENT_BROWSER_ENABLE': 'react-devtools',  # the hook must exist before the page's scripts run
        'AGENT_BROWSER_INIT_SCRIPTS': str(RECORDER),  # History API, WebSocket and EventSource: not in the HAR
    })
    if runs.notes(run).get('headed'):
        env['AGENT_BROWSER_HEADED'] = '1'
    for name in runs.BROWSER_FOLDERS:  # end deletes the profile and sockets; a later call remakes them
        (folder / name).mkdir(parents=True, exist_ok=True)
    (folder / 'config.json').write_text('{}\n')
    link = socket_link(run)
    if not link.is_symlink():
        link.symlink_to(folder / 'sockets', target_is_directory=True)
    return env


def socket_link(run: Path) -> Path:
    digest = hashlib.sha1(str(run).encode()).hexdigest()[:10]
    base = Path(tempfile.gettempdir())
    if len(str(base / f'wt-{digest}' / f'{SESSION}.sock').encode()) > 100:
        base = Path('/tmp')
    return base / f'wt-{digest}'


def exec_ab(args: list[str]) -> int:
    """Replace this process with the pinned agent-browser, page content marked untrusted."""
    run = runs.require_current()
    ab_guard.check(args, run)
    env = environment(run)
    binary = str(tools.binary())
    os.execve(binary, [binary, '--content-boundaries', *args], env)
    return 1  # not reached


def run(run_folder: Path, args: list[str], timeout: int = 90, stdin: str | None = None) -> subprocess.CompletedProcess:
    """One agent-browser call for the command's own steps; never raises on a non-zero exit."""
    try:
        return subprocess.run([str(tools.binary()), *args], env=environment(run_folder), capture_output=True,
                              text=True, timeout=timeout, input=stdin)
    except subprocess.TimeoutExpired as expired:
        return subprocess.CompletedProcess(expired.cmd, 124, '', f'timed out after {timeout} s')


def storage(run_folder: Path) -> dict[str, dict]:
    """The page's localStorage and sessionStorage, key to value. Values are secrets: they stay in the private folder."""
    found = {}
    for area in ('local', 'session'):
        try:
            found[area] = json.loads(run(run_folder, ['--json', 'storage', area]).stdout)['data']['data']
        except (ValueError, KeyError, TypeError):
            found[area] = {}
    return found
