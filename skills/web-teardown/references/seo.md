# SEO

What a search engine or link preview can read from each page template, and what the site tells
crawlers in its public discovery files. Each page's tags are read twice: from the HTML the server
sent (the view of a crawler that runs no JavaScript) and from the rendered page. Evidence holds
tag text, never a body: addresses are redacted, structured data shows its types and prices only. It is the
recipe for this deep dive and its verdict line ([report.md](report.md)).

## Contents

- The evidence
- Walkthrough
- Graphs
- Why this and not the alternatives
- What it means
- Depth checklist
- Open points
- The verdict

## The evidence

- `tag` (per page template): `title`, `description`, `canonical`, `robots` (the robots meta tag;
  shown only when present), `h1`, `open-graph` (the properties present, and the image address),
  `twitter-card` (the card type), `structured-data` (JSON-LD types, nested ones included, and how
  many blocks), and `hreflang` (language codes only; the internationalization answer owns the
  analysis). An item with `present` false says the tag is missing from both views. A merged item
  carries `pages` and `differs`: a tag that does **not** differ across a template's pages (the same
  description on 14 pages) is a finding.
- `price`: the prices structured data states, one item for `JSON-LD` (an offer's `price`,
  `lowPrice`, `highPrice` with its `priceCurrency`) and one for `microdata` (`itemprop`): `count`,
  `currencies` (each microdata price takes its own item's), `in server HTML` (a crawler that runs no
  scripts reads them) and up to eight `prices`: each as a number, with `written "…"` where the page
  wrote it another way (separators, a currency sign). A single separator before three digits (`1,299`)
  could be either: the text is kept as written and counted in `ambiguous`. Indian grouping
  (`1,23,456.00`) reads as one number. A currency sign alone names no currency for a price with
  none stated, but it can contradict one: `€ £ ₹ ₩` and a three-letter code name one currency, so a
  price stated in another keeps the stated currency (`priceCurrency`), reads `; the text names EUR`
  in its row and counts in `contradicted`; `$` and `¥` name several and never contradict. A
  signed-in run keeps no values.
- `js_off` flag on each tag: `same` (both views alike), `different` (`js_off_value` shows the
  server's, or `only_rendered` and `only_js_off` list the members one view lacks), `missing`
  (only the rendered page holds it), `only` (the server sent it and scripts removed it).
- `header`: `x-robots-tag`, when the main document sends it.
- On a page that scripts moved to another view (`compared` false), `tag` and `content` hold only
  what the server sent at the address asked for, with no `js_off`.
- `content`: characters of text in the server's HTML against the rendered page (`server_chars`,
  `rendered_chars`, `ratio`).
- `discovery` (once per run): `robots.txt` (user-agent groups, Disallow and Allow counts, agents
  blocked from the whole site, `crawl_delay`, Sitemap lines, example Disallow paths) and each
  sitemap read (format, address count, `lastmod` count, kinds of address, one example of each;
  five files at most), each with the answer's `status`, `type` and `bytes`. A web page where a file
  was asked for reads `not a robots file` or `not a sitemap`. A file the site did not serve is an
  absence with its status.
- `hint` `indexability` (per page): from robots.txt, the robots meta tag and X-Robots-Tag.
  robots.txt is read for `*`, Googlebot and Bingbot, each engine by its own group when the file
  has one. `robots_txt` is `allowed`, `blocked` (all three), `blocked for some` (the value names
  who is refused) or `unknown`; `crawlers` gives each answer when an engine has its own group.
  Confirm or overrule it; other named crawlers are not judged.
- Artifacts: `anatomy/<page>/document.md` (the head in order, with `<title>`, `canonical`, `base`
  and their lines) and `diff.md` (the regions a crawler without scripts never sees). The raw
  discovery files and their content types are in the private `capture/discovery/` (`index.json`).

## Walkthrough

Walk it as a crawler does: discovery first, then each template's served file, then what scripts
change. Every fact gets its anchor ([report.md](report.md), "Anchors").

1. **Discovery files.** The `discovery` items. For robots.txt: the groups per user agent, what
   `*` may not crawl, named AI crawlers (`GPTBot`, `CCBot`, `Google-Extended`, `ClaudeBot`) and
   the Sitemap lines. **Check that the file is a robots file:** `not a robots file: the answer is
   HTML` means the host answered with a web page, usually its app shell (a single-page fallback
   rewrite serves `index.html` for every unknown path); cite its `type` and `bytes`. It gives
   crawlers no rules and no sitemap pointer. For each sitemap: format (`urlset` or index), address count,
   `lastmod` coverage, and the kinds of address it lists against the templates the run captured
   (`run.templates`). Kinds the sitemap lists and the run never opened are open points; kinds the
   run found that the sitemap omits are pages only links can reveal.
2. **The served file, per template.** `inspect anatomy <page>`, the head in order, and the `tag`
   items. Write a row per template: title (length), description (length, and whether it repeats
   across templates), canonical against the page's own address, robots meta and X-Robots-Tag,
   `h1` count, Open Graph and Twitter properties with the image, JSON-LD types. Anchor each on
   its head line (`/:57` canonical). A canonical pointing elsewhere asks the engine to index the
   other page; a `<base href>` plus relative canonical resolves against the base.
3. **What only scripts add.** `content` ratio and `inspect diff <page>`. Name each region that
   is client-only or grows, and whether it carries indexable text (an article body, a price, a
   list of links) or chrome (a cookie popup, a demo). Then each tag with `js_off` not `same`.
   Link previews (Slack, X, iMessage) never run scripts: a social tag added by a script is never
   seen by them. Google renders scripts in a second wave, later; other engines and AI crawlers
   mostly do not.
4. **Links a crawler can follow.** `document.md`, the regions: navigation rendered as `<a href>`
   in the server HTML is crawlable; links that exist only after scripts, or navigation done by
   click handlers with no `href`, are not. `scripts.md` "Routes loaded on demand" shows the
   client router; say that crawlers follow the server's links, not the router.
5. **Structured data.** JSON-LD types per template, or their absence. Name the type a template
   would merit (`Article`, `Product`, `BreadcrumbList`, `TechArticle`, `FAQPage`) only as an
   opportunity, not a fault.
6. **Duplicates and conflicts.** Titles or descriptions shared across templates (merged items
   with no `differs`), canonicals that disagree with sitemap addresses (trailing slash, host),
   `noindex` on a page the sitemap lists, a robots.txt block on a page that carries `noindex`
   (the block means the `noindex` is never read).

## Graphs

- **What a crawler receives** (`flowchart LR`, you draw it): robots.txt and sitemap feeding the
  crawl queue; the served HTML per template with the tags it holds; a dashed branch for what
  only scripts add. The deep dive's required graph.

  ```mermaid
  flowchart LR
      robots["robots.txt<br/>200, text/html: app shell"] -->|"no rules, no Sitemap line"| crawler["Crawler"]
      sitemap["sitemap.xml<br/>1636 addresses, all lastmod"] -->|"queue"| crawler
      crawler -->|"GET a template"| html["Served HTML<br/>title, canonical, OG, h1"]
      html -->|"68 to 99% of the text"| index["Indexed page"]
      js["Scripts"] -.->|"demo regions, cookie popup"| index
  ```

- **A table of tag by view** (server, rendered) per template: not a graph, but the clearest
  form for the tags.
- **The route tree** (`mindmap`, from routing) with each kind's sitemap count, when coverage is
  the point.

## Why this and not the alternatives

One row per model of how the site feeds crawlers. Fill the last column with this site's items.

| Model | Proves it | Rules it out |
|---|---|---|
| Served HTML is complete | `content` ratio near 1; every tag `js_off: same` | tags `missing` from the served view; ratio near 0 |
| Relies on Google's rendering | ratio near 0, tags `missing` in the served view, an empty root | a high ratio with matching tags |
| Dynamic rendering for bots | served HTML differs by user agent (needs a second run as a crawler) | one served file for every agent |
| Deliberate discovery | a real robots.txt with Sitemap lines; a sitemap with `lastmod` covering the templates | robots.txt missing or an app shell; no sitemap |
| Rich results | JSON-LD of a type per template | `structured-data` absent everywhere |
| Kept out of the index | `noindex` in meta or `X-Robots-Tag`; `Disallow: /` on `*` or an engine's own group | `indexability: indexable` |

## What it means

- **For crawlers without scripts and link previews:** what they get per template, as a share of
  the text and a list of tags.
- **For Google:** what waits for the rendering wave, and any tag that changes between views.
- **Discovery:** whether every template is reachable from the sitemap or server links; what an
  app-shell robots.txt costs (no crawl rules, no sitemap pointer; engines fall back to
  `/sitemap.xml` by convention).
- **Snippets:** a description repeated on every page lets the engine write its own snippet.
- **What to copy or avoid,** for example "copy: prerendered HTML with the canonical and social
  tags in the head; avoid: one generic description for every page".

## Depth checklist

- [ ] robots.txt read and checked to be a robots file (type, size), with its groups and sitemaps.
- [ ] Each sitemap: count, `lastmod`, kinds against the run's templates.
- [ ] A row per template: title, description, canonical, robots, `h1`, social tags, JSON-LD.
- [ ] What only scripts add, per template, with the regions from `inspect diff`.
- [ ] Crawlable links: server-rendered `<a href>` or client-only navigation.
- [ ] Duplicates and conflicts named, or how their absence was checked.
- [ ] The crawler flowchart; a why-not table with this site's items in every row.

On angular.dev, for instance: every template's tags are `js_off: same` and the served text runs
from 68% (home, E437) to 99% (`/api`, E461) of the rendered text; the same 55-character
description on every template (E431, E471 on 14 pages); canonicals match each page; no JSON-LD
anywhere (E436); one `og:image` for every page (E434); `sitemap.xml` lists 1,636 addresses, all
with `lastmod` (E487); robots.txt is not a robots file (E486): 200, `text/html`, 102 KB, the app
shell.

## Open points

Only the pages captured were read, so a template the run never opened may differ; a crawler's own
rendering, ranking and Search Console are not observable; sitemaps past the fifth file or on
another origin are not read; a site that serves crawlers differently needs a run as that crawler.

## The verdict

One line, for example "prerendered: full tags and 68–99% of the text in the served HTML, a
sitemap of 1,636 addresses; robots.txt is the app shell; one description for every page; no
structured data", or "client-rendered: the served HTML holds no title, description or structured
data; a crawler that runs no scripts sees an empty page".
