"""A record: one change a run will make, or one finding; the plan is a list of them."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Record:
    """One change the run will make, or one finding. `action` is place (a file), lock (an entry of the lock),
    receipt, remove (a file config.json no longer names: deleted, or restored from `restore`), left (a path the
    receipt lists that is no longer a file the helper wrote, dropped from the receipt and not touched), blocked (a
    plugin skipped, `detail` says why), check (what the security check shows, blocking nothing), skipped (a kind
    an app cannot load), not carried (a part of a plugin the adapter leaves) settings (an app's settings file,
    its keys merged) or mcp (an app's MCP servers, through its commands or its file)."""
    action: str
    path: str
    plugin: str = ''
    detail: str = ''
    data: bytes = field(default=b'', compare=False, repr=False)  # place, settings: what is written, and its mode
    mode: int = field(default=0o644, compare=False, repr=False)
    apps: tuple[str, ...] = ()  # place: the apps that read the file
    backup: str = ''            # place, settings, remove: where the file there now is kept first, from the home folder
    restore: str = ''           # remove: the backup of the person's own file, put back in its place
    steps: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = ()  # mcp: (command, the one taking it back)
    read_back: dict = field(default_factory=dict, compare=False, repr=False)  # mcp: what the app's file then holds
