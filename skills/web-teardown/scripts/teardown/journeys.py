"""Journeys: steps the agent or the owner takes in the run's browser, each with the requests it caused.

`journey <name>` opens a journey. `step begin <label>` notes the page's state and clears the
browser's request log; the agent (through `web-teardown ab`) or the owner (in the visible window)
then acts; `step end` waits for the network to settle and reads the requests the step caused and
the page's state after it. agent-browser's flow capture cannot run beside HAR recording (spike,
#145), so the request log stands in for it and no flow file is written. Each step's files stay in
the private folder, under capture/journeys/<journey>/<step>/.
"""
from __future__ import annotations

from datetime import datetime
import json

from . import Refusal, browser, page_probes, redact, runs
from .paths import private_folder

STATE = ('/* web-teardown state */ (() => { let local = [], session = []; '
         'try { local = Object.keys(localStorage); session = Object.keys(sessionStorage); } catch (e) {} '
         'return {url: location.href, title: document.title, origin: performance.timeOrigin, '
         'text: document.body ? document.body.innerText.length : 0, nav: window.__wt ? window.__wt.nav : [], '
         'calls: window.__wt ? window.__wt.calls : [], '
         'local: local, session: session}; })()')


def journey(name: str) -> int:
    run = runs.require_current()
    notes = runs.notes(run)
    if notes.get('open_step'):
        raise Refusal(f"step {notes['open_step']} is still open: finish it with `web-teardown step end`")
    journeys = notes.setdefault('journeys', [])
    found = next((j for j in journeys if j['name'] == name), None)
    if found is None:
        found = {'id': f'j{len(journeys) + 1:02d}', 'name': name, 'steps': 0}
        journeys.append(found)
    notes['journey'] = found['id']
    runs.save_notes(run, notes)
    print(f"journey {found['id']} '{name}' open")
    print("next: web-teardown step begin '<what the step does>' [--by owner]")
    return 0


def begin(label: str, by: str) -> int:
    run = runs.require_current()
    notes = runs.notes(run)
    current = next((j for j in notes.get('journeys', []) if j['id'] == notes.get('journey')), None)
    if current is None:
        raise Refusal('no journey is open: run `web-teardown journey <name>` first')
    if notes.get('open_step'):
        raise Refusal(f"step {notes['open_step']} is still open: finish it with `web-teardown step end`")
    if by == 'owner' and not notes.get('headed'):
        raise Refusal('the browser has no window, so the owner cannot act in it: take the step as the agent, '
                      'or end the run and start it again with --headed')
    current['steps'] += 1
    step = f"{current['id']}/s{current['steps']:02d}"
    folder = private_folder(run / 'capture/journeys' / step)
    (folder / 'step.json').write_text(json.dumps({
        'journey': current['id'], 'name': current['name'], 'step': step, 'label': label, 'by': by,
        'began': datetime.now().isoformat(timespec='seconds')}, indent=1, ensure_ascii=False) + '\n')
    before = state(run)[0]
    before['calls'] = len(before.get('calls') or [])  # where the step's own calls start in the recorder's log
    (folder / 'before.json').write_text(json.dumps(before, indent=1, ensure_ascii=False) + '\n')
    page_probes.save_markup(run, folder / 'before.html')
    page_probes.save_wall(run, folder / 'before-wall.json')
    browser.run(run, ['network', 'requests', '--clear'])
    notes['open_step'] = step
    runs.save_notes(run, notes)
    print(f"step {step} '{label}' begun")
    if by == 'owner':
        print('next: the owner acts in the browser window and says when done; then web-teardown step end')
    else:
        print('next: act through web-teardown ab (click, fill, press), then web-teardown step end')
    return 0


def end() -> int:
    run = runs.require_current()
    notes = runs.notes(run)
    step = notes.get('open_step')
    if not step:
        raise Refusal('no step is open: run `web-teardown step begin <label>` first')
    folder = run / 'capture/journeys' / step
    browser.run(run, ['wait', '--load', 'networkidle'], timeout=30)
    after, jar = state(run)
    before = json.loads((folder / 'before.json').read_text())
    calls = after.pop('calls', None) or []
    if before.get('origin') == after.get('origin'):  # else a new document, whose log holds only its own calls
        calls = calls[before.get('calls') or 0:]
    for call in calls:
        call['url'] = redact.scrub_address(str(call.get('url', '')))
    (folder / 'calls.json').write_text(json.dumps(calls, indent=1, ensure_ascii=False) + '\n')  # call stacks: private
    (folder / 'after.json').write_text(json.dumps(after, indent=1, ensure_ascii=False) + '\n')
    page_probes.save_markup(run, folder / 'after.html')
    page_probes.save_wall(run, folder / 'after-wall.json')
    (folder / 'cookies.json').write_text(json.dumps(jar, indent=1, ensure_ascii=False) + '\n')  # values: private
    (folder / 'storage.json').write_text(json.dumps(browser.storage(run), indent=1, ensure_ascii=False) + '\n')
    try:
        requests = json.loads(browser.run(run, ['--json', 'network', 'requests']).stdout)['data']['requests']
    except (ValueError, KeyError, TypeError):
        requests = []
    for logged in requests:
        if isinstance(logged, dict):
            redact.scrub_request(logged)  # a sign-in the owner typed must not rest on disk
    (folder / 'requests.json').write_text(json.dumps(requests, indent=1, ensure_ascii=False) + '\n')
    record = json.loads((folder / 'step.json').read_text())
    gained_session = set(after.get('cookies', [])) - set(before.get('cookies', [])) \
        or any(set(after.get(area) or []) - set(before.get(area) or []) for area in ('local', 'session'))
    if notes.get('sign_in') and record['by'] == 'owner' and gained_session:
        notes['signed_in'] = True  # the owner's step left a cookie or a storage key behind
    record['ended'] = datetime.now().isoformat(timespec='seconds')
    (folder / 'step.json').write_text(json.dumps(record, indent=1, ensure_ascii=False) + '\n')
    notes['open_step'] = None
    runs.save_notes(run, notes)
    print(f"step {step} '{record['label']}' ended: {len(requests)} requests")
    print("next: web-teardown step begin '<the next step>', web-teardown journey <another>, or web-teardown analyze")
    return 0


def state(run) -> tuple[dict, list]:
    """The page's address, title, document, text length, History API log, storage keys and cookie names,
    and the cookie jar they come from (values: a secret, kept by the caller in the private folder)."""
    try:
        found = json.loads(browser.run(run, ['--json', 'eval', STATE]).stdout)['data']['result'] or {}
    except (ValueError, KeyError, TypeError):
        found = {}
    if not isinstance(found, dict):
        found = {}
    try:
        jar = json.loads(browser.run(run, ['--json', 'cookies']).stdout)['data']['cookies']
        found['cookies'] = sorted({str(cookie.get('name')) for cookie in jar})  # names only: values are secrets
    except (ValueError, KeyError, TypeError):
        jar, found['cookies'] = [], []
    return found, jar
