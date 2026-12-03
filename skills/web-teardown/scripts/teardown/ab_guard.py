"""What `ab` refuses: every flag and subcommand of the pinned agent-browser that would leave the run's
browser, its fresh profile or its folder. The lists follow the pinned version's options: check them
when the pin moves.
"""
from __future__ import annotations

import shlex

from . import Refusal

ATTACHES = 'it attaches to another browser or engine, which may hold sign-ins a run must never reach'
PROFILE = 'a run uses its own session and fresh profile, so that it cannot reach any other site the owner is signed in to'
STATE = 'it saves or loads state (cookies, storage, passwords) outside the run'
FOLDER = "the run's files stay in the run's folder"
UNCHECKED = 'it runs commands this check never sees'
PINNED = 'a run uses the pinned tools as installed: see `web-teardown tools`'

FLAGS = {
    **dict.fromkeys(('--cdp', '--cdp-headers', '--auto-connect', '-p', '--provider', '--engine',
                     '--executable-path'), ATTACHES),
    # --args can name another --user-data-dir, and a config file can set any of these
    **dict.fromkeys(('--profile', '--session', '--session-name', '--namespace', '--args', '--config'), PROFILE),
    **dict.fromkeys(('--state', '--restore', '--restore-save', '--restore-check-url', '--restore-check-text',
                     '--restore-check-fn', '--curl'), STATE),
    **dict.fromkeys(('--download-path', '--screenshot-dir'), FOLDER),
}
COMMANDS = {
    'connect': ATTACHES, 'profiles': PROFILE, 'state': STATE, 'auth': STATE,
    'mcp': UNCHECKED, 'chat': UNCHECKED, 'plugin': UNCHECKED, 'install': PINNED, 'upgrade': PINNED,
}
# global flags whose next argument is their value, so it is not the command
VALUED = {'--headers', '--user-agent', '--proxy', '--proxy-bypass', '--init-script', '--enable', '--extension',
          '--color-scheme', '--max-output', '--allowed-domains', '--action-policy', '--confirm-actions',
          '--idle-timeout', '--device', '--screenshot-quality', '--screenshot-format', '--input-mode', '--model',
          '--capture', '--ca-cert'}


def check(args: list[str]) -> None:
    for arg in args:
        flag = arg.split('=', 1)[0]
        if flag in FLAGS:
            refuse(flag, FLAGS[flag])
    at = command_index(args)
    if at is None:
        return
    command = args[at]
    if command in COMMANDS:
        refuse(command, COMMANDS[command])
    if command == 'batch':
        check_batch(args[at + 1:])


def command_index(args: list[str]) -> int | None:
    skip = False
    for at, arg in enumerate(args):
        if skip:
            skip = False
        elif arg in VALUED:
            skip = True
        elif not arg.startswith('-') and arg not in ('true', 'false'):  # a boolean flag's optional value
            return at
    return None


def check_batch(rest: list[str]) -> None:
    items = [arg for arg in rest if not arg.startswith('-')]
    if not items:
        refuse('batch from stdin', 'give its commands as arguments, so that each can be checked')
    for item in items:
        try:
            words = shlex.split(item)
        except ValueError:
            refuse('batch', f'cannot read the item {item!r}')
        check(words)


def refuse(what: str, why: str) -> None:
    raise Refusal(f'`ab` refuses {what}: {why}')
