# Stack and hosting

What the site is built with and where it runs: frameworks, servers, platforms, the CDN in front,
and the other companies' services each page calls.

## The evidence

- `technology`: a match from webappanalyzer's fingerprints, with its version when a rule captures
  one, its categories, a confidence (100 unless the rule says less) and the signals that matched:
  `header`, `cookie` (by name; the value never leaves the private folder), `meta`, `script`
  (a script address), `html`, `url`, `request host`, `global` (a JavaScript global the page set),
  or `implied by` another technology. `weak` (confidence 25): its only matches are script addresses
  that fit its rule through the site's own host name, as `angular.dev` fits AngularJS's; leave it out
  of the verdict unless something else shows it.
- `library` and `source-map`: what the served JavaScript and its source maps show (see the code
  items under "Code-level questions" in the skill). A library item backs a fingerprint match or
  adds a version a fingerprint could not read.
- `third-party`: each host on another site the page called, with the service the fingerprints tie
  it to, or `unknown service`; with its request count and resource types.
- `hosting`: the `Server`, `Via` and `X-Powered-By` headers, and edge headers that name the CDN
  or platform and, where the value carries one, the edge location that answered.

## Reading it

- **A match is as good as its signals.** A version from a global or a header is observed; a
  technology only `implied by` another is inferred: say so. Treat confidence under 100 as a hint.
- **Signals can disagree.** A fingerprint and a code marker naming different versions mean
  several builds or a stale header; quote both.
- **Hosting:** the platform comes from its headers (`x-vercel-id`, `cf-ray`, `x-amz-cf-pop`) and
  from technologies in the PaaS, CDN, hosting and web-server categories. The edge location is
  the one nearest the run, not the origin.
- **Third parties** are what the site hands data to on load: analytics, tag managers, ads, chat,
  error tracking, fonts. A tag manager loads more of them later, so the list is a floor.

## The layer map

Fill these layers of the summary's layer map from this section:

- **CDN:** an edge header or a CDN-category technology, with the edge location.
- **App servers:** the platform (PaaS, hosting) and server technologies, with the framework that
  renders the pages.
- **Third parties:** the known services by name, then the count of unknown hosts.

## The verdict

One line naming the framework, the platform and the edge, for example "Next.js 15 on Vercel,
served from its edge (hkg1); Google Analytics and Tag Manager as third parties".
