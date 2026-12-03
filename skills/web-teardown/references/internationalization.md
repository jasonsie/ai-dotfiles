# Internationalization

How the site serves more than one language: how it picks a locale, where the locale sits in the
address, where the strings on screen come from (a build per locale, bundles loaded at run time, or
the server's templates), and how numbers and dates are formatted. A run asks the site for one
language, the browser's own; it never changes its language to compare. Every value here is a name,
a code, a count or a shape; translated text never enters the evidence. It is the recipe for this deep dive and its verdict line
([report.md](report.md)).

## Contents

- The evidence
- Walkthrough
- Markers by library
- Graphs
- Why this and not the alternatives
- What it means
- Depth checklist
- The verdict

## The evidence

- `hint` (`candidate-approach`): the signals added up, for you to confirm or overrule:
  `multilingual: …` once a second locale shows; `not shown to be multilingual (one locale seen:
  en): …` with signals but one locale; else `single language: …`.
- `lang`: `<html lang>` and `dir`, from the server HTML and the rendered page. `set_by_script`
  means a script set it, so a crawler that runs no scripts sees the wrong language.
- `header`: `content-language`, `vary: accept-language` (the answer varies by the browser's
  language, so a CDN must key on it) and the `accept-language` the run sent, when kept.
- `meta`: `og:locale`, `og:locale:alternate`, a `content-language` meta tag.
- `hreflang`: each alternate, its address and where it was declared (`server html`, `rendered
  html`, `link header`). `hreflang-set` counts them and flags `x_default`, `self_reference`, and
  the codes only a script (`rendered_only`) or only a header (`header_only`) declares.
- `switcher`: the language links (`hreflang` attribute) and the `<select>` of languages.
- `locale-route`: where the locale sits in addresses (`path`, `subdomain`, `query`, `domain`),
  the locales (up to 20) and `locale_count`.
- `config` (`Next.js i18n routing`): the locales, default and namespaces in Next.js page data.
- `bundle`: each translation file loaded: locale, namespace, key count, nesting depth, top-level
  groups and placeholder style (`{{name}}` i18next, ICU); `keys_are_text` for gettext style.
- `library`: an i18n library found in the served code, or a Localization technology the
  fingerprints matched. One found in the code names its `script` and `line`; it is found by a name
  there, so **shipped is not switched on** (below). `Angular i18n` needs a use: `loadTranslations(`,
  or a `$localize` tagged template with a message id (`:@@id:`).
- `intl-use`: each `Intl` API and `toLocale*String` call in the served code, with currencies.
- `format`: currencies and dates in the text the page shows, and the count of `<time>` elements.
- `detection`: `redirect on first load` (status, `Vary: Accept-Language`, the language sent), and
  `cookie <name>` for each locale-named cookie, with whether its value is a locale code.
- Artifacts: `anatomy/<page>/document.md` (`<html lang>`, `<base href>`, `hreflang` links with
  their lines), `scripts.md` (bootstrap providers such as `LOCALE_ID`), the timeline (bundle
  requests and what triggered them).

## Walkthrough

Two questions decide the answer: how the locale is resolved, and where the strings come from.
Every fact gets its anchor ([report.md](report.md), "Anchors").

1. **How many locales exist.** `hreflang-set`, `switcher`, `locale-route`, `config`, and the
   sitemap's kinds of address (SEO's `discovery`): a `/fr/` kind in the sitemap shows a locale
   the run never opened. One locale everywhere means a single-language site; say which markers
   were checked, on which templates.
2. **How the locale is resolved.** In the order a server or app checks them; write which ones
   this site uses, each anchored:

   | Source | Marker | Anchor |
   |---|---|---|
   | The address | `/fr/…`, `fr.example.com`, `?lang=fr`, a domain per language | `locale-route`, the page's address |
   | A remembered choice | a `NEXT_LOCALE`, `i18next`, `lang` cookie; `localStorage` (not captured) | `detection` cookie items |
   | The browser's language | a redirect from `/` to `/en-us/` with `Vary: Accept-Language` | `detection`, the timeline's first rows |
   | The visitor's region | a redirect without `Vary: Accept-Language`, or a geo header (`cf-ipcountry`) | inferred; a second run from another place would show it |
   | A default | `x-default` hreflang; the unprefixed address | `hreflang-set` |

   Where the server resolves it, the HTML arrives in the language (`lang` in the server HTML,
   `content-language`); where the app does, `set_by_script` or a bundle fetched after load shows
   it. Read the app's choice with `inspect code <main> --find <cookie name>` or `navigator.language`.
3. **Where the strings come from.** Decide between the models in the why-not table:
   - **A build per locale** (Angular `@angular/localize` with `ng build --localize`, Lingui or
     FormatJS compiled catalogs): each locale is its own set of files, often under `/fr/` with a
     `<base href="/fr/">`; no translation request at run time; `$localize` tagged templates are
     replaced at build time, so the shipped code holds the translated text inline.
   - **Bundles at run time** (i18next, vue-i18n, next-intl, Angular with `loadTranslations()`):
     a `bundle` request in the timeline after the main script, triggered by a line
     (`inspect why <bundle>`); one bundle per namespace, often lazy per route.
   - **The server's templates**: the server HTML already holds the language's text, no bundle, no
     client library in use.
   Check each library item: run `inspect code <its script> --find <its marker>` and read the lines.
   A framework's own fallback (Angular core's `$localize.locale||DEFAULT`) or a docs site's API
   list naming the library is not use. Use is a call: `i18next.init(`, `loadTranslations(`, a
   `$localize` tagged template with `:@@id:` meaning, `createI18n(`, `useTranslations(`.
4. **The formats.** `intl-use` and `format`: the browser formatting with `Intl.NumberFormat` for
   the resolved locale, or the server writing formatted text (prices already in the HTML). Check
   the locale passed: `inspect code <script> --find NumberFormat`; a hard-coded `'en-US'` formats
   every visitor alike.
5. **Direction and fonts.** `dir`; `:dir()` or `[dir=rtl]` rules (design system); font subsets
   per script (`unicode-range` in design system's `font` items) show which writing systems the
   site prepared for.

## Markers by library

| Library or framework | Runtime marker in served code | Build-time marker |
|---|---|---|
| Angular `@angular/localize` | `loadTranslations(`, `$localize` with `:@@id:` metadata | per-locale folders, `<base href="/fr/">`, `LOCALE_ID` provider set to a constant |
| i18next, react-i18next | `i18next.init(`, `useTranslation(`, `/locales/<lng>/<ns>.json` requests | none |
| next-intl, Next.js i18n routing | `NEXT_LOCALE` cookie, `__NEXT_DATA__.locale`, middleware redirect | static export per locale |
| react-intl, FormatJS | `IntlProvider`, `formatMessage(`, ICU strings | precompiled messages (`@formatjs/cli compile --ast`) |
| vue-i18n, Nuxt i18n | `createI18n(`, `$t(`, `i18n_redirected` cookie | per-locale prerendered routes |
| LinguiJS | `i18n.activate(`, `@lingui/` | compiled catalogs per locale |
| None, server templates | no library call; text in the HTML | per-locale HTML |

## Graphs

- **How a locale is chosen** (`flowchart LR`, you draw it): the request through each source in
  the order the site checks them, ending in the locale and where the strings come from; dashed
  for a branch the run could not exercise. The deep dive's required graph.

  ```mermaid
  flowchart LR
      req["GET /"] --> path{"locale in path?"}
      path -->|"no prefix seen"| dflt["en: the only build"]
      path -.->|"never seen"| other["other locales"]
      dflt --> strings["strings compiled into main.js<br/>no bundle request"]
      dflt --> lang["html lang=en in served HTML"]
  ```

- **A sequence of the first load** (`sequenceDiagram`) when a redirect or a bundle request
  matters: GET `/`, 302 to `/fr/` with `Vary`, the HTML, the bundle fetched by the main script.

## Why this and not the alternatives

| Model | Proves it | Rules it out |
|---|---|---|
| Single language | one `lang`; no hreflang, switcher, locale route or bundle | a second locale anywhere (sitemap, hreflang, switcher) |
| Build per locale | locale folders with their own scripts; `<base href>` per locale; no bundle requests | translation requests after load |
| Runtime bundles | `bundle` items; a request triggered by the main script; a library `init` call | no bundle on any page |
| Server templates | text in the language in the served HTML; no bundle; no library call | `set_by_script`; bundles |
| Locale by address | `locale-route` items; hreflang to prefixed addresses | one address serving many languages |
| Locale by detection | a redirect with `Vary: Accept-Language`; a locale cookie | no redirect from the bare address |

## What it means

- **Cost per locale:** a build per locale multiplies build time and deploys but ships no
  translation requests; runtime bundles add a request (often render-blocking for text) per
  namespace and route.
- **Crawlers:** server-side `lang`, hreflang with `x-default` and self-references let engines
  serve the right language; script-set ones are invisible to crawlers without scripts.
- **Caching:** `Vary: Accept-Language` splits the edge cache per language; a locale in the path
  keeps one cache key per address.
- **What to copy or avoid,** for example "copy: locale in the path with hreflang in the served
  HTML; avoid: detecting the language by script after paint".

## Depth checklist

- [ ] Locales counted from every source (hreflang, switcher, routes, sitemap), with how a single
      locale was checked.
- [ ] Resolution: each source the site uses, in order, anchored; the ones it does not, checked.
- [ ] Strings: the model, with the marker that proves it; each library item checked with
      `inspect code` as use or merely shipped.
- [ ] Formats: `Intl` with the locale passed, or server-formatted text.
- [ ] Direction and font subsets.
- [ ] The locale flowchart; a why-not table with this site's markers in every row.

On angular.dev, for instance: one locale, `<html lang="en">` in the served HTML (E496); no
`content-language`, no `Vary: Accept-Language` (E497, E498), no hreflang (E499); the hint says
not shown to be multilingual (E495). No `Angular i18n` item: `inspect code main-QC4SN65M.js
--find '$localize'` finds Angular core's own `$localize.locale||` fallback (line 34) and
`@angular/localize` listed as API reference data (lines 2007 and 2697), neither of them use. The
strings are English, compiled into one build.

## The verdict

One line naming the locale mechanism, the string source and the formatting, for example "locale
in the path (`/fr-fr/`, 86 languages) chosen by redirect on Accept-Language; hreflang in the
server HTML; messages loaded as JSON bundles by i18next; browser `Intl` for prices", or "single
language (en); strings compiled into the build; the i18n library is shipped by the framework,
not used".
