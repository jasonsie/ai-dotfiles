"""The extra checks: requests a visitor's browser would not make on its own, on any site the owner says yes for.

They run only when the owner said yes at the opening question (`start --extra-checks`): the code
refuses otherwise. This part makes one standard GraphQL introspection request per GraphQL
endpoint the capture saw (a refusal is recorded, never worked around) and tries each common
API-doc address once on each first-party origin, and asks the site once for a made-up path, to see how
it answers an address that does not exist. Every request is a fetch from the run's page, so it
carries what the page would; the answers stay in the private folder, checks/results.json.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from . import Refusal, browser, redact, runs
from .paths import private_folder
from .questions import api, flows
from .questions.rendering import visible_text
from .questions.security_headers import main_document
from .questions.stack import site

DOC_PATHS = ('/openapi.json', '/openapi.yaml', '/swagger.json', '/swagger.yaml', '/api-docs', '/api-docs.json',
             '/v2/api-docs', '/v3/api-docs', '/swagger/v1/swagger.json', '/api/openapi.json', '/api/swagger.json',
             '/api/docs', '/docs/openapi.json', '/.well-known/openapi.json')
UNKNOWN_PATH = '/no-such-page-7f3k9q'
SHELL_TEXT = 200  # characters of visible text below which a document is a shell for scripts to fill
SCRIPT_SOURCE = re.compile(r'<script[^>]*\ssrc\s*=\s*["\']([^"\']+)', re.I)
HEADINGS = re.compile(r'<(?:title|h1)[^>]*>([^<]{0,200})', re.I)
INTROSPECTION = ('query IntrospectionQuery { __schema { queryType { name } mutationType { name } subscriptionType { name } '
                 'types { kind name fields(includeDeprecated: true) { name } } } }')
FETCH = ('(async () => {{ try {{ const r = await fetch({url}, {options}); const t = await r.text(); '
         'return {{status: r.status, redirected: r.redirected, url: r.url, type: r.headers.get("content-type") || "", '
         'text: t.slice(0, 5000000)}}; }} '
         'catch (e) {{ return {{status: 0, error: String(e)}}; }} }})()')


def gate(notes: dict) -> None:
    if not notes.get('extra_checks'):
        raise Refusal('the extra checks are off for this run. They run only after the owner says yes at the opening '
                      'question: end this run and start a new one with --extra-checks')


def checks() -> int:
    run = runs.require_current()
    gate(runs.notes(run))
    if not (run / 'capture/pages.json').is_file():
        raise Refusal('nothing captured yet: run `web-teardown capture` first; the checks follow what it saw')
    endpoints, origins = seen(run)
    path = private_folder(run / 'checks') / 'results.json'
    results = json.loads(path.read_text()) if path.is_file() else {'schema': {}, 'docs': {}}
    for endpoint in endpoints:
        if endpoint not in results['schema']:  # one request per endpoint, in a run however often checks runs
            results['schema'][endpoint] = fetch(run, endpoint, {
                'method': 'POST', 'credentials': 'include', 'headers': {'content-type': 'application/json'},
                'body': json.dumps({'query': INTROSPECTION, 'operationName': 'IntrospectionQuery'})})
            print(f"schema request {redact.url(endpoint)}: {schema(results['schema'][endpoint])[0]}")
    for origin in origins:
        for doc in DOC_PATHS:
            if origin + doc not in results['docs']:
                results['docs'][origin + doc] = fetch(run, origin + doc, {'credentials': 'include'})
        found = [a for a in results['docs'] if a.startswith(origin + '/') and docs(results['docs'][a])]
        print(f"API docs on {origin}: {len(DOC_PATHS)} addresses tried, {len(found)} found")
        path.write_text(json.dumps(results, indent=1, ensure_ascii=False) + '\n')
    made_up = origins[0] + UNKNOWN_PATH
    asked = results.setdefault('unknown', {})
    if made_up not in asked:
        asked[made_up] = fetch(run, made_up, {'credentials': 'include', 'headers': {'accept': 'text/html'}})
    print(f'unknown path {redact.url(made_up)}: {unknown(made_up, asked[made_up], front_document(run))[0]}')
    path.write_text(json.dumps(results, indent=1, ensure_ascii=False) + '\n')
    print('next: web-teardown analyze')
    return 0


def seen(run: Path) -> tuple[list[str], list[str]]:
    """The GraphQL endpoints the capture and journeys saw, and the first-party origins to try for docs."""
    pages = json.loads((run / 'capture/pages.json').read_text())
    own = site(urlsplit(pages[0].get('final_url') or pages[0]['url']).hostname or '')
    entries = []
    for page in pages:
        try:
            entries += json.loads((run / 'capture' / page['page'] / 'first.har').read_text())['log']['entries']
        except (OSError, ValueError, KeyError):
            pass
    for folder in sorted((run / 'capture/journeys').glob('j*/s*')):
        entries += [flows.entry(found) for found in flows.read(folder)['requests']]
    endpoints, origins = [], []
    for page in pages:
        parts = urlsplit(page.get('final_url') or page['url'])
        origin = f'{parts.scheme}://{parts.netloc}'
        if origin not in origins:
            origins.append(origin)
    for entry in entries:
        if not api.is_call(entry) or api.is_telemetry(entry):
            continue
        parts = urlsplit(entry['request']['url'])
        if api.style(entry) == 'GraphQL' and f'{parts.scheme}://{parts.netloc}{parts.path}' not in endpoints:
            endpoints.append(f'{parts.scheme}://{parts.netloc}{parts.path}')
        origin = f'{parts.scheme}://{parts.netloc}'
        if site(parts.hostname or '') == own and origin not in origins:
            origins.append(origin)
    return endpoints, origins


def fetch(run: Path, address: str, options: dict) -> dict:
    answer = browser.run(run, ['--json', 'eval', FETCH.format(url=json.dumps(address), options=json.dumps(options))],
                         timeout=60)
    try:
        return json.loads(answer.stdout)['data']['result'] or {'status': 0, 'error': 'no answer'}
    except (ValueError, KeyError, TypeError):
        return {'status': 0, 'error': 'the page could not make the request'}


def schema(answer: dict) -> tuple[str, dict]:
    """An introspection answer as a line and flags: the schema in brief, or why it was refused."""
    status = answer.get('status')
    try:
        body = json.loads(answer.get('text') or '')
    except ValueError:
        body = None
    found = ((body or {}).get('data') or {}).get('__schema') if isinstance(body, dict) else None
    if isinstance(found, dict):
        types = [t for t in found.get('types') or [] if not str(t.get('name', '')).startswith('__')]
        by_name = {t.get('name'): t for t in types}
        roots = {}
        for root in ('query', 'mutation', 'subscription'):
            name = (found.get(f'{root}Type') or {}).get('name')
            roots[root] = [f.get('name') for f in (by_name.get(name) or {}).get('fields') or []]
        kinds = {}
        for t in types:
            kinds[t.get('kind')] = kinds.get(t.get('kind'), 0) + 1
        line = (f"introspection on: {len(types)} types; " + ', '.join(f'{len(roots[r])} {r} fields' for r in roots))
        return line, {'introspection': 'on', 'status': status, 'kinds': [f'{k} {n}' for k, n in sorted(kinds.items())],
                      **{f'{r} fields': roots[r][:15] or None for r in roots}}
    if not status:
        return f"no answer: {redact.text(str(answer.get('error', '')))[:120]}", {'introspection': 'unknown'}
    errors = (body or {}).get('errors') if isinstance(body, dict) else None
    reason = redact.text(str(errors[0].get('message', '')))[:120] if errors and isinstance(errors[0], dict) else f'status {status}'
    return f'introspection off: {reason}', {'introspection': 'off', 'status': status}


def docs(answer: dict) -> dict | None:
    """An API document or documentation page in brief; None when the address held neither."""
    text, kind = answer.get('text') or '', (answer.get('type') or '').lower()
    if answer.get('status') != 200 or not text:
        return None
    try:
        found = json.loads(text)
    except ValueError:
        found = None
    if isinstance(found, dict) and ('openapi' in found or 'swagger' in found):
        info, paths = found.get('info') or {}, list((found.get('paths') or {}).keys())
        return {'format': f"OpenAPI {found['openapi']}" if 'openapi' in found else f"Swagger {found['swagger']}",
                'title': info.get('title'), 'version': info.get('version'), 'paths': len(paths), 'examples': paths[:8]}
    head = re.search(r'^(openapi|swagger):\s*["\']?([\d.]+)', text, re.M)
    if head:
        listed = text.split('\npaths:', 1)[1] if '\npaths:' in text else ''
        paths = re.findall(r'^  (/\S*):\s*$', listed, re.M)
        title = re.search(r'^  title:\s*["\']?(.+?)["\']?\s*$', text, re.M)
        return {'format': f"{'OpenAPI' if head.group(1) == 'openapi' else 'Swagger'} {head.group(2)}",
                'title': title.group(1) if title else None, 'version': None, 'paths': len(paths), 'examples': paths[:8]}
    page = re.search(r'swagger-ui|redoc|rapidoc|scalar', text, re.I) if 'html' in kind else None
    return {'format': f'documentation page ({page.group(0)})', 'title': None, 'version': None, 'paths': None,
            'examples': None} if page else None


def front_document(run: Path) -> str:
    """The first page's document as the server sent it."""
    try:
        page = json.loads((run / 'capture/pages.json').read_text())[0]
        entries = json.loads((run / 'capture' / page['page'] / 'first.har').read_text())['log']['entries']
    except (OSError, ValueError, KeyError, IndexError):
        return ''
    found = main_document(entries, page)
    return (found or {}).get('response', {}).get('content', {}).get('text') or ''


def unknown(address: str, answer: dict, front: str) -> tuple[str, dict]:
    """How the site answered an address that does not exist, as a line and flags; nothing of the body."""
    status, text = answer.get('status'), answer.get('text') or ''
    flags = lambda verdict: {'status': status, 'answer': verdict}  # noqa: E731
    if not status:
        return f"no answer: {redact.text(str(answer.get('error', '')))[:120]}", flags('unknown')
    if answer.get('redirected'):
        led = redact.url(str(answer.get('url') or ''))
        origin = '{0.scheme}://{0.netloc}'.format(urlsplit(address))
        return f'redirects to {led.removeprefix(origin) or "/"}, which answers {status}', flags('redirect')
    if status in (404, 410):
        return f'a real 404: status {status}', flags('real-404')
    if status != 200 or 'html' not in str(answer.get('type', '')).lower():
        kind = str(answer.get('type') or 'no content type').split(';', 1)[0]
        return f'answers status {status} with {redact.text(kind)[:60]}', flags('other')
    shown, scripted = visible_text(text), SCRIPT_SOURCE.findall(text)
    if (shown, scripted) == (visible_text(front), SCRIPT_SOURCE.findall(front)) and (shown or scripted):
        return "a single-page-app fallback: status 200 with the front page's own document", flags('spa-fallback')
    if len(shown) < SHELL_TEXT and '<script' in text.lower():
        return 'a single-page-app fallback: status 200 with an empty shell that scripts fill', flags('spa-fallback')
    headings = ' '.join(HEADINGS.findall(text))
    says = ' that says it was not found' if re.search(r'not found|\b404\b', headings, re.I) else ''
    return f'a soft 404: status 200 with a page of its own{says}', flags('soft-404')


def analyze_run(run: Path, evidence) -> None:
    path = run / 'checks/results.json'
    if not path.is_file():
        return
    results = json.loads(path.read_text())
    where = {'load': 'extra checks', 'file': 'checks/results.json'}
    for address, answer in results.get('unknown', {}).items():
        line, found = unknown(address, answer, front_document(run))
        evidence.add('routing', kind='unknown-path', page='', name=redact.url(address), present=True, value=line,
                     flags=found, source=where)
    for endpoint, answer in results.get('schema', {}).items():
        line, found = schema(answer)
        evidence.add('api', kind='schema', page='', name=redact.url(endpoint), present=True, value=line, flags=found,
                     source=where)
    found = [(address, docs(answer)) for address, answer in results.get('docs', {}).items()]
    found = [(address, doc) for address, doc in found if doc]
    evidence.add('api', kind='api-docs', page='', name='addresses tried', present=True,
                 value=f"{len(results.get('docs', {}))} tried, {len(found)} found", source=where)
    for address, doc in found:
        title = f" '{doc['title']}'" if doc['title'] else ''
        paths = f": {doc['paths']} paths" if doc['paths'] is not None else ''
        evidence.add('api', kind='api-docs', page='', name=redact.url(address), present=True,
                     value=f"{doc['format']}{title}{' ' + str(doc['version']) if doc['version'] else ''}{paths}",
                     flags={'examples': doc['examples']}, source=where)
