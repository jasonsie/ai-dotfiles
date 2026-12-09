# The report

`report.md` in the report folder, beside `evidence.md`, `anatomy/` and `design/`. It reads as a
front-end system-design write-up run in reverse (**reverse RADIO**): the RADIO framework
(Requirements, Architecture, Data model, Interface, Optimizations) normally goes from a brief to a
design; a teardown goes from the running site back to the requirements and decisions that explain
it. The bar: a reader sets it beside a GreatFrontEnd write-up such as "Pinterest" and finds the
same moves: the product, the one constraint that shapes it, each decision weighed against its
options, the contracts in tables, and depth only where the constraint bites.

Two bars hold everywhere. **A verdict without its mechanism is not an answer** (the deep dives
carry the mechanism). **Every fact names its source**: an E-number, a design-draft row, an anchor
or a D-number; what the run cannot show is said, as an open point, never filled from memory.
[report-skeleton.md](report-skeleton.md) holds parts 1 to 4 written against a real run.

## Contents

- The parts, in order
- The design draft
- 1. Product and scope
- 2. Requirements, reconstructed
- 3. Defining constraints
- 4. Key decisions
- 5. Architecture
- 6. Data model
- 7. Interface
- 8. Deep dives
- 9. Summary
- 10. References
- Appendix
- Deep-dive shape: the seven parts
- Anchors
- Observed, inferred, documented
- Evidence per page template
- What the contract takes from a playbook
- Done when

## The parts, in order

`#` title "How <host> is built", then a one-paragraph header (run name, date, pages, signed in or
not, extra checks, focus), then these `##` parts. Parts 1 to 7 are short: tables over prose, about
one screen each. The depth lives in part 8.

| # | Part | Holds | Length |
|---|---|---|---|
| 1 | Product and scope | what the product is, who uses it, its product type, the focus, what the run covered and left out | a paragraph and two tables |
| 2 | Requirements, reconstructed | functional (what a user can do) and non-functional (speed, crawlability, accessibility, languages, offline, security), with the run's numbers; a glossary | two tables, a short glossary |
| 3 | Defining constraints | the one or two forces that shape the design, from first principles, with a worked example from the site | a screen |
| 4 | Key decisions | per decision: the options, the choice, its basis, the trade-offs, the reason; an overall table | a block per decision, then a table |
| 5 | Architecture | a component diagram, server and edge to the client's parts, and each part's responsibility and implementing files | a graph and a table |
| 6 | Data model | an entity table and the client store's shape | a table and a graph |
| 7 | Interface | the endpoints in tables, the live channels, a link to `openapi.yaml` | a table set per endpoint |
| 8 | Deep dives | four to six, ranked, each in the seven parts | the bulk of the report |
| 9 | Summary | one bold line per key decision, the defining constraint first | half a screen |
| 10 | References | the documented sources (D1, D2 …), grouped by topic, and the files | a list |
| — | Appendix | the evidence base (a verdict line per question), each template's artifacts, the run notes | tables |

Write in the survey order of the skill's step 6, which differs from the reading order: parts 1
to 3 first, then 4 to 7, then 8, then 9 last, since the summary restates decisions only part 4
settles.

## The design draft

`analyze` drafts the design per run. The Markdown sits in `design/` in the report folder; the same
as JSON in the run's private folder, read with `web-teardown inspect design [features|components|entities|product]`.
Every row cites evidence ids or an anchor; the draft holds names, shapes and counts, never values.

| File | Holds | Feeds |
|---|---|---|
| `design/product.md` | per product type (`content`, `feed`, `editor`, `commerce`, `dashboard`, `chat`, `media`, `booking`, `search`) the markers seen with their anchors, a score and a ranked guess (inferred); the focus | part 1, the playbook choice |
| `design/features.md` | what a user can do (a verb phrase), where (templates, pages), and its signals: forms by purpose, controls with accessible names, dialogs, menus, shortcuts, kinds of address, API calls, journey steps, live channels, a service worker, media, canvas, editable regions, infinite-scroll markers | part 2 (functional) |
| `design/components.md` | the page's parts per template: custom elements, framework component hosts, landmarks, repeated sibling structures; server-sent or not; hydration and defer markers; a component tree in Mermaid | part 5 |
| `design/entities.md` | the data the site moves: name, source, fields with types, where it is held, relationships, observed or inferred; an `erDiagram` | part 6 |

A repeated structure's count in `components.md` is one load's; how it changes is the `cards` flag of a
journey's `step` items. A `sign-in-wall` item limits coverage: name it in the coverage table.

The draft is a draft: confirm each row against its evidence, merge rows that name one thing,
drop rows its anchors do not hold, and say in the part what you changed. A run analyzed before the
draft existed has no `design/` folder: build the part from the evidence kinds its section names,
and say in the header that the draft was missing.

## 1. Product and scope

**Holds.** Two or three sentences: what the product is, who uses it, and what they come to do.
Then the product type, primary and any secondary ones (a docs site with search is `content` plus
`search`), each with the signals that decide it. Then the focus: what the owner most wants to
learn, or "none". Then a coverage table: area, covered or not, why, what would cover it.

**Sources.**

| Fact | From |
|---|---|
| what it is, who it is for | `seo` items: `title`, `description`, `open-graph`, `structured-data` types; `document.md` regions (landmarks, `h1`) |
| product type | `design/product.md` (ranked guess, inferred), confirmed against the playbook's signals |
| size of the product | `discovery` (sitemap address count, kinds), `address-kind` counts, `route-tree` |
| focus | the run block's `focus` (`start --focus`) |
| coverage | the run block: `pages` (`redirected` ones with their `final-address` item), `templates`, `signed_in`, `extra_checks`, `journeys`, each page's `problems`; the crawl item |

**When the run cannot show it.** Who uses the product is often a claim the pages make about
themselves; say "the site describes itself as …" and cite the tag. A product type whose score is
close to another's is named as a judgment, with both scores. Areas behind sign-in, journeys not
walked and checks not run go in the coverage table, not in silence.

## 2. Requirements, reconstructed

**Holds.** The models open with clarifying questions and their answers ("What devices will the
application be used on? Primarily desktop …"). Reverse them: each question a designer would have
asked, answered from the run.

- **Functional:** a table, one row per thing a user can do: requirement (a verb phrase), where
  (templates), signals, evidence. From `design/features.md`, grouped and trimmed to what the
  product type cares about.
- **Non-functional:** a table: quality, what the product type demands (from the playbook), what
  the run measured, evidence. Rows, each kept even when the answer is "none":

| Quality | Measured by |
|---|---|
| Speed | `vitals` (first and largest contentful paint, layout shift, time to first byte) per template, each paint time with its load (`first_load_*` against the reload); `timeline.md` "Bytes" (by type, by party; on a warm load, which came from the cache: say so beside any weight) and "Long tasks"; script sizes in `scripts.md` |
| Crawlability | `seo` `content` (server characters against rendered), `tag` items, `discovery` (robots.txt, sitemap) |
| Accessibility | `audit` and `by-impact`, `keyboard` (with `--keyboard`), `structure` |
| Languages | `lang`, `hreflang-set`, i18n `hint`, `Vary: Accept-Language` headers |
| Offline and return visits | `service-worker`, `second-load` |
| Security | `security-headers` (`header`, `isolation`, `sri`), authentication `session` and `csrf` |
| Freshness | `cache-policy` on the document and data, `last-modified` in `document.md` |

- **Glossary:** each term the later parts use that a reader might not know, one line each:
  the site's own nouns (a "pin", a "guide"), and the technical ones (prerendering, hydration).
  Define a term once here and keep that name for the whole report.

**When the run cannot show it.** A number the run does not record (interaction delay, hydration
time on a production build) says "not measured" and why. A requirement inferred from the product
type and not from a signal is marked inferred, with the playbook as its basis.

## 3. Defining constraints

**Holds.** The one or two forces that shape the design, the way "masonry is the defining
constraint" shapes Pinterest. For each: the force in one bold sentence; why it is hard, from first
principles (what the browser, the network or the crawler does that makes it hard); a worked example
from this site with its numbers ("1,636 addresses, each must arrive as readable HTML"); and the
decisions in part 4 it drives.

**Sources.** The primary type's playbook names the candidate constraints. The run decides which
apply and supplies the numbers: address counts, bytes, text ratios, counts of media or items per
page, live channels. A constraint the run gives no number for is a playbook claim; say so.

**When the run cannot show it.** If no candidate constraint fits, say so and name what does shape
the site from the evidence (one dominant cost in the bytes or the timeline). Never import a
constraint from the playbook without a signal from the run.

## 4. Key decisions

**Holds.** One block per decision: rendering model, single-page or multi-page app, data fetching,
state, styling, hosting, and the product type's own (from its playbook). Each block, as `###`:

1. **The question**, as the models phrase it: "Server rendering or client rendering?"
2. **Options:** a table, one row per option the playbook or the question's reference lists:
   option, what the capture would show if it were this, what this site shows. Cells name a marker,
   header, count or line.
3. **Chosen**, in a callout that states the choice and its basis in one or two sentences:

   ```markdown
   > [!NOTE]
   > **Chosen: static generation, then hydration.** Every page is a file built ahead of time
   > (`ng-server-context="ssg"`, E190); observed.
   ```

4. **Trade-offs:** what it buys and costs, for whom (first visit, return visit, crawler, signed-in
   user), with numbers.
5. **Reason:** why this choice fits the defining constraint, marked observed, documented (a D-number)
   or inferred.

Where the textbook answer differs from the site, set them side by side with **"In reality,
<host> …"**: the models write "In reality, Pinterest uses a hybrid strategy …" after the generic
option. State the textbook option first, then what the capture shows, with its evidence.

Close the part with an **overall approach** table: decision, choice, basis, evidence, deep dive
(the part 8 heading that explains it).

**Sources.**

| Decision | Evidence kinds | Artifacts and commands |
|---|---|---|
| Rendering | `render-context`, `text`, `marker`, `cache-hint`, rendering `hint`, `bootstrap`, `deferred`, `client-only` | `document.md` "Render context", `diff.md`, `inspect anatomy` |
| Single-page or multi-page | `route-definition`, `route`, `unknown-path`, `bootstrap` (router provider), journey `step-flow` (`navigation`) | `scripts.md` "Routes loaded on demand", `anatomy/routes.md` |
| Data fetching | `style`, `endpoint`, `hydration`, `client-cache`, `polling`, `channel` | `scripts.md` "Calls", `timeline.md` triggers, `inspect why` |
| State | `state-library`, `client-cache`, `storage`, `hydration` `holds` | `document.md` "Inline payloads", `inspect code` |
| Styling | `component-library`, `token`, `palette`, `stylesheets`, `font`, `icon-set` | `document.md` (style blocks, encapsulation attributes) |
| Hosting and edge | `hosting`, `technology`, `cdn`, `cache-policy`, `third-party`, `asset-host` | `document.md` "First response" |
| The type's own | what its playbook's "Decisions" lists for it | the options table's "Look in" column; the own dive's **Look in** |

**When the run cannot show it.** A decision with no evidence (state with no store found, data
fetching on a site with no calls) still gets its block: the options, and "the run shows none of
their markers", with where it looked. A decision that needs a journey or sign-in says which.

## 5. Architecture

**Holds.** A component diagram (a `flowchart` with subgraphs; [graphs.md](graphs.md), "Component
diagram"): the server and edge half (what the old layer map held: CDN, origin, API hosts, sign-in
provider, third parties) and the client half (the app shell, the store or services, the page parts).
Each node names its responsibility and one proof. Then a responsibilities table: component,
responsibility, implemented in (files and lines), sent by the server or client only, evidence.
Fold a part into its parent when the run shows no separate code for it, and say so, as Pinterest
folds the controller into the store.

**Sources.** `design/components.md` (parts, templates, server-sent, hydration and defer markers);
stack and hosting evidence for the server half; `anatomy/<page>/scripts.md` for implementing files
("Components it defines", "Routes loaded on demand", "Deferred blocks"); `document.md` "Body:
regions and components" for the region tree; `inspect diff` for client-only parts.

**When the run cannot show it.** The server's inside (services behind the API, databases) is not
observable: draw it as one dashed `unknown` box. A component found only in shipped code is
"ships", not "runs", until a page shows it.

## 6. Data model

**Holds.** An entity table with the models' columns plus two: entity, source (server, client,
storage, build), belongs to (the component or route that owns it), fields (names with types),
held in (store, transfer payload, storage key, memory cache), basis and evidence. Then the client
store's shape in a sentence or a small `erDiagram` ([graphs.md](graphs.md)), and how server data
reaches it (embedded in the HTML, fetched, both). Keep view state (scroll, layout, open dialogs)
apart from the server's data, as Pinterest keeps masonry positions apart from pins.

**Sources.** `design/entities.md` and its generated `erDiagram`; `endpoint` response shapes;
`graphql-operation` and `schema`; `hydration` (`top`, `holds`, `chars`); `state-library`,
`client-cache`, `storage` (keys and value shapes); `structured-data` types; `inspect code` for
where a store is filled.

**When the run cannot show it.** Fields come as names and types only; values never enter the
report. An entity known only from a payload's shape is inferred from that shape. With no API and no
payload (a static site), the data model is the content itself: say so in one line and model the
documents (page, section, version) from the routes and the files they fetch.

## 7. Interface

**Holds.** For each endpoint the site's own code calls, the models' table set:

- a field and value table: method, path, host, description, trigger (file and line), auth
  (credential headers by name), caching (`cache-control`, edge status), preflight;
- parameters: name, where (query, path, body), type;
- sample response: the response **shape** as the evidence gives it (`[{version: string, url:
  string}]`), never a recorded value;
- pagination: the convention seen, or none.

Then the live channels (WebSocket, event streams): what speaks over each, message types with
counts each way and their shapes. Then telemetry, apart from the API: the beacon hosts and counts.
Link `openapi.yaml` when the run wrote one, and the schema or API docs the extra checks found.

**Sources.** API evidence: `style`, `endpoint`, `error-shape`, `convention`, `graphql-operation`,
`trpc-procedure`, `grpc-web-method`, `websocket`, `event-stream`, `telemetry`, `api-path`;
extra checks only: `schema`, `api-docs`; `openapi.yaml`; `scripts.md` "Calls"; `inspect why <url>`
for each trigger.

**When the run cannot show it.** Calls behind sign-in or a journey the run did not take are open
points. `api-path` addresses found in code but never called are listed as "in the code, not seen
called". With the extra checks off, say that no schema or API-doc request was made.

## 8. Deep dives

**Holds.** An indexed list first, ranked, one line each: a link to the dive and why it ranks
("the defining constraint bites here"), as the models' deep-dive index does. Then four to six dives,
each a `###` with the seven parts below ("Deep-dive shape"). Rank by, in order:

1. the focus, when the owner named one: its dive comes first, and may narrow the others;
2. the primary type's playbook ranking;
3. where the defining constraint bites in this run's evidence (a dive with no evidence drops).

**Sources.** Each dive follows its question's reference: the thirteen references
([SKILL.md](../SKILL.md), "Deep dives") are the recipe for each question's deep dive and its
verdict line. A type's own dive with no reference (masonry layout, list virtualization) follows
its playbook's section for that dive, in the same seven parts.

**When the run cannot show it.** A dive the playbook ranks high but the run cannot support (a
journey not walked) stays in the index with "not covered: <what would cover it>", and the next one
in rank takes its place.

## 9. Summary

**Holds.** One bold line per key decision, the defining constraint first, each followed by one to
three sentences of mechanism and evidence, the way the models end: "**Masonry is the defining
constraint.** Pins must tile …". Then one closing line: where a reader should start. Written last,
from parts 3 and 4; it adds no fact those parts do not hold.

## 10. References

**Holds.** The documented sources the report cites, each by the D-number `web-teardown source add`
gave it (so numbers may skip), grouped by topic
under `###` headings (the site's engineering, its open source, the framework's docs), each with a
one-line lead-in saying what the group backs. Each entry: title, publisher, date, address,
retrieved date, and "for …": what it supports and which parts cite it. Take every field but the
parts from the run's `sources.json`; a field it leaves empty is written as "undated" or "untitled",
not filled from memory. Then the files: `evidence.md`,
`design/`, `anatomy/`, `openapi.yaml`.

**Sources.** The search described under "Observed, inferred, documented". With no source found,
the part says so in one line, with what was searched.

## Appendix

- **Evidence base:** a table, one row per question, in this order: stack and hosting, flows,
  authentication, rendering, API, routing, data flow, caching, security headers, SEO,
  internationalization, design system, accessibility. Columns: question, verdict line (as its
  reference's "The verdict" says), basis (observed, inferred, documented, not covered yet),
  evidence ids, deep dive (a link, or none). A question with no deep dive is answered here and
  only here.
- **Templates:** one row per page template (`run.templates`): the template, its kinds of address,
  its pages, and links to `anatomy/<page>/document.md`, `scripts.md`, `diff.md` and `timeline.md` of
  the first page of each of its kinds.
  Under the table, each template's waterfall and trimmed request graph from its first page's `timeline.md`,
  unless a dive shows them, each with a link to the full "Request graph" in that file.
- **Files:** links to `evidence.md`, `design/` and `openapi.yaml`.
- **Run notes:** the run's name and date, pages, signed in or not, extra checks, focus, traced or
  not (the timeline item's `traced` flag), tool versions and the fingerprints' commit, all from
  the evidence's `run` block.

## Deep-dive shape: the seven parts

Each dive holds these as `####` headings, in this order. A part with nothing to say keeps its
heading and says why in one line. The model is [rendering.md](rendering.md), "Worked example".

1. **Verdict.** One or two sentences: the model, and the one fact that decides it.
2. **What happens, step by step.** The mechanism, as numbered steps or a table of requests, in
   the order the browser lives it. Every step carries an **anchor** (below). Quote short code or
   markup only to show the marker a step rests on, with its file and line.
3. **Graphs.** At least one; the reference names which. Reuse what the analyzer generated and draw
   what only you can. Every graph has a one-line caption saying what to look at.
4. **Why this and not the alternatives.** A table, one row per competing model the reference
   lists: model, what would show if it were this, what the site shows.
5. **What it means.** Short bullets: what it costs or buys, for whom, and what to copy or avoid.
6. **Evidence.** The E-numbers, D-numbers and artifacts the dive rests on.
7. **Open points.** What the run could not see, and what would show it: a journey, a signed-in
   run, the extra checks, `inspect code`, or a fix to the tool.

A question where the answer is "none" (no sign-in, no service worker) is not a dive; its verdict
line says how the absence was checked: which markers, on which pages.

## Anchors

An anchor ties a step to something a reader can open. Use the most specific one the run holds:

| Anchor | Form | Where it comes from |
|---|---|---|
| A line of the document | `/:106` `<adev-root ng-server-context="ssg">` | `anatomy/<page>/document.md`, `inspect anatomy` |
| A request | `GET /assets/others/versions.json` at 543 ms | `anatomy/<page>/timeline.md`, `inspect timeline` |
| A trigger | `dynamic import in /chunk-CLPOnGin.js:1 (inferred)` | the timeline's Trigger column, `inspect why <url>` |
| A line of a script | `main-5NWSGJGG.js:2702` `getContent` | `anatomy/<page>/scripts.md`, `inspect code <script> --find <text>` |
| A header | `x-cache: HIT`, `cache-control: max-age=3600` | the document's first response, evidence items |
| A region | `docs-cookie-popup`: client only, 93 new characters | `anatomy/<page>/diff.md`, `inspect diff` |
| A draft row | `design/entities.md`, `Version` | `inspect design entities` |
| An evidence item | E14 | `evidence.md` |
| A source | D2 | part 10 |

Research before writing: open the artifacts, follow each request you mention with `inspect why`,
and read each call you describe with `inspect code`. A step you could not anchor is marked
"inferred from …" or moves to open points.

## Observed, inferred, documented

Every claim carries one of three bases.

- **Observed:** the evidence shows it. Cite the ids inline: "HSTS for a year (E697)".
- **Inferred:** reasoned from evidence. Name the basis: "inferred from E5 and E7". A trigger or
  a line the artifacts mark inferred stays inferred.
- **Documented:** a source the site's makers published says it: an engineering post, a talk, an
  open-source repository, public docs. Cite the D-number: "built with the Angular CLI's
  prerenderer (D1)".

**Shipped is not switched on.** Code in a bundle (a usage mark, a provider's name) shows a feature
can run, not that it does; say which marker in the HTML or the timeline shows it running.

**Looking for sources.** After `analyze`, before part 1: search for what the makers published
about this site, with the web search and fetch tools the CLI has, or `curl -sL <address>`. Search
by the site's public name and its framework; send no value from the run. Look in this order: the
site's own engineering blog and talks; a source repository it links (footer, `github.com` in
`api-path` or `third-party` items, source-map paths); the framework's showcase or case study; the
primary type's playbook ([playbooks/README.md](playbooks/README.md)) list of where makers publish.

**Recording a source.** `web-teardown source add <url> --supports <text>` (`--run <name>` after
`end`) fetches the page and records its title, publisher, publication date, retrieval time and what
it supports in the run's `sources.json`, and prints its D-number. Check the printed title: a
sign-in or error page is not the source. Adding an address again keeps its number and adds the new
text. A fetch that fails records nothing and says why; what could not be recorded is not cited.

**Never fetch the site under study.** No search, writer or subagent loads a page, asset or API of
it; the run holds what it showed. `source add` refuses the hosts of the run's own addresses, so a
post published on one of them cannot be cited: note it as an open point.

**Rules for a documented claim.**

- **Observed outranks documented.** Where a source and the capture disagree (a post says server
  rendering; the HTML says `ssg`), the report states the observation, cites both, and the clash
  becomes an open point. Older sources often describe a past design: give the date.
- **A source never stands in for evidence the run could have gathered.** If the capture can show
  it, inspect the capture.
- **A framework's docs explain a mechanism; they do not show the site uses it.** Angular's docs
  say what `ng-server-context="ssg"` means; the HTML shows the site has it. Cite the docs for the
  meaning, the evidence for the fact.
- **A source repository shows intent at a commit, not the deployed build.** Tie it to the capture
  through a shared marker (a version string, a component name in `scripts.md`); without one, it
  stays documented.
- Framework knowledge with no source and no evidence is a lead to check with `inspect`, not a
  finding. The evidence holds no secrets; quote nothing from the private folder that is not in
  it. Write in the language of the owner's request.

## Evidence per page template

Pages of one layout are one template (`run.templates`; `kinds` lists each kind of address in it
with its pages). The kinds on one host whose first pages match are one template: the same names of
containers near the top of the rendered body, and the same coarse content in one region of it. That
region is `<main>`; with no `<main>`, it is reached from the body by setting aside empty and
navigation-like blocks (sidebar, top bar, menu, the search box) while one wrapper is left. Read there:
fields (1-2, or 3 and more), articles (one or several), and a table or a set of repeated cards where
it is at least half of the region. Another host's kinds carry its name. A template is named by the
kind of its first captured page, with how many more kinds it holds. A kind is never split, and pages
with too few containers stay with their kind. The match is of structure alone, and a page captured
while it still showed a spinner or skeleton can match unlike routes, so before saying one component
serves a template of several kinds, compare them with `inspect anatomy <kind>` on each: every kind keeps the anatomy and timeline of its
own first page, in `anatomy/<that page>/`. `design/components.md`, and the product type's markers read
from it, take only the template's first page. Items that repeat across its pages are one item: the reading most pages share, `pages`
(how many it was read on), `on` (which, when not all) and `differs` (the pages that read otherwise,
with what differs). An item with no `template` speaks for its own page only; a technology, library
or bundle filed once for the run is one of those. Explain the mechanism on the template's first
page, then say where the other templates differ.

## What the contract takes from a playbook

Each `playbooks/<id>.md` (the index is [playbooks/README.md](playbooks/README.md)) serves this
contract. The report takes from it:

| Playbook gives | Report part | Used as |
|---|---|---|
| Signals that identify the type, matching `design/product.md`'s markers | 1 | the check on the draft's ranked guess |
| Its defining constraints, each with why it is hard and the run numbers that measure it | 3 | the candidates; the run picks and quantifies |
| The non-functional demands of the type | 2 | the "demands" column |
| Its decisions, each with options, and per option the capture markers that would show it | 4 | the options table and the "In reality" line |
| The architecture, data model and interface to expect | 5, 6, 7 | the comparison: an expected part the run lacks is a finding |
| Its deep dives ranked, each pointing to one of the thirteen references or to the type's own dive section, with what to look for in the capture | 8 | the ranking and, for the type's own dives, the recipe |
| Where makers of such products publish their designs | 10 | where to search for sources |

With a primary and a secondary type, take the primary's constraints and ranking, and add the
secondary's decisions and dives where the run shows its signals.

## Done when

- Parts 1 to 10 and the appendix are present, in order; parts 1 to 7 each fit about a screen.
- Part 1 names the product type with its signals, the focus, and a coverage table.
- Part 2 has a functional and a non-functional table, every row with evidence or "not measured".
- Part 3 names at most two constraints, each with a worked example and the run's numbers.
- Part 4 has a block per decision with options, a "Chosen" callout, trade-offs and a reason with
  its basis, and the overall approach table.
- Part 5 has the component diagram with responsibilities and files; part 6 the entity table; part
  7 a table set per endpoint and the channels, or "none" with where it looked.
- Part 8 has the ranked index and four to six dives, each with the seven parts, every step
  anchored or marked inferred, at least one graph, and a why-not table row per model its reference
  lists.
- Part 9 has a bold line per decision, the constraint first; part 10 lists every D-number cited.
- The appendix has a verdict line per question and links each template's artifacts.
- Every claim cites an E-number, an anchor, a draft row or a D-number, or is marked inferred with
  its basis; every clash between a source and the capture is an open point.
