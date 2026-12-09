"""Sign-in walls: a dialog that asks the visitor to sign in and keeps them from the page behind it.

The page probe answers counts and flags only, never the dialog's words. A dialog asks to sign in
when it holds a password field, a "Continue with <provider>" button, or a name or email field beside
"log in" or "sign in". "Sign up" beside an email field is a newsletter box as often, so it is no wall. A
dialog blocks the page when clicks cannot reach the page, or the page cannot scroll under a
dialog that takes a good part of the screen.
"""
from __future__ import annotations

BLOCKED_SHARE = 0.8  # of the sampled points: a bar above the overlay may keep one
LOCKING_COVER = 0.25  # of the viewport: app shells lock scrolling too, beside small chat or sign-up boxes


def read(answer) -> dict | None:
    """The first wall in a probe's answer, as an evidence item's value and flags; None when there is none."""
    if not isinstance(answer, dict):
        return None
    locked = bool(answer.get('scroll_locked'))
    for dialog in answer.get('dialogs') or []:
        password, providers = bool(dialog.get('password')), dialog.get('providers') or 0
        if not (password or providers or dialog.get('identifier') and dialog.get('signs_in')):
            continue
        intercepted = (dialog.get('blocked_points') or 0) >= BLOCKED_SHARE * (dialog.get('points') or 1)
        if not (intercepted or locked and (dialog.get('covers') or 0) >= LOCKING_COVER):
            continue
        how = [words for words, found in (('scroll locked', locked), ('clicks intercepted', intercepted)) if found]
        return {'value': f"blocked by sign-in: a dialog with a sign-in form; {', '.join(how)}",
                'flags': {'password field': password, 'provider buttons': providers, 'scroll locked': locked,
                          'clicks intercepted': intercepted}}
    return None
