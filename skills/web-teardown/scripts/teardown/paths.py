"""Where web-teardown keeps things, all resolved from the home folder at call time."""
from __future__ import annotations

from pathlib import Path

APP = 'web-teardown'


def state_root() -> Path:
    """The private root: run folders, the runs index, the run in progress. Owner-only."""
    return Path.home() / '.local/state' / APP


def tools_root() -> Path:
    """The pinned tools: npm packages, Chrome for Testing, the install receipt."""
    return Path.home() / '.local/share' / APP / 'tools'


def private_folder(path: Path) -> Path:
    """`path` created owner-only, with every folder made below the private root owner-only too."""
    root = state_root()
    missing = [p for p in (path, *path.parents) if not p.exists() and (p == root or root in p.parents)]
    path.mkdir(parents=True, exist_ok=True)
    for folder in missing:
        folder.chmod(0o700)
    return path


def size(path: Path) -> int:
    """Bytes under `path`, symlinks not followed."""
    if path.is_file() or path.is_symlink():
        return path.lstat().st_size
    return sum(p.lstat().st_size for p in path.rglob('*') if p.is_file() and not p.is_symlink())


def human(count: int) -> str:
    for unit in ('B', 'KB', 'MB', 'GB'):
        if count < 1024 or unit == 'GB':
            return f'{count:.0f} {unit}' if unit == 'B' else f'{count:.1f} {unit}'
        count /= 1024
    return f'{count} B'
