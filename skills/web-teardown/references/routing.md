# Routing

How the site maps addresses to pages: its route table, the kinds of address it serves, whether
moving between pages loads a new document or happens in the browser, and how its code is split
by route.

## The evidence

- `manifest`: each route source the pages loaded: the Next.js build manifest (routes and their
  chunk files), the Next.js SSG manifest (prerendered routes), the Remix or React Router
  manifest, and data requests (Next.js `_next/data`, Gatsby `page-data`, Nuxt `_payload.json`,
  React Server Components `?_rsc=`).
- `route`: a route pattern in the framework's syntax (`/product/[id]`, `products/:id`), with
  where it came from (a manifest, `code`, or both), its kind, its chunk count, whether it is
  prerendered, served by data requests, and observed (an address the run saw matches it).
- `route-string`: a path in a route table of the served code, with its file and line.
- `address-kind`: addresses the run saw (pages, links on them, History API calls, journey steps,
  data requests), grouped into kinds: numbers, ids, hashes, slugs and code identifiers (`Toolbar`,
  `provideRouter`, `LISTBOX`) are `*`, query values drop and their names stay. Five or more one-word
  pages under one parent count as one kind too, and so do five or more sections of pages below the
  first level (`/api/core/*`, `/api/router/*`, … become `/api/*/*`).
- `navigation`: History API calls during each first load (a router settling its address), and
  how the journey steps moved: `full load`, `client-side`, `address change` or `none`.
- `chunks`: the scripts a client-side journey step loaded, which is code splitting seen at work.
- `crawl` (extra checks only): how many pages the crawl opened, one per kind, of how many kinds it
  found, why it stopped, and where its addresses came from (links, manifests, sitemaps,
  robots.txt). Address kinds it opened carry `crawled`; its pages feed every other answer.

## Reading it

- **Client-side or server routing:** journey steps that move on the client, data requests and a
  build manifest mean a single-page app with a client router; full loads for every step mean
  server routing (classic multi-page, or a framework with client navigation turned off).
- **The route table:** manifests give the routes the site declares; observed kinds show which
  the run reached. A declared route nobody reached is an open point, not a finding.
- **Prerendering:** routes in the SSG manifest are built ahead; together with the rendering
  answer they show static generation against server rendering per route.
- **Code splitting:** chunk counts per route and scripts loaded on navigation show whether each
  route ships its own code.
- **Kinds of address** are the site's templates; the crawl opens one page per kind.

## The verdict

One line on how routing works, for example "Next.js pages router: one optional catch-all route,
prerendered, with client-side navigation through `_next/data` requests".
