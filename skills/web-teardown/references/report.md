# The report

`report.md` in the report folder, beside `evidence.md`. Three parts, in this order.

## 1. Summary, one screen

- **What the site is:** one or two sentences, from what its pages show.
- **Layer map:** the layers the evidence shows, in a code block, from the browser out: browser,
  CDN, app servers, APIs, sign-in provider, third parties. Name a layer's technology only with
  evidence; mark the rest unknown.
- **Verdicts:** a table with one row per question, in this order: stack and hosting, flows,
  authentication, rendering, API, routing, data flow, caching, security headers, SEO,
  internationalization, design system, accessibility. Columns: question, verdict (one line),
  basis (observed, inferred, or not covered yet), evidence ids.

## 2. Sections

One `##` section per question the evidence answers, in the summary's order. Each holds:

- **Verdict:** one sentence.
- **How it works:** short paragraphs, and a Mermaid diagram where a sequence or a flow helps
  (a sign-in, a journey, data moving through the app).
- **Evidence:** the E-numbers the section rests on.
- **Open points:** what the run could not see, and what would show it.

## 3. Appendix

- **Files:** links to `evidence.md`, and to `openapi.yaml` when the run wrote one, both beside the report.
- **Run notes:** the run's name and date, its pages, signed in or not, extra checks on or off,
  and the tool versions with the fingerprints' commit, all from the evidence's `run` block.

## Evidence per page template

Pages of one kind of address are one template (`run.templates`; another host's kinds carry its name). Items that repeat across its pages
are one item: the reading most pages share, `pages` (how many it was read on), `on` (which, when not
all) and `differs` (the pages that read otherwise, with what differs). An item with no `template`
speaks for its own page only; a technology, library or bundle filed once for the run is one of those.

## Observed and inferred

- **Observed:** the evidence shows it. Cite the ids inline: "HSTS with preload (E3)".
- **Inferred:** reasoned from evidence. Say so and name the basis: "inferred from E5 and E7".
- A claim the evidence does not hold stays out. The evidence holds no secrets; quote nothing from
  the private folder that is not in it.
- Write in the language of the owner's request.
