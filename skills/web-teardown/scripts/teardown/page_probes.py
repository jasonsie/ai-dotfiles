"""What the run reads from the page as it stands, by evaluating a short script in it."""
from __future__ import annotations

import json
from pathlib import Path

from . import browser

# Copied into an inert document, so the copy loads nothing and adds no request to the step's log.
# What was typed never leaves the page: some frameworks mirror it into the value attribute.
MARKUP = ('/* web-teardown markup */ (() => { const copy = document.implementation.createHTMLDocument("")'
          '.importNode(document.documentElement, true); '
          'for (const field of copy.querySelectorAll("input, textarea, [contenteditable]:not([contenteditable=false])")) { '
          'if (field.tagName === "INPUT") field.removeAttribute("value"); else field.textContent = ""; } '
          'return copy.outerHTML; })()')


# "Sign up" is a newsletter box's wording as often as an account's, so it is read apart and makes no wall.
SIGN_IN_WORDS = r'\b(log ?in|sign ?in)\b'
SIGN_UP_WORDS = r'\b(sign ?up|subscribe|register|create (an )?account)\b'

# A dialog is one the page marks as such, or the fixed layer over a sampled point. A point is blocked
# when the dialog's layer, or an empty backdrop over the whole viewport, is what a click there would hit.
WALL = r"""/* web-teardown wall */ (() => {
  const width = innerWidth, height = innerHeight;
  const points = [[.5, .5], [.1, .2], [.9, .2], [.1, .8], [.9, .8]].map(([x, y]) => document.elementFromPoint(x * width, y * height));
  const fixed = (node) => { let found = null; for (; node && node !== document.body; node = node.parentElement)
    if (getComputedStyle(node).position === 'fixed') found = node; return found; };
  const covers = (node) => { const box = node.getBoundingClientRect(); return Math.max(0, Math.min(box.right, width) - Math.max(box.left, 0))
    * Math.max(0, Math.min(box.bottom, height) - Math.max(box.top, 0)) / (width * height); };
  const shown = (node) => { const style = getComputedStyle(node); return covers(node) > 0 && style.visibility !== 'hidden' && style.opacity !== '0'; };
  const marked = [...document.querySelectorAll('dialog[open], [role=dialog], [role=alertdialog], [aria-modal=true]')];
  const dialogs = [...new Set([...marked, ...points.map(fixed).filter(Boolean)])].filter(shown).slice(0, 10).map((dialog) => {
    const layer = fixed(dialog) || dialog;
    const controls = [...dialog.querySelectorAll('button, a, [role=button]')].map((node) => node.innerText || '');
    return {
      kind: marked.includes(dialog) ? 'dialog' : 'fixed layer',
      password: dialog.querySelectorAll('input[type=password]').length,
      identifier: dialog.querySelectorAll('input[type=email], input[type=tel], input[autocomplete~=username], input[name*=user i], input[name*=email i]').length,
      providers: controls.filter((text) => /(continue|sign ?(in|up)|log ?in) with (google|apple|facebook|microsoft|github|twitter|x\b|line|sso)/i.test(text)).length,
      signs_in: /SIGN_IN_WORDS/i.test(dialog.innerText || ''),
      signs_up: /SIGN_UP_WORDS/i.test(dialog.innerText || ''),
      covers: Math.round(covers(dialog) * 100) / 100,
      points: points.length,
      blocked_points: points.filter((hit) => hit && (layer.contains(hit) || fixed(hit) && covers(hit) > .9 && !hit.textContent.trim())).length,
    };
  });
  const locked = [document.documentElement, document.body].some((node) => node
    && (/hidden|clip/.test(getComputedStyle(node).overflowY) || getComputedStyle(node).position === 'fixed'));
  return {scroll_locked: locked, dialogs};
})()""".replace('SIGN_IN_WORDS', SIGN_IN_WORDS).replace('SIGN_UP_WORDS', SIGN_UP_WORDS)


def evaluate(run: Path, script: str):
    """The script's result; None when the page gave no readable answer."""
    try:
        return json.loads(browser.run(run, ['--json', 'eval', script]).stdout)['data']['result']
    except (ValueError, KeyError, TypeError):
        return None


def save_markup(run: Path, path: Path) -> None:
    found = evaluate(run, MARKUP)
    if isinstance(found, str):
        path.write_text(found)


def save_wall(run: Path, path: Path) -> None:
    found = evaluate(run, WALL)
    if isinstance(found, dict):
        path.write_text(json.dumps(found, indent=1) + '\n')
