"""The keyboard pass (`capture --keyboard`): a fixed number of Tab presses on a freshly opened page,
noting what holds the focus after each, and what that shows of the order and of focus traps.

A stop is an element's kind (tag, input type, role, id or first class, else a link's address),
whether it has a name and whether it shows; never its text or value. A signed-in run keeps no id,
class or address either.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import browser, code_window, redact

PRESSES = 40
STOPS_LISTED = 20
STUCK = 3  # presses in a row on one element before Tab counts as not moving it
PAGE = 'the page itself'
WIDTH = 80  # characters of one stop's description
FOCUS = (
    '/* web-teardown focus */ (() => { const keys = window.__teardownKeys || (window.__teardownKeys = new Map()); '
    'let el = document.activeElement; while (el && el.shadowRoot && el.shadowRoot.activeElement) '
    'el = el.shadowRoot.activeElement; const shown = (e) => e.getClientRects().length > 0 '
    '&& getComputedStyle(e).visibility !== "hidden"; const tabbable = [...document.querySelectorAll("a[href], '
    'area[href], button, input, select, textarea, iframe, summary, [tabindex], [contenteditable=true], audio[controls], '
    'video[controls]")].filter(e => e.tabIndex >= 0 && !e.disabled && !e.closest("[inert]") && shown(e)).length; '
    'if (!el || el === document.body || el === document.documentElement) return {key: 0, tabbable}; '
    'if (!keys.has(el)) keys.set(el, keys.size + 1); const box = el.getBoundingClientRect(); '
    'const named = el.getAttribute("aria-label") || el.getAttribute("aria-labelledby") || el.getAttribute("title") '
    '|| el.getAttribute("alt") || (el.labels && el.labels.length) || el.textContent.trim() '
    '|| (["submit", "button", "reset"].includes(el.type) && el.value); '
    'return {key: keys.get(el), tabbable, tag: el.localName, role: el.getAttribute("role"), '
    'type: el.localName === "input" ? el.type : null, id: el.id || null, class: el.classList[0] || null, '
    'href: el.localName === "a" ? el.getAttribute("href") : null, '
    'named: Boolean(named), seen: box.width > 0 && box.height > 0 && getComputedStyle(el).opacity !== "0", '
    'dialog: Boolean(el.closest("dialog, [role=dialog], [role=alertdialog], [aria-modal=true]")), '
    'frame: el.localName === "iframe"}; })()')


def walk(run: Path, folder: Path, url: str, signed_in: bool) -> list[str]:
    """Press Tab through the page, freshly opened so the focus starts at its top; keyboard.json."""
    browser.run(run, ['open', url], timeout=120)
    browser.run(run, ['wait', '--load', 'networkidle'], timeout=45)
    stops, problems = [], []
    for press in range(1, PRESSES + 1):
        browser.run(run, ['press', 'Tab'])
        try:
            stop = json.loads(browser.run(run, ['--json', 'eval', FOCUS]).stdout)['data']['result']
            stop['key']
        except (ValueError, KeyError, TypeError):
            problems.append(f'the keyboard pass stopped at press {press}: the focus could not be read')
            break
        if signed_in:
            for kept in ('id', 'class', 'href'):
                stop.pop(kept, None)
        stops.append(stop)
    (folder / 'keyboard.json').write_text(json.dumps({'presses': len(stops), 'stops': stops}, indent=1,
                                                     ensure_ascii=False) + '\n')
    return problems


def items(found: dict) -> list[dict]:
    """The pass as evidence: the order Tab takes, and the trap it ran into, if any."""
    stops = found.get('stops') or []
    if not stops:
        return []
    elements = distinct(stops)
    focused = [stop for stop in elements if stop['key']]
    where = {'load': 'keyboard', 'file': 'keyboard.json'}
    order = {'kind': 'keyboard', 'name': 'tab order', 'present': True, 'source': where,
             'value': f"{len(stops)} Tab presses: {len(focused)} elements took focus, of "
             f"{stops[-1].get('tabbable', '?')} that can",
             'flags': {'order': [described(stop) for stop in elements[:STOPS_LISTED]],
                       'without-a-name': [described(s) for s in focused if not s.get('named')][:STOPS_LISTED] or None,
                       'not-visible': [described(s) for s in focused if not s.get('seen')][:STOPS_LISTED] or None}}
    caught = trap(stops)
    value, flags = None, {}
    if caught:
        press, held = caught
        names = ', '.join(described(stop) for stop in held[:STOPS_LISTED])
        value = (f'from press {press}, Tab stays on {names}' if len(held) == 1
                 else f'from press {press}, Tab only goes round {len(held)} elements: {names}')
        flags = {'in-a-dialog': all(stop.get('dialog') for stop in held)}
    return [order, {'kind': 'focus-trap', 'name': 'tab order', 'present': bool(caught), 'value': value,
                    'flags': flags, 'source': where}]


def trap(stops: list[dict]) -> tuple[int, list[dict]] | None:
    """(the press it began at, the elements Tab cannot leave): one element it does not move from, or a
    round of fewer elements than can take focus that never passes the page itself. A frame holds the
    focus while Tab moves inside it, so staying on one shows nothing."""
    keys, count = [stop['key'] for stop in stops], len(stops)
    for at in range(count - STUCK + 1):
        if keys[at] and not stops[at].get('frame') and len(set(keys[at:at + STUCK])) == 1:
            return at + 1, [stops[at]]
    for period in range(2, count // 2 + 1):
        if keys[-period:] != keys[-2 * period:-period]:
            continue
        if 0 in keys[-period:] or len(set(keys[-period:])) >= stops[-1].get('tabbable', 0):
            return None
        start = count - 2 * period
        while start and keys[start - 1] == keys[start - 1 + period]:
            start -= 1
        held = distinct(stops[start:start + period])
        return (start + 1, held) if len(held) > 1 else None
    return None


def distinct(stops: list[dict]) -> list[dict]:
    """Each element once, in the order the focus first reached it."""
    first: dict = {}
    for stop in stops:
        first.setdefault(stop['key'], stop)
    return list(first.values())


def described(stop: dict) -> str:
    if not stop['key']:
        return PAGE
    words = str(stop.get('tag') or 'element')
    words += ''.join(f'[{name}={stop[name]}]' for name in ('type', 'role') if stop.get(name))
    if stop.get('id') or stop.get('class'):
        words += f"#{stop['id']}" if stop.get('id') else f".{stop['class']}"
    elif stop.get('href'):
        words += f"[href={redact.url(stop['href'])}]"
    return code_window.cut(words, 0, len(words), code_window.secret_spans(words))[:WIDTH]
