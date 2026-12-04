"""What `ab` refuses: every flag and subcommand of the pinned agent-browser that would leave the run's
browser, its fresh profile or its folder, or hide that it is automated. The lists follow the pinned
version's options: check them when the pin moves, the subcommands that write a file (`output_paths`)
among them.
"""
from __future__ import annotations

import json
from pathlib import Path
import shlex

from . import Refusal

ATTACHES = 'it attaches to another browser or engine, which may hold sign-ins a run must never reach'
PROFILE = 'a run uses its own session and fresh profile, so that it cannot reach any other site the owner is signed in to'
STATE = 'it saves or loads state (cookies, storage, passwords) outside the run'
FOLDER = "the run's files stay in the run's folder"
HIDES = 'a run never hides its automation, and this can change what the site sees of it'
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
    # the run's own recorder is registered through its environment, so no call needs these
    **dict.fromkeys(('--user-agent', '--init-script', '--extension'), HIDES),
}
COMMANDS = {
    'connect': ATTACHES, 'profiles': PROFILE, 'state': STATE, 'auth': STATE,
    'mcp': UNCHECKED, 'chat': UNCHECKED, 'plugin': UNCHECKED, 'install': PINNED, 'upgrade': PINNED,
}
# global flags whose next argument is their value, so it is not the command
VALUED = {'--headers', '--proxy', '--proxy-bypass', '--enable', '--color-scheme', '--max-output',
          '--allowed-domains', '--action-policy', '--confirm-actions', '--idle-timeout', '--device',
          '--screenshot-quality', '--screenshot-format', '--input-mode', '--model', '--capture', '--ca-cert'}
# a command's own flags whose next argument is their value, so it is not an operand
COMMAND_VALUED = {'screenshot': {'--threshold'}, 'record': {'--fps', '--contact-sheet-threshold'},
                  'profiler': {'--categories'}, 'wait': {'--timeout'},
                  'diff': {'-b', '--baseline', '-t', '--threshold', '-s', '--selector'}}
IMAGES = ('.png', '.jpg', '.jpeg', '.webp')
UNNAMED = None  # in place of a path: the command would write to agent-browser's own folder in the home


def check(args: list[str], run: Path) -> None:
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
    if command == 'doctor' and any(arg.split('=', 1)[0] == '--fix' for arg in args):
        refuse('doctor --fix', f'it reinstalls Chrome and purges state, and {PINNED}')
    if command == 'batch':
        check_batch(args[at + 1:], run)
    for value in header_values(args, command, args[at + 1:]):
        if names_user_agent(value):
            refuse('a User-Agent header', HIDES)
    for path in output_paths(command, args[at + 1:]):
        check_path(command, path, run)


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


def header_values(args: list[str], command: str, rest: list[str]) -> list[str]:
    """The extra HTTP headers a call sets, as the JSON written: after `--headers`, or `set headers`."""
    found = []
    for at, word in enumerate(args):
        flag, equals, value = word.partition('=')
        if flag == '--headers':
            found += [value] if equals else args[at + 1:at + 2]
    words = operands(command, rest) if command == 'set' else []
    if words[:1] == ['headers']:
        found += words[1:2]
    return found


def names_user_agent(headers: str) -> bool:
    try:
        parsed = json.loads(headers)
    except ValueError:
        parsed = None
    if isinstance(parsed, dict):
        return any(name.strip().lower() == 'user-agent' for name in parsed)
    return 'user-agent' in headers.lower()  # what this cannot read must not slip through


def output_paths(command: str, rest: list[str]) -> list[str | None]:
    """The files this command writes where its arguments say; UNNAMED for one it is given no path for."""
    words = operands(command, rest)
    if command == 'screenshot':
        return words[1:] if len(words) > 1 else [word for word in words if not is_selector(word)]
    if command == 'pdf':
        return words[:1] or [UNNAMED]
    if command == 'download':
        return words[1:2] or [UNNAMED]
    if command == 'record' and words[:1] in (['start'], ['restart']):
        return words[1:2] or [UNNAMED]
    if command in ('trace', 'profiler') and words[:1] == ['stop']:
        return words[1:2] or [UNNAMED]
    if command == 'network' and words[:2] == ['har', 'stop']:
        return words[2:3] or [UNNAMED]
    if command == 'wait':
        return flag_values(command, rest, '--download')
    if command == 'diff':
        return flag_values(command, rest, '-o', '--output')
    return []


def operands(command: str, rest: list[str]) -> list[str]:
    valued = VALUED | COMMAND_VALUED.get(command, set())
    found, at = [], 0
    while at < len(rest):
        word = rest[at]
        if word == '--':
            return found + rest[at + 1:]
        if not word.startswith('-'):
            found.append(word)
        elif word in valued or rest[at + 1:at + 2] in (['true'], ['false']):
            at += 1
        at += 1
    return found


def is_selector(word: str) -> bool:
    """Whether a screenshot's only operand names an element rather than the file to write; a path
    whenever agent-browser might read it as one.
    """
    if word.startswith(('@', '#')) or word.startswith('.') and not word.startswith(('./', '../')):
        return True
    return '/' not in word and not word.lower().endswith(IMAGES)


def flag_values(command: str, rest: list[str], *flags: str) -> list[str]:
    """The files named for one of these flags: after `=`, else the next operand, since agent-browser
    takes its global flags out before it reads a command's own.
    """
    found = []
    for at, word in enumerate(rest):
        flag, equals, value = word.partition('=')
        if flag in flags:
            found += [value] if equals else operands(command, rest[at + 1:])[:1]
    return found


def check_path(command: str, path: str | None, run: Path) -> None:
    if path is UNNAMED:
        refuse(f'{command} with no path', f"{FOLDER}: name a file by its absolute path inside {run}")
    where = Path(path)
    # a relative path lands in the folder the browser's background process started in, not the caller's
    if not (where.is_absolute() and where.resolve().is_relative_to(run.resolve())):
        refuse(f'{command} writing {path!r}', f"{FOLDER}: give an absolute path inside {run}")


def check_batch(rest: list[str], run: Path) -> None:
    items = [arg for arg in rest if not arg.startswith('-')]
    if not items:
        refuse('batch from stdin', 'give its commands as arguments, so that each can be checked')
    for item in items:
        try:
            words = shlex.split(item)
        except ValueError:
            refuse('batch', f'cannot read the item {item!r}')
        check(words, run)


def refuse(what: str, why: str) -> None:
    raise Refusal(f'`ab` refuses {what}: {why}')
