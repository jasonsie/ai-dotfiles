# Product-type playbooks

A **playbook** is the textbook design of one kind of product: what its users do, the force that
shapes it, the decisions it faces and the deep dives that matter. The report reads a playbook
before it writes parts 1 to 8 ([report.md](../report.md)). A playbook is guidance, not evidence:
the report cites it as "the textbook option", and every fact about the site still comes from the
run (an E-number, an anchor, a draft row) or a maker's source (a D-number).

## Contents

- The types
- Picking the primary type and secondary ones
- How the focus reorders the deep dives
- The shape every playbook shares
- Searching for makers' sources

## The types

The ids are the ones `design/product.md` scores (`teardown/design/product.py`).

| Type | One line | Textbook write-up (a pointer, not a source about the site) | Playbook |
|---|---|---|---|
| `content` | pages people read: docs, blogs, news, marketing; built ahead and found through search engines | web.dev "Rendering on the web"; patterns.dev "Static rendering" | [content.md](content.md) |
| `feed` | an endless, ranked list of cards, often images, loaded as you scroll | GreatFrontEnd "Pinterest", "News Feed (Facebook)", "Photo Sharing (Instagram)" | [feed.md](feed.md) |
| `editor` | a document people change in place, alone or together | GreatFrontEnd "Google Docs", "Rich Text Editor" | [editor.md](editor.md) |
| `commerce` | products, a cart and a checkout | GreatFrontEnd "E-commerce Marketplace" | [commerce.md](commerce.md) |
| `dashboard` | signed-in screens of live data: tables, charts, settings | GreatFrontEnd "Email Client (Gmail)" for the app shell | [dashboard.md](dashboard.md) |
| `chat` | conversations whose messages arrive while you watch | GreatFrontEnd "Chat Application (Messenger)" | [chat.md](chat.md) |
| `media` | video or audio played in the page | GreatFrontEnd "Video Streaming (Netflix)" | [media.md](media.md) |
| `booking` | places and dates to search, compare and reserve, often on a map | GreatFrontEnd "Travel Booking (Airbnb)" | [booking.md](booking.md) |
| `search` | a query box whose answers are the product | GreatFrontEnd "Autocomplete" | [search.md](search.md) |

## Picking the primary type and secondary ones

1. **Read the draft's guess.** `design/product.md` (or `web-teardown inspect design product`)
   ranks the nine types by the summed weights of the markers seen. The guess is **clear** at a top
   score of 5 or more, and **weak** below. A type scoring at least 5 and at least half the top
   score is drafted as secondary.
2. **Check it against the playbooks' signals.** Open the top type's playbook, section "Signals".
   Each marker id there says what it sees and what to confirm by hand. Drop a marker its anchors
   do not hold (a "prices" hit inside a code sample is no shop). Add what the draft cannot score:
   a library found only in shipped code, a journey's calls, a route the run never opened.
3. **Name one primary type.** It is the type whose defining constraint the run's numbers show. A
   docs site with an instant-search box is `content` first: its address count and server text are
   what shape it; search is one feature on top.
4. **Name secondary types** when a second type's signals hold on their own (a search engine and a
   results address, not only a search button). A secondary type adds its decisions and deep dives
   where the run shows its signals; it never adds its constraints.
5. **Say how close it was.** Two scores within 3 of each other, or a weak guess, make the type a
   judgment: part 1 names both scores and the signals that decided it. A thin capture
   (`product.md`'s note: every page under 600 characters of text, often a bot check) makes the
   scores say little; say so, and name the type from what the pages and calls show.
6. **No marker at all** (the draft guesses none): pick the nearest playbook by what a user does
   (part 2's features), mark the type inferred, and keep to the reference questions for the dives.

## How the focus reorders the deep dives

The focus is what the owner most wants to learn (`start --focus`; the run block's `focus`;
`design/product.md`'s first line). Deep dives rank in this order ([report.md](../report.md),
"8. Deep dives"):

1. **The focus first.** Map it to a dive: a feature ("the version switcher") to the dive that
   explains it (data flow or routing); a part of the page ("the search dialog") to its component's
   dive; a quality ("speed") to its reference (rendering, caching). A focus no dive covers becomes
   its own dive, built in the seven parts from the evidence it touches.
2. **Then the primary playbook's ranking**, skipping what the focus took.
3. **Then where the defining constraint bites** in this run: a dive with no evidence drops and the
   next one takes its place; a dive the playbook ranks low rises when the run's numbers show the
   constraint there.

A focus may narrow the scope: with "how search works", part 4 keeps only the decisions search
touches, and the other dives shrink to verdict lines in the appendix. Say so in part 1.

## The shape every playbook shares

Each playbook follows [report.md](../report.md)'s table "What the contract takes from a playbook",
one section per row, in its order. An opening paragraph says what users of the type do and which
write-up is its textbook design.

| Section | Feeds report part | Holds |
|---|---|---|
| Signals | 1 | each marker id of `design/product.md` for the type, with its weight and what it sees; what to confirm by hand |
| Defining constraints | 3 | the candidate forces, why each is hard, and the run numbers that measure it |
| Non-functional demands | 2 | per quality, what the type demands and where the run measures it |
| Decisions | 4 | the type's own decisions; per option, the capture markers that show it and the textbook default |
| Architecture, data model and interface | 5, 6, 7 | the parts, entities and endpoints to expect; one missing from the run is a finding |
| Deep dives | 8 | the ranking, each row pointing to a reference or to one of the type's own dives below it |
| Where makers publish | 10 | the kinds of places and named blogs to search |

Each of the type's own dives is a short recipe: **Look in** (artifacts, `inspect` commands,
evidence kinds, draft rows), **Tell the options apart** (a table: option, the markers that show it),
**What it means**, and **When the run cannot show it**.

## Searching for makers' sources

After `analyze`, before part 1 ([report.md](../report.md), "Observed, inferred, documented").

- **Search by public names only:** the site's or company's name, the framework, the product type's
  words ("masonry", "infinite scroll", "collaborative editing"). Send nothing from the run: no
  address with its query, no id, no header value, no file name with a hash.
- **Places, in order:** the company's engineering blog and talks; its GitHub organisation (a
  repository the footer or a source-map path names); the framework's showcase or case studies;
  conference talks (a search for `"<company>" <topic> talk`); the playbook's own list.
- **Record each with `web-teardown source add <url> --supports <text>`**, which gives its D-number
  and date; never the site under study. An old post describes the design of its year:
  compare it with the capture, and a clash becomes an open point.
