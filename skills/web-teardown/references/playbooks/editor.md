# Editor playbook

Users of an editor change a document in place: they type, format, undo, and expect the work to be
saved without asking; in a shared document they watch others change it at the same time. The
textbook design is GreatFrontEnd's "Google Docs" (collaboration: a central server, revisions,
offline recovery, per-user undo), with its "Rich Text Editor" for editing itself (the document
model and the browser's input).

## Contents

- Signals
- Defining constraints
- Non-functional demands
- Decisions
- Architecture, data model and interface
- Deep dives
- Where makers publish

## Signals

The markers `design/product.md` scores for `editor`. Confirm each against its anchors before part 1
leans on it.

| Marker | Weight | What it sees | Confirm by hand |
|---|---|---|---|
| `editor-markup` | 4 | the feature "edit rich text" (a class `ProseMirror`, `ql-editor`, `DraftEditor-root` or `tiptap`, or a `data-slate-editor` or `data-lexical-editor` attribute) or "edit code" (a class `cm-editor`, `CodeMirror`, `monaco-editor` or `ace_editor`) on a rendered page | the editor holds the user's document; a docs site's live code sample or a comment box is one widget |
| `editor-library` | 2 | a stack item whose name holds, as a whole word, `prosemirror`, `slate`, `lexical`, `quill`, `codemirror`, `monaco`, `tiptap`, `ckeditor`, `tinymce` or `draft.js`, or a technology in the category "Rich text editors" | what the library is for on this page: a code viewer or a comment box is not the product |
| `contenteditable` | 2 | an element on a rendered page with `contenteditable` empty, `true` or `plaintext-only` | its size and role; a one-line composer is a [chat](chat.md) or comment signal |
| `operations-socket` | 4 | a WebSocket or event stream with a message shape, among its samples or those journey steps sent (`step shapes`), that has a key `op`, `ops`, `operation`, `operations`, `delta`, `steps`, `revision`, `clientid` or `awareness` | the messages change the document; its misses are listed under "Operation transport" |
| `autosave` | 2 | any `endpoint` with method `PUT` or `PATCH`, on any host, seen in a page's load or in a journey step (`in-steps`) | the call carries document content, not a preference or a telemetry ping |
| `canvas` | 1 | a `canvas` element (the feature "see canvas graphics") | the canvas is the editing surface, not a chart or an effect |

The draft cannot score these; look for them yourself: an editor drawn without those classes (a
hidden input surface that follows a drawn caret); a collaboration library found only in code
(`inspect code <script> --find sharedb`, `--find automerge`, `--find stepType`); saves made by an
action, which only a journey shows.

**A run that sees the editor** needs `--sign-in` (the owner signs in) and a throwaway test document
as `--page`. Then `web-teardown journey "edit a test document"`, `web-teardown step begin "type a
sentence, then wait" --by owner`, `web-teardown step end`; the same for formatting and undo.

## Defining constraints

Pick at most two, each with the run's numbers ([report.md](../report.md), "3. Defining
constraints").

1. **Typing must feel instant while the truth is far away.** The browser applies a keystroke first
   and reconciles later, so its copy runs ahead of the server. *Measure:* save round-trip
   (`inspect timeline`), calls per editing step, `timeline.md` "Long tasks".
2. **Several people change one document at once.** Edits made against different versions drift
   apart unless transformed or merged. *Measure:* `websocket` and `event-stream` message counts.
   With one user and no live channel, drop this.
3. **No work may be lost.** Tabs close and networks drop between a keystroke and its save.
   *Measure:* step `writes`, `storage` (IndexedDB), `service-worker`.

## Non-functional demands

| Quality | An editor demands | Where the run measures it |
|---|---|---|
| Speed | no input lag; the document readable soon, editable soon after | `vitals`, `timeline.md` "Bytes" and "Long tasks"; input delay is not measured |
| Crawlability | private documents: none; published pages may need it | `seo` `content`, `tag` (`robots`) |
| Accessibility | a labelled editing region, keyboard reach to the toolbar, save state announced | `audit`, `keyboard`, `structure`; `inspect a11y` is refused on a signed-in run |
| Languages | input method composition, right-to-left text | `lang`; `inspect code <script> --find compositionstart` |
| Offline and return visits | edits survive a reload and a dropped network | `storage`, `service-worker`, `cache-storage`; an offline journey |
| Security | permission per document; pasted HTML cleaned | authentication `session`, `csrf`, `header` (`content-security-policy`); `--find DOMPurify` |
| Freshness | others' edits appear within moments | the live channel; `polling` |

## Decisions

Beside the six every report weighs (rendering, single-page or multi-page, data fetching, state,
styling, hosting), an editor decides these.

### How is the text drawn and edited?

| Option | The capture shows | Look in |
|---|---|---|
| `contenteditable` run by an editor library with its own model | the library's classes or attributes (below) | `document.md` regions, `features.md` "edit rich text" |
| `contenteditable` with the HTML itself as the document | an editable region, no library markers; `execCommand` in code | `inspect code <script> --find execCommand` |
| Own layout on a canvas | large `canvas` elements, text absent from the DOM, a hidden input surface | `inspect anatomy <page>`, `inspect diff <page>` |
| A code editor | `cm-editor`, `monaco-editor`, `ace_editor` | `features.md` "edit code" |
| A plain `textarea` (Markdown, preview beside it) | a `textarea` and a second region that follows it | `document.md` regions |

> [!NOTE]
> **Textbook default: `contenteditable` controlled by a library that keeps a tree model.**

### How do concurrent edits merge?

| Option | The capture shows | Look in |
|---|---|---|
| Operational transformation (OT): a central server rewrites an edit against the edits it missed | messages with a revision or version number and a list of operations | `websocket` shapes, `inspect code <script> --find revision` |
| CRDT (a data type whose copies merge to one result in any order), relayed by a server | binary frames; Yjs or Automerge in code | `inspect code <script> --find "Yjs was already imported"`, `--find automerge` |
| CRDT, browser to browser | `RTCPeerConnection` in code beside a signalling socket | `inspect code <script> --find RTCPeerConnection` |
| Last write wins, per field or block | `PATCH` of one block or property; a version or timestamp field | `endpoint` shapes |
| A lock, or no merging (one editor at a time) | a lock call, a "someone else is editing" string, a `409` or `412` on save | `endpoint`, `error-shape` |

> [!NOTE]
> **Textbook default: OT through a central server with a revision log**; a CRDT is the alternative.

## Architecture, data model and interface

Expect these parts ([report.md](../report.md), parts 5 to 7); a missing one is a finding. Dashed
parts of the textbook editor depend on collaboration or offline support:

```mermaid
flowchart LR
  subgraph server["Server"]
    api["Document API"]
    sync["Collaboration server"]
    db["Snapshots and revision log"]
  end
  subgraph client["Client"]
    ui["Toolbar and page"]
    core["Editor core: tree model"]
    eng["Sync engine: pending and sent edits"]
    idb["Offline store: IndexedDB"]
    pres["Presence: cursors, names"]
  end
  api --> core --> eng
  ui --> core
  eng -.-> sync -.-> db
  api --> db
  eng -.-> idb
  sync -.-> pres
```

| Entity | Source | Fields to look for | Held in |
|---|---|---|---|
| Document | server | id, title, revision or version, permissions, updated at | store |
| Node (block, run of text) | server, client | type, children, text, marks, a stable id | editor model |
| Operation batch | client, server | request id, base revision, operations, author | sync engine buffers |
| Presence | server | user, colour, selection range | memory only |
| Offline record | client | snapshot, base revision, unsent batches | IndexedDB |

The interface to expect: a snapshot with its revision, an update, an acknowledgement, a peer
update, a catch-up after reconnecting; apart, calls for comments, sharing and version history.

## Deep dives

Ranked for an editor. The focus goes first ([README.md](README.md)); a dive with no evidence drops.

| Rank | Dive | Recipe | Why it ranks |
|---|---|---|---|
| 1 | Document model | [below](#document-model) | everything else operates on it |
| 2 | Collaboration sync | [below](#collaboration-sync) | the defining constraint in a shared document |
| 3 | Operation transport | [below](#operation-transport) | the contract between browser and server |
| 4 | Autosave and offline | [below](#autosave-and-offline) | when work becomes safe, and what a dropped network costs |
| 5 | Undo | [below](#undo) | hard once others edit too |
| 6 | Authentication | [authentication.md](../authentication.md) | who may open and change a document, over HTTP and the socket |
| 7 | Data flow | [data-flow.md](../data-flow.md) | the snapshot, the store, what refreshes |
| 8 | Accessibility | [accessibility.md](../accessibility.md) | a custom editing surface can lose what the browser gives |

### Document model

- **Look in:** `features.md` "edit" rows; `inspect anatomy <page>`; stack items; `inspect code
  <script> --find beforeinput`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| ProseMirror, or Tiptap on top of it | class `ProseMirror` (Tiptap adds `tiptap`); JSON like `{type, content: [...]}`; changes as steps with `stepType` |
| Lexical | `data-lexical-editor`, `data-lexical-text`; a saved `{root: {children: [...]}}` |
| Slate | `data-slate-editor`, `data-slate-node`; a saved list of `{type, children}` |
| Quill | `ql-container`, `ql-editor`; the Delta format `{ops: [{insert: ...}]}` |
| CKEditor, TinyMCE, or its own model | `ck-editor__editable`; `tox-tinymce`, `mce-content-body`; none of these: read the input handlers |
| CodeMirror, Monaco | `cm-editor` and `cm-content`; `monaco-editor`, `MonacoEnvironment`: plain text by lines |

- **What it means:** what the model can express, its bytes, whether collaboration has a binding.
- **When the run cannot show it:** with no rendered editor, the library is shipped only.

### Collaboration sync

- **Look in:** `websocket`, `event-stream`, `channel`; step writes; `inspect code <script> --find
  baseRevision`, `--find awareness`.

**Tell the options apart** (the model first, under "How do concurrent edits merge?"):

| Library or service | Look for |
|---|---|
| ShareDB (OT) | JSON messages keyed `a` (the action) with `c`, `d`, `v` and `op`; `sharedb` in a source map |
| ProseMirror's collab module | `steps`, `version` and `clientID` in a write or a message |
| Yjs (CRDT) with `y-websocket` or Hocuspocus | binary frames, a document name in the socket's address, `--find "Yjs was already imported"` |
| Automerge (CRDT) | binary frames, `automerge` in code, a WebAssembly request |
| A hosted service (Liveblocks, Firestore) | the vendor's host in `third-party` or `websocket` items |

- **What it means:** where order is decided, what the server keeps, how offline copies meet.
- **When the run cannot show it:** a merge needs two sessions; mark the algorithm inferred.

### Operation transport

- **Look in:** `websocket` (counts, shapes), `event-stream`; `inspect why <socket address>`;
  `inspect code <script> --find "new WebSocket("`, `--find ack`.
- **Textbook default:** operations only, with a base revision, one batch in flight.

**Tell the options apart:**

| Option | The markers |
|---|---|
| WebSocket, own protocol or a library's | a `websocket` item (its value names Socket.IO and others); types such as join, update, ack |
| Event stream down, requests up | an `event-stream` item plus `POST` writes |
| Long polling | requests held open for many seconds, reissued on each answer (`inspect timeline`) |
| Plain requests only | writes and reads, no live channel |

- **What it means:** tabulate the messages; say what a lost one costs and how a gap is replayed.
- **When the run cannot show it:** only the first three messages each way on a first load; none
  from journey steps; a Socket.IO event shows as `[string]`. Read the code; mark it inferred.

### Autosave and offline

- **Look in:** step `writes` and `repeated`; `endpoint` `PUT`, `PATCH`, `POST`; `storage`,
  `service-worker`, `client-cache`; `inspect code <script> --find debounce`, `--find beforeunload`,
  `--find indexedDB.open`.
- **Offline journey,** with the owner's OK: `web-teardown ab set offline on` in one `--by owner`
  step, `off` in the next.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Saved after a typing pause | one write per step after the pause; a debounce delay in code |
| Saved on a timer | `repeated` writes during a long step; `setInterval` beside the save |
| Saved over the live channel | no HTTP write; the socket carries the edits |
| Explicit save, or only on leaving | a save control; `sendBeacon` or `keepalive` on `visibilitychange`; a `beforeunload` warning |
| Unsent edits kept durably | IndexedDB or a `localStorage` draft written by the sync code; `y-indexeddb` |
| Full offline | the above plus a service worker with `fetch-handler` and a cached app shell |
| Online only | editing blocked or a warning when offline; nothing stored |

- **What it means:** the work at risk, the write load, whether a stale save can win (`409`, `412`).
- **When the run cannot show it:** no keystroke-to-write time is recorded; database names do not
  prove edits are stored; an open socket may survive offline emulation. Take these from code.

### Undo

- **Look in:** an owner's "undo" step; `inspect code <script> --find historyUndo`, `--find
  UndoManager`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| The browser's own undo | `contenteditable` or `textarea` with no history code |
| The editor's history stack | its history module; `beforeinput` of type `historyUndo` intercepted |
| Per-user undo in a shared document | `UndoManager` with tracked origins (Yjs); remote changes kept out of history |
| Server-side versions | a version list and a restore call |

- **What it means:** whether undo can remove a colleague's words, and survives a reload.
- **When the run cannot show it:** whose edits undo touches needs two sessions; infer from code.

## Where makers publish

- **Blogs:** Google Drive and Workspace, Figma, Notion, Atlassian, Dropbox and Linear engineering.
- **Library authors:** ProseMirror (and Marijn Haverbeke's blog), Lexical, Yjs, Automerge, ShareDB.
- **Search:** `"<company>" collaborative editing`, `"<company>" CRDT`, `"<company>" operational
  transformation`, `"<company>" editor architecture`. Public names only.
