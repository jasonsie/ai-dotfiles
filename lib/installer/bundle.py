"""The offline bundle's record (#210, D52): what `pack` seals, and what a run from the bundle holds it to.

A bundle is one folder: the installer's package with the fetched plugins in plugins/. Beside them are
checksums.json (each plugin's tree checksum, as every fetch records it) and bundle.json (the installer's version and
each of its files' checksums, each plugin's version), which only `pack` writes: a fetched folder that holds it is a bundle's. The checksums catch an
item that changed after the bundle was made; they do not say who made it. A folder without bundle.json is run only
when npx has just fetched it.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import apps, security
from .folder import CONFIG, ConfigError, read_config, write_json

RECORD = 'bundle.json'
# bin/ai-dotfiles.js names here the temporary folder it fetched into: the one place with no record to check. It is a
# variable, not an option, so an installer of another version ignores it.
FETCHED_BY_NPX = 'AI_DOTFILES_FETCHED'
PLUGINS = 'plugins'
IGNORED = {'.DS_Store'}  # Finder writes one into any folder it shows


def configured(person):
    return read_config(person, tuple(apps.declared()))


def seal(person, fetched, checksum):
    """Write the record over the plugins in `fetched` and the installer around it; `checksum` is run's file
    checksum."""
    config = configured(person)
    write_json(Path(fetched) / RECORD, {
        'installer': {'version': config.installer_version, 'files': installer_files(fetched, checksum)},
        PLUGINS: {plugin.name: plugin.version for plugin in config.plugins}})


def installer_files(fetched, checksum):
    """{path: checksum} of the installer's files: all in the bundle's own folder but plugins/."""
    folder, files = Path(fetched).parent, {}
    for path in folder.rglob('*'):
        inside = path.relative_to(folder)
        if inside.parts[0] == PLUGINS or inside.name in IGNORED:
            continue
        if path.is_symlink():
            files[inside.as_posix()] = checksum(b'link:' + os.readlink(path).encode())
        elif path.is_file():
            files[inside.as_posix()] = checksum(path.read_bytes())
    return files


def read(fetched):
    """The record in `fetched`, or None: the items are a fetch's, or were placed by hand."""
    record = Path(fetched) / RECORD
    if not record.is_file():
        return None
    try:
        data = json.loads(record.read_text())
        installer, plugins = data['installer'], data[PLUGINS]
        if isinstance(installer['version'], str) and isinstance(installer['files'], dict) \
                and isinstance(plugins, dict):
            return data
    except (ValueError, KeyError, TypeError):
        pass
    raise ValueError(f'{record} is not a bundle record; make the bundle again')


def check_installer(person, fetched, checksum, by_npx):
    """Stop a run whose items cannot be checked, or whose installer is not the one sealed, or not the version
    config.json names. `by_npx` is the folder npx says it has just fetched, or None."""
    record = read(fetched)
    if record is None:
        if by_npx and Path(by_npx).resolve() == Path(fetched).parent.resolve():
            return
        raise ValueError(f'{Path(fetched) / RECORD} is missing, so nothing here can be checked; unpack the bundle '
                         'again, or run npx github:jasonsie/ai-dotfiles#v<installer version in config.json>')
    named, held = configured(person).installer_version, record['installer']['version']
    if named and named != held:
        raise ConfigError(f'the bundle holds installer {held}; {CONFIG} names {named}: make a new bundle')
    sealed, found = record['installer']['files'], installer_files(fetched, checksum)
    for path in sorted(sealed.keys() | found.keys()):
        if sealed.get(path) != found.get(path):
            how = 'extra' if path not in sealed else 'missing' if path not in found else 'changed'
            raise ValueError(f"the bundle's installer differs from the one the bundle records: {path} is {how}; "
                             'delete the unpacked folder and unpack it again')


def holds(record, plugin):
    """Whether a bundle has `plugin` at the version asked for; any other fetched folder is taken as it is."""
    return record is None or record[PLUGINS].get(plugin.name) == plugin.version


def blocks(version, checksum, recorded, locked):
    """Why a bundle's item is not installed. Asked whatever the pipe holds: a carried item has no fetch to
    vouch for it."""
    unrecorded = ['the bundle records no checksum for it'] if recorded is None else []
    return unrecorded + security.checksum_blocks(version, checksum, recorded, locked)
