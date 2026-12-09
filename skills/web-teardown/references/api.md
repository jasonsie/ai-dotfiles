# API

How the pages talk to their servers: which API styles, which endpoints and operations, which code
calls each one and when, what travels with it (credentials, cache rules) and what comes back. Every
body, variable set, input and message in the evidence is cut to its shape: keys and types, never
values. It is the recipe for this deep dive and its verdict line ([report.md](report.md)).

## Contents

- The evidence
- The OpenAPI file
- Walkthrough
- Client wrappers and their markers
- Graphs
- Why this and not the alternatives
- What it means
- Depth checklist
- The verdict

## The evidence

- `style`: each style present (REST, GraphQL, tRPC, gRPC-web, WebSocket, server-sent events),
  with its call count and hosts.
- `endpoint`: a REST endpoint, as method and path with ids, UUIDs, hashes and long tokens as
  `{id}`, `{uuid}`, `{hash}`, `{token}`; the host shows when it is not the page's. Its value is
  the response shape; flags give the calls, statuses, query parameter names, pagination style
  and request-body shape. A cursor counts at the top of the query or answer by its usual names,
  and at any depth, a JSON-valued query parameter included, as `bookmark`, `bookmarks`,
  `next_cursor`, `nextCursor`, `continuation` (each holding text, save the `next` pair) or a
  `pageInfo` with `endCursor` or `hasNextPage`; an answer's `resource.options`, the request repeated
  back, does not count. From its calls on first loads: `trigger` (file,
  line and column; a caller behind a known library says `through <library>`), `cache-control`
  and `edge` (the CDN's status
  and age), `credential-headers` (names only; the recording holds no `Cookie` header), `accept`, `content-type` and `preflight` (`yes, recorded`; `needed for its … (inferred)` when
  the request's method or headers call for one the recording does not hold; or `no`). Where
  calls differ, `trigger` and `edge` list up to three. Calls a journey step made count too:
  `in-steps` says how many, and an endpoint only a step called has the source `journey step <id>`.
- `error-shape`: the body shape of each error status an endpoint returned, flagged when it is
  RFC 9457 problem details (`application/problem+json`).
- `convention`: versioning (path, header, query, media type), pagination (page number, offset,
  cursor, link header), path naming and field naming, from the site's own REST calls only.
- `graphql-operation`: each operation by name, with its type (query, mutation, subscription,
  or persisted when an id stood for the query's text: Apollo's `persistedQuery` hash, `queryID`,
  `queryHash`, `documentId` or `doc_id` beside the variables, or `id` on a GraphQL address; JSON or
  form body), the variables' and data's shapes, the id's first 12 characters, whether it came in a
  batch or returned errors, and the pagination style its variables or data show. An operation sent
  without a name takes the root fields of its answer's `data` (`named_from: response root`): that is
  a schema field, not always the operation's own name. With no such answer it is `anonymous persisted
  <id>`, one item per id.
- `trpc-procedure`: each procedure, query or mutation, batched or not, with input and output shapes.
- `grpc-web-method`: each service and method.
  An operation, procedure or method journey steps called has `in-steps` too.
- `websocket`: each connection the page recorder saw (the HAR holds none), what speaks over it
  (GraphQL over WebSocket, Socket.IO, Phoenix, SignalR, Action Cable, Pusher, Ably), message
  counts each way and up to four message shapes. `sent in steps` counts the messages journey
  steps sent, with their shapes in `step shapes`; `step sends not logged` counts those the
  recorder's full log did not take.
- `media-manifest`: each HLS playlist and DASH manifest fetched, by a load or by a step such as a
  play click (its source says which), cut to its facts. HLS multivariant: variants, the resolution
  range, codec families, audio and subtitle tracks. HLS media playlist: segments, target duration,
  `encryption` (the key method), `ended` (on demand) or open (live), fragmented MP4. DASH: static or
  dynamic, representations, resolutions, codecs, `protection` (Widevine, PlayReady, FairPlay). No
  address written inside a manifest is kept.
- `event-stream`: each server-sent event stream, its event types with counts and data shapes.
- `telemetry`: analytics, error and speed beacons by host, kept apart from the API.
- `schema` (extra checks only): what one standard introspection request to each GraphQL endpoint
  returned: the schema in brief (types by kind, query, mutation and subscription fields), or
  `introspection off` with the server's reason. A refusal is a finding: say introspection is off
  and leave it there.
- `api-docs` (extra checks only): how many common API-doc addresses were tried and each document
  found (OpenAPI or Swagger, title, version, path count) or documentation page; link the ones
  found, as public addresses.
- `api-path`: addresses found in the served code (see "Code-level questions" in the skill),
  which include calls the run never triggered.
- In the anatomy: `scripts.md`, "Calls" per script (the address, the line, and whether the page
  made the request); `timeline.md`, each call's start, size, cache status and trigger.

## The OpenAPI file

`analyze` runs har-to-openapi on a redacted copy of the REST, GraphQL and tRPC calls and writes
`openapi.yaml` beside the report, with sample counts and no examples. In the copy every query
value, body value and credential header is a stand-in of its type and format, so schemas and
formats survive and no value does. Link it from the report's appendix. It holds only what the
run triggered: endpoints behind other journeys are missing, and parameters seen once may be
marked required.

## Walkthrough

Do it per endpoint (or operation, procedure, channel) the page's own code calls; telemetry gets
one line per host. Every fact gets its anchor ([report.md](report.md), "Anchors").

1. **The inventory.** The `style` items, then every `endpoint`, `graphql-operation`,
   `trpc-procedure`, `grpc-web-method`, `websocket` and `event-stream`. Make one table: the
   endpoint, its host (own, an `api.` subdomain, a backend-as-a-service, a third party), its calls
   and statuses, and the templates that call it (`inspect why <path>` names the loads that
   requested it). Done when every non-telemetry call in the timelines has a row.
2. **The code that calls it.** `inspect why <path>`. An observed trigger (`fetch`, `xhr`,
   `beacon`, `websocket`, `eventsource`) carries the page recorder's stack, up to 24 frames:
   the top frame is often the HTTP library itself (Angular's fetch backend, axios's adapter, an
   Apollo link). Frames of a known library are named, and `caller` is the first one outside them
   (Angular HTTP, axios, Apollo, ky, graphql-request, RxJS, zone.js): read it with `inspect code`
   before citing it, since a frame no rule knows (another library, a framework's scheduler) counts
   as the caller too. A stack wholly inside libraries has no caller: a scheduler ran the call, so
   find who declared it in code. An inferred trigger (`address in code in main.js:2703`) is where
   the address is written, not proof that line ran. Either way, read the call site: `inspect code <script> --find <a fixed
   part of the path>`. A path built from parts (`${base}/items/${id}`) has no full string to
   find: search for its longest fixed segment.
3. **The client wrapper.** From the call site, name the code between the component and the
   network ("Client wrappers and their markers"), and its options as written: base address,
   interceptors, credentials mode, retries, client cache policy, transfer cache. Check a marker
   with `inspect code --find`; one name found in a bundle shows the library ships, not that this
   call uses it. A name in a string (a docs site lists API names as data) is not a call: read the
   code around it.
4. **When it is called.** The call's start time in the timeline against the milestones (first
   paint, the main script's end), and what led there: the bootstrap, a route's resolver or
   component, a deferred block, a timer (`polling`), or a person's action (a journey `step`).
   Write it as a cause: "at bootstrap, from the version picker's resource", not "at 543 ms".
   A server render's call that the browser replays is a data-flow `transfer-cache` item: cite it
   for the endpoint it names, with whether the first load asked for that address too.
5. **What it sends: credentials and headers.** Start from the endpoint's `credential-headers`,
   `accept`, `content-type` and `preflight`. The HAR holds request headers except `Cookie`;
   cookies come from `cookies.json` (see [authentication.md](authentication.md)). Per call, say
   which of these rides on it: a `bearer-header` to this host, an API key header or query name
   (`apikey`, `x-api-key`, `x-algolia-api-key`), cookies (same-site calls send them; a cross-site
   call sends them only with `credentials: 'include'` or `withCredentials: true` in the code),
   a CSRF header (`csrf` items), or nothing. A `CORS preflight` trigger in the timeline means a
   cross-origin call with a non-simple header or method. A public key in a browser call is
   normal for search and maps services; say what it can reach, never its value.
6. **What it gets back: caching and shapes.** The endpoint's `cache-control` and `edge`, the
   timeline's cache column (`etag`, `age`, an edge's hit or miss) and the client's own cache
   rule from step 3 (`staleTime`, `fetchPolicy`, a fetch `cache:` mode). Then the shape: the
   `endpoint` value and flags, `error-shape`, and `openapi.yaml`. For GraphQL, the operation's
   variables and data shapes and whether it was persisted. [caching.md](caching.md) owns the
   layers; here write only what this call's freshness is.
7. **What ships but did not run.** `api-path` items and the wrappers' base addresses found with
   `inspect code`: endpoints behind a search box, a form or a signed-in page. List them as shipped,
   not seen, with their lines, and name the journey that would call them.

## Client wrappers and their markers

What to `--find` in the code at the call site, and what each choice implies.

| Wrapper | Markers in served code | On the wire | What it decides |
|---|---|---|---|
| `fetch` helper | `fetch(` beside a base address, a small `request(` function | nothing fixed | everything is the app's: headers, errors, retries |
| Angular `HttpClient` | `withFetch`, `withInterceptors`, `HttpHeaders`, `observe:`, `responseType:` | `Accept: application/json, text/plain, */*` | interceptors add auth headers; transfer cache replays server responses on hydration |
| Angular `httpResource` | `transferCache:`, `parse:`, a request factory `()=>({url:…})`, `.hasValue()`, `.value()` | as `HttpClient` | a signal that refetches when its inputs change |
| axios | `axios.create`, `baseURL`, `interceptors.request.use`, `withCredentials` | `Accept: application/json, text/plain, */*` | interceptors, a base address, cookies cross-site only with `withCredentials` |
| ky, ofetch, `$fetch` | `prefixUrl`, `ky.create`, `ofetch.create`, `$fetch(`, `baseURL` | nothing fixed | retries and hooks; `$fetch` is Nuxt's, also used on the server |
| TanStack Query | `queryKey`, `queryFn`, `staleTime`, `gcTime`, `refetchOnWindowFocus` | refetches on focus and reconnect | a client cache keyed by `queryKey` |
| SWR | `useSWR`, `dedupingInterval`, `revalidateOnFocus` | refetches on focus | stale-while-revalidate in the client |
| RTK Query | `createApi`, `fetchBaseQuery`, `reducerPath`, `providesTags` | nothing fixed | a Redux slice per API; tags invalidate |
| Apollo Client | `ApolloClient`, `InMemoryCache`, `fetchPolicy`, `__APOLLO_STATE__` | `POST` with `operationName`; `extensions.persistedQuery` | a normalized cache by `__typename` and id |
| urql, Relay | `cacheExchange`, `fetchExchange`; `RecordSource`, `Network.create` | as GraphQL | document or normalized cache |
| tRPC | `createTRPCClient`, `createTRPCProxyClient`, `httpBatchLink` | `/api/trpc/a.b,c.d?batch=1&input=` | typed procedures, calls batched in one request |
| gRPC-web, Connect | `grpc-web`, `connectrpc`, `createPromiseClient` | `content-type: application/grpc-web+proto`, `x-grpc-web: 1` | a binary protocol from generated stubs |
| Framework actions and loaders | Next.js `Next-Action` header; Remix and React Router `?_data=`, `.data`; SvelteKit `?/name`, `__data.json` | `POST` to the page's own address, `text/x-component` (Next.js) | the server function is the API; no public endpoint design |
| Backend-as-a-service SDK | `firebase/firestore`, `firestore.googleapis.com`; `supabase`, `/rest/v1/`, `apikey` header; `appwrite` | the vendor's host and SDK headers | the browser talks to the database's API; access rules live in the vendor |
| Third-party SDK | `algoliasearch`, `x-algolia-application-id`; `stripe.js`; `maps.googleapis.com` | the vendor's host, a public key | a vendor feature called from the browser |

## Graphs

- **The calls of one page** (`sequenceDiagram`, you draw it): the page's code, each API host,
  one message per call in start order, labelled with the endpoint and its trigger (file and line),
  a `Note` for the cause (bootstrap, deferred block, a click) and for the client cache when it
  answers without the network. This is the deep dive's required graph.
- **The trimmed request graph** (generated, `timeline.md`): the document, render-blocking
  resources, the calls and what they wait on, so which chunk asked for which endpoint. Cut it
  further to the part you explain, and link the full "Request graph" in the same file.
- **API hosts** (`flowchart LR`) when several meet: the page, each host with its style and
  credential, and the live channels; dashed for shipped but not seen.

```mermaid
sequenceDiagram
    participant P as Page code (main.js)
    participant E as angular.dev edge
    Note over P: bootstrap, version picker created
    Note over P: transferCache off: no server answer replayed
    P->>E: GET /assets/others/versions.json (main.js:2703, httpResource)
    E-->>P: 200 JSON array, max-age=3600, x-cache HIT
    Note over P: picker shows the fetched list, else the bundled one
```

```mermaid
flowchart LR
    page["Page"] -->|"REST, cookie session"| api["api.shop.example/v1"]
    page -->|"GraphQL, bearer"| gql["gql.shop.example"]
    page -->|"public key"| search["Algolia"]
    page -.->|"shipped, not seen"| pay["payments host"]
    page -->|"WebSocket, Socket.IO"| live["live.shop.example"]
```

## Why this and not the alternatives

One row per model in the report; a site often has several, one per row that holds.

| Model | Proves it | Rules it out |
|---|---|---|
| The site's own REST API | `endpoint` items on the page's host or an `api.` subdomain; JSON bodies; versioned paths or a `convention` | calls only to vendors' hosts |
| GraphQL | one endpoint, `POST` with `query` or `operationName`; `graphql-operation` items; a persisted hash | many paths each with its own resource |
| Typed RPC (tRPC, gRPC-web, Connect) | `trpc-procedure` or `grpc-web-method` items; batched `input=`; `application/grpc-web+proto` | resource-shaped paths with JSON bodies |
| Framework actions and loaders | `Next-Action` headers, `text/x-component` answers, `?_data=`, `.data`, `__data.json` | calls to an API host separate from the pages |
| Backend-as-a-service from the browser | the vendor's host (`firestore.googleapis.com`, `*.supabase.co`) with its SDK headers | an own host between the browser and the data |
| Backend for frontend | same-origin `/api/*` paths that front other services (vendor names in shapes, one host for all) | the browser calling each service's host |
| Static files as data | JSON under `/assets/` or `/data/`, no query, no credential, a CDN `HIT`, the same body for everyone | per-user shapes, `private` or `no-store`, writes |
| Third-party APIs only | every call to a vendor (search, maps, payments), each with a public key | an endpoint on the site's own host |
| No API | no calls outside telemetry on every template, checked with the timeline's call rows | any call row with a JSON answer |

## What it means

- **Coupling:** whose servers the page depends on at load, and what breaks when one is down (a
  fallback in the code, like a bundled list, or an empty region).
- **Cost per page:** calls at load and their bytes; calls on the critical path against those
  after first paint; a chatty page (many small calls) against one aggregate call.
- **Freshness:** which data the server baked into the HTML and which the browser fetches, and how
  long each answer may be reused (server cache rule and client cache rule together).
- **Exposure:** what a visitor can call directly with what the page holds (a public key, a cookie,
  a bearer token); an introspection schema or API docs left open; error shapes that leak internals.
- **Discipline:** consistent naming, versioning and error shapes, or a mix that suggests several
  teams or a migration.
- **What to copy or avoid,** for example "a static JSON file behind the CDN for data that changes
  per release, fetched fresh by a resource with a bundled fallback".

## Depth checklist

- [ ] An inventory table: every non-telemetry call, its host, style, calls, statuses, templates.
- [ ] Per call, the code that calls it with file and line (observed stack or inferred address),
      and the call site read with `inspect code`.
- [ ] Per call, the client wrapper and its options, checked in code, shipped kept apart from used.
- [ ] Per call, when and why: bootstrap, route, deferred block, timer or a step.
- [ ] Per call, credentials (cookie, bearer, key, none) and the cache rule on both sides.
- [ ] Request and response shapes, error shapes, conventions; `openapi.yaml` linked when written.
- [ ] Endpoints shipped but not called, with lines and the journey that would call them.
- [ ] A sequence of the page's calls; a host flowchart when several hosts meet.
- [ ] A why-not table with this site's markers in every row.

On angular.dev, for instance: one endpoint, `GET /assets/others/versions.json` (E120), on every
template, returns `[{version: string, url: string}]` with `cache-control: max-age=3600` and a
Fastly `HIT`. `inspect why versions.json` shows the fetch inside Angular HTTP with no caller
recorded (observed: a resource is loaded by the framework's scheduler, so no app frame is on the
stack) and the address written at `main-QC4SN65M.js:2703` (inferred); `inspect code
main-QC4SN65M.js --find versions.json` shows the call: an `httpResource` request with `transferCache:!1` and `cache:'no-cache'`, a `parse` that rejects a
non-array, and the bundled list while it has no value. The request's `Accept: application/json,
text/plain, */*` fits `HttpClient`. No credential rides on it. The search dialog's Algolia client
ships in `main-QC4SN65M.js:260` but made no call on load: shipped, not seen. Google Analytics
beacons are telemetry (E125).

## The verdict

One line naming the style, the host and what stands out, for example "REST under
api.shop.example/v1 with page-number pagination; GraphQL for the cart; live prices over a
GraphQL WebSocket".
