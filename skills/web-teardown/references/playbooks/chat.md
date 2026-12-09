# Chat playbook

Users of a chat read conversations whose messages arrive while they watch, write replies that must
appear at once, scroll back through history, and look to see who is there and what is unread. The
textbook design is GreatFrontEnd's "Chat Application (Messenger)".

## Contents

- Signals
- Defining constraints
- Non-functional demands
- Decisions
- Architecture, data model and interface
- Deep dives
- Where makers publish

## Signals

The markers `design/product.md` scores for `chat`. Confirm each against its anchors before part 1
leans on it.

| Marker | Weight | What it sees | Confirm by hand |
|---|---|---|---|
| `live-channel` | 3 | any `websocket` or `event-stream` item, whatever it carries | it is not a development reload socket, analytics or a price ticker |
| `message-shapes` | 3 | a live channel with a message shape that has a key `message`, `messages`, `text`, `channel`, `sender`, `author`, `room`, `conversation` or `chat` | the shape is a chat message; `channel` or `text` alone fits many protocols |
| `message-list` | 2 | an element with `role="log"`, or a structure repeated three times or more whose tag or class says `message` | the rows are people's messages, not form errors or notices |
| `composer` | 3 | a `textarea`, or an element with a `contenteditable` attribute, whose placeholder, `aria-label`, `name` or class says `message`, `reply` or `chat` | it sends into a conversation; a comment box under an article also matches |
| `chat-address` | 2 | a kind of address with a `chat`, `channel(s)`, `message(s)`, `inbox` or `conversation(s)` segment | the page behind it is a conversation, not documentation about messages |
| `chat-widget` | 1 | a technology in the category "Live chat" | a support bubble on another product makes chat secondary at most |

The draft cannot score these; look for them yourself: long polling, a socket opened in a worker
or after the first load, a chat service found only in code (`inspect code <script> --find pusher`,
`--find phx_join`, `--find _matrix`), and notifications (`--find PushManager`).

**A run that sees the chat** needs `--sign-in` and, as `--page`, a conversation between accounts the
owner controls. **Sending to a real person is the owner's step, never the agent's.** The owner also
picks what is opened (it can mark messages read). `web-teardown journey "send a test message"`,
`step begin "send one message" --by owner`, `step end`. Never print raw recorder samples.

## Defining constraints

Pick at most two, each with the run's numbers ([report.md](../report.md), "3. Defining
constraints").

1. **Messages arrive unasked, over a connection that drops.** The server needs a held channel, and
   what was sent while it was down must be fetched once, in place. *Measure:* channel message
   counts, history calls at load, catch-up code.
2. **A sent message must appear at once and never twice.** Shown early, it has no server id, may
   fail, and returns on the live channel. *Measure:* the send step's `writes`; client ids in code.
3. **A long history that grows at both ends,** without the view jumping. *Measure:* rows in
   `design/components.md`, history page size, `pagination` flag, long tasks.

## Non-functional demands

| Quality | A chat demands | Where the run measures it |
|---|---|---|
| Speed | the last conversation readable fast; incoming messages without jank | `vitals`, `timeline.md` "Bytes" and "Long tasks"; delivery delay is not measured |
| Crawlability | none for private conversations; public archives may be indexed | `seo` `content`, `tag` (`robots`) |
| Accessibility | new messages announced politely, keyboard reach to list and composer | `structure` (`role="log"`), `audit`, `keyboard`; `inspect a11y` is refused on a signed-in run |
| Languages | mixed-direction text, input method composition (Enter must not send mid-word) | `lang`; `inspect code <script> --find isComposing` |
| Offline and return visits | history shown from a local copy; unsent messages kept | `storage`, `service-worker`, `second-load` |
| Security | the channel authenticated; message HTML escaped; end-to-end encryption if claimed | `session`, `csrf`, `header` (`content-security-policy`), `third-party` |
| Freshness | live while open, caught up after sleep | the channel, `polling`, `--find visibilitychange` |

## Decisions

Beside the six every report weighs (rendering, single-page or multi-page, data fetching, state,
styling, hosting), a chat decides these.

### How do new messages reach the browser?

| Option | The capture shows | Look in |
|---|---|---|
| WebSocket, both directions | a `websocket` item; frames sent and received | `inspect code <script> --find "new WebSocket("` |
| Server-sent events (a held `text/event-stream` response) down, requests up | an `event-stream` item; `POST` to send | `--find EventSource`, `--find getReader` |
| Long polling (a request the server holds until there is news) | slow requests reissued back to back | `inspect timeline` |
| Interval polling | a `polling` item | `polling` |

> [!NOTE]
> **Textbook default: a WebSocket for live traffic, HTTP for history**, catch-up after reconnects.

### Where do conversations live in the browser?

| Option | The capture shows | Look in |
|---|---|---|
| Memory only (a store or query cache) | `state-library` or `client-cache`; no message database | `data-flow.md` holders |
| A local database that the UI reads from | `IndexedDB` names; Dexie or idb; history shown before the calls answer | `storage`, a second load |
| A synced SDK's cache | Firestore, Matrix or a chat vendor's SDK with its databases | `third-party`, `storage` |

> [!NOTE]
> **Textbook default: a normalized client store, backed by IndexedDB** where it must survive reload.

### How is long history shown?

| Option | The capture shows | Look in |
|---|---|---|
| Cursor pages loaded on scrolling up | `before`, `cursor` parameters; a scroll journey's call | `endpoint` `pagination` |
| Virtualized list (only rows near view in the DOM) | a list library; row count flat while scrolling | [feed.md](feed.md#list-virtualization) |
| Everything kept in the DOM | row count grows with each page | `inspect diff <page>` |

> [!NOTE]
> **Textbook default: cursor pages backwards, scroll anchored, virtualized when long.**

## Architecture, data model and interface

Expect these parts ([report.md](../report.md), parts 5 to 7); a missing one is a finding. Dashed
parts of the textbook chat are often folded into others:

```mermaid
flowchart LR
  subgraph server["Server"]
    api["Chat API: history, send"]
    gw["Real-time gateway"]
    push["Push service"]
  end
  subgraph client["Client"]
    conn["Connection manager"]
    store["Store: conversations, messages"]
    queue["Send queue"]
    db["IndexedDB"]
    list["Conversation list"]
    thread["Message list and composer"]
  end
  gw --> conn --> store --> list
  api --> store --> thread
  thread --> queue --> api
  store -.-> db
  push -.-> db
```

| Entity | Source | Fields to look for | Held in |
|---|---|---|---|
| Conversation | server | id, members, last message, unread count, last read marker | store |
| Message | server, client | server id, client id, conversation, sender, body, sent at, sequence, status | store, database |
| User | server | id, name, avatar, presence, last seen | store |
| Outgoing message | client | client id, body, attempts, status | send queue |
| Live event | server | type, conversation, payload, sequence | applied, then dropped |

The interface to expect: conversation list, paged history, send and acknowledgement, read marker,
upload, and live events (message, edit, receipt, typing, presence).

## Deep dives

Ranked for a chat. The focus goes first ([README.md](README.md)); a dive with no evidence drops.

| Rank | Dive | Recipe | Why it ranks |
|---|---|---|---|
| 1 | Message transport | [below](#message-transport) | the defining constraint: delivery over a held channel |
| 2 | Ordering and catch-up | [below](#ordering-and-catch-up) | no gaps, no duplicates, one order |
| 3 | Optimistic send | [below](#optimistic-send) | the interaction users judge |
| 4 | Delivery, read state and presence | [below](#delivery-read-state-and-presence) | what each side is told about the other |
| 5 | Data flow | [data-flow.md](../data-flow.md) | the store that history and live events both feed |
| 6 | Unread counts | [below](#unread-counts) | state that must agree across lists, tabs and devices |
| 7 | Authentication | [authentication.md](../authentication.md) | how the channel proves who is listening |
| 8 | Accessibility | [accessibility.md](../accessibility.md) | a log that changes by itself |

### Message transport

- **Look in:** `websocket`, `event-stream`, `polling`, `third-party`; `inspect why <socket
  address>`; `inspect code <script> --find "new WebSocket("`, `--find reconnect`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Socket.IO | `/socket.io/?EIO=4&transport=websocket`, often after `transport=polling` requests; frames start with digits such as `42` |
| Pusher | a `pusher.com` or `pusherapp.com` socket host; events named `pusher:…` in code |
| Ably | an Ably host (`ably.io` and the vendor's other domains); `ably` in code |
| Phoenix, SignalR, Action Cable | `/websocket?vsn=` and `phx_join`; `/hubs/` or `signalr`; `/cable`, subprotocol `actioncable-v1-json` |
| GraphQL subscriptions, MQTT | subprotocol `graphql-transport-ws` or `graphql-ws`; `mqtt` with binary frames |
| Matrix, Firestore | `/_matrix/client/…/sync` held open; `firestore.googleapis.com` `Listen/channel` |
| Raw WebSocket or event stream | none of these; read the message handler's `switch` on type |

- **What it means:** connections per user and tab, fallbacks, heartbeat traffic, backoff.
- **When the run cannot show it:** only the first three messages each way on a first load; from
  journey steps only what the page sent (`sent in steps`, `step shapes`; each cut at 2,048
  characters, 500 per document, past that `step sends not logged`), not what it received; array
  frames keep one element (Socket.IO, Phoenix payloads lost); binary frames show as
  `<ArrayBuffer>`. Infer from code.

### Ordering and catch-up

- **Look in:** `websocket` shapes, history parameters; `inspect code <script> --find sequence`,
  `--find lastEventId`, `--find since`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| A server sequence per conversation | a `seq` or offset field; code that notices a skipped number and fetches the range |
| Sortable server ids or timestamps | sort by id or `created_at`; catch-up with `after=<id>` |
| The channel's own resume | an event stream's `Last-Event-ID`; a resume token sent on reconnect |
| Refetch on reconnect | the history or conversation call repeated when the channel reopens |
| Arrival order, client clock | append on receipt, local time stamps; no catch-up |

- **What it means:** whether people see one order, and whether a sleeping laptop misses messages.
- **When the run cannot show it:** with the owner's OK, steps around `web-teardown ab set offline
  on` and `off` (an open socket may survive); otherwise infer from code.

### Optimistic send

- **Look in:** the send step's `step-flow`; `inspect code <script> --find nonce`, `--find tempId`,
  `--find retry`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Shown at once, reconciled by a client id | an id made in the browser, sent and echoed back; statuses `sending`, `sent`, `failed` |
| Shown at once, replaced by the echo | a temporary row removed on the server's message; no shared id |
| Shown after the answer | the composer disabled or spinning until the response |
| Durable send queue | unsent messages in IndexedDB or `localStorage`, retried after a reload |

- **What it means:** what the sender sees on failure, whether a retry can post twice.
- **When the run cannot show it:** "shown before the answer" is not recorded; infer from code.

### Delivery, read state and presence

- **Look in:** live event shapes and counts; writes on opening a conversation; `polling`; `inspect
  code <script> --find lastRead`, `--find receipt`, `--find presence`, `--find typing`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| A read marker per member and conversation | one write holding the last read id or time |
| A receipt per message (sent, delivered, read) | receipt events or writes carrying message ids; three statuses in code |
| Sent or failed only | no receipt names |
| Presence by heartbeat or polling | a small frame or a status call at an even interval |
| The vendor's presence | Phoenix `presence_state` and `presence_diff`; Pusher `presence-` channels |
| Typing notices | a throttled event on keypress that expires on a timer |

- **What it means:** fan-out cost, what counts as read, how stale "online" can be.
- **When the run cannot show it:** receipts need a second account the owner drives; infer from code.

### Unread counts

- **Look in:** the list's response shape (`unread`, `last_read`); `inspect code <script> --find
  unread`, `--find document.title`, `--find setAppBadge`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Counted by the server | a count field in the list; events that carry a new count |
| Counted in the browser | a read marker compared with loaded messages in code |
| Mixed | a server count at load, raised by live events, reset on the read write |

- **What it means:** whether counts agree across tabs and devices after missed events.
- **When the run cannot show it:** without a second account, infer the update path from code.

## Where makers publish

- **Blogs:** Slack, Discord, Meta (Messenger, WhatsApp), LinkedIn and Signal engineering.
- **Protocols:** the Matrix specification; Phoenix, Socket.IO, Pusher and Ably docs.
- **Search:** `"<company>" real-time messaging`, `"<company>" websocket architecture`,
  `"<company>" message ordering`, `"<company>" presence`. Public names only.
