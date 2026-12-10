"""The run in a cloud session (#212), which its setup says through two variables; without them nothing here acts.

AI_DOTFILES_CLOUD=1 keeps out the skills config/cloud.json keeps local, a plugin's of the same name too, and each
core feature all of whose skills are among them.

AI_DOTFILES_REPLACE_LINKS names a checkout the old installer linked into the home folder before this run, which it
does until the switch (#213): a link into it, where the run places a file or sets a core link, is taken out for it.
"""
from __future__ import annotations

from dataclasses import replace
import json
import os
from pathlib import Path

CLOUD = 'AI_DOTFILES_CLOUD'
LINKS = 'AI_DOTFILES_REPLACE_LINKS'
LIST = 'config/cloud.json'
LINKED = "in place of the old installer's link"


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


def replaced_link(home, path):
    """The link on the way from `home` to `path` that leads into the checkout named, or None. The first link there
    decides: one leading elsewhere is not the old installer's."""
    checkout = os.environ.get(LINKS)
    if not checkout:
        return None
    current = Path(home)
    for part in Path(path).parts:
        current /= part
        if current.is_symlink():
            return current if current.resolve().is_relative_to(Path(checkout).resolve()) else None
    return None


def relinked(link, was):
    """Put back a link taken out for what the run wrote, over the empty folders left there; False when that fails."""
    try:
        if link.is_dir() and not link.is_symlink():
            for folder, _, _ in os.walk(link, topdown=False):
                os.rmdir(folder)
        link.symlink_to(was)
    except OSError:
        return False
    return True
