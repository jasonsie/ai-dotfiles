"""The run in a cloud session (#212), which its setup says through AI_DOTFILES_CLOUD=1; without it nothing here
acts. It keeps out the skills config/cloud.json keeps local, a plugin's of the same name too, and each
core feature all of whose skills are among them.
"""
from __future__ import annotations

from dataclasses import replace
import json
import os
from pathlib import Path

CLOUD = 'AI_DOTFILES_CLOUD'
LIST = 'config/cloud.json'


def local_only(source):
    """The names of the skills a cloud session leaves out; none anywhere else."""
    if os.environ.get(CLOUD) != '1':
        return frozenset()
    return frozenset(json.loads((Path(source) / LIST).read_text())['local_only'])


def narrowed(config, local, features):
    """(`config` without the features a cloud session cannot use, their names); `features` is core.json's."""
    def left(name):
        skills = [Path(skill).name for skill in features.get(name, {}).get('skills', [])]
        return bool(skills) and set(skills) <= local

    out = tuple(name for name in config.features if left(name))
    return replace(config, features=tuple(name for name in config.features if name not in out)), out
