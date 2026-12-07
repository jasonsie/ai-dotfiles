"""The person's own pipe steps (#198, D37): scripts under nodes/ in their folder, named in config.json's `pipe`
between the core's steps, `security-check` and `adapter`.

Each step works on a temporary copy of a plugin, made while the plan is made; the adapter reads that copy, and
only apply, after the plan and the wait, writes into the tools' folders. A script is any executable: it gets the
copy's folder as its one argument; exit 0 passes the plugin on, anything else skips it with the script's last line
of output as the reason. The security check cannot vet a person's script, and a plugin never brings one.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import subprocess

CHECK = 'security-check'
ADAPTER = 'adapter'
DEFAULT = (CHECK, ADAPTER)
NODES = 'nodes'


def is_script(step):
    return step not in DEFAULT


def signature(person, steps):
    """The pipe as the receipt keeps it: each step, a script with the checksum of its bytes, so a changed script
    adapts every plugin again."""
    return [f'{step} sha256:{hashlib.sha256((Path(person) / step).read_bytes()).hexdigest()}' if is_script(step)
            else step for step in steps]


def run_script(person, step, copy):
    """None when the script at `step` passes the plugin in `copy`, else the reason it skips it."""
    try:
        done = subprocess.run([str(Path(person) / step), str(copy)], cwd=Path(copy).parent, capture_output=True,
                              text=True, errors='replace', stdin=subprocess.DEVNULL)
    except OSError as error:
        return f'{step}: not run ({error.strerror})'
    if done.returncode == 0:
        return None
    said = [line.strip() for line in done.stdout.splitlines() if line.strip()] or \
        [line.strip() for line in done.stderr.splitlines() if line.strip()]
    return f'{step}: {said[-1] if said else f"exit {done.returncode}"}'
