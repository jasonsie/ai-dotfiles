"""The baseline pass: the same loads and snapshots on every page a run names.

For each page: a first load with its traffic recorded as HAR (text bodies embedded), then the
rendered page's HTML and the browser's cookie jar, which carries each cookie's flags: the HAR holds
no Set-Cookie headers. Later passes add loads and audits beside these. The capture folder is the
analyzer's only input: capture/pages.json lists the pages, capture/<page>/ holds each page's files.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse, urlsplit

from . import Refusal, addresses, browser, discovery, fingerprints, hars, keyboard, redact, runs, trace, walls
from .paths import private_folder
from .questions.auth_signals import bot_checks
from .questions.code import map_reference, scripts
from .questions.rendering import DEVICE
from .questions.security_headers import ISOLATED
from .questions.stack import FRAMEWORK_GLOBALS, site

MAPS_PER_PAGE = 10
MAP_LIMIT = 20_000_000  # characters; a larger map is noted, not kept
WORKER_SCRIPT_LIMIT = 200_000  # characters of a service worker's script kept to look for its handlers
FETCH = ('(async () => {{ try {{ const r = await fetch({url}, {{credentials: "include"}}); const t = await r.text(); '
         'return {{status: r.status, size: t.length, text: t.length < {limit} ? t : null}}; }} '
         'catch (e) {{ return {{status: 0, error: String(e)}}; }} }})()')
GLOBALS = ('/* web-teardown globals */ (() => {{ const found = {{}}; for (const chain of {chains}) {{ '
           'let value = window; try {{ for (const key of chain.split(".")) {{ '
           'if (value === null || value === undefined) break; value = value[key]; }} }} catch (e) {{ value = undefined; }} '
           'if (value !== null && value !== undefined) found[chain] = ["string", "number", "boolean"].includes(typeof value) '
           '? String(value).slice(0, 200) : true; }} return found; }})()')  # an object stands in as true, as in Wappalyzer
CACHE_STATE = (  # what the browser kept after the second load: how each resource arrived, service workers, Cache Storage
    '(async () => { const resources = [...performance.getEntriesByType("navigation"), '
    '...performance.getEntriesByType("resource")].slice(0, 400).map(e => ({name: e.name, type: e.initiatorType, '
    'transfer: e.transferSize, encoded: e.encodedBodySize, decoded: e.decodedBodySize, status: e.responseStatus, '
    'delivery: e.deliveryType})); const workers = []; const stores = []; try { if (navigator.serviceWorker) { '
    'const registrations = await navigator.serviceWorker.getRegistrations(); if (registrations.length) await '
    'Promise.race([navigator.serviceWorker.ready, new Promise(done => setTimeout(done, 3000))]); '
    'for (const r of registrations) { const w = r.active || r.waiting || r.installing; '
    'workers.push({scope: r.scope, script: w ? w.scriptURL : null, state: w ? w.state : null}); } } } catch (e) {} '
    'try { if (typeof caches !== "undefined") for (const name of await caches.keys()) '
    'stores.push({name, entries: (await (await caches.open(name)).keys()).length}); } catch (e) {} '
    'return {resources, workers, caches: stores}; })()')


def capture(given: list[str], announce: bool = True, revisit: bool = True, tabbed: bool = False) -> int:
    """`revisit` loads each page a second time, as a returning visitor would; the crawl skips it.
    `tabbed` adds the keyboard pass."""
    run = runs.require_current()
    data = runs.notes(run)
    for url in given:
        if urlparse(url).scheme not in ('http', 'https'):
            raise Refusal(f'not a web address: {url}')
        if url not in data['pages']:
            data['pages'].append(url)
    runs.save_notes(run, data)
    folder = private_folder(run / 'capture')
    index_path = folder / 'pages.json'
    index = {p['page']: p for p in json.loads(index_path.read_text())} if index_path.is_file() else {}
    failed = 0
    for url in given or data['pages']:
        page = f"p{data['pages'].index(url) + 1:02d}"
        warm = loaded_before(index, url)
        record = {'page': page, 'url': url, **({'warm_after': warm} if warm else {}), **first_load(run, private_folder(folder / page), url,
                                                          data.get('mobile', False), revisit,
                                                          traced=starts_a_template(data['pages'], url),
                                                          tabbed=tabbed,
                                                          signed_in=data.get('sign_in') or data.get('signed_in'))}
        index[page] = record
        if 'first.har' in record['files']:
            discovery.fetch_once(run, record['final_url'])
        index_path.write_text(json.dumps([index[k] for k in sorted(index)], indent=2, ensure_ascii=False) + '\n')
        failed += 'first.har' not in record['files']
        notes = '; '.join(record['problems']) or 'ok'
        print(f'{page} {url}: {notes}')
    if announce:
        print('next: web-teardown analyze')
    return 1 if failed else 0


def loaded_before(index: dict, url: str) -> list[str]:
    """The run's pages of this address's site that its browser has already loaded: their files are cached."""
    own = site(urlsplit(url).hostname or '')
    return sorted(page for page, record in index.items() if 'first.har' in record['files']
                  and site(urlsplit(record.get('final_url') or record['url']).hostname or '') == own)


def starts_a_template(pages: list[str], url: str) -> bool:
    """Whether no page listed before this one has its template (addresses.templates, as analyze uses)."""
    earlier = pages[:pages.index(url) + 1]
    position = str(len(earlier) - 1)
    return any(members[0] == position for members in addresses.templates(
        (str(number), address) for number, address in enumerate(earlier)).values())


def first_load(run: Path, folder: Path, url: str, mobile: bool, revisit: bool, traced: bool, tabbed: bool = False,
               signed_in: bool = False) -> dict:
    """A page's first load with its traffic recorded, then its rendered HTML, cookies, storage, React tree and speed."""
    problems = []
    browser.run(run, ['open', 'about:blank'])  # launches the browser with nothing loaded yet
    if mobile:
        browser.run(run, ['set', 'device', DEVICE])
    browser.run(run, ['network', 'har', 'start'])
    tracing = traced and trace.start(run)
    if traced and not tracing:
        problems.append('no load trace was started, so triggers are only inferred')
    try:
        opened = browser.run(run, ['open', url], timeout=120)
        if opened.returncode != 0:
            problems.append('the page did not open: ' + last_line(opened.stderr or opened.stdout))
        if browser.run(run, ['wait', '--load', 'networkidle'], timeout=45).returncode != 0:
            problems.append('the network never went quiet; the recording holds what had loaded')
    finally:
        if tracing:
            problems += trace.keep_summary(run, folder)
    har = folder / 'first.har'
    browser.run(run, ['network', 'har', 'stop', str(har)])
    if har.is_file() and not redact.scrub_har(har):  # a sign-in typed during the load must not rest on disk
        har.unlink()
        problems.append('the recording could not be read to remove typed passwords, so it was deleted')
    elif not har.is_file():
        problems.append('no traffic was recorded')
    snapshot = browser.run(run, ['--json', 'eval', 'document.documentElement.outerHTML'])
    try:
        (folder / 'rendered.html').write_text(json.loads(snapshot.stdout)['data']['result'])
    except (ValueError, KeyError, TypeError):
        problems.append('no rendered snapshot')
    wall = walls.check(run)
    if wall:
        (folder / 'wall.json').write_text(json.dumps(wall, indent=1) + '\n')
        problems.append('a sign-in wall covers the page')
    else:
        (folder / 'wall.json').unlink(missing_ok=True)  # a page captured again
    problems += page_log(run, folder)  # before vitals loads the page again and its recorder starts over
    jar = browser.run(run, ['--json', 'cookies'])
    try:
        cookies = json.loads(jar.stdout)['data']['cookies']
        (folder / 'cookies.json').write_text(json.dumps(cookies, indent=1, ensure_ascii=False) + '\n')
    except (ValueError, KeyError, TypeError):
        problems.append("no cookie jar read")
    (folder / 'storage.json').write_text(json.dumps(browser.storage(run), indent=1, ensure_ascii=False) + '\n')  # values: private
    for name, command, key in (('react-tree.txt', ['react', 'tree'], 'tree'),
                               ('suspense.md', ['react', 'suspense'], 'report')):
        try:
            (folder / name).write_text(json.loads(browser.run(run, ['--json', *command]).stdout)['data'][key])
        except (ValueError, KeyError, TypeError):
            pass  # a page without React has neither
    try:
        speed = json.loads(browser.run(run, ['--json', 'vitals'], timeout=60).stdout)['data']
        speed.pop('lifecycle', None)
        (folder / 'vitals.json').write_text(json.dumps(speed, indent=1) + '\n')
    except (ValueError, KeyError, TypeError):
        problems.append('no page-speed reading')
    try:
        audit = json.loads(browser.run(run, ['--json', 'a11y'], timeout=90).stdout)['data']
        audit.pop('lifecycle', None)
        (folder / 'a11y.json').write_text(json.dumps(audit, indent=1, ensure_ascii=False) + '\n')
    except (ValueError, KeyError, TypeError):
        problems.append('no accessibility audit')
    chains = sorted({*fingerprints.chains(), *FRAMEWORK_GLOBALS, ISOLATED})
    if chains:
        answer = browser.run(run, ['--json', 'eval', '--stdin'], stdin=GLOBALS.format(chains=json.dumps(chains)))
        try:
            found = json.loads(answer.stdout)['data']['result']
            (folder / 'globals.json').write_text(json.dumps(found, indent=1, ensure_ascii=False) + '\n')
        except (ValueError, KeyError, TypeError):
            problems.append('no JavaScript globals read')
    problems += source_maps(run, folder) + blocked_by_bot_check(folder)
    final = last_line(browser.run(run, ['get', 'url']).stdout)
    if tabbed:
        problems += keyboard.walk(run, folder, url, signed_in)
    if revisit:
        problems += second_load(run, folder, url)
    files = sorted(p.name for p in folder.iterdir())
    return {'final_url': final or url, 'loads': ['first'] + (['second'] if 'second.har' in files else []), 'device': DEVICE if mobile else 'desktop',
            'files': files, 'problems': problems, **({} if revisit else {'revisit': False})}


def page_log(run: Path, folder: Path) -> list[str]:
    """What the page recorder logged on this document."""
    recorded = browser.run(run, ['--json', 'eval', 'window.__wt ? window.__wt.snapshot() : null'])
    try:
        log = json.loads(recorded.stdout)['data']['result']
        if log:
            (folder / 'page-log.json').write_text(json.dumps(log, indent=1, ensure_ascii=False) + '\n')
    except (ValueError, KeyError, TypeError):
        return ["no page recorder log"]
    return []


def blocked_by_bot_check(folder: Path) -> list[str]:
    """A note for each bot check that refused the first load: the owner may clear it in the visible browser."""
    entries = hars.page_entries(folder)
    if entries is None:
        return []
    try:
        jar = json.loads((folder / 'cookies.json').read_text()) if (folder / 'cookies.json').is_file() else []
    except (OSError, ValueError):
        return []
    rendered = (folder / 'rendered.html').read_text(errors='replace') if (folder / 'rendered.html').is_file() else None
    return [f"the site blocked the browser ({found['vendor']}, status {found['status']}): the owner can clear the check in "
            'the visible browser (start --headed, then a step taken --by owner), or the report records the block'
            for found in bot_checks(entries, rendered, [str(cookie.get('name', '')) for cookie in jar]) if found['blocked']]


def second_load(run: Path, folder: Path, url: str) -> list[str]:
    """The page again, as a returning visitor opens it (from a blank tab, not a reload), with its traffic
    recorded, then how each resource arrived, the service workers and the caches the page kept."""
    problems = []
    browser.run(run, ['open', 'about:blank'])
    browser.run(run, ['network', 'har', 'start'])
    browser.run(run, ['open', url], timeout=120)
    browser.run(run, ['wait', '--load', 'networkidle'], timeout=45)
    browser.run(run, ['network', 'har', 'stop', str(folder / 'second.har')])
    if (folder / 'second.har').is_file() and not redact.scrub_har(folder / 'second.har'):
        (folder / 'second.har').unlink()  # every raw recording is scrubbed right after it stops
        problems.append('the second recording could not be read to remove typed passwords, so it was deleted')
    elif not (folder / 'second.har').is_file():
        problems.append('no second load was recorded')
    answer = browser.run(run, ['--json', 'eval', CACHE_STATE], timeout=60)
    try:
        state = json.loads(answer.stdout)['data']['result']
        if not isinstance(state, dict) or 'resources' not in state:
            raise ValueError
        for worker in state.get('workers') or []:  # the browser fetched the script itself; the HAR does not hold it
            text, _ = fetch_map(run, worker['script']) if worker.get('script') else (None, '')
            worker['script_text'] = (text or '')[:WORKER_SCRIPT_LIMIT]
        (folder / 'cache-state.json').write_text(json.dumps(state, indent=1, ensure_ascii=False) + '\n')
    except (ValueError, KeyError, TypeError):
        problems.append('no cache state read')
    return problems


def source_maps(run: Path, folder: Path) -> list[str]:
    """Each source map the page's scripts point to, fetched once from the page (its session, its
    origin) and kept in the private folder: a published map is public, so a run that only observes may read it."""
    entries = hars.page_entries(folder)
    if entries is None:
        return []
    index, seen, problems = [], set(), []
    for entry in scripts(entries):
        reference = map_reference(entry)
        if not reference or len(index) >= MAPS_PER_PAGE:
            continue
        script = entry['request']['url']
        address = reference if reference.startswith('data:') else urljoin(script, reference)
        if address in seen:
            continue
        seen.add(address)
        record = {'script': script, 'map': address if not address.startswith('data:') else 'inline'}
        text, problem = fetch_map(run, address)
        if text is None:
            record['problem'] = problem
        else:
            name = f'maps/{len(index) + 1:02d}.map'
            (folder / 'maps').mkdir(exist_ok=True)
            (folder / name).write_text(text)
            record.update(file=name, bytes=len(text))
        index.append(record)
    if index:
        (folder / 'maps.json').write_text(json.dumps(index, indent=1) + '\n')
    return problems


def fetch_map(run: Path, address: str) -> tuple[str | None, str]:
    if address.startswith('data:'):
        header, _, body = address.partition(',')
        return (base64.b64decode(body).decode('utf-8', 'replace') if ';base64' in header else unquote(body)), ''
    answer = browser.run(run, ['--json', 'eval', FETCH.format(url=json.dumps(address), limit=MAP_LIMIT)], timeout=60)
    try:
        result = json.loads(answer.stdout)['data']['result']
    except (ValueError, KeyError, TypeError):
        return None, 'the page could not fetch it'
    if result.get('status') != 200:
        return None, f"answered {result.get('status') or result.get('error', 'nothing')}"
    if result.get('text') is None:
        return None, f"too large to keep ({result.get('size')} characters)"
    return result['text'], ''


def last_line(text: str) -> str:
    lines = [line.strip() for line in (text or '').splitlines() if line.strip()]
    return lines[-1] if lines else ''
