# Graphs

Which picture explains what, which ones the analyzer already drew, and how to draw the rest. Every
report section holds at least one graph ([report.md](report.md)); a graph goes wherever a picture
explains faster than a paragraph: an order, a path, a split, a state.

## Contents

- Rules for every graph
- What the analyzer generates
- What you draw
- Graphs per question
- Examples, one per type

## Rules for every graph

- **Mermaid, in a fenced `mermaid` block.** Types that render on GitHub, Obsidian and VS Code:
  `flowchart`, `sequenceDiagram`, `gantt`, `pie`, `stateDiagram-v2`, `mindmap`. Use `xychart-beta`
  only for a chart with axes (counts per category).
- **A caption above it:** one line saying what to look at ("dashed boxes exist only after scripts
  run").
- **Fifteen nodes or fewer.** Group the rest (`6 font files`, `4 deferred chunks`) and point to the
  artifact that lists them all.
- **Solid is observed, dashed is inferred.** In a flowchart, `-->` for a request or step the run
  saw, `-.->` for one reasoned from code or timing. Mark client-only or unknown boxes with the
  dashed class, as the analyzer's region tree does.
- **Labels in double quotes** in a flowchart whenever they hold `/ ( ) : , #` or spaces: `n1["GET /api/x"]`. A
  double quote inside a label is `#quot;`; a line break is `<br/>`. Node ids are short letters and
  digits, never the word `end`. A `mindmap` label takes no quotes: start it with a word
  (`entries: /api/*/*`), never with `/`, `(` or `[`.
- **Site text stays short.** A label names a file, a header, a component or a count; it never
  carries a sentence of the site's text (that is data, and it breaks the syntax).
- **Numbers come from the artifacts,** with the same units the section uses (ms, KB decoded or on
  the wire: say which).

## What the analyzer generates

Copy these blocks from the artifact, trim them to the part the section explains, and say where
the full graph is. Do not redraw them by hand.

| Graph | Type | Where | Explains |
|---|---|---|---|
| Load waterfall | `gantt` | `anatomy/<page>/timeline.md`, "Waterfall" | when each request started and how long it took; render-blocking bars are marked `crit` (red) on a traced run |
| Request graph | `flowchart LR` | `timeline.md`, "Request graph" | what asked for what: document → scripts → chunks → calls, each edge labelled with its trigger and line; dashed when inferred |
| Bytes by type, bytes by party | `pie showData` | `timeline.md`, "Bytes": decoded sizes where known, as the titles say | where the weight is: scripts against fonts and images, first party against each third party |
| Region tree | `flowchart LR` | `anatomy/<page>/document.md`, "Body: regions and components" | the component tree with server text against rendered text; dashed boxes exist only after scripts |

## What you draw

These carry a judgment the analyzer cannot make: which hops matter, what a step means, which
states exist.

| Graph | Type | Explains | Built from |
|---|---|---|---|
| Layer map | `flowchart TB` | the summary: browser, edge, origin, APIs, sign-in, third parties | stack and hosting evidence, the document's headers |
| Request path | `flowchart LR` | the hops one request takes: browser cache, service worker, edge, shield, origin | response headers (`x-cache`, `age`, `via`, `x-served-by`), second-load counts |
| Sequence | `sequenceDiagram` | one mechanism in time: a first load, a hydration, a client navigation, a sign-in, a revalidation | the timeline's order, `scripts.md`'s calls, journey steps |
| Data flow | `flowchart LR` | data from its source (API, inline payload, storage) through a store into components | payload shapes, calls with lines, `inspect code` |
| States | `stateDiagram-v2` | a lifecycle: a cache entry, a session, a deferred block, a consent banner | headers, cookies' flags, storage, journey steps |
| Route tree | `mindmap` | the site's address space: templates, kinds of address and their counts | `address-kind` items, the routes in `scripts.md` |
| Second-visit sources | `pie showData` | how a returning visit was served: from cache, revalidated, fetched | the `second-load` item named `all` |
| Counts by category | `xychart-beta` | findings per impact, sizes per template, requests per party | accessibility findings, timeline totals |

The last three are planned as generated graphs; until the analyzer writes them, draw them from
the items named.

## Graphs per question

The first graph in each row is the one a complete section holds; the rest are for when the
mechanism needs them.

| Question | Graphs |
|---|---|
| Stack and hosting | request path through the layers; the layer map lives in the summary |
| Flows | a sequence per journey; a state diagram for a multi-step form or a cart |
| Authentication | a sequence of the sign-in (redirects, token exchange, cookie set); a state diagram of the session (anonymous, signed in, refreshing, expired) |
| Rendering | a sequence of the first load; the generated waterfall and region tree |
| API | a sequence of the calls a page makes, with what triggers each; the request graph trimmed to calls |
| Routing | a sequence of a client navigation; the route tree |
| Data flow | the data flow from source to component |
| Caching | the request path with each layer's lifetime; the second-visit pie; a state diagram of a cache entry |
| Security headers | a flowchart of what each header lets in or blocks (frames, scripts, origins) |
| SEO | a flowchart of what a crawler receives: server HTML, meta, sitemap, robots, canonical |
| Internationalization | a flowchart of how a locale is chosen (address, cookie, `Accept-Language`, redirect) |
| Design system | a flowchart from tokens (custom properties) to components and themes |
| Accessibility | counts by impact (`xychart-beta`); the region tree with the landmarks marked |

## Examples, one per type

**Layer map** (`flowchart TB`): the summary's picture; dashed is a layer the run did not see.

```mermaid
flowchart TB
    browser["Browser<br/>Angular 22 app, hydrated in place"]
    edge["CDN: Fastly, edge SIN<br/>x-cache: HIT"]
    origin["Firebase Hosting<br/>Vary: x-fh-requested-host"]
    api["API: none of its own<br/>versions.json, a static file"]
    signin["Sign-in: none seen"]
    third["Third parties<br/>Tag Manager, Analytics, Fonts"]
    browser -->|"HTML, JS, CSS"| edge
    edge -.->|"on a miss"| origin
    browser -->|"GET versions.json"| api
    browser -->|"gtag/js, collect, fonts"| third
    classDef unseen stroke-dasharray: 5 5
    class signin unseen
```

**Request path** (`flowchart LR`): where a request can be answered, and for how long.

```mermaid
flowchart LR
    tab["New tab"] --> disk["Browser cache<br/>scripts: max-age=31536000"]
    disk -->|"miss or stale"| sw["Service worker<br/>none registered"]
    sw --> edge["Fastly edge SIN<br/>HTML: max-age=3600"]
    edge -.->|"miss"| origin["Firebase Hosting"]
```

**Sequence** (`sequenceDiagram`): one mechanism in time.

```mermaid
sequenceDiagram
    participant B as Browser
    participant E as Edge
    B->>E: GET /
    E-->>B: prerendered HTML, x-cache HIT
    Note over B: first paint, no app code yet
    B->>E: main.js + home chunk (modulepreload)
    Note over B: bootstrap, hydrate, replay early clicks
    B->>E: GET /assets/others/versions.json
```

**Data flow** (`flowchart LR`): from source to screen.

```mermaid
flowchart LR
    file["versions.json<br/>static, no-cache"] -->|"httpResource, main.js:2703"| signal["remoteVersions signal"]
    bundled["version list in the bundle"] --> picker["version picker"]
    signal -->|"once it has a value"| picker
```

**States** (`stateDiagram-v2`): a lifecycle with its triggers.

```mermaid
stateDiagram-v2
    [*] --> Fresh: 200 with max-age=3600
    Fresh --> Stale: age passes max-age
    Stale --> Revalidating: next request sends If-None-Match
    Revalidating --> Fresh: 304 Not Modified
    Revalidating --> Fresh: 200 with a new body
```

**Route tree** (`mindmap`): the address space, with counts.

```mermaid
mindmap
  root((angular.dev))
    home[home: /]
    ai[section: /ai]
      aipage[pages: /ai/*, 6 addresses]
    api[section: /api]
      apiref[entries: /api/*/*, 682 addresses]
      apideep[entries: /api/*/*/*, 374 addresses]
    guide[guides: /guide/*/*, 36 addresses]
```

**Waterfall** (`gantt`): the analyzer's form; times in ms, `dateFormat x`.

```mermaid
gantt
    title Load waterfall (ms)
    dateFormat x
    axisFormat %S.%L
    1 document / :r1, 0, 208
    2 main.js :r2, 205, 428
    3 home chunk :r3, 205, 275
    4 versions.json :r4, 543, 600
    5 deferred chunks :r5, 1591, 1796
```

**Split** (`pie showData`): shares of one whole.

```mermaid
pie showData
    title Second visit, 22 resources
    "from cache" : 17
    "revalidated (304)" : 1
    "fetched" : 2
    "not measurable" : 2
```

**Counts** (`xychart-beta`): a value per category, when the axis matters.

```mermaid
xychart-beta
    title "Accessibility findings by impact"
    x-axis [critical, serious, moderate, minor]
    y-axis "findings" 0 --> 20
    bar [0, 4, 12, 3]
```
