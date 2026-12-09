# Security headers

What the site tells the browser to enforce, read from the first load of each page: which scripts,
frames and origins it lets in, how it guards its cookies, and what other sites may read from it. The
run only reads what the site serves, so the answer describes the site's browser-side posture; it is
not a security audit, and its verdict says so. It is the recipe for this deep dive and its verdict
line ([report.md](report.md)).

## Contents

- The evidence
- Walkthrough
- Graphs
- Why this and not the alternatives
- What it means
- Depth checklist
- The verdict

## The evidence

- `header` (per page template): the main document's security headers, each present (with its
  value) or absent: `content-security-policy` and its `-report-only` form,
  `strict-transport-security`, `x-frame-options`, `x-content-type-options`, `referrer-policy`,
  `permissions-policy`, `cross-origin-opener-policy`, `-embedder-policy`, `-resource-policy`.
- `meta`: a CSP set by a `<meta http-equiv>` tag.
- `cookie`: each cookie's flags (`Secure`, `HttpOnly`, `SameSite`, prefix, session or
  persistent); never the value. Cookies come from the browser's jar (`cookies.json`), since the
  HAR drops `Set-Cookie`. A jar that is empty on an anonymous run is a fact worth stating.
- `sri`: each third-party script and stylesheet of the first load: whether it carries `integrity`,
  and `injected by script` (true when only the rendered page has its element; empty when no element
  names it, as for an import).
- `isolation`: what `window.crossOriginIsolated` read in the browser, with the page's
  `opener-policy` and `embedder-policy` headers.
- `cors`: each host's `Access-Control-Allow-Origin` answer, and whether browsers let a credentialed
  request read it; `credentials-header` says why a credentials header that was sent does not count
  (a wildcard origin, or a value other than `true`).
- `iframe`: each frame origin on a rendered page, and on the page a journey step left (`page` empty,
  source `journey step <id>`), one item per distinct `sandbox` and `allow`, so two frames of one
  origin kept apart differently are two items: first or third `party`, `sandbox` as its words,
  `allow` as one entry per directive with its allowlist (keywords and origins only), either `not set`
  without the attribute, and how many `frames`. A step shows only the sets no load or earlier step
  showed. An empty `sandbox` switches everything off. A payment provider's frame from
  its own origin is what keeps card fields out of the shop's scripts; `allow: payment` lets it ask
  for the Payment Request API.
- From the other questions: the third parties are under stack and hosting; who injected each
  script is in `anatomy/<page>/scripts.md` ("loaded by") and the timeline's Trigger column.

Each item merges across a template's pages ([report.md](report.md), "Evidence per page
template"). Headers usually come from one host config, so a `differs` entry is worth a line.

## Walkthrough

Read the headers as rules the browser applies, then test each rule against what this page
actually loads. Every fact gets its anchor ([report.md](report.md), "Anchors").

1. **The header set.** `inspect anatomy <page>`, "response", and the `header` items. Write a
   table: header, value or absent, what it makes the browser do. Name the host that set them
   (stack and hosting: CDN or origin) when the headers carry a platform's marks.
2. **What may run: CSP.** If a policy exists, split it per directive and give each source its
   weak point:

   | Source in `script-src` | Weak point |
   |---|---|
   | `'unsafe-inline'` | any injected `<script>` or `on*=` attribute runs; the policy stops no XSS |
   | `'unsafe-eval'` | `eval`, `new Function`, string `setTimeout` run attacker strings |
   | `https:` or `*` | any host serves script |
   | a whole CDN (`cdn.jsdelivr.net`, `unpkg.com`) | anyone can publish a package there and load it as script |
   | a host with JSONP or an Angular-1 copy (`*.google.com`, `ajax.googleapis.com`) | known CSP bypasses: a callback parameter or a template gadget |
   | `'nonce-…'` or `'sha256-…'` with `'strict-dynamic'` | strong: only scripts the server signed, and what they load |

   Then `object-src` (absent means plugins fall back to `default-src`), `base-uri` (absent lets
   an injected `<base>` repoint relative scripts), `frame-ancestors`, `connect-src` (where data
   may go: exfiltration), `report-to`/`report-uri`. A meta CSP cannot carry `frame-ancestors`
   or `report-uri`; a `-Report-Only` policy only reports. With no CSP, write that the browser
   runs any script that reaches the page, from any host.
3. **What it loads from others.** `inspect timeline <page>` filtered to other hosts, and
   `scripts.md` "loaded by". For each third-party script and stylesheet, its `sri` item: whether
   it carries `integrity` (Subresource Integrity, a hash the browser checks before running the
   file) and whether a script injected it; name who added it (a parser line in the server HTML,
   or a script at a line, `inspect why <url>`). A tag manager loaded without SRI is the usual case,
   since its file changes; say that its whole supply chain then runs with the page's rights.
   Read the consent code beside it (`inspect code <script> --find consent`): a
   `gtag('consent','default',{…:'denied'})` before the tag loads means it sends cookieless pings
   until the visitor agrees.
4. **Who may frame it.** `frame-ancestors` in CSP, else `X-Frame-Options`. Absent both, any site
   can put the page in an `<iframe>` and overlay it (clickjacking). Say what the page offers to
   click (a sign-in, a button that acts, or only reading) so the risk has a size.
5. **Transport.** HSTS `max-age` in days, `includeSubDomains`, `preload`. Without
   `includeSubDomains` a subdomain can still be reached over HTTP; without `preload` the very
   first visit is unprotected until the header is seen once.
6. **Isolation.** COOP, COEP and CORP together. `COOP: same-origin` plus `COEP: require-corp` or
   `credentialless` makes the page cross-origin isolated (the `isolation` item says whether the
   browser agreed), which unlocks `SharedArrayBuffer` and precise timers. Find what needs it:
   `inspect code <script> --find crossOriginIsolated` or `SharedArrayBuffer`. Isolation has a cost:
   `credentialless` strips cookies from no-CORS subresources of other origins; `require-corp`
   blocks any that send no CORP header.
7. **Cookies.** Per `cookie` item: the flags and what each missing flag allows. A cookie readable
   by script (no `HttpOnly`) that looks like a session is the finding; analytics cookies are
   readable by design. No cookies on an anonymous load: say so, and that a signed-in run would
   show the session cookie.
8. **What others may read: CORS.** Per `cors` item: `*` is a public file, whatever credentials
   header rides beside it (`credentials-header` says it is ignored: a likely copy-paste setting);
   a named origin with `Access-Control-Allow-Credentials: true` is a credentialed API serving
   that front end. Flag a reflected origin (the run's own origin echoed back on a host that
   allows credentials) as a lead, not a finding: one origin cannot prove reflection.
9. **The rest.** `nosniff` (absent: a file served with a wrong type can be run as script),
   `Referrer-Policy` (absent: the browser default `strict-origin-when-cross-origin` applies, so
   only the origin leaks cross-site), `Permissions-Policy` (absent: frames may ask for camera,
   geolocation and the rest).

Close each step with a line per gap: the header, and the concrete risk **on this site**, from
what it loads and offers. A gap on a static docs site is not the same gap on a checkout.

## Graphs

- **What each header lets in or blocks** (`flowchart LR`, you draw it): the page in the middle;
  incoming arrows for scripts, frames and fetches, each labelled with the rule that lets it in or
  blocks it; dashed for a path the run did not see but the missing header allows. The deep dive's
  required graph.

  ```mermaid
  flowchart LR
      page["angular.dev page<br/>no CSP"]
      gtm["googletagmanager.com<br/>gtag/js, no SRI"] -->|"injected by main.js:2702"| page
      fonts["fonts.googleapis.com"] -->|"stylesheet, parser line 82"| page
      page -->|"POST g/collect, consent denied"| ga["google-analytics.com"]
      evil["any other site"] -.->|"iframe: no frame-ancestors, no XFO"| page
      inj["injected script"] -.->|"runs: no CSP"| page
  ```

- **The third-party script chain** (`flowchart LR`, trimmed from the generated request graph in
  `timeline.md`) when a tag manager pulls in further hosts.
- **A sequence of consent** (`sequenceDiagram`) when a consent banner gates a tag: default
  denied, banner, update granted, cookies set.

## Why this and not the alternatives

One row per posture. Fill the last column with this site's headers.

| Posture | Proves it | Rules it out |
|---|---|---|
| Strict CSP | `'nonce-…'` or hashes with `'strict-dynamic'`; `object-src 'none'`; `base-uri` set | `'unsafe-inline'` without a nonce; no CSP |
| Allow-list CSP | host lists in `script-src`, maybe `'unsafe-inline'` | nonces and `'strict-dynamic'`; or no CSP |
| Report-only trial | only `content-security-policy-report-only` | an enforced CSP |
| No CSP | the header and the meta tag both absent | either present |
| Frame-protected | `frame-ancestors` or `X-Frame-Options: DENY/SAMEORIGIN` | both absent |
| Cross-origin isolated | COOP `same-origin` with COEP `require-corp` or `credentialless` | COOP alone, or COEP absent |
| Hardened cookies | `__Host-` prefix, `Secure`, `HttpOnly`, `SameSite=Lax/Strict` on the session cookie | a session cookie readable by script or without `Secure` |
| Credentialed cross-origin API | `cors` naming the front end with credentials | `*` only, or no cross-origin calls |

## What it means

- **Blast radius of one bad script:** with no CSP, an XSS or a compromised third party runs with
  the page's rights: it reads the DOM, the cookies scripts may read, and `localStorage`, and sends
  them anywhere. Say what this page holds worth taking (a session, a form, nothing).
- **Supply chain:** each third-party script without SRI is code the site does not control,
  updated by someone else; count them.
- **Framing:** a page with actions and no frame rule can be clickjacked; a read-only page
  mostly risks being passed off.
- **Isolation:** what it unlocks (an in-browser runtime, `SharedArrayBuffer`) and what it can
  break (third-party embeds that send no CORP).
- **What to copy or avoid,** for example "copy: COOP plus COEP `credentialless`, which isolates
  without asking every host for CORP; avoid: shipping a tag manager with no CSP".

## Depth checklist

- [ ] A table of every header: value or absent, and its effect in one line.
- [ ] CSP split per directive with each source's weak point, or its absence and what that allows.
- [ ] Every third-party script: host, who injected it (file and line), SRI or not, consent gate.
- [ ] Framing, transport (HSTS in days, subdomains, preload), isolation and what needs it.
- [ ] Cookies per flag, or how their absence was checked.
- [ ] CORS per host, credentials or not.
- [ ] Each gap with its concrete risk on this site.
- [ ] The lets-in-or-blocks flowchart; a why-not table with this site's headers in every row.

On angular.dev, for instance: no CSP, no `X-Frame-Options`, no `nosniff`, no Referrer-Policy,
no Permissions-Policy (E332–E337); HSTS for a year without `includeSubDomains` or `preload`
(E333); COOP `same-origin` and COEP `credentialless` (E338, E339), which isolate the page, and
`main-QC4SN65M.js:259` reads `window.crossOriginIsolated` in a `boot()` that checks COEP,
likely the in-browser tutorial runtime (inferred); gtag injected by `main-QC4SN65M.js:2702`
with no `integrity` (its `sri` item), consent defaulted to denied with `wait_for_update:500` at
`main-QC4SN65M.js:761`; no cookies on the anonymous load; Analytics answers CORS with the site's
origin and credentials (E345).

## The verdict

One line that weighs the set, for example "strict: nonce-based CSP, HSTS preload, session
cookie HttpOnly and SameSite=Lax", or "minimal: no CSP or frame rule; HSTS for a year;
cross-origin isolated for an in-browser runtime; one tag manager without SRI". Name the missing
headers as absent (observed), and each risk with the site's own facts.
