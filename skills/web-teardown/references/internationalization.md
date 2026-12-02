# Internationalization

How the site serves more than one language: how it picks a locale, where the locale sits in the
address, how translations reach the page and how numbers and dates are formatted. A run asks the
site for one language, the browser's own; it never changes its language to compare. Every value
here is a name, a code, a count or a shape; translated text never enters the evidence.

## The evidence

- `hint` (`candidate-approach`): the signals added up, for you to confirm or overrule:
  `multilingual: locales by path; hreflang alternates; …` once a second locale shows; with signals
  but one locale, `not shown to be multilingual (one locale seen: en): …`; else `single language: …`.
- `lang`: `<html lang>` and `dir`, read from the server HTML and the rendered page. `set_by_script`
  means the server sent none or another and a script set it, so a crawler that runs no scripts
  sees the wrong language.
- `header`: `content-language`, `vary: accept-language` (the server varies its answer by the
  browser's language, so a CDN must key on it) and the `accept-language` the run sent, when the
  recording kept it.
- `meta`: `og:locale`, `og:locale:alternate` and a `content-language` meta tag.
- `hreflang`: each alternate, its address and where it was declared: `server html`,
  `rendered html` (added by a script) or `link header`. The `hreflang-set` item (`alternates`)
  counts them and flags `x_default`, `self_reference` (the page lists itself), and the codes only
  a script (`rendered_only`) or only a header (`header_only`) declares. A list over 12 gets that
  item and rows for the alternates that differ, not one row each. SEO reads the same links; here
  they answer "which languages and regions exist".
- `switcher`: the language links (an `hreflang` attribute) and the `<select>` of languages the
  page offers, with their count.
- `locale-route`: where the locale sits in addresses seen on the pages: `path` (`/fr/…`),
  `subdomain` (`fr.example.com`), `query` (`?lang=fr`) or `domain` (one domain per language, taken
  from hreflang). Flags list the locales (up to 20) and `locale_count`. A lone two-letter segment
  (`/my/account`) counts only when a page declares it as a language.
- `config` (`Next.js i18n routing`): the locales, default and namespaces in the page data Next.js
  renders.
- `bundle`: each translation file the page loaded, JSON from a locale folder (`/locales/`, `/i18n/`,
  `/translations/`) or named for a locale: its locale, namespace, key count, nesting depth, top-level
  group names and placeholder styles (`{{name}}` i18next style, ICU messages). A file whose keys are
  sentences (gettext style) shows `keys_are_text` and no group names.
- `library`: an i18n library found in the served code (i18next, react-i18next, react-intl, vue-i18n,
  next-intl, Angular `$localize`, LinguiJS) with its script and line, or a Localization technology
  the fingerprints matched.
- `intl-use`: each `Intl` API (`NumberFormat`, `DateTimeFormat`, `PluralRules`, …) and
  `toLocale*String` call in the served code: scripts and calls, and the currency codes passed to
  `NumberFormat`. The browser formats; no library is needed.
- `format`: currencies (`currency €`: the symbol before or after the amount, decimal and grouping
  separators, one sample with digits masked) and dates (ISO, month-first or day-first, with month
  names or numbers) in the text the page shows, plus the count of `<time>` elements.
- `detection`: `redirect on first load`, the move from the address the run asked for to a locale
  route (from the redirect the recording holds, else the address having changed), with its status,
  whether it carries `Vary: Accept-Language` and the language the browser sent. And `cookie <name>`
  for each cookie whose name says locale or language, with whether its value is a locale code,
  never the value.

## Reading it

- **How the locale is chosen.** A redirect with `Vary: Accept-Language` is detection by the
  browser's language; one with a locale cookie remembers the choice. The run sent one language, so
  say "redirects to the locale the browser asked for" and leave other languages as an open point: a
  second visit in another language would show it, and this run makes none.
- **Where the locale lives.** Path, subdomain, query or domain; a default locale served with no
  prefix shows as pages that have no locale item beside prefixed ones. `x-default` names the page
  that picks.
- **Server or browser.** `set_by_script`, `rendered_only` hreflang and bundles fetched after load
  say the language is set in the browser; hreflang and `lang` in the server HTML are what crawlers
  and no-JavaScript visitors get. Cross-check with the rendering answer.
- **Translations.** Bundles loaded at run time (with a library) against messages compiled into
  the code (no bundle, a library, large scripts) against server-rendered text (no bundle, no
  library). Bundles show only the languages loaded; the others exist if hreflang or the config say
  so. Counts differing between locales of one namespace point at missing translations.
- **Formats.** `Intl` use means locale-aware formatting by the browser; prices that follow the
  locale (symbol after the amount, comma as decimal) suggest the server formats them. Say which
  you saw.
- **Open points to name:** locale chosen by `localStorage` (the capture does not read it), detection
  by IP address or other languages, content that differs by locale beyond the page's own, right-to-left
  layouts, and anything behind a sign-in.

## The verdict

One line naming the locale mechanism, the language source and the formatting, for example "locale
in the path (`/fr-fr/`, 86 languages) chosen by redirect on Accept-Language; hreflang in the server
HTML; messages loaded as JSON bundles by i18next; browser `Intl` for prices".
