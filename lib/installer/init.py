"""`init`: a person's folder written from what the machine has (spec #191, #209).

It reads only two kinds of thing: each found app's global rules file, and the files a person writes for an app,
as its declaration's `home` lists them. A settings file, an MCP file, the Claude desktop app's config and anything
else is never read into the folder.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil

from . import apps, core
from .folder import CONFIG, HOME, RULES, ConfigError
from .pipe import DEFAULT

# Kept out of a copied folder: what a tool writes beside a person's files, and what may hold a credential.
SKIPPED_NAMES = {'.git', '.DS_Store'}
SKIPPED_SUFFIXES = ('.log', '.sock', '.pem', '.key')
SECRET_NAMES = ('.env',)


def found_apps(home, path=None):
    """The declared apps on this machine, in declaration order: the command on `path`, or a declared file there."""
    home = Path(home)
    found = []
    for app in apps.declared().values():
        if app.left_alone:
            continue
        files = [where.path for where in app.reads if where.kind in ('rules', 'settings')] + list(app.home)
        if (app.command and shutil.which(app.command, path=path)) or any((home / each).exists() for each in files):
            found.append(app)
    return found


def init(person, home, path=None, source=core.SOURCE):
    """Write config.json and .gitignore from starter/, then rules.md and home/, into `person`; return the report's
    lines."""
    person, home, starter = Path(person), Path(home), Path(source) / 'starter'
    if (person / CONFIG).exists():
        raise ConfigError(f'{CONFIG} is already here; init writes a new folder only')
    package = json.loads((Path(source) / 'package.json').read_text())
    found = found_apps(home, path)
    config = {'installer': {'source': package['repository'], 'version': package['version']},
              'apps': {app.id: {} for app in found}, 'features': list(core.CORE['features']),
              **json.loads((starter / CONFIG).read_text()), 'pipe': list(DEFAULT)}
    copies, report = {}, [f'apps     {", ".join(app.name for app in found) or "none found"}',
                          f'features {", ".join(config["features"])}']
    rules, rule_lines = first_rules(home, found)
    report += rule_lines
    for app in found:
        for each in app.home:
            files = home_files(home, each)
            copies |= files
            if files:
                report.append(f'home     {app.name}: {len(files)} file{"s" if len(files) != 1 else ""} from ~/{each}')
    person.mkdir(parents=True, exist_ok=True)
    (person / CONFIG).write_text(json.dumps(config, indent=2) + '\n')
    # `npm pack` leaves a .gitignore out of a package, so the starter's goes by a plain name.
    shutil.copyfile(starter / 'gitignore', person / '.gitignore')
    if rules is not None:
        (person / RULES).write_bytes(rules)
    for relative, source_file in copies.items():
        target = person / HOME / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source_file, target)
        os.chmod(target, source_file.stat().st_mode & 0o777)
    return report


def first_rules(home, found):
    """(the text for rules.md, the report's lines): the first rules file found, in declaration order; the others
    that differ are named, as a run backs each up and replaces it."""
    texts = []
    for app in found:
        for where in app.reads:
            target = home / where.path
            if where.kind == 'rules' and target.is_file() and where.path not in [path for path, _ in texts]:
                texts.append((where.path, target.read_bytes()))
    if not texts:
        return None, ['rules    no global rules file found; no rules.md written']
    (first, text), others = texts[0], [path for path, data in texts[1:] if data != texts[0][1]]
    lines = [f'rules    rules.md from ~/{first}']
    lines += [f'rules    ~/{other} differs and is left out; the first run backs it up and replaces it'
              for other in others]
    return text, lines


def home_files(home, declared):
    """{path from the home folder: the file} for one declared path: the file itself, or the regular files in the
    folder, without what a tool writes beside them (.git, logs, sockets, links) or what may hold a credential."""
    root = home / declared
    if root.is_symlink() or not root.exists():
        return {}
    if root.is_file():
        return {declared: root}
    files = {}
    for folder, names, filenames in os.walk(root):
        names[:] = sorted(name for name in names
                          if name not in SKIPPED_NAMES and not (Path(folder) / name).is_symlink())
        for name in sorted(filenames):
            file = Path(folder) / name
            if kept(file):
                files[file.relative_to(home).as_posix()] = file
    return files


def kept(file):
    name = file.name
    return (file.is_file() and not file.is_symlink() and name not in SKIPPED_NAMES
            and not name.endswith(SKIPPED_SUFFIXES) and not any(name == secret or name.startswith(secret + '.')
                                                               for secret in SECRET_NAMES))
