# web-teardown skill

A skill that takes a running website apart and explains how it is built: its flows,
authentication, rendering strategy, API design, routing, data flow and caching. A design in
progress, settled by interview one decision at a time; its spec is
[#143](https://github.com/jasonsie/ai-dotfiles/issues/143). Folded into `docs/how-it-works.md`
and deleted once built. The tool research behind
it is in [web-teardown-research.md](web-teardown-research.md). R1 to R20 below are the
decisions in the order they were made; a later one can amend an earlier one, and says so.

## Decisions

- **R1. Any site; a run observes unless the person asks for more.** A run sees what a normal
  visit loads and the flows the person clicks through, plus public discovery files: robots.txt,
  sitemap.xml, `/.well-known/*` and served source maps. The extra checks (schema request,
  API-doc addresses, crawl) run only when the person asks (R16 to R18, R20). Why: studying
  public sites is the main use, and a normal visit carries no more risk than browsing. Answers a
  run cannot observe are marked inferred. Rejected: owned or authorized sites only, behind a
  scope gate (rules out public sites). Amended by R17: the option chosen here first kept the
  extra checks to sites the person owns; R17 lets them run on any site.

- **R2. The first version answers thirteen questions.** Tech stack and hosting (framework, CDN, third-party
  services); flows (user journeys such as sign-in or search to cart, each mapped to its pages,
  requests and state changes); authentication; rendering, with hydration and page speed inside
  it; API design, with WebSockets and server-sent events inside it; routing; data flow, with
  state management inside it; caching, with service workers inside it; security headers; SEO;
  internationalization; design system; accessibility. Why: the person wants the whole picture
  of how a site is built, not a slice. Accepted cost: a bigger build and longer reports; under
  R1 the security-header and accessibility answers come from what the site serves, not from
  probing it. Rejected: the seven first named plus tech stack (leaves out SEO, i18n, design
  system, accessibility and security headers); the seven alone (rendering and caching would
  guess the framework and CDN); rendering, API and authentication first (partial reports until
  the rest lands).

- **R3. The person signs in; the agent watches.** For signed-in areas the run opens a visible
  browser with a fresh profile used only for that site, and records while the person signs in,
  so the sign-in flow itself is evidence. The agent never types or reads a password; the
  analyzer strips passwords, cookie values and tokens before anything is saved. The skill asks
  for a test account where the person has one. Why: the sign-in flow is part of the
  authentication answer, and MFA and CAPTCHAs stay with the person. Rejected: the person's
  everyday Chrome (the agent could reach every site they are signed into, and agent-browser
  enforces no domain fence in that mode); a password vault (passwords on disk, MFA still needs
  the person, automated logins can break a site's terms); public pages only (most of the
  authentication and data-flow answers unseen).

- **R4. agent-browser is the one driver.** One pinned version, called through the shell, so
  the same steps run in all four CLIs. It covers recorded traffic with response bodies, the
  JavaScript-off render check, cookies and storage, init scripts (to log client-side route
  changes), the React component tree and Suspense boundaries, page speed with hydration time,
  the axe accessibility audit (`a11y`), the requests each click causes, and a visible browser
  for the person's sign-in. Command syntax comes from its own skill, matched to the installed
  version (`agent-browser skills get core`); ours does not copy it. Why: twelve of the thirteen
  questions get observed evidence from one tool; SEO comes from the page's HTML, robots.txt and
  the sitemap. Accepted cost: a 0.x tool whose commands may change, so the pin moves on
  purpose. The spike (#145) found that its HAR carries no WebSocket frames (an init script
  records them instead), and that the React tree, Suspense boundaries and render counts work
  on a third-party production build, while render durations and hydration timing need a
  profiling build. Rejected: chrome-devtools CLI beside
  it (a second pin and an unproven attach to one browser, for Lighthouse scores and logpoints
  the questions do not need); chrome-devtools CLI alone (no HAR export, no click-to-requests
  capture, no React tree); our own Playwright driver (rebuilds the sign-in handoff, React
  inspection and accessibility audit agent-browser has).

- **R5. Search the served code always, read source maps when served, unpack on request.**
  Every run searches the JavaScript the site served (already in the recorded traffic) for
  library names, route tables and API paths, and reads source maps the site serves. Bundles are
  unpacked with wakaru only when the person asks a code-level question the traffic cannot
  answer. Recovered code stays in the private run folder; the report quotes short snippets
  only, each with its file and line. Why: the routing table, state store, token refresh and
  translation loading live in code, while unpacking is slow and puts the site's code on disk,
  which most runs do not need. Rejected: unpacking on every run (slow, more of the site's code
  kept each time); never reading code (those answers stay guesses); source maps only (code
  questions unanswered on most production sites, which serve none).

- **R6. Scripts gather facts; the agent judges.** Three stages:
  - **Capture.** A script runs the same baseline pass on each page the person names: a first
    load with traffic recorded, a second load (what is cached), a load with JavaScript off,
    cookies and storage, page speed, the accessibility audit, and the React tree when React is
    found. The agent drives the user journeys with the person, calling agent-browser directly.
  - **Analysis.** A Python analyzer, standard library only, turns the capture folder into
    numbered evidence per question (E1, E2…), already redacted; har-to-openapi turns the API
    calls into an OpenAPI file.
  - **Writing.** The agent writes the report from the evidence: an observed claim cites its
    evidence number, an inferred claim says what it rests on.

  Why: the facts come out the same every run and can be tested on saved captures, and the
  agent reads a compact evidence file instead of megabytes of traffic. The `onboard` skill's
  `facts.py` is the same split. Rejected: the agent doing everything (floods its context,
  answers vary, nothing to test); rules deciding the verdicts too (misjudge unusual sites,
  cannot explain, thirteen rule sets); the agent capturing without a script (a skipped second
  load or JavaScript-off load leaves that evidence missing).

- **R7. The report follows the person's questions.** A one-screen summary: what the site is,
  a layer map (browser, CDN, app servers, APIs, sign-in provider, third parties) and a table of
  thirteen one-line verdicts, each marked observed or inferred. Then thirteen sections in R2's
  order, each with its verdict, how it works, a Mermaid diagram where a sequence or flow helps
  (sign-in, journeys, data flow), the evidence numbers it rests on, and open points: what a run
  could not see and what would show it. An appendix links the OpenAPI file and the evidence
  file and holds the run notes (date, pages, signed in or not, any owned-site statement). Why:
  each section answers one of the person's questions on its own, and the summary gives the
  one-minute picture. Rejected: RADIO order like the `x-learn-study-sop` study notes (scatters
  the questions over five headings); both orders (the longest report, findings repeated); a
  summary-only brief (every detail asked for again).

- **R8. The run asks where the report goes; no answer means the current folder.** At its
  start a run asks for the report folder, showing the default: `./<skill>/<host>/<YYYY-MM-DD>/`
  under the folder the session runs in, holding `report.md`, `evidence.md` and `openapi.yaml`.
  With no answer, or nobody to ask, the default stands. Why: where a report belongs (a study
  project, a client repo, the vault) changes from run to run, and the person decides it.
  Accepted cost: one question per run; inside a repo the report lands as untracked files there.
  Rejected as the default: a fixed `~/Documents/<skill>/` folder (one place, but away from the
  work); a folder in the vault (a per-site report is not an atomic note, and vault-lint and
  vault-index would treat it as one). Either stays one answer away.

- **R9. Private run data lives in one private folder, briefly.** Raw traffic, screenshots,
  recovered code and the run's browser profile go in `~/.local/state/<skill>/runs/<host>-<date>/`,
  readable only by the person. The browser session is deleted when the run ends, so the next
  run signs in again. Raw traffic, screenshots and recovered code stay 14 days, for follow-up
  questions and for re-running a newer analyzer, then the next run's sweep deletes them. Why:
  the raw capture holds cookies, form bodies and the site's code, so it stays out of the report
  folder (a repo or iCloud, R8) and off any synced disk, yet follow-ups within two weeks need no
  new capture. The person also wants one way to delete it all: under discussion. Rejected:
  deleting everything at the end of each run (every follow-up recaptures the site); keeping
  everything until deleted by hand (live logins and site code pile up); keeping the session 14
  days too (a working login on disk for two weeks).

- **R10. Delete it all: one folder, three levels, a preview first.** Everything private lives
  under `~/.local/state/<skill>/`: every agent-browser call the skill makes points the browser
  profile (`--profile <path>`), sockets (`AGENT_BROWSER_SOCKET_DIR`), downloads
  (`AGENT_BROWSER_DOWNLOAD_PATH`) and flows (`AGENT_BROWSER_FLOWS_DIR`) into the run's folder,
  so nothing lands in `~/.agent-browser/`. One script command has three levels:
  - **end of run**, automatic: close the browser, delete the profile;
  - **sweep**, automatic at each run's start: delete run folders older than 14 days;
  - **wipe**, when the person asks ("delete it all", or one site): close every browser the skill
    started, then delete the folder, or that site's runs.

  Wipe first lists what it will delete (runs, sites, sizes) and deletes only after the person's
  OK. It never deletes a report folder; it lists the ones it knows. It says the CLI's own
  transcripts are beyond its reach. A test captures a local fixture site, wipes, then searches
  the folder, `~/.agent-browser/` and the temp folders for the fixture's host and finds
  nothing. Why: one folder makes "all" checkable, and a preview keeps a misread request from
  deleting two weeks of captures. Accepted cost: the redirection is rechecked whenever the
  agent-browser pin moves. Rejected: wipe deleting report folders too (they may sit in a repo
  or the vault, edited or committed); no preview (no undo for a misread request); documenting
  `rm -rf` and `close --all` instead (no preview, no per-site delete, nothing notices a write
  outside the folder).

- **R11. A skill in this repo, with a command on PATH.** `skills/<name>/` holds the skill and
  its scripts; its command is linked to `~/.local/bin/<name>` the way daily-log's is (one entry
  in `COMMANDS`, `lib/install/skills.py`), so the person can type `<name> wipe` in any
  terminal. Its tests live in `scripts/tests/`; `config/cloud.json` gets its reason and
  `which-skill` its row, beside `onboard`: onboard for a repo you have, this for a site you can
  only visit. Why: one pull request adds it to all four CLIs, with no release, pin or
  marketplace, and moving the agent-browser pin is a one-line change. Accepted cost: this repo
  grows a domain tool, installable only with ai-dotfiles; it can move to a plugin later.
  Rejected: a plugin in its own repo like web-clipper (a release and a pin bump per change, and
  the new repo needs `setup-agent-skills` before the spec goes on its tracker); no command on
  PATH (wiping from a terminal means a long path); `ai-dotfiles <name>` subcommands (ties a
  domain tool to the setup command's name).

- **R12. The skill's command owns its tools.** On first use, and whenever a pin changes, the
  command installs the pinned versions (agent-browser 0.45.0, har-to-openapi 3.0.1, wakaru
  1.17.0) into its own folder, `~/.local/share/<skill>/tools/`, with agent-browser's Chrome for
  Testing. The pins live in one file beside the scripts. Every agent-browser call goes through
  `<name> ab …`, which runs the pinned binary with R10's redirection set for the current run;
  where agent-browser's own skill says `agent-browser …`, the agent types `<name> ab …`. Why:
  every call hits the pinned version and carries the redirection, without the agent setting
  four values on each call. Accepted cost: a download on first run, and a thin wrapper.
  Rejected: global installs by hand (shared with other work, reinstalled by hand when a pin
  moves, redirection left to the agent); `npx` on every call (npm start-up on dozens of calls a
  run, and a wrapper still needed); a new ai-dotfiles install step (a whole installer step for
  one skill's tools).

- **R13. It is called `web-teardown`.** The skill folder `skills/web-teardown/`, the command
  `web-teardown`, its folders `~/.local/state/web-teardown/` and
  `~/.local/share/web-teardown/tools/`, and the default report folder
  `./web-teardown/<host>/<YYYY-MM-DD>/`. Why: a teardown takes a product apart to see how it is
  built, harmless and for learning, and the `web-` prefix keeps it from testing's teardown
  (cleanup after a test). Rejected: `reverse-web` (pulls toward security reverse engineering,
  where reverse-skill and js-reverse-mcp crack request signatures and get past bot detection,
  the probing R1 rules out); `site-anatomy` (names a thing, a weaker trigger than an action);
  `web-xray` (AWS X-Ray owns the word).

- **R14. An agent may start it unasked; two checkpoints come first.** It loads when the person
  asks how a site is built (its authentication, rendering, API, caching and the rest) or asks to
  delete teardown data. Before any browsing, the run's opening question (R8) waits for the
  person's answer, which is the go-ahead; on first use, the tool download (R12) says what it
  will fetch and waits for an OK. Why: questions like "how does this site do auth?" reach it
  without the person remembering a command, and nothing opens a browser before they answer.
  Accepted cost: a passing question may open the skill; the person declines the full run at the
  opening question. Rejected: only when typed (`disable-model-invocation`), since the person
  would have to remember the command, and Antigravity has no such switch anyway.

- **R15. Fingerprints name the stack; our markers explain the behavior.** webappanalyzer's
  fingerprints (GPL-3.0; the open continuation of Wappalyzer, private since August 2023) name
  technologies and versions. They are downloaded at a pinned commit into the tools folder on
  first use, like the tools in R12, and never committed to this repo. Our analyzer matches them
  against the capture: headers, cookie names, meta tags, script URLs, HTML, URLs, and JavaScript
  globals read once at capture time; the fingerprints' DOM rules are skipped. Our own markers
  answer what no fingerprint covers: rendering mode, hydration, route manifests, authentication
  flows. Why: the long tail (analytics, A/B testing, tag managers, chat widgets) and versions
  come from data others maintain. Accepted cost: a fingerprint matcher to write (regexes with
  version capture, implies and excludes). Rejected: our markers only (misses the long tail and
  most versions); wappalyzer-next as an outside tool (a second browser and visit per page, a
  Python install, an extension closed since 2023, cookies handed to it for signed-in pages).

- **R16. The first version ships all three extra checks.** One GraphQL schema request against
  an endpoint the capture saw; a check of the common API-doc addresses (`/openapi.json`,
  `/swagger.json`, `/api-docs`); an automatic same-site crawl, up to a page limit, for pages the
  person did not open. Why: the person wants the full picture from the first version. Rejected:
  leaving them for later (schemas and unvisited pages unseen); the schema and API-doc checks
  without the crawl. Where they may run is re-asked: the person does not recall agreeing to
  R1's owned-site rule, which closed R1's option text.

- **R17. The extra checks run on any site, without limits.** No owned-site statement is
  needed; the crawl does not obey robots.txt and takes no pauses. Why: the person wants the full
  picture of any site. Accepted risk, stated in both questions that led here: terms-of-service
  and legal exposure, rate limits, and the person's IP blocked by the sites crawled. Rejected:
  only sites the person owns or may test (other people's sites get no schema request and no
  crawl); any site with limits (robots.txt obeyed, one page at a time with a pause, a page
  limit). Getting around a login stays out of every run.

- **R18. The extra checks run only when the person asks.** The opening question (R8) also
  asks "run the extra checks?", default no. A passing question never starts a crawl, nor does a
  run with nobody to answer. Why: an agent may start the skill unasked (R14), and one passing
  question should not send a site a schema request, API-doc probes and a crawl. Accepted cost:
  the person says yes each time. Rejected: every run (passing questions crawl too); every run
  unless switched off (a run nobody answers takes the default and crawls).

- **R19. Our own link follower crawls, inside the run's browser.** It follows same-site links
  found on each rendered page, including links a single-page app adds after its JavaScript runs
  and routes in the framework's route manifest, opening them one after another in the run's
  signed-in browser. Every crawled page lands in the same capture, so it feeds all thirteen
  answers. Why: crawled pages become evidence, not just URLs, and signed-in pages need no
  cookies handed to another tool. Accepted cost: slower than a dedicated crawler, and we write
  the follower. Rejected: katana (its own requests, outside the capture; cookies handed over for
  signed-in pages; another program to download and pin); katana to discover and our follower to
  open (two crawlers, and katana still cannot see signed-in pages without the cookies).

- **R20. A crawl visits one page per kind of address, within a budget.** The follower groups
  addresses by pattern (numbers and slugs alike, so `/product/123` and `/product/456` are one
  kind) and opens one page of each kind. It stops when no new kind turns up, when the page budget
  is spent (50 by default, set at the opening question), or when the person says stop. A crawled
  page gets one recorded load; the full baseline pass stays for the pages the person names. Why:
  how a site is built shows in its kinds of pages, not their number, and a crawl has to end even
  without the polite limits R17 dropped. Accepted cost: differences between pages of one kind go
  unseen, and the grouping can misjudge an address. Rejected: a page budget alone (fifty product
  pages teach less than five kinds of page); a time budget (coverage depends on the site's
  speed); no end (a large site never finishes, and the capture grows without bound).

## Open

The design tree, in the order the interview settles it; each depends on the ones above it.

None: every branch is settled. The assumptions below wait for the person's confirmation.

## Assumed

- Getting around a login is never part of a run, on any site: a security test, not an
  architecture question (R1, R17).
- No stealth: the browser does not hide that it is automated, and no CAPTCHA solver runs. When a
  site blocks the browser, the person clears the challenge in the visible browser, or the run
  records the block (R3, R17).
- When a GraphQL endpoint answers the schema request with introspection off, the run records
  that; it does not guess the schema field by field (R16).
- The opening question asks, in one message with the defaults shown: the report folder (R8),
  the pages and journeys (default: the address given, no journeys), whether to sign in (R3),
  whether to run the extra checks (R18) and the crawl budget (R20).
- The crawl also takes addresses from sitemap.xml and robots.txt (R17, R19).
- Evidence records the shape of response bodies (key paths and types), not their values;
  har-to-openapi reads the redacted traffic and writes no example values (R3, R6).
- Each run's sweep also deletes any browser profile left by a run that did not end cleanly
  (R10).
- Pages load in a desktop-sized browser; the person can ask for a mobile pass.
- The report is written in the language of the person's request.
- Wipe leaves the tools folder; removing it is a command of its own (R10, R12).
- No `--allowed-domains`: it blocks requests to unlisted hosts, which would hide the CDNs,
  APIs and identity providers a run has to observe, and agent-browser refuses it beside a saved
  session (R1, R4).
- When the default report folder is inside a git repo, the start question says so. In a repo
  whose worktree flow is on, the guard stops the agent's write in the main checkout, as for any
  edit; the person then names another folder (R8).
- Page output reaches the agent wrapped by `--content-boundaries`, marked as untrusted page
  content, since a page can carry text written to steer an agent (R4).

- A cloud session cannot run it (no local browser; the Trusted network level refuses most
  hosts): a reason in `config/cloud.json`.
- `which-skill` routes it; `scripts/tests/test_which_skill.py` fails until it does.
