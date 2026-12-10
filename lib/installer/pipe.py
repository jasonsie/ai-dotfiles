"""The person's own pipe steps (#198, D37): scripts under nodes/ in their folder, named in config.json's `pipe`
between the core's steps, `security-check` and `adapter`.

Each step works on a temporary copy of a plugin, made while the plan is made; the adapter reads that copy, and
only apply, after the plan and the wait, writes into the tools' folders. A script is any executable: it gets the
copy's folder as its one argument; exit 0 passes the plugin on, anything else skips it with the script's last line
of output as the reason. The security check cannot vet a person's script, and a plugin never brings one.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import signal
import subprocess

CHECK = 'security-check'
ADAPTER = 'adapter'
CORE = (CHECK, ADAPTER)
DEFAULT = CORE
NODES = 'nodes'
TIMEOUT = 300  # seconds a script may run on one plugin


def is_script(step):
    return step not in CORE


def copy_of(item, copy):
    """`item` copied to `copy` with its links; a link into the item points into the copy instead, so no step
    writes through it to the fetched item."""
    shutil.copytree(item, copy, symlinks=True)
    real_item = os.path.realpath(item)
    for folder, folders, files in os.walk(copy):
        for name in files + folders:
            link = Path(folder, name)
            if not link.is_symlink():
                continue
            target = os.path.realpath(Path(item) / link.relative_to(copy))
            if Path(target).is_relative_to(real_item):
                link.unlink()
                link.symlink_to(os.path.relpath(Path(copy) / Path(target).relative_to(real_item), link.parent))


def through(person, steps, copy, check):
    """(blocks, notes, the scripts that ran) for the plugin in `copy` going through every step before the adapter.

    `check` is the security check on a folder, or None when this machine already checked these files through the
    same steps. A script that leaves the copy in a shape the adapter must not read blocks the plugin too.
    """
    blocks, notes, ran = [], [], []
    for step in steps[:-1]:
        if step == CHECK:
            if check is not None:
                blocks, notes = check(copy)
        else:
            ran.append(step)
            reason = run_script(person, step, copy) or left_wrong(copy)
            blocks = [f'{step}: {reason}'] if reason else []
        if blocks:
            break
    return blocks, notes, ran


def run_script(person, step, copy):
    """None when the script at `step` passes the plugin in `copy`, else the reason it skips it."""
    try:
        process = subprocess.Popen([os.path.abspath(Path(person) / step), str(copy)], cwd=Path(copy).parent,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, errors='replace', start_new_session=True)
    except OSError as error:
        return f'not run ({error.strerror})'
    try:
        out, err = process.communicate(timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        # Its whole session: a child it started may hold the output open after the script itself ends.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.communicate()
        return f'still running, or holding its output open, after {TIMEOUT} seconds; stopped'
    if process.returncode == 0:
        return None
    said = [line.strip() for line in out.splitlines() if line.strip()] or \
        [line.strip() for line in err.splitlines() if line.strip()]
    return said[-1] if said else f'exit {process.returncode}'


def left_wrong(copy):
    """Why the copy a script leaves may not be read, or None: gone, a link, a link out, something unreadable."""
    copy = Path(copy)
    if copy.is_symlink() or not copy.is_dir():
        return 'took the copy away'
    real = os.path.realpath(copy)
    for folder, folders, files in os.walk(copy):
        for name in folders + files:
            path, inside = Path(folder, name), Path(folder, name).relative_to(copy).as_posix()
            if path.is_symlink():
                if not Path(os.path.realpath(path)).is_relative_to(real):
                    return f'left {inside}, a link out of the plugin'
            elif not os.access(path, os.R_OK | (os.X_OK if path.is_dir() else 0)):
                return f'left {inside} unreadable'
    return None
