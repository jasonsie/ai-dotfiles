# Design system

How the site is styled and what its visual language is made of: the CSS approach, design tokens,
colors, breakpoints, fonts, component libraries and icons. The evidence names things and counts
them; it never copies CSS. Token values, a stylesheet's text and the page's inline styles stay in
the private folder.

## The evidence

- `framework`: technologies the stack answer found in the UI frameworks, CSS frameworks and font
  scripts categories (Tailwind CSS, Bootstrap, a font loader), with version and confidence. Their
  signals are on the stack and hosting item of the same name.
- `css-approach`: how class names are written, from the rendered page:
  - `utility classes`: how many distinct class names are Tailwind-style utilities (`flex`,
    `px-4`, `md:px-8`, `w-[300px]`), their share of all class names, how many carry a variant
    prefix (`md:`, `hover:`) or an arbitrary value, and a few examples. It shows from 8 utility
    names at a quarter of all names.
  - `CSS modules`: hashed names such as `Button_primary__3xK2a` (webpack, Next.js) or
    `_primary_1x2y3_12` (Vite), grouped by shape, with examples.
  - `CSS-in-JS (Emotion | styled-components | JSS | styled-jsx | Stitches)`: class signatures
    (`css-1a2b3c4`, `sc-bdfBwQ`) and the style tags those libraries mark. Emotion in production
    inserts its rules through `insertRule`, so its `<style>` tags are empty; the class names
    still count.
  - `plain class names`: none of the above. Component-library classes do not count here.
- `component-library`: Material UI (`Mui*`), Chakra (`chakra-`), Ant Design (`ant-`), Mantine,
  Bootstrap (three or more of `btn`, `navbar`, `col-md-6`, `form-control`, and the like),
  Material Design Components, Angular Material, Element Plus, Vuetify, Quasar, PrimeReact and
  PrimeNG, Fluent UI, and the attribute markers of Radix UI, Headless UI and Reach UI, each with
  its marker count and examples. Most-marked first.
- `token`: CSS custom properties. `custom properties` gives the distinct tokens and
  declarations, how many are read by a `var()`, `framework-internal` (Tailwind's `--tw-*`, which
  are plumbing, not tokens), `undeclared-uses`, the number of token groups, and `themes`: the
  scopes that redefine tokens (a `[data-theme="dark"]` selector, a `prefers-color-scheme` query).
  Then one item per group (`--color-*`, `--space-*`), largest first, 12 at most, with up to 12
  names and how many are used.
- `palette`: distinct colors across the stylesheets, equal colors written differently counted
  once, the notations used (hex, rgb, hsl, lab, oklch), how many sit in custom properties, and
  the five most used. A large palette beside few tokens means colors are written in place.
- `breakpoints`: the widths media queries switch at, as pixels (em and rem converted at 16),
  with min-width and max-width apart and the number of queries. `media-feature`: dark mode
  (`prefers-color-scheme`), `prefers-reduced-motion`, `prefers-contrast`, `forced-colors`,
  `hover`, `pointer`, `orientation`, `print` and container queries, each with a rule count.
- `font`: each `@font-face` family with its faces, weights, formats, `font-display`, subset
  count (`unicode-range`), the font files the page loaded, their bytes and where they came from
  (`first-party` or the host). `loaded: false` means no declared file was fetched on this load;
  `local` means the face only names fonts already on the device (a metrics fallback).
- `font-stack`: the `font-family` values in use, most common first.
- `font-file`: font files the page loaded that no `@font-face` in the captured CSS names.
- `icon-set`: icon sets from class names (Font Awesome, Material Icons, Bootstrap Icons, Remix,
  Boxicons, Ionicons, Glyphicons, Lucide, Feather) and their icon font; inline SVG count; an SVG
  sprite's symbols and uses. Counts are the most on any one page.
- `stylesheets`: the stylesheet files, their bytes, and inline `<style>` blocks.

Only the stylesheets the HAR holds are read, plus inline blocks in the rendered page. A site
that builds its styles at run time (CSS-in-JS with `insertRule`) shows its markers but not its
tokens or colors; say so.

## Reading it

- **The approach first:** utility classes, CSS modules, CSS-in-JS or a component library, and
  whether they mix. Tailwind with Radix or Headless UI suggests a headless-component setup; a
  component library with Emotion classes is that library's own styling.
- **Tokens:** many groups with colors, spacing, type and radius suggest a real token system;
  tokens that only hold colors, or a palette far larger than its tokens, suggest ad-hoc styling.
  Dark mode shows as a theme and a `prefers-color-scheme` query.
- **Breakpoints:** a short, regular set (640, 768, 1024, 1280) is a framework's defaults; many
  odd widths are hand-written.
- **Type:** the families, how many weights and files, whether they come from the site's own
  host or a font service, and `font-display`. Variable fonts show as one file and a weight range.
- **Icons:** font, SVG sprite or inline SVG; an icon font that loads for a few icons is a
  weight cost worth naming.
- A table of the tokens by group helps; a diagram does not.

## The verdict

One line naming the approach, the library and the token system, for example "Tailwind utility
classes over Radix primitives; 300 tokens in 17 groups with a dark theme; Inter variable from
the site's own host; inline SVG icons".
