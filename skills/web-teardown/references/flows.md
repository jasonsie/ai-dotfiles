# Flows

What happens, request by request and state by state, when someone uses the site: each journey the
owner named in the opening question (sign-in, search to cart, checkout), walked step by step in the
run's browser, and told as what the person does, what the browser sends, what changes and what the
person sees. It is the recipe for this deep dive and its verdict line ([report.md](report.md)).

## Contents

- Walking a journey
- The evidence
- Walkthrough
- Journey shapes and their markers
- Graphs
- Why this and not the alternatives
- What it means
- Depth checklist
- The verdict

## Walking a journey

After `capture`, for each journey:

1. `web-teardown journey "<name>"` opens it.
2. For each step, `web-teardown step begin "<what the step does>"`, then act, then
   `web-teardown step end`. One step is one thing a person does: a search, a click on a result,
   a form sent. A step that takes several clicks is several steps.
3. **Who acts.** By default the agent does, through `web-teardown ab` (snapshot, then click,
   fill or press by ref). The owner takes over, with `step begin "<label>" --by owner`, for
   anything that types a secret or spends money: a password, a card, a code from a phone, and any
   step the owner asks to do. Then tell the owner what to do in the window, wait until they say
   it is done, and run `step end`. Owner steps need a run started with `--headed`.
   A step that uploads a file (`ab upload`) sends only a file the owner named for it: `ab`
   lets any local file through, since the run's rules limit what it writes, not what it sends.
4. Stop a journey before it would place an order, send a message to someone, or change account
   settings, unless the owner says to go on; name where it stopped as an open point.

Each step keeps the requests it caused (from the browser's request log, cleared at
`step begin`), its own recording (bodies and scripts included), what it sent over a WebSocket,
the frames on the page and the page's state before and after; nothing about it leaves the private
folder.

## The evidence

- `journey`: its steps in order, the pages it passed through, its total requests and API calls.
- `step`: what the step changed. Navigation: `full load` (a new document), `client-side`
  (History API calls, named), `address change` or `none`; the address and title before and after;
  the API calls it caused, labelled as in the API answer; telemetry beacons; documents loaded;
  cookies and storage keys added or removed (names only); the text the page gained or lost.
- `step`, flag `cards`: each repeated structure with its count before and after (`div.card 24 → 48`),
  found as the design draft finds them. A growing count is infinite scroll or "load more"; a count that
  stays flat while a scroll brings new content points to virtualization. Custom-element cards are not
  counted: read those from `ab snapshot`.
- `sign-in-wall`: a dialog that asks the visitor to sign in and blocks the page, `after the load` of a
  page or appearing during a step (`scroll locked`, `clicks intercepted`, `password field`,
  `provider buttons`). The `step` item then says `blocked`: `blocked by sign-in`, or `… since before
  the step`. Write the journey as blocked by sign-in and cite the item in the coverage table. Name and
  email forms are recognised by English "log in" or "sign in"; "sign up" beside an email field is taken
  for a newsletter box, so a sign-up-only wall is missed. None found is no proof of no wall.
- The same step seen by the other questions: `step-flow` (data flow: writes, `repeated` calls,
  `served by`), `navigation` and `chunks` (routing: History API calls, the route chunks a
  client-side step loaded), `hop` (authentication, for a sign-in journey).
- `step`, flag `triggers`: each API call with what asked for it, from the page recorder's stacks
  kept at `step end` (file, line and column; `through <library>` when the line is the caller's,
  behind a known library). `not seen` means the recorder logged no such call, as after a full
  load, which starts a new log: find the caller with `inspect code <script> --find <path segment>`
  and mark it inferred.
- A step's calls in the API answer ([api.md](api.md)): an `endpoint`, GraphQL operation, tRPC procedure or gRPC-web method a
  step called has its request and response shapes as a load's calls do, `in-steps` (how many of its
  calls steps made) and, when only a step called it, the source `journey step <id>`; a `websocket`
  has `sent in steps` and `step shapes`, and `step sends not logged` where the recorder's log (500
  sends per document) was full. So a `PUT`, a `PATCH` or a socket message sent on a click
  scores the product markers too.
- A step's requests, each with what asked for it: `web-teardown inspect timeline <step>` (a step
  id such as `j01/s02`). `inspect why <url>` walks from a request only a step made, through the
  journey's earlier steps, back to the document; `inspect code <file> --find <text>` reads a chunk a
  step loaded first and says so. A step is not traced: a trigger is a recorded call's stack, else
  inferred from where the address is written.
- From a step's page and recording: `iframe` items ([security-headers.md](security-headers.md)) for
  frames a step left on the page, such as a payment form, and `media-manifest` items
  ([api.md](api.md)) for a playlist fetched after a play click.
- A run captured before steps kept recordings has none of these for its steps.
- Under rendering, per loaded page: `input-delay` and `hydration-end` say how long a first action on the
  page waits and when its handlers are attached; `trace` marks a page whose load was not traced, with
  the reason, so its triggers are inferred. A step's own delay is not measured.
- No journey, no items: the evidence then has no `flows` entry at all.

## Walkthrough

Per journey, in step order. Every fact gets its anchor ([report.md](report.md), "Anchors"); a
step's anchor is its evidence id, and a request's is its method and path.

1. **The journeys.** The owner's named journeys, each with its steps and where it stopped. With
   none named, propose the site's core journeys from what its pages offer (a search box, a list
   to a detail page, a form, a cart) and walk the ones that do not need an account or money.
   Done when every journey has run or has its reason for not running.
2. **Per step, the action and the move.** What the person did, and the `step` item's navigation:
   a `full load` (a new document: the server or edge answered), `client-side` (the router: name
   its `pushState` or `replaceState`), an `address change` with no History call (a hash change), or
   `none` (the page changed in place: a dialog, a filter, a tab).
3. **Per step, the requests.** In order: each API call (method, host and path, as the `step`
   item's `api` labels them), each document, each route chunk (`chunks`), and the telemetry beacons
   as one count. For each API
   call, name the code that made it (the step's `triggers`, read with `inspect code`; else found
   with `inspect code --find`, inferred) and what it sent: the
   request shape from the API answer, a write marked as one. A `step` item holds no status: cite one
   only from a sign-in journey's `hop`, or from an `endpoint` item a page load made for the same call,
   and say it is that load's.
   For the first step after a load, say what an early action meets (that page's `input-delay` and
   `hydration-end`).
4. **Per step, the state change.** Cookies and storage keys added or removed, the title, the text
   gained or lost, and `served by` from `step-flow`: a change with no request means the page's own
   state or cache served it (inferred; name the holder from the data-flow answer).
5. **Per step, what the person sees.** The page's change in plain terms, from the text change
   and the address: a results list, a new page, a dialog, an error. Say whether something showed
   before the answer arrived (an optimistic change, a spinner) when the step's order shows it.
6. **Branches and failures.** An error or validation message (the step's text change, then
   `ab snapshot`), a redirect, a refused bot check: what the person sees, and what the site
   does next. A multi-step form or cart is a state machine: write its states and what moves
   between them.
7. **Where it stopped.** The step before an order, a message or a settings change, and what the
   next step would send, from the code (`inspect code --find` the endpoint the button posts to),
   marked inferred. A journey a `sign-in-wall` stopped says "blocked by sign-in" and cites it.

## Journey shapes and their markers

| Shape | Markers in the steps | Where the work happens |
|---|---|---|
| Classic multi-page | every step a `full load`; forms `POST` a document, then a `303` or `302` (post, redirect, get) | the server renders each page |
| Single-page app | `client-side` steps with `pushState`; JSON calls; route `chunks` | the browser; the server answers data |
| Hybrid | `client-side` within a section, a `full load` at a boundary (sign-in, checkout, a separate app) | both; the boundary is a separate app or host |
| HTML over the wire | requests answered with HTML fragments (`text/html` to `hx-*` or Turbo frame requests), no JSON | the server renders fragments |
| Server actions | `POST` to the page's own address with `Next-Action`, answered with `text/x-component` | server functions; the client router re-renders |
| Dialog or in-place flow | `none` navigation, text change, calls or none | the page's state; the address does not record the step |
| Hosted third-party step | a `full load` to another origin (payment, identity provider) and back with a redirect | the vendor's pages |

## Graphs

- **One sequence per journey** (`sequenceDiagram`, you draw it): participants are the person,
  the page (the browser and its code), and each host the steps called. Per step: the action as a
  message from the person, each request as a message to its host, the answer back,
  then a `Note over` the page for the move and state change, and one for what the person sees.
  Put the step's evidence id in its first message. This is the deep dive's required graph.
- **States** (`stateDiagram-v2`) for a multi-step form, a cart or a wizard.
- **A journey map** (`flowchart LR`) when a journey crosses several templates or hosts: pages as
  nodes, edges labelled `full load` or `client-side`.

```mermaid
sequenceDiagram
    actor U as Person
    participant P as Page (browser)
    participant A as api.shop.example
    U->>P: types "lamp" and presses Enter (E40)
    P->>A: GET /v1/search?q
    Note over P: client-side, pushState /search?q, +0 storage keys
    Note over U,P: results list appears, 24 items
    U->>P: clicks the first result (E41)
    P->>A: GET /v1/items/{id}
    Note over P: client-side, route chunk loaded
    U->>P: Add to cart (E42)
    P->>A: POST /v1/cart-items
    Note over P: +1 storage key persist:root, badge shows 1
```

```mermaid
stateDiagram-v2
    [*] --> Cart
    Cart --> Address: Continue, client-side
    Address --> Payment: POST /v1/checkout/address
    Address --> Address: error message, fields marked
    Payment --> Hosted: full load to the payment host
    Hosted --> Done: redirect back with an order id
```

## Why this and not the alternatives

One row per shape in the report; a site often has several, one per journey.

| Model | Proves it | Rules it out |
|---|---|---|
| Multi-page | `full load` on every step; documents in each step's requests | `client-side` steps |
| Single-page app | `client-side` steps with History calls; JSON calls; route chunks | documents on every step |
| Hybrid with a boundary | client-side steps, then a `full load` to another app or host | one navigation kind throughout |
| HTML over the wire | fragment requests answered with `text/html`, Turbo or htmx markers | JSON answers driving the change |
| Server actions | `Next-Action` posts to the page's address | calls to a separate API |
| Optimistic client | the text changes in a step whose write is answered later, or fails and reverts | the change only after the answer |
| State held in the client | steps `served by` the page; storage keys added without a write | a request behind every change |

## What it means

- **Speed per step:** requests and bytes each step costs, and which steps need a whole document.
- **Resilience:** what the person sees on an error or a slow answer; whether the address records
  the step (a reload or a shared link lands in the same place).
- **What leaves the device:** writes per journey, the hosts they go to, telemetry per step.
- **Boundaries:** where the journey leaves the site's own app (a payment host, an identity
  provider) and what state crosses it.
- **What to copy or avoid,** for example "the cart persisted in storage survives a reload, but
  checkout re-validates it on the server".

## Depth checklist

- [ ] Every named journey walked, or its reason given; the stop point named.
- [ ] Per step: action, navigation kind, requests, state change, what the person sees,
      each with the step's evidence id.
- [ ] Per write: the code that sends it (its trigger, else inferred, with its line) and its request
      shape.
- [ ] Error and branch paths seen, or named as open points.
- [ ] One sequence diagram per journey; a state diagram for a multi-step form or cart.
- [ ] A why-not table with this site's markers in every row.
- [ ] With no journey: the verdict line says "not covered", names the journeys that would cover it,
      and lists what the code shows they would call.

On angular.dev, for instance (the run of 2026-12-02; its ids, file names, lines and numbers are that run's: take yours from your own): the run walked no journey, so the evidence has no `flows` entry and
the verdict line is "not covered". The pages offer three journeys worth walking: search (the dialog's
Algolia client ships in `main-QC4SN65M.js:260`; history kept in `docs-search-history-v1`), a move
between guide pages (client-side through `provideRouter`, inferred in the routing answer), and
switching docs version (the picker fed by `versions.json`, whose `url` field suggests a `full
load` to another address, inferred). None needs an account or money.

## The verdict

One line on how the site moves through its journeys, for example "a client-side app: search and
cart change the address with pushState and call REST; checkout is a full page load to a separate
payment host".
