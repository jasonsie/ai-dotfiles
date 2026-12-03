# Dashboard playbook

Users of a dashboard sign in, read live tables, charts and counters, filter and sort them, change
records, and leave the tab open. The textbook design for its **application shell** (the frame that
stays while the middle changes) is GreatFrontEnd's "Email Client (Gmail)"; grids, charts,
freshness and permissions are this playbook's own dives.

## Contents

- Signals
- Defining constraints
- Non-functional demands
- Decisions
- Architecture, data model and interface
- Deep dives
- Where makers publish

## Signals

The markers `design/product.md` scores for `dashboard`. Confirm each against its anchors before
part 1 leans on it.

| Marker | Weight | What it sees | Confirm by hand |
|---|---|---|---|
| `signed-in` | 3 | the run was started with `--sign-in`, or is marked signed in | the sign-in step left a cookie or a storage key (`step` item, `cookies added`, `storage added`): the marker fires from the flag alone, even if sign-in failed |
| `charts` | 3 | a stack-and-hosting item (technology, library, third-party host) whose name matches a chart or grid library (Chart.js, Highcharts, ECharts, Recharts, Plotly, AG Grid, ApexCharts, Nivo, Victory, D3, Vega), or an element whose class or tag holds `recharts-`, `highcharts-`, `echarts`, `apexcharts-`, `ag-theme`, `ag-root`, `chartjs-`, `nvd3` or `plotly` | the library draws on the captured screens; a bundled `d3` utility or a marketing page's one chart is not a dashboard |
| `data-grid` | 2 | an element with `role="grid"` or `role="treegrid"` | it holds records: a date picker's calendar is a `grid` too |
| `client-shell` | 1 | on at least half the pages, the server's HTML holds under 20% of the rendered text (`seo` `content`) | `inspect diff <page>`: the data regions are client only |
| `many-calls` | 2 | `endpoint` calls total ten or more per captured page | they feed the screen; GraphQL and tRPC calls are not counted, third-party REST calls are |
| `dashboard-route` | 2 | a kind of address starting `/dashboard`, `/analytics`, `/reports`, `/insights` or `/metrics` (a two-letter prefix allowed), even one only linked | the run opened it; a public `/analytics` page may sell analytics |

The draft cannot score these; look for them yourself:

- **A library with no marker:** AG Grid, TanStack Table and Virtual, ApexCharts or class-less D3
  can be missed (`inspect code <script> --find ag-grid`, `--find getCoreRowModel`).
- **A table without a grid role** (`design/components.md`, repeated structures), and **a GraphQL
  dashboard**, where `graphql-operation` items stand in for `many-calls`.

## Defining constraints

Pick at most two, each with the run's numbers ([report.md](../report.md), "3. Defining
constraints").

1. **One screen needs many private answers, each with its own speed and age.** No shared cache
   helps, and the slowest holds back the screen. *Measure:* data calls per screen, parallel or chained.
2. **The data outgrows the DOM.** Thousands of rows are too many to lay out, and sorting must be
   right across rows the client lacks. *Measure:* rows rendered against totals, page size, long tasks.
3. **The tab stays open while data changes.** Freshness costs requests from every tab. *Measure:*
   `polling`, live-channel message counts, `step-flow` `repeated` during a waiting step.

## Non-functional demands

| Quality | A dashboard demands | Where the run measures it |
|---|---|---|
| Speed | shell at once, panels as their data lands; sort and filter respond without a freeze | `vitals`, `timeline.md` "Bytes" and "Long tasks", script sizes in `scripts.md` |
| Crawlability | none behind sign-in; only the public pages | `seo` `tag` (`robots`), `discovery`, the signed-out capture |
| Accessibility | keyboard movement in grids, table headers, charts with a text equivalent, live updates announced politely | `audit`, `structure`, `keyboard`; `inspect a11y` refuses signed-in runs |
| Languages | numbers and dates in the user's locale | `lang`, `inspect code --find Intl.NumberFormat` |
| Offline and return visits | hashed bundles cached, data refetched | `second-load`, `service-worker` |
| Security | the server enforces every permission; session protected; no data in shared caches | `session`, `csrf`, `security-headers`, `cache-policy` on data calls |
| Freshness | each panel states or implies its age | `polling`, `channel`, `cache-policy` |

## Decisions

Beside the six every report weighs (rendering, single-page or multi-page, data fetching, state,
styling, hosting), a dashboard decides these.

### How is a signed-in screen built?

| Option | The capture shows | Look in |
|---|---|---|
| Client-only shell | near-empty server HTML, a large script, data calls after it | `seo` `content`, `inspect diff`, `render-context` |
| Server-rendered shell, data fetched by the client | navigation and header in the HTML, panels client only | `inspect diff` |
| Server-rendered with data | table text in the HTML or a payload holding it | `hydration` `top` and `holds` |

> [!NOTE]
> **Textbook default: a client-rendered single-page app behind sign-in, split by route.** No
> crawler needs the screens and the tab lives long. State it first, then "In reality, <host> …".

### Where are rows sorted, filtered and paged?

| Option | The capture shows | Look in |
|---|---|---|
| Server | sorting or filtering fires a call with `sort`, `order`, `filter`, `page`, `limit` or a cursor | a journey's `step-flow`, `endpoint` flags |
| Client | one large response, then steps `served by` the page | `step-flow`, response sizes |

> [!NOTE]
> **Textbook default: server-side once the set exceeds a few thousand rows.** Sorting one page on
> the client gives a wrong order over the whole set.

### How does the screen stay fresh, and how are charts drawn?

Options and markers: [Polling or push](#polling-or-push) and [Charts](#charts).

> [!NOTE]
> **Textbook default: refetch on focus and slow polling, push only where seconds matter; SVG
> charts for modest series, canvas beyond a few thousand marks.**

## Architecture, data model and interface

Expect these parts ([report.md](../report.md), parts 5 to 7). A part the run lacks is a finding:
say what was looked for.

```mermaid
flowchart LR
  subgraph server["Server and edge"]
    idp["Sign-in"]
    api["Data API"]
    push["Live channel"]
  end
  subgraph client["Client"]
    shell["App shell and router"]
    guard["Session and permissions"]
    cache["Data cache or store"]
    grid["Data grid"]
    chart["Charts"]
  end
  idp --> guard
  guard --> shell
  api --> cache
  push -.-> cache
  shell --> grid
  shell --> chart
  cache --> grid
  cache --> chart
```

| Entity | Source | Fields to look for | Held in |
|---|---|---|---|
| Account or user | server | id, role, permissions, plan, locale, time zone | memory, from a "me" call |
| Workspace or organisation | server | id, members, settings | store; often in the address |
| Record or metric series | server | id, columns, version; or time bucket and value | cache keyed by query |

The interface: a "me" call, list calls with sort, filter and paging, record reads and writes,
series calls with a range, and perhaps a live channel or an export.

## Deep dives

Ranked for a dashboard. The focus goes first ([README.md](README.md)); a dive with no evidence
drops.

| Rank | Dive | Recipe | Why it ranks |
|---|---|---|---|
| 1 | The app shell | [below](#the-app-shell) | what stays, what loads per screen, how sign-in gates it |
| 2 | Data grids and virtualization | [below](#data-grids-and-virtualization) | the constraint: more rows than the DOM holds |
| 3 | Data flow | [data-flow.md](../data-flow.md) | the cache, invalidation after writes |
| 4 | Polling or push | [below](#polling-or-push) | the constraint: an open tab and changing data |
| 5 | Charts | [below](#charts) | rendering cost and the series contract |
| 6 | Permissions | [below](#permissions) | what this account sees, and who enforces it |
| 7 | Authentication | [authentication.md](../authentication.md) | the session everything rides on |
| 8 | API | [api.md](../api.md) | the list, filter and write contracts |
| 9 | Routing | [routing.md](../routing.md) | route splitting, deep links to a view |

Most dives need a signed-in run, with the owner signing in and a test account suggested
([authentication.md](../authentication.md), "Signing in"). Walk read-only steps; a step that
changes a record or a setting needs the owner's say. A signed-in run quotes no on-screen words.

### The app shell

**Look in:** `inspect anatomy <page>` and `inspect diff <page>` (what the server sent);
`scripts.md` "Routes loaded on demand"; `route-definition`, `bootstrap`; `inspect timeline <page>`
(the order of script, session call, data calls); a journey across two screens (`step` navigation,
`chunks`); a signed-out `capture` of a signed-in address (redirect, 401, or the shell anyway).

**Tell the options apart:**

| Option | The markers |
|---|---|
| One app, split by route | `client-side` steps, a chunk per new screen, the shell's regions unchanged |
| One app, one bundle | `client-side` steps, no new scripts |
| Server-guarded | signed out, the address answers a `302` to sign-in before any app script |
| Client-guarded | signed out, the shell loads, a call returns `401`, then the code redirects |

**What it means:** first-screen cost against later ones; a client guard ships the app to anyone.

**When the run cannot show it:** signed out, only the guard is seen; routes in code only "ship".

### Data grids and virtualization

**Look in:** `inspect anatomy <page>` and `design/components.md` (the repeated row structure and
its count); the `data-grid` and `charts` markers; `library` and `technology` items; `inspect code`
on scripts with `--find ag-center-cols-container`, `--find aria-rowindex`, `--find virtualizer`,
`--find getCoreRowModel`, `--find MuiDataGrid`, `--find handsontable`; a journey: `step begin
"scroll the table"`, then `step begin "sort by a column"`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| AG Grid | classes `ag-root`, `ag-theme-*`, `ag-center-cols-container`; rows with `row-index`; its server-side row model asks for row ranges |
| TanStack Table with TanStack Virtual (headless: logic, no markup) | the site's own markup; rows moved by `transform: translateY` inside a tall spacer; the names in source maps or code |
| MUI X Data Grid | classes `MuiDataGrid-root`, `MuiDataGrid-virtualScroller` |
| Plain table, paged | `<table>`, page controls, row count equal to the page size |

`aria-rowcount` above the rows in the DOM is a strong sign of virtualization or paging.

**What it means:** scroll cost; what find-in-page and screen readers lose when rows are absent.

**When the run cannot show it:** the analyzer records no row counts across a scroll; infer
virtualization from classes and code, marked inferred. A tiny test account never exercises it.

### Charts

**Look in:** the `charts` marker; `library`, `technology` items and source-map packages;
`inspect anatomy <page>` (`svg` or `canvas` regions); the "see canvas graphics" feature in
`design/features.md`; the series call's `endpoint` shape and parameters; `inspect code --find
recharts-surface`, `--find _echarts_instance_`, `--find highcharts-root`, `--find getContext`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Recharts (React, SVG) | `recharts-wrapper`, `recharts-surface` classes |
| Highcharts (SVG by default) | `highcharts-container`, `highcharts-root` classes |
| ECharts (canvas by default, SVG optional) | an `_echarts_instance_` attribute on the host (the marker does not read attributes) |
| Chart.js (canvas) | a `canvas`; the `Chart.js` library item |
| D3 or custom | SVG paths with the site's own classes; `d3` in code (D3 is also a helper under other libraries) |

**What it means:** chart bytes, DOM nodes against canvas redraws, aggregated series or raw rows.

**When the run cannot show it:** the analyzer records no drawing calls or point counts; infer
volume from response bytes and shapes.

### Polling or push

**Look in:** `polling` items (interval, endpoint: three or more evenly spaced calls during a first
load); `websocket`, `event-stream` and `channel` items; `inspect code --find refetchInterval`,
`--find setInterval`, `--find EventSource`, `--find "new WebSocket("`, `--find visibilitychange`;
a waiting step: `step begin "wait a minute"`, `web-teardown ab wait 60000`, `step end`, then its
`step-flow` `repeated`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Interval polling | `polling` or `repeated`; `refetchInterval`, `refreshInterval` in code |
| Long polling | calls that stay open for many seconds and restart as each ends (durations in `inspect timeline`) |
| Server-sent events (one-way stream) | `event-stream` item, `text/event-stream` |
| WebSocket | `websocket` item; Socket.IO (`/socket.io/`), Pusher or Ably named |
| Refetch on focus | no timer; `refetchOnWindowFocus`, `revalidateOnFocus`, a `visibilitychange` handler |

**What it means:** requests per open tab, data age, and how a dropped channel catches up.

**When the run cannot show it:** channels and `polling` come from page loads only, so a socket
opened in a step has no message shapes, and a step's repeats have no interval.

### Permissions

**Look in:** the "me" or session call's response shape (`role`, `permissions`, `scopes`,
`features`, `plan`) in `endpoint` and `design/entities.md`; `error-shape` items and `403` in
`endpoint` statuses; `jwt` claim names; flag services in `technology` and `third-party`
(LaunchDarkly, Statsig, Split, Optimizely) and their calls; `storage` key names; `inspect code
--find permissions`, `--find hasPermission`, `--find featureFlag`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Server decides, client hides | permission fields in a response, controls absent for this role |
| Server refuses on request | a screen opens, its call returns `403`, an empty or denied state shows |
| Claims in the token | role or scope claim names in `jwt` |
| Feature flags | a flag service's call, or a bootstrapped flags object in a payload or response |

**What it means:** hiding a button is presentation; only the API's refusal protects.

**When the run cannot show it:** one account shows one role: say "what this signed-in run shows".
Never try addresses or ids to provoke a refusal. The analyzer records no permission or flag
evidence; infer from shapes, statuses and code.

## Where makers publish

- **Engineering blogs:** the company's own; Linear, Datadog, Grafana Labs, Stripe, Vercel and
  Atlassian on application shells, tables and live data.
- **Libraries and design systems:** AG Grid, TanStack, ECharts and Highcharts docs (what a marker
  means, not that the site uses it); the company's GitHub organisation and public API docs.
- **Search:** `"<company>" engineering dashboard performance`, `"<company>" data grid
  virtualization`, `"<company>" real-time updates architecture`. Public names only.
