# Data flow

Where each piece of a page's data comes from, where the browser holds it, how it reaches the
screen and what makes it new again: what the server put in the HTML, what the code fetches, which
libraries hold the state and cache the answers, what survives a visit, what stays live, and what
each step of a journey sets in motion. Every value in the evidence is a name or a shape: payload
keys and types, store slice names, storage key names. A stored or served value never reaches the
evidence. It is the recipe for this deep dive and its verdict line ([report.md](report.md)).

## Contents

- The evidence
- Walkthrough
- Holders and their markers
- Graphs
- Why this and not the alternatives
- What it means
- Depth checklist
- The verdict

## The evidence

- `hydration`: state the server embedded in its HTML: a JSON script tag (`__NEXT_DATA__`,
  `__NUXT_DATA__`, SvelteKit's fetched data), a `window.__X__ = {...}` assignment
  (`__APOLLO_STATE__`, `__PRELOADED_STATE__`, `__NUXT__`, `__remixContext`), or React Server
  Component chunks (`self.__next_f`, counted, not decoded). The value is the payload's shape
  (Next.js: `props.pageProps`); an Apollo cache shows the types it holds and its root fields.
  Flags: `top` (top-level keys), `holds` (stores inside it: `dehydratedState (2 queries)`,
  `initialReduxState`), `chars`, and for script code that is not plain JSON, only its size.
- `transfer-cache`: each HTTP response a state payload holds for the client to replay (Angular's
  transfer cache), named by the payload's id and the entry's key. At most 40 are filed; the first
  of them then counts the rest in `entries not filed`. Flags: `key`, `replays` (the
  address the entry says it answered; secret parameters, and path segments and query values that look
  like an email, a token or key, or a long id, show as `<redacted>`), `status`, `pages` and `requested by the
  first load`, the closest request among the first loads that carried the entry. A default port and a
  trailing slash make no difference. `matched exactly` (origin, path and query); `matched without its
  query` (the entry's address has none, and a request for its origin and path had one); `no request
  for this exact address` (the entry's address has a query, and its origin and path were requested
  only otherwise); `path requested on another origin` (the path alone was compared: neither origin nor
  query); or `no request for this path` (on any origin). The value adds
  the held body's shape. The key and the address are both written in the server's HTML, so the link
  is observed. The entry names no method, and a server that calls an internal host writes that host.
- `state-library`: Redux, Redux Persist, Zustand, MobX, Vuex, Pinia, Recoil, Jotai, Valtio,
  XState or NgRx, found in the served code, its source maps, or the fingerprints. Flags: how it
  was found; `persisted in` (storage keys it writes); `slices` (the store's top-level names, from
  a persisted value or an embedded payload); `embedded by the server`.
- `client-cache`: TanStack Query, SWR, Apollo Client, urql, RTK Query or Relay, with the same
  flags. `embedded by the server` on a cache means the server prefilled it, so the first render
  needed no request. Relay is found in the code (`argumentDefinitions`, `__fragmentOwner`) or by the
  registers in the server's HTML.
- `storage`: `localStorage` and `sessionStorage` by key name (ids in a name show as `{id}`), with
  the shape of each JSON value (a string of JSON is opened: redux-persist stores each slice that
  way); `IndexedDB` by database name; `cookies` by name, split into `httpOnly` (only the server
  reads them) and script-readable. Taken after the first load, so state written later shows in a
  journey step's `storage added`. `read before paint`: keys named by a classic inline script in the
  server's HTML that runs before anything is on screen (in the head, or ahead of the body's first
  element); `read, not stored` are those nothing had written (a theme preference read on a first
  visit). A key computed at run time does not show. Empty storage that no such script reads writes
  no item.
- `polling`: an endpoint called three or more times at an even pace during the load.
- `channel`: each WebSocket and event stream the API answer found, with message counts and shapes
  (and `sent in steps` with `step shapes`, what journey steps sent).
- `step-flow`: each journey step as action → requests → change. Flags: `requests` (API calls),
  `writes` (POST, PUT, PATCH, DELETE), `repeated` (a call made three or more times in one step,
  often a poll), `navigation`, `text change`, `storage added` and `removed`, `cookies added` and
  `removed`, and `served by`: `the network`, or `the page: no request, so its state or cache held
  the data`, which is an inference.
- `hint` `candidate-flow`: one computed line over all of it. Confirm or overrule it; do not copy it.
- In the anatomy: `document.md`, "Inline payloads" (id, line, size, shape); `diff.md`, the
  regions that exist or grow only after scripts (each is fed by something the browser got);
  `scripts.md`, "Calls" with lines.

## Walkthrough

Follow each piece of data from its source to the DOM. A piece is something the page shows or
remembers that is not fixed markup: a list from an API, a signed-in name, a cart, a theme, a
search history. Every fact gets its anchor ([report.md](report.md), "Anchors").

1. **The pieces.** List them from four places: the inline payloads (`document.md`), the API calls
   (the API answer's inventory), the client-only and growing regions (`inspect diff <page>`), and
   the `storage` and `channel` items. Start a table, one row per piece: source, holder, region it
   lands in, how it is made new. The next steps fill the columns. Done when every payload, call,
   storage key and channel has a row, or is named as not data (telemetry, a hydration map).
2. **What the server handed over.** For each `hydration` item, say what it carries: app data
   (page props, a store's starting state, a query cache) or only what hydration needs (Angular's
   `__nghData__` maps DOM nodes to components). A payload carrying data is the server handing its
   fetch results to the client so the client does not fetch again. Find its reader: `inspect code
   <script> --find <payload id>` (`ng-state`, `__NEXT_DATA__`, `__APOLLO_STATE__`,
   `dehydratedState`). Then check the claim in the timeline: a call whose answer is in the payload
   should be missing from the first load. For a transfer cache, cite the `transfer-cache` item: it
   says which request (such as a content file) each entry replays, as observed; that the client
   then used the entry instead of the network stays inferred from the code and, where the item says
   `no request for this path` and the entry's host is the page's, the missing call. For another host, such
   as `localhost`, the browser may ask for the same data under another path.
3. **What the browser fetched, and where the answer went.** For each call, read the lines after
   the call site (`inspect code <script> --find <path segment> --context 5`): the answer is
   assigned to a field, a signal (`signal(`, `.set(`, Angular `resource` or `httpResource`), a
   store (`dispatch(`, `commit(`, a Pinia action), a client cache (`queryKey`, `setQueryData`,
   `writeQuery`), or straight into a component's state (`useState`, `this.x =`). Name the holder
   and its line. Minified names are lost; property names, option keys and strings survive, so
   search for those.
4. **Where it is held.** Per holder: component-local (lost on navigation), a service or store
   for the app's life (`state-library` with its `slices`), a client cache keyed per request
   (`client-cache`, its key and lifetime from the code), or storage (step 5). Say which holder
   several regions share: one answer feeding three regions is one source of truth; three calls
   for the same data are three.
5. **What survives the visit.** The `storage` items: each key, its shape, who writes it (`inspect
   code --find <key name>`, with its line) and who reads it before paint (an inline head script in
   `document.md`). A key the code names but the run did not find is written later, by an action:
   a journey step's `storage added` shows it. Cookies the page's script can read are state too;
   `httpOnly` ones are the server's. IndexedDB means an offline store or a big client cache.
6. **What stays live.** `channel` items (what each message updates, by its shape), `polling`
   items (interval, endpoint), and refetch rules in the client cache's options
   (`refetchInterval`, `refetchOnWindowFocus`, `revalidateOnFocus`). A slow poll does not show in a
   page load; a journey step that waits shows it as `repeated`.
7. **How each piece is made new.** Fill the last column: a reload (the HTML's cache lifetime and
   the deploy), a client cache lifetime (`staleTime`, `dedupingInterval`, `fetchPolicy`), an
   invalidation after a write (`invalidateQueries`, `invalidatesTags`, `refetchQueries`,
   `cache.evict`, a resource's `reload()`), a push on a channel, a storage key's version suffix
   (`-v1`), or never (data compiled into the bundle changes with a deploy). Cite the line.
8. **What a journey sets in motion.** Per `step-flow` item: the calls it made, the writes, what
   the answer replaced, and `served by`. A change with no request is the client's own state or
   cache (inferred): name the holder from step 4 that would serve it.

## Holders and their markers

What to look for in the HTML (`inspect anatomy`) and in code (`inspect code --find`). A marker in
the HTML or storage is observed; one only in code ships, and is not proven on.

| Holder | In the HTML | In storage | In code | Made new by |
|---|---|---|---|---|
| Angular transfer state | `<script id="ng-state">` with keys besides `__nghData__` | none | `withHttpTransferCache`, `transferCache:` per request, `TransferState` | the next server render; the client skips the replayed GETs once |
| Angular signals and resources | none | none | `signal(`, `computed(`, `resource(`, `httpResource`, `.hasValue()` | a change in the request's inputs; `reload()` |
| NgRx | none | a persisted key, if a meta-reducer writes one | `createReducer`, `createEffect`, `provideStore` | dispatched actions |
| Next.js pages router | `__NEXT_DATA__`, `props.pageProps` | none | `getServerSideProps` output only | each navigation's `_next/data` request |
| Next.js app router | `self.__next_f.push(` flight data | none | `revalidatePath`, `revalidateTag`, `router.refresh` | server re-render; the client router cache |
| Nuxt | `__NUXT_DATA__` (a flattened array) | none | `useAsyncData`, `useFetch`, `useState` keys | `refresh()`, `refreshNuxtData`, navigation |
| SvelteKit | `kit.start(…, { data })` | none | `load` functions, `invalidate(`, `invalidateAll` | `invalidate` on a dependency |
| Remix, React Router 7 | `__remixContext`, `__reactRouterContext` with `loaderData` | none | `useLoaderData`, `useFetcher` | revalidation after every action |
| TanStack Query | `dehydratedState` in a payload | `persistQueryClient` key | `queryKey`, `staleTime`, `invalidateQueries`, `setQueryData` | stale time, focus, invalidation |
| SWR | `fallback` in props | none | `useSWR`, `mutate(` | focus, interval, `mutate` |
| Apollo Client | `__APOLLO_STATE__` with `ROOT_QUERY` | `apollo-cache-persist` key | `InMemoryCache`, `fetchPolicy`, `cache.modify`, `refetchQueries` | fetch policy, mutation updates |
| Redux, RTK Query | `__PRELOADED_STATE__`, `initialReduxState` | `persist:root` and per-slice keys | `configureStore`, `createSlice`, `createApi`, `invalidatesTags` | dispatched actions, tag invalidation |
| Zustand, Pinia, Vuex | `__pinia` in Nuxt's payload | the persist plugin's key | `create(`, `defineStore`, `persist` | the store's own actions |
| Offline or local-first | none | IndexedDB databases (`keyval-store`, `localforage`, `firestore`, a sync engine's) | `indexedDB.open`, `idb`, `Dexie`, a service worker's `caches.open` | a sync on reconnect |
| Data in the bundle | none | none | a literal list or JSON module in a chunk | the next deploy |

## Graphs

- **The data flow** (`flowchart LR`, you draw it): sources on the left (server HTML, each API
  host, each channel), the browser's holders in the middle as a subgraph (cache, store, signals,
  storage), the regions on the right. Each edge names what travels and its anchor (`E12`,
  `main.js:2703`); dashed for inferred. This is the deep dive's required graph. Fifteen nodes or
  fewer: group regions that read one holder.
- **A cached piece's life** (`stateDiagram-v2`) when invalidation is the point: empty, loading,
  fresh, stale, refetching, with the rule on each edge.
- **A write** (`sequenceDiagram`) for a journey step that changes data: the click, the optimistic
  update if any, the request, the answer, the invalidation and the refetch.

```mermaid
flowchart LR
  html["Server HTML"] -->|"dehydratedState E12"| cache
  api["api.shop.example REST"] -->|"GET /v1/items E20"| cache
  live["WebSocket Socket.IO"] -.->|"stock events E27, inferred"| store
  subgraph browser
    cache["TanStack Query"] --> list["product list"]
    store["Redux: auth, cart"] --> badge["cart badge"]
    store -->|"persist:root E31"| storage[("localStorage")]
  end
  badge -->|"POST /v1/cart-items E35"| api
```

```mermaid
stateDiagram-v2
    [*] --> Loading: first mount, no cached answer
    Loading --> Fresh: 200, stored under its queryKey
    Fresh --> Stale: staleTime passes
    Stale --> Refetching: window focus or remount
    Refetching --> Fresh: new answer
    Fresh --> Refetching: invalidateQueries after a write
```

## Why this and not the alternatives

One row per model in the report; a site often mixes them, one per piece.

| Model | Proves it | Rules it out |
|---|---|---|
| Server-rendered data only | the data's text is in the server HTML; no call fetches it; no payload carries it as JSON | a call at load whose answer fills the region |
| Server-prefilled client cache or store | a payload with `dehydratedState`, `__APOLLO_STATE__`, `__PRELOADED_STATE__`, or transfer-state keys; the matching call missing from the first load | a payload with only a hydration map; the call made anyway |
| Server components | flight data (`self.__next_f`), no JSON API call for the data, `?_rsc=` on navigation | JSON calls feeding the components |
| Client fetch after load | no data payload; calls after the main script; regions that grow in `inspect diff` | the data in the server HTML |
| Central store | a `state-library` item with `slices`, dispatches in code, regions on different routes reading one store | each component fetching its own |
| Client cache library | a `client-cache` item, `queryKey` or `fetchPolicy` in code, a step `served by` the page | every revisit making the call again |
| Persisted client state | `storage` items with a known writer, read before paint or at bootstrap | no storage after load or any step |
| Live data | `channel` or `polling` items, `refetchInterval` in code | nothing updates without a click or reload |
| Offline-first | IndexedDB databases, a service worker caching API answers, sync on reconnect | no IndexedDB, no service worker |
| Static data in the bundle | the data's words found in a chunk with `inspect code --find`, no call | a call that returns it |

## What it means

- **First render:** which pieces arrive with the HTML, which wait for a call, and what the page
  shows meanwhile (a fallback, a skeleton, nothing, a layout shift).
- **Duplication:** data sent twice (in a payload and fetched again), or fetched by several
  components; the bytes and calls it costs.
- **Staleness:** per piece, how old it can be when seen, from step 7.
- **Persistence and privacy:** what stays on the device after the visit (storage keys, IndexedDB,
  script-readable cookies), and what a script injected on the page could read.
- **Consistency:** one source of truth per piece, or several holders that can disagree after a
  write.
- **What to copy or avoid,** for example "fetch fresh, render from a bundled fallback until the
  answer arrives".

## Depth checklist

- [ ] A table of every piece: source, holder, region, how it is made new, each with an anchor.
- [ ] Each inline payload classified: app data or a hydration map, and its reader in code.
- [ ] Each fetched answer followed to its holder, with the line that stores it.
- [ ] Storage keys with their writer and reader lines; keys named in code but not found, marked
      as written later, with the step or journey that would write them.
- [ ] Live channels and polls with what they update; refetch rules from the code.
- [ ] Invalidation per piece, cited.
- [ ] Each journey step's reads and writes, and what served a step with no request.
- [ ] A data-flow graph; a state diagram where a lifecycle matters.
- [ ] A why-not table with this site's markers in every row.

On angular.dev, for instance: the only payload is `ng-state` with `{__nghData__: [{}]}` (E189), a
hydration map, so no app data rides in the HTML. The version list comes from `versions.json`
through an `httpResource` at `main-QC4SN65M.js:2703`; a computed field reads
`remoteVersions.hasValue() ? remoteVersions.value() : localVersions`, so the picker renders the
list compiled into the bundle until the fetched one arrives, and fetches again on every load
(`cache:'no-cache'`). The theme comes from `localStorage` before paint (the inline head script).
The search dialog keeps `docs-search-history-v1` (`main-QC4SN65M.js:761`) and Algolia's client
keeps `algolia-client-js-…` (`main-QC4SN65M.js:260`) in `localStorage`; the evidence has no
`storage` item, so neither was written on load. A search journey would show them as
`storage added`.

## The verdict

One line naming where the data comes from, what holds it and how it stays current, for example
"server-prefilled TanStack Query over REST, Redux for the cart persisted in localStorage, stock
pushed over a Socket.IO WebSocket".
