# Accessibility

How well the site's pages work with assistive technology, from an automated audit and the rendered
page's structure. An automated audit finds roughly a third of real problems; say so in the
section, and treat a clean audit as a floor, not a pass.

## The evidence

- `audit`: axe's counts for the page (rules violated, passed, undecided) and its version.
- `violation`: each rule the page breaks, with its impact (`minor`, `moderate`, `serious`,
  `critical`) and how many elements it flags. The elements themselves stay in the private
  folder: on a signed-in page they can hold the person's own data.
- `by-impact`: the run's violated rules counted once each by impact, charted in
  `anatomy/accessibility.md`.
- `incomplete`: checks axe could not decide; a person would have to look.
- `structure`: landmarks (`header`, `nav`, `main`, `aside`, `footer`, or their ARIA roles), the
  heading outline with skipped levels marked, images without `alt`, the page language, and the
  ARIA roles the page uses beyond landmarks (`dialog`, `tab`, `menu`, ...).

## Reading it

- **Critical and serious violations** come first: missing alternative text, form fields without
  labels, too little contrast, and keyboard traps block people outright.
- **Landmarks and headings** are how screen-reader users move around: one `main`, a `nav`, and an
  outline that starts at `h1` without skipping levels.
- **ARIA roles** show which widgets the site builds itself (dialogs, tabs, menus); each needs
  keyboard handling the audit cannot see. Name them as open points.
- **The page language** lets a screen reader pick its voice; a missing `lang` is a violation.

## The verdict

One line that weighs the violations by impact against the structure, for example "fair: two
serious contrast and alt-text violations; sound landmarks; one skipped heading level".
