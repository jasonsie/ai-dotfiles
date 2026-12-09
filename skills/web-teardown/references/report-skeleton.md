# Worked skeleton: parts 1 to 4

Parts 1 to 4 of [report.md](report.md), written against the kept run `angular.dev-2026-12-03`
(21 pages, signed out, extra checks on, keyboard pass on the home page). Evidence ids are that
run's. It shows the shape and the devices; a real report fills every part the same way. Lines in
*italics* are notes to the writer, not report text. The run predates the design draft, so product
type and features below are built from evidence kinds and marked as such.

## Contents

- 1. Product and scope
- 2. Requirements, reconstructed
- 3. Defining constraints
- 4. Key decisions
- What the skeleton leaves to the writer

---

## 1. Product and scope

The official documentation site of the Angular framework: a home page, guides, an API reference,
CLI and error references, and in-browser tutorials and a playground. Its readers are developers
who build with Angular; most arrive on a deep page from a search engine (inferred from the product
type: no analytics data is observable). Every title tag ends "• Angular" (E1075 and its
templates' `title` items). It is itself an Angular 22.3.2 app (E7).

**Product type.** Primary `content`; secondary `search`.

| Type | Signals | Basis |
|---|---|---|
| `content` | sitemap of 1,636 addresses (E1244); 82 kinds of address, `/api/*/*` alone 645 (E469, E409); 94–99% of the text in the served HTML on docs templates (E1090–E1242) | observed |
| `search` | `docs-search-dialog`, `docs-search-history`, `docs-algolia-icon` defined in `main-5NWSGJGG.js` (`scripts.md`); an Algolia client at `main-5NWSGJGG.js:260` | shipped, not seen running: no search journey |
| `editor` (candidate) | a `playground` route (`chunk-InfQ2oht.js`, `scripts.md` "Routes loaded on demand"); a WebContainer runtime at `main-5NWSGJGG.js:259` | shipped; the run opened neither playground nor tutorial |

*With the design draft, this table comes from `design/product.md`: copy its scores and correct
them where the playbook's signals disagree.*

**Focus.** None given.

**Coverage.**

| Area | Covered | Why | What would cover it |
|---|---|---|---|
| 21 templates, one page each | yes | baseline pass (run block `pages`) | — |
| one page of each of 66 kinds of address | 20 of 66 | crawl budget 20 spent (E470) | a larger `--crawl-budget` |
| search, version switch, client navigation | no | no journey walked (`journeys: []`) | `web-teardown journey "search"` |
| playground and tutorials | no | not among the pages | `--page https://angular.dev/playground` |
| signed-in areas | none exist | no session cookie, token or sign-in form on 21 pages (E19) | — |

## 2. Requirements, reconstructed

*The models phrase requirements as a designer's clarifying questions. Answer each from the run.*

**Who reads it, and on what?** Developers, mostly on desktop (inferred: the run loaded desktop
only; `--mobile` would show the phone layout).
**Does a page need to work before scripts run?** Yes: a crawler and a first-time reader get the
text in the HTML (94–99% on docs templates, E1090–E1242).
**Does it need to work offline?** No: no service worker on any page (E494).

**Functional.**

| Requirement | Where | Signals | Evidence |
|---|---|---|---|
| Read a guide or reference page | every template | prerendered text, one file per address | E190, E1244 |
| Browse the API reference | `/api`, `/api/*/*` | 645 + 367 addresses in two kinds | E409, E410 |
| Search the docs | every page (dialog) | search dialog and Algolia client in main | `scripts.md`; not seen running |
| Switch the docs version | every page | `GET /assets/others/versions.json` | E358 |
| Switch light or dark theme | every page | inline script reads `localStorage` `themePreference` | `document.md`, `/:2` |
| Run code in the browser | playground, tutorials | WebContainer `boot()` | `main-5NWSGJGG.js:259`; not opened |
| Watch an embedded video | `/errors/*` | YouTube iframe | E16 to E18 |

*With the design draft, start from `design/features.md` and trim it to what a `content` site's
reader does.*

**Non-functional.**

| Quality | What a `content` site demands | What the run measured | Evidence |
|---|---|---|---|
| Speed | text on screen at once on a cold, deep landing | FCP and LCP 111 ms on `/`, 104–148 ms on the next two templates; TTFB 49–80 ms. Interaction delay: not measured (no interaction) | E26, E33, E40 |
| Weight | little script before reading | 3.7 MB decoded on `/`, 2.9 MB of it script; `main-5NWSGJGG.js` 1,353 KB decoded, 285 KB on the wire | `anatomy/p01/timeline.md` "Bytes", `scripts.md` |
| Crawlability | full text and tags without scripts | 94–99% of text served on docs templates, 68% on `/`; `/docs` serves 0% (a redirect stub to `/overview`); sitemap of 1,636; robots.txt answers HTML; no JSON-LD | E1082, E1178, E1244, E1243, E1081 |
| Accessibility | readable code samples, keyboard paths | 1 critical (inside the YouTube iframe), 6 serious, 5 moderate findings; 40 Tab stops reached of 58 focusable | E1600, E1387 |
| Languages | one language is common for framework docs | English only: no hreflang, locale routes or bundles | E1266, E1267 |
| Return visits | cheap repeat reads | 17 of 22 resources from cache, 1 revalidated | E487 |
| Security | low: no accounts | no CSP; HSTS one year; cross-origin isolated (COOP `same-origin`, COEP `credentialless`) | E696, E697, E702, E703, E705 |

**Glossary.**

- **Template:** the captured pages that share a layout, named by a kind of address such as `/api/*/*`.
- **Prerendering (static generation, SSG):** building each page's HTML once, at deploy time.
- **Hydration:** the framework attaching its components to HTML it did not create in the browser.
- **Event replay:** recording clicks made before hydration and replaying them after.
- **Transfer cache:** Angular's store of HTTP answers the server made, shipped inside the page so
  the browser need not ask again.
- **WebContainer:** a Node.js runtime that runs inside the browser tab.
- **Cross-origin isolation:** a page state, set by two headers (COOP and COEP), that unlocks
  `SharedArrayBuffer`, which a WebContainer needs.

## 3. Defining constraints

**1. A reference of 1,636 addresses must read as HTML to a first-time visitor and a crawler.**
A reader who lands from a search result on `/api/core/inject` pays the full first-load cost and
leaves after one page; a crawler that runs no scripts sees only the document. So the text has to
be in the first response, from a nearby server, on every one of 1,636 addresses (E1244), 645 of
them under `/api/*/*` alone (E409). Rendering per request would put a server in front of every
read; rendering in the browser would hand the crawler an empty shell. This drives decisions
4.1 (rendering), 4.3 (data fetching) and 4.6 (hosting).

**2. The same app runs live code in the browser.** The playground and tutorials boot a
WebContainer (`main-5NWSGJGG.js:259`, which checks `window.crossOriginIsolated`). That needs
cross-origin isolation, and isolation is set per document by headers: so every page sends COOP
and COEP (E702, E703), and `window.crossOriginIsolated` is true on every template (E705, E723).
Every page also carries the runtime in its main bundle, 1,353 KB decoded (`scripts.md`). The
reason headers sit on every page and not only the playground is inferred: a client navigation
into the playground keeps the first document's isolation state. This drives 4.1's deferred blocks
and 4.2 (single-page app), and costs the bundle size in part 2.

*A constraint the playbook names but the run gives no number for stays out, or is marked a
playbook claim.*

## 4. Key decisions

### 4.1 Prerender, render per request, or render in the browser?

| Option | What would show | What angular.dev shows |
|---|---|---|
| Client rendering | an empty root, text only after scripts | 94–99% of the text served on docs templates (E1090–E1242) |
| Server rendering per request | `ng-server-context="ssr"`, `cache-control: private` or short, a varying `last-modified` | `ng-server-context="ssg"` at `/:106` (E190); `max-age=3600`, edge `HIT`; one `last-modified` (the deploy time) on all 21 pages (`document.md`) |
| Static generation | `ssg`, a cacheable document, one build time | all three |
| Islands | a small bootstrap per island | one bootstrap hydrates the whole tree (E194) |

> [!NOTE]
> **Chosen: static generation, then hydration with event replay.** Each address is a file built
> at deploy time (E190); Angular hydrates it in place (18 `ngh` elements, E192) and replays
> early clicks (28 `jsaction` elements, E193). Observed.

**Trade-offs.** First paint at 111 ms from the edge (E26) and full text for crawlers, against a
1,353 KB main bundle every reader downloads before handlers attach. Content changes only with a
deploy, plus up to an hour of edge cache (`max-age=3600`).

**Reason.** Constraint 1: every address must arrive as text from the edge, and nothing on a docs
page varies per reader (E19). On `/`, four regions render only in the browser, the signals demo
among them (E196), and seven deferred blocks wait for idle or a condition (E195), which keeps constraint 2's heavy parts off the first paint.

*In reality, angular.dev …: use this line where the textbook default differs. A playbook for
`content` would suggest static generation; here the textbook and the site agree, so the block
needs no "In reality" line.*

### 4.2 Single-page or multi-page app?

| Option | What would show | What angular.dev shows |
|---|---|---|
| Multi-page | a document request per click, no client router | `provideRouter` in the bootstrap (E194); 12 lazy routes (`scripts.md`) |
| Single-page app over one shell | one `index.html` for every address, content fetched after | a distinct prerendered file per address (E1244, E190) |
| Single-page app over prerendered files | per-address HTML, then a client router | both |

> [!NOTE]
> **Chosen: a single-page app over prerendered files.** The first load is a real page; later
> moves are handled by `provideRouter` (E194). Client navigation is inferred: no journey was
> walked.

**Trade-offs.** Later pages need no new document, only a content fragment and maybe a route
chunk; the cost is a soft 404: an unknown path answers 200 with the home page's document (E471).

**Reason.** Constraint 2: the playground keeps its isolated state across moves. In reality, a
textbook docs site is often multi-page (inferred: no source checked); angular.dev chose an app
because it hosts live code.

### 4.3 How does a page get its data?

| Option | What would show | What angular.dev shows |
|---|---|---|
| An API per page | JSON calls on load | one JSON call, `GET /assets/others/versions.json`, from Angular's HTTP client (`main-5NWSGJGG.js:37`, E358) |
| Embedded in the HTML | an inline payload | `ng-state`: the hydration map on `/` (E472); on docs pages one HTTP answer in the transfer cache (12.0 KB on `/api/*/*`, `anatomy/p05/document.md` "Inline payloads"; E202) |
| Fetched content files | text requests on navigation | `getContent()` fetches `assets/content/<path>.md.html` (`main-5NWSGJGG.js:2702`); none on first loads |

> [!NOTE]
> **Chosen: content fetched at build time and shipped inside the page; one live JSON file.**
> Observed for the payload and the call; that the payload is the `.md.html` answer is inferred
> from its `rt: string` shape and `getContent` at `main-5NWSGJGG.js:2702`.

**Trade-offs.** No API to run or secure; the first load makes no content request. A client
navigation would fetch the fragment (inferred).

**Reason.** Constraint 1, again: the content is the same for every reader, so it is resolved once,
at build.

### 4.4 to 4.6: state, styling, hosting

*State, styling and hosting take the same block. Compact form for a decision with one clear
answer:*

**4.4 State.** Options: a store library, framework services and signals, server state only.
**Chosen: Angular services and signals; no store library.** No `state-library` or `client-cache`
item; the content service keeps answers in a `Map` (`main-5NWSGJGG.js:2702`); the theme lives in
`localStorage` (`/:2`). Inferred from code. Trade-off: nothing to persist or sync, since nothing
varies per reader. Reason: constraint 1.

**4.5 Styling.** Options: utility classes, a component library over tokens, CSS-in-JS.
**Chosen: Angular Material over the site's own tokens**, scoped by Angular's emulated
encapsulation (18 Material class names, E1351; 223 custom properties in 26 groups, E1353).
Observed. Trade-off: themes switch by a class on `<html>`, set before paint by the inline script.

**4.6 Hosting.** Options: a server platform, static hosting, static hosting behind a CDN.
**Chosen: Firebase Hosting behind Fastly** (`vary: x-fh-requested-host`, E1; `x-served-by` edge
ITM, E12; HTTP/3, E5). Observed. Trade-off: no server code at all, so nothing can vary per
reader. Reason: constraint 1.

### Overall approach

| Decision | Choice | Basis | Evidence | Deep dive |
|---|---|---|---|---|
| Rendering | static generation, hydration, event replay | observed | E190, E192, E193 | Rendering |
| App model | single-page app over prerendered files | observed; navigation inferred | E194, E471 | Routing |
| Data | build-time transfer cache; one live JSON | observed; link inferred | E358, E472, E202 | Data flow |
| State | services and signals; theme in `localStorage` | inferred from code | `main-5NWSGJGG.js:2702`, `/:2` | — |
| Styling | Angular Material over own tokens (223) | observed | E1351, E1353 | Design system |
| Hosting | Firebase Hosting behind Fastly | observed | E1, E12 | Caching |
| In-browser code | WebContainer under cross-origin isolation | observed headers; use inferred | E702, E703, E705 | Security headers |
| Search | Algolia from a dialog | shipped, not seen | `main-5NWSGJGG.js:260` | — (needs a journey) |

## What the skeleton leaves to the writer

- **Sources.** No D-number appears above because none was looked up for this skeleton. A real
  report searches first (report.md, "Observed, inferred, documented"); angular.dev's source is
  public, so a documented basis would likely back 4.2's reason. Cite it only after
  `web-teardown source add` records it.
- **Parts 5 to 10.** The component diagram and entity table follow [graphs.md](graphs.md); the
  deep dives follow each question's reference, [rendering.md](rendering.md) "Worked example"
  among them.
