# Feed playbook

Users of a feed scroll a ranked, endless list of cards, open one, and come back to where they
were. The cards are often images of many sizes (an image feed: Pinterest, Unsplash, Instagram's
explore grid); the list comes from the server a page at a time. The textbook design is
GreatFrontEnd's "Pinterest" (masonry, image loading, virtualization), built on its "News Feed
(Facebook)" (pagination, the client store) and "Photo Sharing (Instagram)" (image performance).

## Contents

- Signals
- Defining constraints
- Non-functional demands
- Decisions
- Architecture, data model and interface
- Deep dives
- Where makers publish

## Signals

The markers `design/product.md` scores for `feed`. Confirm each against its anchors before part 1
leans on it.

| Marker | Weight | What it sees | Confirm by hand |
|---|---|---|---|
| `image-cards` | 4 | a repeated sibling structure, eight or more, each holding an image (`design/components.md`, "holds an image") | the cards are the content, not a logo strip or a footer of icons |
| `paged-calls` | 2 | an `endpoint` or `graphql-operation` whose `pagination` flag says cursor, page or offset | the paged call returns the cards (its response shape in `design/entities.md`) |
| `infinite-scroll` | 2 | the feature "load more as you scroll" or "load more items": `role="feed"`, `data-infinite-scroll`, an `infinite-scroll` class, or `IntersectionObserver` beside a paged call | a scroll journey shows the next page arriving |
| `image-cdn` | 2 | three or more images whose address carries a width, quality or format parameter (`w=`, `q=`, `fm=`, `auto=`, `dpr=`) | the host is an image service; name it from `third-party` or `cdn` |
| `srcset` | 1 | three or more images with `srcset` | — |
| `masonry` | 3 | an element whose class or tag says `masonry` | the class is on the feed's container; a masonry layout without the word is common (below) |

The draft cannot score these; look for them yourself:

- **A masonry layout without the word:** cards with `position: absolute` and a `transform:
  translate(…)` or `top`/`left` per card, a container with an explicit height, varying card
  heights in one column. `inspect diff <page>` shows whether the positions exist only after
  scripts; `inspect code <script> --find columnHeights` (or `--find masonry`, `--find
  ResizeObserver`) finds the layout code.
- **A native layout:** `column-count` or `columns:` in a stylesheet, or `grid-template-rows:
  masonry` / `display: grid-lanes` (`inspect code <stylesheet> --find column-count`).
- **A placeholder colour per card:** an inline `background-color` on each card, or entity fields
  named like `color`, `dominant_color`, `blur_hash`, `placeholder` (`inspect design entities`).

## Defining constraints

Pick at most two, each with the run's numbers ([report.md](../report.md), "3. Defining
constraints").

1. **Many images of unknown height must tile in order.** A grid row forces equal heights; images
   come in every aspect ratio. Placing each card in the shortest column needs its height before
   its image arrives, so the server must send width and height (or the ratio) with each card.
   *Measure:* cards per page (`image-cards` count), image requests and image bytes on the first
   load (`timeline.md` "Bytes" by type), entity fields that carry dimensions.
2. **The list never ends, but the page cannot grow forever.** Every card added is DOM, layout work
   and decoded image memory. After a few hundred cards, scrolling stutters unless off-screen cards
   leave the DOM. *Measure:* cards in the server HTML against after scripts (`inspect diff`), the
   page size of the paged call, long tasks (`timeline.md` "Long tasks"), and a scroll journey's
   card count before and after.
3. **The first screen is images.** The largest contentful paint is usually a card image, so the
   first screen's images compete with scripts and fonts. *Measure:* `vitals` (largest contentful
   paint, layout shift) per template; the priority and start time of the first image requests in
   `inspect timeline`; image preloads in `document.md`'s loading table.

## Non-functional demands

| Quality | A feed demands | Where the run measures it |
|---|---|---|
| Speed | first cards painted fast; no layout shift as images land; smooth scroll | `vitals`, `timeline.md` "Bytes" and "Long tasks" |
| Crawlability | card detail pages crawlable; the feed itself often is not | `seo` `content` per template, `discovery` (sitemap of detail pages) |
| Accessibility | alt text on every card image, a reading order that matches the visual order, keyboard reach into the feed | `audit` (`image-alt`), `structure`, `keyboard` |
| Languages | right-to-left columns mirror | `lang`, `hreflang-set` |
| Offline and return visits | a return visit restores the scroll position and the cursor | `second-load`, `service-worker`; a back-navigation journey |
| Security | signed-in feeds personalise; the session reaches the API | authentication `session`, `csrf` |
| Freshness | new items on refresh, not mid-scroll | `cache-policy` on the feed call |

## Decisions

Beside the six every report weighs (rendering, single-page or multi-page, data fetching, state,
styling, hosting), a feed decides these.

### How are cards laid out?

| Option | The capture shows | Look in |
|---|---|---|
| JavaScript masonry, absolute positions | per-card `transform`/`top`/`left`, container height set by script; positions absent from the server HTML | `inspect diff`, `inspect code <script> --find translate` |
| CSS columns (`column-count`) | the rule in a stylesheet; order runs down each column, not across | `inspect code <stylesheet> --find column-count` |
| Native masonry (`grid-template-rows: masonry`, `display: grid-lanes`) | the rule, behind a support check (`@supports`) | `inspect code <stylesheet> --find masonry` |
| Uniform grid (rows of equal height) | `display: grid` with fixed rows, images cropped (`object-fit: cover`) | stylesheets, `components.md` |

> [!NOTE]
> **Textbook default: JavaScript masonry with absolute positions.** It keeps the feed's order,
> knows the container's height, and so makes virtualization possible. Pinterest's Gestalt
> `Masonry` component does this. State it first, then "In reality, <host> …".

### How does the next page arrive?

| Option | The capture shows | Look in |
|---|---|---|
| Cursor, loaded before the bottom | a paged call with `cursor`, `after`, `next` or `max_id` (`pagination` flag), triggered from an `IntersectionObserver` callback | `endpoint` flags, `inspect why <call>`, a scroll journey's `step-flow` |
| Page number or offset | `page=`, `offset=`, `start=` | the same |
| "Load more" button | a control named for it (`features.md`), no observer | features, a click journey |
| Server pages (`?page=2` links) | numbered links, a document per page | `address-kind`, `seo` `tag` (`rel=next`) |

> [!NOTE]
> **Textbook default: cursor pagination, prefetched one or two screens early.** Offsets skip or
> repeat items when the feed changes between calls.

### How are images delivered?

| Option | The capture shows | Look in |
|---|---|---|
| An image service with size parameters | `w=`, `q=`, `fm=`, `auto=format` in image addresses; one host | `image-cdn` marker, `inspect timeline` (image rows) |
| Fixed renditions per width | addresses with a width in the path (`/236x/`, `/400/`) | `inspect timeline` |
| `srcset` and `sizes` | `srcset` marker; the image chosen differs by viewport (`--mobile` run) | `srcset` marker, a `--mobile` run |
| Modern formats | `image/avif` or `image/webp` content types | `inspect timeline` (type column), `timeline.md` "Bytes" |

> [!NOTE]
> **Textbook default: an image service, `srcset` per card, AVIF or WebP with a fallback, first
> screen eager and preloaded, the rest lazy.**

## Architecture, data model and interface

Expect these parts ([report.md](../report.md), parts 5 to 7). A part the run lacks is a finding:
say what was looked for.

The textbook feed, server to client; dashed parts are often folded into others:

```mermaid
flowchart LR
  subgraph server["Server and edge"]
    api["Feed API (paged)"]
    img["Image CDN"]
  end
  subgraph client["Client"]
    store["Client store: pins by id, cursor"]
    feed["Feed page"]
    mas["Masonry layout"]
    card["Card"]
    det["Detail overlay"]
  end
  api --> store
  store --> feed
  feed --> mas
  mas --> card
  img --> card
  card -.-> det
```

| Entity | Source | Fields to look for | Held in |
|---|---|---|---|
| Feed | server, client | ordered item ids, next cursor, fetched at | client store |
| Item (pin, photo, post) | server | id, width, height, colour or blur hash, image renditions, alt text, author | hydration payload, then store |
| Layout state | client | column heights, positions per item | memory only, never from the server |

The interface: one paged list call (method, path, page size, cursor parameter, the cursor field in
the response), a detail call, image addresses with size parameters, and telemetry beacons for
impressions. A feed rarely has a live channel; one would push "new items" notices.

## Deep dives

Ranked for a feed. The focus goes first ([README.md](README.md)); a dive with no evidence drops.

| Rank | Dive | Recipe | Why it ranks |
|---|---|---|---|
| 1 | Masonry layout | [below](#masonry-layout) | the defining constraint: order and heights |
| 2 | Image loading | [below](#image-loading) | the bytes and the first paint are images |
| 3 | Infinite scroll and pagination | [below](#infinite-scroll-and-pagination) | how the list grows; the cursor contract |
| 4 | List virtualization | [below](#list-virtualization) | what keeps a long session smooth |
| 5 | Rendering | [rendering.md](../rendering.md) | whether the first cards arrive in the HTML |
| 6 | Data flow | [data-flow.md](../data-flow.md) | the store, the hydration payload, refresh |
| 7 | Caching | [caching.md](../caching.md) | image lifetimes and the feed call's policy |
| 8 | Accessibility | [accessibility.md](../accessibility.md) | alt text and reading order in a grid of images |

### Masonry layout

**Look in:** `design/components.md` (the repeated card structure, its count, server-sent or not);
`inspect diff <page>` (positions or cards added after scripts); `inspect anatomy <page>` (the
feed region and its markers); `inspect code <script> --find masonry`, `--find columnHeights`,
`--find ResizeObserver`; stylesheets with `--find column-count` and `--find masonry`, and the same
on the page (`inspect code <page> --find column-count`), which searches its inline `<style>` blocks;
`--find 'class="'` and a card's class there shows what the server sent of the grid.

**Tell the options apart:** the table under "How are cards laid out?". Two more markers: cards in
the server HTML without positions, then positioned after hydration, show a server-rendered order
and a client layout (Pinterest's pattern); a column-by-column DOM order (all of column 1, then
column 2) shows a "rows of columns" layout, which breaks keyboard and reading order.

**What it means:** script layout costs a measure pass per batch and a reflow on resize; CSS
columns cost the feed's order; native masonry is not yet in every browser.

**When the run cannot show it:** without a resize or a `--mobile` run, the column count per width
is unknown; say so.

### Image loading

**Look in:** the `images` item (the body's `<img>` attributes, counted), `image-types` and
`anatomy/<page>/images.md` (each image response's content type, status and size), `lcp-element`
(what painted largest on the first load, with its address, `loading` and `fetchpriority`);
`inspect timeline <page>` (image requests: start, size, type, priority, trigger);
`timeline.md` "Bytes" (images by party); `document.md` loading table (`preload` links with
`as=image`, `imagesrcset`); `vitals` (largest contentful paint); the `image-cdn` and `srcset`
markers; entity fields for dimensions and placeholder colours.

**Tell the options apart:** the table under "How are images delivered?". Lazy loading shows as
fewer image requests on the first load than cards on the page; preloading as `preload` links and
the earliest image starts; `fetchpriority="high"` as a `High` priority on one image in the trace.

**What it means:** name the bytes per first screen, the format savings, and whether the largest
contentful paint waits on an image that was discoverable in the HTML.

**When the run cannot show it:** the attributes are those of the rendered `<img>` elements after
the first load, so cards that arrive on scroll are not counted, and CSS background images are no
`<img>`. A `srcset` choice per screen width needs a second run (`--mobile`); else mark it inferred.

### Infinite scroll and pagination

**Look in:** `endpoint` items with a `pagination` flag; `inspect why <paged call>` (the trigger:
an observer callback, a scroll handler, a click); `inspect code <script> --find
IntersectionObserver`; a journey: `web-teardown journey "scroll the feed"`, then `step begin
"scroll"`, `web-teardown ab scroll down 3000`, `step end`, twice ([flows.md](../flows.md)).

**Tell the options apart:** the table under "How does the next page arrive?". The journey's
`step-flow` items show the call, the `step` items' `cards` flag the cards before and after
(`li.card 24 → 48`), and a `wall` item a feed that stops at sign-in; the call's parameters show the
cursor's name, never its value.

**What it means:** how early the next page loads (the observer's root margin, when the code
shows it), the page size against the column count, and what a refresh does to the cursor.

**When the run cannot show it:** with no scroll journey, the paged call is seen once or not at
all; the mechanism stays inferred from code.

### List virtualization

**Look in:** the `cards` flag of a scroll journey's `step` items (count at the start and end of each step); a
library in `library` or `technology` items (`react-window`, `react-virtualized`,
`@tanstack/virtual`, `react-virtuoso`, Gestalt); `inspect code <script> --find virtual`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Container virtualization | the card count stays flat while scrolling; cards absolutely positioned; a tall container |
| Windowing of rows | a library above; spacer elements before and after the visible rows |
| None | the card count grows with every page |
| Browser skipping (`content-visibility: auto`) | the rule in a stylesheet; the DOM keeps every card |

**What it means:** the DOM size and memory over a long session, against the extra work per scroll.

**When the run cannot show it:** with no scroll journey, the answer is "not covered"; name the
journey that would cover it.

## Where makers publish

- **Engineering blogs:** Pinterest Engineering (on Medium), Instagram and Meta Engineering,
  Unsplash's blog, Tumblr and X engineering; the design system's site (Pinterest's Gestalt
  documents its `Masonry`).
- **Open source:** the company's GitHub organisation; a layout or image component it publishes.
- **Talks:** web performance case studies (Google's web.dev and Chrome Developers case studies
  feature image-heavy feeds).
- **Search:** `"<company>" engineering masonry`, `"<company>" infinite scroll`, `"<company>"
  image performance`, `site:medium.com "<company>" engineering`. Public names only.
