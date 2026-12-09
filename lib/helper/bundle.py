"""The offline bundle's record (#210, D52): what `pack` seals, and what a run from the bundle holds it to.

A bundle is the installer's package with the fetched plugins in plugins/. Beside them are checksums.json (each
plugin's tree checksum, as every fetch records it) and bundle.json (the installer's version and checksum, each
plugin's version), which only `pack` writes: a fetched folder that holds it is a bundle's. The checksums catch an
item that changed after the bundle was made; they do not say who made it.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import apps, security
from .folder import CONFIG, ConfigError, read_config, write_json

RECORD = 'bundle.json'
PLUGINS = 'plugins'
IGNORED = {'.DS_Store'}  # Finder writes one into any folder it shows


def configured(person):
    return read_config(person, tuple(apps.declared()))


def seal(person, fetched, checksum):
    """Write the record over the plugins in `fetched` and the installer around it; `checksum` is run's tree
    checksum."""
    config = configured(person)
    write_json(Path(fetched) / RECORD, {
        'installer': {'version': config.installer_version, 'checksum': installer_checksum(fetched, checksum)},
        PLUGINS: {plugin.name: plugin.version for plugin in config.plugins}})


def installer_checksum(fetched, checksum):
    return checksum(Path(fetched).parent,
                    lambda inside: inside.parts[0] == PLUGINS or inside.name in IGNORED)


def read(fetched):
    """The record in `fetched`, or None: the items are a fetch's, or were placed by hand."""
    record = Path(fetched) / RECORD
    if not record.is_file():
        return None
    try:
        data = json.loads(record.read_text())
        installer, plugins = data['installer'], data[PLUGINS]
        if isinstance(installer['version'], str) and isinstance(installer['checksum'], str) \
                and isinstance(plugins, dict):
            return data
    except (ValueError, KeyError, TypeError):
        pass
    raise ValueError(f'{record} is not a bundle record; make the bundle again')


def check_installer(person, fetched, checksum):
    """Stop a run from a bundle whose installer is not the one sealed, or not the version config.json names."""
    record = read(fetched)
    if record is None:
        return
    named, held = configured(person).installer_version, record['installer']['version']
    if named and named != held:
        raise ConfigError(f'the bundle holds installer {held}; {CONFIG} names {named}: make a new bundle')
    if installer_checksum(fetched, checksum) != record['installer']['checksum']:
        raise ValueError("the bundle's installer differs from the one the bundle records; unpack it again")


def holds(record, plugin):
    """Whether a bundle has `plugin` at the version asked for; any other fetched folder is taken as it is."""
    return record is None or record[PLUGINS].get(plugin.name) == plugin.version


def blocks(version, checksum, recorded, locked):
    """Why a bundle's item is not installed. Asked whatever the pipe holds: a carried item has no fetch to
    vouch for it."""
    unrecorded = ['the bundle records no checksum for it'] if recorded is None else []
    return unrecorded + security.checksum_blocks(version, checksum, recorded, locked)
