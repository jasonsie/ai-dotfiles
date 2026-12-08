"""What the run reads from the page as it stands, by evaluating a short script in it."""
from __future__ import annotations

import json
from pathlib import Path

from . import browser

# Copied into an inert document, so the copy loads nothing and adds no request to the step's log.
# What was typed never leaves the page: some frameworks mirror it into the value attribute.
MARKUP = ('/* web-teardown markup */ (() => { const copy = document.implementation.createHTMLDocument("")'
          '.importNode(document.documentElement, true); '
          'for (const field of copy.querySelectorAll("input, textarea, [contenteditable]")) { '
          'if (field.tagName === "INPUT") field.removeAttribute("value"); else field.textContent = ""; } '
          'return copy.outerHTML; })()')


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
