"""Sign-in walls: a dialog or overlay holding a sign-in form that blocks the page under it.

The check runs in the page, since only a live page knows what a click would hit. It returns kinds and
counts, never the page's text. A form is a password field, a "Continue with <provider>" button, or an
email or user name field beside sign-in wording (so a newsletter box is none); that wording is read
in English only. It blocks when clicks anywhere on screen land on it or its backdrop, or when it is a
dialog over a page taller than the window that cannot scroll. Forms inside frames or shadow roots are
not seen.
"""
from __future__ import annotations

import json

from . import browser

CHECK = r"""/* web-teardown wall */ (() => { try {
  const DIALOG = 'dialog[open], [role=dialog], [role=alertdialog], [aria-modal=true]';
  const WORDS = /\b(log ?[io]n|sign ?in)\b/i;
  const PROVIDER = /\b(continue|sign ?(in|up)|log ?in) with (google|apple|facebook|microsoft|github|email|twitter|x|line|sso)\b/i;
  const FIELDS = { password: 'input[type=password], input[autocomplete=current-password]',
                   email: 'input[type=email], input[autocomplete~=username], input[autocomplete~=email]' };
  const shown = (el) => { const box = el.getBoundingClientRect(), style = getComputedStyle(el);
    return box.width > 0 && box.height > 0 && style.visibility !== 'hidden' && Number(style.opacity) > 0; };
  const providers = (root) => [...root.querySelectorAll('button, a, [role=button]')]
    .filter((el) => shown(el) && PROVIDER.test(el.innerText || el.getAttribute('aria-label') || ''));
  const holder = (el) => {
    const dialog = el.closest(DIALOG);
    if (dialog) return dialog;
    let fixed = null;
    for (let at = el; at && at !== document.body && at !== document.documentElement; at = at.parentElement)
      if (getComputedStyle(at).position === 'fixed') fixed = at;
    return fixed;
  };
  const marks = [...document.querySelectorAll(FIELDS.password + ', ' + FIELDS.email)].filter(shown).concat(providers(document));
  const holders = [...new Set(marks.map(holder).filter((el) => el && shown(el)))];
  const root = document.documentElement, body = document.body;
  const still = [root, body].some((el) => /hidden|clip/.test(getComputedStyle(el).overflowY)) || getComputedStyle(body).position === 'fixed';
  const locked = still && root.scrollHeight > innerHeight * 1.1;
  const backdrop = (hit, over) => {
    for (let at = hit; at && at !== body && at !== root; at = at.parentElement) {
      const box = at.getBoundingClientRect(), position = getComputedStyle(at).position;
      if ((position === 'fixed' || position === 'absolute') && box.width >= innerWidth * 0.9 && box.height >= innerHeight * 0.9
          && (at.contains(over) || (at.parentElement.contains(over) && !at.textContent.trim()))) return true;
    }
    return false;
  };
  const intercepts = (over) => {
    if (over.matches(':modal')) return true;
    let blocked = 0;
    for (let column = 0; column < 5; column++) for (let row = 0; row < 5; row++) {
      const hit = document.elementFromPoint(innerWidth * (column + 0.5) / 5, innerHeight * (row + 0.5) / 5);
      if (hit && (over.contains(hit) || backdrop(hit, over))) blocked++;
    }
    return blocked >= 23;
  };
  for (const over of holders) {
    const count = (kind) => [...over.querySelectorAll(FIELDS[kind])].filter(shown).length;
    const password = count('password'), email = count('email'), provider = providers(over).length;
    if (!(password || provider || (email && WORDS.test(over.innerText)))) continue;
    const dialog = over.matches(DIALOG);
    const clicks = intercepts(over);
    if (!(clicks || (dialog && locked))) continue;
    const role = over.getAttribute('role');
    return { container: over.localName === 'dialog' ? 'dialog' : role === 'dialog' || role === 'alertdialog' ? 'role=' + role
               : dialog ? 'aria-modal' : 'fixed overlay',
             password, email, provider, scroll_locked: locked, clicks_intercepted: clicks };
  }
  return null;
} catch (e) { return null; } })()"""


def check(run) -> dict | None:
    """The wall up on the page now, if any."""
    try:
        found = json.loads(browser.run(run, ['--json', 'eval', CHECK]).stdout)['data']['result']
    except (ValueError, KeyError, TypeError):
        return None
    return found if isinstance(found, dict) and 'container' in found else None


def blocking(found: dict) -> str:
    return ', '.join(words for key, words in (('scroll_locked', 'scroll locked'),
                                              ('clicks_intercepted', 'clicks intercepted')) if found.get(key))


def flags(found: dict) -> dict:
    counted = {words: int(found.get(key) or 0) for key, words in
               (('password', 'password fields'), ('email', 'email fields'), ('provider', 'provider buttons'))}
    container = found.get('container')
    return {'container': container if container in ('dialog', 'role=dialog', 'role=alertdialog', 'aria-modal') else 'fixed overlay',
            **counted, 'scroll locked': bool(found.get('scroll_locked')),
            'clicks intercepted': bool(found.get('clicks_intercepted'))}
