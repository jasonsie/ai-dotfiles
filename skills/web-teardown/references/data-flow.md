# Data flow

Where a page's data comes from, where the browser holds it, and how it reaches the screen: what the
server put in the HTML, what the code fetches, which libraries hold the state and cache the
answers, what survives a visit, what stays live, and what each step of a journey sets in motion.
Every value in the evidence is a name or a shape: payload keys and types, store slice names,
storage key names. A stored or served value never reaches the evidence.

## The evidence

- `hydration`: state the server embedded in its HTML: a JSON script tag (`__NEXT_DATA__`,
  `__NUXT_DATA__`, SvelteKit's fetched data), a `window.__X__ = {...}` assignment
  (`__APOLLO_STATE__`, `__PRELOADED_STATE__`, `__NUXT__`, `__remixContext`), or React Server
  Component chunks (`self.__next_f`, counted, not decoded). The value is the payload's shape
  (Next.js: `props.pageProps`); an Apollo cache shows the types it holds and its root fields.
  Flags: `top` (top-level keys), `holds` (stores inside it: `dehydratedState (2 queries)`,
  `initialReduxState`), `chars`, and for script code that is not plain JSON, only its size.
- `state-library`: Redux, Redux Persist, Zustand, MobX, Vuex, Pinia, Recoil, Jotai, Valtio,
  XState or NgRx, found in the served code, its source maps, or the fingerprints. Flags: how it
  was found; `persisted in` (storage keys it writes); `slices` (the store's top-level names, from
  a persisted value or an embedded payload); `embedded by the server`.
- `client-cache`: TanStack Query, SWR, Apollo Client, urql, RTK Query or Relay, with the same
  flags. `embedded by the server` on a cache means the server prefilled it, so the first render
  needed no request.
- `storage`: `localStorage` and `sessionStorage` by key name (ids in a name show as `{id}`), with
  the shape of each JSON value (a string of JSON is opened: redux-persist stores each slice that
  way); `IndexedDB` by database name; `cookies` by name, split into `httpOnly` (only the server
  reads them) and script-readable. Taken after the first load, so state written later shows in a
  journey step's `storage added`.
- `polling`: an endpoint called three or more times at an even pace during the load.
- `channel`: each WebSocket and event stream the API answer found, with message counts and shapes.
- `step-flow`: each journey step as action → requests → change. Flags: `requests` (API calls),
  `writes` (POST, PUT, PATCH, DELETE), `repeated` (a call made three or more times in one step,
  often a poll), `navigation`, `text change`, `storage added` and `removed`, `cookies added` and
  `removed`, and `served by`: `the network`, or `the page: no request, so its state or cache held
  the data`, which is an inference.
- `hint` `candidate-flow`: one computed line over all of it. Confirm or overrule it; do not copy it.

## Reading it

- **First paint:** the rendering answer says how much of the page the server sent; `hydration`
  says which state came with it. A payload that holds a query cache or store is the server
  handing the client its starting data.
- **Where state lives:** a state library with `slices` names the store's parts. No `slices` does
  not mean no store: names appear only from a persisted value or an embedded payload.
- **Cache or store:** a cache library (TanStack Query, SWR, Apollo, urql) holds server data and
  refetches it; a state library holds what the app decides. A site can use both.
- **Persistence:** `persisted in` and `storage` show what survives a reload. A cookie that is not
  `httpOnly` is state the page's script can read and write too.
- **Real time:** `channel` and `polling` show what updates without a click. Polling slower than
  the load window cannot show here; a journey step that waits a minute can (`repeated`).
- **Steps:** a step with requests and a change is the network at work: say whether the answer
  replaced state, was cached or was written to storage. A step with a change and no request is the
  client's own state or cache (inferred); name the basis.

## Drawing it

One Mermaid `flowchart LR` for the page, from where data starts to where it lands. Draw only
nodes the evidence has, and put an E-number on each edge or node.

1. Sources, on the left: `Server HTML` (when there is a `hydration` item), each API host or style
   (from the API answer), each `channel`, and each `polling` endpoint.
2. The browser in the middle, as a subgraph: client cache (`client-cache`), state store
   (`state-library`, with its `slices`), and `Storage` (the `storage` items it persists to).
3. The page on the right.
4. Edges: `Server HTML -->|"__NEXT_DATA__ E12"| Cache`; `API -->|"GET /api/items E20"| Cache`;
   `Channel -.->|"price events E27"| Store`; `Store -->|"persist:root E31"| Storage`;
   `Cache --> Page`. Draw a step's reads as edges from the API, its writes back to it, and mark an
   edge you inferred with a dashed line and the word `inferred`.

```mermaid
flowchart LR
  html["Server HTML"] -->|"dehydratedState E12"| cache
  api["api.shop.example REST"] -->|"GET /v1/items E20"| cache
  live["WebSocket Socket.IO"] -.->|"stock events E27"| store
  subgraph browser
    cache["TanStack Query"] --> page["Page"]
    store["Redux: auth, cart"] --> page
    store -->|"persist:root E31"| storage[("localStorage")]
  end
  page -->|"POST /v1/cart-items E35"| api
```

## The verdict

One line naming where the data comes from, what holds it and how it stays current, for example
"server-prefilled TanStack Query over REST, Redux for the cart persisted in localStorage, stock
pushed over a Socket.IO WebSocket".
