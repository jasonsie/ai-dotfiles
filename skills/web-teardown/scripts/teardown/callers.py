"""Who asked: in a recorded call stack, the first frame outside a known library.

The top frames of a call are usually the HTTP client's own. A frame is a library's when its file is
named for the library, when its function has a name only the library has, or when it lies in a
stretch of a bundle that carries several of the library's own strings, which minifiers keep. A frame
nothing marks counts as the caller, so it is a lead to read, not a proof; the recorder's stack also
ends at a scheduler, behind which no caller is seen.
"""
from __future__ import annotations

import re
from typing import NamedTuple

JOINED = 3000  # characters: a library's own strings no further apart than this belong to one stretch
MARGIN = 600  # characters a stretch reaches past its first and last string
OPERATORS = (8000, 6000)  # RxJS's: its operators are small closures with no string, between the modules with one
MARKS = 2  # distinct strings a stretch needs: an app's own error handler may name one of them


class Library(NamedTuple):
    name: str
    file: re.Pattern
    function: re.Pattern
    strings: re.Pattern
    reach: tuple[int, int] = (JOINED, MARGIN)


def library(name: str, package: str, function: str, strings: str, reach: tuple[int, int] = (JOINED, MARGIN)) -> Library:
    """A library by its package's path on a CDN or a development server, or its own bundle's file name."""
    file = rf'(?:node_modules/|/npm/|/ajax/libs/|/deps/)(?:{package})(?![a-z])|(?:^|/)(?:{package})(?:@\d|(?:\.umd|\.esm)?\.min\.js$)'
    return Library(name, re.compile(file, re.I), re.compile(function), re.compile(strings), reach)


LIBRARIES = (  # strings: the library's own, not the options and error codes an app writes when it uses it
    library('Angular HTTP', r'@angular[/_]common',
            r'(?:^|\.)(?:createRequestInit|runOutsideAngular)$|FetchBackend|HttpXhrBackend|HttpClient\b',
            r'\.fetchImpl\(|fetchImpl=|createRequestInit\(|\.doRequest\(|xhrFactory'),
    library('axios', r'axios', r'^(?:Axios\.|dispatchXhrRequest$|dispatchRequest$)',
            r'ERR_FR_TOO_MANY_REDIRECTS|ERR_BAD_OPTION_VALUE|ERR_DEPRECATED|clarifyTimeoutError|forcedJSONParsing'
            r'|silentJSONParsing|Request aborted'),
    library('Apollo', r'@apollo[/_]client|apollo-(?:client|link)[\w-]*', r'Apollo|HttpLink',
            r'ServerParseError|Response not successful: Received status code|includeExtensions|includeUnusedVariables'),
    library('ky', r'ky', r'^_?Ky\.', r'retryAfterStatusCodes|afterStatusCodes|maxRetryAfter|RateLimit-Reset'),
    library('graphql-request', r'graphql-request', r'GraphQLClient',
            r'GraphQL Error \(Code: |excludeOperationName|jsonSerializer'),
    # between a client and its caller stand the libraries a call runs through
    library('RxJS', r'rxjs', r'\._trySubscribe$|(?:^|\.)errorContext$',
            r'_trySubscribe|_innerSubscribe|_checkFinalizedStatuses|useDeprecatedSynchronousErrorHandling|currentObservers'
            r'|onStoppedNotification|Unable to lift unknown Observable type|no elements in sequence'
            r'|errors occurred during unsubscription|object unsubscribed', OPERATORS),
    library('zone.js', r'zone(?:\.js)?', r'ZoneDelegate|(?:^|\.)_?Zone\.run',
            r'__zone_symbol__|scheduleEventTask|invokeTask'),
)


class Callers:
    """The libraries found in the served scripts, by address; a script is read once, when a frame asks."""

    def __init__(self, texts: dict[str, str]):
        self.texts = texts
        self.read: dict[str, tuple[list[int], list[tuple[int, int, str]]]] = {}  # (line starts, stretches)

    def mark(self, stack: list[dict]) -> tuple[list[dict], dict | None]:
        """The frames, each library's named and the first other one marked as the caller; and that frame."""
        marked, caller = [], None
        for frame in stack:
            frame = {key: value for key, value in frame.items() if key not in ('library', 'caller')}
            found = self.library(frame)
            if found:
                frame['library'] = found
            elif caller is None:
                frame['caller'] = True
                caller = frame
            marked.append(frame)
        return marked, caller

    def library(self, frame: dict) -> str | None:
        file, function = frame.get('file') or '', frame.get('function') or ''
        named = next((one.name for one in LIBRARIES
                      if one.file.search(file.split('?', 1)[0]) or one.function.search(function)), None)
        if named or file not in self.texts:
            return named
        if file not in self.read:
            self.read[file] = line_starts(self.texts[file]), stretches(self.texts[file])
        starts, found = self.read[file]
        line = (frame.get('line') or 0) - 1
        if not 0 <= line < len(starts):
            return None
        at = starts[line] + max((frame.get('column') or 1) - 1, 0)
        return next((name for low, high, name in found if low <= at <= high), None)


def line_starts(text: str) -> list[int]:
    return [0] + [found.end() for found in re.finditer('\n', text)]


def stretches(text: str) -> list[tuple[int, int, str]]:
    """(from, to, library) of each part of a script that carries several of a library's own strings."""
    out = []
    for one in LIBRARIES:
        joined, margin = one.reach
        group: list[re.Match] = []
        for hit in [*one.strings.finditer(text), None]:
            if group and (hit is None or hit.start() - group[-1].start() > joined):
                if len({found.group() for found in group}) >= MARKS:
                    out.append((group[0].start() - margin, group[-1].end() + margin, one.name))
                group = []
            if hit is not None:
                group.append(hit)
    return out
