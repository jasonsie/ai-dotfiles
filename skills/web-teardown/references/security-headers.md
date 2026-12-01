# Security headers

What the site tells the browser to enforce, read from the first load of each page. The run only
reads what the site serves, so the section describes the site's browser-side posture; it is not a
security audit, and its verdict says so.

## The evidence

Items of kind `header` (the main document's headers, each present or absent), `meta` (a CSP set by
a meta tag), `cookie` (each cookie's flags; values are never kept) and `cors` (each host's
`Access-Control-Allow-Origin` answer).

## Reading each one

- **Content-Security-Policy.** Which sources may load scripts, styles, frames and connections.
  `'unsafe-inline'` or `'unsafe-eval'` in `script-src` weaken it; nonces (`'nonce-…'`), hashes or
  `'strict-dynamic'` make it strong. `frame-ancestors` decides who may embed the page; a meta CSP
  cannot carry it. `report-uri` or `report-to` means violations are collected. A
  `-Report-Only` policy is being tried, not enforced.
- **Strict-Transport-Security.** HTTPS only, for `max-age` seconds (a year or more is usual);
  `includeSubDomains` covers subdomains; `preload` asks browsers to ship the rule built in. Over
  plain HTTP the browser ignores it.
- **X-Frame-Options.** The older form of `frame-ancestors`. When both are sent, browsers follow
  the CSP.
- **X-Content-Type-Options: nosniff.** The browser keeps to each file's declared type.
- **Referrer-Policy.** How much of the page's address other sites see when the user follows a
  link; `strict-origin-when-cross-origin` is the browsers' default.
- **Permissions-Policy.** Which browser features (camera, geolocation, payment) the page and its
  frames may use.
- **Cross-Origin-Opener-, -Embedder- and -Resource-Policy.** Together they give a page
  cross-origin isolation, which features such as `SharedArrayBuffer` need. COOP alone keeps
  pop-ups the page opens from reaching back into it.
- **Cookies.** `Secure`: sent only over HTTPS. `HttpOnly`: scripts cannot read it, so a session
  cookie without it is readable by any script on the page. `SameSite`: `Strict` or `Lax` limits
  cross-site sending (`Lax` is the browsers' default); `None` needs `Secure`. A `__Host-` name
  promises `Secure`, path `/` and no domain; `__Secure-` promises `Secure`. Session cookies end
  with the browser; persistent ones carry an expiry.
- **CORS.** `*` lets any site read public responses; a named origin, often with credentials,
  shows which front end the API serves, and so how the site splits across hosts.

## The verdict

One line that weighs the set, for example "strict: nonce-based CSP, HSTS preload, session
cookie HttpOnly and SameSite=Lax", or "minimal: no CSP or HSTS; cookies readable by scripts".
Name the missing headers as absent (observed), not as weaknesses you inferred.
