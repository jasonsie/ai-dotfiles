# Caching

What keeps a repeat visit cheap: the lifetime each response declares, whether a CDN answered from
its store, what the browser did with the resources the second time, and what a service worker or a
client library keeps on top. Every page is loaded twice, the second time from a blank tab as a
returning visitor would open it (not a reload, which revalidates everything). The evidence holds
header words, counts and names: never an ETag, a body or a cached address. It is the recipe for this
deep dive and its verdict line ([report.md](report.md)).

## Contents

- The evidence
- Walkthrough
- Graphs
- Why this and not the alternatives
- What it means
- Depth checklist
- The verdict

## The evidence

- `cache-policy`: per resource type (document, stylesheet, script, font, image, fetch, ...), the first
  load's `Cache-Control` values with counts (`no Cache-Control` when absent; `+N more` past three).
  Flags give the responses (`requests`) and how many carry `immutable`, a month-or-longer lifetime
  (`long-lived`), a content hash in the file name (`hashed-name`), `no-store`, `no-cache`, no policy at
  all (`no-policy`: neither Cache-Control nor Expires), `expires`, `etag`, `last-modified` and `age`, and
  the `Vary` header names seen.
- `asset-naming`: of the scripts, stylesheets and fonts, how many carry a content hash and how many are
  cached for 30 days or more, plus `long-lived-unhashed`: files cached for long under a name that never
  changes. The hash is a heuristic: a name part of eight or more letters and digits, with at least two of
  each, or a bundler's eight-character ending in capitals or in mixed case no word has. An
  all-lowercase letter hash is missed.
- `cdn`: one item per cache-status header and load (`cf-cache-status`, `x-vercel-cache`,
  `x-nextjs-cache`, `x-cache`, `x-cache-status`, `x-proxy-cache`, `cdn-cache-status`, `cache-status`),
  with the words counted (`HIT ×4; DYNAMIC ×2`), and an `age` item per load when responses carry `Age`.
  The `Where` column's load says which load it describes. Which CDN it is, and its edge location, are
  under stack and hosting; cite that, do not repeat it.
- `second-load`: how the second load's resources arrived, `all` first and then per type: **from
  cache** (no request), **from Cache Storage** (a service worker answered), **revalidated (304)** (a
  request that sent only headers back), **fetched** (the whole body again) and **not measurable** (a
  cross-origin resource whose host sends no `Timing-Allow-Origin` reports no sizes). Flags say the
  basis. With `resource timing`, the page's own record is read; the HAR cannot show this, since
  Chrome records a revalidated resource as a 200. With only `HAR statuses`, just literal 304s are
  counted and the rest are `other`. Absent when no second load was recorded. Every captured page has
  its own, a page the crawl opened too: a template's row stands for its pages and `differs on` names
  those that read otherwise, so rest a claim on all of them, not on the first page.
- `service-worker`: each registration's scope (the name), its script and state, whether the script
  handles `fetch` and whether it is Workbox. Absent when none is registered.
- `cache-storage`: the name of each Cache Storage cache the page can see and its entry count.
  Names often carry a version (`workbox-precache-v2-...`); the keys' addresses are not kept.
- `client-cache`: caching libraries found in the served code, the source maps and the fingerprints
  (TanStack Query, SWR, Apollo Client, urql, Relay, Redux Persist, Workbox, localForage, Dexie, idb,
  PouchDB), each with how it was found. They hold data in the page, not in the HTTP cache.

## Walkthrough

Follow one resource of each type through every layer that could answer it, first visit then
second. Every fact gets its anchor ([report.md](report.md), "Anchors").

1. **The layers that exist.** List them from the browser out: the browser's HTTP cache, a service
   worker (`service-worker`, `cache-storage`), the edge (`cdn`; which CDN and where is under stack
   and hosting), a shield or second tier when the headers show two (Fastly's `x-served-by` with two
   nodes, `x-cache: MISS, HIT`), and the origin. A client data library (`client-cache`) is a layer
   in the page, beside the HTTP cache. Done when each layer is named present, absent (and how that
   was checked), or unknown.
2. **The document.** `cache-policy` named `document` and `inspect anatomy <page>`, "response":
   `cache-control`, `etag`, `last-modified`, `vary`, the edge's status and `age`. Say which of the
   three shapes it is: revalidate every time (`no-cache`, or `max-age=0, must-revalidate`, with a
   validator: the server answers 304 when nothing changed); a lifetime (`max-age=N`: the browser
   reuses it for N seconds without asking); or kept out (`no-store`, `private`). Then the edge's
   own lifetime: `s-maxage`, a cache status of HIT on the first load, an `age` that keeps growing.
   A long `max-age` on a document risks stale pages after a deploy; say how long.
3. **The assets.** `cache-policy` per type and `asset-naming`. The standard pattern is a content
   hash in the name with `immutable` or a year's `max-age`: a new release ships new names, so old
   names can live forever. Check the hash with `inspect timeline` (the names) rather than trusting
   `hashed-name` alone: the heuristic cannot tell an all-lowercase letter hash from a word, so
   `long-lived-unhashed` can still count a real hash. Long lifetimes on names that never change can
   serve old files after a release; hashed names with short lifetimes waste the hash.
4. **The API and data.** `cache-policy` named `fetch` or `xhr`, and the calls in `scripts.md`.
   `no-store` keeps data out of every cache; `private, max-age=N` is a per-user cache;
   `stale-while-revalidate` lets the browser or edge serve slightly old data while it refreshes.
   Read the call itself with `inspect code <script> --find <path>`: a client option such as
   `cache: 'no-cache'` or a library's stale time decides as much as the header does.
5. **The edge.** `cdn` items per load. MISS on the first load and HIT on the second, with `age`
   growing, shows a shared cache in front of the origin. DYNAMIC or BYPASS on documents with HIT on
   assets is the usual split. `Vary` lists what the cache keys on; `Vary: Cookie` or a wide `Vary`
   fragments it, and a platform header in `Vary` (`x-fh-requested-host`) shows the host routing.
6. **The second visit.** `second-load`, `all` first and then per type, on every template. Write what answered each
   type: from cache (no request), from Cache Storage (the worker), revalidated (304), fetched, not
   measurable. Explain every revalidation and every full fetch with the policy behind it (a
   `no-cache` call revalidates by design; a fetched stylesheet with `private, max-age=86400` was
   another origin's choice). The run saw two visits: it shows the policy, not hit ratios.
7. **The service worker and client libraries.** A scope covering the site with a `fetch` handler
   means the worker can answer pages itself (offline or app shell); cache names show the strategy
   (`workbox-precache-v2-…` for build assets, a runtime cache for images or API answers). A
   registration without a `fetch` handler caches nothing; it may exist for push. A client data
   library keeps answers in memory and refetches by key; name the data only when the API evidence
   shows the calls.
8. **Invalidation.** How a change reaches a visitor: new hashed names for assets; for documents,
   the lifetime plus however the edge is purged (a deploy usually purges; the run cannot see it).
   Write the worst-case staleness per type as a number.

## Graphs

- **The request path** (`flowchart LR`, you draw it): browser cache → service worker → edge →
  shield → origin, each node labelled with what it keeps and for how long, dashed for a layer the
  run did not see answer. This is the deep dive's required graph.
- **Second-visit sources** (`pie showData`): in `anatomy/<page>/timeline.md`, "Second visit", with
  each request's own source in that table's column and in `inspect timeline`.
- **A cache entry's states** (`stateDiagram-v2`) when the document or the API revalidates: fresh,
  stale, revalidating, back to fresh on 304 or a new body. [graphs.md](graphs.md) has examples of
  all three.
- **A sequence of the second visit** when a revalidation or a worker is the point: the browser
  sending `If-None-Match`, the edge or origin answering 304.

## Why this and not the alternatives

One row per pattern, per resource type that matters. Fill the last column with this site's headers.

| Pattern | Proves it | Rules it out |
|---|---|---|
| No usable caching | `no-policy` or `no-store` everywhere; everything fetched on the second load | `from cache` counts on the second load |
| Revalidate every time | `no-cache` or `max-age=0` with `etag` or `last-modified`; 304s on the second load | `max-age` above 0 on that type; served from cache with no request |
| Time-based lifetime | `max-age=N` without `immutable`; from cache on the second load within N | names change per release with a year's lifetime |
| Immutable hashed assets | a hash in every name, `immutable` or `max-age=31536000` | unhashed long-lived names; short lifetimes |
| HTML cached at the edge | `s-maxage` or a public `max-age` on the document; HIT with growing `age` | DYNAMIC, BYPASS or MISS on every load; `private` |
| Stale-while-revalidate | `stale-while-revalidate=N` on HTML or data; `x-nextjs-cache: STALE`, `x-vercel-cache: STALE` | plain `max-age` only |
| Service worker app shell | a scope over the site, a `fetch` handler, precache names; resources from Cache Storage | no registration, or one with no `fetch` handler |
| Client data cache | `client-cache` items (TanStack Query, SWR, Apollo); repeated views with no new call | every view issues its call again |

## What it means

- **Return visits:** how much of the second visit needed the network, in requests and bytes.
- **Freshness:** the worst-case staleness per type after a deploy, and which data is always live.
- **Edge load:** what the origin still serves (misses, bypassed documents, revalidations).
- **Risks:** long-lived unhashed names, `Vary: Cookie` on shared caches, personal data under
  `public`, documents that cannot be purged before their `max-age` runs out.
- **What to copy or avoid,** for example "hashed names with `immutable`; a one-hour HTML lifetime
  trades freshness for edge hits".

## Depth checklist

- [ ] Every layer named present, absent (with how it was checked) or unknown.
- [ ] The document's headers, the shape they make, and its edge status with `age`.
- [ ] Assets: the naming pattern checked against real names, and the lifetimes per type.
- [ ] Data calls: header policy and client options, with file and line.
- [ ] The second visit per type, each revalidation and full fetch explained by its policy.
- [ ] Service worker scope, handler and caches, or how its absence was checked.
- [ ] Invalidation: worst-case staleness per type, as numbers.
- [ ] The request-path graph; the second-visit pie; a state or sequence diagram where a layer
      revalidates.
- [ ] A why-not table with this site's headers in every row.

On angular.dev, for instance (the run of 2026-12-02; its ids, file names, lines and numbers are that run's: take yours from your own): the document is `max-age=3600` with an `etag` (E191), served from
Fastly with `x-cache: HIT` (E200), and on the second visit it came from the browser cache with no
request (E205); `versions.json` revalidated with a 304 because the code asks for it with
`cache:'no-cache'` (E209, `main-QC4SN65M.js:2703`); 11 of 12 scripts are `immutable` for a year
(E193); no service worker (E211).

## The verdict

One line naming the layers and the pattern, for example "immutable hashed assets and a revalidated
document behind Cloudflare (hits on the second load); no service worker", or "no caching policy:
every resource fetched in full on the second load". The run saw two visits, so say "observed on a
second visit" and name what it could not see (cold-cache behaviour for other pages, purge and
invalidation, the origin's own cache).
