# Authentication

Where the session lives, what the tokens look like, and how signing in works. The evidence holds
names, flags and shapes: never a password, a cookie or storage value, a token, a JWT claim value
or signature, a client id, a state or a code. Addresses show every query value as `<redacted>`
except protocol constants (`response_type`, `scope`, `code_challenge_method`, `grant_type`).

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
4. `end` deletes the profile, so the session goes with it. Offer `wipe` if the account matters.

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
  without HttpOnly or Secure.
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
- `hop`: the sign-in journey's requests in order, for the diagram: who was asked, what the
  request was for, the field and parameter names it sent and where it sent the browser.
- `bot-check`: each bot check or CAPTCHA seen, its signals, and whether it blocked the first load.

## Reading it

- **Where the session lives first.** A server-set HttpOnly cookie is the safest home; a token in
  web storage is readable by any script on the page. Say which, and which risks the summary lists.
- **Cookie or token.** Cookie sessions need CSRF protection (a token, or SameSite); bearer tokens
  sent from script do not, which is why `protection` counts them apart.
- **The protocol.** Authorization code with PKCE is the current practice for browsers; implicit
  and no PKCE are findings. Name the provider from the evidence, not from its logo.
- **Tokens.** Short access-token lifetimes with a refresh call, rotation, claim names that
  suggest roles or a tenant, an algorithm: all from the shapes. `no expiry` is a finding.
- **What was not seen.** The run sees only what the owner's sign-in exercised: SAML, passkeys,
  magic links and other methods the owner did not use are open points, not absences. Cookie
  values and refresh behavior over time are not observed.

## The sign-in diagram

Draw one Mermaid `sequenceDiagram` from the `hop` items in order. Participants: the person,
the browser, the site, the identity provider, and each API host. One message per hop, labelled
with what it was for and its status; a redirect is an arrow back to the browser with the target's
host and path; mark the step the owner took with a `Note over Person`. Cite the hop ids. Show no
value: a code or a state shows as its name only ("code, state").

## The verdict

One line on the mechanism: how the session lives, the protocol and provider, and what stands
out, for example "OpenID Connect with PKCE through Auth0; an HttpOnly session cookie plus a
1-hour JWT in localStorage, refreshed by a body-borne refresh token; CSRF token on 1 of 5 writes".
