# Search playbook

Users of a search product type a query, watch answers appear, narrow and sort them, open one, come
back, and share the address. The textbook design is GreatFrontEnd's "Autocomplete"
(**typeahead**, answers while still typing: debounce, cache, out-of-order answers, keyboard use).

## Contents

- Signals
- Defining constraints
- Non-functional demands
- Decisions
- Architecture, data model and interface
- Deep dives
- Where makers publish

## Signals

The markers `design/product.md` scores for `search`. Confirm each against its anchors before part 1
leans on it.

| Marker | Weight | What it sees | Confirm by hand |
|---|---|---|---|
| `results-address` | 4 | a kind of address with `q`, `query`, `search`, `s` or `keyword(s)` in its query, seen as a page, a navigation, a crawled page or a data request (a link alone does not count) | it answers with results; `s` and `query` can mean other things |
| `search-address` | 1 | any kind of address with a `/search` segment, linked ones included | — |
| `search-engine` | 3 | a stack-and-hosting item (technology, library, third-party host) whose name matches Algolia, Elasticsearch, Typesense, Meilisearch or Coveo, or in the "Search engines" category | its calls answer the page's queries; a docs search button is a feature, not the product |
| `search-api` | 3 | an `endpoint` with a path segment `search`, `query`, `suggest`, `autocomplete` or `typeahead`, or a response shape holding the word `hits` or `results` | the answer is the list on screen |
| `search-field` | 2 | an `input` with `type="search"` or `role="searchbox"` | it drives the results; a `textarea` or plain text input used as a search box is missed |
| `facets` | 2 | two or more `select` or `role="combobox"` elements on one page that sits on a search address or inside a container named filter, facet or refine; search boxes and choosers of language, currency, country, theme or version are left out | they filter or sort the results; a combobox may pick what to search |
| `result-list` | 1 | a repeated structure, eight or more, on a template whose address has a search query or `/search` | the repeated items are the results |

For instance, on the kept run `hn.algolia.com-2026-12-01` the draft scores `search` 15 against
`content` 3. Its `facets` hit rests on `combobox` drop-downs that choose what to search, the order
and the date range: confirm which of them narrow results before calling them facets.

The draft cannot score these; look for them yourself:

- **Search on submit or in a dialog** (no results address; `step` items show the call), or
  **GraphQL search** (a `graphql-operation` with a query variable).
- **A search library:** InstantSearch (`ais-` classes), Algolia Autocomplete (`aa-`), DocSearch
  (`DocSearch-`), Downshift (component names).
- **An index in the browser:** Pagefind (`/pagefind/` files), Lunr, FlexSearch, MiniSearch or
  Fuse.js in code, with no search call.

## Defining constraints

Pick at most two, each with the run's numbers ([report.md](../report.md), "3. Defining
constraints").

1. **Every keystroke can be a query, and answers race.** A late old answer must not replace a newer
   one. *Measure:* calls per typing step against characters, each call's duration and size.
2. **An answer must feel instant.** Wait, network, engine and rendering add up. *Measure:* the
   query call's duration and bytes, long tasks, the main script's size.
3. **The result set far exceeds a screen,** so the engine ranks, pages and counts. *Measure:* the
   page size in the request shape, items rendered (`design/components.md`).

## Non-functional demands

| Quality | Search demands | Where the run measures it |
|---|---|---|
| Speed | results soon after typing stops; no jumping layout | `vitals`, the query call in `timeline.md`, "Long tasks" |
| Crawlability | decide whether result pages are indexed at all; the items' own pages usually are | `seo` `content`, `tag` (`robots`, `canonical`), `discovery` |
| Accessibility | a labelled box, arrow keys through suggestions, result counts announced | `audit`, `keyboard`, `structure`; `aria-activedescendant`, a live region |
| Languages | per-language matching; no query mid-composition | `lang`, `inspect code --find compositionstart` |
| Freshness | index lag; whether answers may be cached | `cache-control` on the query call |
| Offline and return visits | back returns the query, results and scroll; recent searches | `storage` keys, a back step |
| Security | the browser holds only a search-only key; highlighted text is escaped | `endpoint` credential names, `content-security-policy` |

## Decisions

Beside the six every report weighs (rendering, single-page or multi-page, data fetching, state,
styling, hosting), search decides these.

### Who answers the query?

| Option | The capture shows | Look in |
|---|---|---|
| Hosted engine, called from the browser | calls to the vendor's host with an application id and a public key (Algolia `/1/indexes/<index>/query` or `/1/indexes/*/queries`, Typesense `/collections/<name>/documents/search`, Meilisearch `/indexes/<name>/search` or `/multi-search`) | `endpoint`, `third-party` |
| The site's API in front of an engine | first-party search calls; engine terms in the shape (`hits`, `_source`) | `endpoint` shapes |
| Server-rendered result pages | results in the server HTML; each query a `full load` | `seo` `content`, `step` |
| Index in the browser | index files fetched once, no call per query | `inspect timeline`, `inspect code` |

> [!NOTE]
> **Textbook default: an API (your own, or a hosted engine) that returns ranked, paged hits with
> highlight markers.** State it first, then "In reality, <host> …".

### When is a query sent, and where does it live?

Options and markers: [Typeahead](#typeahead) and
[The query in the address](#the-query-in-the-address).

> [!NOTE]
> **Textbook default: query as the user types, debounced, with stale answers discarded and recent
> ones cached; keep query and filters in the address, so reload, back and sharing reproduce them.**

### How do more results arrive?

| Option | The capture shows | Look in |
|---|---|---|
| Numbered pages | `page` or `offset` in the request, page buttons | request shape, features |
| Infinite scroll or "load more" | the feature, `IntersectionObserver` beside a paged call | `design/features.md`, a scroll step |

> [!NOTE]
> **Textbook default: pages for a results page, a short unpaged list for suggestions.**

## Architecture, data model and interface

Expect these parts ([report.md](../report.md), parts 5 to 7). A part the run lacks is a finding:
say what was looked for.

```mermaid
flowchart LR
  subgraph server["Server and edge"]
    engine["Search engine or API"]
    index["Index"]
  end
  subgraph client["Client"]
    box["Search box"]
    ctrl["Controller: debounce, ordering"]
    cache["Answers by query"]
    url["Address"]
    facet["Filters and sort"]
    list["Result list"]
  end
  index -.-> engine
  box --> ctrl
  facet --> ctrl
  ctrl --> engine
  engine --> cache
  cache --> list
  ctrl --> url
  url -.-> ctrl
```

| Entity | Source | Fields to look for | Held in |
|---|---|---|---|
| Query | client | text, page, page size, filters, sort, tags | address, controller state |
| Result set and facets | server | hits, total, pages, values with counts | cache keyed by the whole query |
| Hit | server | id, title, address, fields shown, highlight markup and match level | cache |

The interface: a query call, a suggestion call when separate, and click analytics apart.

## Deep dives

Ranked for search. The focus goes first ([README.md](README.md)); a dive with no evidence drops.

| Rank | Dive | Recipe | Why it ranks |
|---|---|---|---|
| 1 | Typeahead | [below](#typeahead) | the defining constraint: keystrokes and racing answers |
| 2 | Results rendering | [below](#results-rendering) | how an answer becomes a screen |
| 3 | The query in the address | [below](#the-query-in-the-address) | back, reload and sharing |
| 4 | Facets | [below](#facets) | how a large set is narrowed |
| 5 | API | [api.md](../api.md) | the query contract and the public key |
| 6 | Rendering | [rendering.md](../rendering.md) | whether results arrive in the HTML |
| 7 | Accessibility | [accessibility.md](../accessibility.md) | the combobox pattern and announcements |
| 8 | Caching | [caching.md](../caching.md) | what may answer a repeated query |

Capture a results address, since `endpoint` shapes come from page loads, not steps. Then
`web-teardown journey "type a query"`; `step begin "type a letter"`, `web-teardown ab type <ref>
"r"`, `step end`; then steps for the rest of the word, erasing a letter, and going back. Use
`type`, not `fill` (which sets the value at once), and public words: they show in step addresses.

### Typeahead

**Look in:** `step-flow` of the typing steps (`requests`, `repeated`, `served by`, navigation);
`step` `triggers`; the query `endpoint` (method, query names, request shape, `cache-control`,
`preflight`); `inspect why <call>`; `inspect code <script> --find debounce`, `--find
AbortController`, `--find clearTimeout`, `--find maxWait`, `--find requestId`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Request per keystroke | one call per typed character (`repeated` count near the word's length) |
| Debounce or throttle | fewer calls than letters; `clearTimeout` beside `setTimeout`, `debounce` or `throttle` with its delay |
| Submit only | no call until Enter or a button |
| Cancel stale calls | `new AbortController`, `.abort()`, a `signal` passed to the call |
| Ignore stale answers | a counter or the query compared when the answer lands |

Erasing a letter with no request (`served by` the page) suggests a cache keyed by the query.

**What it means:** engine load, felt delay, and whether a slow old answer can overwrite a new one.

**When the run cannot show it:** the analyzer records no keystroke times, gaps between a step's
calls or cancelled requests; a delay comes only from code, and an agent types faster than a person.
A large bundle can be recorded without its text (the kept hn.algolia.com run's main script shows
0 B), so `inspect code` cannot read it: leave an open point.

### Results rendering

**Look in:** the hit's response shape (`_highlightResult`, `_snippetResult`, `highlight`,
`_formatted`, `highlights`); `design/entities.md` (the hit); `design/components.md` (the result
structure and count); `inspect diff <page>`; `inspect code --find dangerouslySetInnerHTML`,
`--find innerHTML`, `--find "<mark"`, `--find virtual`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Server-side highlighting | marked-up or match-level fields in the response (Algolia's `_highlightResult` with `matchLevel` and `matchedWords`) |
| Client-side highlighting | plain fields; code splits text on the query |
| Markup inserted as HTML | `innerHTML` or `dangerouslySetInnerHTML` fed by highlight fields; check what escapes it |
| Plain list, paged | as many rows as the page size |
| Virtualized | a tall spacer, rows positioned by script, a virtualization library; row count flat over a scroll |

**What it means:** bytes per answer, render cost per keystroke, injection risk from inserted markup,
and how empty, error and loading states look.

**When the run cannot show it:** the analyzer records no DOM state between keystrokes.

### Facets

**Look in:** the `facets` marker's elements; "choose from a drop-down list", "filter the results",
"sort the results" in `design/features.md`; request fields (`facets`, `facetFilters`,
`tagFilters`, `numericFilters`, `filter`, `sort`) and a facet-count field in the response; a step
per filter change.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Server filtering | a call per change; perhaps counts per value in the response |
| Client filtering | steps `served by` the page |
| Sort by another index | the call's path names another index (Algolia replicas) |
| Native `select` | `select` elements |
| Custom combobox | `role="combobox"` with `listbox` and `option` roles; Downshift, Radix, Headless UI or React Aria names |

**What it means:** calls per refinement and keyboard support of custom controls.

**When the run cannot show it:** without steps that open and change a filter, only default request
fields are seen.

### The query in the address

**Look in:** `step` flags `navigation` and `history` (`pushState`, `replaceState`, `popstate`);
`address-kind` (the query's parameter names); `inspect code --find pushState`, `--find
replaceState`, `--find URLSearchParams`, `--find popstate`; `capture` of a results address with
filters set (do they apply?); `seo` `canonical`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Push per query | each search adds a history entry; back steps through queries |
| Replace while typing, push on submit | `replaceState` in typing steps, `pushState` on Enter or a filter |
| Hash state | `address change` after `#`, no History call |
| Full loads | a form `GET` to `/search?q=`, a document per query |
| Not in the address | navigation `none` while results change |

**Shareable** means a fresh load of the address shows the same query, filters and page.

**What it means:** whether back is useful or flooded with letters, and what a shared link restores.

**When the run cannot show it:** with no journey, how the address is written is unseen.

## Where makers publish

- **Engineering blogs:** the company's own; Algolia, Elastic, Typesense and Meilisearch on
  engines and interfaces; GitHub, Airbnb and Dropbox engineering on their own search.
- **Open source:** the company's GitHub organisation (a search interface is often public);
  InstantSearch, Autocomplete and Downshift docs for what a marker means.
- **Patterns:** the W3C ARIA Authoring Practices combobox pattern; Baymard Institute on search
  usability.
- **Search:** `"<company>" search architecture`, `"<company>" typeahead engineering`, `"<company>"
  autocomplete latency`, `"<product>" source code search UI`. Public names only.
