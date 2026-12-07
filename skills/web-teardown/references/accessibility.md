# Accessibility

How well the site's pages work with assistive technology: what an automated audit flags, per
finding the element, the cause and the fix; and the paths a keyboard user and a screen-reader
user take through each page template. An automated audit finds roughly a third of real
problems; say so in the answer, and treat a clean audit as a floor, not a pass. It is the
recipe for this deep dive and its verdict line ([report.md](report.md)).

## Contents

- The evidence
- Walkthrough
- Rules and their usual causes
- Graphs
- Why this and not the alternatives
- What it means
- Depth checklist
- The verdict

## The evidence

- `audit` (per page template): axe's counts (rules violated, passed, undecided, inapplicable)
  and its version. axe runs on the **rendered** page after load: it sees client-only regions, not
  the served HTML a page shows before scripts run.
- `violation`: each rule the page breaks, with its impact (`minor`, `moderate`, `serious`,
  `critical`) and how many elements it flags. `inspect a11y <page>` shows each rule's elements,
  by selector and failure summary, redacted; their markup stays in the private folder, and on a
  signed-in run nothing of them shows, since a selector can hold the person's own data.
- `by-impact`: the run's violated rules counted once each by impact, and apart from them the rules
  axe left undecided; each charted in `anatomy/accessibility.md`. Zero violated with a critical rule
  undecided is not a clean result: say both.
- `incomplete`: checks axe could not decide (often contrast over an image or gradient); a person
  has to look.
- `keyboard` (`tab order`, only after `capture --keyboard`): what held the focus after each of 40
  Tab presses on a freshly opened page: the elements in order (tag, type, role, id or class, else
  a link's address), how
  many can take focus, those `without-a-name` and those `not-visible`. A signed-in run keeps tag,
  type and role only.
- `focus-trap`: present when Tab stopped moving, or went round fewer elements than can take focus
  without passing the page itself; `in-a-dialog` marks a dialog, where holding the focus is right
  if Escape closes it. Absent means none within those presses.
- `structure`: landmarks (`header`, `nav`, `main`, `aside`, `footer`, or their roles), the
  heading outline with skipped levels marked, images without `alt`, the page language, and the
  ARIA roles beyond landmarks (`dialog`, `tab`, `menu`, …) with the count of `aria-*` attributes.
- Artifacts: `anatomy/<page>/document.md`, the region tree (components, landmarks, server text
  against rendered text) and `diff.md` (regions that exist only after scripts). `inspect code`
  finds a component's template, its roles, `tabindex` and key handlers in the served scripts.
- From design system: `media-feature` counts for `prefers-reduced-motion` and `forced-colors`,
  which show whether the site honours those settings.

## Walkthrough

Per template, on its first page; then say where the other templates differ (a merged item's
`differs`). Every fact gets its anchor ([report.md](report.md), "Anchors").

1. **The audit at a glance.** `audit` and `violation` items: a table of rule, impact, elements
   flagged, pages. Sort by impact. Say the audit's limits once: about a third of problems,
   nothing about focus order, live announcements or whether a name makes sense.
2. **Each finding: element, cause, fix.** For every violation, from the most serious:
   - *Element.* `inspect a11y <page>` lists the selectors axe flagged and why each fails (the two
     colors and their ratio, the missing attribute). Tie each selector to its component with the
     region tree (`document.md`) and `inspect diff`, and `inspect code <script> --find <component
     selector>` shows the template. On a signed-in run it refuses: locate the element from the
     rule, the region tree and the code, and mark it inferred, with what led there.
   - *Cause.* The mechanism, not the rule's title: which attribute is missing or wrong, which
     two colors meet, which scroll container has no `tabindex`. Use "Rules and their usual
     causes" below as the lead, and check it in the component's code.
   - *Fix.* One concrete change: the attribute to add, the token to darken, the element to wrap.
   - Note when a finding sits in a client-only region (`inspect diff`): it is the browser's page
     that fails, and a fix lives in the component, not the server template.
3. **The screen-reader path.** `structure`: landmarks in order, the heading outline (one `h1`,
   no skipped levels), the page language, images and their `alt`. Walk it as a screen reader's
   landmark and heading lists: what a user hears when they jump to `main`, then by headings.
   Name content outside every landmark (the `region` rule) and duplicate landmarks
   (`landmark-unique`, `landmark-no-duplicate-banner`). Check icon components hide their
   ligature text (`aria-hidden="true"` in their template) so "search" or "menu" is not read twice.
4. **The keyboard path.** What a Tab press meets, in order (the `tab order` and `focus-trap`
   items; with no keyboard pass, infer it and say so, or capture the page again with
   `--keyboard`): a skip link
   (`inspect code <main> --find "Skip to"`, and what it focuses), the navigation, the main
   content's links and controls, widgets. Per custom widget in `structure` roles (`tablist`,
   `menu`, `dialog`, `combobox`), find its key handling with `inspect code <script> --find
   keydown` or the component's template: arrow keys between tabs, Escape to close, focus moved
   into a dialog and returned after. Scrollable boxes need `tabindex="0"` to be reached
   (`scrollable-region-focusable`). Elements with `jsaction` or click handlers on non-buttons
   (`document.md` events) are candidates for mouse-only controls.
5. **Before scripts run.** `diff.md`: regions that exist only after scripts are absent for a
   user whose scripts are slow or off; event replay (`jsaction`) means early clicks are kept,
   but focus and announcements still wait for hydration.
6. **User settings.** `prefers-reduced-motion` and `forced-colors` rule counts (design system);
   contrast tokens in both themes when the site has a dark theme (the audit tested one).

## Rules and their usual causes

| Rule | Usual cause | Usual fix |
|---|---|---|
| `color-contrast` | a text color token too light on its background; syntax-highlighting themes (comments) | darken the token to 4.5:1 (3:1 for 24 px or 19 px bold) |
| `region` | a banner, progress bar or cookie popup outside every landmark | put it in `header`, `footer` or an `aside`/`role="region"` with a name |
| `scrollable-region-focusable` | `overflow: auto` on a code block or list with no focusable child | `tabindex="0"` and a name on the scroll container |
| `landmark-unique`, `landmark-no-duplicate-banner` | two `nav` or `header` landmarks without distinct names | `aria-label` each; one `header` at the top level |
| `landmark-one-main` | a layout that renders no `main` on a template | wrap the content in `main` |
| `heading-order` | a component that hard-codes `h3` under an `h1` | pass the level in, or use the next level |
| `nested-interactive` | a link or button inside another (a card that is a link holding a button) | one interactive element per target |
| `button-name`, `link-name` | an icon-only control | `aria-label`, or visually hidden text |
| `aria-prohibited-attr` | `aria-label` on a `div` or `span` with no role | give it a role or move the label |
| `label` | an input with a placeholder only | a `<label for>` or `aria-labelledby` |

## Graphs

- **Findings by impact** (`xychart-beta`): the deep dive's required graph. `anatomy/accessibility.md`
  charts rules per impact over the run; draw elements per impact yourself when they say more.

  ```mermaid
  xychart-beta
      title "angular.dev violations by impact, home page"
      x-axis [critical, serious, moderate, minor]
      y-axis "elements" 0 --> 8
      bar [0, 6, 3, 0]
  ```

- **The region tree with landmarks marked** (`flowchart TB`, trimmed from `document.md`): the
  landmarks as solid boxes, content outside every landmark flagged, client-only regions dashed.

  ```mermaid
  flowchart TB
      root["adev-root"] --> nav["nav landmark"]
      root --> main["main landmark<br/>adev-home"]
      root --> foot["footer landmark"]
      root --> prog["adev-progress-bar<br/>outside landmarks"]
      root --> pop["docs-cookie-popup<br/>outside landmarks"]
      main --> demo["adev-signals-demo<br/>client only, code blocks"]
      classDef client stroke-dasharray: 5 5
      class prog,pop,demo client
  ```

- **The keyboard path** (`flowchart LR`) when a custom widget or a trap is the point: each Tab
  stop in order, the widget's arrow-key moves inside it.

## Why this and not the alternatives

One row per level of care. Fill the last column with this site's items.

| Model | Proves it | Rules it out |
|---|---|---|
| Built for assistive technology | few violations, none critical; one `main`, a `nav`, an outline from `h1`; a skip link; widgets with roles and key handlers | critical violations; no `main`; widgets with roles but no key handling |
| Mostly sound, gaps in parts | violations clustered in a few components (a demo, a popup, code blocks) | violations spread across every template |
| Overlay or after-the-fact fixes | an accessibility overlay script (accessiBe, UserWay) in the timeline | no such script |
| Not addressed | critical violations on every template; no landmarks; images without `alt` | sound structure |

## What it means

- **Who is blocked:** per serious or critical finding, which users (low vision, keyboard only,
  screen reader) and on which templates.
- **Where the fixes live:** one shared component or token fixes every page that uses it; name it.
- **Legal exposure:** WCAG 2.2 AA is the usual bar (EN 301 549, ADA cases); say which findings
  fail it, without claiming conformance either way.
- **What to copy or avoid,** for example "copy: a skip link that moves focus to the first
  heading; avoid: a code-highlighting theme whose comments fail contrast".

## Depth checklist

- [ ] The audit table by impact, with its limits stated.
- [ ] Every violation: element (from `inspect a11y`, or inferred with its route on a signed-in
      run), cause, fix.
- [ ] The screen-reader path: landmarks, outline, language, icon text hidden.
- [ ] The keyboard path: skip link, order, each custom widget's keys, scroll boxes.
- [ ] What is missing before scripts run, and what the user settings change.
- [ ] Findings-by-impact charts, violated and undecided; the region tree with landmarks; a why-not table with this site's
      items.

On angular.dev, for instance: the home page breaks three rules (E554): `color-contrast`, serious,
3 elements (E555); `scrollable-region-focusable`, serious, 3 (E557); `region`, moderate, 3 (E556);
32 contrast checks undecided (E558). Landmarks `nav`, `main`, `footer` (E559) with
`adev-progress-bar` and `docs-cookie-popup` outside them, both client-only (`inspect diff p01`);
the contrast and scroll findings sit in the code blocks of `adev-signals-demo`, a client-only
region, whose comments use the highlighting theme's grey (inferred from the region tree and the
rule). `/api` has no `main` landmark and a duplicate banner (E586, E587); a reference page nests
interactive controls (E597). A skip link, "Skip to main content", calls `focusFirstHeading()`
(`main-QC4SN65M.js:2703`).

## The verdict

One line that weighs the violations by impact against the structure and the paths, for example
"fair: serious contrast and scroll-focus failures confined to the home page's code demo; sound
landmarks and a skip link; `/api` lacks a `main`".
