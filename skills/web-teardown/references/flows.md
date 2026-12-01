# Flows

What happens, request by request, when someone uses the site: each journey the owner named in the
opening question (sign-in, search to cart, checkout), walked step by step in the run's browser.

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
4. Stop a journey before it would place an order, send a message to someone, or change account
   settings, unless the owner says to go on; name where it stopped as an open point.

Each step keeps the requests it caused (from the browser's request log, cleared at
`step begin`) and the page's state before and after; nothing about it leaves the private folder.

## The evidence

- `journey`: its steps in order, the pages it passed through, its total requests and API calls.
- `step`: what the step changed. Navigation: `full load` (a new document), `client-side`
  (History API calls, named), `address change` or `none`; the address and title before and after;
  the API calls it caused, labelled as in the API answer; telemetry beacons; documents loaded;
  cookies and storage keys added or removed (names only); the text the page gained or lost.

## Drawing a journey

One Mermaid `sequenceDiagram` per journey. Participants: the person (owner or agent), the
browser, and each API host the steps called. For each step: the person's action as a message to
the browser; each API call as a message from the browser to its host, with its reply status where
the evidence has one; the navigation and state change as a `Note over Browser`. Cite the step's
evidence id beside the step.

## The verdict

One line on how the site moves through its journeys, for example "a client-side app: search and
cart change the address with pushState and call REST; checkout is a full page load to a separate
payment host".
