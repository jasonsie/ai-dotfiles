# Content playbook

Users of a content site read: they arrive on a deep page from a search engine or a link, scan the
headings, copy a code sample, jump through the side navigation, search, and leave. Docs, blogs,
news and marketing sites are this type; the reader is usually signed out. There is no single
GreatFrontEnd write-up for it; the textbook design is the static-rendering pattern in web.dev's
"Rendering on the web" and patterns.dev's "Static rendering", with Algolia's DocSearch as the
usual search.

## Contents

- Signals
- Defining constraints
- Non-functional demands
- Decisions
- Architecture, data model and interface
- Deep dives
- Where makers publish

## Signals

The markers `design/product.md` scores for `content`. Confirm each against its anchors.

| Marker | Weight | What it sees | Confirm by hand |
|---|---|---|---|
| `static-render` | 3 | a `render-context` item naming static output (`ssg`, `getStaticProps`, `prerender`, `static`, `island`) | the marker is on the document, not a framework string in a chunk |
| `server-text` | 2 | on half the pages or more, at least half the rendered text (600 characters or more) is in the server's HTML (`seo` `content`) | the text is the article, not a cookie banner |
| `article-jsonld` | 3 | structured data typed `Article`, `TechArticle`, `BlogPosting`, `NewsArticle`, `HowTo` or `FAQPage` | — |
| `docs-technology` | 2 | a fingerprinted technology in the categories Documentation, Static site generator or Blogs | name it (Docusaurus, VitePress, Hugo, Jekyll, Gatsby, Astro Starlight, MkDocs) |
| `many-kinds` | 2 | ten or more kinds of address (`address-kind`) | the kinds are sections of reading, not one app's states |
| `docs-addresses` | 2 | addresses starting `/docs`, `/guide`, `/learn`, `/tutorial`, `/reference`, `/api`, `/blog`, `/manual` or `/handbook` | — |
| `docs-sidebar` | 3 | an `aside`, a `nav` or a sidebar-named element holding ten or more links | it is the docs navigation |
| `code-blocks` | 2 | three or more `pre` elements on one page | — |
| `search-box` | 1 | the feature "search" (`design/features.md`) | the button opens a search, not a filter |

The draft cannot score these; look for them yourself:

- **A docs generator with no fingerprint:** `<meta name="generator">` in `document.md`'s head,
  class prefixes (`theme-doc-` for Docusaurus, `vp-doc` for VitePress, `md-` for MkDocs Material),
  or a framework that builds the site itself (angular.dev is an Angular app that prerenders).
- **Search shipped but not run:** an Algolia client or DocSearch classes in `scripts.md` without
  a search call in the timeline (no search journey). Mark search `shipped`, not seen running; a
  secondary `search` type needs its calls.
- **A sitemap's size:** `discovery` (sitemap address count) shows how many pages the build makes.

## Defining constraints

Pick at most two, each with the run's numbers.

1. **Every one of many addresses must arrive as readable HTML.** A crawler indexes what the server
   sends; a reader from a search result wants text before scripts. Building on each request costs
   a server per visit; building ahead makes a deploy rebuild every page. *Measure:* sitemap
   addresses (`discovery`), kinds of address and their counts (`address-kind`, `route-tree`),
   server text against rendered per template (`seo` `content`), the document's `cache-policy` and
   edge status.
2. **The content changes with releases, in several versions and languages.** A reader on version
   17 must not land on version 21's API. *Measure:* a versions list (a `choose a version` feature,
   a versions call), version or locale prefixes in `address-kind`, `hreflang-set`, `lang`.
3. **Interactive parts inside static pages.** A playground, a live example or a search dialog needs
   scripts the reading part does not. *Measure:* `deferred` blocks and lazy routes (`scripts.md`),
   `client-only` regions (`inspect diff`), script bytes against document bytes (`timeline.md`).

## Non-functional demands

| Quality | A content site demands | Where the run measures it |
|---|---|---|
| Speed | text painted on the first response; little script before reading | `vitals` (first contentful paint, time to first byte), `timeline.md` "Bytes" |
| Crawlability | full text, titles, canonicals and a sitemap in the server HTML | `seo` `content`, `tag`, `discovery` |
| Accessibility | headings in order, skip links, a keyboard-reachable navigation and search | `structure`, `audit`, `keyboard` |
| Languages | translated pages with `hreflang` alternates | `lang`, `hreflang-set`, i18n `hint` |
| Offline and return visits | assets cached long; pages revalidated | `second-load`, `cache-policy`, `service-worker` |
| Security | few inputs; headers still matter for embedded examples | `security-headers` |
| Freshness | a deploy reaches readers within minutes | the document's `cache-policy`, edge `age` |

## Decisions

Beside the six every report weighs (the rendering block is the build-time question below), a
content site decides these.

### When is a page built?

| Option | The capture shows | Look in |
|---|---|---|
| At build (static generation) | `ng-server-context="ssg"`, Next's `__NEXT_DATA__` with `"gsp":true`, a generator meta tag; edge HIT with a growing `age`; identical documents on both loads | `render-context`, `cache-hint`, `inspect anatomy` |
| At build, refreshed in the background (incremental) | `x-nextjs-cache` HIT or STALE, `s-maxage` with `stale-while-revalidate` on the document | `cache-policy`, `cdn` |
| Per request (server rendering) | `ng-server-context="ssr"`, `private` or `no-store` documents, edge MISS or DYNAMIC on both loads | the same |
| In the browser (client only) | the server HTML holds an empty root; the text arrives after scripts | `seo` `content` ratio, `inspect diff` |

> [!NOTE]
> **Textbook default: static generation at build, served from a CDN, hydrated only where a part
> needs scripts.** State it first, then "In reality, <host> …".

### How does a reader find a page by search?

| Option | The capture shows | Look in |
|---|---|---|
| A hosted search service (Algolia DocSearch) | `DocSearch-` classes, `algolia` in `technology` or `library`, `POST /1/indexes/*/queries` with `x-algolia-application-id` (header named, never its value) | `scripts.md`, a search journey's `step-flow` |
| A static index fetched on demand (Pagefind, Lunr, FlexSearch) | `/pagefind/pagefind.js` and its index fragments, or one large JSON index requested on first search | `inspect timeline` during a search journey |
| Server search pages | a `/search?q=` address with a document per query | `address-kind`, the `results-address` marker |

> [!NOTE]
> **Textbook default: a hosted index, opened in a dialog by a shortcut (Ctrl or Cmd+K), loaded on
> first use.**

### How are code samples highlighted and run?

| Option | The capture shows | Look in |
|---|---|---|
| Highlighted at build | coloured `span`s with inline styles or theme classes (Shiki's `shiki` class) in the server HTML | `inspect anatomy` regions, `seo` `content` |
| Highlighted in the browser | `language-*` classes with Prism, or `hljs` with highlight.js; colour only after scripts | `library` items, `inspect diff` |
| A live editor or sandbox | a StackBlitz WebContainer, CodeSandbox Sandpack (`sp-` classes, an iframe) or a playground route loaded on demand | `scripts.md` "Routes loaded on demand", `third-party` |

### How are versions and languages served?

| Option | The capture shows | Look in |
|---|---|---|
| A host per version or language | `v17.<host>`, `zh-hans.<host>` in links, `hreflang` alternates on other hosts | `hreflang-set`, `address-kind` per host |
| A path prefix | `/v17/`, `/ja/` kinds of address | `address-kind`, `locale-route` |
| A list fetched by the page | a versions or locales JSON call, a select control | `endpoint` (`[{version, url}]` shapes), `features.md` |

## Architecture, data model and interface

Expect these parts. The build is not observable: draw it dashed and mark it inferred unless a
maker's source documents it.

```mermaid
flowchart LR
  subgraph build["Build (not observable)"]
    src["Markdown and code"]
    gen["Site generator"]
  end
  subgraph edge["Edge"]
    cdn["CDN: one file per page"]
  end
  subgraph client["Client"]
    shell["App shell and header"]
    nav["Docs navigation"]
    body["Article"]
    code["Code sample"]
    srch["Search dialog"]
    ver["Version picker"]
  end
  idx["Search service"]
  src -.-> gen
  gen -.-> cdn
  cdn --> shell
  shell --> nav
  shell --> body
  body --> code
  shell -.-> srch
  srch --> idx
  shell --> ver
```

| Entity | Source | Fields to look for | Held in |
|---|---|---|---|
| Page | build | route, title, headings, last modified, canonical | the HTML; a route data file on client navigation |
| Navigation tree | build | section, label, route, children | inline in the HTML or a JSON file |
| Version | server | version, url | a versions call |
| Search hit | search service | title, url, hierarchy, snippet | memory; recent searches in `storage` |
| Locale | build | language, url | `hreflang` links |

With no API, the data model is the content itself: say so in one line and model the documents
from the routes and the files they fetch ([report.md](../report.md), "6. Data model"). The
interface is short: the versions or navigation calls, per-route data files fetched on client
navigation (Next's `/_next/data/…json`, Gatsby's `page-data.json`), the search service's query
call, and analytics beacons.

## Deep dives

Ranked for a content site. The focus goes first ([README.md](README.md)).

| Rank | Dive | Recipe | Why it ranks |
|---|---|---|---|
| 1 | Rendering | [rendering.md](../rendering.md) | the defining constraint: text in the first response |
| 2 | Docs navigation | [below](#docs-navigation) | how a reader moves through hundreds of pages |
| 3 | Site search | [below](#site-search) | the other way in, and often a third party |
| 4 | Routing | [routing.md](../routing.md) | full loads or client navigation after hydration |
| 5 | Code samples | [below](#code-samples) | the reader's main action on a docs page |
| 6 | Versions and languages | [below](#versions-and-languages) | many copies of one page |
| 7 | Caching | [caching.md](../caching.md) | how a deploy reaches readers |
| 8 | SEO | [seo.md](../seo.md) | titles, canonicals, sitemap, structured data |
| 9 | Accessibility | [accessibility.md](../accessibility.md) | headings, skip links, keyboard navigation |

### Docs navigation

**Look in:** the `docs-sidebar` anchors; `inspect anatomy <page>` (the navigation region, server
text against rendered); `inspect diff` (a navigation built only by scripts); `route-tree` and
`anatomy/routes.md` (the address space it mirrors); `inspect code <script> --find` a section
label (where the tree is defined: in the bundle, a JSON file or the HTML).

**Tell the options apart:**

| Option | The markers |
|---|---|
| The whole tree in every page's HTML | the sidebar's links in the server HTML on every template |
| Built from a JSON file | a navigation call in the timeline; links absent from the server HTML |
| Defined in the bundle | section labels found in a script by `inspect code` |
| Per-section trees | the sidebar differs by template; few links shared |

**What it means:** a tree in the HTML is crawlable and costs bytes on every page; one in the
bundle ships the whole site map to every reader.

**When the run cannot show it:** whether the tree is generated from the file layout is a build
fact; it stays inferred unless a source documents it.

### Site search

**Look in:** `features.md` (search, the shortcut), `scripts.md` (the search client, the dialog
component), `library` and `technology` items, `storage` (recent searches); a journey: `journey
"search"`, `step begin "open search"`, `web-teardown ab press Meta+k`, `step end`, then a step that
types a query (`web-teardown ab fill <ref> "<word>"`).

**Tell the options apart:** the table under "How does a reader find a page by search?". The
journey's calls show whether the client loads on first use, whether each keystroke sends a call,
and the index name in the path.

**What it means:** a hosted index adds a third party and a key in the page (a search-only key, by
design); a static index costs one download and works offline.

**When the run cannot show it:** with no search journey, describe the shipped client only and add
"no search journey" to the open points.

### Code samples

**Look in:** the `code-blocks` anchors; `inspect code <page> --find "<pre"` (a code block in the
server HTML: its classes, coloured `span`s or plain text); `library` items (Shiki, Prism, highlight.js); `features.md` "copy to the clipboard";
`scripts.md` "Routes loaded on demand" (a playground); `third-party` (StackBlitz, CodeSandbox).

**Tell the options apart:** the table under "How are code samples highlighted and run?". A
highlighter found in a late chunk (`inspect why <chunk>`) means highlighting in the browser, or a
second highlighter for an editor; check which region uses it.

**What it means:** build-time colour costs HTML bytes; browser-time colour costs a script and a
flash of plain text; a sandbox costs a large download on demand.

**When the run cannot show it:** a playground the run never opened stays "shipped".

### Versions and languages

**Look in:** a `choose a version` or `change the language` feature; the versions call's shape
(`endpoint`); `hreflang-set`, `lang`, `locale-route`; `address-kind` prefixes; [internationalization.md](../internationalization.md)
for the language half.

**Tell the options apart:** the table under "How are versions and languages served?".

**What it means:** a host per version keeps old docs frozen and crawlable apart; a path prefix
shares one deploy; a fetched list lets every version link to the others without a rebuild.

**When the run cannot show it:** other versions' hosts were not captured; say which links point
there.

## Where makers publish

- **Engineering and team blogs:** the framework's or company's blog (the Angular blog on
  blog.angular.dev, the React blog on react.dev, Vercel and Netlify engineering posts for their
  customers' docs), and changelogs that announce a docs rewrite.
- **Open source:** many docs sites are public repositories (a "Edit this page" link names it; the
  footer or a source map path too). A repository shows intent at a commit; tie it to the capture
  through a shared marker.
- **Showcases:** the generator's showcase (Docusaurus, Astro, VitePress) and Algolia DocSearch's
  list of sites.
- **Search:** `"<site name>" docs rewrite`, `"<site name>" prerendering`, `"<framework>" docs
  site architecture`, `github "<site name>" docs`. Public names only.
