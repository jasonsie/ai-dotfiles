# Design system

How the site is styled and what its visual language is made of: the CSS approach, the token layers
and how a theme switch reaches them, how components scope their styles, the type and spacing scales,
breakpoints, fonts, component libraries and icons. The evidence names things and counts them; it
never copies CSS. Token values, a stylesheet's text and the page's inline styles stay in the private
folder. It is the recipe for this deep dive and its verdict line ([report.md](report.md)).

## Contents

- The evidence
- Walkthrough
- Style scoping by framework
- Graphs
- Why this and not the alternatives
- What it means
- Depth checklist
- The verdict

## The evidence

- `framework`: UI frameworks, CSS frameworks and font scripts the stack answer found (Tailwind
  CSS, Bootstrap, a font loader), with version and confidence.
- `css-approach`: how class names are written, from the rendered page: `utility classes`
  (Tailwind-style, with their share, variant prefixes and arbitrary values), `CSS modules`
  (hashed names by shape), `CSS-in-JS (Emotion | styled-components | JSS | styled-jsx |
  Stitches)` (class signatures and marked style tags; Emotion's `insertRule` leaves its `<style>`
  tags empty), or `plain class names`.
- `component-library`: Material UI, Chakra, Ant Design, Mantine, Bootstrap, Material Design
  Components, Angular Material, Element Plus, Vuetify, Quasar, PrimeReact and PrimeNG, Fluent UI,
  and the attribute markers of Radix UI, Headless UI and Reach UI, with counts and examples.
- `token`: CSS custom properties. `custom properties` gives distinct tokens and declarations,
  how many a `var()` reads, `framework-internal` (`--tw-*`), `undeclared-uses`, the number of
  groups, and `themes`: the scopes that redefine tokens (`.dark`, `[data-theme="dark"]`, a
  `prefers-color-scheme` query). Then one item per group, largest first, 12 at most.
- `type-scale` (`font-size`) and `spacing-scale` (`spacing`: margins, paddings, gaps): the distinct
  lengths declarations set, directly or as tokens named for size or space, with the 12 most used;
  `fluid` counts `clamp()` and viewport sizes, `through-variables` the declarations that only read
  a token, and the spacing scale says how many uses sit on a 4 px and an 8 px grid.
- `palette`: distinct colors, notations (hex, rgb, hsl, lab, oklch), how many sit in tokens, and
  the five most used.
- `breakpoints`: the widths media queries switch at, min-width and max-width apart.
  `media-feature`: `prefers-color-scheme`, `prefers-reduced-motion`, `prefers-contrast`,
  `forced-colors`, `hover`, `pointer`, `print` and container queries, each with a rule count.
- `font`: each `@font-face` family: faces, weights, formats, `font-display`, subsets
  (`unicode-range`), files loaded, bytes, host. `font-stack`: the `font-family` values in use.
  `font-file`: font files no `@font-face` names.
- `icon-set`: icon sets from class names and their icon font; inline SVG count; sprite symbols.
- `stylesheets`: the stylesheet files, bytes, and inline `<style>` blocks.
- Artifacts: `anatomy/<page>/document.md`, the head in order (inline scripts with their purpose,
  inline styles with size and purpose, stylesheets and how they load) and the region tree with
  `_ngcontent`/`_nghost` (or `data-v-*`, `svelte-*`) counts per region; `inspect code` reads the
  page's inline scripts, inline `<style>` blocks and server markup (`/`), served scripts (component styles compiled into JS) and captured
  stylesheets (`inspect code styles-ABC.css --find font-size`).

Only the stylesheets the HAR holds are read, plus inline blocks in the rendered page. A site that
builds its styles at run time (CSS-in-JS with `insertRule`) shows its markers but not its tokens
or colors; say so.

## Walkthrough

Follow a style from its token to a component on screen, then a theme switch through the same
path. Every fact gets its anchor ([report.md](report.md), "Anchors").

1. **How styles arrive.** `inspect anatomy <page>`, "loading, in document order". List each
   stylesheet and inline style with its job: render-blocking CSS, critical CSS inlined by a tool
   (Beasties, formerly Critters; `media="print"` swapped to `all` with a `noscript` fallback),
   component styles the server rendered into `<style>` tags, a font service's stylesheet. Give
   sizes. This is the cost of the design system on the first paint.
2. **The token layers.** `token` items. Sort the groups into layers and say which reads which:
   - *reference* tokens: raw values with no meaning (`--blue-500`, `--symbolic-blue`, gradients);
   - *system* or *semantic* tokens: roles (`--page-background`, `--mat-sys-primary`,
     `--color-text`), each pointing at a reference token;
   - *component* tokens: one widget's knobs (`--mat-button-toggle-*`, `--_ng-progress-*`);
   - plumbing: framework internals (`--tw-*`) and a leading underscore (`--_x`), private by
     convention.
   Compare declared with used: a library's component tokens mostly declared and rarely used are
   that library's defaults, not the site's system. `undeclared-uses` are `var()` reads with no
   declaration in the captured CSS: set by script, by another stylesheet, or relying on the
   fallback. A palette far larger than its tokens means colors written in place.
3. **How a theme switch propagates.** `themes` lists the scopes that redefine tokens. Find what
   sets that scope, in order of time:
   - the server HTML's `<html class>` or `data-theme` (`document.md`, line 1 or 2);
   - an inline script in the head that runs before paint (`inspect anatomy` purpose column,
     then `inspect code / --find localStorage` or `--find matchMedia`): it reads the saved
     choice and the system preference and sets the class, so the first paint has the right theme
     with no flash;
   - the app's theme service after bootstrap (`inspect code <main> --find <class name>`): the
     toggle writes the class and the saved choice, and may listen to `matchMedia(...).addEventListener`
     for system changes.
   Then the cascade: the class changes which tokens are defined, every `var()` that reads them
   recomputes, and components repaint with no script per component. Say also how critical CSS
   copes: an inliner keeps only rules that match the server HTML, so a site may ship both theme
   classes on `<html>` for the inliner and let the script narrow them.
4. **Component styling.** `document.md`, region tree: the scoping attributes per region
   (`_ngcontent-ng-c…` and `_nghost-ng-c…` for Angular's emulated encapsulation, `data-v-…` for
   Vue scoped styles, `svelte-…` classes, hashed module names). Show one rule's shape with
   `inspect code <main> --find _nghost`: the compiler rewrites `.tag` to
   `.tag[_ngcontent-%COMP%]`, and at run time `%COMP%` becomes the component's id, so a rule only
   matches that component's elements. Name what pierces it: `::ng-deep`, a `:host-context(.dark)`
   theme hook, global stylesheets, and tokens, which inherit through every scope.
5. **Type and spacing scales.** `type-scale` and `spacing-scale` (from the captured stylesheets
   and inline blocks), `font-stack` (the families by role: body, headings, code, icons), `font`
   (weights per family and files), and tokens named for size or space (`--font-size-*`,
   `--space-*`, `--radius-*`). Read a step in place with `inspect code <stylesheet> --find
   font-size`; component styles compiled into scripts are not in the scales (`inspect code <main>
   --find font-size:`; a text may start with a dash, as in `--find --mat-sys`). Write the scale as
   a list of steps, and say whether it is regular (a ratio or a 4 or 8 px grid) or ad hoc.
6. **Breakpoints and media features.** The widths, with min and max pairs (`700px` and `701px`
   is one breakpoint written twice), container queries, and the user-preference features the site
   honours (`prefers-reduced-motion`, `forced-colors`, `prefers-color-scheme`) with rule counts.
7. **Icons and fonts.** `icon-set` and `font`: icon font (ligatures, where the icon's name is the
   element's text), SVG sprite or inline SVG; find the icon component with `inspect code <main>
   --find <icon class>` and say how it hides itself from screen readers (`aria-hidden`). Price
   the fonts: bytes per family, host, `font-display`, subsets loaded against declared.

## Style scoping by framework

| Framework | Marker in the HTML | Rewritten rule in the code |
|---|---|---|
| Angular, emulated (default) | `_ngcontent-ng-c123`, `_nghost-ng-c123` attributes | `.x[_ngcontent-%COMP%]`, `[_nghost-%COMP%]` in `styles:[…]` |
| Angular, ShadowDom | `<template shadowrootmode>` or a shadow root | `encapsulation:3` (`ViewEncapsulation.ShadowDom`) |
| Vue SFC scoped | `data-v-1a2b3c4d` attributes | `.x[data-v-1a2b3c4d]` |
| Svelte | `svelte-xyz123` classes | `.x.svelte-xyz123` |
| CSS modules | `Button_primary__3xK2a`, `_primary_1x2y3_12` | the class map exported from a module |
| CSS-in-JS | `css-1a2b3c`, `sc-bdfBwQ` | `insertRule` at run time; style objects in code |
| Web components | a shadow root per element | `adoptedStyleSheets`, `static styles = css\`…\`` |

## Graphs

- **From tokens to components and themes** (`flowchart LR`, you draw it): the theme source
  (saved choice, system preference) setting a class, the class redefining semantic tokens, those
  reading reference tokens, and components reading them through `var()`. The deep dive's required
  graph.

  ```mermaid
  flowchart LR
      ls["localStorage themePreference"] --> boot["inline script, head line 2"]
      mq["prefers-color-scheme"] --> boot
      boot -->|"before paint"| cls["html.docs-dark-mode"]
      svc["theme service, main.js:2007"] -->|"on toggle"| cls
      cls --> sem["semantic tokens<br/>--page-background"]
      sem --> ref["reference tokens<br/>--symbolic-*, gradients"]
      sem -->|"var()"| comp["components<br/>_ngcontent scoped"]
      mat["--mat-* component tokens"] -->|"var()"| comp
  ```

- **A sequence of the theme on first load** (`sequenceDiagram`): HTML with both classes, the
  inline script narrowing them, first paint, bootstrap, the service taking over the toggle.

  ```mermaid
  sequenceDiagram
      participant H as HTML parser
      participant S as Inline script
      participant A as Theme service
      H->>S: head line 2 runs
      S->>S: read themePreference, matchMedia
      S->>H: html class = docs-dark-mode
      Note over H: first paint in the right theme
      A->>A: bootstrap, loadThemePreference
      Note over A: toggle sets class and localStorage
  ```

- **A table of token groups by layer** (count, used): the clearest form for the tokens.

## Why this and not the alternatives

| Model | Proves it | Rules it out |
|---|---|---|
| Utility-first (Tailwind) | `utility classes` at a large share; `--tw-*` plumbing | plain class names with scoped attributes |
| Component library as the system | a `component-library` item with many markers; its tokens used | the library's tokens declared but rarely read |
| Own token system | semantic and reference groups, most tokens used, `themes` redefining them | colors mostly outside tokens; one group |
| Scoped component CSS | `_ngcontent`, `data-v-*`, `svelte-*` or module names per region | global classes only |
| CSS-in-JS at run time | Emotion or styled-components signatures; empty marked `<style>` tags | static stylesheets holding all rules |
| Theme by class or attribute | `themes` with `.dark` or `[data-theme]`; a script that sets it | only a `prefers-color-scheme` query |
| Theme by system preference only | `prefers-color-scheme` redefines tokens; no class, no toggle | a stored choice and a class |

## What it means

- **First paint:** the CSS on the critical path (inline critical CSS, render-blocking sheets,
  font stylesheets) in KB, and whether the theme is right on the first frame.
- **Consistency:** tokens used against colors in place; component tokens the site overrides.
- **Change cost:** a theme or brand change is one token layer when the layers are clean, and a
  hunt through components when colors are written in place.
- **Weight:** fonts and icon fonts in bytes, against how many glyphs or icons the page shows.
- **What to copy or avoid,** for example "copy: an inline head script that sets the theme class
  before paint; avoid: a 325 KB icon font for a dozen icons".

## Depth checklist

- [ ] How styles arrive, in head order, with sizes and the critical-CSS tool.
- [ ] Token groups sorted into layers, declared against used, undeclared uses explained.
- [ ] The theme switch from its source to the cascade, each step anchored (HTML line, inline
      script line, service line).
- [ ] Component scoping: the attribute, one rewritten rule, what pierces it.
- [ ] Type and spacing scales as steps, regular or ad hoc, or why the run cannot show them.
- [ ] Breakpoints deduplicated; user-preference features with counts.
- [ ] Icons and fonts: mechanism, accessibility of the icon component, bytes.
- [ ] The tokens-to-components flowchart; a why-not table with this site's markers.

On angular.dev, for instance: the served `<html>` carries both `docs-dark-mode` and
`docs-light-mode`, with a comment that this lets the critical-CSS inliner keep both themes' rules;
the head's inline script (`/:2`, lines 11–21 of `inspect code /`) clears the class and sets one
from `localStorage.themePreference` or `prefers-color-scheme` before paint; the theme service at
`main-QC4SN65M.js:2007` (`setThemeBodyClasses`) does the same on toggle. Themes redefine tokens
under `.docs-dark-mode` and `.docs-light-mode` (E527); 223 tokens in 26 groups, of which Angular
Material's `--mat-*` holds 84 with 13 used (E528); 34 of 58 colors are oklch (E540); scoping by
emulated encapsulation (`_ngcontent` 263 on `adev-root`); icons are the Material Symbols ligature
font, 325 KB (E549), drawn by a `docs-icon` component that sets `aria-hidden="true"`
(`main-QC4SN65M.js:761`); breakpoints at 700/701, 900/901, 1430/1431 px (E541).

## The verdict

One line naming the approach, the library and the token system, for example "Tailwind utility
classes over Radix primitives; 300 tokens in 17 groups with a dark theme; Inter variable from the
site's own host; inline SVG icons", or "scoped component CSS over Angular Material; own tokens in
oklch, themed by a class set before paint; Material Symbols icon font".
