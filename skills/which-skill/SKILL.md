---
name: which-skill
description: Pick the skill or flow for a task, the next step of one, or between two look-alike skills; marks the skills only the person can start. Use when unsure which skill fits, what comes next, or between phases of work.
---

# Which skill

You don't remember every skill, so ask. Before stating what a skill does or recommending
that a step be skipped, read that skill's `SKILL.md`: the summaries here are for
orientation only.

A skill marked *(you type)* is one you cannot load: only the person starts it. When it
fits, ask them to start it (`/<name>`) and say why in one line; don't do its job
yourself instead.

Matt Pocock's skills carry a `matt-` prefix here. In an install without agent-setup, and in a
cloud session, they keep their old names: drop the prefix. agent-setup installs `onboard` as
`affaan-m-onboard`.

## Find it by situation

| Situation | Skill |
|---|---|
| An idea or plan to sharpen, a repository under you | `matt-grill-with-docs` *(you type)* |
| The same, no repository, or the user says "grill me" | `matt-grilling` |
| A question needs a runnable answer (state model, logic, a UI to see) | `matt-prototype` |
| The work moves to another CLI, folder or person | `matt-handoff` *(you type)* |
| A sharpened idea to turn into a spec on the tracker | `matt-to-spec` *(you type)* |
| A spec to split into tickets | `matt-to-tickets` *(you type)* |
| One ticket or a small build, in this session | `matt-implement` *(you type)* |
| A whole spec on one integration branch | `matt-implement-spec` *(you type)* |
| Build or fix test-first | `matt-tdd` |
| Review a branch against standards and the spec | `matt-spec-review` |
| Write or update a PR body | `matt-pr` |
| Look back over a session, improve the environment | `matt-retro` *(you type)* |
| A correction or a setup from this session to keep as a rule or skill | `learn` *(you type)* |
| A repository you haven't worked in | `onboard` |
| A website you can only visit: how it is built | `web-teardown` |
| A diagram or chart from a description, for docs or decks | `diagram-design` |
| A diagram traced from a repository's code, or a map of its coupling | `archify` |
| A pull request or branch change explained with diagrams | `archify-pr` |
| Incoming issues to turn into briefs | `matt-triage` *(you type)* |
| Something broken, throwing, failing or slow | `matt-diagnosing-bugs` |
| Too big for one session; open decisions to map | `matt-wayfinder` *(you type)* |
| Survey the code for deeper modules | `matt-improve-codebase-architecture` *(you type)* |
| A topic to research from primary sources | `matt-research` |
| The answer is in someone else's head | `matt-to-questionnaire` *(you type)* |
| Steps only a human can take | `matt-wizard` |
| The person didn't follow the last message | `matt-wait-what` *(you type)* |
| Learn a concept over several sessions; one question about one source | `matt-teach` *(you type)*, `tutor` *(you type)* |
| A document for people (spec, update, plan, memo, release notes) | `house-style` |
| A style rule, or how a CLI is configured | `upstream-docs` |
| Add a source to the docs mirror | `collect-docs` *(you type)* |
| First run of the engineering skills in a repository | `matt-setup-agent-skills` *(you type)* |
| Turn a repo's worktree flow on or off | `worktree-flow` *(you type)* |
| A guard message, or naming work in a flow-on repo | `worktree-guard` |
| Ready to commit, or a commit was blocked | `small-commits` |
| Your work in a `worktree new` worktree is done and committed | `ship-pr` |
| The person reviewed it and said "approve", "land it" or "ship it" | `approve` |

The sections below give the order of the flows and each skill's place in them.

A **flow** is a path through the skills. Most work travels one **main flow**; four
**on-ramps** merge onto it. Everything else is standalone, repository setup, or a
vocabulary layer that runs underneath.

## Main flow: idea → ship

1. **`matt-grill-with-docs`** sharpens the idea by interview, one question at a time, and
   records terms in `GLOSSARY.md` and decisions as ADRs. Use it whenever a repository is
   under you. Without one, use **`matt-grilling`**: the same interview, leaving no docs.
2. **Can every question be settled in conversation?** If one needs a runnable answer (a
   state model, business logic, a UI you have to see), detour: **`matt-handoff`** out,
   **`matt-prototype`** the answer in its own directory, **`matt-handoff`** back what you learned.
3. **A multi-session build?**
   - **Yes:** **`matt-to-spec`** turns the thread into a spec on the issue tracker, and
     **`matt-to-tickets`** splits it into tracer-bullet tickets with blocking edges. Work them
     with **`matt-implement`**, one ticket per fresh session, or **`matt-implement-spec`** for the
     whole spec on one integration branch, with sub-agents across the ready frontier.
   - **No:** **`matt-implement`** here, in this session.

   Either way the code is built with **`matt-tdd`** (red, then green, one slice at a time) and
   reviewed with **`matt-spec-review`** on two separate axes, Standards and Spec. Each also
   works on its own. When the work goes up as a pull request, **`matt-pr`** writes the body.
4. **`matt-retro`** closes the loop: it looks back over the session and suggests changes to
   the environment (checks, coding standards, navigation pointers, steering files), not
   to the code.

Keep steps 1 to 3 in one context window until `matt-to-tickets` is done, so the spec and the
tickets build on the same thinking; each `matt-implement` then starts fresh from its ticket.

## On-ramps

- **New to a repository** → **`onboard`** writes `docs/onboarding.md` (goal, tech
  stack, folder structure, layer map and workflow graphs, conventions, common tasks,
  where to look) and a starter `AGENTS.md` when the repo has none, then asks for a
  folder, layer or workflow to dive into, or a task.
- **A website you can only visit** → **`web-teardown`** records what a browser sees and
  writes a report on how the site is built: stack, flows, authentication, rendering, API,
  routing, caching and the rest, each claim tied to numbered evidence.
- **Bugs and requests piling up** → **`matt-triage`** turns incoming issues into agent-ready
  briefs for `matt-implement`. Only for issues you didn't write: `matt-to-tickets` output is ready.
- **Something's broken** → **`matt-diagnosing-bugs`** builds a tight feedback loop first, then
  fixes with a regression test. Afterwards, `matt-retro` asks what would have prevented the
  bug; a missing seam is a job for `matt-improve-codebase-architecture`.
- **Too big for one session** (a greenfield project, a huge feature) → **`matt-wayfinder`**
  maps the open decisions as tickets on the tracker and resolves them one at a time. It
  decides, it doesn't build: once the way is clear, join the main flow at `matt-to-spec`.

## Codebase health

- **`matt-improve-codebase-architecture`** surveys the code for deepening opportunities and
  writes an HTML report; the candidate you pick is an idea for `matt-grill-with-docs`.

## Vocabulary underneath

Model-invoked references the skills above pull in. Reach for one directly when the words,
not the process, are the problem.

- **`matt-domain-modeling`**: the project's domain language (`GLOSSARY.md`) and its ADRs.
- **`matt-codebase-design`**: the deep-module vocabulary (module, interface, depth, seam,
  adapter) for designing a module's shape.
- **`matt-writing-for-agents`**: writing anything an agent reads: skills, `AGENTS.md`, docs
  reached by a pointer.

## Phase boundaries

Between two phases of work (grilling, building, review), choose in this order: continue;
clear the context; **`matt-handoff`** when the work moves to another CLI, folder or person; a
sub-agent for a tightly scoped task; compact. [PHASE-BOUNDARIES.md](PHASE-BOUNDARIES.md)
has the reasoning and each CLI's commands.

## Standalone

- **`matt-grilling`**: the interview by itself. `matt-grill-with-docs`, `matt-triage`, `matt-wayfinder` and
  `matt-improve-codebase-architecture` run it inside.
- **`matt-research`**: a background agent reads primary sources and leaves one cited
  Markdown file, to take into `matt-grill-with-docs`.
- **`matt-to-questionnaire`**: the answer is in someone else's head; it writes them a
  questionnaire to fill in.
- **`matt-wizard`**: steps only a human can take (credentials, a third-party dashboard, a
  one-off migration) as an interactive bash script.
- **`herdr`**: inside a Herdr pane, drive Herdr (split panes, run commands, start, prompt
  and wait on other agents) by loading the skill the installed `herdr` prints; in a
  flow-on repo each agent it spawns makes its own worktree.
- **`herdr-title`**: the label on each agent's row in Herdr's sidebar, type › status ›
  result (`execute › run`, `execute › wait › ask`), set by a hook at each prompt, turn end and
  dialog; the skill explains a label that is wrong or missing and where the words are listed.
- **`matt-wait-what`**: the last message didn't land; the agent re-pitches it plainly.
- **`matt-teach`**: learn a concept over several sessions in a workspace folder.
- **`tutor`**: one question about one source, taught in four moves (locate, gap, build,
  check) in plain words; reads a `matt-teach` workspace and today's day block when in reach,
  writes nothing.
- **`house-style`**: learn the company's document style from a sample: one template per
  document type, global, with per-project deltas; every CLI then writes documents in it.
- **`upstream-docs`**: look a rule up in the mirrored Google and Meta style guides,
  Google's code review guide, the docs-writing guides and the Claude Code, Codex, Pi,
  Antigravity, Gemini CLI and Copilot CLI docs: find a page, outline it, show one section.
- **`collect-docs`**: add a source to that mirror: survey an org, repository or docs site,
  write its entry in `config/upstream-docs.json`, sync and index it.
- **`portable-plugin`**: a plugin that runs in Claude Code, Codex, Pi and Antigravity from one
  repo: the rules its files follow, the check and the release; the ai-dotfiles installer
  places each plugin a person's `config.json` names.
- **`worktree-guard`**: in a repo switched on, each task works in its own worktree and
  an edit in the main checkout or another session's worktree is refused; the skill is how
  a session names its work, and `ai-dotfiles worktree` lists, archives and removes
  those worktrees.
- **`worktree-flow`**: the person's `/worktree-flow` toggles a repo's flow on or off, after
  their yes in a macOS dialog or at their terminal; the only way to flip it.
- **`small-commits`**: commit the way the hook accepts: under 300 changed lines, one
  concern, `type(scope): outcome` and the Why:, Scope:, Verified: trailers; the plan to
  show first, how to split, and what a block means.
- **`approve`**: once the user has reviewed PR n and said "approve <n>": `ai-dotfiles
  approve <n>` runs the git steps below in order, resumable, from any session. Run in the
  work's own worktree, it deletes that worktree last: only the archive tag is left.
- **`ship-pr`**: the agent's finish in a worktree `worktree new` made: `ai-dotfiles ship-pr` runs the
  repo's checks, pushes the work as `<type>/<slug>`, opens the PR, deletes the worktree.
- The git steps, each alone as `ai-dotfiles git <step>`: **`push-branch`** (to origin),
  **`open-pr`** (open or reuse), **`approve-pr`** (approve as the repo's cached reviewer
  account), **`archive-tag`** (`archive/<name>` at the tip before a branch goes; also
  worktree-guard's), **`merge-pr`** (merge commit), **`prune-branch`** (branch deleted
  locally and on origin; run in a linked worktree, the worktree too).

## Look-alikes

Another skill or command may sit beside one of these; which to take. When the other one
isn't there, the line still names the one to use.

- `matt-spec-review` checks the branch against the repo's standards and its spec; a CLI's own
  `code-review` hunts correctness bugs, and its `simplify` applies quality cleanups. A
  review for the person runs `matt-spec-review`.
- `learn` saves one lesson from the session as a rule or skill, written after the person's
  yes; `matt-retro` lists environment fixes by severity and writes nothing. Antigravity's built-in
  `/learn` shares the name.
- `matt-grilling` (and `matt-grill-with-docs`) over a host's `anthropic-skills:grill-me`: one
  question per message, each with a recommended answer, decisions recorded.
- `matt-research` over a host's `anthropic-skills:deep-research` when the findings should land
  as one cited Markdown file in the repo.
- `onboard` over a CLI's `init`: a full onboarding report and, only when missing, an
  `AGENTS.md`; this setup keeps instructions in `AGENTS.md`.
- `onboard` maps a repository you have; `web-teardown` takes apart a site you can only
  visit, from its traffic and pages.
- `diagram-design` draws from a description, in the person's brand; `archify` traces a
  repository's code, and `archify-pr` a branch's diff. zkfy's diagram agent draws inside
  vault notes.
- A CLI's own `ship` is the person's to type. Your finish in a worktree is `ship-pr`; the
  person's "ship it" means `approve`.
- Plugins this setup installs: `zkfy:query` consults the person's CS knowledge vault before
  a design or debugging call; `web-clipper:web-clipper` clips a URL into that vault;
  `daily-log:daily-log` records finished work in the daily logger through its command, in
  the grammar learning-tutor writes too
  ([daily-log plugin](https://github.com/jasonsie/daily-log-plugin)).

## Repository setup

- **`matt-setup-agent-skills`**: run once per repository before the main flow: issue tracker,
  triage labels, domain-doc layout.
- **`matt-setup-pre-commit`**: Husky and lint-staged with formatting, type checks and tests
  on every commit.
- **`matt-migrate-to-shoehorn`**: replace type assertions in tests with
  @total-typescript/shoehorn.

Adapted from `ask-matt` in mattpocock/skills (MIT License; see LICENSE here).
