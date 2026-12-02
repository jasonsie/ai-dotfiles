"""webappanalyzer's fingerprints: fetched at the pinned commit into the tools folder, and matched.

The data is GPL-3.0 and stays out of this repo: `tools install` downloads it from GitHub at the
commit pins.json names. The matcher reads the rules a capture can feed: response headers, cookie
names, meta tags, script URLs, the HTML, the page URL, request hosts (the `xhr` rules) and
JavaScript globals, with versions, confidence, implies, excludes and requirements. DOM, CSS,
script-content, DNS and the other rules are skipped. A script rule that matches only through the
page's own host name (a site on angular.dev meets AngularJS's) is a weak match.
"""
from __future__ import annotations

from collections.abc import Callable
from fnmatch import fnmatchcase
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import shutil
from typing import NamedTuple
from urllib.parse import urlsplit
from urllib.request import urlopen

from .paths import tools_root

PINS_FILE = Path(__file__).resolve().parent.parent / 'pins.json'
FILES = [f'technologies/{letter}.json' for letter in '_abcdefghijklmnopqrstuvwxyz'] + ['categories.json']
DEFAULT_SOURCE = 'https://raw.githubusercontent.com'
LIST_RULES = ('url', 'html', 'scriptSrc', 'xhr')
KEYED_RULES = ('headers', 'cookies', 'meta', 'js')  # keys compared case-insensitively, but for js
QUOTED_SUBJECTS = ('scriptSrc', 'xhr')  # signals that name the subject they matched; the others name their key
VERSION_GROUP_LIMIT = 10  # Wappalyzer's guard: a longer capture is prose, not a version
WEAK_CONFIDENCE = 25


class Rule(NamedTuple):
    technology: str
    regex: re.Pattern
    version: str
    confidence: int


def pin() -> dict[str, str]:
    return json.loads(PINS_FILE.read_text())['fingerprints']


def folder() -> Path:
    return tools_root() / 'fingerprints'


def installed() -> bool:
    return all((folder() / name).is_file() for name in FILES)


def matched_at(receipt: dict) -> dict[str, str]:
    """The commit of the fingerprints an analysis matches with, for the evidence's run block."""
    return {'fingerprints': receipt['fingerprints']} if installed() and receipt.get('fingerprints') else {}


def problems(installed_commit: str | None) -> list[str]:
    commit = pin()['commit']
    if installed_commit and installed_commit != commit:
        return [f'fingerprints from {installed_commit[:12]} are installed; the pin is {commit[:12]}']
    if installed_commit != commit or not installed():
        return [f'webappanalyzer fingerprints are not installed (pin {commit[:12]})']
    return []


def download(root: Path) -> str:
    """The pinned commit's technology files and categories, replacing what was there once all arrived.
    WEB_TEARDOWN_FINGERPRINTS_URL points at a mirror (the tests use a local one)."""
    pinned = pin()
    base = os.environ.get('WEB_TEARDOWN_FINGERPRINTS_URL', DEFAULT_SOURCE).rstrip('/')
    part = root / 'fingerprints.part'
    shutil.rmtree(part, ignore_errors=True)
    for name in FILES:
        try:
            with urlopen(f"{base}/{pinned['repo']}/{pinned['commit']}/src/{name}", timeout=60) as answer:
                data = answer.read()
            if not isinstance(json.loads(data), dict):
                raise ValueError('not a JSON object')
        except (OSError, ValueError) as failure:
            shutil.rmtree(part, ignore_errors=True)
            raise RuntimeError(f'could not fetch the fingerprints ({name}): {failure}') from None
        (part / name).parent.mkdir(parents=True, exist_ok=True)
        (part / name).write_bytes(data)
    shutil.rmtree(folder(), ignore_errors=True)
    part.rename(folder())
    load.cache_clear()
    return pinned['commit']


@lru_cache(maxsize=1)
def load() -> tuple[dict, dict]:
    technologies: dict = {}
    for name in FILES[:-1]:
        technologies.update(json.loads((folder() / name).read_text()))
    return technologies, json.loads((folder() / 'categories.json').read_text())


def chains() -> list[str]:
    """The JavaScript globals the fingerprints name, for the capture to read once per page."""
    if not installed():
        return []
    return sorted({chain for tech in load()[0].values() for chain in tech.get('js') or {}})


def as_list(value) -> list:
    if isinstance(value, str):
        return [value]
    return [item for item in value if isinstance(item, (str, int))] if isinstance(value, list) else []


def options(pattern: str) -> tuple[str, dict[str, str]]:
    head, *rest = pattern.split('\\;')
    return head, dict(option.split(':', 1) for option in rest if ':' in option)


def bounded(regex: str) -> str:
    """`+` and `*` capped at 250 repeats outside character classes, as Wappalyzer caps them: some
    rules backtrack badly on a large page."""
    out, escaped, in_class = [], False, False
    for char in regex:
        if escaped:
            escaped = False
        elif char == '\\':
            escaped = True
        elif in_class:
            in_class = char != ']'
        elif char == '[':
            in_class = True
        elif char in '+*':
            char = '{1,250}' if char == '+' else '{0,250}'
        out.append(char)
    return ''.join(out)


def parse(pattern: str, technology: str) -> Rule | None:
    regex, fields = options(pattern)
    try:
        compiled = re.compile(bounded(regex), re.I)
        confidence = int(fields.get('confidence', 100))
    except (re.error, ValueError):
        return None
    return Rule(technology, compiled, fields.get('version', ''), confidence)


@lru_cache(maxsize=1)
def rules() -> dict:
    index: dict = {kind: [] for kind in LIST_RULES} | {kind: {} for kind in KEYED_RULES}
    for name, tech in load()[0].items():
        for kind in LIST_RULES:
            index[kind] += filter(None, (parse(p, name) for p in as_list(tech.get(kind))))
        for kind in KEYED_RULES:
            keyed = tech.get(kind)
            for key, patterns in (keyed.items() if isinstance(keyed, dict) else ()):
                key = key if kind == 'js' else key.lower()
                index[kind].setdefault(key, []).extend(filter(None, (parse(p, name) for p in as_list(patterns))))
    return index


def match(subjects: dict, own: Callable[[str], bool] = lambda host: False) -> dict[str, dict]:
    """The technologies the subjects show: name -> version, confidence, categories, signals and whether
    the match is weak. `own` says whether a host is the page's own site.

    subjects: url, html, scriptSrc, xhr -> lists of text; headers, cookies, meta, js -> {key: [values]}.
    A signal is (rule kind, the script URL or host it matched, or the key it read)."""
    index, found = rules(), {}
    for kind in LIST_RULES:
        for rule in index[kind]:
            weak = None  # the first match the site's own name explains; a later subject may match by more
            for subject in subjects.get(kind, []):
                hit = rule.regex.search(subject)
                if not hit:
                    continue
                signal = (kind, subject if kind in QUOTED_SUBJECTS else '')
                if kind == 'scriptSrc' and by_own_host_name(rule, subject, own):
                    weak = weak or (hit, signal)
                    continue
                note(found, rule, hit, signal)
                break
            else:
                if weak:
                    note(found, rule, *weak, solid=False)
    for kind in KEYED_RULES:
        present = subjects.get(kind, {})
        for key, values in present.items():
            wanted = key if kind == 'js' else key.lower()
            candidates = [(rule, key) for rule in index[kind].get(wanted, [])]
            if kind == 'cookies':
                candidates += [(rule, key) for glob, rules_ in index[kind].items() if '*' in glob
                               and fnmatchcase(wanted, glob) for rule in rules_]
            for rule, name in candidates:
                hit = next((h for h in (rule.regex.search(str(v)) for v in values) if h), None)
                if hit:
                    # a cookie's value is private: it may decide a match, never a version
                    note(found, rule, hit, (kind, name), version=kind != 'cookies')
    return resolve(found)


def by_own_host_name(rule: Rule, address: str, own: Callable[[str], bool]) -> bool:
    """Whether the rule matches the address only through its host name, and that host is the site's own.
    Another company's host name (a vendor's tag or CDN) is what its rule is written to find."""
    parts = urlsplit(address)
    return bool(parts.hostname) and own(parts.hostname) and not rule.regex.search(
        address.replace(parts.netloc, '_.invalid', 1))


def note(found: dict, rule: Rule, hit: re.Match, signal: tuple[str, str], version: bool = True,
         solid: bool = True) -> None:
    entry = found.setdefault(rule.technology, {'versions': [], 'confidence': 0, 'signals': [], 'weak': True})
    entry['weak'] = entry['weak'] and not solid
    if signal not in entry['signals']:
        entry['signals'].append(signal)
    entry['confidence'] = min(100, entry['confidence'] + rule.confidence)
    resolved = resolve_version(rule.version, hit) if version and rule.version else ''
    if resolved and resolved != 'true':  # 'true' is an object global standing in for its value
        entry['versions'].append(resolved)


def resolve_version(template: str, hit: re.Match) -> str:
    """Wappalyzer's version template: \\1 back-references and \\1?yes:no ternaries."""
    resolved = template
    for index, group in enumerate((hit.group(0), *hit.groups())):
        if group is not None and len(group) > VERSION_GROUP_LIMIT:
            continue
        ternary = re.search(rf'\\{index}\?([^:]+):(.*)$', resolved)
        if ternary:
            resolved = resolved.replace(ternary.group(0), ternary.group(1) if group else ternary.group(2))
        resolved = resolved.strip().replace(f'\\{index}', group or '')
    return re.sub(r'\\\d', '', resolved, count=1).strip()


def resolve(found: dict) -> dict[str, dict]:
    """Implied technologies added, unmet requirements dropped, excluded ones removed."""
    technologies, categories = load()
    direct = {name: {**entry, 'confidence': min(entry['confidence'], WEAK_CONFIDENCE)} if entry['weak'] else entry
              for name, entry in found.items()}
    while True:
        everything = implied(direct, technologies)
        unmet = [name for name in direct if not satisfied(name, everything, technologies)]
        if not unmet:
            break
        for name in unmet:
            del direct[name]
    excluded = {options(x)[0] for name in everything if not everything[name]['weak']
                for x in as_list(technologies[name].get('excludes'))}
    return {name: {'version': max(entry['versions'], key=len) if entry['versions'] else '',
                   'confidence': entry['confidence'], 'signals': entry['signals'], 'weak': entry['weak'],
                   'categories': [categories.get(str(c), {}).get('name', str(c))
                                  for c in technologies[name].get('cats', [])]}
            for name, entry in everything.items() if name not in excluded}


def implied(direct: dict, technologies: dict) -> dict:
    everything, queue = dict(direct), list(direct)
    while queue:
        name = queue.pop(0)
        for value in as_list(technologies.get(name, {}).get('implies')):
            target, fields = options(value)
            if target in technologies and target not in everything:
                try:
                    confidence = int(fields.get('confidence', 100))
                except ValueError:
                    confidence = 100
                everything[target] = {'versions': [fields['version']] if fields.get('version') else [],
                                      'confidence': min(everything[name]['confidence'], confidence),
                                      'signals': [('implied', name)], 'weak': everything[name]['weak']}
                queue.append(target)
    return everything


def satisfied(name: str, everything: dict, technologies: dict) -> bool:
    tech = technologies[name]
    if any(options(required)[0] not in everything for required in as_list(tech.get('requires'))):
        return False
    wanted = tech.get('requiresCategory')
    if not wanted:
        return True
    wanted = set(wanted) if isinstance(wanted, list) else {wanted}
    return any(set(technologies[other].get('cats', [])) & wanted for other in everything if other != name)
