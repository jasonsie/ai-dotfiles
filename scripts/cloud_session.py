#!/usr/bin/env python3
"""What a cloud session gets at start, from two SessionStart hooks.

`cloud_session.py start` is this repo's own, for a session on it. `cloud_session.py folder` serves every
repo: scripts/cloud/setup.sh puts it in the VM's ~/.claude/settings.json (`cloud_session.py register`).
It is a hook, not a step of the setup script, because the setup script does not see the environment's
variables. With AI_DOTFILES_FOLDER set to the git URL of a person's folder, it clones that to
$AI_DOTFILES_FOLDER_DIR (/opt/ai-dotfiles-folder; a clone already there is used again) and runs
`npx` on this checkout in it, the command `npx ai-dotfiles` names, with no terminal. The session gets
the folder's rules.md as context and reloadSkills; a failure is said to the person and to Claude, and so
is an unset AI_DOTFILES_FOLDER. The output is in <folder dir>.log. A user name or password in the address
is taken out of the reply and the log; for an http(s) address, out of the clone's remote as well.

A cloud session runs on a fresh VM that reads only the clone, so what a Mac has never reaches it;
rules, settings and skills come from the person's folder, through `folder`. In a cloud session
(CLAUDE_CODE_REMOTE=true), `start` puts this repo's scripts/ first on the PATH of the commands Claude
runs, through the file CLAUDE_ENV_FILE names, once, so `ai-dotfiles` is the clone's own.
Anywhere else `start` and `folder` do nothing. The repo is the session's project folder,
CLAUDE_PROJECT_DIR (this script's repo when that is unset).

.claude/settings.json runs it only when CLAUDE_CODE_REMOTE is true, so a Mac session never
starts Python for it. It fails open and says so: a failure becomes context naming what is missing,
and the exit is always 0. It builds Claude Code's hookSpecificOutput
itself: scripts/agent_hooks.py has no SessionStart kind, and a cloud session is always Claude
Code. Standard library only; reads no network.
"""
import contextlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys

CHECKOUT = Path(__file__).resolve().parents[1]
FOLDER, FOLDER_DIR = 'AI_DOTFILES_FOLDER', 'AI_DOTFILES_FOLDER_DIR'
HOOK_TIMEOUT = 600  # seconds the hook may take; the clone and the command stop short of it
CLONE_TIMEOUT, RUN_TIMEOUT = 120, 420
STOP_WAIT = 5  # between TERM and KILL; both timeouts and both waits fit in HOOK_TIMEOUT
CONTEXT_LIMIT = 8000  # a hook's context is cut at 10,000 characters


def project():
    return Path(os.environ.get('CLAUDE_PROJECT_DIR') or CHECKOUT)


def put_on_path(env_file, scripts):
    """Append the line that puts `scripts` first on PATH to the session's env file, once."""
    env = Path(env_file)
    line = f'export PATH={shlex.quote(str(scripts))}:"$PATH"\n'
    if env.is_file() and line in env.read_text():
        return
    with env.open('a') as out:
        out.write(line)


def start():
    """The SessionStart reply for a cloud session whose PATH could not be set; None otherwise."""
    if os.environ.get('CLAUDE_CODE_REMOTE') != 'true':
        return None
    root = project()
    try:
        env_file = os.environ.get('CLAUDE_ENV_FILE')
        if not env_file:
            raise OSError('CLAUDE_ENV_FILE is not set')
        put_on_path(env_file, root / 'scripts')
    except OSError as error:
        return {'hookEventName': 'SessionStart', 'additionalContext':
                f'scripts/ is not on PATH ({error}); run ai-dotfiles as {root / "scripts/ai-dotfiles"}.'}
    return None


def register():
    """Put the `folder` hook in the VM's user settings, once, keeping what is there; the exit code."""
    if os.environ.get('CLAUDE_CODE_REMOTE') != 'true':
        print('cloud_session.py register: not a cloud session (CLAUDE_CODE_REMOTE is not true), so the hook is not '
              'added to this machine\'s ~/.claude/settings.json', file=sys.stderr)
        return 1
    settings = Path.home() / '.claude/settings.json'
    data = json.loads(settings.read_text()) if settings.is_file() else {}
    command = f'python3 {shlex.quote(str(CHECKOUT / "scripts/cloud_session.py"))} folder'
    groups = data.setdefault('hooks', {}).setdefault('SessionStart', [])
    if any(hook.get('command') == command for group in groups for hook in group.get('hooks', [])):
        return 0
    groups.append({'matcher': 'startup|resume',
                   'hooks': [{'type': 'command', 'command': command, 'timeout': HOOK_TIMEOUT}]})
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
    return 0


def signal_group(group, number):
    # Already gone: Linux says no such process; macOS says not permitted when only an unreaped one is left.
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(group, number)


def finished(command, log, timeout, **options):
    """Whether `command` ended with 0 in time. It gets no terminal and no input, so nothing in it can wait for a
    person, and its output goes to `log`."""
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
                               **options)
    try:
        return process.wait(timeout) == 0
    except subprocess.TimeoutExpired:
        signal_group(process.pid, signal.SIGTERM)
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(STOP_WAIT)
        signal_group(process.pid, signal.SIGKILL)  # children may outlive the command
        process.wait()
        print(f'ai-dotfiles: stopped after {timeout} seconds', file=log, flush=True)
        return False


def why(log):
    """The line of the log that says what failed: the command's own, else the last."""
    lines = [line for line in log.read_text(errors='replace').splitlines() if line.strip()]
    own = [line for line in lines if line.startswith(('ai-dotfiles:', 'fatal:'))]
    return (own or lines or ['no output'])[-1]


def address_without_login(url, greedy=True):
    """`url` with no user name or password. `greedy`: up to the last @, as a password may hold one, or a slash (for
    text that is only shown). Not: up to the first slash, as git writes a password percent-encoded and a path may
    hold an @. With no scheme it is ssh's user@host:path."""
    if '://' not in url:
        return re.sub(r'^[^/]*@', '', url)
    return re.sub(r'(?<=://).*@' if greedy else r'(?<=://)[^/]*@', '', url)


def without_login(text, url):
    """`text` with no user name or password in an address; `url` is the folder's, as the variable gives it."""
    if url:
        text = text.replace(url, address_without_login(url))
    return re.sub(r'(?<=://)[^/\s\'"]*@', '', text)


def set_up(url, folder, log):
    """Clone the person's folder and run the command in it; the one line of what failed, or '' and the plan."""
    env = {**os.environ, 'GIT_TERMINAL_PROMPT': '0', 'AI_DOTFILES_CLOUD': '1'}
    folder.parent.mkdir(parents=True, exist_ok=True)
    with log.open('w') as out:
        if not (folder / '.git').is_dir():
            clone = ['git', 'clone', '--quiet', '--depth', '1', '--', url, str(folder)]
            there = folder.exists()
            if not finished(clone, out, CLONE_TIMEOUT, env=env):
                if not there:  # a half clone would be used again at the next start
                    shutil.rmtree(folder, ignore_errors=True)
                return f'could not clone {url}: {why(log)}'
        # git keeps the address as given in .git/config, and nothing here pulls from it again; a clone left by an
        # earlier start loses its login too. Only http(s): an ssh:// user is a name, not a secret.
        # What the clone holds is read from it, not taken from the variable: an old clone may hold another address.
        origin = subprocess.run(['git', '-C', str(folder), 'remote', 'get-url', 'origin'], capture_output=True,
                                text=True, env=env).stdout.strip()
        bare = address_without_login(origin, greedy=False)
        if re.match(r'https?://', origin) and bare != origin and not finished(
                ['git', '-C', str(folder), 'remote', 'set-url', 'origin', bare], out, CLONE_TIMEOUT, env=env):
            print("ai-dotfiles: could not take the login out of the clone's remote address", file=out, flush=True)
        # The checkout, not the name: this runs as root, and the registry's `ai-dotfiles` is not ours until released.
        if not finished(['npx', '--yes', str(CHECKOUT)], out, RUN_TIMEOUT, env=env, cwd=folder):
            return why(log)
    return ''


def folder_setup():
    """The `folder` hook's output; None off the cloud."""
    if os.environ.get('CLAUDE_CODE_REMOTE') != 'true':
        return None
    context = {'hookEventName': 'SessionStart'}
    url = os.environ.get(FOLDER, '').strip()
    if not url:
        message = (f'ai-dotfiles: {FOLDER} is not set, so no rules, settings or skills come from your folder; set '
                   f"{FOLDER}=<git URL of your folder> in the cloud environment's variables.")
        return {'systemMessage': message, 'hookSpecificOutput': {**context, 'additionalContext': message}}
    folder = Path(os.environ.get(FOLDER_DIR) or '/opt/ai-dotfiles-folder')
    log = Path(f'{folder}.log')
    try:
        failed = set_up(url, folder, log)
    except OSError as error:
        failed = str(error)
    finally:  # git writes the address into the log itself; every handle on it is closed by now
        if log.is_file():
            log.write_text(without_login(log.read_text(errors='replace'), url))
    failed = without_login(failed, url)
    if failed:
        message = (f"ai-dotfiles: your folder's setup failed: {failed}. The session goes on; your rules, settings, "
                   f'skills and commit gate may be missing. Log: {log}')
        return {'systemMessage': message, 'hookSpecificOutput': {**context, 'additionalContext': message}}
    skipped = [line for line in log.read_text(errors='replace').splitlines()
               if line.startswith(('blocked ', 'not fetched'))]
    text = f"ai-dotfiles set up this session from the person's folder, {folder}. Log: {log}"
    rules = folder / 'rules.md'
    if rules.is_file():
        text += ('\n\nThese are their global rules (rules.md), now ~/.claude/CLAUDE.md. Follow them in this '
                 f'session.\n\n{rules.read_text(errors="replace").strip()[:CONTEXT_LIMIT]}')
    output = {'hookSpecificOutput': {**context, 'additionalContext': text, 'reloadSkills': True}}
    if skipped:
        output['systemMessage'] = 'ai-dotfiles: ' + '; '.join(skipped)
    return output


def start_output():
    reply = start()
    return {'hookSpecificOutput': reply} if reply else None


HOOKS = {'start': start_output, 'folder': folder_setup}


def main(argv):
    if argv[1:] == ['register']:  # a setup step, not a hook: it fails when it cannot write
        return register()
    if len(argv) != 2 or argv[1] not in HOOKS:
        print('usage: cloud_session.py start|folder|register', file=sys.stderr)
        return 0
    try:
        output = HOOKS[argv[1]]()
    except Exception as error:  # never fail a session over its context; say what broke
        broke = without_login(repr(error), os.environ.get(FOLDER, '').strip())
        output = {'hookSpecificOutput': {'hookEventName': 'SessionStart',
                                         'additionalContext': f'scripts/cloud_session.py failed: {broke}'}}
    if output:
        try:
            print(json.dumps(output))
        except Exception:
            pass
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
