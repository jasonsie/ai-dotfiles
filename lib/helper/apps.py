"""Where each app reads things, relative to the home folder.

lib/helper/apps.json names the apps the helper knows and, for now, the entry of config/ai-clis.json that holds
each one's paths, so a path is kept in one place while today's installer still reads that file. Ticket #193
turns each entry into the app's whole declaration.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DECLARATIONS = Path(__file__).with_name('apps.json')
REGISTRY = ROOT / 'config/ai-clis.json'


def declarations():
    return json.loads(DECLARATIONS.read_text())


def known():
    return tuple(declarations())


def skill_folder(app):
    """The app's skill folder, relative to the home folder."""
    registry_id = declarations()[app]['registry']
    where = json.loads(REGISTRY.read_text())['clis'][registry_id]['skills']
    return where.removeprefix('~/')
