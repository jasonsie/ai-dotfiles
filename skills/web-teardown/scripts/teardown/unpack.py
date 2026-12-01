"""unpack: one served bundle split into readable modules with wakaru, for a code-level question.

The bundle comes from the capture (the HAR keeps each script's text), so nothing is fetched again.
Both the bundle and wakaru's output stay in the run's private folder: recovered code is the site's,
and the report quotes only short snippets of it, each with its file and line.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess

from . import Refusal, runs, tools
from .paths import private_folder, state_root


def unpack(script: str, run_name: str | None) -> int:
    run = state_root() / 'runs' / run_name if run_name else runs.require_current()
    if not (run / 'run.json').is_file():
        raise Refusal(f'no run named {run_name}')
    text = served(run, script)
    if text is None:
        raise Refusal(f'the capture holds no script at {script}; pick one from the evidence (kind library or api-path)')
    wakaru = tools.binary('wakaru')
    if not wakaru.is_file():
        raise Refusal('wakaru is not installed: run `web-teardown tools install`')
    folder = private_folder(run / 'unpacked' / hashlib.sha1(script.encode()).hexdigest()[:10])
    bundle, out = folder / 'bundle.js', folder / 'modules'
    bundle.write_text(text)
    done = subprocess.run([str(wakaru), str(bundle), '--unpack', '-o', str(out)], capture_output=True, text=True,
                          timeout=600)
    if done.returncode != 0:
        raise RuntimeError('wakaru failed: ' + ((done.stderr or done.stdout).strip().splitlines() or ['?'])[-1])
    (folder / 'source.txt').write_text(script + '\n')
    files = [p for p in out.rglob('*') if p.is_file()] if out.is_dir() else []
    print(f"unpacked {script}: {len(files)} file{'s' if len(files) != 1 else ''} in {out}")
    print('These are the site\'s code: read them here; quote only short snippets, with file and line.')
    return 0


def served(run: Path, script: str) -> str | None:
    for har in sorted((run / 'capture').glob('*/first.har')):
        try:
            entries = json.loads(har.read_text())['log']['entries']
        except (OSError, ValueError, KeyError):
            continue
        for entry in entries:
            if entry['request']['url'] in (script,) or entry['request']['url'].split('?', 1)[0] == script:
                text = entry['response'].get('content', {}).get('text')
                if text:
                    return text
    return None
