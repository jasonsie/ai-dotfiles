# web-teardown skill: tool research

Which tools let an agent, in any of the four CLIs, take a running website apart and explain
how it is built: its flows, authentication, rendering strategy, API design, routing, data
flow and caching. Checked on 2026-12-01 against primary sources: each tool's repository and
docs, the npm and PyPI registries, and the CLIs' own docs mirrored under `docs/upstream/`.
A version is the latest published that day. Companion to
[web-teardown.md](web-teardown.md), where the decisions are recorded. Two points were
settled differently there: our own link follower crawls instead of katana (R19), and the
active checks (schema request, API-doc addresses, crawl) run on any site when the person asks
(R16 to R18).

## 1. The surface all four CLIs share is a shell command

| CLI | Built-in browser | What it means here |
|---|---|---|
| Claude Code | Claude in Chrome, an extension that shares the user's real login state (`docs/upstream/claude/chrome.md:14`) | Claude Code only |
| Codex CLI | none: "Browser isn't available in Codex CLI or the Codex IDE extension" (`docs/upstream/codex/browser.md:10`) | — |
| Pi | none; MCP servers through `pi mcp add` (`docs/upstream/pi/mcp.md`) | — |
| Antigravity | the CLI's `browser` subagent drives local Chrome through the Chrome DevTools MCP server (`docs/upstream/antigravity/browser.md:56`); the App's built-in browser strips cookies, `Authorization` headers and OAuth/JWT tokens from network diagnostics and allows no in-page JavaScript (`:134`) | the built-in browser hides the authentication evidence this skill reads |

So a browser driven by a command-line tool, called through the shell, is the one way the
same skill runs the same steps in every CLI.

## 2. Browser drivers built for agents

| Tool | Version, license | Fit for this job | Gaps |
|---|---|---|---|
| [agent-browser](https://github.com/vercel-labs/agent-browser) (Vercel Labs) | 0.45.0, Apache-2.0 | HAR export with text bodies (`network har start`/`stop`, `--content text\|all\|none`); request log with filters; routes, including the documented no-JavaScript render check (block scripts, then snapshot); `cookies`, `storage local\|session`, `eval`, `console`, `errors`, `trace`, `profiler`; `vitals` with hydration timing; `react tree\|inspect\|renders\|suspense` after `--enable react-devtools`; `pushstate` for client-side navigation; `--capture flow`, which records each command with the requests it caused, keeps JSON embedded in server-rendered HTML (`__NEXT_DATA__`, JSON-LD, `window.x = {...}`), lists every write and redacts secrets; `state save\|load`, `--profile`, `--cdp`, `--auto-connect`; containment through `--allowed-domains`, `--action-policy`, `--confirm-actions`, `--content-boundaries`, `--max-output`; a skill matched to the installed version (`agent-browser skills get core`) | 0.x, so commands may change between versions; `--allowed-domains` is refused together with `--profile`, `--auto-connect`, `--cdp` and `state load`; WebSocket connections appear in neither the HAR nor the request log; flow capture cannot run beside HAR recording and gives request counts only (spike, section 7) |
| [playwright-cli](https://github.com/microsoft/playwright-cli) (`@playwright/cli`) | 0.1.25, Apache-2.0 | `requests`, `request-headers`, `response-headers`, `response-body`; `cookie-*`, `localstorage-*`, `sessionstorage-*`; `state-save`/`state-load`; `tracing-start`/`stop`; `route`; `run-code`; `attach --cdp=chrome` | its README lists no HAR export, React or vitals commands, and no flow capture |
| [chrome-devtools-mcp](https://github.com/ChromeDevTools/chrome-devtools-mcp), with its `chrome-devtools` CLI | 1.14.0, Apache-2.0 | `list_network_requests`/`get_network_request` (with `Set-Cookie` directives, the last three navigations, service-worker requests); `evaluate_script` in a page or a service worker; `set_logpoints`, placed through source maps; performance traces with insights (`DocumentLatency`, `LCPBreakdown`); `lighthouse_audit`; a virtual WebAuthn authenticator; skills such as `cookie-debugging` | its tool reference lists no HAR export; every page command takes a page id |
| [Playwright MCP](https://github.com/microsoft/playwright-mcp) | 0.0.86, Apache-2.0 | `--init-script`, `--storage-state`, `--extension` (attach to a signed-in Chrome), `--redact-url-params`, `--secrets`, `--save-session` | an MCP server to register in each CLI; the playwright-cli README itself argues a CLI spends fewer tokens than MCP's schemas and snapshots |
| [Playwright](https://github.com/microsoft/playwright) library, Python | 1.65.2 (1.65.1 on this Mac) | `record_har_path`, `record_har_content`, `record_har_mode`, `record_har_url_filter`, `storage_state`, `service_workers` on `new_context` (read from the installed package), init scripts, tracing | we would write and maintain the driver ourselves |

General browser agents (browser-use, Stagehand, Skyvern) aim at completing tasks rather than
exposing traffic; not evaluated further.

## 3. Analysis tools, by question

| Question | Tool | Version, license | Notes |
|---|---|---|---|
| API design | [har-to-openapi](https://github.com/jonluca/har-to-openapi) | 3.0.1, MIT | CLI: several HARs make one OpenAPI document; `--include-inference-evidence` adds sample counts and field-presence ratios ("Observations describe finite captures"); `--report`, `--validate`, `--multi-spec` per domain, `--include-domains`; guesses auth headers |
| API design | [mitmproxy2swagger](https://github.com/alufers/mitmproxy2swagger) | 0.15.0, MIT on PyPI (GitHub detects no license file) | reads HAR; two passes with a hand-edited ignore list between them |
| Tech stack | [wappalyzer](https://github.com/s0md3v/wappalyzer-next) (wappalyzer-next) | 2.0.4, GPL-3.0 | runs the real Wappalyzer extension in Chromium through Playwright; JSON output; takes cookies |
| Tech stack | [wappalyzergo](https://github.com/projectdiscovery/wappalyzergo) | MIT, Go library | `FingerprintWithRuntime` also checks JavaScript globals and the rendered DOM; fingerprints from [webappanalyzer](https://github.com/enthec/webappanalyzer) (GPL-3.0) |
| Bundles and sources | served source maps | — | a `.map` file's `sourcesContent` holds the original sources; check for it first |
| Bundles and sources | [wakaru](https://github.com/pionxzh/wakaru) | 1.17.0, Apache-2.0 | unpacks webpack, esbuild/Bun, Browserify and Metro bundles; recovers modern syntax from Babel, TypeScript and SWC output; source-map aware; ships a skill. Its README: use against targets without consent is illegal |
| Bundles and sources | [webcrack](https://github.com/j4k0xb/webcrack) | 2.16.0, MIT | deobfuscates obfuscator.io output; unpacks webpack and Browserify |
| Bundles and sources | [sourcemapper](https://github.com/denandz/sourcemapper) | BSD-3-Clause, Go | rebuilds a source tree from a map URL, a script URL or a folder of maps |
| Route discovery | [katana](https://github.com/projectdiscovery/katana) | MIT, Go | headless crawl, endpoint parsing in JavaScript (`-jc`, `-jsl`), robots.txt and sitemap.xml (`-kf`), XHR extraction (`-xhr`); an active crawl |
| Performance, caching signals | [Lighthouse](https://github.com/GoogleChrome/lighthouse) | 13.6.0, Apache-2.0 | also reachable as chrome-devtools' `lighthouse_audit`; agent-browser `vitals` covers Core Web Vitals |

Not chosen: retire.js 6.1.2 (finds JavaScript libraries with known vulnerabilities: a security
scan); clairvoyance and InQL (recover a GraphQL schema when introspection is off: attack
tooling); ZAP, Burp, Caido and mitmproxy (intercepting proxies that need a certificate
authority installed, more than a browser-only capture needs).

## 4. Prior art

- [zhaoxuya520/reverse-skill](https://github.com/zhaoxuya520/reverse-skill) (45.5k stars): a
  security reverse-engineering pack. Its `js-reverse` skill finds request signatures and
  encryption through js-reverse-mcp; its `browser-automation` skill drives agent-browser or
  Playwright; a scope file gates every action on a target (`reference/reverse-skill.onboarding.md`).
- [zhizhuodemao/js-reverse-mcp](https://github.com/zhizhuodemao/js-reverse-mcp) (3.1k stars):
  headed Chrome debugging with anti-detection (Patchright), for anti-bot work.
- No skill was found that explains a site's architecture: GitHub searches for "reverse engineer
  website architecture", "web app teardown skill" and "website tech stack analysis agent skill"
  returned nothing on 2026-12-01.
- agent-browser ships a `derive-client` skill that turns a recorded HAR into a standalone API
  client: prior art for the API answer, whose list of telemetry and noise endpoints is worth
  reusing (found in the spike).
- agent-browser, chrome-devtools-mcp, playwright-cli and wakaru each ship a skill matched to
  their version, so a skill built on them can point at theirs for command syntax instead of
  copying it.

## 5. Signals per question

What the evidence looks like. These are the frameworks' and HTTP's own conventions, not
separately cited; the fixture tests will check each one the analyzer uses.

| Question | Signals |
|---|---|
| Rendering | the page's HTML with JavaScript off against the rendered DOM; hydration data (`__NEXT_DATA__`, `self.__next_f`, `__NUXT__`, `__remixContext`); islands (`astro-island`, `q:container`); `ng-version`; React Server Component requests (`text/x-component`, `?_rsc=`); streamed HTML; Suspense boundaries |
| Routing | full-document against client-side navigations; `pushState`/`replaceState` calls; route manifests (`_buildManifest.js`, `__remixManifest`, Nuxt `_payload.json`, SvelteKit `__data.json`); robots.txt, sitemap.xml |
| API | XHR and fetch calls by host and path; REST, GraphQL (`operationName`, persisted-query hashes), tRPC (`/trpc/` batches) or gRPC-web (content type); WebSocket and server-sent events |
| Authentication | `Set-Cookie` flags (`HttpOnly`, `Secure`, `SameSite`, `Domain`, expiry); the `Authorization` scheme; JWT header and claims (decoded, never verified, values masked); OAuth and OpenID Connect redirects (`response_type`, `code_challenge_method`, `state`, `nonce`) and `/.well-known/openid-configuration`; CSRF tokens; token refresh calls; storage keys that hold tokens; identity-provider hosts |
| Data flow | each action, the requests it caused and the DOM change after them; request initiators; state-library globals; client caches; real-time channels |
| Caching | `Cache-Control`, `ETag`, `Last-Modified`, `Age`, `Vary` per resource type; CDN headers (`cf-cache-status`, `x-cache`, `x-vercel-cache`, `x-nextjs-cache`, `x-served-by`, `x-amz-cf-pop`); `304` answers on a warm reload; service worker and Cache Storage; back/forward cache |

## 6. Recommended stack, to settle in the interview

- **Driver:** agent-browser at one pinned version, called through the shell; its own skill
  for command syntax.
- **Deep dives, optional:** the chrome-devtools CLI for trace insights, Lighthouse and logpoints.
- **API design:** har-to-openapi with inference evidence.
- **Bundles, on request:** served source maps first, then wakaru.
- **Our code:** one Python analyzer, standard library only: a capture folder in, redacted
  evidence per question out, which the agent turns into the report.

## 7. Spike results

agent-browser 0.45.0 against react.dev and a public WebSocket echo server, on 2026-12-01
(#145; the full table is in its comment on #143).

- **Install:** npm into a private folder takes 2 seconds (20 MB, a native binary); a command
  answers in about 10 ms, so `npx` is not needed. Chrome for Testing (191 MB download, 377 MB
  on disk) installs under `~/.agent-browser/browsers/`, which no setting redirects; moved into
  the tools folder, it runs through `AGENT_BROWSER_EXECUTABLE_PATH`.
- **HAR:** text bodies are embedded; there are no pages or initiators. WebSocket connections
  appear in neither the HAR nor the request log; an init script that wraps `WebSocket` records
  them.
- **React on a production build:** the tree, Suspense boundaries and render counts with their
  causes work; render durations and hydration timing need a profiling build.
- **Redirection:** with the profile, sockets, downloads, flows and screenshots in one folder,
  nothing about the site lands elsewhere. The socket folder keeps the last address visited
  after `close`. Chrome for Testing's crash reports, if any, would sit outside the folder.
- **Init scripts** run before the page's own scripts and log `pushState`, `replaceState` and
  `popstate`.
- **Journeys:** flow capture gives request counts only and excludes HAR recording; the request
  log, cleared before each step, lists the step's requests beside the HAR.
