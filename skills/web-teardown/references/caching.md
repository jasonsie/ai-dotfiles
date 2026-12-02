# Caching

What keeps a repeat visit cheap: the lifetime each response declares, whether a CDN answered from its
store, what the browser did with the resources the second time, and what a service worker or a client
library keeps on top. Every page is loaded twice, the second time from a blank tab as a returning visitor
would open it (not a reload, which revalidates everything). The evidence holds header words, counts and
names: never an ETag, a body or a cached address.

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
  each. A framework's hash that happens to be all letters is missed.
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
  counted and the rest are `other`. Absent when no second load was recorded. A page the crawl opened
  is loaded once and has none.
- `service-worker`: each registration's scope (the name), its script and state, whether the script
  handles `fetch` and whether it is Workbox. Absent when none is registered.
- `cache-storage`: the name of each Cache Storage cache the page can see and its entry count.
  Names often carry a version (`workbox-precache-v2-...`); the keys' addresses are not kept.
- `client-cache`: caching libraries found in the served code, the source maps and the fingerprints
  (TanStack Query, SWR, Apollo Client, urql, Relay, Redux Persist, Workbox, localForage, Dexie, idb,
  PouchDB), each with how it was found. They hold data in the page, not in the HTTP cache.

## Reading it

- **Documents first.** `no-cache` or `max-age=0, must-revalidate` with an `etag` or `last-modified`
  means the browser asks every time and the server can answer 304: fresh pages, cheap repeats. A long
  `max-age` on a document is unusual and risks stale pages.
- **Assets.** Hashed names with `immutable` or a year's `max-age` is the standard pattern: a new
  release gets new names. Long lifetimes on unhashed names (`long-lived-unhashed`) can serve stale
  files after a release; hashed names with short lifetimes waste the hash.
- **APIs.** `no-store` marks data kept out of every cache; `private` with a short `max-age` is a
  per-user cache; `s-maxage` or `stale-while-revalidate` shows the edge or the browser is meant to
  serve slightly old data while it refreshes.
- **The edge.** A MISS on the first load and a HIT on the second, with `Age` growing, shows a shared
  cache in front of the origin. DYNAMIC or BYPASS on documents with HIT on assets is the usual split.
  `Vary` lists what the cache keys on; `Vary: Cookie` or a wide `Vary` fragments it.
- **The second load.** Mostly from cache is a well-tuned site; many revalidations mean short
  lifetimes with validators; many full fetches mean no usable policy, or a policy the response
  contradicts. One visit says little about the long run: it shows the policy, not hit ratios.
- **Service workers.** A scope covering the site with a `fetch` handler means the worker can serve
  pages itself (offline or app-shell). Cache names say the strategy: a precache for build assets, a
  runtime cache for images or API answers. A registration without a `fetch` handler caches nothing
  unless it is used for push notifications.
- **Client libraries** add a second layer: data cached in memory and revalidated by key. Say which
  data they hold only when the API evidence shows the calls.
- A diagram helps when more than one layer caches: a Mermaid flowchart of browser, service worker,
  CDN and origin, each labelled with what it keeps and for how long.

## The verdict

One line naming the layers and the pattern, for example "immutable hashed assets and a revalidated
document behind Cloudflare (hits on the second load); no service worker", or "no caching policy: every
resource fetched in full on the second load". The run saw two visits, so say "observed on a second
visit" and name what it could not see (cold-cache behaviour for other pages, purge and invalidation,
the origin's own cache).
