"""The deferred blocks of one served script, for `inspect code`: each block the file declares with its
triggers and the chunks it loads, and the blocks elsewhere that load this file.

Read from the script roles analyze wrote: anatomy/<page>/scripts.json for first loads, and
anatomy/steps/<step>/scripts.json for what journey steps loaded.
"""
from __future__ import annotations

from pathlib import Path

from .files import read_json

SHOWN = 12


def lines(run: Path, pages: list[dict], address: str) -> list[str]:
    declared, loaders, listed, stored = [], [], False, 0
    folders = [run / 'anatomy' / page['page'] for page in pages] + sorted((run / 'anatomy/steps').glob('*'))
    for folder in folders:
        for script in (read_json(folder / 'scripts.json') or {}).get('scripts', []):
            if script.get('url') == address:  # the analysis keeps a bounded number of blocks and counts the rest
                stored = max(stored, script.get('deferred_total', len(script.get('deferred', []))))
            for block in script.get('deferred', []):
                triggers = ', '.join(block['triggers']) or 'no trigger named in the code'
                if script.get('url') == address:
                    found = (f"  line {block['line']}: {block['how']}; {triggers}; "
                             f"loads {', '.join(block['loads']) or 'no module of its own'}")
                    listed = listed or folder.parent.name != 'steps'
                    if found not in declared:
                        declared.append(found)
                elif address in block['loads']:
                    found = f"loaded by a deferred block: {script['name']} line {block['line']} ({triggers})"
                    if found not in loaders:
                        loaders.append(found)
    where = ': scripts.md in the report folder' if listed else ', not shown (a step’s scripts have no scripts.md)'
    total = max(len(declared), stored)
    more = [f'  … {total - SHOWN} more{where}'] if total > SHOWN else []
    return loaders[:SHOWN] + (['deferred blocks in this file:', *declared[:SHOWN], *more] if declared else [])
