"""The pipe's security check (D29): static and offline over one fetched plugin's folder.

It reads files and never runs one, opens no connection, and never follows a link. A hard block skips the plugin;
the counts and the suspicious patterns are shown in the plan and block nothing.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import unicodedata

# Written by the fetch, or a bundle, beside the fetched items: {plugin name: its tree checksum}.
FETCH_RECORD = 'checksums.json'

INSTALL_SCRIPTS = ('preinstall', 'install', 'postinstall')
BOM = '\ufeff'
JOINER = '\u200d'
VARIATION = '️'
# Zero-width and bidirectional controls: text a person cannot see that can change what a model or a shell reads.
INVISIBLE = re.compile('[\\u061c\\u200b-\\u200f\\u202a-\\u202e\\u2060-\\u2064\\u2066-\\u2069\\ufeff]')
SCRIPT_SUFFIXES = {'.sh', '.bash', '.zsh', '.py', '.js', '.mjs', '.cjs', '.ts', '.mts', '.cts', '.rb', '.pl'}
SHELL = r'(?:sudo\s+)?(?:ba|z|da)?sh\b'
PATTERNS = (
    (re.compile(rf'\b(?:curl|wget)\b[^\n|]*\|\s*{SHELL}'), 'a download piped into a shell'),
    (re.compile(r'\b(?:eval|(?:ba|z)?sh\s+-c)\s+["\']?\$\((?:curl|wget)\b'), 'a download run by a shell'),
    (re.compile(rf'base64\s+(?:-d|--decode)\b[^\n|]*\|\s*{SHELL}'), 'decoded text piped into a shell'),
)


def recorded_checksums(fetched):
    """{plugin name: checksum} the fetch recorded; empty when there is no record (items placed by hand)."""
    record = Path(fetched) / FETCH_RECORD
    if not record.is_file():
        return {}
    try:
        checksums = json.loads(record.read_text())
    except ValueError:
        checksums = None
    if not isinstance(checksums, dict):
        raise ValueError(f'{record} is not a record of checksums: {{"<plugin name>": "sha256-tree:…"}}')
    return checksums


def check(item, version, checksum, recorded=None, locked=None):
    """(blocks, notes) for the plugin in `item`, asked for at `version`, whose files have `checksum`: the reasons
    it is blocked, none when it passes, and the lines the plan shows either way.

    `recorded` is the checksum the fetch recorded; `locked` the lock's entry from an earlier run.
    """
    item = Path(item)
    blocks = checksum_blocks(version, checksum, recorded, locked) + package_blocks(item, version)
    notes, counts = [], {'scripts': 0, 'hook files': 0, 'extension files': 0}
    for inside, path in walk(item):
        if path.is_symlink():
            if not Path(os.path.realpath(path)).is_relative_to(os.path.realpath(item)):
                blocks.append(f'{inside} is a link out of the plugin')
            continue
        top = inside.split('/')[0]
        counts['hook files'] += top == 'hooks'
        counts['extension files'] += top == 'extensions'
        counts['scripts'] += path.suffix in SCRIPT_SUFFIXES or bool(path.stat().st_mode & 0o111)
        try:
            text = path.read_bytes().decode('utf-8').removeprefix(BOM)
        except UnicodeDecodeError:
            continue
        blocks += [f'{inside}:{line_of(text, at)} holds the invisible character U+{ord(text[at]):04X}'
                   for at in invisible_at(text)[:1]]
        notes += [f'{inside}:{line_of(text, found.start())}: {meaning}'
                  for pattern, meaning in PATTERNS for found in pattern.finditer(text)]
    return blocks, [', '.join(f'{count} {kind}' for kind, count in counts.items()), *notes]


def walk(item):
    """(path inside the plugin, path) of every file and link in it; a linked folder is listed, never entered."""
    for folder, folders, files in os.walk(item, followlinks=False):
        for name in sorted(files) + sorted(each for each in folders if Path(folder, each).is_symlink()):
            path = Path(folder, name)
            yield path.relative_to(item).as_posix(), path


def checksum_blocks(version, checksum, recorded, locked):
    blocks = []
    if recorded is not None and recorded != checksum:
        blocks.append('its files are not the ones the fetch recorded')
    if locked is not None and locked.get('version') == version and locked.get('checksum') != checksum:
        blocks.append(f'its files differ from the ones the lock records for {version}')
    return blocks


def package_blocks(item, version):
    package = item / 'package.json'
    if package.is_symlink() or not package.is_file():
        return ['it has no package.json']
    try:
        manifest = json.loads(package.read_text())
    except ValueError:
        manifest = None
    if not isinstance(manifest, dict) or not isinstance(manifest.get('scripts', {}), dict):
        return ['its package.json is not a package manifest']
    blocks = []
    if manifest.get('version') != version:
        blocks.append(f'its package.json says {manifest.get("version")}, and {version} was asked for')
    blocks += [f'its package.json declares the install script {name}'
               for name in INSTALL_SCRIPTS if name in manifest.get('scripts', {})]
    return blocks


def invisible_at(text):
    """Offsets of the invisible characters in `text`, but for the joiner inside an emoji sequence."""
    return [found.start() for found in INVISIBLE.finditer(text) if not in_emoji(text, found.start())]


def in_emoji(text, at):
    if text[at] != JOINER or at == 0 or at + 1 == len(text):
        return False
    before, after = text[at - 1], text[at + 1]
    return unicodedata.category(after) == 'So' and (before == VARIATION or unicodedata.category(before) in ('So', 'Sk'))


def line_of(text, offset):
    return text.count('\n', 0, offset) + 1
