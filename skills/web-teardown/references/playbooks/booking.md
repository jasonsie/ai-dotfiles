# Booking playbook

Users of a booking site pick a place and dates, compare the answers in a list and often on a map,
open one, check its calendar and price, and reserve. What is free and what it costs depends on the
dates and the number of guests. The textbook design is GreatFrontEnd's "Travel Booking (Airbnb)"
(search by place and date, a result list beside a map, a listing page, a reservation flow).

## Contents

- Signals
- Defining constraints
- Non-functional demands
- Decisions
- Architecture, data model and interface
- Deep dives
- Where makers publish

## Signals

The markers `design/product.md` scores for `booking`. Confirm each against its anchors before
part 1 leans on it.

| Marker | Weight | What it sees | Confirm by hand |
|---|---|---|---|
| `maps` | 3 | a stack item named like Mapbox, Leaflet, Google Maps, MapLibre or OpenLayers, a technology in the "Maps" category, or an element whose class or tag is a map container (`mapboxgl-map`, `maplibregl-map`, `leaflet-container`, `gm-style`, `ol-viewport`) | the map is for finding things to book, not one "where we are" map on a contact page |
| `date-picker` | 3 | an `input` of type `date` or `datetime-local`; an element whose class says `datepicker`, `date-picker` or `calendar`; or a `placeholder`, `aria-label`, `name` or class holding "check-in" (not "checking") or "check-out date" | a calendar icon, an events archive or a date-of-birth field is no booking calendar |
| `place-date-parameters` | 3 | a kind of address, or any first-load request of any host, with a query parameter such as `checkin`, `arrive`, `depart`, `guests`, `adults`, `rooms`, `lat`, `lng`, `location` or `destination` | the request is the site's own; analytics, weather and ad calls carry `location` or `lat` too |
| `booking-jsonld` | 3 | JSON-LD types `LodgingBusiness`, `Hotel`, `Event`, `FlightReservation`, `Place`, `Restaurant` or `Accommodation`, nested ones too | `Place` or `Event` on a company or news page is no offer to book |
| `booking-controls` | 2 | the feature "book or reserve" (a button starting "Book" or saying "Reserve") or "check availability" (a button saying "availability") | "Book a demo" is a sales form, not inventory |

The draft cannot score these; look for them yourself:

- **Other date parameter names** (`checkInDate`, `startDate`, dates in the path): read
  `address-kind` items and `endpoint` query names.
- **Dates chosen from buttons** ("Add dates") that open a grid; a "Check out" date button may
  also score `commerce`'s `add-to-cart`.
- **Libraries in shipped code:** `library` items from source maps (`react-day-picker`,
  `react-dates`, `flatpickr`, `supercluster`).
- **A site in another language:** the button phrases are English only.

## Defining constraints

Pick at most two, each with the run's numbers ([report.md](../report.md), "3. Defining
constraints").

1. **Every answer depends on the dates and the party.** Each pairing of place, dates and guests has
   its own availability and price, so results cannot be built ahead or cached for long, while the
   inventory behind them changes as others book. *Measure:* query parameter names on the results
   address and calls, `cache-policy` and `endpoint` `cache-control` flags on them, calls per step
   of a search journey.
2. **The list and the map are one result set.** Panning the map changes the query, hovering a
   card marks a pin, and hundreds of matches must not become hundreds of DOM markers. *Measure:*
   cards per results page (`design/components.md`), map tile requests and bytes (`timeline.md`
   "Bytes"), "Long tasks", calls caused by a pan or zoom step.
3. **Listing pages must be found, though their price is conditional.** The place's name, photos
   and description should reach crawlers in the HTML; the price for dates nobody chose cannot.
   *Measure:* `seo` `content` per listing and results template, `structured-data`, `discovery`.

## Non-functional demands

| Quality | A booking site demands | Where the run measures it |
|---|---|---|
| Speed | results and photos fast; the map not blocking them | `vitals`, `timeline.md` "Bytes" and "Long tasks", `inspect timeline` (map scripts' start) |
| Crawlability | listing and destination pages crawlable; date-filtered results usually not indexed | `seo` `content`, `tag` (`canonical`, `robots`), `discovery` |
| Accessibility | a calendar and guest picker usable by keyboard; every map result also in the list | `audit`, `keyboard`, `inspect a11y` |
| Languages | currency, date order, first weekday, time zone of the place | `lang`, `hreflang-set`, i18n `hint` |
| Offline and return visits | a shared or reloaded address brings back the same search | `address-kind` query names, a reload step, `storage` (recent searches) |
| Security | map keys restricted to the site (not visible to the run); session before reserving | authentication `session`, `csrf`; `header` `content-security-policy` |
| Freshness | price and dates correct at the reserve step | `cache-policy`, `endpoint` flags (`in-steps` for a step's quote call), `price` items, `iframe` items for a payment frame |

## Decisions

Beside the six every report weighs (rendering, single-page or multi-page, data fetching, state,
styling, hosting), a booking site decides these.

### Where is the search held?

| Option | The capture shows | Look in |
|---|---|---|
| In the address | place, date and guest parameters on the results address; a reload keeps them | `address-kind`, `step` navigation |
| In client state or storage | the address unchanged by a search; a storage key added | `step-flow`, `storage added` |
| On the server (a search session) | a search `POST` answering an id that later addresses and calls carry | `endpoint` request shapes, `step` requests |

> [!NOTE]
> **Textbook default: in the address.** The search can be shared, reloaded, bookmarked and
> rendered by the server.

### Which map, and drawn how?

| Option | The capture shows | Look in |
|---|---|---|
| Vector tiles drawn in WebGL (Mapbox GL, MapLibre) | a `canvas` in a `mapboxgl-map` or `maplibregl-map` container; a style document, then `.pbf` or `.mvt` tiles | `technology`, `inspect timeline` |
| Raster tiles as images (Leaflet, OpenLayers) | `leaflet-container`, `leaflet-tile` images at `/{z}/{x}/{y}.png` | `inspect timeline` (image rows) |
| Google Maps | `maps.googleapis.com/maps/api/js`, a `gm-style` element | `third-party` |
| A static map image | one image request carrying a centre, zoom and size; no map script | `inspect timeline` |
| Loaded only on demand | no map script on first load; one appears in a "show map" step | `step` requests, `chunks` |

> [!NOTE]
> **Textbook default: an interactive vector or raster map from a provider, loaded after the
> list.** Drawing maps is bought, not built.

### When do prices and availability arrive?

| Option | The capture shows | Look in |
|---|---|---|
| In the server's results | server HTML or `hydration` payload holds them; no later call | `inspect diff`, `hydration` |
| One search call with both | a results call after load, or on each filter change | `endpoint`, `step` requests |
| Results first, rates after | a list shown, then price calls per item or per batch; some from suppliers, polled | `endpoint` counts, `polling` |
| Per listing, when dates are picked | calls only after the calendar is used | a calendar journey's `step` |

> [!NOTE]
> **Textbook default: one search call returning items with their price for the dates, and a
> separate availability call for a listing's calendar.**

## Architecture, data model and interface

Expect these parts ([report.md](../report.md), parts 5 to 7). A part the run lacks is a finding:
say what was looked for.

The textbook booking site, server to client; dashed parts are often folded into others:

```mermaid
flowchart LR
  subgraph server["Server and edge"]
    search["Search API"]
    avail["Availability and price API"]
    book["Reservation API"]
    tiles["Map tile host"]
  end
  subgraph client["Client"]
    form["Search form and calendar"]
    state["Search state in the address"]
    list["Result list"]
    map["Map and markers"]
    page["Listing page"]
  end
  form --> state
  state --> search
  search --> list
  search --> map
  tiles --> map
  list --> page
  avail --> page
  page -.-> book
  map -.-> state
```

| Entity | Source | Fields to look for | Held in |
|---|---|---|---|
| Search | client | place id or bounds, start and end date, guests, filters, sort | address, store |
| Listing (hotel, flight, event) | server | id, title, coordinates, photos, rating, amenities | HTML, hydration payload, client cache |
| Calendar day | server | date, available, minimum stay, price | an availability call, memory |
| Quote | server | nightly or base price, fees, taxes, total, currency, expiry | a price call or the results |
| Reservation | server | dates, guests, quote, status | server; the run stops before it |

The interface: place autocomplete, search (by place or map bounds, dates, guests, paged), listing
detail, availability by listing and month, quote, and the reservation writes the run does not send.
Map tiles and style files are third-party reads. A live channel is rare; flight and rate searches
may poll until suppliers answer.

## Deep dives

Ranked for a booking site. The focus goes first ([README.md](README.md)); a dive with no evidence
drops.

| Rank | Dive | Recipe | Why it ranks |
|---|---|---|---|
| 1 | Search by place and date | [below](#search-by-place-and-date) | the query that every answer depends on |
| 2 | Map tiles and marker clustering | [below](#map-tiles-and-marker-clustering) | the heaviest part, tied to the list |
| 3 | Availability calendar | [below](#availability-calendar) | what can be booked at all |
| 4 | Price freshness | [below](#price-freshness) | a wrong price breaks the sale |
| 5 | Rendering | [rendering.md](../rendering.md) | whether results and listings arrive in the HTML |
| 6 | Data flow | [data-flow.md](../data-flow.md) | one result set feeding list and map |
| 7 | SEO | [seo.md](../seo.md) | listing and destination pages as entry points |
| 8 | Accessibility | [accessibility.md](../accessibility.md) | calendar, pickers and map alternatives |
| 9 | Internationalization | [internationalization.md](../internationalization.md) | currencies, dates and markets |

### Search by place and date

**Autocomplete** suggests places while the user types; a pick usually becomes a place id or
coordinates.

**Look in:** `address-kind` items; `endpoint` items (query names, `request` shape, `pagination`);
`graphql-operation` variables; `design/features.md` ("search", "filter the results"); `inspect
code <script> --find checkin`, `--find AbortController`, `--find sessionToken`; and a journey,
`web-teardown journey "search a stay"`, with one `step begin "<label>"` … `step end` each for
typing a place, picking it, picking dates, setting guests, searching and going back.

**Tell the options apart:** the table under "Where is the search held?", and for the place box:

| Option | The markers |
|---|---|
| A map vendor's autocomplete | Google Places or Mapbox search calls while typing; a session token parameter |
| The site's own suggest call | a first-party `suggest` or `autocomplete` endpoint |
| A shipped list | suggestions with no request (`served by` the page) |
| No suggestions | free text sent as the destination |

**What it means:** what a shared link restores, calls per keystroke, how stale answers are
dropped, and whether dates travel as calendar days or timestamps (a time zone risk; the evidence
shows no values, so confirm in code).

**When the run cannot show it:** without a journey only parameter names from links and code show;
mark the flow inferred.

### Map tiles and marker clustering

A **tile** is one square of the map at zoom `z`, column `x`, row `y`. **Clustering** replaces
nearby pins with one pin carrying a count.

**Look in:** `technology`, `library` and `third-party` items; `inspect timeline <page>` (style
file, tiles, map scripts); `inspect diff <page>`; `design/components.md`; `inspect code <script>
--find supercluster`, `--find clusterRadius`, `--find markerClusterGroup`, `--find
MarkerClusterer`, `--find AdvancedMarkerElement`; journey steps that zoom and pan the map.

**Tell the options apart:** the table under "Which map, and drawn how?", then the pins:

| Option | The markers |
|---|---|
| DOM markers | one element per pin (`mapboxgl-marker`, `leaflet-marker-icon`, HTML price bubbles) |
| Drawn on the canvas | a symbol or circle layer (`addLayer`); few elements for many results |
| Clustered in the browser | `clusterRadius` on a GeoJSON source, or supercluster's `getClusters` |
| Clustered by a plugin | `markerClusterGroup` (`marker-cluster` classes); `MarkerClusterer` |
| Clustered on the server | a call with bounds and zoom whose shape holds counts per cell |
| None, capped results | pins equal the cards on the page |

Tile addresses often name the source: `api.mapbox.com` with an access-token parameter (name
only), `tile.openstreetmap.org/{z}/{x}/{y}.png`, a `.pmtiles` file read by byte ranges.

**What it means:** map bytes and main-thread cost, how many pins stay clickable, and what a pan
does: a new search with bounds, a "search this area" button, or tiles only.

**When the run cannot show it:** pins on a canvas are not elements. Tiles fetched by a web worker
may be missing from the recording, and an automated browser may not draw WebGL: check the page's
`problems`. Clustering found only in code "ships" until a zoom step shows it.

### Availability calendar

**Look in:** `design/features.md` (date fields, dialogs); `design/components.md`; `inspect diff
<page>` (calendar in server HTML or built on open); `endpoint` items naming `calendar`,
`availability` or `month`; `library` items; `audit` and `keyboard`; a journey on a listing with
steps to open the calendar, move a month, pick check-in and pick check-out.

**Tell the options apart:** the markup first, then the data:

| Option | The markers |
|---|---|
| Native date input | `input type="date"`; no calendar code |
| A date-picker library | `rdp-` classes (React DayPicker), `flatpickr-day`, `CalendarDay` (react-dates), `MuiPickersDay` (MUI) |
| Own grid | `role="grid"` of day buttons with `aria-disabled` or a label per day |

| Option | The markers |
|---|---|
| All months at once | one availability call or payload; none on "next month" |
| A call per month or window | a call with month or range parameters as months move, or prefetched |
| Checked on submit only | every day enabled; the search or quote call answers |

**What it means:** bytes per open against delay per month, whether blocked days and minimum stays
are known before a pick, and whether a screen reader user hears why a day is disabled.

**When the run cannot show it:** with no calendar journey, a call shows only if the load makes it.
No evidence item holds day cells; read them live with `web-teardown ab snapshot` and mark that as
outside the evidence.

### Price freshness

The run **never reserves**. A step that starts a reservation or enters personal or payment details
is the owner's (`step begin "<label>" --by owner`, on a headed run) and stops before paying; one
that would hold inventory or message a host needs the owner's say.

**Look in:** `endpoint` items for search, price, rate, quote and availability calls, with
`cache-control`, `edge` and `calls` flags; `cache-policy` `document` on listing and results
templates; `cdn` and `polling` items; `hydration` payloads with price fields; journey steps that
change dates or guests.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Priced per request | `no-store` or `private`; edge `DYNAMIC` or `MISS` |
| Cached briefly | a short `max-age` or `s-maxage`; `HIT` with `age` |
| A "from" price in a cached page | a cached document; a quote call once dates are set |
| Polled while suppliers answer | the same call repeated (`polling`, a step's `repeated`) |
| Quote held for a time | a quote id and an expiry field in the response shape |
| Re-checked at reserve | a quote call in the step that opens the reservation form |

**What it means:** how old a shown price can be, whether list, listing and reserve step can
disagree, and whether the total with fees and taxes shows early.

**When the run cannot show it:** two loads rarely show a price change, a client cache's lifetime
shows only in code (`--find staleTime`), and the check made at reservation lies past the stop
point: an open point.

## Where makers publish

- **Engineering blogs:** The Airbnb Tech Blog (on Medium), Booking.com Engineering, Expedia Group
  Technology, Skyscanner Engineering, Tripadvisor's tech blog.
- **Open source:** the company's GitHub organisation; a date picker or map component it publishes
  (Airbnb's react-dates).
- **Map and library makers:** Mapbox and MapLibre docs (GeoJSON clustering), the supercluster
  repository and Mapbox's post on it, Google Maps Platform on markers and Places sessions.
- **Standards:** the WAI-ARIA date picker pattern; schema.org `LodgingBusiness` and `Event`.
- **Search:** `"<company>" engineering search`, `"<company>" map clustering`, `"<company>"
  availability calendar`, `"<company>" pricing cache`. Public names only.
