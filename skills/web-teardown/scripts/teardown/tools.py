"""The pinned tools, in their own folder: install, check, remove. The pins are pins.json beside the scripts."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from . import fingerprints
from .paths import human, size, tools_root

PINS_FILE = Path(__file__).resolve().parent.parent / 'pins.json'
RECEIPT = 'installed.json'
SIZES = {'agent-browser': 'about 20 MB', 'wakaru': 'about 30 MB', 'har-to-openapi': 'about 10 MB'}
BROWSER_NOTE = 'Chrome for Testing, through agent-browser install (about 190 MB download, 380 MB on disk)'
EXECUTABLES = ('Google Chrome for Testing', 'chrome')  # the macOS app's binary; the Linux binary


def pins() -> dict[str, str]:
    return json.loads(PINS_FILE.read_text())['npm']


def receipt() -> dict:
    path = tools_root() / RECEIPT
    return json.loads(path.read_text()) if path.is_file() else {}


def binary(name: str = 'agent-browser') -> Path:
    """A package's command: its .bin link, else the bin its package.json declares (npm links neither
    when two installed packages claim one command, as wakaru and @wakaru/cli do)."""
    link = tools_root() / 'node_modules/.bin' / name
    if link.exists():
        return link
    package = tools_root() / 'node_modules' / name
    try:
        declared = json.loads((package / 'package.json').read_text()).get('bin')
    except (OSError, ValueError):
        return link
    target = declared.get(name) if isinstance(declared, dict) else declared
    return package / target if target else link


def browser_executable() -> Path | None:
    relative = receipt().get('browser_executable')
    return tools_root() / relative if relative else None


def problems() -> list[str]:
    """What keeps the tools from matching their pins; empty when all is well."""
    installed = receipt().get('npm', {})
    found = []
    for name, pin in pins().items():
        if not binary(name).is_file():
            found.append(f'{name} is not installed (pin {pin})')
        elif installed.get(name) != pin:
            found.append(f'{name} {installed.get(name, "of unknown version")} is installed; the pin is {pin}')
    executable = browser_executable()
    if executable is None or not executable.is_file():
        found.append('Chrome for Testing is not installed')
    return found + fingerprints.problems(receipt().get('fingerprints'))


def check() -> int:
    found = problems()
    if not found:
        names = ', '.join(f'{name} {pin}' for name, pin in pins().items())
        print(f'tools ok: {names}, {receipt().get("browser")}, fingerprints {receipt()["fingerprints"][:12]}, '
              f'in {tools_root()}')
        return 0
    for problem in found:
        print(f'missing: {problem}')
    print('Fix: web-teardown tools install')
    return 1


def install(yes: bool) -> int:
    """Install what differs from the pins, after saying what it downloads and getting an OK."""
    if not problems():
        print(f'tools already installed at their pins in {tools_root()}')
        return 0
    installed = receipt().get('npm', {})
    packages = [name for name, pin in pins().items() if installed.get(name) != pin or not binary(name).is_file()]
    executable = browser_executable()
    needs_browser = executable is None or not executable.is_file()
    needs_fingerprints = bool(fingerprints.problems(receipt().get('fingerprints')))
    print('web-teardown tools install will download:')
    for name in packages:
        print(f'  - {name} {pins()[name]} from npm ({SIZES.get(name, "size unknown")})')
    if needs_browser:
        print(f'  - {BROWSER_NOTE}')
    if needs_fingerprints:
        print(f"  - webappanalyzer fingerprints at {fingerprints.pin()['commit'][:12]} from GitHub (about 3 MB)")
    print(f'into {tools_root()}.')
    if not yes and not agreed():
        return 2
    root = tools_root()
    root.mkdir(parents=True, exist_ok=True)
    data = receipt() or {'version': 1, 'npm': {}}
    for name in packages:
        run(['npm', 'install', '--prefix', str(root), f'{name}@{pins()[name]}', '--no-audit', '--no-fund',
             '--loglevel', 'error'])
        data.setdefault('npm', {})[name] = pins()[name]
        write_receipt(data)
    if needs_fingerprints:
        data['fingerprints'] = fingerprints.download(root)
        write_receipt(data)
    if needs_browser:
        data['browser'], data['browser_executable'] = install_browser(root)
        write_receipt(data)
    return check()


def agreed() -> bool:
    """The owner's OK: asked on a terminal; elsewhere the agent relays the question and reruns with --yes."""
    if sys.stdin.isatty():
        if input('Proceed? [y/N] ').strip().lower() in ('y', 'yes'):
            return True
        print('Nothing installed.')
        return False
    print('Nothing installed. Rerun with --yes once the owner agrees.')
    return False


def install_browser(root: Path) -> tuple[str, str]:
    """Chrome for Testing, moved into the tools folder: agent-browser installs it under
    ~/.agent-browser/browsers/ and no setting redirects that. A copy agent-browser already had stays."""
    cache = Path.home() / '.agent-browser'
    browsers = cache / 'browsers'
    existed = {folder: folder.exists() for folder in (cache, browsers)}
    before = {p.name for p in browsers.iterdir()} if browsers.is_dir() else set()
    output = run([str(binary()), 'install'])
    reported = re.search(r'Location:\s*(\S.*)', output)
    source = Path(reported.group(1).strip()) if reported else None
    if source is None or not source.is_dir():
        raise RuntimeError('agent-browser install did not say where it put Chrome for Testing')
    target = root / 'browsers' / source.name
    if target.exists():
        shutil.rmtree(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.name in before:
        shutil.copytree(source, target, symlinks=True)
    else:
        shutil.move(str(source), target)
        for folder in (browsers, cache):  # only the folders this install made, once empty
            if not existed[folder] and folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
    executable = next((p for name in EXECUTABLES for p in sorted(target.rglob(name))
                       if p.is_file() and os.access(p, os.X_OK)), None)
    if executable is None:
        raise RuntimeError(f'no Chrome for Testing executable found in {target}')
    return source.name, str(executable.relative_to(root))


def remove(yes: bool) -> int:
    root = tools_root()
    if not root.exists():
        print('no tools folder to remove')
        return 0
    print(f'web-teardown tools remove deletes {root} ({human(size(root))}).')
    if not yes:
        print('Nothing deleted. Rerun with --yes to delete it.')
        return 2
    shutil.rmtree(root)
    try:
        root.parent.rmdir()
    except OSError:
        pass
    print(f'deleted {root}')
    return 0


def write_receipt(data: dict) -> None:
    (tools_root() / RECEIPT).write_text(json.dumps(data, indent=2) + '\n')


def run(command: list[str]) -> str:
    done = subprocess.run(command, capture_output=True, text=True, timeout=900)
    if done.returncode != 0:
        tail = (done.stderr or done.stdout).strip().splitlines()[-3:]
        raise RuntimeError(f'{Path(command[0]).name} {command[1]} failed: ' + ' / '.join(tail))
    return done.stdout + done.stderr
