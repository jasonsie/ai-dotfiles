"""The web-teardown command's parts: tools, runs, the browser, capture, and the analyzer."""


class Refusal(Exception):
    """A request the command turns down; the message says why and what to run instead (exit 2)."""
