"""What a script does when it runs: the call that starts the app with its options, the routes it
declares and the blocks it defers.

Read by name where the code keeps names (unminified code, public properties). A minified Angular
bundle renames its functions, so there the same facts come from what survives minification: the
shape of the CLI's main.ts, the provider functions' own bodies, and the usage marks the runtime
records ("NgEventReplay"); those are labelled inferred. Only names, paths and lines come out, never
the code's own values.
"""
from __future__ import annotations

import re

from . import proof
from .brackets import balanced
from .regions import public_words

NAMED = re.compile(r'(?<![\w$"\'`])(bootstrapApplication|bootstrapModule|hydrateRoot|createRoot|createSSRApp|createApp'
                   r'|ReactDOM\.render|ReactDOM\.hydrate|kit\.start)\)?\s*\(')
REACT_OPTIONS = ('onRecoverableError', 'onCaughtError', 'onUncaughtError', 'identifierPrefix', 'formState')
LONGEST = 20_000  # characters of one call, list or function body worth reading
DOM_CONTAINER = re.compile(r'\s*(?:document\b|[\w$.]*getElementById\(|[\w$.]*querySelector\()')
REACT = re.compile(r'rendererPackageName:\s*["\'`]react-dom|__REACT_DEVTOOLS_GLOBAL_HOOK__|react\.element|react\.transitional')
VUE = re.compile(r'__VUE_|__vue_app__')
PROVIDER = re.compile(r'\b((?:provide|with)[A-Z]\w*)\(')
MAIN_TS = re.compile(r'(?<![\w$.])[\w$]+\([\w$]+,([\w$]+)\)\.catch\(\(?([\w$]+)\)?=>console\.error\(\2\)\)')
MARKS = (('NgHydration', 'DOM hydration (provideClientHydration)'), ('NgEventReplay', 'withEventReplay'),
         ('NgIncrementalHydration', 'withIncrementalHydration'), ('NgHttpTransferCache', 'withHttpTransferCache'),
         ('NgI18nHydration', 'withI18nSupport'), ('NgRouterViewTransitions', 'withViewTransitions'),
         ('NgZoneless', 'zoneless change detection'))
ROUTER_FEATURES = ('withPreloading', 'withDebugTracing', 'withEnabledBlockingInitialNavigation',
                   'withDisabledInitialNavigation', 'withInMemoryScrolling', 'withRouterConfig', 'withHashLocation',
                   'withNavigationErrorHandler', 'withComponentInputBinding', 'withViewTransitions')  # Angular's RouterFeatureKind order
ROUTE_LOAD = re.compile(r'\b(loadComponent|loadChildren|lazy|component)\s*:\s*(?:async\s*)?(?:\(\)\s*=>|function\s*\(\)\s*\{\s*return)\s*'
                        r'import\(\s*(["\'`])([^"\'`]{1,200})\2')
PATH = re.compile(r'\bpath\s*:\s*(["\'`])([^"\'`]{0,120})\1')
COMPUTED_PATH = re.compile(r'\bpath\s*:\s*([A-Za-z_$][\w$.]{0,60})')
ROUTE_OBJECT = re.compile(
    r'\{[^{}]{0,80}?(?<![\w$])path\s*:\s*(["\'`])([\w\-./:*$\[\]]{0,120})\1\s*,[^{}]{0,120}?(?<![\w$])'
    r'(?:redirectTo\s*:\s*(["\'`])([\w\-./:*]{0,120})\3|component\s*:\s*(?!function\b|async\b)([A-Za-z_$][\w$.]{0,60})(?![\w$.]|\s*\())')
LAZY = re.compile(r'(?<![\w$])(?:React\.)?(lazy|defineAsyncComponent)\(\s*(?:async\s*)?\(\)\s*=>\s*import\(\s*(["\'`])([^"\'`]{1,200})\2')
DEFER_NAMED = 'ɵɵdefer'
TRIGGER = r'ɵɵdefer(?P<kind>Prefetch|Hydrate)?(?:On(?P<on>Idle|Immediate|Timer|Hover|Interaction|Viewport)|(?P<other>When|Never))'
RENAMED_TRIGGER = re.compile(TRIGGER + r'["\']?\s*:\s*(?P<local>[A-Za-z_$][\w$]*)')  # the compiler's own export table
NAMED_TRIGGER = re.compile(rf'(?<![\w$]){TRIGGER}(?![\w$])')
AFTER_BLOCK = 600  # characters after a block's instruction in which its triggers are called
CONDITION = re.compile(r'[\w$.()!&|<>=?:+\- ]{1,80}')  # names and operators: a `when` condition with no value in it
IMPORT = re.compile(r'\bimport\(\s*(["\'`])([^"\'`$\s]{1,200})\1')


def bracketed(text: str, at: int, opening: str, closing: str) -> str:
    """balanced, read no further than a call or list is long: a regex literal's quote or
    bracket in minified code must not send each reading to the end of the file."""
    return balanced(text[at:at + LONGEST], 0, opening, closing)


def calls_of(name: str, text: str):
    """(offset, argument text) of each call of a function, its own declaration left out."""
    for hit in re.finditer(rf'(?<![\w$.]){re.escape(name)}\(', text):
        if text[max(0, hit.start() - 9):hit.start()].endswith('function '):
            continue
        yield hit.start(), bracketed(text, hit.end() - 1, '(', ')')[1:-1]


def bootstraps(text: str, proven: dict[str, str]) -> list[tuple[int, dict]]:
    found = []
    for hit in NAMED.finditer(text):
        before = text[max(0, hit.start() - 9):hit.start()]
        whole = bracketed(text, hit.end() - 1, '(', ')')
        after = text[hit.end() - 1 + len(whole):][:600]
        if before.endswith('function ') or after.lstrip().startswith('{'):
            continue  # the library declaring it, not the app calling it
        name, arguments = hit.group(1), whole[1:-1]
        if not boots_a_page(name, arguments, after, text):
            continue
        found.append((hit.start(), {'call': name, 'basis': 'observed: called by name',
                                    'options': options(name, arguments, after, text)}))
    if not any(item['call'] == 'bootstrapApplication' for _, item in found):
        found += minified_angular(text, proven)
    return found


def boots_a_page(name: str, arguments: str, after: str, text: str) -> bool:
    """createRoot and createApp are common method names (a syntax highlighter has its own), so each
    needs a container, a mount, or its framework's runtime beside it; hydrateRoot is React's alone."""
    if name.endswith(('createRoot', 'hydrateRoot')):
        if re.match(r'\s*["\'`]', arguments):
            return False
        return name.endswith('hydrateRoot') or bool(DOM_CONTAINER.match(arguments) or REACT.search(text))
    if name == 'createApp':
        return bool(re.search(r'\.mount\(', after) or VUE.search(text))
    return True


def options(name: str, arguments: str, after: str, text: str) -> list[str]:
    if name.startswith('bootstrap'):
        config = re.search(r',\s*([A-Za-z_$][\w$]*)\s*\)?$', arguments)
        providers = arguments + (provider_list(config.group(1), text) if config else '')
        return providers_in(providers)
    if name.endswith(('hydrateRoot', 'createRoot', '.render', '.hydrate')):
        settings = [f'option {key}' for key in REACT_OPTIONS if re.search(rf'[{{,]\s*{key}\s*[:,}}]', arguments)]
        return container(arguments) + settings
    if name in ('createApp', 'createSSRApp'):
        return chain(after)
    keys = [key for key in ('node_ids', 'data', 'form', 'error', 'status', 'params', 'route')
            if re.search(rf'[{{,]\s*{key}\s*:', arguments)]
    return [f"data keys {', '.join(keys)}"] if keys else []


def provider_list(config: str, text: str) -> str:
    found = re.search(rf'(?<![\w$.]){re.escape(config)}\s*=\s*\{{\s*providers\s*:\s*\[', text)
    return bracketed(text, found.end() - 1, '[', ']') if found else ''


def providers_in(text: str) -> list[str]:
    """provideX(withY()) calls as written, their other arguments left out."""
    found, covered = [], 0
    for hit in PROVIDER.finditer(text):
        if hit.start() < covered:
            continue
        whole = bracketed(text, hit.end() - 1, '(', ')')
        covered = hit.end() - 1 + len(whole)
        found.append(f"{hit.group(1)}({', '.join(providers_in(whole[1:-1]))})")
    return found


def container(arguments: str) -> list[str]:
    if re.match(r'\s*document\s*,', arguments):
        return ['container document']
    element = re.search(r'getElementById\(\s*["\'`]([\w:-]{1,40})["\'`]', arguments)
    if element:
        return [f'container #{element.group(1)}']
    selector = re.search(r'querySelector\(\s*["\'`]([#.\w-]{1,40})["\'`]', arguments)
    return [f'container {selector.group(1)}'] if selector else []


def chain(after: str) -> list[str]:
    """`.use(…).mount("#app")` after createApp: how many plugins, and where it mounts."""
    used, mounted = 0, None
    while True:
        step = re.match(r'\s*\.\s*(\w+)\(', after)
        if not step:
            break
        whole = bracketed(after, step.end() - 1, '(', ')')
        used += step.group(1) == 'use'
        if step.group(1) == 'mount':
            selector = re.match(r'\(\s*["\'`]([#.\w-]{1,40})["\'`]', whole)
            mounted = selector.group(1) if selector else 'an element'
        after = after[step.end() - 1 + len(whole):]
    return ([f'use ×{used}'] if used else []) + ([f'mount {mounted}'] if mounted else [])


def minified_angular(text: str, proven: dict[str, str]) -> list[tuple[int, dict]]:
    for hit in MAIN_TS.finditer(text):
        providers = provider_list(hit.group(1), text)
        if providers and 'ɵ' in text:
            return [(hit.start(), {'call': 'bootstrapApplication', 'options': minified_providers(text, proven),
                                   'basis': 'inferred: minified; the CLI main.ts shape x(App, config).catch(console.error) '
                                            'with a providers config'})]
    return []


def minified_providers(text: str, proven: dict[str, str]) -> list[str]:
    """provideRouter and provideClientHydration found by the shape of their own bodies."""
    found = []
    router = re.search(r'function ([\w$]+)\(([\w$]+),\.\.\.[\w$]+\)\{return [\w$]+\(\[\{provide:[\w$]+,multi:!0,useValue:\2\}', text)
    features = router_features(text)
    if router and features:
        for _, arguments in calls_of(router.group(1), text):
            used = [name for function, name in features.items() if any(calls_of(function, arguments))]
            if used:
                order = sorted(used, key=lambda name: min(at for function, n in features.items() if n == name
                                                          for at, _ in calls_of(function, arguments)))
                found.append(f"provideRouter(…, {', '.join(f'{name}()' for name in order)})")
                break
    for hit in re.finditer(r'function ([\w$]+)\(\.\.\.[\w$]+\)\{', text):
        body = bracketed(text, hit.end() - 1, '{', '}')[:1200]
        if 'NoIncrementalHydration' in body and 'ɵkind' in body:
            for _, arguments in calls_of(hit.group(1), text):
                if arguments.strip():
                    found.append('provideClientHydration(…)')
                else:
                    defaults = [f"{name}() ({proof.state(name, proven)})" for name in hydration_defaults(body, text)]
                    found.append('provideClientHydration()' + (f" with its defaults: {', '.join(defaults)}" if defaults else ''))
                break
    return found


def hydration_defaults(body: str, text: str) -> list[str]:
    """What provideClientHydration adds unless told not to: each default is guarded by the name of
    the feature that turns it off, which minifying keeps (an enum member)."""
    found = []
    for off, function in re.findall(r'\.No(HttpTransferCache|IncrementalHydration)\)(?:\|\|[\w$]+)?\?\[\]:([\w$]+)\(', body):
        found.append(f'with{off}')
        inner = declaration(function, text)
        if any(f'NgEventReplay' in declaration(called, text) for called in re.findall(r'(?<![\w$.])([\w$]+)\(\)', inner)):
            found.append('withEventReplay')
    return found


def declaration(function: str, text: str) -> str:
    """The body of a function declared by this name, '' when there is none."""
    found = re.search(rf'function {re.escape(function)}\([^()]{{0,80}}\)\{{', text)
    return bracketed(text, found.end() - 1, '{', '}')[:3000] if found else ''


def router_features(text: str) -> dict[str, str]:
    """Minified router feature functions to their names, by the kind number each returns."""
    wrapper = re.search(r'function ([\w$]+)\(([\w$]+),([\w$]+)\)\{return\{ɵkind:\2,ɵproviders:\3\}\}', text)
    if not wrapper:
        return {}
    found = {}
    for hit in re.finditer(rf'function ([\w$]+)\([^()]{{0,40}}\)\{{[^{{}}]{{0,160}}?return {re.escape(wrapper.group(1))}\((\d+),', text):
        if int(hit.group(2)) < len(ROUTER_FEATURES):
            found[hit.group(1)] = ROUTER_FEATURES[int(hit.group(2))]
    return found


def features(text: str, proven: dict[str, str]) -> list[tuple[int, dict]]:
    """Angular's usage marks: each says the feature's code ships in this bundle, and the page's proof
    whether it is on."""
    found = []
    for mark, name in MARKS:
        hit = re.search(rf'["\'`]{mark}["\'`]', text)
        if hit:
            found.append((hit.start(), {'name': name, 'state': proof.state(name, proven),
                                       'basis': f'inferred: the shipped code keeps its usage mark {mark}'}))
    return found


def routes(text: str) -> list[tuple[int, dict]]:
    """Route entries whose component or children load on demand, with the path where it is a literal."""
    found = []
    for hit in ROUTE_LOAD.finditer(text):
        before = text[max(0, hit.start() - 200):hit.start()]
        same_object = before[max(before.rfind('{'), before.rfind('}')) + 1:]
        path = PATH.search(same_object)
        computed = None if path else COMPUTED_PATH.search(same_object)
        if hit.group(1) == 'component' and not (path or computed):
            continue
        shown = public_words(path.group(2)) if path else f'{{{computed.group(1)}}}' if computed else None
        found.append((hit.start(), {'path': shown, 'load': hit.group(1), 'chunk': hit.group(3)}))
    return found


def route_objects(text: str) -> list[tuple[int, dict]]:
    """Route entries that load nothing on demand: a redirect, or a component the same script holds."""
    found = []
    for hit in ROUTE_OBJECT.finditer(text):
        how = f'redirects to {public_words(hit.group(4))}' if hit.group(3) else f'component {public_words(hit.group(5))}'
        found.append((hit.start(), {'path': public_words(hit.group(2)), 'how': how}))
    return found


def defer_functions(text: str) -> set[str]:
    """The names a bundle gave Angular's deferred-block instruction: the function that records NgDefer."""
    found = {DEFER_NAMED} if f'{DEFER_NAMED}(' in text else set()
    for mark in re.finditer(r'["\'`]NgDefer["\'`]', text):
        before = text[max(0, mark.start() - 800):mark.start()]
        declared = re.findall(r'function ([\w$]+)\(', before)
        if declared:
            found.add(declared[-1])
    return found


def trigger_words(found: re.Match) -> str:
    what = f"on {found['on'].lower()}" if found['on'] else found['other'].lower()
    return f"{found['kind'].lower()} {what}" if found['kind'] else what


def trigger_functions(text: str) -> dict[str, str]:
    """The names under which a bundle calls Angular's defer triggers: their own, where the code keeps
    them, and the short ones the compiler's export table ties to them."""
    found = {hit.group(0): trigger_words(hit) for hit in NAMED_TRIGGER.finditer(text)}
    found.update((hit['local'], trigger_words(hit)) for hit in RENAMED_TRIGGER.finditer(text))
    return found


def triggers_after(text: str, at: int, until: int, triggers: dict[str, str]) -> list[str]:
    """The triggers called between a block's instruction and the next block or function."""
    if not triggers:
        return []
    reach = text[at:min(until, at + AFTER_BLOCK)].split('function ', 1)[0]
    names = '|'.join(re.escape(name) for name in sorted(triggers, key=len, reverse=True))
    found = []
    for hit in re.finditer(rf'(?<![\w$])({names})\((\d{{1,9}}(?=[,)]))?', reach):
        name, number = hit.group(1), hit.group(2)
        if reach[hit.start() - 1:hit.start()] == '.' and not name.startswith('ɵ'):
            continue  # another object's method that happens to share a short name
        words = triggers[name] + (f'({number} ms)' if number and triggers[name].endswith('timer') else '')
        if triggers[name].endswith('when'):
            words += ' ' + condition(bracketed(reach, hit.start() + len(name), '(', ')')[1:-1])
        if words not in found:
            found.append(words)
    return found


def condition(written: str) -> str:
    """A `when` trigger's condition as the code writes it, where it holds only names."""
    written = written.strip()
    if CONDITION.fullmatch(written) and not re.search(r'(?<![\w$.])\d{2,}', written):
        return written
    return '(a condition holding a value, not shown)' if written else '(no condition read)'


def deferred(text: str, instructions: set[str], triggers: dict[str, str]) -> list[tuple[int, dict]]:
    """Deferred blocks, each with the modules it loads and the triggers the code names, and lazy components."""
    blocks = sorted((at, len(name) + len(arguments) + 2, arguments)
                    for name in instructions for at, arguments in calls_of(name, text)
                    if re.match(r'\d+,\d+', arguments))
    found = []
    for number, (at, length, arguments) in enumerate(blocks):
        shape = re.match(r'\d+,\d+(?:,([\w$]+))?', arguments)
        loads = []
        inline = re.match(r'\d+,\d+,\s*(?:\(\)\s*=>\s*|function\s*\(\)\s*\{\s*return\s*)\[', arguments)
        if inline:  # the resolver written in place
            loads = [hit.group(2) for hit in IMPORT.finditer(bracketed(arguments, inline.end() - 1, '[', ']'))]
        elif shape.group(1):
            resolver = re.search(rf'(?<![\w$.]){re.escape(shape.group(1))}=\(\)=>\[', text)
            if resolver:
                loads = [hit.group(2) for hit in IMPORT.finditer(bracketed(text, resolver.end() - 1, '[', ']'))]
        until = blocks[number + 1][0] if number + 1 < len(blocks) else len(text)
        found.append((at, {'how': 'Angular @defer block', 'loads': loads,
                           'triggers': triggers_after(text, at + length, until, triggers)}))
    for hit in LAZY.finditer(text):
        found.append((hit.start(), {'how': f'{hit.group(1)}()', 'loads': [hit.group(3)], 'triggers': []}))
    return sorted(found, key=lambda pair: pair[0])
