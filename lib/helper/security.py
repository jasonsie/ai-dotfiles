"""The pipe's security check (D29): static and offline over one fetched plugin's folder.

It reads files and never runs one, opens no connection, and never follows a link. A hard block skips the plugin;
the counts and the suspicious patterns are shown in the plan and block nothing.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re

# Written by the fetch, or a bundle, beside the fetched items: {plugin name: its tree checksum}.
FETCH_RECORD = 'checksums.json'

INSTALL_SCRIPTS = ('preinstall', 'install', 'postinstall')
# Zero-width and bidirectional controls: text a person cannot see that can change what a model or a shell reads.
INVISIBLE = re.compile('[؜​-‏‪-‮⁠-⁤⁦-⁩﻿]')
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
    return json.loads(record.read_text()) if record.is_file() else {}


def walk(item):
    """(path inside the plugin, path) of every file and link in it; a linked folder is listed, never entered."""
    for folder, folders, files in os.walk(item, followlinks=False):
        for name in sorted(files) + sorted(each for each in folders if Path(folder, each).is_symlink()):
            path = Path(folder, name)
            yield path.relative_to(item).as_posix(), path


def check(item, version, checksum, recorded=None, locked=None):
    """(blocks, notes) for the plugin in `item`, asked for at `version`, whose files have `checksum`.

    `recorded` is the checksum the fetch recorded; `locked` the lock's entry from an earlier run.
    """
    item = Path(item)
    blocks = []
    if recorded is not None and recorded != checksum:
        blocks.append('its files are not the ones the fetch recorded')
    if locked is not None and locked.get('version') == version and locked.get('checksum') != checksum:
        blocks.append(f'its files differ from the ones the lock records for {version}')
    blocks += package_blocks(item, version)
    scripts = hooks = extensions = 0
    notes = []
    for inside, path in walk(item):
        if path.is_symlink():
            if not Path(os.path.realpath(path)).is_relative_to(os.path.realpath(item)):
                blocks.append(f'{inside} is a link out of the plugin')
            continue
        top = inside.split('/')[0]
        hooks += top == 'hooks'
        extensions += top == 'extensions'
        scripts += path.suffix in SCRIPT_SUFFIXES or bool(path.stat().st_mode & 0o111)
        try:
            text = path.read_bytes().decode('utf-8')
        except UnicodeDecodeError:
            continue
        invisible = INVISIBLE.search(text.removeprefix('﻿'))
        if invisible:
            line = text.removeprefix('﻿')[:invisible.start()].count('\n') + 1
            blocks.append(f'{inside}:{line} holds the invisible character U+{ord(invisible.group()):04X}')
        for pattern, meaning in PATTERNS:
            for found in pattern.finditer(text):
                notes.append(f'{inside}:{text[:found.start()].count(chr(10)) + 1}: {meaning}')
    notes.insert(0, f'{scripts} scripts, {hooks} hook files, {extensions} extension files')
    return blocks, notes


def package_blocks(item, version):
    package = item / 'package.json'
    if package.is_symlink() or not package.is_file():
        return ['it has no package.json']
    try:
        manifest = json.loads(package.read_text())
    except ValueError:
        return ['its package.json is not JSON']
    blocks = []
    if manifest.get('version') != version:
        blocks.append(f'its package.json says {manifest.get("version")}, and {version} was asked for')
    scripts = manifest.get('scripts') or {}
    blocks += [f'its package.json declares the install script {name}' for name in INSTALL_SCRIPTS if name in scripts]
    return blocks
