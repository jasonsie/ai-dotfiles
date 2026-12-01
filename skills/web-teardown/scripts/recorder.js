// web-teardown's page recorder, registered before the page's own scripts (AGENT_BROWSER_INIT_SCRIPTS).
// It logs History API navigations and WebSocket and EventSource traffic, which the HAR does not hold,
// into window.__wt; the capture reads that log before the next full load replaces the document.
(() => {
  if (window.__wt) return;
  const log = (window.__wt = { nav: [], ws: [], sse: [] });
  const SAMPLES = 3;
  const SAMPLE_CHARACTERS = 2048;
  const now = () => Math.round(performance.now());
  const sample = (list, data) => {
    if (list.length < SAMPLES) {
      list.push(typeof data === 'string' ? data.slice(0, SAMPLE_CHARACTERS) : `<${Object.prototype.toString.call(data).slice(8, -1)}>`);
    }
  };

  for (const name of ['pushState', 'replaceState']) {
    const original = history[name];
    history[name] = function (state, title, url) {
      log.nav.push({ type: name, url: String(url ?? location.href), at: now() });
      return original.apply(this, arguments);
    };
  }
  addEventListener('popstate', () => log.nav.push({ type: 'popstate', url: location.href, at: now() }));

  const NativeWebSocket = window.WebSocket;
  if (NativeWebSocket) {
    const Recorded = function (url, protocols) {
      const socket = protocols === undefined ? new NativeWebSocket(url) : new NativeWebSocket(url, protocols);
      const entry = { url: String(url), protocols: [].concat(protocols ?? []), protocol: '', sent: 0, received: 0,
                      samples: { sent: [], received: [] }, at: now() };
      log.ws.push(entry);
      const send = socket.send;
      socket.send = function (data) { entry.sent++; sample(entry.samples.sent, data); return send.apply(this, arguments); };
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
      const entry = { url: String(url), credentials: Boolean(options && options.withCredentials), events: {}, samples: [], at: now() };
      log.sse.push(entry);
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
