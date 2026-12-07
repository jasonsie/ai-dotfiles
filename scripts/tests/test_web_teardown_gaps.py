"""web-teardown: the gaps the walkthroughs found (ticket #182), tested through the command as the rest are.

Recordings are built here, entry by entry, so each expected value is written beside what produces it.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_gaps.py' -v
"""
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import threading
import unittest

from test_web_teardown import FIXTURES, TOOLS, Teardown

SHOP = 'https://shop.example'
SECRETS = ('SECRET-GAPS-QUERY', 'SECRET-GAPS-BODY')


def entry(url, kind='Script', text='', wire=None, status=200, mime=None, headers=(), at=0, method='GET'):
    """One HAR entry as agent-browser records it: `content.size` and `bodySize` count wire bytes."""
    mime = mime or {'Document': 'text/html', 'Script': 'text/javascript', 'Stylesheet': 'text/css',
                    'Image': 'image/png', 'Font': 'font/woff2', 'Fetch': 'application/json'}.get(kind, 'text/plain')
    size = len(text.encode()) if wire is None else wire
    content = {'size': size, 'mimeType': mime}
    if text:
        content['text'] = text
    return {'startedDateTime': f'2026-12-02T10:00:{at // 1000:02d}.{at % 1000:03d}Z', 'time': 10, '_resourceType': kind,
            'request': {'method': method, 'url': url, 'headers': []},
            'response': {'status': status, 'bodySize': size, 'content': content,
                         'headers': [{'name': name, 'value': value} for name, value in headers]}}


def har(*entries):
    return {'log': {'entries': list(entries)}}


class Gaps(Teardown):
    def captured(self, first, html='<html><body>x</body></html>', url=SHOP + '/', start=(), files=None):
        """A run that captured one page with this traffic and rendered HTML, then these capture files."""
        recording, rendered = self.root / 'first.har', self.root / 'rendered.html'
        recording.write_text(json.dumps(first))
        rendered.write_text(html)
        self.env.update(STUB_HAR=str(recording), STUB_HTML=str(rendered), STUB_URL=url)
        self.run_folder = self.start(*start, url=url)
        self.command('capture')
        for name, data in (files or {}).items():
            path = self.run_folder / 'capture/p01' / name
            path.write_text(data if isinstance(data, str) else json.dumps(data))
        return self.run_folder

    def command(self, *args):
        code, out, err = self.run_cmd(*args)
        self.assertEqual(code, 0, out + err)
        return out

    def analyzed(self):
        """The evidence by question; no planted secret in it, in the report folder, in the agent's anatomy or output."""
        self.output = self.command('analyze')
        self.report = Path(self.notes(self.run_folder)['report_dir'])
        written = [self.output] + [path.read_text() for path in (
            self.run_folder / 'evidence.json', *self.report.rglob('*'), *(self.run_folder / 'anatomy').rglob('*.json'))
            if path.is_file()]
        for secret in SECRETS:
            for text in written:
                self.assertNotIn(secret, text)
        return json.loads((self.run_folder / 'evidence.json').read_text())['questions']

    def artifact(self, name, page='p01'):
        return (self.report / 'anatomy' / page / name).read_text()

    def blocks(self, text, kind=None):
        found = [[line.strip() for line in block.splitlines()]
                 for block in re.findall(r'^```mermaid\n(.*?)^```$', text, re.M | re.S)]
        return [block for block in found if not kind or block[0].split()[0] == kind]


class TimelineSizeTest(Gaps):
    DOCUMENT = '<html><body>' + 'a' * 87 + '</body></html>'  # 113 bytes

    def load(self, **files):
        self.captured(har(
            entry(SHOP + '/', 'Document', self.DOCUMENT, wire=60),
            entry(SHOP + '/main.js?token=SECRET-GAPS-QUERY', text='x' * 5000, wire=900, at=20),
            entry(SHOP + '/hero.png', 'Image', wire=800, at=30),
            entry('https://fonts.vendor.test/a.woff2', 'Font', wire=700, at=40)), files={
                'cache-state.json': {'resources': [
                    {'name': SHOP + '/hero.png', 'type': 'img', 'transfer': 0, 'encoded': 800, 'decoded': 2500,
                     'delivery': 'cache', 'status': 200},
                    {'name': 'https://fonts.vendor.test/a.woff2', 'type': 'css', 'transfer': 0, 'encoded': 0,
                     'decoded': 0, 'delivery': '', 'status': 0}], 'workers': [], 'caches': []}, **files})
        self.analyzed()
        return self.artifact('timeline.md')

    def test_the_timeline_says_which_size_is_on_the_wire_and_which_decoded(self):
        text = self.load()
        self.assertIn('| Wire size | Decoded size |', text)
        self.assertRegex(text, r'\| script \| 900 \| 5000 \|')
        self.assertRegex(text, r'\| image \| 800 \| 2500 \|', 'Resource Timing has the size the HAR holds no body for')
        self.assertRegex(text, r'\| font \| 700 \|  \|', 'a cross-origin resource may report no decoded size')

    def test_the_pies_chart_decoded_sizes_and_say_where_only_the_wire_size_was_known(self):
        text = self.load()
        types, parties = self.blocks(text, 'pie')[:2]
        self.assertEqual(types[1], 'title Bytes by type, decoded')
        self.assertEqual(sorted(types[2:]), ['"document" : 113', '"font" : 700', '"image" : 2500', '"script" : 5000'])
        self.assertEqual(sorted(parties[2:]), ['"first party" : 7613', '"vendor.test" : 700'])
        self.assertIn('1 request has no decoded size and is counted by its wire size', text)

    def test_inspect_timeline_names_both_sizes(self):
        self.load()
        out = self.command('inspect', 'timeline', 'p01')
        self.assertIn('900 B wire, 4.9 KB decoded', out)

    def test_an_untraced_waterfall_says_nothing_of_render_blocking(self):
        text = self.load()
        self.assertEqual(self.blocks(text, 'gantt')[0][1], 'title Load waterfall (ms)')
        self.assertNotIn('red bars', text)


class SecondVisitTest(Gaps):
    def load(self):
        first = [entry(SHOP + '/', 'Document', '<html></html>'), entry(SHOP + '/main.js', text='main()', at=10),
                 entry(SHOP + '/hero.png', 'Image', wire=800, at=20),
                 entry('https://fonts.vendor.test/a.woff2', 'Font', wire=700, at=30),
                 entry(SHOP + '/collect?token=SECRET-GAPS-QUERY', 'Fetch', method='POST', wire=100, at=40),
                 entry(SHOP + '/once.js', text='once()', at=50),
                 entry('https://fonts.vendor.test/b.woff2', 'Font', wire=600, at=60)]
        timing = lambda url, transfer, size, delivery: {  # noqa: E731
            'name': url, 'type': 'script', 'transfer': transfer, 'encoded': size, 'decoded': size, 'delivery': delivery}
        self.captured(har(*first), files={
            'second.har': har(*first[:5], entry('https://fonts.vendor.test/b.woff2', 'Font', wire=0, at=60)),
            'cache-state.json': {'workers': [], 'caches': [], 'resources': [
                timing(SHOP + '/', 300, 13, ''), timing(SHOP + '/main.js', 0, 6, 'cache'),
                timing(SHOP + '/hero.png', 120, 800, 'cache'), timing('https://fonts.vendor.test/a.woff2', 0, 0, '')]}})
        return self.analyzed()

    def test_each_request_says_how_the_second_visit_got_it(self):
        self.load()
        text = self.artifact('timeline.md')
        rows = [line.split(' | ') for line in text.splitlines() if re.match(r'\| \d+ \|', line)]
        column = next(line for line in text.splitlines() if line.startswith('| # |')).split(' | ').index('Second visit')
        self.assertEqual([row[column] for row in rows],
                         ['fetched', 'from cache', 'revalidated (304)', 'not measurable', 'requested again', 'not requested',
                          'no bytes on the wire'])
        found = json.loads((self.run_folder / 'anatomy/p01/timeline.json').read_text())['requests']
        self.assertEqual(found[1]['second_visit'], 'from cache')

    def test_the_second_visits_sources_are_a_pie_with_the_counts_the_caching_evidence_has(self):
        evidence = self.load()
        [pie] = [block for block in self.blocks(self.artifact('timeline.md'), 'pie') if 'Second visit' in block[1]]
        self.assertEqual(pie[1:], ['title Second visit, 4 resources', '"from cache" : 1', '"revalidated (304)" : 1',
                                   '"fetched" : 1', '"not measurable" : 1'])
        total = next(i for i in evidence['caching'] if i['kind'] == 'second-load' and i['name'] == 'all')
        self.assertEqual(total['value'], '1 from cache, 1 revalidated (304), 1 fetched, 1 not measurable')

    def test_inspect_timeline_shows_the_second_visit_per_request(self):
        self.load()
        out = self.command('inspect', 'timeline', 'p01')
        line = next(line for line in out.splitlines() if '/main.js' in line)
        self.assertIn('second visit: from cache', line)

    def test_without_a_second_load_the_timeline_says_so(self):
        self.captured(har(entry(SHOP + '/', 'Document', '<html></html>')))
        for name in ('second.har', 'cache-state.json'):
            (self.run_folder / 'capture/p01' / name).unlink(missing_ok=True)
        self.analyzed()
        self.assertIn('No second load was recorded', self.artifact('timeline.md'))


class RunGraphTest(Gaps):
    def mindmap(self, name):
        text = (self.report / 'anatomy' / name).read_text()
        return re.search(r'^```mermaid\n(mindmap\n.*?)^```$', text, re.M | re.S).group(1).splitlines()

    def test_the_route_tree_is_a_mindmap_of_the_kinds_of_address(self):
        paths = ['/about', *(f'/docs/{word}' for word in ('alpha', 'beta', 'gamma', 'delta', 'epsilon')),
                 '/blog/my-first-post', '/blog/the-second-post', '/blog/archive']
        html = ''.join(f'<a href="{path}?token=SECRET-GAPS-QUERY">x</a>' for path in paths)
        self.captured(har(entry(SHOP + '/', 'Document', html),
                          entry(SHOP + '/app.js', text='const routes=[{path:"/admin/users"}]', at=10)), html)
        evidence = self.analyzed()
        self.assertEqual(self.mindmap('routes.md'), [
            'mindmap',
            '  root((shop.example))',
            '    n1[page: /, 1 address]',
            '    n2[pages: /docs/*?token=*, 5 addresses]',
            '    n3[section: /blog, 3 addresses]',
            '      n4[pages: /blog/*?token=*, 2 addresses]',
            '      n5[page: /blog/archive?token=*, 1 address]',
            '    n6[page: /about?token=*, 1 address]',
            '    n7[declared, not seen: /admin/users]'])
        [item] = [i for i in evidence['routing'] if i['kind'] == 'route-tree']
        self.assertIn('anatomy/routes.md', item['value'])

    def test_accessibility_findings_are_charted_by_impact_with_each_rule_counted_once(self):
        audit = {'success': True, 'counts': {'violations': 3}, 'violations': [
            {'id': 'image-alt', 'impact': 'critical', 'help': 'Images have alt text', 'nodeCount': 2,
             'nodes': [{'html': '<img src="SECRET-GAPS-BODY">'}]},
            {'id': 'color-contrast', 'impact': 'serious', 'help': 'Contrast', 'nodeCount': 4},
            {'id': 'label', 'impact': 'serious', 'help': 'Labels', 'nodeCount': 1}],
            'incomplete': [{'id': 'frame-title', 'impact': 'minor', 'nodeCount': 1}]}
        self.captured(har(entry(SHOP + '/', 'Document', '<html></html>')), start=('--page', SHOP + '/', '--page', SHOP + '/b'))
        for page in ('p01', 'p02'):
            (self.run_folder / f'capture/{page}/a11y.json').write_text(json.dumps(audit))
        evidence = self.analyzed()
        text = (self.report / 'anatomy/accessibility.md').read_text()
        chart, undecided = self.blocks(text, 'xychart-beta')
        self.assertIn('bar [0, 0, 0, 1]', undecided, 'what axe could not decide is charted apart')
        self.assertEqual(chart[1:], ['title "Accessibility findings by impact"', 'x-axis [critical, serious, moderate, minor]',
                                     'y-axis "rules violated" 0 --> 2', 'bar [1, 2, 0, 0]'])
        self.assertIn('| serious | 2 | 5 | color-contrast, label |', text, 'elements: the most flagged on one page, per rule')
        [item] = [i for i in evidence['accessibility'] if i['kind'] == 'by-impact']
        self.assertEqual(item['value'], 'violated: critical 1, serious 2, moderate 0, minor 0; '
                                        'undecided: critical 0, serious 0, moderate 0, minor 1; anatomy/accessibility.md')


class RouteDefinitionTest(Gaps):
    APP = ('const routes=[{path:"ai",loadComponent:()=>import("./chunk-AI.js")},\n'
           '{path:Ps.HOME,loadChildren:()=>import("./chunk-HOME.js")},\n'
           '{path:"old",redirectTo:"ai"},{path:"team",component:TeamPage,title:"SECRET-GAPS-BODY"}];\n'
           'const icon={path:"M12 2L3 4",component:Icon};')

    def test_routes_the_scripts_define_are_routing_evidence_with_file_and_line(self):
        self.captured(har(entry(SHOP + '/', 'Document', '<html></html>'), entry(SHOP + '/app.js', text=self.APP, at=10),
                          entry(SHOP + '/ai', 'Fetch', at=20)))
        routing = self.analyzed()['routing']
        defined = [(i['name'], i['value'], i['source']['line']) for i in routing if i['kind'] == 'route-definition']
        self.assertEqual(defined, [
            ('ai', 'loadComponent: https://shop.example/chunk-AI.js', 1),
            ('{Ps.HOME}', 'loadChildren: https://shop.example/chunk-HOME.js', 2),
            ('old', 'redirects to ai', 3),
            ('team', 'component TeamPage', 3)])
        self.assertTrue(all(i['source']['request'].endswith('/app.js') for i in routing if i['kind'] == 'route-definition'))
        table = {i['name']: i for i in routing if i['kind'] == 'route'}
        self.assertEqual((table['/team']['value'], table['/team']['flags']['kind']), ('route definition in code', '/team'))
        self.assertNotIn('/{Ps.HOME}', table, 'a computed path is no address')
        self.assertNotIn('/old', table, 'a redirect serves no page of its own')


class FrameworkVersionTest(Gaps):
    def versions(self, **kwargs):
        self.captured(**kwargs)
        return {i['name']: (i['value'], i['flags']['from']) for i in self.analyzed()['stack-and-hosting']
                if i['kind'] == 'framework'}

    def test_the_angular_version_the_page_names_is_stack_evidence(self):
        found = self.versions(first=har(entry(SHOP + '/', 'Document', '<app-root></app-root>')),
                              html='<html><body><app-root ng-version="22.3.2+sha-1a2b3c">x</app-root></body></html>')
        self.assertEqual(found, {'Angular': ('22.3.2', 'the ng-version attribute')})

    def test_next_js_and_react_versions_come_from_their_own_markers(self):
        known = self.root / 'globals.json'
        known.write_text(json.dumps({'next.version': '15.1.0'}))
        self.env['STUB_GLOBALS'] = str(known)
        found = self.versions(first=har(entry(SHOP + '/', 'Document', '<html></html>'), entry(
            SHOP + '/react.js', text='var a={bundleType:0,version:"19.1.0",rendererPackageName:"react-dom"};', at=10)))
        self.assertEqual(found, {'Next.js': ('15.1.0', 'window.next.version'),
                                 'React': ('19.1.0', "react-dom's own version in the served code")})


class BundledLibraryTest(Gaps):
    MARKED = {  # one line each of what each library's shipped code keeps
        'Shiki': 'console.warn(`[Shiki] ${n} instances have been created.`)',
        'Oniguruma (WebAssembly)': 'export{X as default,X as getWasmInstance,v as wasmBinaryPromise};',
        'OGL': 'return console.warn(`Active uniform ${n} has not been supplied`)',
        'three.js': 'window.__THREE__=r;',
        'Monaco': 'const e=globalThis.MonacoEnvironment;',
        'CodeMirror': 'throw new RangeError("Unrecognized extension value in extension set ("+e+").")',
        'highlight.js': 'return{highlight:a,highlightAuto:b}',
        'Prism': 'if(t.disableWorkerMessageHandler)return t;',
        'Lottie': 'window.bodymovin=lt;',
        'GSAP': '(w.gsapVersions||(w.gsapVersions=[])).push(v);',
        'Chart.js': 'throw new Error("Canvas is already in use. Chart with ID \'"+e.id)',
        'D3': 'throw new Error("too late; already scheduled");',
        'Leaflet': 'k(e,"leaflet-pane leaflet-"+t)',
        'Mapbox GL': 'e.classList.add("mapboxgl-canvas")',
    }
    PROSE = ('const font="Menlo,Monaco,Consolas";const docs="Use prism, gsap, lottie, d3, leaflet or three.js";'
             'const css=".cm-editor{} .hljs-keyword{} .leaflet-pane{}";')

    def test_libraries_inside_chunks_are_named_with_the_chunk_and_line(self):
        chunks = [entry(f'{SHOP}/chunk-{n}.js', text=f'// {n}\n{code}', at=10 + n)
                  for n, code in enumerate(self.MARKED.values())]
        self.captured(har(entry(SHOP + '/', 'Document', '<html></html>'), *chunks))
        found = {i['name']: (i['source']['request'].rsplit('/', 1)[-1], i['source']['line'])
                 for i in self.analyzed()['stack-and-hosting'] if i['kind'] == 'library'}
        self.assertEqual(found, {name: (f'chunk-{n}.js', 2) for n, name in enumerate(self.MARKED)})
        scripts = self.artifact('scripts.md')
        self.assertIn('Framework runtime and libraries: Shiki', scripts)

    def test_a_mention_is_not_a_library(self):
        self.captured(har(entry(SHOP + '/', 'Document', '<html></html>'), entry(SHOP + '/docs.js', text=self.PROSE, at=10)))
        self.assertEqual([i for i in self.analyzed().get('stack-and-hosting', []) if i['kind'] == 'library'], [])


class EncodedDataWindowTest(Gaps):
    BLOB = ('H4sIAAAAAAAAA8y9' + 'DZAl13Uedu7t' * 60 + 'ogl' + 'B3G4OiVlyd7mU' * 60 + 'ogl' + 'gFkIgqC5CHdm' * 20)

    def test_a_match_in_the_code_shows_and_matches_inside_encoded_data_are_counted_as_such(self):
        code = 'const ogl=new Renderer();var w=atob(`' + self.BLOB + '`);' + 'x();' * 100 + 'ogl.render()'
        self.captured(har(entry(SHOP + '/', 'Document', '<html></html>'), entry(SHOP + '/gl.js', text=code, at=10)))
        self.analyzed()
        out = self.command('inspect', 'code', 'gl.js', '--find', 'ogl')
        self.assertIn('found 4 times', out)
        self.assertIn('const ogl=new Renderer()', out)
        self.assertIn('ogl.render()', out)
        self.assertIn(f'2 more lie inside {len(self.BLOB):,} characters of encoded data (line 1)', out)
        self.assertNotIn(self.BLOB[40:80], out)

    def test_a_text_found_only_inside_encoded_data_says_it_names_nothing_in_the_code(self):
        code = 'var w=atob(`' + self.BLOB + '`);'
        self.captured(har(entry(SHOP + '/', 'Document', '<html></html>'), entry(SHOP + '/wasm.js', text=code, at=10)))
        self.analyzed()
        out = self.command('inspect', 'code', 'wasm.js', '--find', 'ogl')
        self.assertIn('found 2 times', out)
        self.assertIn('all of them lie inside', out)
        self.assertIn('not names in the code', out)
        self.assertNotIn('<redacted>', out)


class HydrationProofTest(Gaps):
    MAIN = (FIXTURES / 'anatomy/angular/main-QC4S.js')
    CONTRACT = '<script id="ng-event-dispatch-contract">window.__jsaction_bootstrap=function(){};</script>'
    STATE = ('<script id="ng-state" type="application/json">{"__nghData__":[],"2931":{"b":{"secret":"SECRET-GAPS-BODY"},'
             '"h":{},"s":200,"st":"OK","u":"https://shop.example/api/list","rt":"json"}}</script>')
    BLOCK = '<div ngb="d0" jsaction="click:;keydown:;">server</div>'

    def boot(self, body):
        html = f'<html><body>{body}<app-root ngh="0"></app-root><script src="main.js" type="module"></script></body></html>'
        self.captured(har(entry(SHOP + '/', 'Document', html), entry(SHOP + '/main.js', text=self.MAIN.read_text(), at=10)),
                      html)
        evidence = self.analyzed()
        scripts = json.loads((self.run_folder / 'anatomy/p01/scripts.json').read_text())['scripts']
        main = next(s for s in scripts if s['name'] == 'main.js')
        [bootstrap] = [i for i in evidence['rendering'] if i['kind'] == 'bootstrap']
        return bootstrap['value'], {f['name']: f['state'] for f in main['features']}

    def test_defaults_only_ship_until_the_page_proves_them_on(self):
        value, features = self.boot('')
        self.assertIn('provideClientHydration() with its defaults: withHttpTransferCache() (ships), '
                      'withIncrementalHydration() (ships), withEventReplay() (ships)', value)
        self.assertEqual({features[name] for name in ('withEventReplay', 'withIncrementalHydration',
                                                      'withHttpTransferCache')}, {'ships'})
        self.assertIn('| withEventReplay | ships |', self.artifact('scripts.md'))

    def test_each_feature_is_on_only_with_its_own_proof_in_the_page(self):
        value, features = self.boot(self.CONTRACT + self.BLOCK + self.STATE)
        self.assertEqual((features['withEventReplay'], features['withHttpTransferCache'],
                          features['withIncrementalHydration'], features['withViewTransitions']),
                         ("on: the HTML's dispatch contract", 'on: 1 HTTP response in the state payload',
                          'on: 1 ngb block in the server HTML', 'ships'))
        self.assertIn("withEventReplay() (on: the HTML's dispatch contract)", value)
        self.assertIn('withIncrementalHydration() (on: 1 ngb block in the server HTML)', value)


class DeferTriggerTest(Gaps):
    MAIN = ('const env={ɵɵdefer:Lv,ɵɵdeferWhen:Pv,ɵɵdeferOnViewport:tE,ɵɵdeferOnTimer:qv,ɵɵdeferPrefetchOnIdle:Bv,'
            'ɵɵdeferHydrateOnInteraction:eE,ɵɵdeferOnHover:Yv};\n'
            'function Lv(a,b){le("NgDefer")}\n'
            'function A(e){e&1&&(Lv(2,1,Qn),Bv(),tE(0,-1)),e&2&&Pv(t.show())}\n'
            'function B(e){Lv(5,3),qv(500),eE()}\n'
            'function C(e){Lv(9,4)}\n'
            'export{Lv as Nr,Yv as zz}')
    CHUNK = 'import{Nr as q,zz as h}from"./main.js";\nfunction D(e){q(7,4),h(0)}'
    HTML = ('<html><body><div ngb="d0" jsaction="click:;keydown:;">a</div><p ngb="d0" jsaction="click:;keydown:;">b</p>'
            '<div ngb="d1" jsaction="mouseenter:;mouseover:;focusin:;">c</div><div ngb="d2">d</div>'
            '<script src="main.js" type="module"></script><script src="chunk.js" type="module"></script></body></html>')

    def load(self):
        self.captured(har(entry(SHOP + '/', 'Document', self.HTML), entry(SHOP + '/main.js', text=self.MAIN, at=10),
                          entry(SHOP + '/chunk.js', text=self.CHUNK, at=20)), self.HTML)
        return self.analyzed()

    def test_each_deferred_block_lists_the_triggers_the_compiled_code_names(self):
        self.load()
        scripts = json.loads((self.run_folder / 'anatomy/p01/scripts.json').read_text())['scripts']
        found = {s['name']: [(d['line'], d['triggers']) for d in s['deferred']] for s in scripts}
        self.assertEqual(found['main.js'], [(3, ['prefetch on idle', 'on viewport', 'when']),
                                            (4, ['on timer(500 ms)', 'hydrate on interaction']), (5, [])])
        self.assertEqual(found['chunk.js'], [(2, ['on hover'])], 'a trigger imported under another name')
        self.assertIn('| none named |', self.artifact('scripts.md'))

    def test_the_html_names_the_triggers_of_its_incremental_hydration_blocks(self):
        evidence = self.load()
        [marker] = [i for i in evidence['rendering'] if i['name'] == 'incremental-hydration']
        self.assertEqual(marker['value'], '3 blocks: d0 hydrate on interaction, d1 hydrate on hover, '
                                          'd2 with no trigger named in the HTML')
        [blocks] = [i for i in evidence['rendering'] if i['kind'] == 'deferred']
        self.assertIn('4 deferred blocks', blocks['value'])
        self.assertIn('on viewport 1', blocks['value'])


class HashedNameTest(Gaps):
    HASHED = ('chunk-CLPOnGin.js', 'chunk-QHZJXKVB.js', 'chunk-YpXBul_U.js', 'index-DTaWvBnE.css', 'main-C5v0e6wx.js',
              'app.3f9a1c2b.js')
    PLAIN = ('polyfills.js', 'vendor-ReactDOM.js', 'app-MainMenu.js', 'Inter-SemiBold.woff2', 'OpenSans-ExtraBold.woff2',
             'theme-DarkMode.css', 'style-new-2024.css', 'bootstrap.min.js', 'chunk-vendors.js')

    def naming(self, names):
        kinds = {'js': 'Script', 'css': 'Stylesheet', 'woff2': 'Font'}
        assets = [entry(f'{SHOP}/assets/{name}', kinds[name.rsplit('.', 1)[1]], at=10 + n,
                        headers=[('Cache-Control', 'public, max-age=31536000, immutable')]) for n, name in enumerate(names)]
        self.captured(har(entry(SHOP + '/', 'Document', '<html></html>'), *assets))
        [item] = [i for i in self.analyzed()['caching'] if i['kind'] == 'asset-naming']
        return item['flags']

    def test_mixed_case_and_letter_only_hashes_count_as_content_hashes(self):
        self.assertEqual(self.naming(self.HASHED), {'hashed': 6, 'long-lived': 6})

    def test_words_in_a_file_name_do_not(self):
        self.assertEqual(self.naming(self.PLAIN), {'long-lived': 9, 'long-lived-unhashed': 9})


class UnknownPathTest(Gaps):
    MADE_UP = SHOP + '/no-such-page-7f3k9q'
    FRONT = '<html><head><script src="/app.js"></script></head><body><div id="root"></div></body></html>'
    ARTICLE = '<html><body><h1>Spring mugs</h1><p>' + 'Mugs for every desk. ' * 20 + '</p></body></html>'

    def checked(self, answer, front=FRONT):
        table = self.root / 'fetch.json'
        table.write_text(json.dumps({self.MADE_UP: answer}))
        self.env['STUB_FETCH'] = str(table)
        self.captured(har(entry(SHOP + '/', 'Document', front)), start=('--extra-checks',))
        self.said = self.command('checks') + self.command('checks')
        found = [i for i in self.analyzed()['routing'] if i['kind'] == 'unknown-path']
        [item] = found
        return item['value'], item['flags']['answer']

    def test_a_404_is_a_real_one_and_is_asked_for_once(self):
        value, answer = self.checked({'status': 404, 'type': 'text/html', 'text': '<h1>Not found SECRET-GAPS-BODY</h1>'})
        self.assertEqual((value, answer), ('a real 404: status 404', 'real-404'))
        asked = [call for call in self.calls('agent-browser') if 'no-such-page' in ' '.join(call[1])]
        self.assertEqual(len(asked), 1, 'one request, however often checks runs')
        self.assertIn('a real 404', self.said)

    def test_the_front_pages_own_document_is_a_single_page_app_fallback(self):
        self.assertEqual(self.checked({'status': 200, 'type': 'text/html; charset=utf-8', 'text': self.FRONT}),
                         ("a single-page-app fallback: status 200 with the front page's own document", 'spa-fallback'))

    def test_another_empty_shell_is_a_fallback_too(self):
        shell = '<html><head><script src="/shell.js"></script></head><body><app-root></app-root></body></html>'
        self.assertEqual(self.checked({'status': 200, 'type': 'text/html', 'text': shell}, front=self.ARTICLE),
                         ('a single-page-app fallback: status 200 with an empty shell that scripts fill', 'spa-fallback'))

    def test_a_page_of_its_own_with_status_200_is_a_soft_404(self):
        page = '<html><body><h1>Page not found</h1><p>' + 'SECRET-GAPS-BODY try the menu. ' * 12 + '</p></body></html>'
        self.assertEqual(self.checked({'status': 200, 'type': 'text/html', 'text': page}, front=self.ARTICLE),
                         ('a soft 404: status 200 with a page of its own that says it was not found', 'soft-404'))

    def test_a_redirect_names_where_it_led(self):
        value, answer = self.checked({'status': 200, 'type': 'text/html', 'text': self.ARTICLE, 'redirected': True,
                                      'url': SHOP + '/?token=SECRET-GAPS-QUERY'}, front=self.ARTICLE)
        self.assertEqual((value, answer), ('redirects to /?token=<redacted>, which answers 200', 'redirect'))

    def test_without_the_extra_checks_no_such_request_is_made(self):
        self.captured(har(entry(SHOP + '/', 'Document', self.FRONT)))
        code, out, err = self.run_cmd('checks')
        self.assertNotEqual(code, 0)
        self.assertEqual([call for call in self.calls('agent-browser') if 'no-such-page' in ' '.join(call[1])], [])


class SiblingKindTest(Gaps):
    def test_leaves_that_are_one_kind_of_page_group_together(self):
        paths = (FIXTURES / 'gaps/docs-site.txt').read_text().split()
        html = ''.join(f'<a href="{path}">x</a>' for path in paths)
        self.captured(har(entry(SHOP + '/', 'Document', html)), html)
        self.analyzed()
        kinds = json.loads((self.run_folder / 'anatomy/routes.json').read_text())['kinds']
        self.assertEqual(kinds, {
            '/': 1, '/cli': 1,
            '/cli/*': 6,  # add, build and the four sections' own pages
            '/cli/*/*': 14,  # a section of many beside sections that repeat each other's commands
            '/api/aria/*/guide/aria/*': 5,  # one shape under different names
            '/guide/*': 6, '/guide/*/*': 6,  # a stray deeper page joins the sections' shared kind
            '/dashboard/settings/profile': 1, '/dashboard/settings/security': 1, '/dashboard/billing/invoices': 1,
            '/dashboard/billing/plans': 1, '/dashboard/team/members': 1,  # five different pages stay five
        })


class KnownHostTest(Gaps):
    HOSTS = {'fonts.googleapis.com': 'Google Fonts', 'fonts.gstatic.com': 'Google Fonts', 'cdn.jsdelivr.net': 'jsDelivr',
             'cdnjs.cloudflare.com': 'cdnjs', 'unpkg.com': 'unpkg', 'ajax.googleapis.com': 'Google Hosted Libraries',
             'd111abcdef8.cloudfront.net': 'Amazon CloudFront', 'use.typekit.net': 'Adobe Fonts',
             'o42.ingest.us.sentry.io': 'Sentry', 'fonts.unknown.example': 'unknown service',
             'notunpkg.com': 'unknown service', 'unpkg.com.evil.test': 'unknown service'}

    def test_common_hosts_get_a_service_without_a_fingerprint(self):
        self.captured(har(entry(SHOP + '/', 'Document', '<html></html>'),
                          *(entry(f'https://{host}/a.woff2', 'Font', at=10 + n) for n, host in enumerate(self.HOSTS))))
        found = {i['name']: i for i in self.analyzed()['stack-and-hosting'] if i['kind'] == 'third-party'}
        self.assertEqual({host: item['value'] for host, item in found.items()}, self.HOSTS)
        self.assertEqual(found['unpkg.com']['flags']['named-by'], 'its host name')
        self.assertNotIn('named-by', found['notunpkg.com']['flags'])


class GapsSite:
    """A local single-page app: a compressed, long-cached bundle, an image without alternative text, and
    the front page for every address."""

    PAGE = (b'<!DOCTYPE html><html lang="en"><head><title>Gaps</title></head><body><main ng-version="22.1.0">'
            b'<h1>Mugs</h1><img src="/mug.svg"><a href="/about">about</a></main>'
            b'<script src="/main-CLPOnGin.js"></script></body></html>')
    SCRIPT = b'window.next={version:"15.2.0"};const routes=[{path:"cart",component:Cart}];function Cart(){}\n' \
        + b'// SECRET-GAPS-BODY filler\n' * 200
    SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"/>'

    def __init__(self):
        site = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                kind, body, extra = 'text/html; charset=utf-8', site.PAGE, [('Cache-Control', 'no-cache')]
                if self.path == '/main-CLPOnGin.js':
                    kind, body = 'text/javascript', gzip.compress(site.SCRIPT)
                    extra = [('Content-Encoding', 'gzip'), ('Cache-Control', 'public, max-age=31536000, immutable')]
                elif self.path == '/mug.svg':
                    kind, body = 'image/svg+xml', site.SVG
                self.send_response(200)
                for name, value in [('Content-Type', kind), ('Content-Length', str(len(body))), *extra]:
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)

            do_POST = do_GET

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}'

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@unittest.skipUnless(TOOLS, 'the pinned tools are not installed')
class GapsEndToEndTest(Gaps):
    def setUp(self):
        super().setUp()
        self.tools.parent.mkdir(parents=True)
        self.tools.symlink_to(TOOLS, target_is_directory=True)
        self.site = GapsSite()
        self.addCleanup(self.site.close)

    def test_a_real_browser_run_shows_the_new_facts(self):
        self.command('start', self.site.url + '/', '--extra-checks')
        self.run_folder = self.state / 'runs' / (self.state / 'current').read_text().strip()
        self.addCleanup(self.run_cmd, 'end')
        self.command('capture')
        self.command('checks')
        evidence = self.analyzed()
        rows = {row['url'].rsplit('/', 1)[-1]: row for row in
                json.loads((self.run_folder / 'anatomy/p01/timeline.json').read_text())['requests']}
        script = rows['main-CLPOnGin.js']
        self.assertEqual(script['decoded'], len(GapsSite.SCRIPT))
        self.assertLess(script['size'], script['decoded'])
        self.assertEqual(script['second_visit'], 'from cache')
        timeline = self.artifact('timeline.md')
        self.assertIn('red bars block rendering', timeline, 'this load was traced')
        self.assertTrue(any('Second visit' in block[1] for block in self.blocks(timeline, 'pie')))
        stack = evidence['stack-and-hosting']
        self.assertEqual({i['name']: i['value'] for i in stack if i['kind'] == 'framework'},
                         {'Angular': '22.1.0', 'Next.js': '15.2.0'})
        routing = {i['kind']: i for i in evidence['routing']}
        self.assertEqual(routing['unknown-path']['flags']['answer'], 'spa-fallback')
        self.assertEqual(routing['route-definition']['value'], 'component Cart')
        self.assertEqual(next(i for i in evidence['caching'] if i['kind'] == 'asset-naming')['flags']['hashed'], 1)
        self.assertIn('xychart-beta', (self.report / 'anatomy/accessibility.md').read_text())
        self.assertIn('mindmap', (self.report / 'anatomy/routes.md').read_text())


if __name__ == '__main__':
    unittest.main()
