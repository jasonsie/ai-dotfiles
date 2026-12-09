"""The deferred blocks of one served script, for `inspect code`: each block the file declares with its
triggers and the chunks it loads, and the blocks elsewhere that load this file.

Read from the script roles analyze wrote (anatomy/<page>/scripts.json); a chunk only a journey step
loaded has no roles of its own, but the block that loads it is in the file that declares it.
"""
from __future__ import annotations

from pathlib import Path

from .files import read_json

SHOWN = 12


def lines(run: Path, pages: list[dict], address: str) -> list[str]:
    declared, loaders = [], []
    for page in pages:
        for script in (read_json(run / 'anatomy' / page['page'] / 'scripts.json') or {}).get('scripts', []):
            for block in script.get('deferred', []):
                triggers = ', '.join(block['triggers']) or 'no trigger named in the code'
                if script.get('url') == address:
                    found = (f"  line {block['line']}: {block['how']}; {triggers}; "
                             f"loads {', '.join(block['loads']) or 'no module of its own'}")
                    if found not in declared:
                        declared.append(found)
                elif address in block['loads']:
                    found = f"loaded by a deferred block: {script['name']} line {block['line']} ({triggers})"
                    if found not in loaders:
                        loaders.append(found)
    more = [f'  … {len(declared) - SHOWN} more: scripts.md in the report folder'] if len(declared) > SHOWN else []
    return loaders[:SHOWN] + (['deferred blocks in this file:', *declared[:SHOWN], *more] if declared else [])
