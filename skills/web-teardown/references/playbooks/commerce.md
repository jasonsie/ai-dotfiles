# Commerce playbook

Users of a shop find a product, read its page, put it in a cart and pay in a checkout. Search
engines and ad systems read the product pages too, and a price or stock count that is wrong costs
money. The textbook design is GreatFrontEnd's "E-commerce Marketplace" (listing and product pages
rendered by the server, a cart, a multi-step checkout, payment through a provider).

## Contents

- Signals
- Defining constraints
- Non-functional demands
- Decisions
- Architecture, data model and interface
- Deep dives
- Where makers publish

## Signals

The markers `design/product.md` scores for `commerce`. Confirm each against its anchors before
part 1 leans on it.

| Marker | Weight | What it sees | Confirm by hand |
|---|---|---|---|
| `product-jsonld` | 4 | a `structured-data` item whose JSON-LD types include `Product`, `Offer` or `AggregateOffer`, nested ones too | the page sells the thing; a software page or a review article may declare `Product` or `Offer` |
| `cart-route` | 3 | a kind of address, visited or only linked, with a path segment `cart`, `basket`, `bag` or `checkout` | the address is the shop's; `/cart.js` and `/checkouts/…` do not match |
| `add-to-cart` | 3 | the feature "add to the cart" (a button saying so in English, German, French, Spanish, Italian, Portuguese, Dutch, a Nordic language, Polish, Turkish, Russian, Japanese, Chinese or Korean; a form posting to `/cart/add`; a control whose id, class, name or test id says add-to-cart) or "check out" (a button saying "checkout", "check out" or "place order", or starting "buy", or a `/checkout` address) | the button's anchor: a "Buy tickets" link-like button or a markup name on a hidden control is no cart |
| `prices` | 2 | three or more elements on one page, outside `pre` and `code`, whose own text holds a price (`$`, `€`, `£`, `¥` before digits, or a decimal amount before `€`, `USD`, `EUR`, `GBP`) | the prices are for goods on sale, not a pricing table or an article's figures |
| `structured-prices` | 2 | a `price` item: prices in JSON-LD offers or microdata | they price goods on sale, not a software plan or an event |
| `payment-sdk` | 2 | a stack item whose name matches Stripe, PayPal, Adyen, Braintree or Klarna, or a technology in the "Payment processors" category, unless only the security policy names its host (`allowed-only`) | a script or a payment-brand badge is not a checkout; donations and subscriptions use the same SDKs |
| `shop-platform` | 3 | a technology in the "Ecommerce" category | name the platform; a generic cart or shopping widget is weaker than the platform itself |
| `cart-api` | 2 | an `endpoint` with a path segment `cart`, `checkout`, `order` or `orders` | the call is the shop's; `/cart.js` and `/carts/…` do not match, so read the endpoint list |

The draft cannot score these; look for them yourself:

- **Platform marks:** Shopify `GET /cart.js` and `cdn.shopify.com`; WooCommerce `wc-ajax=` or
  `/wp-json/wc/store/`; Magento `/rest/…/guest-carts`; Salesforce `/on/demandware.store/`.
- **Controls the English phrases miss:** an "Add" or icon button, a link styled as a button, a
  shop in another language.
- **Product data in meta tags** (`product:price:amount`): the analyzer records JSON-LD and
  microdata prices (`price` items), not these; infer from the platform and pages, marked inferred.
- **Writes made on a click:** a cart `POST`, `PUT` or `PATCH` a journey step made is an `endpoint`
  with `in-steps`; walk the cart journey for it.
- **A cart held only in the browser:** `storage` keys or cookie names saying `cart` or `basket`.

## Defining constraints

Pick at most two, each with the run's numbers ([report.md](../report.md), "3. Defining
constraints").

1. **Product pages must be found and read by machines, and there are many.** A search engine, a
   shopping feed or a link preview may run no scripts, so name, image, price and availability need
   to be in the server's HTML, across every product and variant address. *Measure:* `discovery`
   (sitemap address count and kinds), `address-kind` counts, `seo` `content` ratio per product
   template, `structured-data` with its `js_off` flag.
2. **Money data must be right now, but pages must be fast and cheap.** A cached page can show an
   old price or sell stock that is gone; rendering every view fresh costs speed and servers.
   *Measure:* `cache-policy` on the product document and on price or stock calls, `cdn` statuses,
   `vitals` time to first byte, calls made after load on the product template.
3. **The checkout takes card data on a page that runs other people's scripts.** Any script on the
   page can read a field the page itself owns, so card fields sit in a provider's frame or on its
   pages, and the shop never holds the number. *Measure:* `third-party` items on the cart and
   checkout pages, `content-security-policy` `header` items, `sri` items.

## Non-functional demands

| Quality | A shop demands | Where the run measures it |
|---|---|---|
| Speed | product image and price painted fast; add to cart feels instant | `vitals` per template, `timeline.md` "Bytes" and "Long tasks", a journey's `step` requests |
| Crawlability | product and category pages readable without scripts; cart and checkout kept out | `seo` `content`, `tag` (`canonical`, `robots`), `discovery` |
| Accessibility | labelled form fields, errors announced, variant pickers usable by keyboard | `audit`, `keyboard`, `inspect a11y` |
| Languages | currency, price format and shipping country per market | `lang`, `hreflang-set`, i18n `hint`, `Vary` headers |
| Offline and return visits | the cart is still there tomorrow and in a second tab | `storage` (cookies, `localStorage`), a reload step, `second-load` |
| Security | card data isolated; session and cart not forgeable; no price taken from the client | `security-headers` (`header`, `cookie`, `sri`), authentication `session` and `csrf` |
| Freshness | price and stock correct at the buying step | `cache-policy`, `endpoint` flags `cache-control` and `edge` |

## Decisions

Beside the six every report weighs (rendering, single-page or multi-page, data fetching, state,
styling, hosting), a shop decides these. Whether it rents a platform or builds its own storefront
shows under stack and hosting (`shop-platform`, framework `hydration`, commerce API hosts).

### Where does the cart live?

| Option | The capture shows | Look in |
|---|---|---|
| Server cart, keyed by a cookie | a write on add to cart, a cart cookie, the cart read from a call or the HTML | a journey's `step`, `storage` `cookies` |
| Browser cart (`localStorage`, `IndexedDB`) | add to cart with no write; a storage key added | `step-flow` `served by`, `storage added` |
| Both: a local copy of a server cart | a write, and a storage key or client cache holding the answer | `client-cache`, `state-library` `persisted in` |

> [!NOTE]
> **Textbook default: a server cart, keyed by a cookie or the account.** The server prices it,
> and a signed-in user finds it on another device.

### How is payment taken?

| Option | The capture shows | Look in |
|---|---|---|
| A redirect to the provider's hosted page | a `full load` to the provider's origin and back | `step` navigation, `hop` |
| Provider fields in frames on the shop's page | the provider's SDK script and frames on its origin | `third-party`, the live page's frames |
| A wallet button (PayPal, Apple Pay, Google Pay) | the wallet's script; a popup, frame or the browser's payment sheet | `third-party`, `inspect code --find PaymentRequest` |
| The shop's own card inputs | `autocomplete="cc-number"` inputs in the shop's DOM ("pay at checkout" in `design/features.md`) | `features.md`, `endpoint` request shapes |

> [!NOTE]
> **Textbook default: a provider's hosted fields or hosted page.** The card number never reaches
> the shop's scripts or servers, which narrows what the card industry's rules (PCI DSS) ask of it.

## Architecture, data model and interface

Expect these parts ([report.md](../report.md), parts 5 to 7). A part the run lacks is a finding:
say what was looked for.

The textbook shop, server to client; dashed parts are often folded into others:

```mermaid
flowchart LR
  subgraph server["Server and edge"]
    ssr["Page renderer and CDN"]
    cat["Catalog API: price, stock"]
    cart["Cart and order API"]
    pay["Payment provider"]
  end
  subgraph client["Client"]
    prod["Product and listing pages"]
    store["Cart state"]
    check["Checkout steps"]
    frame["Payment frame"]
  end
  ssr --> prod
  cat -.-> prod
  prod --> store
  store --> cart
  store --> check
  check --> frame
  frame --> pay
  check --> cart
```

| Entity | Source | Fields to look for | Held in |
|---|---|---|---|
| Product | server | id or handle, title, description, images, variants, category | HTML, JSON-LD, hydration payload |
| Variant (offer) | server | sku, options, price, currency, compare-at price, availability | HTML, JSON-LD, a price or stock call |
| Cart | server or client | cart key, line items (variant id, quantity), totals, discounts | cookie plus server, or storage |
| Checkout | server | contact, address, shipping choice, taxes, payment status | server, one step at a time |
| Order | server | id, status, lines, totals | server; behind sign-in or an emailed link |

The interface: product and listing reads, a search or filter call, cart writes (add, change
quantity, remove), checkout step writes, and a payment confirmation that goes to the provider.
Telemetry (analytics, ad pixels) is heavy on shops; keep it apart. A live channel is rare.

## Deep dives

Ranked for a shop. The focus goes first ([README.md](README.md)); a dive with no evidence drops.

| Rank | Dive | Recipe | Why it ranks |
|---|---|---|---|
| 1 | Product page for crawlers | [below](#product-page-for-crawlers) | how the shop is found; price machines can read |
| 2 | Cart state | [below](#cart-state) | the one piece of state the whole shop shares |
| 3 | Checkout flow | [below](#checkout-flow) | where the sale happens or is lost |
| 4 | Price and stock freshness | [below](#price-and-stock-freshness) | speed against correctness |
| 5 | Payment SDK isolation | [below](#payment-sdk-isolation) | where card data can and cannot go |
| 6 | Rendering | [rendering.md](../rendering.md) | how product pages are built |
| 7 | Caching | [caching.md](../caching.md) | edge caching of pages, images and data |
| 8 | Security headers | [security-headers.md](../security-headers.md) | what the browser enforces around checkout |
| 9 | Authentication | [authentication.md](../authentication.md) | guest or signed in; the session behind the cart |

### Product page for crawlers

**JSON-LD** is structured data in a script tag, here a `Product` with its `Offer` (price,
currency, availability).

**Look in:** `seo` `structured-data` (types, `js_off`) and `content` per product template;
`canonical` and `robots` tags; `design/entities.md` (JSON-LD entities, field names such as `price`
and `availability`); `inspect diff <page>` (is the buy box added by scripts); `discovery`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Server HTML holds text and JSON-LD | high `content` ratio; `structured-data` `js_off` is `same` |
| JSON-LD only after scripts | `js_off` is `missing`; a script or tag manager writes it |
| Text sent, price filled by scripts | the price region grows in `inspect diff`; a price call after load |
| Client-built page | a low ratio; the product region client only |

**What it means:** which readers see the price (all, or only those that run scripts), whether
structured and shown prices can drift, and how variants are addressed (`?variant=`, a path each)
with the `canonical` that folds them.

**When the run cannot show it:** the `price` items give the structured prices and whether the
server HTML holds them (`in server HTML`), not the price text on screen: compare the two by hand
(`inspect diff`). A signed-in run keeps no price values. Pages served differently to bots are an
open point.

### Cart state

**Look in:** `design/features.md` ("add to the cart", "keep a cart"); `storage` items (cookie
names by `httpOnly`, `localStorage` keys and shapes); cart `endpoint` items or `graphql-operation`
(`cartCreate`, `cartLinesAdd`); `inspect code <script> --find localStorage`; and a journey,
`web-teardown journey "fill a cart"`, with one `step begin "<label>"` … `step end` each for adding
an item, opening the cart, reloading (`web-teardown ab reload`) and removing the item.

**Tell the options apart:** the table under "Where does the cart live?". The add step names the
write, the cookies and storage keys added and the text gained. Then the platform's own marks:

| Cart | The markers |
|---|---|
| Shopify | `/cart.js` or `/cart/add.js`; a cookie named `cart` |
| WooCommerce fragments | `wc-ajax=get_refreshed_fragments`; a `wc_cart_hash` storage key |
| A cart id kept by the front end | a cookie or storage key written on first add, then sent in calls |
| A persisted client store | `state-library` with `persisted in` |

**What it means:** whether the cart survives a reload, a second tab and another device; who
computes totals; and what each add costs (one write, or a write plus a re-fetch).

**When the run cannot show it:** the first load usually holds an empty cart, so with no journey
the mechanism is inferred from code and cookie names. Merging a guest cart at sign-in needs a
signed-in journey; a second device is never in a run.

### Checkout flow

The journey **stops before paying**. The owner pays nothing, and nobody submits an order.

**Look in:** a journey on a headed run, `web-teardown journey "check out, stop before payment"`,
acting with `web-teardown ab` between `step begin` and `step end`. A step that types an email,
address or other personal detail is the owner's (`step begin "<label>" --by owner`; say it may
leave an abandoned checkout and bring follow-up mail). No card details are typed. Stop when the
payment fields or pay button show. Read `step`, `step-flow`, `navigation`, `chunks` and the step's
`triggers` ([flows.md](../flows.md)).

**Tell the options apart:**

| Option | The markers |
|---|---|
| One page, sections that unlock | `client-side` or `none` navigation; writes per section |
| A page per step | a distinct address per step; full loads or router moves |
| The platform's hosted checkout | a `full load` to a checkout path or host with its own assets |
| The provider's hosted checkout | a `full load` to the provider's origin (`checkout.stripe.com`) |
| Sign-in required first | a redirect to sign-in before any checkout field |

**What it means:** steps and requests from cart to payment, where the server re-prices the cart,
what a reload keeps and what crosses a change of origin. Draw a `stateDiagram-v2`.

**When the run cannot show it:** with no journey, say "not covered" and list what `route-definition`
and `api-path` items suggest, marked inferred. Payment and confirmation are always open points.

### Price and stock freshness

**Look in:** `cache-policy` `document` for product and listing templates; `inspect anatomy <page>`
"response"; `cdn` items; `endpoint` items naming `price`, `stock`, `inventory` or `availability`,
with `cache-control` and `edge` flags; `hydration` payloads with price fields; `polling` and
`channel` items; a journey step that changes a variant or quantity.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Rendered per request | document `no-store` or `private`; edge `DYNAMIC`, `MISS` or `BYPASS` |
| Page cached at the edge, price inside | `s-maxage` or `HIT` with growing `age`; no price call |
| Revalidated in the background | `stale-while-revalidate`; `STALE` in a cache-status header |
| Cached page, fresh price call | a cached document; an uncached call after load fills the buy box |
| Live updates | `channel` or `polling` items for stock or price |

**What it means:** the worst-case age of a shown price per layer, what shows before the fresh
value lands (placeholder, old price, layout shift), and whether the cart step re-reads it.

**When the run cannot show it:** two loads cannot show a price change or a purge. `cache-policy`
reads `Cache-Control` only; read `CDN-Cache-Control` in `inspect anatomy`; the analyzer shows no
`Surrogate-Control`, so infer from `age` and cache status. The re-check at payment stays open.

### Payment SDK isolation

A provider keeps card fields in an **iframe** (a page inside the page) from its own origin, which
the shop's scripts cannot read.

**Look in:** `iframe` items (each frame's origin, `party`, `sandbox` and `allow`; a checkout step's
frames have the source `journey step <id>`); `third-party` and `technology` items on product, cart
and checkout templates;
`inspect timeline <page>`; the `content-security-policy` `header` (and report-only and `meta`) for
`frame-src`, `script-src`, `connect-src`; `permissions-policy` (`payment`); `sri`; `inspect code
<script> --find` `elements.create`, `confirmPayment`, `AdyenCheckout`, `paypal.Buttons`,
`PaymentRequest`. On the checkout page, `web-teardown ab snapshot` and `web-teardown ab eval`
show the live frames and their `src` origins, `sandbox` and `allow`.

**Tell the options apart:**

| Option | The markers |
|---|---|
| Stripe Elements | a `js.stripe.com` script and frames; `elements.create` |
| Adyen Web | scripts and secured-field frames from an Adyen host; `adyen-checkout` classes |
| PayPal buttons | `www.paypal.com/sdk/js`; a `paypal.com` frame |
| Braintree hosted fields | `braintreegateway.com` scripts and frames |
| Hosted redirect | no payment fields on the shop; a full load to the provider |
| Own inputs | `cc-` autocomplete inputs in the shop's DOM |

**What it means:** which origin can read the card number; what the policy lets run beside the
frame (a loose `script-src` leaves room for a script that overlays or replaces it); the SDK's
bytes on pages with no checkout. Stripe's docs ask for Stripe.js on many pages for fraud signals,
so a script on the home page is no payment step.

**When the run cannot show it:** the analyzer records no frame list or frame attributes, and
requests made inside another origin's frame may be missing. Without a checkout journey the SDK
"ships", not "runs". Mark live-page readings as outside the evidence.

## Where makers publish

- **Engineering blogs:** Shopify Engineering, Etsy's "Code as Craft", eBay's tech blog, Zalando
  Engineering, Wayfair and Walmart Global Tech.
- **Docs and standards:** the platform's cart and storefront APIs; the payment provider's web SDK
  and CSP guidance; schema.org `Product`; Google Search Central on product structured data.
- **Case studies:** web.dev and Chrome Developers on shop performance; framework showcases.
- **Search:** `"<company>" engineering checkout`, `"<company>" headless storefront`,
  `"<company>" product page performance`. Public names only.
