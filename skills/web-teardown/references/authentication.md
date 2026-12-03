# Authentication

How a visitor becomes a known user and stays one: the sign-in protocol hop by hop, where the session
and its tokens live and why there, how they are refreshed and ended, and what an attacker could
reach. The evidence holds names, flags and shapes: never a password, a cookie or storage value, a
token, a JWT claim value or signature, a client id, a state or a code. Addresses show every query
value as `<redacted>` except protocol constants (`response_type`, `response_mode`, `scope`,
`code_challenge_method`, `grant_type`, `prompt`). It is the recipe for this deep dive and its
verdict line ([report.md](report.md)).

## Contents

- Signing in
- A site that blocks the browser
- The evidence
- Walkthrough
- What each protocol parameter does
- Providers and session stacks by their markers
- Graphs
- Why this and not the alternatives
- What it means
- Depth checklist
- The verdict

## Signing in

Ask in the opening question whether to sign in. If yes, run `web-teardown start <url> --sign-in`
and suggest a **test account**: the owner's own account is the risk the run takes on. The browser
opens in a window on the run's fresh profile. The agent never types or reads a password: the
owner types it, and takes any MFA code or CAPTCHA too.

1. `capture` the pages as usual: the signed-out baseline, with the sign-in page.
2. `web-teardown journey sign-in`, then `step begin "the owner signs in" --by owner`. Tell the
   owner to sign in in the window and say when done, then `step end`. The run is marked signed in
   when that step leaves a cookie or a storage key behind; if it did not, the sign-in failed, so
   say so and offer another try.
3. `capture <address> ...` the pages only a signed-in browser opens: they get the session's
   cookies and storage like any page. Walk the journeys the owner named after that.
4. Last, a step `"sign out"` in the same journey, when the owner agrees: it shows what signing
   out removes and which hosts it calls.
5. `end` deletes the profile, so the session goes with it. Offer `wipe` if the account matters.

Typed passwords never rest on disk: `capture` blanks password-like fields (password, passcode,
PIN, one-time codes, card numbers) in every HAR right after recording, and each step blanks them
in its request log. A HAR that cannot be read is deleted. Other secrets (cookies, tokens, codes)
stay in the private folder only.

## A site that blocks the browser

The browser says `HeadlessChrome`, and some sites block it. `capture` notes a refused first load
with the check's vendor. Offer the owner the window: a run started with `--headed`, then a step
`--by owner` named for the check ("clear the Cloudflare challenge"), then `capture` again. Never
solve a CAPTCHA or hide the automation. If the owner declines, the evidence records the block and
the report says what the site refuses.

## The evidence

- `session`: one line on where the session lives (its cookies with their flags, token storage,
  the Authorization header), and `risks` such as a token scripts can read or a session cookie
  without HttpOnly or Secure. With nothing found it is `present: false`: the absence check.
- `session-cookie`: each cookie that holds a session: its flags (Secure, HttpOnly, SameSite,
  persistent, prefix), whether it holds a JWT or an opaque value, and whether it is the site's
  or the identity provider's.
- `token-storage`: each token-like key in localStorage or sessionStorage and what it holds:
  a JWT, an opaque string, or JSON by its shape. Scripts can read all of it.
- `bearer-header`: each token-carrying request header (Authorization with its scheme), what it
  holds and the hosts it goes to.
- `jwt`: each JWT's header and claim names with value types, its algorithm (from a closed list),
  and its lifetime from `exp` less `iat`. The signature is dropped and no claim value is kept.
  Where it was found says how the token travels: cookie, storage, header or a response body.
- `protocol`: OAuth 2.0 or OpenID Connect from the authorization requests the pages sent or link
  to: the flow, PKCE and its method, the scope words, whether state and nonce are present, the
  redirect's host and path, and the identity provider.
- `identity-provider`: each host that authorizes or issues tokens, its service when known
  (Auth0, Google, Entra, Okta, Cognito, Clerk, Firebase and others), and its role.
- `token-request`: calls with a `grant_type`: the grant, whether a code verifier was sent, how the
  client proves itself (a public client, a secret, a signed assertion), and the response's shape.
- `refresh`: token-refresh calls by endpoint: the credential they carry (the body, the
  Authorization header, or only cookies, which is inferred), their statuses and whether the
  answer rotates the refresh token.
- `csrf`: each mechanism (a token header, a body field, a double-submit cookie, a meta tag, a
  hidden form field), and `protection`: how many state-changing requests carried a token, a bearer
  token instead, or neither, beside the session cookies' SameSite.
- `form`: sign-in forms by the names and types of their fields, with password and one-time-code
  fields flagged.
- `hop`: the sign-in journey's requests in order, for the diagram: what each was for
  (authorization request, credentials submitted, authorization callback, token request, token
  refresh, redirect, page load, API call), who was asked (site, identity provider, another host),
  its status, the field or parameter names it sent and where it sent the browser.
- `bot-check`: each bot check or CAPTCHA seen, its signals, and whether it blocked the first load.
- The HAR holds no `Cookie` or `Set-Cookie` header: cookie names and flags come from
  `cookies.json`, per page and per step (`cookies added`, `cookies removed` on a `step`).

## Walkthrough

Every fact gets its anchor ([report.md](report.md), "Anchors"): a hop's id, a cookie's name and
flags, a storage key, a line of code.

1. **Is there a session at all?** The `session` item. Signed out, say what was checked: cookies,
   web storage and token headers on every captured page, and whether any page offers a sign-in
   (`form`, `protocol`, a link to an identity provider). With none, the verdict line is the short
   "none" answer from [report.md](report.md), with the pages checked.
2. **The sign-in, hop by hop.** The `hop` items in order. Per hop: who asked whom, what for, the
   parameter or field names it carried and each one's role ("What each protocol parameter does"),
   its status, and where it sent the browser. Mark the hop the owner acted in. Name the protocol
   and flow from `protocol` and `token-request` (authorization code with PKCE, implicit, a
   password post to the site, a magic link, a passkey). Done when every hop has a role and the
   diagram has a message per hop.
3. **Where the session lives, and why there.** The `session-cookie`, `token-storage`,
   `bearer-header` and `jwt` items. Per credential: its home (an HttpOnly cookie, a
   script-readable cookie, localStorage, sessionStorage, memory), its flags, its form (opaque or
   JWT, and the JWT's claim names and lifetime), and where it travels (which hosts get it, from
   `bearer-header`'s hosts or the cookie's domain). Then the why: a cookie rides on every request
   to its site without code; a bearer token in storage lets the app call other hosts and survives
   a reload, at the price of script access. Find the code that sets the header: `inspect code
   <script> --find Authorization` (an interceptor, `setHeaders`, `headers.set`).
4. **Refresh.** `refresh` items: the endpoint, the credential it carries, whether the refresh
   token rotates; the access token's lifetime from `jwt`. No refresh call in the run is normal
   when the run was shorter than that lifetime: find the logic in code (`--find refresh_token`,
   `prompt=none` for a hidden-iframe renewal, `getTokenSilently`, `acquireTokenSilent`) and mark
   it inferred. A cookie session with a persistent cookie slides or ends at its expiry.
5. **Sign-out.** A `sign out` step: cookies and storage removed, the calls it made (the site's
   `/logout`, the provider's end-session address with `id_token_hint` and
   `post_logout_redirect_uri`, a token revocation `/revoke`). Without that step, find it in code
   (`--find logout`, `end_session`, `revoke`) and say what it would clear, inferred. A sign-out that
   only deletes local storage leaves the provider's session and any refresh token alive.
6. **Requests while signed in.** Per API host: which credential rides on its calls, and the
   `csrf` items' `protection` count for the writes. A cookie session needs a CSRF token or
   SameSite=Lax or Strict; a bearer token sent from script does not.
7. **The attack surface.** For each credential, who could take it and what it would buy (the
   table in "What it means"); each risk the `session` item lists; anything in an address (a token
   in a query or fragment leaks through history and `Referer`); a `redirect_uri` on a host
   the site does not own.

## What each protocol parameter does

The names the `hop`, `protocol` and `token-request` items show, and the role to write beside each.

| Parameter | Where | Its job |
|---|---|---|
| `response_type=code` | authorization request | ask for a one-time code in the redirect, not tokens; `token` or `id_token token` is the implicit flow |
| `client_id` | authorization and token requests | names the app at the provider; public, not a secret |
| `redirect_uri` | both | where the provider sends the browser back with the code; must match a registered address exactly |
| `scope` | authorization request | what is asked: `openid` makes it OpenID Connect; `offline_access` asks for a refresh token |
| `state` | request, then callback | a random value the app checks on return: stops a forged callback (CSRF on the sign-in) |
| `nonce` | request, then inside the ID token | ties the ID token to this sign-in: stops a replayed token |
| `code_challenge`, `code_challenge_method=S256` | authorization request | PKCE: the hash of a secret only this browser holds |
| `code_verifier` | token request | the secret itself: proves the token request comes from who started the sign-in |
| `response_mode` | authorization request | how the code comes back: `query`, `fragment`, `form_post`, `web_message` |
| `prompt=none` | authorization request | a silent renewal in a hidden frame, no page shown |
| `code` | callback | the one-time code, short-lived, exchanged once |
| `grant_type=authorization_code` | token request | swap the code (and verifier) for tokens |
| `grant_type=refresh_token` | token request | swap a refresh token for a new access token; rotation returns a new refresh token too |
| `client_secret`, `client_assertion` | token request | a confidential client proving itself; in a browser it means the secret has leaked or a server made the call |
| `id_token`, `access_token`, `refresh_token`, `expires_in` | token response | who signed in (ID token, for the app), what may be called (access token, for APIs), how to get more (refresh token) |
| `id_token_hint`, `post_logout_redirect_uri` | end-session request | which session to end at the provider, and where to land after |

## Providers and session stacks by their markers

| Provider or stack | Hosts and paths | Storage and cookies (names) |
|---|---|---|
| Auth0 | `*.auth0.com`, `/authorize`, `/oauth/token` | `@@auth0spajs@@::…` in localStorage when cached there; an `auth0.…is.authenticated` cookie |
| Okta | `*.okta.com`, `/oauth2/default/v1/authorize` | `okta-token-storage` |
| Microsoft Entra ID (MSAL) | `login.microsoftonline.com`, `/oauth2/v2.0/authorize` | `msal.` keys, sessionStorage by default |
| Amazon Cognito | `*.amazoncognito.com/oauth2/authorize`, `cognito-idp.*` | `CognitoIdentityServiceProvider.…` keys |
| Firebase Authentication | `identitytoolkit.googleapis.com`, `securetoken.googleapis.com/v1/token` | IndexedDB `firebaseLocalStorageDb` |
| Supabase Auth | `*.supabase.co/auth/v1/token` | `sb-…-auth-token` |
| Clerk | `clerk.<site>`, `*.clerk.accounts.dev` | `__session`, `__client_uat` cookies |
| Keycloak | `/realms/<realm>/protocol/openid-connect/auth` | the app's own |
| Google sign-in | `accounts.google.com/gsi/`, `accounts.google.com/o/oauth2/` | `g_state` cookie |
| Auth.js, NextAuth | `/api/auth/session`, `/api/auth/csrf`, `/api/auth/callback/<provider>` | `authjs.session-token` or `next-auth.session-token`, `…csrf-token` |
| Server frameworks | a `POST` of the sign-in form to the site, then a redirect | Rails `_<app>_session`; Django `sessionid` and `csrftoken`; Laravel `laravel_session` and `XSRF-TOKEN`; ASP.NET `.AspNetCore.Cookies` |
| Passkeys | `navigator.credentials.get` or `create` in code, `/webauthn` paths | none special |

## Graphs

- **The sign-in** (`sequenceDiagram`, you draw it from the `hop` items): participants the person,
  the browser, the site, the identity provider, each API host. One message per hop, labelled
  with what it was for, the parameter names and its status; a redirect is an arrow back to the
  browser with the target's host and path; a `Note over` the person for the owner's step. Cite
  the hop ids. Show no value: a code or a state shows as its name only. This is the deep dive's
  required graph.
- **The session's life** (`stateDiagram-v2`): anonymous, signing in, signed in, refreshing,
  expired, signed out, with the call or timer on each edge; mark edges the run did not see as
  inferred in their label.

```mermaid
sequenceDiagram
    actor U as Person
    participant B as Browser
    participant S as shop.example
    participant I as Auth0
    B->>I: GET /authorize (response_type=code, scope, state, nonce, code_challenge S256), hop 1
    I-->>B: 200 sign-in page
    Note over U: owner types the password
    B->>I: POST /u/login (username, password), hop 2
    I-->>B: 302 to shop.example/callback (code, state)
    B->>S: GET /callback (code, state), hop 3
    Note over S,I: server to server, not in the hops (inferred)
    S->>I: POST /oauth/token (grant_type=authorization_code, code_verifier)
    I-->>S: id_token, access_token, refresh_token
    S-->>B: 302 to /account, session cookie HttpOnly Secure SameSite=Lax
```

```mermaid
stateDiagram-v2
    [*] --> Anonymous
    Anonymous --> SigningIn: GET /authorize
    SigningIn --> SignedIn: callback, cookie set
    SignedIn --> Refreshing: access token near exp
    Refreshing --> SignedIn: 200, refresh token rotated
    Refreshing --> Anonymous: 400 invalid_grant
    SignedIn --> Anonymous: sign out, cookie removed
```

## Why this and not the alternatives

One row per model in the report.

| Model | Proves it | Rules it out |
|---|---|---|
| Server session, opaque cookie | an HttpOnly `session-cookie` with an opaque value; no `bearer-header`; a form posting to the site | a JWT in storage or headers |
| JWT in a cookie | a `session-cookie` that holds a JWT (`jwt` found in a cookie) | an opaque cookie value |
| Token in web storage, bearer calls | `token-storage` items; a `bearer-header` from script to API hosts | no Authorization header on any call |
| Backend for frontend | a code exchange made by the site's server (the token request is not in the browser's hops), then only a cookie in the browser | a `token-request` from the browser |
| OIDC code flow with PKCE in the browser | `protocol` with `code_challenge_method=S256`; a `token-request` with a code verifier | `response_type=token`; no `code_challenge` |
| Implicit flow (legacy) | `response_type` with `token`; tokens in the callback's fragment | a code exchange |
| Third-party provider's session | cookies and storage only on the provider's host; the site keeps a token from it | a session cookie on the site's own host |
| Passwordless | a magic-link email step; `navigator.credentials` in code; one-time-code fields | a password field in the `form` |
| No authentication | `session` absent on every page; no `form`, `protocol` or provider link | any of the above |

## What it means

Per credential, write who can take it and what it buys:

| Threat | Exposed when | What to write |
|---|---|---|
| Script injection (XSS) | a token in web storage, a script-readable session cookie | which tokens a script on the page could read, and their lifetime |
| Cross-site request forgery | a cookie session with SameSite=None or no CSRF token on writes | the `protection` counts and the cookies' SameSite |
| Token leakage in addresses | a token or code in a query or fragment that is not exchanged at once | the hop that carries it, and whether `Referrer-Policy` limits it |
| Long-lived credentials | a JWT with no `exp` or a long lifetime; no refresh token rotation | the lifetimes from `jwt`, rotation from `refresh` |
| Incomplete sign-out | storage cleared but the provider's session or refresh token kept | what the sign-out step removed and called |
| Session fixation | a session cookie whose name exists before sign-in and is not replaced | names only in the evidence: an open point unless the step shows the cookie re-added |
| Open redirect | a `redirect_uri` or a `returnTo` parameter on another host | the hop and its target host |

Then: the user's experience (steps, providers offered, MFA), and what to copy or avoid, for example
"tokens kept on the server behind an HttpOnly, SameSite=Lax cookie".

## Depth checklist

- [ ] Signed out: the absence check with the pages and markers looked at.
- [ ] Signed in: every hop with its role, parameters' jobs, status and redirect target.
- [ ] Every credential with its home, flags, form, lifetime, the hosts it reaches, and why it
      lives there; the code that attaches it, with its line.
- [ ] Refresh: observed, or found in code and marked inferred, with rotation.
- [ ] Sign-out: observed as a step, or found in code and marked inferred, with what it clears.
- [ ] CSRF protection on writes, by credential.
- [ ] The attack-surface table filled for this site.
- [ ] A sign-in sequence and a session state diagram.
- [ ] A why-not table with this site's markers in every row.

On angular.dev, for instance: the answer is "none". The `session` item (E13) is absent: no
cookie, no token-like storage key and no Authorization header on any of the 21 captured pages, and
the evidence has no `form`, `protocol` or `identity-provider` item. The site has no account to
sign in to, so the verdict line is the short "none" answer: the markers above, the pages, and that
the run was not signed in.

## The verdict

One line on the mechanism: how the session lives, the protocol and provider, and what stands
out, for example "OpenID Connect with PKCE through Auth0; an HttpOnly session cookie plus a
1-hour JWT in localStorage, refreshed by a body-borne refresh token; CSRF token on 1 of 5 writes".
