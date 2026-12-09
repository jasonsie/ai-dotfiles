// web-teardown's page recorder, registered before the page's own scripts (AGENT_BROWSER_INIT_SCRIPTS).
// It logs History API navigations and WebSocket and EventSource traffic, which the HAR does not hold,
// and where in the code each fetch, XHR, beacon, socket and event stream was asked for, into
// window.__wt; the capture reads that log, with a snapshot of what the page keeps in the browser,
// before the next full load replaces the document. A stored value never leaves the page: the snapshot
// holds key names, lengths and the shape of a JSON value with every value replaced by a type stand-in.
(() => {
  if (window.__wt) return;
  const log = (window.__wt = { nav: [], ws: [], sse: [], calls: [], sends: [], missed: {} });
  const SAMPLES = 3;
  const SAMPLE_CHARACTERS = 2048;
  const now = () => Math.round(performance.now());
  const absolute = (url) => { try { return new URL(String(url), location.href).href; } catch (e) { return String(url); } };
  const sample = (list, data) => {
    if (list.length < SAMPLES) {
      list.push(typeof data === 'string' ? data.slice(0, SAMPLE_CHARACTERS) : `<${Object.prototype.toString.call(data).slice(8, -1)}>`);
    }
  };

  const CALLS = 2000;  // a journey's later steps still need room
  const SENDS = 500;
  const FRAMES = 24;  // an HTTP client and what it runs through can take a dozen before the app's own
  const FRAME = /((?:https?|blob):[^\s()]+?):(\d+):(\d+)\)?\s*$/;
  const FUNCTION = /^\s*at (?:async )?(.+?) \((?:https?|blob):/;  // a minifier keeps method names: they mark a library
  // The frames below `wrapper`, so none of the recorder's own. A page may turn stack traces off.
  const stackBelow = (wrapper) => {
    const limit = Error.stackTraceLimit;
    try {
      Error.stackTraceLimit = FRAMES;
      const holder = {};
      Error.captureStackTrace(holder, wrapper);
      return String(holder.stack).split('\n').map((text) => [FRAME.exec(text), FUNCTION.exec(text)]).filter(([at]) => at)
        .map(([[, file, line, column], named]) => ({ file, line: Number(line), column: Number(column),
                                                     function: named ? named[1].slice(0, 80) : '' }));
    } catch (e) {
      return [];
    } finally {
      Error.stackTraceLimit = limit;
    }
  };
  const called = (type, url, method, wrapper) => {
    try {
      if (log.calls.length >= CALLS) return;
      log.calls.push({ type, url: absolute(url), method: String(method || 'GET').toUpperCase(), at: now(), stack: stackBelow(wrapper) });
    } catch (e) { /* recording never breaks the page's call */ }
  };

  const nativeFetch = window.fetch;
  if (nativeFetch) {
    const recorded = function fetch(input, init) {
      const request = typeof Request === 'function' && input instanceof Request ? input : null;
      called('fetch', request ? request.url : input, (init && init.method) || (request && request.method), recorded);
      return nativeFetch.apply(this, arguments);
    };
    window.fetch = recorded;
  }
  if (window.XMLHttpRequest) {
    const asked = new WeakMap();
    const { open, send: nativeSend } = XMLHttpRequest.prototype;
    XMLHttpRequest.prototype.open = function (method, url) {
      asked.set(this, { method, url: absolute(url) });
      return open.apply(this, arguments);
    };
    const recorded = function send() {
      const request = asked.get(this);
      if (request) called('xhr', request.url, request.method, recorded);
      return nativeSend.apply(this, arguments);
    };
    XMLHttpRequest.prototype.send = recorded;
  }
  if (window.Navigator && Navigator.prototype.sendBeacon) {
    const nativeBeacon = Navigator.prototype.sendBeacon;
    const recorded = function sendBeacon(url) {
      called('beacon', url, 'POST', recorded);
      return nativeBeacon.apply(this, arguments);
    };
    Navigator.prototype.sendBeacon = recorded;
  }

  for (const name of ['pushState', 'replaceState']) {
    const original = history[name];
    history[name] = function (state, title, url) {
      log.nav.push({ type: name, url: String(url ?? location.href), at: now() });
      return original.apply(this, arguments);
    };
  }
  addEventListener('popstate', () => log.nav.push({ type: 'popstate', url: location.href, at: now() }));

  // Hydration's own signals: Angular removes each server `ngh` annotation as it hydrates that view, and
  // some frameworks name a hydration mark or measure (Next.js-hydration).
  const annotations = { removed: 0, last: null };
  if (window.MutationObserver) {
    new MutationObserver((records) => {
      for (const { target } of records) {
        if (!target.hasAttribute('ngh')) { annotations.removed++; annotations.last = now(); }
      }
    }).observe(document, { subtree: true, attributes: true, attributeFilter: ['ngh'] });
  }
  const hydrationMarks = () => ['measure', 'mark'].flatMap((type) => performance.getEntriesByType(type)
    .filter((entry) => /hydrat/i.test(entry.name))
    .map((entry) => ({ type, name: entry.name.slice(0, 120), end: Math.round(entry.startTime + entry.duration) }))
    .sort((one, other) => one.end - other.end).slice(-25));  // latest ends, capped per kind so marks never drop measures

  // The largest contentful paint's element: the browser names it only to an observer in the page.
  let largest = null;
  try {
    new PerformanceObserver((list) => {
      for (const { element, url, startTime, size } of list.getEntries()) {
        if (!element) continue;
        largest = { tag: element.localName, id: element.id, class: String(element.getAttribute('class') ?? ''),
                    url: url ? absolute(url) : '', at: Math.round(startTime), area: size,
                    loading: element.getAttribute('loading') ?? '', fetchpriority: element.getAttribute('fetchpriority') ?? '' };
      }
    }).observe({ type: 'largest-contentful-paint', buffered: true });
  } catch (e) { /* a browser without the entry type */ }

  const SKELETON_DEPTH = 5;
  const SKELETON_KEYS = 50;
  const STORED_KEYS = 200;
  const JSON_LIMIT = 1_000_000;
  const parsed = (text) => {
    if (text.length > JSON_LIMIT || !/^\s*[[{]/.test(text)) return undefined;
    try { return JSON.parse(text); } catch (e) { return undefined; }
  };
  // A JSON value with its keys kept and every scalar replaced by a stand-in of its type. A string that
  // holds JSON is opened too: redux-persist stores each slice as a string inside one object.
  const skeleton = (value, depth) => {
    if (value === null) return null;
    if (typeof value === 'string') {
      const inner = depth < SKELETON_DEPTH ? parsed(value) : undefined;
      return inner === undefined ? '' : skeleton(inner, depth);  // a string of JSON is one level, not two
    }
    if (typeof value === 'number') return 0;
    if (typeof value === 'boolean') return false;
    if (Array.isArray(value)) return value.length && depth < SKELETON_DEPTH ? [skeleton(value[0], depth + 1)] : [];
    if (typeof value !== 'object') return null;
    const out = {};
    for (const key of Object.keys(value).slice(0, SKELETON_KEYS)) out[key] = depth < SKELETON_DEPTH ? skeleton(value[key], depth + 1) : null;
    return out;
  };
  const stored = (area) => {
    const out = [];
    try {
      const storage = area();
      for (let index = 0; index < Math.min(storage.length, STORED_KEYS); index++) {
        const key = storage.key(index);
        const text = storage.getItem(key) ?? '';
        const value = parsed(text);
        out.push({ key, chars: text.length, shape: value === undefined ? null : skeleton(value, 0) });
      }
    } catch (e) { /* storage is blocked for this origin */ }
    return out;
  };
  Object.defineProperty(log, 'snapshot', {  // not enumerable: the journeys' state reads window.__wt as plain data
    value: async () => {
      let databases = [];
      try { databases = (await indexedDB.databases()).map(({ name, version }) => ({ name, version })); } catch (e) { /* none, or blocked */ }
      return { nav: log.nav, ws: log.ws, sse: log.sse, calls: log.calls, lcp: largest,
               hydration: { marks: hydrationMarks(), ...annotations },
               storage: { local: stored(() => localStorage), session: stored(() => sessionStorage), databases } };
    },
  });

  const NativeWebSocket = window.WebSocket;
  if (NativeWebSocket) {
    const Recorded = function (url, protocols) {
      const socket = protocols === undefined ? new NativeWebSocket(url) : new NativeWebSocket(url, protocols);
      const entry = { url: absolute(url), protocols: [].concat(protocols ?? []), protocol: '', sent: 0, received: 0,
                      samples: { sent: [], received: [] }, at: now() };
      log.ws.push(entry);
      called('websocket', url, 'GET', Recorded);
      const send = socket.send;
      socket.send = function (data) {
        entry.sent++;
        sample(entry.samples.sent, data);
        if (log.sends.length < SENDS) {  // what a journey step sent, past the few samples a socket keeps
          const kept = [];
          sample(kept, data);
          log.sends.push({ url: entry.url, data: kept[0], at: now() });
        } else {
          log.missed[entry.url] = (log.missed[entry.url] || 0) + 1;  // so a step never undercounts unsaid
        }
        return send.apply(this, arguments);
      };
      socket.addEventListener('open', () => { entry.protocol = socket.protocol; });
      socket.addEventListener('message', (event) => { entry.received++; sample(entry.samples.received, event.data); });
      return socket;
    };
    Recorded.prototype = NativeWebSocket.prototype;
    Object.assign(Recorded, { CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3 });
    window.WebSocket = Recorded;
  }

  const NativeEventSource = window.EventSource;
  if (NativeEventSource) {
    const Recorded = function (url, options) {
      const source = new NativeEventSource(url, options);
      const entry = { url: absolute(url), credentials: Boolean(options && options.withCredentials), events: {}, samples: [], at: now() };
      log.sse.push(entry);
      called('eventsource', url, 'GET', Recorded);
      const count = (event) => { entry.events[event.type] = (entry.events[event.type] || 0) + 1; sample(entry.samples, event.data); };
      const counted = new Set(['message', 'open', 'error']);
      source.addEventListener('message', count);
      const listen = source.addEventListener;
      source.addEventListener = function (type) {
        if (!counted.has(type)) { counted.add(type); listen.call(this, type, count); }
        return listen.apply(this, arguments);
      };
      return source;
    };
    Recorded.prototype = NativeEventSource.prototype;
    Object.assign(Recorded, { CONNECTING: 0, OPEN: 1, CLOSED: 2 });
    window.EventSource = Recorded;
  }
})();
