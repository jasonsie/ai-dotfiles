# SEO

What a search engine or link preview can read from each page, and what the site tells crawlers
in its public discovery files. Each page's tags are read twice: from the HTML the server sent
(the view of a crawler that runs no JavaScript) and from the rendered page. Evidence holds tag
text, never a body: addresses are redacted, structured data shows its types only.

## The evidence

- `tag` (per page): `title`, `description`, `canonical`, `robots` (the robots meta tag; shown
  only when present), `h1`, `open-graph` (the properties present, and the image address),
  `twitter-card` (the card type), `structured-data` (JSON-LD types, nested ones included, and
  how many blocks), and `hreflang` (language codes only; the internationalization answer owns the
  analysis, here it is a signal to search engines). An item with `present` false says the tag
  is missing from both views.
- `js_off` flag on each tag: how the server's HTML compares with the rendered page.
  `same`: both hold it alike. `different`: both hold it but not alike (`js_off_value` shows the
  server's, or `only_rendered` and `only_js_off` list the members that one view lacks). `missing`:
  only the rendered page holds it, so a crawler without JavaScript never sees it. `only`: the
  server sent it and scripts removed it.
- `header`: `x-robots-tag`, when the main document sends it.
- `content`: the characters of text the server's HTML holds against the rendered page's
  (`server_chars`, `rendered_chars`, `ratio`); the same measure as rendering's `text` item.
- `discovery` (once per run, no page): `robots.txt` (user-agent groups, Disallow and Allow
  counts, agents blocked from the whole site, `crawl_delay`, Sitemap lines, example Disallow
  paths) and each sitemap read (`sitemap.xml`, the Sitemap lines of robots.txt, and the
  first-party sitemaps an index names, five files at most): format, address count, `lastmod`
  count, kinds of address and one example of each. A file the site did not serve is an absence
  with its status.
- `hint` `indexability` (per page): computed from robots.txt for every crawler, the robots meta
  tag and X-Robots-Tag. Confirm or overrule it; it reads the rules for `*` only, so it does not
  say what a named crawler is told.

The discovery files are public: a normal run fetches each once from the page and keeps the
raw files in the private folder, `capture/discovery/`. No extra-checks answer is needed.

## Reading it

- **Without JavaScript.** Read `content` first. A ratio near 0 with `js_off: missing` on the
  title, description, canonical and structured data means a crawler that does not run scripts
  sees an empty page; one that does (Google does, after a delay) sees what the rendered view
  shows. A high ratio with matching tags means the site is built to be read as served.
- **Tags that only scripts add** are the usual gap: social cards (link previews never run
  scripts), canonical links, JSON-LD. List them, with the view that holds each.
- **Titles and descriptions:** a title much longer than about 60 characters, or a description
  longer than about 160, is cut in results; an absent description is left to the engine.
  Duplicate titles across pages show in the evidence of several pages.
- **canonical:** compare it with the page's own address in the evidence summary. Pointing at
  another page means this one asks not to be indexed as itself.
- **robots meta and X-Robots-Tag:** `noindex` keeps a page out of results; `nofollow` stops link
  following; `noarchive`, `nosnippet` limit what is shown. A page robots.txt blocks is never
  fetched, so a `noindex` in it is never read: the hint says so.
- **robots.txt:** rules for named crawlers (`GPTBot`, `CCBot`, `Google-Extended`) show the site's
  stance on AI crawling; a `Disallow: /` on `*` blocks everything. `Crawl-delay` is ignored by
  Google. Robots.txt is advice to crawlers, not access control; paths it lists are public.
- **sitemap:** its size against the site, its kinds of address, and whether `lastmod` is given
  say how deliberately the site feeds crawlers. A sitemap index is followed; more than five files
  are not, and the first five may not cover the site.
- A diagram rarely helps; a table of tag by view (server, rendered) often does.

## Open points

Say what the run could not see: only the pages captured were read, so a template the run never
opened may differ; a crawler's own rendering, ranking and the content of Search Console are not
observable; sitemaps beyond the fifth file and sitemaps on another origin are not read.

## The verdict

One line, for example "server-rendered with full tags in the served HTML, a sitemap of 4,000
addresses, AI crawlers disallowed", or "client-rendered: the served HTML holds no title,
description or structured data; a crawler that runs no scripts sees an empty page".
