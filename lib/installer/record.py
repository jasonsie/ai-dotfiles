"""A record: one change a run will make, or one finding; the plan is a list of them."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import NamedTuple


class Step(NamedTuple):
    """A command an mcp record runs, and the command that takes it back when the run fails later."""
    run: tuple[str, ...]
    undo: tuple[str, ...]


class Check(NamedTuple):
    """What an app's MCP file holds once its command ran: the server's entry, or None for a removal."""
    format: str
    key: str
    name: str
    entry: dict | None


@dataclass(frozen=True)
class Record:
    """One change the run will make, or one finding. `action` is place (a file), lock (an entry of the lock),
    receipt, remove (a file config.json no longer names: deleted, or restored from `restore`), left (a path the
    receipt lists that is no longer a file the installer wrote, dropped from the receipt and not touched), blocked (a
    plugin skipped, or a file or path left as it is; `detail` says why), not
    fetched (a plugin named and not among the fetched items), check (what the security check or the core shows,
    blocking nothing), step (a pipe step of the person's, or the check left out),
    skipped (a kind an app cannot load), shadowed (a plugin's item another holds the name of), not carried (a part
    of a plugin the adapter leaves), settings (an app's settings file, its keys merged), mcp (an app's MCP servers,
    through its commands or its file), core (the core's folder), link (a link into it) or hooks (an app's hook
    file, its door entries)."""
    action: str
    path: str
    plugin: str = ''
    detail: str = ''
    data: bytes = field(default=b'', compare=False, repr=False)  # place, settings: what is written, and its mode
    mode: int = field(default=0o644, compare=False, repr=False)
    apps: tuple[str, ...] = ()  # place: the apps that read the file
    backup: str = ''            # place, settings, remove: where the file there now is kept first, from the home folder
    restore: str = ''           # remove: the backup of the person's own file, put back in its place
    steps: tuple[Step, ...] = ()  # mcp: the app's commands, in order
    read_back: Check | None = field(default=None, compare=False, repr=False)  # mcp: checked after the commands
