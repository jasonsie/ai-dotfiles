"""openapi.yaml: har-to-openapi on a redacted copy of the API traffic, with no example values.

The copy keeps each REST, GraphQL and tRPC call's method, address and status, and replaces every
query value, credential header and body value with a stand-in of its type and format
(redact.stand_in): the schemas come out right and no value from the site reaches the file.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from . import redact, tools
from .paths import private_folder
from .questions.api import is_call, is_telemetry, style

STYLES = ('REST', 'GraphQL', 'tRPC')
KEPT_HEADERS = ('content-type', 'accept')
OPTIONS = ('--examples', 'none', '--include-inference-evidence', '--attempt-to-parameterize-url',
           '--force-all-requests-in-same-spec')


def write(run: Path, report: Path, pages: list[dict], host: str) -> str:
    """Write openapi.yaml beside the report; the line to print about it."""
    calls = []
    for page in pages:
        try:
            entries = json.loads((run / 'capture' / page['page'] / 'first.har').read_text())['log']['entries']
        except (OSError, ValueError, KeyError):
            continue
        calls += [redacted(e) for e in entries if is_call(e) and not is_telemetry(e) and style(e) in STYLES]
    if not calls:
        return 'openapi.yaml skipped: no API calls were recorded'
    binary = tools.binary('har-to-openapi')
    if not binary.is_file():
        return 'openapi.yaml skipped: har-to-openapi is not installed (web-teardown tools install)'
    folder = private_folder(run / 'api')
    har = folder / 'redacted.har'
    har.write_text(json.dumps({'log': {'version': '1.2', 'creator': {'name': 'web-teardown', 'version': '1'},
                                       'entries': calls}}))
    target = report / 'openapi.yaml'
    done = subprocess.run([str(binary), str(har), '-o', str(target), *OPTIONS, '--report', str(folder / 'openapi-report.json'),
                           '--info-title', f'{host}: the API as observed'], capture_output=True, text=True, timeout=300)
    if done.returncode != 0:
        return 'openapi.yaml failed: ' + redact.text(((done.stderr or done.stdout).strip().splitlines() or ['?'])[-1])
    return f'openapi.yaml: {len(calls)} calls, in {target}'


def redacted(entry: dict) -> dict:
    request, response = entry['request'], entry['response']
    parts = urlsplit(request['url'])
    query = [(name, redact.stand_in_text(value)) for name, value in parse_qsl(parts.query, keep_blank_values=True)]
    netloc = (parts.hostname or '') + (f':{parts.port}' if parts.port else '')
    copied_request = {'method': request['method'], 'url': urlunsplit((parts.scheme, netloc, parts.path, urlencode(query), '')),
                      'httpVersion': request.get('httpVersion', 'HTTP/1.1'), 'headers': headers(request.get('headers', [])),
                      'queryString': [{'name': n, 'value': v} for n, v in query], 'cookies': [], 'headersSize': -1,
                      'bodySize': -1}
    sent = request.get('postData') or {}
    sent_body = body(sent.get('text'), sent.get('mimeType', ''))
    if sent_body is not None:
        copied_request['postData'] = {'mimeType': sent.get('mimeType', ''), 'text': sent_body}
    content = response.get('content', {})
    copied_content = {'mimeType': content.get('mimeType', ''), 'size': 0}
    answer = body(content.get('text'), content.get('mimeType', ''))
    if answer is not None:
        copied_content['text'] = answer
    return {'startedDateTime': entry.get('startedDateTime', ''), 'time': 0, 'request': copied_request,
            'response': {'status': response.get('status', 0), 'statusText': '', 'httpVersion': response.get('httpVersion', ''),
                         'headers': headers(response.get('headers', [])), 'cookies': [], 'content': copied_content,
                         'redirectURL': '', 'headersSize': -1, 'bodySize': -1},
            'cache': {}, 'timings': {'send': 0, 'wait': 0, 'receive': 0}}


def headers(found: list[dict]) -> list[dict]:
    """The content headers as they were; a credential header by its name only, so the scheme still shows."""
    kept = []
    for header in found:
        name = header['name']
        if name.lower() in KEPT_HEADERS:
            kept.append({'name': name, 'value': header['value']})
        elif redact.header(name, 'x') == redact.SECRET:
            kept.append({'name': name, 'value': redact.SECRET})
    return kept


def body(text: str | None, mime: str) -> str | None:
    if not text:
        return None
    try:
        return json.dumps(redact.stand_in(json.loads(text)))
    except ValueError:
        pass
    if 'x-www-form-urlencoded' in mime:
        return urlencode([(name, redact.stand_in_text(value)) for name, value in parse_qsl(text, keep_blank_values=True)])
    return None
