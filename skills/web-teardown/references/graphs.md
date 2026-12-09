# Graphs

Which picture explains what, which ones the analyzer and the design draft already drew, and how to
draw the rest. The architecture part holds the component diagram, and every deep dive at least one
graph ([report.md](report.md)); a graph goes wherever a picture explains faster than a paragraph:
an order, a path, a split, a state.

## Contents

- Rules for every graph
- What the analyzer generates
- What the design draft generates
- What you draw
- Graphs per part and per deep dive
- Examples, one per type

## Rules for every graph

- **Mermaid, in a fenced `mermaid` block.** Types that render on GitHub, Obsidian and VS Code:
  `flowchart`, `sequenceDiagram`, `erDiagram`, `gantt`, `pie`, `stateDiagram-v2`, `mindmap`. Use `xychart-beta`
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
  (`entries: /api/*/*`), never with `/`, `(` or `[`. In an `erDiagram`, entity names are letters,
  digits and `_`; each attribute is `type name`, both single words; a relationship label with a
  space takes double quotes.
- **Site text stays short.** A label names a file, a header, a component or a count; it never
  carries a sentence of the site's text (that is data, and it breaks the syntax).
- **Numbers come from the artifacts,** with the same units the report uses (ms, KB decoded or on
  the wire: say which).

## What the analyzer generates

Copy these blocks from the artifact, trim them to the part the section explains, and say where
the full graph is. Do not redraw them by hand.

| Graph | Type | Where | Explains |
|---|---|---|---|
| Load waterfall | `gantt` | `anatomy/<page>/timeline.md`, "Waterfall" | when each request started and how long it took; render-blocking bars are marked `crit` (red) on a traced run |
| Trimmed request graph | `flowchart LR` | `timeline.md`, "Trimmed request graph" | the document, render-blocking resources (traced runs), API calls and what they wait on; the one to copy |
| Request graph | `flowchart LR` | `timeline.md`, "Request graph" | what asked for what: document → scripts → chunks → calls, each edge labelled with its trigger and line; dashed when inferred |
| Bytes by type, bytes by party | `pie showData` | `timeline.md`, "Bytes": decoded sizes where known, as the titles say | where the weight is: scripts against fonts and images, first party against each third party |
| Second-visit sources | `pie showData` | `timeline.md`, "Second visit" | how a returning visit was served: from cache, revalidated, fetched |
| Route tree | `mindmap` | `anatomy/routes.md` | the site's address space: kinds of address by section with their counts, and declared routes nothing seen matches |
| Findings by impact | `xychart-beta` | `anatomy/accessibility.md` | accessibility rules violated, and in a second chart those undecided, by impact |
| Region tree | `flowchart LR` | `anatomy/<page>/document.md`, "Body: regions and components" | the component tree with server text against rendered text; dashed boxes exist only after scripts |

## What the design draft generates

`analyze` writes these into `design/` beside the report (the design draft, [report.md](report.md)).
Start from them; confirm each node against its evidence before copying.

| Graph | Type | Where | Explains |
|---|---|---|---|
| Component tree | `flowchart` | `design/components.md`, per template | the page's parts, which the server sent, which hydrate or defer |
| Entity relationships | `erDiagram` | `design/entities.md` | the entities the site moves, their fields and how they nest or refer |

## What you draw

These carry a judgment the analyzer cannot make: which hops matter, what a step means, which
states exist.

| Graph | Type | Explains | Built from |
|---|---|---|---|
| Component diagram | `flowchart TB` with two subgraphs | part 5: the server and edge half (edge, origin, API hosts, sign-in, third parties, which the old layer map held) and the client half (shell, services or store, page parts), each node with its responsibility and one proof | stack and hosting evidence, `design/components.md`, `scripts.md` |
| Constraint to decision | `flowchart LR` | part 4, optional: which defining constraint drives which decision | parts 3 and 4 |
| Entity relationships | `erDiagram` | part 6 when the draft's is wrong or missing: entities, fields by type, relations | `design/entities.md`, payload shapes, `endpoint` values |
| Request path | `flowchart LR` | the hops one request takes: browser cache, service worker, edge, shield, origin | response headers (`x-cache`, `age`, `via`, `x-served-by`), second-load counts |
| Sequence | `sequenceDiagram` | one mechanism in time: a first load, a hydration, a client navigation, a sign-in, a revalidation | the timeline's order, `scripts.md`'s calls, journey steps |
| Data flow | `flowchart LR` | data from its source (API, inline payload, storage) through a store into components | payload shapes, calls with lines, `inspect code` |
| States | `stateDiagram-v2` | a lifecycle: a cache entry, a session, a deferred block, a consent banner | headers, cookies' flags, storage, journey steps |
| Counts by category | `xychart-beta` | sizes per template, requests per party | timeline totals |

## Graphs per part and per deep dive

| Part | Graph |
|---|---|
| 4. Key decisions | the decision table (below); optionally constraint to decision |
| 5. Architecture | the component diagram |
| 6. Data model | entity relationships, from the draft or drawn |
| 7. Interface | a sequence of the calls a page makes, when there are more than two |

**The decision table** is a Markdown table, not Mermaid: option, what would show, what the site
shows ([report.md](report.md), part 4). It is the one picture every decision block has.

In a deep dive, the first graph in each row is the one a complete dive holds; the rest are for
when the mechanism needs them.

| Deep dive | Graphs |
|---|---|
| Stack and hosting | request path through the layers; the component diagram's server half lives in part 5 |
| Flows | a sequence per journey; a state diagram for a multi-step form or a cart |
| Authentication | a sequence of the sign-in (redirects, token exchange, cookie set); a state diagram of the session (anonymous, signed in, refreshing, expired) |
| Rendering | a sequence of the first load; the generated waterfall and region tree |
| API | a sequence of the calls a page makes, with what triggers each; the generated trimmed request graph |
| Routing | a sequence of a client navigation; the route tree |
| Data flow | the data flow from source to component |
| Caching | the request path with each layer's lifetime; the second-visit pie; a state diagram of a cache entry |
| Security headers | a flowchart of what each header lets in or blocks (frames, scripts, origins) |
| SEO | a flowchart of what a crawler receives: server HTML, meta, sitemap, robots, canonical |
| Internationalization | a flowchart of how a locale is chosen (address, cookie, `Accept-Language`, redirect) |
| Design system | a flowchart from tokens (custom properties) to components and themes |
| Accessibility | counts by impact, violated and undecided (`xychart-beta`); the region tree with the landmarks marked |

## Examples, one per type

The angular.dev examples come from the run of 2026-12-02; its ids, file names, lines and numbers are that run's: take yours from your own. Copy a graph's form, never its facts.

**Component diagram** (`flowchart TB`): part 5's picture. Each node: name, responsibility, one
proof. Dashed is unseen or shipped but not seen running.

```mermaid
flowchart TB
    subgraph server["Server and edge"]
        edge["Fastly edge ITM<br/>serves cached HTML, JS<br/>x-served-by (E12)"]
        origin["Firebase Hosting<br/>static files from the build<br/>vary x-fh-requested-host (E1)"]
        backend["unknown<br/>nothing past the files is observable"]
    end
    subgraph client["Client: one Angular app"]
        shell["adev-root shell<br/>bootstraps, hydrates, routes<br/>main.js:2703"]
        content["content service<br/>fetches and caches .md.html<br/>main.js:2702"]
        page["docs-viewer, adev-home<br/>render a page<br/>route chunks"]
        search["docs-search-dialog<br/>queries Algolia<br/>main.js:260, ships"]
    end
    third["Third parties<br/>Tag Manager, Analytics, Fonts"]
    shell -->|"GET /, main.js"| edge
    edge -.->|"on a miss"| origin
    origin -.-> backend
    shell --> page
    page --> content
    content -.->|"on navigation"| edge
    shell --> search
    shell -->|"gtag, collect, fonts"| third
    classDef unseen stroke-dasharray: 5 5
    class backend,search unseen
```

**Entity relationships** (`erDiagram`): part 6. Field names and types only, never values.
`VERSION` is observed (`versions.json`'s shape); the page entities are inferred from routes and the
content files.

```mermaid
erDiagram
    DOC_PAGE ||--o{ SECTION : contains
    DOC_PAGE }o--|| ROUTE : "served at"
    VERSION_LIST ||--|{ VERSION : lists
    DOC_PAGE {
        string path
        string title
        string html
    }
    SECTION {
        string heading
        string anchor
    }
    ROUTE {
        string kind
        string chunk
    }
    VERSION {
        string version
        string url
    }
```

**Constraint to decision** (`flowchart LR`): part 4, when two constraints drive several decisions.

```mermaid
flowchart LR
    c1["Constraint 1<br/>1,636 addresses as HTML"] --> d1["Rendering<br/>static generation"]
    c1 --> d3["Data<br/>build-time transfer cache"]
    c1 --> d6["Hosting<br/>static behind a CDN"]
    c2["Constraint 2<br/>live code in the browser"] --> d2["App model<br/>SPA over prerendered files"]
    c2 --> d7["Headers<br/>COOP and COEP on every page"]
    c2 --> d1
```

**Layer map** (`flowchart TB`): the server and edge half alone, for a deep dive on stack and
hosting; dashed is a layer the run did not see.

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
