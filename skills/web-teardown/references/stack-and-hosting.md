# Stack and hosting

What the site is built with and where it runs: frameworks, servers, platforms, the CDN in front, and
the other companies' services each page calls. It is the recipe for this deep dive and its verdict
line ([report.md](report.md)).

## Contents

- The evidence
- The layer map
- Walkthrough
- Platforms and their headers
- Build tools and their asset paths
- Graphs
- Why this and not the alternatives
- What it means
- Depth checklist
- The verdict

## The evidence

- `framework`: Angular's, Next.js's or React's own version, and the marker that gives it.
- `technology`: a match from webappanalyzer's fingerprints, with its version when a rule captures
  one, its categories, a confidence (100 unless the rule says less) and the signals that matched:
  `header`, `cookie` (by name; the value never leaves the private folder), `meta`, `script`
  (a script address), `html`, `url`, `request host`, `global` (a JavaScript global the page set),
  or `implied by` another technology. `weak` (confidence 25): its only matches are script addresses
  that fit its rule through the site's own host name, as `angular.dev` fits AngularJS's; leave it out
  of the verdict unless something else shows it. `allowed-only`: only the `Content-Security-Policy`
  header names it, so the page may call it and the run did not see it used.
- Libraries inside chunks are `library` items too, named by a marker in the shipped code, never by a
  mention of their name; `inspect code` says when a match lies in encoded data rather than in code.
  Among them: Shiki, OGL, three.js, D3; editors (Monaco, CodeMirror, ProseMirror, Tiptap, Lexical,
  Slate, Quill) and Yjs; AG Grid, TanStack Table and Virtual, ECharts; hls.js, dash.js; Socket.IO
  client, Relay, Algolia, WebContainer. Relay is also named by the registers a server writes into its
  HTML (`__…_RELAY_…`). Tiptap is built on ProseMirror, so a Tiptap site shows both.
- `library` and `source-map`: what the served JavaScript and its source maps show (see the code
  items under "Code-level questions" in the skill). A library item backs a fingerprint match or
  adds a version a fingerprint could not read.
- `third-party`: each host on another site the page called, with the service the fingerprints tie
  it to, else the one a common host's name gives (`named-by`: fonts, CDNs, analytics), or
  `unknown service`; with its request count and resource types.
- `asset-host`: an otherwise unknown host on a site the page takes its icons or share images
  (`og:image`, `twitter:image`) from: the site's own asset or image domain, inferred.
- `hosting`: the `Server`, `Via` and `X-Powered-By` headers, and edge headers that name the CDN
  or platform and, where the value carries one, the edge location that answered.

## The layer map

Fill these nodes of the component diagram's server and edge half (report.md, part 5) from this
answer:

- **CDN:** an edge header or a CDN-category technology, with the edge location.
- **App servers:** the platform (PaaS, hosting) and server technologies, with the framework that
  renders the pages.
- **Third parties:** the known services by name, then the count of unknown hosts.

## Walkthrough

Follow the document's request from the browser to whatever made it, then the code that came back.
Every fact gets its anchor ([report.md](report.md), "Anchors").

1. **The request path.** `inspect anatomy <page>`, "response", and the `hosting` items. Read the
   headers in the order the hops added them: the edge's cache status and location (`x-served-by:
   cache-sin-…-SIN`, `cf-ray: …-SIN`, `x-amz-cf-pop: SIN2-C1`), a second tier when the headers show
   two nodes or two statuses (`x-served-by` with two caches, `x-cache: MISS, HIT`: a shield in
   front of the origin), timing headers (`x-timer`, `server-timing`), the protocol the edge offers
   (`alt-svc: h3`), and the header that names the origin platform. The edge location is the one
   nearest the run, not the origin's.
2. **What the origin is.** Static files or code running per request: a build-time render marker
   with a cache hit points to files (rendering, step 1); a function region (`x-vercel-id:
   sin1::iad1::…`, the second part), a `server-timing` with render phases, or `private` HTML points
   to compute. Say which, and inferred when only cache headers decide.
3. **The framework and its version.** `render-context` (`ng-version`), `technology` matches with
   their signals, `library` items, and `<meta name="generator">`. A version from the page's own
   marker or a global is observed; a technology only `implied by` another is
   inferred, and a confidence under 100 is a hint. Drop `weak` matches and say why (`AngularJS` matched only
   through the host name in a script address). When two signals name different versions, quote
   both.
4. **The build.** Asset paths and names (`inspect timeline`) and `source-map` items. The table
   below ties paths to build tools; a source map's `sources` (`webpack://`, `/node_modules/.vite/`)
   confirms it. Say observed only when a map or a runtime marker backs it.
5. **The libraries inside the bundles.** `scripts.md`, "Framework runtime and libraries" per
   script, and `library` items. A chunk that names no library still has one: search its code for
   the library's own marker (`inspect code <chunk> --find shiki`, `--find three`, `--find
   mapbox`). Give each heavy chunk its role and size.
6. **Third parties.** `third-party` items and the timeline's "Bytes by party". For each: its role
   (analytics, tag manager, fonts, ads, chat, error tracking, consent), what loads it (`inspect why
   <url>`: the HTML, a line of the main script, the tag manager), when (before or after first
   paint), and its bytes. A tag manager loads more of them later, so the list is a floor.
7. **The site's other hosts.** First-party subdomains in the timeline (`api.`, `cdn.`, `img.`,
   `auth.`): an API host, an image service, an asset CDN apart from the pages. Each is a layer of
   the layer map.

## Platforms and their headers

| Platform | Headers that name it |
|---|---|
| Vercel | `server: Vercel`, `x-vercel-id` (edge `::` function region), `x-vercel-cache` |
| Netlify | `server: Netlify`, `x-nf-request-id`, `cache-status: "Netlify Edge"` |
| Cloudflare | `server: cloudflare`, `cf-ray` ending in the location, `cf-cache-status` |
| Amazon CloudFront | `via: … cloudfront.net (CloudFront)`, `x-amz-cf-pop`, `x-cache: Hit from cloudfront`; `server: AmazonS3` for an S3 origin |
| Fastly | `x-served-by: cache-<pop>-…`, `x-cache`, `x-timer`, `via: 1.1 varnish` |
| Firebase Hosting | Fastly's headers plus `vary: x-fh-requested-host` |
| GitHub Pages | `server: GitHub.com`, `x-github-request-id`, Fastly's headers |
| Akamai | `server: AkamaiGHost` or `AkamaiNetStorage`, `akamai-grn`, `x-akamai-transformed` |
| Google Cloud | `server: Google Frontend` (App Engine, Cloud Run), `via: 1.1 google` (its load balancer) |
| Azure | `x-azure-ref` (Front Door), `x-msedge-ref` |
| Fly.io | `server: Fly/…`, `fly-request-id` |
| Render | `rndr-id` |
| Heroku | `via: 1.1 vegur` |
| Shopify | `powered-by: Shopify`, `x-shopid` |
| Bunny | `server: BunnyCDN-<pop>`, `cdn-cache` |

## Build tools and their asset paths

| Build | Paths and names |
|---|---|
| Angular CLI, application builder | `main-<HASH>.js`, `chunk-<hash>.js`, `polyfills-<HASH>.js`, `styles-<HASH>.css` at the root |
| Angular CLI, webpack builder | `main.<hash>.js`, `runtime.<hash>.js`, `polyfills.<hash>.js` |
| Next.js | `/_next/static/chunks/`, `/_next/static/<buildId>/` |
| Nuxt | `/_nuxt/` |
| SvelteKit | `/_app/immutable/` |
| Astro | `/_astro/` |
| Vite (plain) | `/assets/index-<hash>.js` |
| Create React App | `/static/js/main.<hash>.js` |
| Gatsby | `/page-data/`, `webpack-runtime-<hash>.js` |
| WordPress | `/wp-content/`, `/wp-includes/` |

## Graphs

- **The request path** (`flowchart LR`, you draw it): browser, edge with its location and cache
  status, shield when seen, origin platform, and what the origin is (files or compute), each node
  with the header that proves it. This is the deep dive's required graph.
- **The component diagram's server half** lives in the architecture part; this answer supplies its edge, origin and third-party
  nodes ([graphs.md](graphs.md) has the template).
- **Bytes by party** (generated pie in `timeline.md`) when third parties weigh as much as the site.

## Why this and not the alternatives

Two tables when both are in doubt: the platform, and the framework. Each row is a rival reading,
with the header or marker that would prove it and what the site shows.

| Rival reading | Would show | Rules it in or out |
|---|---|---|
| Another CDN in front | that CDN's headers from the table above | only one platform's headers present |
| Compute per request | a function region, `server-timing` render phases, `private` HTML | a build-time marker and a cache hit |
| A fingerprint's framework (`weak`) | markers in the HTML or the runtime | matched only through a script address's host name |
| An older or newer version | another version in a global, header or source map | one version across all signals |

## What it means

- **Where the time goes:** the edge location against the visitor, TTFB, and whether the origin is
  hit at all.
- **Operations:** static files on a CDN (cheap, no servers to run) against compute per request
  (personalisation, cost per visit).
- **Lock-in and portability:** platform features the site relies on (edge functions, image
  service, platform headers in `Vary`).
- **Third-party weight and risk:** bytes and requests other companies add, and what each receives.
- **What to copy or avoid.**

## Depth checklist

- [ ] The request path hop by hop, each with the header that proves it, and the edge location.
- [ ] The origin: files or compute, and how that was decided.
- [ ] Framework and version with their signals; weak and false matches named and dropped.
- [ ] The build tool from asset paths, backed by a source map or a runtime marker where possible.
- [ ] Heavy chunks with their library, role and size; libraries found by `inspect code` cited.
- [ ] Third parties by role, what loads each, when, and their bytes.
- [ ] The request-path graph, and the layer map's nodes for the architecture part's component
      diagram.
- [ ] A why-not table for any reading in doubt.

On angular.dev, for instance: Fastly's Singapore edge answered with `x-cache: HIT` (E11); `vary:
x-fh-requested-host` names Firebase Hosting as the origin (E1); the page's own `ng-version="22.3.2"`
gives the framework and version (E72), and `AngularJS` is a weak match from a script's host name
(E6); `main-QC4SN65M.js` and `chunk-*.js` at the root fit the Angular CLI application builder;
Google Tag Manager loads from `main-QC4SN65M.js:2702` after the first paint.

## The verdict

One line naming the framework, the platform and the edge, for example "Next.js 15 on Vercel,
served from its edge (hkg1); Google Analytics and Tag Manager as third parties".
