#!/usr/bin/env python3
"""Remove the daily-log pass's LaunchAgent this step used to schedule; writes unless --dry-run.

Until daily-log moved to its own plugin (github.com/jasonsie/daily-log-plugin), this step wrote
~/Library/LaunchAgents/com.ai-dotfiles.daily-log-day.plist, which ran `daily-log day --write` at
04:00. The plugin schedules its own now (`daily-log schedule`), and refuses while the old one is
there, so two passes never write one day. Install and uninstall alike boot the old job out and
remove its plist, backed up first; its log stays. Nothing is scheduled.

The old plist is known by its Label and its `ai-dotfiles` key. Anything else at that path (another
file, a symlink, a folder) is left alone and named. launchctl runs only when --home is the
account's home folder by the user database (not $HOME), so a run against another folder (a test, a
trial) never touches launchd.
"""
import os
from pathlib import Path
import plistlib
import pwd
import subprocess
import sys
from xml.parsers.expat import ExpatError

import installer

LABEL = 'com.ai-dotfiles.daily-log-day'
PLIST = f'Library/LaunchAgents/{LABEL}.plist'
MARKER = {'ai-dotfiles': 'daily-log day'}  # a key only this step wrote: how it knows its own plist
BACKUP = 'launchd'  # folder name under installer.STATE


def real_home():
    """The account's home folder from the user database, whatever $HOME says: a run with HOME
    pointed at a test folder must never reach the user's launchd."""
    return Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()


def ours(data):
    """True when `data` is a property list this step wrote: its Label and its marker."""
    try:
        found = plistlib.loads(data)
    except (ValueError, ExpatError):  # not a property list at all
        return False
    return (isinstance(found, dict) and found.get('Label') == LABEL
            and all(found.get(key) == value for key, value in MARKER.items()))


def plan(home):
    """[(path, before, absent)] when the old plist is there; empty when it is not, or when what is
    there is not ours, which is named and left alone."""
    path = home / PLIST
    before = installer.state(path)
    if before == ('absent',):
        return []
    if before[0] != 'file' or not ours(before[1]):
        print(f'launchd: {path} is not the old daily-log pass; left alone')
        return []
    return [(path, before, ('absent',))]


def unload(home):
    """Drop the old job from the user's GUI session. Does nothing unless `home` is the real home
    folder. Returns whether launchctl ran."""
    if home != real_home():
        return False
    target = f'gui/{os.getuid()}/{LABEL}'
    print(f'Run: launchctl bootout {target}')
    subprocess.run(['launchctl', 'bootout', target], capture_output=True)  # not loaded: fine
    return True


def install(home, apply=False, uninstall=False):
    """Boot the old job out and remove its plist, whether installing or uninstalling; the number of
    changes. Off macOS (a cloud session's Linux VM) there is no launchd."""
    if sys.platform != 'darwin':
        print('launchd: not macOS; nothing to remove')
        return 0
    changes = plan(home)
    installer.show(changes, apply)
    if apply and changes:
        unload(home)  # the job goes before its file
        saved = installer.apply(home, changes, backup=BACKUP)
        if saved:
            print(f'Backup: {saved}')
    return len(changes)


SUMMARY = "the old daily-log pass's LaunchAgent, removed (the daily-log plugin schedules its own)"
UNDO = "the old daily-log pass's LaunchAgent"
CLOUD_SKIP = 'launchd: skipped in a cloud session'


def execute(options):
    """The step as lib/install/run.py runs it: the number of changes."""
    return install(options.home, options.apply, options.uninstall)


def main():
    args = installer.parser(__doc__, cli_target=False).parse_args()
    return installer.finish('launchd', lambda: install(args.home, not args.dry_run, args.uninstall))


if __name__ == '__main__':
    sys.exit(main())
