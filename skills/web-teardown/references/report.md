# The report

`report.md` in the report folder, beside `evidence.md` and `anatomy/`. Three parts, in this order:
summary, one section per question, appendix. The bar for every section: **a verdict without its
mechanism is not an answer.** "Prerendered, then hydrated" is a label; the answer is the first
file, the requests that follow and what asked for each, what the code does with them, and why the
site is this model and not the others. The model is the Rendering section in
[rendering.md](rendering.md) ("Worked example").

## Contents

- Summary
- Sections: the seven parts
- Anchors
- Appendix
- Evidence per page template
- Observed and inferred
- Done when

## 1. Summary, one screen

- **What the site is:** one or two sentences, from what its pages show.
- **Layer map:** a Mermaid `flowchart TB` from the browser out: browser, CDN or edge, app
  servers or static hosting, APIs, sign-in provider, third parties. Each node names its technology
  and one fact that proves it (`Fastly, edge SIN`); a layer without evidence says `unknown`. Draw a
  request edge only where the run saw a request; label it with what travels (`HTML, max-age=3600`).
  [graphs.md](graphs.md) has the template.
- **Verdicts:** a table with one row per question, in this order: stack and hosting, flows,
  authentication, rendering, API, routing, data flow, caching, security headers, SEO,
  internationalization, design system, accessibility. Columns: question, verdict (one line),
  basis (observed, inferred, or not covered yet), evidence ids.

## 2. Sections

One `##` section per question the evidence answers, in the summary's order. Each holds these
seven parts, as `###` headings, in this order. A part with nothing to say keeps its heading and
says why in one line.

1. **Verdict.** One or two sentences: the model, and the one fact that decides it.
2. **What happens, step by step.** The mechanism, as numbered steps or a table of requests, in
   the order the browser lives it. Every step carries an **anchor** (below). Quote short code or
   markup only to show the marker a step rests on, with its file and line.
3. **Graphs.** At least one per section; the question's reference names which. Reuse what the
   analyzer generated (copy the block, or link `anatomy/<page>/…`) and draw what only you can:
   the request path, the sequence, the states. Every graph has a one-line caption saying what to
   look at. [graphs.md](graphs.md) is the catalog.
4. **Why this and not the alternatives.** A table, one row per competing model the reference
   lists: model, what would show if it were this, what the site shows. Each cell names a marker,
   header, count or line, never an impression.
5. **What it means.** Short bullets: what it costs or buys (speed, bytes, freshness, risk), for
   whom (first visit, return visit, crawler, signed-in user), and what to copy or avoid.
6. **Evidence.** The E-numbers the section rests on, and the artifacts it read
   (`anatomy/p01/scripts.md`).
7. **Open points.** What the run could not see, and what would show it: a journey, a signed-in
   run, the extra checks, `inspect code`, or a fix to the tool.

A question the run has no evidence for gets a short section: the verdict "not covered", the
reason, and what would cover it. A question where the answer is "none" (no sign-in, no service
worker) still says how its absence was checked: which markers were looked for, on which pages.

## Anchors

An anchor ties a step to something a reader can open. Use the most specific one the run holds:

| Anchor | Form | Where it comes from |
|---|---|---|
| A line of the document | `/:106` `<adev-root ng-server-context="ssg">` | `anatomy/<page>/document.md`, `inspect anatomy` |
| A request | `GET /assets/others/versions.json` at 543 ms | `anatomy/<page>/timeline.md`, `inspect timeline` |
| A trigger | `dynamic import in /chunk-CLPOnGin.js:1 (inferred)` | the timeline's Trigger column, `inspect why <url>` |
| A line of a script | `main-QC4SN65M.js:2703` `transferCache:!1` | `anatomy/<page>/scripts.md`, `inspect code <script> --find <text>` |
| A header | `x-cache: HIT`, `cache-control: max-age=3600` | the document's first response, evidence items |
| A region | `adev-signals-demo`: client only, 856 new characters | `anatomy/<page>/diff.md`, `inspect diff` |
| An evidence item | E14 | `evidence.md` |

Research before writing: open the artifacts, follow each request you mention with `inspect why`,
and read each call you describe with `inspect code`. A step you could not anchor is marked
"inferred from …" or moves to open points.

## 3. Appendix

- **Templates:** one row per page template (`run.templates`): the template, its pages, and links
  to its four artifacts, `anatomy/<page>/document.md`, `scripts.md`, `diff.md` and
  `timeline.md`. Under the table, each template's waterfall (`gantt`) and request graph
  (`flowchart`) copied from its `timeline.md`, unless a section already shows them.
- **Files:** links to `evidence.md`, and to `openapi.yaml` when the run wrote one.
- **Run notes:** the run's name and date, its pages, signed in or not, extra checks on or off,
  traced or not (the timeline item's `traced` flag), and the tool versions with the fingerprints'
  commit, all from the evidence's `run` block.

## Evidence per page template

Pages of one kind of address are one template (`run.templates`; another host's kinds carry its
name). Items that repeat across its pages are one item: the reading most pages share, `pages`
(how many it was read on), `on` (which, when not all) and `differs` (the pages that read otherwise,
with what differs). An item with no `template` speaks for its own page only; a technology, library
or bundle filed once for the run is one of those. Explain the mechanism on the template's first
page, then say where the other templates differ.

## Observed and inferred

- **Observed:** the evidence shows it. Cite the ids inline: "HSTS with preload (E3)".
- **Inferred:** reasoned from evidence. Say so and name the basis: "inferred from E5 and E7".
  A trigger or a line the artifacts mark inferred stays inferred in the report.
- **Shipped is not switched on.** Code for a feature in a bundle (a usage mark, a provider's
  name) shows it can run, not that it does; say which marker in the HTML or the timeline shows
  it running.
- A claim the evidence does not hold stays out. Framework knowledge is a lead to check with
  `inspect`, not a finding. The evidence holds no secrets; quote nothing from the private folder
  that is not in it.
- Write in the language of the owner's request.

## Done when

- The summary has its layer-map graph and a verdict row per question.
- Every section has the seven parts; every step has an anchor or says inferred, from what.
- Every section has at least one graph, and every why-not table has a row per model its
  reference lists.
- The appendix links each template's artifacts.
