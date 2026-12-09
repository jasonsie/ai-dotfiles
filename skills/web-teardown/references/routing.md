# Routing

How the site maps addresses to pages: its route table, the kinds of address it serves, whether
moving between pages loads a new document or happens in the browser, and how its code is split
by route. It is the recipe for this deep dive and its verdict line
([report.md](report.md)).

## Contents

- The evidence
- Walkthrough
- Route sources by framework
- Graphs
- Why this and not the alternatives
- What it means
- Depth checklist
- The verdict

## The evidence

- `manifest`: each route source the pages loaded: the Next.js build manifest (routes and their
  chunk files), the Next.js SSG manifest (prerendered routes), the Remix or React Router
  manifest, and data requests (Next.js `_next/data`, Gatsby `page-data`, Nuxt `_payload.json`,
  React Server Components `?_rsc=`).
- `route`: a route pattern in the framework's syntax (`/product/[id]`, `products/:id`), with
  where it came from (a manifest, `code`, or both), its kind, its chunk count, whether it is
  prerendered, served by data requests, and observed (an address the run saw matches it).
- `route-string`: a path in a route table of the served code, with its file and line.
- `route-definition`: a route object in a script (`loadComponent`, `loadChildren`, `lazy`, `component`,
  `redirectTo`) with its path as written (it may be relative to a parent; `{Name}` is computed), file
  and line.
- `address-kind`: addresses the run saw (pages, links on them, History API calls, journey steps,
  data requests), grouped into kinds: numbers, ids, hashes, slugs and code identifiers (`Toolbar`,
  `provideRouter`, `LISTBOX`) are `*`, query values drop and their names stay. Five or more one-word
  pages under one parent count as one kind too, and so do five or more sections of pages below the
  first level (`/api/core/*`, `/api/router/*`, … become `/api/*/*`). Single pages deeper down join such a shared kind, or
  one another where their names show one shape (`/cli/*/*`, `/api/aria/*/guide/aria/*`), and the
  sections' own pages become one kind too (`/guide/*`).
- Page templates (`run.templates`, not an item): captured pages grouped by layout, each with its
  `kinds`, the kinds of address under it and their pages. Several kinds in one template are
  addresses the site lays out alike, a sign (inferred) that one route component serves them.
- `final-address` (per page that ended elsewhere than asked): both addresses and what took it
  there (an HTTP redirect, a second document such as a redirect stub, or the History API with no
  document). The page stays under the template of the address asked for; `run.pages` marks it
  `redirected`. `compared` false: server and rendered facts of that page are not paired.
- `navigation`: History API calls during each first load (a router settling its address), and
  how the journey steps moved: `full load`, `client-side`, `address change` or `none`.
- `chunks`: the scripts a client-side journey step loaded, which is code splitting seen at work.
- `unknown-path` (extra checks only): the answer to one made-up address: a real 404, a soft 404
  (200 with a page), a single-page-app fallback (200 with the shell) or a redirect.
- `crawl` (extra checks only): how many pages the crawl opened, one per kind, of how many kinds it
  found, why it stopped, and where its addresses came from (links, manifests, sitemaps,
  robots.txt). Address kinds it opened carry `crawled`; its pages feed every other answer.

## Walkthrough

Every fact gets its anchor ([report.md](report.md), "Anchors").

1. **The route table.** Gather the routes the site declares: `manifest` and `route` items, the
   "Routes loaded on demand" table in `anatomy/<page>/scripts.md`, and `route-string` items. Per
   route: its pattern, how its code loads (`loadComponent`, `loadChildren`, `lazy`, a chunk in the
   build manifest) and the line that declares it. Read a computed path with `inspect code <script>
   --find loadComponent` (or the framework's word, below). Done when each route has a pattern or
   is marked computed, with its line.
2. **The address space.** `address-kind` items and, with the extra checks, `crawl`. Group the
   kinds into a tree (the route-tree mindmap) with their counts and where each was seen (sitemap,
   link, page, crawl). Compare it with step 1: a declared route nobody reached is an open point; a
   kind with no declared route is served by a catch-all, by the server, or by a route table the
   run did not see.
3. **A deep link.** How the server answers an address typed in directly. Compare the documents of
   two kinds of address (`inspect anatomy <kind>` on each; a kind shows its own first page, also
   where one template holds both): distinct server text and render markers per
   address mean one file or one render per route; the same document, size and `etag` for every
   address mean an SPA fallback (every path returns the shell, the client router decides). Note
   redirects in the timeline (3xx: trailing slash, locale, canonical host) with their status.
4. **A move between pages.** The journey's `navigation` items (`full load`, `client-side`, `address
   change`) and `chunks`; History API calls during the first load. Write the sequence of one
   client navigation: the click the router intercepts, `history.pushState`, the route's chunk
   (`inspect why <chunk>`), its data request (`_next/data`, `?_rsc=`, `__data.json`, `.data`,
   `_payload.json`, or an API call), the render, scroll and focus. With no journey, write what the
   code shows (the router call and its options, from `scripts.md`) as inferred, and make the walk
   an open point.
5. **Code splitting and prefetching.** Per route, its own chunk or not; what the first page
   preloads (`modulepreload` of the first route's chunk in `document.md`); and what prefetches the
   next routes: `<link rel=prefetch>`, `<script type="speculationrules">`, Next.js `<Link>`
   prefetch (`?_rsc=` requests while links scroll into view), Angular `withPreloading(…)`,
   SvelteKit `data-sveltekit-preload-data`, Nuxt prefetch of `_payload.json`.
6. **Edges of the router.** What happens on a path no route matches (a wildcard `**` or
   `[...slug]` route, a 404 status or a soft 404 with 200), scroll restoration, view transitions,
   guards and redirects in the route table (`canActivate`, `redirectTo`, middleware).

## Route sources by framework

| Framework | Route table | Navigation data | Lazy route code |
|---|---|---|---|
| Angular | `provideRouter(routes)` or `RouterModule.forRoot`; objects with `path`, `loadComponent`, `loadChildren`, `redirectTo` | none built in; each component calls its own APIs | `loadComponent: () => import('./chunk-…')` |
| Next.js, pages router | `self.__BUILD_MANIFEST` in `_buildManifest.js`; `_ssgManifest.js` for prerendered routes | `/_next/data/<buildId>/<path>.json` | one chunk per page in the manifest |
| Next.js, app router | no public manifest; route segments show in flight data and `?_rsc=` addresses | `?_rsc=` with `RSC: 1`, `text/x-component` | per-segment chunks listed in the flight data |
| Nuxt | `/_nuxt/builds/meta/<id>.json` (route rules, prerendered list) | `_payload.json` per prerendered route | `/_nuxt/` chunk per page |
| SvelteKit | `node_ids` in `kit.start`; `/_app/immutable/nodes/<n>.js` | `__data.json` | one node chunk per layout and page |
| Remix, React Router 7 | `window.__remixManifest.routes` or `__reactRouterManifest.routes` | `?_data=` or `.data` | `module` per route in the manifest |
| Vue Router, React Router (SPA) | `createRouter({ routes })`, `createBrowserRouter([...])` in the bundle | the app's own API calls | `component: () => import(…)`, `lazy` |
| Astro, server templates | the file tree; no client table | a full document per page | none; Astro `<ClientRouter />` or Turbo swaps documents |

## Graphs

- **A client navigation** (`sequenceDiagram`, you draw it): click, router, `pushState`, chunk,
  data request, render. With no journey, draw it from the code and caption it inferred. This is
  the deep dive's required graph.
- **The route tree** (`mindmap`, generated in `anatomy/routes.md` from the kinds of address): kinds of
  address with counts; mark declared-but-unreached routes in the label.
- **A deep link** (`flowchart LR`) when the server side matters: edge, then a file per route or a
  single fallback shell, then the client router.

```mermaid
sequenceDiagram
    participant U as Visitor
    participant R as Router (main.js)
    participant E as Edge
    U->>R: click a link to /guide/signals
    R->>R: match route, history.pushState
    R->>E: GET chunk for the route (dynamic import)
    R->>E: GET the page's content (its data or HTML fragment)
    R-->>U: render in place, restore scroll, view transition
```

## Why this and not the alternatives

| Model | Proves it | Rules it out |
|---|---|---|
| Multi-page, server routing | every journey step a `full load`; no router in the bundle; no History API calls | `client-side` steps; a route table in code |
| SPA with a client router, fallback shell | the same document for every address; a route table in code; `client-side` steps | distinct server HTML per template |
| Hybrid: server or static first load, client router after | distinct server HTML per template **and** a client route table; `client-side` steps after the first load | full loads on every step |
| Hash routing | addresses with `#/`; routes matched on `hashchange` | clean paths in links and the sitemap |
| Server components navigation | `?_rsc=` requests with `text/x-component` on navigation | JSON data requests or chunk-only navigation |
| HTML over the wire | Turbo, htmx or pjax markers; navigation fetches HTML and swaps the body | a route table and chunk loads on navigation |
| Multi-page with transitions | cross-document view transitions (`@view-transition`), `speculationrules` prerender, full loads that feel instant | a client router |

## What it means

- **Deep links and crawlers:** whether each address returns its own content from the server, or a
  shell the client fills.
- **Navigation cost:** what a move between pages fetches (a chunk, a data file, a whole document)
  and how much prefetching hides it.
- **Code splitting:** how much code the first page loads that other routes need, and the reverse.
- **Risks:** soft 404s (status 200 for unknown paths), routes declared but unreachable, client
  routes the server does not know (a reload on them fails).
- **What to copy or avoid,** for example "route-level `loadComponent` with the first route
  modulepreloaded".

## Depth checklist

- [ ] The route table with patterns, how each loads, and lines; computed paths marked.
- [ ] The address space as a tree with counts, compared with the route table.
- [ ] How a deep link is served: per-route HTML or a fallback shell, with the documents compared.
- [ ] One client navigation as a sequence, observed from a journey or marked inferred from code.
- [ ] Code splitting per route and what prefetches the next route.
- [ ] Unknown paths, redirects, scroll and transitions, or why the run could not see them.
- [ ] A why-not table with this site's markers in every row.

On angular.dev, for instance (the run of 2026-12-02; its ids, file names, lines and numbers are that run's: take yours from your own): `scripts.md` lists 12 `loadComponent` routes at
`main-QC4SN65M.js:2703` (the root `''` to `chunk-CLPOnGin.js`, a wildcard `**`); the address
space is a deep regular tree (`/api/*/*`, 682 addresses, E128); each template's server HTML
differs, so every address is its own prerendered file; `provideRouter` takes over links after
hydration with `withViewTransitions()` and `withInMemoryScrolling()` (E75). No journey ran, so the
client navigation is inferred from the code.

## The verdict

One line on how routing works, for example "Next.js pages router: one optional catch-all route,
prerendered, with client-side navigation through `_next/data` requests".
