# A portable helper: design record

Working record of the `grilling` interview that began on 2026-12-03, after an
`/improve-codebase-architecture` pass over this repo at 32ac989. Nothing is built. The interview
closed on 2026-12-04; Open says what follows. Once the work is built, this file is deleted, as
`self-describing-layout.md` D6 says of plans.

## Terms

The **helper** is this repo's installer once it can run on a machine that is not the owner's.
An **app** is one program the helper sets up: an agent CLI, Claude's desktop app, herdr, ghostty
or nvim. A **person's config** is the set of files that say what one person wants on their
machine. **Present** means the app is on the machine; **absent** means it is not.

## Requirements (user)

Each is the user's, from the request of 2026-12-03; a reading after it is the agent's.

- **R1. Config, not modules, and it follows the machine.** "we don't handle with modules but
  config that should be enable the installing env to catch up with if the app exists. If not, we
  report to the user." Reading: the helper sets up each app that is present and lists each one
  that is absent. It does not install apps.
- **R2. Offline.** "the whole processing should be off-line for some edge case". Reading: an
  install can finish with no network, once the download is on the machine.
- **R3. Scalable and readable.** "we also need to take scailability and readiability into
  consideration".
- **R4. Two commands.** "npx to download", then ".sh to install".
- **R5. The apps.** Agent tools for Claude Code, Claude Code desktop, Pi, Antigravity, Gemini,
  Codex and Copilot; herdr; ghostty; nvim.
- **R6. The references.** `reference/dotfiles` "is the similar example"; the other repos in
  `reference/` are "the required collection to build customized agent's skills".
- **R7. Breadth.** "We intend to cover all kinds of possibility in this design".
- **R8. A plugin stands on its own.** Said on 2026-12-03, before answering how the helper hands a
  plugin to a tool: "the principle is that the plugin (repo) is expected to be independent for
  not only the current project, but supporting all the other". Reading: a plugin's repo installs
  and works with this repo deleted, through each tool's own plugin manager and from its own
  releases; this helper is one of its users, and puts nothing into a plugin that only it reads.
- **R9. Config only; the app side is another repo's.** Said on 2026-12-04, with the answer on what
  offline covers: "the current app handle with the config only; for the app side, we could use
  another repo to handle with. And then integrate two of them in the future." Before it, under
  D41: "user should be responsible for their app-installation issue". Reading: this repo writes
  what the apps read (rules, settings keys, MCP entries, skills, commands, personas, hook entries,
  an app's own config file); it never installs an app, a runtime or a server's package, and does
  not make them run.
- **R10. One pipe, through pnpm (pnpm withdrawn).** Said on 2026-12-04, after the summary and the
  drawing of the expected output, correcting it: "We thought that the typing of 1. npx ai-dotfiles
  init 2. npx ai-dotfiles 3. ./install.sh is on the same pipe. In fact, we are expected to use
  pnpm to complete: 1. setting up of the config 2. installing some of the core code 3.
  dependencies of tools modules like skills, mcp... .etc". It replaces R4 ("npx to download", ".sh
  to install"). What it reopens (agent): D20 and D26 (two commands, the folder's `install.sh`),
  D34 (`npx` as the fetch node, `pack`), D36 (`config.lock.json`), D32 (no folder kept: pnpm keeps
  `node_modules/` and its store), D43 (where the core's running code lives), D15 (Python runs the
  pipe), and the line of R9, D44 and D50 where it says an MCP server's package is not ours. The
  summary's confirmation waits on these.
  Withdrawn by the user on 2026-12-04, in a new session, on the two next steps of Open (what
  "use pnpm" means, and the questions after it): "1., 2. forget about pnpm". The agent's
  reading, not yet confirmed: R4 stands again (`npx`, then the `.sh`); nothing above is
  reopened, so D15, D20, D26, D32, D34, D36 and D43 stand as written, and an MCP server's
  package stays the app side's (R9, D44, D50). What is left of R10 is its first sentence (one
  pipe, not three typed commands): see Open.

## Facts, 2026-12-03

Read from the code on `main` at 32ac989 by three subagents and checked in part by the agent. No
installer was run, so the first fact is a reading, not a reproduction.

- **"Is the app present?" is asked four ways in seven steps.** `instructions` and `skills` ask
  nothing and create `~/.claude`, `~/.codex` and `~/.pi`. `settings` (`settings.py:224`) and
  `hooks` (`hooks.py:243`) ask whether that folder exists. `mcp` (`mcp.py:68`) and `plugins`
  (`plugins.py:480`) ask whether the command is on PATH. `launchd` asks for `claude` on PATH. So
  an absent CLI would still get settings and hooks, and a dry run would show fewer changes than
  the run makes.
- **One CLI's facts sit in six homes:** `config/ai-clis.json`, `SUPPORTED` and `OVERRIDES` in
  `installer.py:35-36`, `lib/adapters/<cli>.py`, four classes in `plugins.py:129-457`, branches
  in `scripts/agent_hooks.py:168-263`, and `config/cli-settings.json`.
- **Only agent CLIs can be listed.** `installer.clis()` refuses an unknown id and requires
  `instructions`, `settings`, `mcp` and `skills`. No step places a file for another kind of app.
- **Gemini CLI and Antigravity share `~/.gemini/GEMINI.md`.** Two entries with that path would
  plan two changes to one file.
- **Every fetch is in the plugins step,** with no offline path: `git ls-remote`
  (`plugins.py:462`), two clones (`:552`, `:613`) and each CLI's plugin manager. A failure there
  stops the run before `hooks` and `launchd`. The MCP server starts through `npx -y`.
- **The repo has no version.** No `package.json`; 74 tags, all `archive/*`; every link names a
  git checkout; an update is a pull of `main`.
- **The owner's own things in the shipped config:** `jasonsie/zkfy` and `jasonsie/web-clipper`
  (`config/plugins.json`); model names (`config/cli-settings.json`); the journal folder
  `~/Documents/Claude/Projects/daily-logger` (`skills/daily-log/scripts/daily_log.py:38`,
  moved by `$DAILY_LOGGER_ROOT` or `--root`).
- **On this Mac, all ten apps are present.** `~/.config/nvim` is a folder with its own `.git`
  (LazyVim); `~/.config/herdr/config.toml` is written by herdr; Claude desktop's
  `claude_desktop_config.json` holds MCP servers and a credential in plain text.
- **`reference/dotfiles`** (nix-darwin and home-manager) installs apps and links a `home/` tree
  that mirrors `~`. It has no ghostty, Gemini, Copilot or Antigravity, detects no app, and has
  no offline path.
- **The four skill collections** in `reference/` are 6 MB without `.git`. 28 of this repo's
  skills come from `mattpocock/skills`, 1 from ECC, none from `agent-skills`. `reference/` is
  ignored by git, and the local `skill` clone lacks the commit `skills.lock` pins.

## Candidates

The review's seven, each a branch of this design. The report itself was a temporary file.

1. One presence module: asked once per run, before any write.
2. An app declares itself: one folder per app, a declaration and, where needed, an adapter.
3. One placements step: any declared file, by link or by key merge.
4. A source seam: a thing at its pin, from GitHub or from the downloaded bundle.
5. A run returns a report: records, not printed lines.
6. One answer to where the installed tree lives: a checkout or an unpacked release.
7. A platform seam for the schedule and the dialog: only if a second platform is chosen.

## Cross-check against `reference/`, 2026-12-03

Asked for by the user. Three subagents compared this repo's 49 skills and its tools with
`reference/skill` (mattpocock, at 5beb35b of 2026-10-19, not the pinned commit),
`reference/superpowers`, `reference/agent-skills` and `reference/dotfiles`. Long skill bodies
were read in part. `reference/everything_claude_code` left the shelf at 13:59 that day, so
`onboard`, adapted from ECC, has no source on the shelf and is counted as this repo's own.

- **A. 16 copies with nothing material changed** (changed lines against upstream in brackets):
  domain-modeling (+3/-11), grill-with-docs (+3/-1), handoff (+3/-1), pr (+3/-1), retro (+3/-1),
  to-spec (+4/-2), to-tickets (+4/-2), wait-what (+2/-0), wizard (+3/-1); and, with a fallback
  or a rename only, codebase-design (+8/-4), improve-codebase-architecture (+24/-19),
  prototype (+10/-1), research (+3/-1), spec-review (+7/-5; upstream calls it `code-review`,
  which is also a command of Claude Code), tdd (+5/-3), to-questionnaire (+3/-1).
- **B. 12 copies whose behaviour this repo changed:** grilling (one question per message),
  diagnosing-bugs, implement, implement-spec, migrate-to-shoehorn, setup-agent-skills,
  setup-pre-commit, teach, triage, wayfinder, which-skill (rewritten, +255/-108),
  writing-for-agents (+64/-3).
- **C. 21 of this repo's own, with no match in any reference:** the git bundle (push-branch,
  open-pr, approve-pr, archive-tag, merge-pr, prune-branch, approve, ship-pr), worktree-guard,
  worktree-flow, small-commits, herdr, herdr-title, daily-log, collect-docs, upstream-docs,
  portable-plugin, house-style, learn, tutor, onboard.
- **Tools.** No reference covers the commit gate, the worktree guard, the git steps, the cloud
  setup, the docs mirror or Pi's footer. Partly covered: herdr-title (a Pi terminal-title
  extension in `dotfiles`), the status line (seven lines of `jq` in `dotfiles`), the door
  (superpowers' session-start hook, wired per CLI), the installer (`home.nix` links;
  `skill/scripts/link-skills.sh`, which deletes a folder of the same name).
- **Twins.** superpowers or agent-skills has a skill for the same job as ours for tdd,
  diagnosing-bugs, grilling, implement, implement-spec, spec-review, to-spec, to-tickets,
  which-skill and ship-pr. Installed side by side, 17 pairs answer the same request.
- **What the references have and this repo lacks:** superpowers 3 skills
  (verification-before-completion, dispatching-parallel-agents, receiving-code-review);
  agent-skills 14 skills, 5 reviewer personas and 10 commands (accessibility, browser testing,
  CI, security, performance, observability, launch, deprecation, frontend, simplification);
  mattpocock 9 skills; `dotfiles` a herdr `config.toml`, an nvim tree of 9 files, a WezTerm
  config and Pi's Calm extension. No reference has a ghostty config.
- **Not portable as written:** 20 of the 21 in C name this repo's machinery (`ai-dotfiles`,
  worktree-guard, small-commits, the daily logger, Herdr, a second `gh` login, zkfy).

## Decisions

Each names who chose. A reason marked (agent) came with the agent's recommendation.

- **D1. The helper is for anyone, each with their own config.** Chosen by the user on
  2026-12-03, against the agent's recommendation (the owner's machines only). The cost was
  stated: a config format that stays stable, docs for strangers, and the owner's own things
  moved out of what ships. Rejected: the owner's machines only; the owner's config as a default
  preset.
- **D2. Model choices leave the shipped config.** The user, with D1: "let's rm 'model choices'".
  The agent's reading, not yet confirmed: seven `default` keys go from
  `config/cli-settings.json` (Claude's `model`, `effortLevel`, `advisorModel`; Codex's `model`,
  `model_reasoning_effort`; Pi's `defaultProvider`, `defaultModel`). The two
  `skip*PermissionPrompt` keys stay, since they record consent, not a model.

- **D3. daily-log is off until a person's config asks for it.** Chosen by the user on 2026-12-03,
  the agent's recommendation. With no entry there is no job and no `daily-log` command, and the
  report says `daily-log: off`. An entry names the journal folder; there is no default folder.
  Why (agent): the job runs every morning, spends the person's tokens through `claude -p`, and
  writes under `~/Documents/Claude/`. Cost: "a folder that exists is on" (rule 1 of
  `self-describing-layout.md` D3) gains an exception for a feature that needs an answer from the
  person. Rejected: on for everyone with a neutral folder; moved out into the owner's plugin.
  The user added: "it sounds like that we are trying to preserve the old skills", and asked for
  a cross-check of this repo's skills and tools against `reference/*` before anything is kept.

- **D4. The bigger picture: a small core, everything else a plugin.** The user on 2026-12-03, in
  place of an answer to "what is kept": "Majority of them is customized from the 'reference/*'
  actually, each repo stand for a new plug-in in this new structure. each repo shall be bypaseed
  the security check and then grilling to align with some customized content. Upon this
  structure, the extra tools should be bundled as the plugin based on the type of tools. Only
  some core tools remains in the ai-dotfile itself". The agent's reading, drawn below and not
  yet confirmed:
  - Each repo on the shelf becomes one plugin. It first passes a security review ("bypaseed"
    read as "passed through", not "skipped"), then a grilling of its own that settles what is
    customized. The customized content lives in that plugin, not in this repo.
  - This repo's own tools leave it, grouped into plugins by type.
  - This repo keeps only what every plugin needs.

  ```text
  ai-dotfiles, the core
    the installer        presence, placements, the report, the source seam (candidates 1, 3, 4, 5)
    apps/                one declaration per app (candidate 2)
    what hook tools share  the door, lib/adapters, shell_reader.py, agent_sessions.py
    the ai-dotfiles command, the plugin list, a person's config format

  plugins from the shelf, one repo each: security review, then a grilling
    skill          mattpocock's; the 28 skills adapted from it go back as that plugin's edits
    superpowers    15 skills and a session-start hook
    agent-skills   26 skills, 5 personas, 10 commands
    dotfiles       herdr and nvim config; it has no ghostty config and no plugin manifest

  plugins of this repo's own tools, by type (the agent's grouping, from what imports what)
    git-flow       the 8 git steps, worktree-guard, worktree-flow, small-commits
    herdr          herdr, herdr-title
    journal        daily-log and its 04:00 job (D3: listed in a person's config, or not there)
    docs           upstream-docs, collect-docs, the weekly mirror
    authoring      portable-plugin, house-style, learn, tutor, onboard, which-skill
    statusline     statusline.py, statusline.ts

  plugins already: zkfy, web-clipper
  ```

  Facts behind the grouping, read on 2026-12-03: `worktree_guard.py` imports `archive_tag`, and
  `ship_pr.py`, `prune_branch.py` and `worktree_flow.py` import `worktree_guard`, so they travel
  together. Every hook tool imports `agent_hooks`, `adapters` or `shell_reader`, and `day_pass.py`
  imports `agent_sessions`: a tool plugin needs the core at run time, where zkfy carries its own
  `hooks.json`, `mcp_config.json` and `extensions/`. The forks on the shelf are `sieener/*`;
  `config/plugins.json` names `jasonsie/*`. superpowers and agent-skills have a manifest per
  CLI, `skill` has Claude's and Pi's, `dotfiles` has none.
  This replaces the question "what is kept": groups A and B of the cross-check go to the
  `skill` plugin, group C splits into the tool plugins.

  **The six, listed** (asked for by the user on 2026-12-03, before deciding). Counted by a script
  over `main` at 32ac989; "needs" is a text search of the code, so it can over-report.

  | Plugin | Skills | Code | Asks of the core | Needs on the machine |
  |---|---|---|---|---|
  | `git-flow` | 11: the 8 git steps, worktree-guard, worktree-flow, small-commits | 12 files, 2,933 lines | hooks on all four CLIs (3 feature.json), 12 commands, `adapters`, `agent_hooks`, `shell_reader` | `gh`, a second `gh` login, `osascript`, `ps`, `fcntl` |
  | `herdr` | 2: herdr, herdr-title | 1 file, 580 lines, `labels.json` | hooks on Claude Code, Codex, Pi; `agent_hooks`, `agent_sessions` | Herdr, `claude -p` (Haiku) |
  | `journal` | 1: daily-log | 3 files, 836 lines | a scheduled job (`launchd.py` is an install step today), a command on PATH, `agent_sessions` | launchd, `claude -p`, a journal folder |
  | `docs` | 2: upstream-docs, collect-docs | 4 files, 1,153 lines; the mirror, 24 MB | nothing at run time; a weekly GitHub workflow | `gh`, `curl`, `pandoc` (sync only) |
  | `authoring` | 6: portable-plugin, house-style, learn, tutor, onboard, which-skill | 1 file, 936 lines (`onboard/facts.py`) | skill links only | nothing seen |
  | `statusline` | none | 2 files, 812 lines | two enforced settings keys, a Pi extension, the `statusline` command | nothing seen |

  What the list shows:
  - A plugin has to be able to declare seven things the core applies: skills, hooks through the
    door, commands under `ai-dotfiles`, a command on PATH, a scheduled job, a settings key, an
    extension file. Today only skills, hooks and commands are declared (`feature.json`).
  - Three plugins read another's content. `statusline` reads worktree-guard's records for the
    work name. `herdr-title`'s `labels.json` names skills of other plugins by name. `which-skill`
    routes across every plugin's skills, and comes from mattpocock's `ask-matt`.
  - `onboard` is adapted from ECC, which left the shelf; `which-skill` is in `skills.lock` too.
  - Almost every test is in `scripts/tests/` (11 files name `git-flow`'s code); they move with it.
  - `small-commits` alone runs in a cloud session; 15 of the 22 skills here are in
    `config/cloud.json`'s `local_only`.

- **D5. herdr, statusline and docs stay in the core; three tool plugins remain.** Chosen by the
  user on 2026-12-03, on the list under D4: "herdr, statusline and docs could be counted as core;
  no extra plugin needed." The agent's reading: `git-flow`, `journal` and `authoring` are the
  plugins of this repo's own tools, as listed; the user named no change to them. What follows
  (agent):
  - The core keeps 4 skills (herdr, herdr-title, upstream-docs, collect-docs), about 2,545 lines
    of the listed code and the 24 MB mirror, which then counts toward what `npx` downloads.
  - Two core features read a plugin's content: the status line reads worktree-guard's records
    (`git-flow`), and `labels.json` names skills of every plugin. Each has to work when that
    plugin is absent.
  - Under D1 a core feature reaches every person: the status line is an enforced settings key
    today, and it would replace a person's own. Open below.

- **D6. A plugin has the shape of `agent-skills`: concise, decoupled, a thin part per agent tool.**
  The user on 2026-12-03, in place of picking an option for "what a plugin is": "a plugin should
  be concised and decoupled while supporting the different need for agents IDE. 'agent-skills'
  is a proper example". What `reference/agent-skills` is, read that day:

  ```text
  skills/<name>/SKILL.md          the content, written once (26; 3 carry a small script)
  agents/  references/            5 personas; shared reference pages
  hooks/                          3 hook scripts with their docs; the plugin wires none of them
  plugin.json                     name and version, in a neutral schema
  .claude-plugin/  .codex-plugin/  .agents/plugins/      a manifest per tool, each pointing at ./skills
  .claude/commands/*.md  commands/*.toml  .gemini/commands/*.toml   10 commands, once per format
  .opencode/skills -> ../skills
  docs/<tool>-setup.md            one page per tool
  scripts/validate-*.js           checks that the versions and the command copies agree
  ```

  The agent's reading, not yet confirmed: a plugin is one content tree and one thin part per
  agent tool; it imports nothing from this repo; a checker in the plugin keeps the per-tool
  parts in step. The helper is one way to deliver it, not something it needs. Cost: what a tool
  needs in its own format exists once per format (10 commands, 3 times each, there).
  Against it today: `authoring` fits as it is. `journal`'s writer imports nothing, but
  `day_pass.py` imports `agent_sessions` and the job is an install step. `git-flow` imports
  `agent_hooks`, `adapters` and `shell_reader`, and its hooks run only through the door.
  `shell_reader.py` has two users, both in `git-flow`.

- **D7. `git-flow` stays in the core at this stage; how a plugin carries hook code is parked.**
  Chosen by the user on 2026-12-03: "Great question, let's handle it later. So, take 3 at this
  stage". Option 3 was: `git-flow` stays in the core beside herdr and the status line; whatever
  runs through the door is core, and a plugin is content. The cost was stated: the core grows by
  2,933 lines, and "only some core tools remain" (D4) gets weaker. Not rejected, parked: a
  written hook contract that the door wires; a plugin's own wiring per tool, as zkfy has.
  The agent's reading, not yet confirmed: `journal` follows the same rule at this stage, since
  `day_pass.py` imports `agent_sessions` and its job is an install step. It stays in the core,
  off until a person's config asks (D3). The picture at this stage:

  ```text
  core      the installer, apps/, the door and adapters,
            git-flow, herdr, statusline, docs, journal (off until asked)
  plugins   from the shelf: skill, superpowers, agent-skills, dotfiles
            this repo's own: authoring
            already: zkfy, web-clipper
  ```

- **D8. `journal` is a plugin; `dotfiles` is the template, not a plugin.** The user on 2026-12-03,
  correcting two of the agent's readings: "journal belongs to plugins; dotfiles is the template,
  but no need to plugin". So D7's reading of `journal` is wrong and dropped, and D4's line that
  made `dotfiles` a plugin is dropped. The agent's reading of "template": `reference/dotfiles`
  is the example this repo's own layout follows (R6: "the similar example"), such as its `home/`
  tree that mirrors `~` and its split of install from configure; nothing of it is installed.
  What follows (agent):
  - `journal` has to meet D6: `day_pass.py` imports `agent_sessions`, and the 04:00 job is an
    install step (`lib/install/launchd.py`). How a plugin gets a scheduled job and reads the
    session stores joins the question D7 parked.
  - The herdr, ghostty and nvim config come from no plugin: they are the core's `apps/` and a
    person's config.

  The picture now:

  ```text
  core      the installer, apps/, the door and adapters, git-flow, herdr, statusline, docs
  plugins   from the shelf: skill, superpowers, agent-skills
            this repo's own: authoring, journal
            already: zkfy, web-clipper
  template  dotfiles: read for the layout, not installed
  ```

- **D9. A plugin reaches a tool through that tool's own plugin manager, fed from the downloaded
  copy.** Chosen by the user on 2026-12-03 ("1"), the agent's recommendation, after R8. The
  helper runs each present tool's install command on the plugin's folder and reads the tool
  back; where a manager cannot take a folder (Gemini CLI and Copilot CLI, as far as their docs
  were read), the helper links the plugin's skills and the report says what was left out.
  Why (agent): it is the route any other user of the plugin takes (R8), so the result is the
  same; each tool loads the part written for it (D6); no network (R2). Conditions, stated with
  the choice: a spike first (one throwaway plugin, Claude Code, Codex, Pi and Antigravity, network
  off: install, read back, list the skills in a session, swap the folder, remove), and a tool
  that fails it drops to the skill links; a folder that stays put, since Claude Code and Pi read
  the plugin in place (candidate 6). A plugin's version stays its own release tag. Rejected: the
  helper links skills only (flat names, the per-tool parts unused, a result other users of the
  plugin do not get); the manager from GitHub as today (no offline install).

- **D10. A person's config is a folder of their own, in the shape of `reference/dotfiles`.** Chosen
  by the user on 2026-12-03 ("1"), the agent's recommendation. One file says what is on (apps,
  plugins and their versions, the journal folder, settings keys, MCP servers); a `home/` tree
  mirrors `~` for the files the person writes (ghostty, herdr and nvim config, their global
  rules, fanned out to each tool). The helper ships a starter copy and is pointed at the folder;
  a person may keep it in a repo of their own. The owner's is the first, and what is theirs in
  `config/` leaves this repo: the `on` switches, `global-agents.md`, `cli-settings.json`,
  `mcp-servers.json`, `plugins.json`. What stays the helper's: where each tool reads things,
  `cloud.json`, `upstream-docs.json`. This is what "dotfiles is the template" (D8) means for a
  person's folder too. Cost, stated: a config format to keep stable, and a starter to maintain.
  Rejected: one file in the home folder with no `home/` tree.

- **D11. `npx` fills one folder from `config.json`; the `.sh` reads only that folder.** Proposed by
  the user on 2026-12-03, in place of the agent's three options: "we could use npx to download
  the required file into a specific folder. Therefore, .sh could read files. Meanwhile, if
  off-line, we could also manually draw the required into this path to enable .sh to run.
  Finally, we could actually update the config.json for npx to install the different version".
  The agent answered yes: it fits R2 (the folder is filled by the network or by hand), R4 (two
  commands), R8 (a plugin keeps its own release tag) and D10 (`config.json` already names the
  versions). It replaces the agent's option 1, where one release carried fixed plugin copies.
  The details below are the agent's; the user accepted all four on 2026-12-03 ("1"). Turned
  down: the helper's version typed in the `npx` command, not named in `config.json`; one folder
  per item, overwritten on a change of version.

  ```text
  my-config/config.json      "helper": "1.4.0", "plugins": {"skill": "1.2.0", "journal": "0.3.0"}

  npx ai-dotfiles fetch --config ~/my-config      network; writes only the store
  ~/.local/share/ai-dotfiles/store/               the folder; it stays (D9)
    helper/1.4.0/
    plugins/skill/1.2.0/
    plugins/journal/0.3.0/
  .../store/helper/1.4.0/install.sh --config ~/my-config     no network; reads the store
  ```

  - One folder per item and version, so an old version stays beside a new one: a change of
    version is an edit of `config.json`, `npx`, then the `.sh`; going back is the same edit undone.
  - The `.sh` never fetches. What `config.json` names and the store lacks is a line in the
    report ("skill 1.2.0 is not in the store: run npx, or place it at <path>"), not a failure
    of the run.
  - Offline: copy the store from a machine that ran `npx`, or place an item by hand at its
    path. The `.sh` checks an item's own manifest says the version its folder says.
  - `config.json` names the helper's version too, so the folder of a person's config alone
    reproduces a machine.

- **D12. A plugin is a package `npx` can fetch.** The user on 2026-12-03, in place of an answer on
  where `npx` gets a plugin: "we shall enable plugins to fit into the format requirement of npx.
  Settle down this part ahead of your grilling question". Settled by the agent from npm 11.4.2's
  own pages and a dry run of `npm pack` on the forks (no script run, nothing written); the user
  has not yet confirmed the six rules.

  What npm asks: a package is a folder with a `package.json`; npm takes one by name and version
  from a registry, from a folder, from a `.tgz` file or URL, or from a repo
  (`github:owner/repo#ref`) (`using-npm/package-spec.md`). `npm pack <spec>` turns any of them
  into one `.tgz`.

  The format a plugin meets:
  1. `package.json` at its root, with `name` and `version`.
  2. That version is the one in its per-tool manifests; a check in the plugin holds them equal.
  3. The package carries every per-tool part. Folders that start with a dot are packed by
     default; a `files` list, if the plugin adds one, has to name them.
  4. Nothing runs at install: no `preinstall`, `install`, `postinstall` or `prepare` script is
     needed, and the fetch always passes `--ignore-scripts`.
  5. No `dependencies`: the store holds no `node_modules`. `devDependencies` are the plugin's own.
  6. No `bin`. Only the helper has one: it is what `npx` runs.

  How it is used: the helper's `bin` reads `config.json`, runs `npm pack <spec> --ignore-scripts`
  per item, unpacks the `.tgz` into the item's folder in the store (D11) and checks the name and
  version inside. By hand, offline: one `.tgz` per plugin and version, made by `npm pack` on any
  machine, placed in the store. `npm pack --json` gives a checksum per `.tgz`.

  Measured on the forks:

  | Plugin | `package.json` today | Dry run | To do |
  |---|---|---|---|
  | superpowers | name, version 7.0.0, a `pi` key | 238 files, 685 KB; 12 per-tool folders in | nothing; a `files` list would drop 69 test and 49 doc files |
  | skill | name, 1.3.1, `"private": true` | 188 files, 244 KB | nothing for a repo source; a registry needs `private` gone and a free name |
  | agent-skills | none | fails: `Could not read package.json` | add one; its `validate-versions.js` to cover it |
  | zkfy, web-clipper | none seen in the installed copy | not run | add one |
  | journal, authoring | new repos | | born with one |
  | the helper | none | | `package.json` with a `bin`, the fetch command |

  Not verified: whether npm needs `git` on the machine for a repo source (a registry source
  needs none). For the spike.

- **D13. A plugin's entry in `config.json` names a source and a version; the source is any npm
  spec, written as a repo by default.** Chosen by the user on 2026-12-03 ("1"), the agent's
  recommendation: `"skill": {"source": "github:sieener/skill", "version": "1.3.1"}`, or a
  registry name as the source. Why (agent): `npm pack` takes any spec, so one fetcher covers
  both; a plugin needs only a tag to be usable, and publishing to a registry stays its own
  choice (R8). Rejected: a registry name only (every plugin published first); a repo only (no
  registry mirror where the host is blocked). D12's six rules were on the page with this
  question and the user named no change to them.
  Small calls the agent made with it, to be corrected if wrong: the helper's own entry has the
  same shape; a repo source is fetched at the tag `v<version>` unless the entry names another
  (today's plugins use `<name>--v<version>`); the fetch writes the checksum `npm pack` reports
  beside each item in the store.

- **D14. The helper runs on macOS and Linux.** Chosen by the user on 2026-12-03 ("1"), the agent's
  recommendation. Windows is reported as unsupported; WSL counts as Linux. Why (agent): what
  stays in the core is already POSIX (links, `SIGALRM` in `lib/door.py:77`, `fcntl` in the guard
  and herdr-title), the tests run on Ubuntu in CI, and a cloud session runs the installer on a
  Linux VM; with `journal` a plugin (D8), the one Mac-only thing left in the core is the flow
  dialog (`worktree_flow.py:30`, `osascript`), which gets a terminal prompt as its Linux form.
  Cost, stated: that second dialog, a Linux run of the installer in CI, each app's paths checked
  on Linux. This is candidate 7, now real for the dialog; the schedule is `journal`'s own.
  Rejected: macOS only; Windows too (links become copies, the door's time limit and the
  guard's locks rewritten).

- **D15. The `.sh` runs on Python 3.11, as today.** Chosen by the user on 2026-12-03 ("2"), against
  the agent's recommendation (the floor lowered to 3.9, what a stock Mac has). A machine without
  3.11 gets a clear report line and nothing installed until the person installs Python. The
  `npx` fetch command is the helper's `bin`, run by Node. Kept by this choice: `tomllib`, the
  standard-library-only rule, one Python in CI. Rejected: 3.9 (a TOML reader shipped, no newer
  syntax in the core); Node (9,348 lines and their tests rewritten).

- **D16. A person's folder overrides what the machine has; the structure has to be readable enough
  to double-check and to customize.** The user on 2026-12-03, after asking the agent to restate
  its concern (a file the person wrote before the helper sits where the `.sh` wants its link):
  "Basically, we enable to override. But! we need to increase the readiability about 'this
  config structure' for user to double-check or even customized". The agent had recommended
  keeping the file and reporting it, with replacing as a flag. The agent's reading, not yet
  confirmed:
  - The file on the machine is replaced by the one in the person's folder. It is backed up
    first, as every write is today, and the report names the backup.
  - Today's stop ("Not created by this script; refusing to replace") goes for files under
    `home/`.
  - Readable means three things: the `home/` tree is the list of what gets placed, path for
    path, with nothing renamed or generated; what is not in the folder is never touched; and a
    plan shows each replacement before it happens.
  - It follows that the starter's `home/` ships empty: a sample ghostty config in it would
    replace a stranger's own on their first run.

- **D17. The person reads what will happen before it happens; no extra flag.** The user on
  2026-12-03, turning down the agent's `--yes` (and, before it, `--replace`): "we just need to
  clarification of reading for use ahead of execution. No extra flag should be provided." So the
  `.sh` gains no flag for this. The plan drawn under D16 is what the person reads, and it comes
  before any write. The agent kept `--dry-run` here as today's flag; D18 drops it.

- **D18. The `.sh` shows its plan, then waits for one key when a person is there; `--dry-run` goes.**
  Chosen by the user on 2026-12-03: "agree to Q12-1", and "--dry-run could be disposed also".
  When the run would replace a file that is not ours and a terminal is attached, it prints the
  plan and waits (Enter to go on, Ctrl-C to stop); with no terminal it never waits. No flag
  decides it. Rejected: printing the plan and running on; a plan only on request.
  What dropping `--dry-run` touches (agent): the `AGENTS.md` rule "previews with `--dry-run`"
  and its Verify line `install.sh --dry-run`, which `ship-pr` runs; the healthcheck, which
  counts a dry run's `N changes` (`scripts/healthcheck.sh:31`); the tests that use the flag.
  The agent's reading, not yet confirmed: the flag goes, planning without writing stays inside
  (the plan before the wait and `ai-dotfiles check` both need it), and `check` is the one
  read-only command.

- **D19. `init` fills a new person's folder from what their machine already has.** Chosen by the
  user on 2026-12-03 ("1"), the agent's recommendation. For each app that is present, `init`
  copies the files the person wrote into `home/` (ghostty's `config`, herdr's `config.toml`,
  their global rules) and writes a `config.json` that lists those apps and no plugins; an absent
  app is left out. The first run of the `.sh` then replaces each file with a link to its own
  content, so nothing on the machine changes and the person customizes from a working state
  (D16). It never copies a settings file or a file that holds credentials. Cost, stated: each
  app's declaration lists the files a person writes; an nvim folder that is its own repo is
  copied without its `.git`, the original kept in the backup. Rejected: an empty starter the
  person fills by hand.

- **D20. The two commands use the folder they are run in; the folder carries its own `install.sh`.**
  Chosen by the user on 2026-12-03 ("1"), the agent's recommendation, once the question was put
  in plainer words ("how do the commands know which folder is yours"). In a person's folder,
  `npx ai-dotfiles` reads `./config.json`, as npm reads `package.json`, and fills the store;
  `./install.sh`, a small file `init` writes beside `config.json`, runs the installer of the
  helper version `config.json` names, from the store, on that folder. No flag, no remembered
  path; the folder can be moved or cloned. It replaces `--config` in D11's drawing and follows
  the template, whose `rebuild.sh` is five lines that find their own place. Cost, stated: a copy
  of the small script in every person's folder, so it stays tiny and does not change. Rejected:
  a path `init` records once; one fixed place.

- **D21. `config.json` names the core's features, and the core is on by default.** The user on
  2026-12-03: "1.; and the core is enable in default". Option 1 was: nothing runs until
  `config.json` names it, with `init` writing the list empty. The second half changes that
  last part. The agent's reading, confirmed by the user that day ("yes, the first"): the rule stays one rule (a
  feature runs when `config.json` names it, and what is not named is not touched), and `init`
  writes the list with every core feature named, so a new person starts with the core on and
  turns one off by deleting its name. The plan shown before the run (D18) lists each feature
  that is on. Turned down: only the installer and the door on by default, features waiting to
  be named. Known and accepted with it: a new person's agents get the commit gate from the
  first run, until they delete its name.

- **D22. For agent tools, the core is the bridge: it adapts a plugin's content to each tool's
  format.** The user on 2026-12-03, in place of an answer on the security check: "when concerning
  to plugin agent's tools, this app will act like a docker to bridge the skill to be adapted to
  the different format of the ai agent IDE. In order to do that, the core should has 1. sync to
  the latest doc in schedule (achive by git action) 2. Ahead of accepting, system run the
  security check 3. Finally, with the latest doc, adapter to the different IDE".
  The agent's reading, which the user's next answer (D23) built on without change:
  - A plugin holds its content once. For each agent tool present, the core writes that content
    in the tool's own format (`lib/adapters`, one per tool, grown from the hook and install
    sides it has today to a plugin's content).
  - The docs mirror is what keeps the adapters right: the weekly workflow
    (`.github/workflows/sync-cli-docs.yml`) already reports changes that touch this setup. It
    mirrors Claude Code, Codex, Pi and Antigravity; Gemini CLI and Copilot CLI are to be added.
  - The system runs the security check when a plugin is accepted, before it enters the store.
    That answers the question the agent had asked: the check is the helper's, at every fetch.
  What it reopens (agent):
  - `docs/how-it-works.md` says "ai-dotfiles distributes; it never adapts content". D22 reverses
    that for format; a feature a tool lacks is still documented, not emulated.
  - D6 put a thin part per tool inside the plugin, and D9 handed that part to the tool's own
    plugin manager. If the core writes the per-tool form, a plugin needs neither.
  - R8: a plugin stands alone as content (a `skills/` folder any tool reads); its per-tool
    packaging would be the core's.
  - What D7 parked: a plugin could declare its hooks once and the core's adapters wire them.

- **D23. The core's adapters always write the per-tool form.** Chosen by the user on 2026-12-03
  ("1"), the agent's recommendation under D22. A plugin holds its content once; what it ships
  for one tool is ignored; no model takes part at install. Why (agent): one rule, the same
  result on every machine, offline. Cost, stated: the adapters have to cover everything wanted
  from a plugin, and superpowers' and agent-skills' own per-tool parts go unused. Rejected: the
  adapters only where a plugin lacks a part; a model adapting at install time.
  What this supersedes (agent):
  - **D9** (each tool's own plugin manager, fed from the folder). The core places the content
    itself, as `lib/install/skills.py` does today. The D9 spike is not needed; its facts stay
    below for the record.
  - **D6**, in part: a plugin is still concise and decoupled, but it carries no part per tool.
    `agent-skills` remains the model for one `skills/` tree.
  - **D12** stands: a plugin is still an npm package. Its rule 3 (every per-tool part in the
    package) no longer matters.
  - The security check is the system's, at fetch, before a plugin enters the store (D22).
  Back as a problem: skill names are flat again, so two plugins with a skill of one name clash
  (17 pairs across the shelf, by purpose; fewer by exact name).

- **D24. A plugin goes through a pipe: skipped when it exists, else the security check, then one
  common adapter.** The user on 2026-12-03, in place of an answer on what the bridge carries
  first, as their own understanding to be aligned on:
  "// pipe (the user could add extra step in the future. But, here we have the default)
  1. plugin array: [skill, agent-skills, zkfy, webclip... .etc]
  2. If plugin exist, skip 2., 3.
  2. security check
  3. a common adapter for the different agent ide format".
  Settled by these words: the plugins are an ordered list; each one passes the same steps; the
  default steps are the check and the adapter; a plugin that exists skips both; the list of
  steps can grow later. The agent's reading of the rest, being asked one point at a time:
  - "Exists": settled in D25 (in the store at this version and adapted by the adapters in use).
  - Where the pipe runs: settled in D26 (in `./install.sh`; `npx ai-dotfiles` only fetches raw
    packages into the store).
  - "A common adapter": one step that writes every tool's form, with what differs per tool
    inside `lib/adapters`; what it carries first is settled in D27.
  - Extra steps later: an ordered list in the core, like `lib/install/steps.py`; not designed now.

- **D25. In the pipe, "exists" means in the store at this version and adapted by the adapters in
  use.** Chosen by the user on 2026-12-03 ("1."), the agent's recommendation under D24. A plugin is
  skipped only when nothing about it changed. When the helper's adapters change (for example after a
  weekly docs sync), stored plugins are adapted again while skipping the security check (the
  plugin's own content is unchanged). Cost, stated: the store records which adapter version produced
  each adapted result. Rejected: in the store at this version only (format fixes would miss stored
  plugins); installed in the tools on this machine (re-runs on every machine).

- **D26. `./install.sh` runs the pipe; `npx ai-dotfiles` only fetches.** Chosen by the user on
  2026-12-03 ("1."), the agent's recommendation under D24. `npx ai-dotfiles` stays a thin Node
  downloader writing raw packages into the store (`--ignore-scripts` + checksum). `./install.sh`
  runs the pipe in Python 3.11: skip if D25 says it exists, else security check → common adapter
  (cached in the store), then place into present tools. Why: hand-placed offline plugins (D11) still
  pass the security check and get adapted; adapter updates re-adapt stored plugins offline (D25);
  all pipe logic stays in Python (D15). Cost, stated: a plugin failing the security check is caught
  at `./install.sh` (before anything is placed), not during `npx`. Replaces the unconfirmed reading
  in D22/D24 that placed the check and adapter inside `npx`. Rejected: pipe in `npx ai-dotfiles`;
  split (check in `npx`, adapter in `./install.sh`).

- **D27. The common adapter carries skills, commands, and personas first; executable wiring waits.**
  Chosen by the user on 2026-12-03 ("4. skills, commands and personas"), adding a fourth option
  above the agent's three. All declarative markdown content (skills, slash commands, subagent
  personas from `agents/*.md`) is adapted in v1; executable/runtime wiring (hooks, MCP servers,
  Pi extensions, PATH bins) is reported in the plan as not carried yet and deferred to later steps.
  Consequence (agent): where a tool has no native slot for commands or personas, that tool's adapter
  skips that kind and reports it rather than emulating it (existing repo rule). Name collisions
  apply to skills, commands, and personas alike.

- **D28. On a name collision, the earlier plugin in `config.json`'s array wins; shadowed items are
  shown in the plan.** Chosen by the user on 2026-12-03 ("1."), the agent's recommendation, once
  explained with the concrete filesystem clash (`test-driven-development` in both `agent-skills`
  and `superpowers` targeting `~/.claude/skills/test-driven-development/`). Applies to skills,
  commands, and personas. Core items stay highest priority; the user reorders the `plugins` array
  to change which plugin wins. No extra exclude field in `config.json`. Rejected: prefixing every
  item with its plugin name (`<plugin>-<name>`); stopping the install with an error.

- **D29. The pipe's offline security check blocks clear tampering/smuggling (skipping only that
  plugin) and warns on code/patterns; shelf forks also get a one-time audit.** Chosen by the user
  on 2026-12-03 ("1"), the agent's recommendation. Because the pipe runs offline in `./install.sh`
  (D26, Python 3.11, no model), the automatic check is static. Hard-blocked (plugin skipped, other
  plugins and app configs continue): checksum mismatch vs `npx` record or `package.json` version
  mismatch; symlinks escaping the plugin folder; npm install lifecycle scripts (`preinstall`,
  `install`, `postinstall`) in `package.json`; invisible zero-width/bidi Unicode characters in
  markdown or code. Shown in the plan (not blocked): counts of scripts/hooks/extensions and
  suspicious shell patterns (`curl | sh`). Verified on all five current plugins (`skill`,
  `agent-skills`, `superpowers`, `zkfy`, `web-clipper`): 0 hits on all four hard checks. Plain-
  English prompt injection cannot be caught offline; our three shelf forks still get a one-time
  audit before publishing (D4), with anything failing removed in the fork. Rejected: warn-only
  (unattended runs would install tampered plugins); aborting the whole `./install.sh` run on one
  failing plugin.

- **D30. `onboard` lives in `authoring`; core auto-generates `which-skill` from installed skills.**
  Chosen by the user on 2026-12-03 ("3"), overriding the agent's recommendation ("1"). `onboard`
  (standalone, adapted from ECC) goes in the `authoring` plugin. Core generates `which-skill`
  during `./install.sh` from the active skills (core + enabled plugins, after D28 collision
  resolution), reading each skill's frontmatter (`name`, `description`, `disable-model-invocation`).
  Why: always matches each user's actual plugin mix (D1) with no dead pointers and no manual table
  maintenance. Accepted tradeoff: loses the hand-written workflow narrative (main flow, on-ramps,
  phase boundaries), becoming a generated index; a plugin such as `skill` may still carry its own
  workflow guide if desired. Rejected: placing `which-skill` in `skill` or `authoring`.

- **D31. Pivot: `ai-dotfiles` is an AI-config adapter — a node pipeline straight into local IDE
  configs, with no extra real folder to hold.** The user on 2026-12-03, pausing Question 7 to
  realign the flow: "we might need to rethink about the flow. Right now, please align with us about
  the new expectation about the ai-dotfile to be 'it's a ai-config adapter' in where pipe shall run
  through different node(security-check, adapter... .etc) before adapting to IDE config of the local
  env. That's to say, no extra and real folder to take hold of. /grill-me to clarify any unclearness
  ahead of execution".
  What this reopens (reworking the design tree before answering Question 7):
  - Which folder(s) disappear: the persistent store (`~/.local/share/ai-dotfiles/store/`, D11/D25),
    `~/my-config/` (D10/D19/D20), or intermediate adapted/symlink folders.
  - Scope: AI tools only, or still `herdr` / `ghostty` / `nvim`.
  - How `npx` + `.sh`, offline mode (D11), and "skip if exists" (D24/D25) work without holding a
    persistent folder.
  - The node pipeline contract (what data moves between nodes, how future nodes plug in).

- **D32. Drop the persistent store and intermediate/symlink folders; keep only `~/my-config/`; the
  pipe writes real adapted files directly into each IDE's native config.** Chosen by the user on
  2026-12-03 ("1."), the agent's recommendation under D31. On a run, the pipe fetches into a temp
  dir, runs `[security-check] → [adapter] → ...`, writes real native files straight into
  `~/.claude/`, `~/.codex/`, `~/.gemini/`, `~/.copilot/`, `~/.pi/`, and deletes the temp dir.
  Nothing persistent lives under `~/.local/share/ai-dotfiles/`. Supersedes D11's persistent store
  and D25's store-based "exists" definition. Downstream branches reopened and queued next: scope
  (AI tools vs `herdr`/`ghostty`/`nvim`), how `npx` + `.sh` and offline mode work without a
  standing store, and how "skip if exists" works without a store. Rejected: also dropping
  `~/my-config/`; keeping D11's standing download folder on disk.

- **D33. Keep `herdr`, `ghostty`, `nvim` alongside the 7 AI tools; repo rename allowed if naming is
  confusing.** Chosen by the user on 2026-12-03 ("1. and also, rename the repo's name if ai-config
  is confused"), the agent's recommendation. The 7 AI tools pass through the node pipeline;
  `herdr`, `ghostty`, and `nvim` stay as plain presence-checked copies from `~/my-config/home/`
  (skip and report if absent), keeping the original 10-app brief intact. Repo rename (currently
  `ai-dotfiles`) noted as open for the wrap-up once the design is settled. Rejected: dropping
  `ghostty`/`nvim`, or dropping all three non-AI apps.

- **D34. Unified pipe: `npx` is the fetch node; `.sh` runs checker, adapter, and future nodes as
  sub-nodes; online uses a temp dir, offline uses `pack` → `bundle.tgz`.** Chosen by the user on
  2026-12-03 ("1.; also, let's extend the pipe to include npx, so checker or adapter is actually
  the sub-node in .sh"), extending the agent's recommendation.
  ```text
  [node 1: fetch (npx)]         online: downloads into /tmp (skipped offline: unpacked bundle.tgz)
    └─► [node 2: install (.sh)]
          ├─ [sub-node: exists? skip]
          ├─ [sub-node: security-check]
          ├─ [sub-node: adapter]
          └─ [sub-node: ...extensible]
        ──► writes real native files to present IDEs, deletes /tmp
  ```
  Online: `cd ~/my-config && npx ai-dotfiles` runs the full pipe and cleans up `/tmp` (no standing
  store left behind, D32). Offline: `npx ai-dotfiles pack` builds one portable `bundle.tgz` (helper
  + raw plugins); on the offline machine, unpack anywhere and run `./install.sh` (runs node 2 with
  no network), then delete the unpacked dir. Rejected: always two manual steps with a staging dir;
  keeping downloaded plugins inside `~/my-config/vendor/`.

- **D35. "Exists? skip" reads a small receipt, kept in the person's folder, not in a state dir.**
  The user on 2026-12-04: "we like the idea of 1., but could we side the message into the same
  my-config file." Option 1 was one receipt `~/.local/state/ai-dotfiles/installed.json` (helper
  version, adapter revision, per plugin its version and the paths placed). The receipt moves into
  `~/my-config/`. Asked, not settled: its form. The agent's concern: `config.json` is what the
  person writes and may share across machines in one repo; the receipt is what one machine has,
  and the tool writes it. Backups (D16) stay in `~/.local/state/ai-dotfiles/` (agent): they hold
  copies of a person's own files and must never be committed.

- **D36. The receipt is split the way npm splits it.** Chosen by the user on 2026-12-04 ("1"),
  the agent's recommendation under D35.
  ```text
  my-config/
    config.json            the person writes it   committed     (like package.json)
    config.lock.json       the tool writes it     committed     versions, checksums, adapter revision
    .local/installed.json  the tool writes it     git-ignored   paths placed on this machine
    .gitignore             init writes it         ignores .local/
  ```
  Why: every machine installs the same versions, and no machine reads another's paths. "Exists?
  skip" (D24/D25) compares `config.json` and the lock with `.local/installed.json`. Rejected: one
  git-ignored file (versions drift between machines); a key inside `config.json` (the tool rewrites
  the person's file and commits one machine's paths).

- **D37. The pipe's steps are the core's, plus scripts a person adds in their own folder.** Chosen
  by the user on 2026-12-04 ("2"), over the agent's recommendation (core only). The person puts a
  script in `my-config/nodes/` and names it, in order, in `config.json`:
  `"pipe": ["security-check", "nodes/translate.py", "adapter"]`. A plugin never brings a step
  (rejected: it would run inside the pipe meant to check it, undoing D29). Cost, stated and
  accepted: a person's script runs on every install and the security check cannot vet it.
  Holds for every step: it works only on the temporary copy of a plugin; one final step writes
  into the tools' folders, after the plan and the wait (D18).
  The agent's readings, shown to the user on 2026-12-04 and not corrected in their next answer:
  - `init` writes `"pipe": ["security-check", "adapter"]`, so the default is visible and editable.
  - A person's script is any executable; it gets the plugin's temporary folder as its one
    argument; exit 0 passes the plugin on, anything else skips that plugin with the script's last
    line as the reason.
  - The plan names each of the person's scripts before the wait.
  - A person may take `security-check` out of the list; the plan then says so in plain words.

- **D38. Tools that read one skill folder get one copy there.** Chosen by the user on 2026-12-04
  ("1"), the agent's recommendation, which reversed its earlier one (a folder per tool) after the
  lookup. Codex reads only `$HOME/.agents/skills` for personal skills
  (`docs/upstream/codex/build-skills.md:148`); Pi reads it (`config/ai-clis.json`); Copilot CLI
  reads `~/.copilot/skills` or `~/.agents/skills` (its own `copilot skill --help`) and lists this
  repo's skills from there today. So `~/.agents/skills/<name>/` is written once, in a form all
  three read; Claude Code (`~/.claude/skills`) and Antigravity (`~/.gemini/config/skills`) get
  their own. Gemini CLI first got `~/.gemini/skills`; the owner moved it to the shared
  `~/.agents/skills` on 2026-12-09 (PR #269), so it reads the one folder too.
  Cost, stated: when two of the three need different content in one file, the adapter cannot
  give each its own. Rejected: a copy per tool, which lists every skill twice in Pi and Copilot.

- **D39. The Claude desktop app is left alone.** The user on 2026-12-04: "let's leave the claude
  desktop along", the agent's recommendation. The helper never opens
  `claude_desktop_config.json` (it holds the chat tab's MCP servers, with credentials in plain
  text), neither to read, merge nor copy it, and `init` never copies it. The desktop app's Code
  tab reads the same files as Claude Code (`docs/upstream/claude/desktop.md:2280`: `CLAUDE.md`,
  `~/.claude/settings.json`, `~/.claude.json`, hooks, skills), so what the helper does for Claude
  Code reaches it. The plan says so in one line. Cost, stated: an MCP server from `config.json`
  shows in the Code tab, not in the plain chat tab. Rejected: merging MCP servers into the
  desktop file by name. This closes the old open item on credentials in an app's own file for
  this app.

- **D40. Gemini CLI and Antigravity are two apps that share one rules file.** Chosen by the user
  on 2026-12-04 ("1"), the agent's recommendation. Seen on the owner's Mac that day: both read
  `~/.gemini/GEMINI.md`; the rest is separate (Gemini CLI: `~/.gemini/settings.json` with its
  `mcpServers`, `~/.agents/skills/` (moved there from `~/.gemini/skills/` on 2026-12-09, PR #269),
  `~/.gemini/commands/*.toml`; Antigravity:
  `~/.gemini/antigravity-cli/settings.json`, `~/.gemini/config/mcp_config.json`,
  `~/.gemini/config/skills/`). Each is named in `config.json` and detected by itself, and gets
  its own skills, settings keys and MCP entry. `GEMINI.md` is written once when either is on and
  removed only when both are off, the same idea as the shared `~/.agents/skills` (D38). Cost,
  stated: the rules file has two owners, so removing one app checks the other first. Gemini CLI's
  docs join the weekly mirror before its adapter is written (D22). Rejected: one app covering
  both; Gemini CLI with the rules file only.

- **D41. An app named in `config.json` gets its config whether or not it is installed; installing
  the app is the person's job.** The user on 2026-12-04, in place of an answer on what counts as
  installed: "we are thinking about adding the config anyways. But, user should be responsible
  for their app-installation issue". This changes the brief's "catch up with if the app exists.
  If not, we report": presence no longer decides whether anything is written.
  The agent's readings, shown to the user on 2026-12-04 and not corrected in their next two answers:
  - The helper writes every named app's files and creates the folders they need. It never
    installs an app and never fails because one is missing.
  - The plan still says, in one line, which named apps it did not find (command on PATH, or the
    app bundle), so a forgotten install is visible. That line is information, not a stop.
  - `init` (D19) still lists only the apps it finds; a person adds the name of an app they mean
    to install later.
  - The presence test now feeds only that line, so the four ways today's steps ask
    (`settings.py:223`, `hooks.py:242`, `mcp.py:68`, `plugins.py:480`) become one.
  What it meets (agent): for Claude Code, Codex and Pi the MCP step adds a server through the
  app's own `mcp add` (`lib/install/mcp.py:4`, "this never hand-edits their files"), which needs
  the app. Asked next.

- **D42. An MCP server is written into the file when the app is missing, and added through the
  app's own command when it is installed.** Chosen by the user on 2026-12-04 ("1."), the agent's
  recommendation after the research the user asked for (the Facts section of that day): an entry
  written by hand is read by Claude Code, Pi and Codex, and a server that cannot start never
  stops the app. Why (agent): a missing app has no running session, so nothing else writes its
  file; it fits D41. Cost, stated: two paths per app; the file path exists already
  (`lib/install/mcp.py`, Antigravity). Rejected: always the file (`~/.claude.json` is rewritten
  by a running Claude Code); skipping the server until the app is installed.

- **D43. The helper's own running code gets one folder, and nothing else does.** Chosen by the
  user on 2026-12-04 ("1"), the agent's recommendation. The tools call the core long after the
  pipe has finished: each hook entry runs `~/.local/bin/ai-dotfiles hook <kind> --cli <cli>`
  (`lib/install/hooks.py:11`), the status line runs `~/.local/bin/ai-dotfiles statusline`
  (`config/cli-settings.json:7`), and the docs skills read the mirror. So the place step writes
  `~/.local/share/ai-dotfiles/<helper version>/` (the door, adapters, features, status line, docs
  mirror; about 1.3 MB of code and a 24 MB mirror today) and points `~/.local/bin/ai-dotfiles`
  at it. This is the one exception to D32, which stands for plugins: they leave no folder. The
  receipt (D36) lists the folder, so uninstall removes it and a version change replaces it.
  Rejected: inside the person's folder (moving it would break every hook, against D20); a copy
  in each tool's folder.

- **D44. Offline means the install.** Chosen by the user on 2026-12-04 ("1."), the agent's
  recommendation, and the occasion for R9. From a bundle, `./install.sh` writes every entry with
  no network. What an entry needs when the app runs is the app side's: `context7` asks the npm
  registry at every start and answers from `context7.com` (Facts 2026-12-04; 53 MB with its
  dependencies), so on a machine with no network it shows as failed in each app and nothing else
  is affected. The plan marks such an entry ("needs the network at each start"). Rejected:
  packing MCP servers into the bundle and pointing entries at local copies. The agent's reading
  on updates, shown that day: nothing checks for updates by itself; a person changes a version in
  `config.json` and runs `npx` again, or brings a new bundle.

- **D45. This repo's own tools stay here until the app-side repo exists.** Chosen by the user on
  2026-12-04 ("1"), the agent's recommendation under R9. The commit gate, worktree guard, Herdr
  label, status line, git steps and docs mirror are programs the config calls, about 3,470 lines
  against about 3,060 for the installer and adapters. They keep D43's folder and stay on by
  default (D21). Moving them is one step of joining the two repos later (R9). Cost, stated: until
  then this repo is config plus its own tools. Rejected: moving them out now, which would leave
  the commit gate, guard, status line and Herdr label installed by nothing, and the owner's
  daily flow here depends on them.

- **D46. A run removes what `config.json` no longer names.** Chosen by the user on 2026-12-04
  ("1"), the agent's recommendation. Whatever the receipt (`.local/installed.json`, D36) lists
  and `config.json` no longer names is taken out, and a file of the person's that the helper
  replaced is restored from its backup. Only what the receipt lists is touched. An MCP entry or
  settings key is removed only if it still holds the value the helper wrote; one changed since
  is left and listed. The plan shows each removal and restore first. Why (agent): the machine
  always matches `config.json`, and the receipt holds no stale entries. Cost, stated: a name
  deleted by mistake removes its files on the next run; the plan shows it, and putting the name
  back restores them. This changes today's behaviour, where MCP servers, plugins and most
  settings keys are left in place and listed even on uninstall (`lib/install/mcp.py:110`,
  `plugins.py:776`, `settings.py:289`). Rejected: nothing removed except by a whole uninstall;
  files removed but entries left. The agent's reading on the wait, shown that day and not
  corrected: a run that removes anything waits for one key when a terminal is attached, as D18's
  wait before replacing a file that is not ours.

- **D47. There is no uninstall.** Chosen by the user on 2026-12-04 ("1"), after asking "why should
  we need the uninstall ?". The agent had recommended a second script, `./uninstall.sh`, and
  changed its recommendation: after D46 a run already removes what `config.json` stops naming,
  so an uninstall would add only the removal of the helper's own folder (D43) and the
  `~/.local/bin/ai-dotfiles` link. That folder exists for the core's features (D45), so it and
  the link go when `config.json` names no feature. To remove everything, a person deletes every
  name from `config.json` and runs `./install.sh`; the plan lists each removal and restore and
  waits for one key (D46). Backups in `~/.local/state/ai-dotfiles/` stay: they are the person's
  own files. The template has no uninstall either: "every time you switch, Homebrew removes any
  package or cask on your machine that isn't listed" (`reference/dotfiles/README.md:117`).
  Touched (agent): `scripts/uninstall.sh` goes, with the `AGENTS.md` rule that every installer
  "has `--uninstall`", each step module's `UNDO` text and `run.py`'s `uninstall`. Cost, stated:
  quitting means emptying the config first, one step more than one command. Rejected: keeping
  `./uninstall.sh` as a shortcut (one more file in every folder and a second code path).

- **D48. `config.json` chooses the version and the lock reflects it; the helper keeps no history.**
  The user on 2026-12-04, in place of an answer on going back a version: "no record is needed, we
  just need to make sure that user's selection of config could be reflected to the lock file
  actually, so that user could take contorl of the version". So there is no rollback command and
  no kept previous lock. Going back is typing the earlier version into `config.json` and running.
  The agent's readings, shown to the user that day and not yet confirmed:
  - A version is chosen in one place, `config.json`, and is exact (D13): no `latest`, no range.
    Nothing but the person's edit moves a version (D44's reading on updates).
  - Each run writes `config.lock.json` from `config.json`. A changed version rewrites that entry
    with the new version and checksum, and the plan shows the change (`1.10.1 -> 1.11.0`). A
    name gone from `config.json` leaves the lock too (D46).
  - The lock says what was installed, never what was only asked for. When a plugin is blocked
    (D29) or cannot be fetched, its lock entry keeps the version still on the machine and the
    report names both.
  - An unchanged version whose fetched checksum differs from the lock's is the tampering case of
    D29: blocked, lock untouched.
  - A deleted folder (shown with the question, not corrected): the receipt in `.local/` is lost;
    the placed files stay; a new folder's first run treats them as not ours (plan, wait, backup,
    replace, D16/D18); items of a plugin the new folder does not name stay until deleted by hand.
    No second receipt is kept elsewhere.
  Rejected: the helper keeping the previous lock with a word to return to it.

- **D49. The name `ai-dotfiles` stays; it is chosen again when the two repos are joined.** Chosen
  by the user on 2026-12-04 ("1"), the agent's recommendation, closing D33's open rename. Why
  (agent): the helper writes config files into a home folder for the AI tools and for ghostty,
  herdr and nvim (D33), which a name with "adapter" in it would not cover; joining with the
  app-side repo (R9) raises the name again, so one rename instead of two. What a rename would
  touch: 86 files here, 11 entries in `~/.claude/settings.json`, 6 in `~/.codex/hooks.json`, the
  command on PATH, the state folder, the cloud environment script. Cost, stated: "dotfiles" reads
  as one person's own files, and this is now a tool other people run on their own folder.
  Rejected: renaming now; a new name for the npm package and command only. Not checked: whether
  the name is free on npm (a lookup sends the name to the registry; offered, not asked for).

- **D50. A plugin goes through the pipe only; its programs are the app side's, from now.** Chosen
  by the user on 2026-12-04, against the agent's recommendation (such a plugin keeping today's
  route through each tool's plugin manager until the app-side repo exists): "2. Yes, we try to
  decouple the config and the installation of the app (depedency), which shall be handled in the
  other session". So the pipe places a plugin's skills, commands and personas (D27), and the plan
  lists its programs as not carried. For today's two plugins that means zkfy's 3 hook files, MCP
  server, Pi extension and command on PATH, and web-clipper's command on PATH, are installed by
  nothing in this repo. Cost, stated with the question: on the owner's Mac they stop with the
  switch unless installed by hand in each tool, or by the other session's work, and the skills
  that call a missing command break.
  The agent's readings, shown in the summary that day and not yet confirmed:
  - The step that installs a plugin through each tool's plugin manager
    (`lib/install/plugins.py`) leaves this repo with the switch.
  - D45 stands beside it: this repo's own tools (commit gate, worktree guard, Herdr label, status
    line, git steps, docs mirror) stay in the core until the app-side repo exists. Only other
    plugins' programs are out.

- **D51. With a network, a person types one command.** Chosen by the user on 2026-12-04 ("1"), the
  agent's recommendation, on what was left of R10 once pnpm was withdrawn. In a person's folder,
  `npx ai-dotfiles` runs the whole pipe: fetch, check, adapt, plan, wait, write (D34 as drawn).
  `./install.sh` exists only inside an offline bundle; `npx ai-dotfiles init` is typed once,
  before. Cost, stated: `my-config/` carries no `install.sh`, and every machine with a network
  needs Node. Rejected: two commands (the fetch would have to leave files between them, in the
  folder D32 dropped); an `install.sh` in the folder that calls `npx` itself.
  What it changes (agent): D20 keeps its rule (a command uses the folder it is run in) and loses
  the folder's own `install.sh`; D26 keeps where the pipe's steps run (Python 3.11, D15) and
  loses "`npx` only fetches". The agent's readings, not yet confirmed:
  - `npx ai-dotfiles` is the helper's `bin`, run by Node: it fetches the helper version
    `config.json` names and the plugins into a temporary folder, then runs that helper's
    `install.sh` on the current folder. So `install.sh` is one file with two callers: `npx` with
    a network, the person without.
  - A cloud session runs the one command (reading 10 said both).
  - "Exists? skip" (D36) is asked before a plugin is fetched, so a plugin that exists is not
    downloaded again.

- **D52. An offline bundle holds the helper and the plugins; the person's folder travels by
  itself.** Chosen by the user on 2026-12-04 ("1"), the agent's recommendation, after D51.

  ```text
  with a network   cd ~/my-config && npx ai-dotfiles pack        -> bundle.tgz
  carried          bundle.tgz, and my-config/ (a clone or a copy; the lock is in it)
  without          tar xf bundle.tgz -C <any folder>
                   cd ~/my-config && <that folder>/install.sh    no network
                   delete <that folder>
  ```

  The bundle's `install.sh` uses the folder it is run in, the rule `npx` follows (D20). Why
  (agent): one bundle serves every folder that names the same versions, and the lock and the
  receipt stay where D36 put them. Cost, stated: two things to carry. Rejected: the person's
  folder inside the bundle (a second copy that drifts from their repo, the helper and plugins
  unpacked into it, their `home/` files in every bundle).
  The agent's reading, not yet confirmed: `pack` writes beside each item the checksum `npm pack`
  reports (D13). Without a network, `install.sh` checks an item against that record, and against
  the lock when the lock holds the same version (D29, D48).

- **D53. A person's global rules are one file beside `config.json`.** Chosen by the user on
  2026-12-04 ("1"), the agent's recommendation, on D10 against D16: D10 put the rules in `home/`,
  "fanned out to each tool", and D16 made `home/` path for path, "with nothing renamed or
  generated".

  ```text
  my-config/
    config.json
    rules.md      written to the rules path of every AI tool config.json names
    home/         ghostty, herdr and nvim only; path for path (D16)
  ```

  Seen on the owner's Mac that day: `config/global-agents.md`, 21 lines, linked from
  `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `~/.pi/agent/AGENTS.md` and `~/.gemini/GEMINI.md`.
  So D10 keeps one text for every tool and loses the rules' place in `home/`; D16 holds with no
  exception; `GEMINI.md` is still written once for two apps (D40). Cost, stated: no rules per
  tool; `init` on a machine whose tools hold different rules keeps the first it finds and lists
  the rest, and the backups hold them (D16). Rejected: one file per tool under `home/` (the same
  text kept in four files by hand); both, a `home/` file winning for its tool (two places to
  look when a rule is wrong).
  The agent's readings, not yet confirmed: the name `rules.md` is the agent's; each tool gets a
  real copy, as every placed file is (D32), where today each has a link.

- **D54. A `home/` file is a copy, and the person's folder wins when the machine's copy
  changed.** Chosen by the user on 2026-12-04 ("1"), the agent's recommendation, on D19 (links)
  against D33 (copies); it settles reading 6. A placed file that differs from what the last run
  wrote is shown in the plan as "changed on this machine since the last run"; the run waits for
  one key when a terminal is attached, backs the file up and replaces it (D16, D18). To keep the
  machine's version, the person copies it into `home/` first. Seen on the owner's Mac that day:
  `~/.config/herdr/config.toml` sits among herdr's logs and sockets and was written that
  morning; LazyVim wrote `lazy-lock.json` and `lazyvim.json` into `~/.config/nvim/`; only the
  person writes ghostty's `config`. Cost, stated: after an app rewrites its file the next run
  stops for a key, and the app's change is lost unless it was copied back. Rejected: links into
  `home/` (moving the folder breaks them, an exception to D32's real files, and an app that
  saves by write-then-rename replaces the link); copies where a changed file is left and listed
  (the person's own edit in `home/` would not land; against D16).
  The agent's readings, not yet confirmed: the receipt (D36) holds a checksum per placed file,
  which tells "the person edited `home/`" (written, no wait) from "changed on this machine"
  (wait, backup, replace); a file equal to its `home/` source is left as it is, so the first run
  after `init` (D19) writes nothing there.

- **D55. The spec tests at three seams.** Chosen by the user on 2026-12-04 ("y"), the agent's
  proposal under `to-spec`.
  - The run, over three folders: a person's folder, the fetched items as the fetch or a bundle
    leaves them, and a home folder. It returns the plan as records (candidate 5) and applies it.
    This is today's seam grown from one step to the whole run: today a test calls one step's
    `execute` on a temporary home folder. Each tool's adapter, the security check, a person's
    pipe script, name clashes, `rules.md`, `home/` copies, settings keys, MCP entries, removals,
    the lock and the receipt are tested through it and get no seam of their own; an app's own
    command is a fake on PATH.
  - The `npx` command, with sources that are folders on disk: `init`, a run that ends in the
    first seam's run and leaves no temporary folder, `pack` and its bundle's `install.sh`,
    `check`.
  - The door, as it is.

- **D56. One `config.json` replaces `ai-clis.json`, `cli-settings.json`, `plugins.json` and
  `mcp-servers.json`.** Chosen by the user on 2026-12-07, in their words: "figure out a proper config
  (single file is preferred) and then the other could follow". The shape, each part chosen by the
  user on 2026-12-07 from the agent's options:
  - `apps` is an object: an app is on when its key is present; `"off": true` keeps its block and
    acts as if the key were absent. Where each app reads things stays in `lib/helper/apps/<id>.json`.
  - Settings sit under `apps.<id>.settings`, and every key is wrapped: `{"enforce": value}` is put
    back on each run, `{"default": value}` is written only when the key is missing. A bare value,
    both modes, or another mode is refused, and the error names the key. The user picked the
    wrapper ("b") over two fields. The agent's reading, not yet confirmed: the receipt records a
    `default` key as the person's from then on, so taking it out of `config.json` leaves the file
    as it is.
  - `plugins` stays a list, since its order breaks a name clash; a plugin and an MCP server take an
    optional `apps` list, and without it go to every app that is on.
  - The status line keys leave the config: the `statusline` feature brings them.
  - The tool's own entry is `installer`, not a plugin and not `helper` ("Go with installer"): it
    runs first, decides which fields are valid, and is never checked or removed by itself.
  Rejected: settings by app at the top level (each plugin listed once per app); `settings` and
  `defaults` as two fields; plugins as a map; an overlay file per machine; JSONC, TOML or YAML.

- **D57. The tool is called the installer; its folders are renamed at the switch.** Chosen by the
  user on 2026-12-07 ("all go with your recommend"). The user first chose to rename everything at
  once ("b"); the agent then found that `lib/installer/` cannot sit beside `lib/install/installer.py`,
  which every old step imports as `installer`, and the user took the agent's option a instead.
  Until #213, `lib/helper/`, `docs/helper-folder.md` and the tests keep their names; at #213, when
  `lib/install/` goes, they become `lib/installer/`, `docs/installer-folder.md` and
  `test_installer_run.py`, and the backups move to `~/.local/state/ai-dotfiles/installer/backups/`.
  Rejected: renaming `lib/install/installer.py` first (work thrown away at #213); another name for
  the code folder.

- **D58. The repo's layout after the switch.** Chosen by the user on 2026-12-07 ("all go with your
  recommend"), the agent's drawing:

  ```text
  ai-dotfiles/                 the core only (D4)
    package.json               `npx ai-dotfiles` (D11, D12)
    config/                    the repo's lists only: cloud.json, upstream-docs.json
    lib/installer/             was lib/helper/
    lib/adapters/, door, features, commands, hook_entries, shell_reader
    features/                  every core feature, one folder each with its feature.json:
                               small-commits, herdr-title, worktree-guard (with worktree-flow),
                               git, statusline (from scripts/), upstream-docs
    skills/                    only what stays core; the rest leave as plugins (D4, D5)
    starter/                   the folder `init` copies (D10)
    scripts/, docs/
  gone: lib/install/, install.sh, uninstall.sh, healthcheck.sh (D18), the four config files of D56,
        global-agents.md (D53)
  ```

  Every move and rename is made at #213, in one step; until then only the config format of D56
  is settled and built, on top of the stack. The old installer and `config/` are left alone.
  The user asked to remove the old way once the new one is done, and chose on 2026-12-07 ("a"),
  the agent's recommendation, when: as the last step of #213, the switch on the owner's Mac, after the stack has landed and the
  new installer has run on the owner's Mac. Rejected: removing it now, which leaves the Mac with
  nothing to install hooks, the status line or plugins until #208 exists.

## Parked

- From D7: how a plugin carries hook code without importing the core. R8 points at the plugin's
  own wiring per tool, as zkfy has. `journal` (D8) needs its own way to install its job and read
  the session stores. `authoring`'s skills name `ai-dotfiles`, worktree-guard and small-commits.

## Facts for the D9 spike

Read in the mirrored docs on 2026-12-03; none tested on a machine.

- Claude Code: `claude plugin marketplace add ./folder`, then `plugin install`. A plugin the
  marketplace names by a relative path is read from the folder in place, not copied
  (`docs/upstream/claude/plugins/create-marketplace.md:216`). A folder that is not a git
  repository has no tags to resolve a dependency range against (`dependencies.md:198`).
- Codex: `codex plugin marketplace add` takes "local marketplace root directories"
  (`codex/developer-commands.surface-cli.md:304`); it reads `.agents/plugins/marketplace.json`,
  or a Claude one (`codex/enterprise/plugin-management.md:45`).
- Pi: `pi install ./local-package`, "Loaded from the resolved path without copying"
  (`pi/packages.md:17`, `:44`).
- Antigravity: `agy plugin install </path/to/local/plugin>`, or the folder placed in
  `~/.gemini/config/plugins/` (`antigravity/plugins.md:100-103`, `:145`).
- Gemini CLI and Copilot CLI are not in the mirror. agent-skills' own pages say Gemini takes
  skills from a folder and Copilot loads a folder for one session.
- In the forks, superpowers' and skill's Claude marketplace name `"source": "./"`;
  agent-skills' names GitHub, so its fork needs that one line changed.
- So with a folder as the source, two tools read the plugin in place: the folder has to stay
  where it is, which is candidate 6's question.

## Facts 2026-12-04: a correct MCP entry whose app, package or network is missing

Asked by the user before answering the MCP question under D41: "what if the config is correct
withoud the npx installation, what will happen." Tested in throwaway config folders
(`CLAUDE_CONFIG_DIR`, `PI_CODING_AGENT_DIR`, `CODEX_HOME`), three entries written by hand into
each tool's file; the real config folders were not touched. Claude Code 2.1.336, Pi 1.7.0,
Codex 0.172.0, npm 11.4.2.

| Entry | Claude Code (`claude mcp list`) | Pi (`pi mcp list`) |
|---|---|---|
| `npx -y @upstash/context7-mcp` | Connected | connected, 2 tools |
| `npx -y` on a package that does not exist | Failed to connect, `CONNECTION_CLOSED` | failed, with npm's `E404` text |
| a command not on PATH | Failed to connect, `ENOENT: Executable not found in $PATH` | failed, `spawn ... ENOENT` |

- An entry written by hand is read: no tool needed its own `mcp add` to have written it. Codex's
  `mcp list` showed all three as `enabled`; it lists and does not test.
- A server that cannot start does not stop the tool. Claude Code marks it failed and goes on
  (`docs/upstream/claude/mcp.md:414`); its start limit is 30 seconds (`mcp-quickstart.md:340`).
  Codex goes on without it unless the entry says `required = true`
  (`docs/upstream/codex/extend/mcp.md:374-377`; start limit 10 seconds). Pi connects in the
  background and reports once after startup (`docs/upstream/pi/mcp.md:101-103`). Antigravity
  waits up to 5 minutes to connect (`docs/upstream/antigravity/mcp.md:164`); what it shows for a
  failed server was not tested.
- `npx -y <package>` asks the registry at every start, even with the package in the npx cache
  (two cached copies here, 4.9.2 and 4.9.3): with the registry unreachable it failed in 0.3
  seconds with `ECONNREFUSED`. With npm told it is offline (`npm_config_offline=true`) the cached
  copy started. So today's `context7` entry does not start without a network.
- Not established: whether naming an exact version avoids the registry. The test redirected the
  registry, which also changes npm's cache keys, so its failure proves nothing.
- Not tested: a first interactive run of an app on a file the helper created before the app was
  installed; a real session in Codex or Antigravity with a failing server.

## Facts 2026-12-04: pnpm on the owner's Mac

Kept for the record: pnpm was withdrawn that day (R10). Read from pnpm's own help and one
throwaway folder with no dependencies; nothing fetched.

- pnpm 11.6.0 is installed (`brew`); Node v23.7.0; its store is `~/Library/pnpm/store/v11`.
- A folder's own `postinstall` script runs at the end of `pnpm install`, also with `--offline`
  (tested: the script's output printed, 0.3 seconds). So one `pnpm install` can fetch and then
  run a step of ours.
- `pnpm install` writes `pnpm-lock.yaml` and `node_modules/` in the folder.
- `--offline` installs from the store only and fails on a package the store lacks.
  `pnpm fetch` fills the store from a lockfile (marked experimental in its help).
- A dependency's own install scripts do not run until approved (`pnpm approve-builds`).
- `pnpm create <name>` makes a project from a `create-*` starter; `pnpm dlx` runs a package in a
  temporary environment, as `npx` does.
- Not tested: a `github:` dependency at a tag, and whether it needs `git` on the machine.

## The ten readings shown with the summary, 2026-12-04

Numbered as the user saw them. None is confirmed yet; the user answers "yes" or corrects by number.
After the summary the user asked for the expected output and was shown it (commands, a sample
`config.json`, the plan `./install.sh` prints, what is on the machine after, what is not installed,
the order of the work: a PR with this record only, then a spec and tickets, then the build in
slices). They gave no answer on either before opening a new session.

1. Model keys (D2): seven keys leave the shipped config (Claude's `model`, `effortLevel`,
   `advisorModel`; Codex's `model`, `model_reasoning_effort`; Pi's `defaultProvider`,
   `defaultModel`). The two `skip*PermissionPrompt` keys stay.
2. Plugin entry (D13): a repo source is fetched at the tag `v<version>` unless the entry names
   another. The helper's own entry has the same shape.
3. Dry run (D18): only the flag goes. `ai-dotfiles check` is the one read-only command.
4. A person's pipe scripts (D37): any executable that gets the plugin's temp folder as its one
   argument; exit 0 passes. `security-check` may be removed, and the plan then says so.
5. Missing apps (D41): `init` lists only the apps it finds. The presence test feeds only the
   information line.
6. `home/` files: copied, not linked (D33 over D19; a link would break when the folder moves).
7. After D50, on the owner's Mac: zkfy's hooks, MCP server and command, and web-clipper's command,
   stop with the switch unless installed by hand or by the other session's work.
   `lib/install/plugins.py` leaves this repo.
8. D45 stands beside D50: this repo's own tools stay in the core until the app-side repo exists.
9. Copilot CLI's adapter: personas in `~/.copilot/agents/*.agent.md`, MCP in
   `~/.copilot/mcp-config.json`, no commands, no global rules file found. Its docs and Gemini
   CLI's join the weekly mirror before either adapter is written.
10. A cloud session clones the person's folder and runs both commands; with no terminal nothing
    waits.

Left out of this design: moving the owner's Mac from today's install to the new one (a step of
the build); each shelf repo's own grilling and the 17 pairs; whether the name is free on npm.

## The second summary, 2026-12-04

Shown after R10's pnpm was withdrawn and D51 to D54. The field names in `config.json` and the
numbers in the plan are the agent's samples. The user was asked to answer "yes" or to correct by
number, and answered with `/to-spec and /to-tickets` (see Open).

```text
once         mkdir ~/my-config && cd ~/my-config && npx ai-dotfiles init     the folder, from this machine (D19)
each time    cd ~/my-config && npx ai-dotfiles          the whole pipe (D51)
read only    cd ~/my-config && npx ai-dotfiles check    the plan, nothing written (reading 3)
no network   npx ai-dotfiles pack, on a machine with one     bundle.tgz, carried with my-config/ (D52)
             cd ~/my-config && <unpacked>/install.sh

my-config/
  config.json              the person writes it
  rules.md                 their global rules, one text for every AI tool (D53)
  home/                    ghostty, herdr, nvim: path for path, copied (D16, D54)
  nodes/                   their own pipe steps, if any (D37)
  config.lock.json         the tool writes it; committed (D36)
  .local/installed.json    the tool writes it; git-ignored (D36)
  .gitignore
```

```json
{
  "helper":   {"source": "github:jasonsie/ai-dotfiles", "version": "1.4.0"},
  "apps":     ["claude-code", "codex", "pi", "antigravity", "gemini", "copilot",
               "herdr", "ghostty", "nvim"],
  "features": ["small-commits", "worktree-guard", "git", "herdr-title", "statusline",
               "upstream-docs"],
  "plugins":  [
    {"name": "skill",       "source": "github:sieener/skill",       "version": "1.3.1"},
    {"name": "superpowers", "source": "github:sieener/superpowers", "version": "7.0.0"}
  ],
  "pipe":     ["security-check", "adapter"],
  "settings": {"claude-code": {"effortLevel": "high"}},
  "mcp":      {"context7": {"command": "npx", "args": ["-y", "@upstash/context7-mcp"]}}
}
```

```text
ai-dotfiles 1.4.0 on ~/my-config
apps      9 named; not found here: copilot (its config is written anyway, D41)
          Claude desktop: left alone; its Code tab reads Claude Code's files (D39)
features  small-commits, worktree-guard, git, herdr-title, statusline, upstream-docs
pipe      security-check, adapter
plugins   skill 1.3.1         exists, skipped
          superpowers 7.0.0   new; check passed; noted: 1 hook
                              15 skills into 4 skill folders; shadowed by skill: named here (D28)
                              not carried: 1 hook (D27, D50)
rules     rules.md to 4 files
home      ~/.config/ghostty/config       same
          ~/.config/herdr/config.toml    changed on this machine since the last run: backup, replace (D54)
mcp       context7 to 6 apps; needs the network at each start (D44)
remove    web-clipper 2.2.1: 1 skill; config.json no longer names it (D46)
lock      superpowers: new at 7.0.0; web-clipper: gone (D48)
Enter to go on, Ctrl-C to stop

on the machine after
  ~/.claude  ~/.codex  ~/.agents/skills  ~/.pi  ~/.gemini  ~/.copilot
                                       real files: skills, commands, personas, rules,
                                       settings keys, MCP entries, hook entries
  ~/.config/ghostty  herdr  nvim       copies from home/
  ~/.local/share/ai-dotfiles/1.4.0/    the helper's running code; ~/.local/bin/ai-dotfiles
                                       points at it (D43)
  ~/.local/state/ai-dotfiles/          backups (D16)
  no store, no temporary folder left (D32)

not installed by this repo (R9, D50)
  the apps; Node and Python; an MCP server's package; a plugin's hook code, extension and
  command on PATH; the journal plugin's job
```

The readings. Numbers 1 to 10 are the first summary's; 6 is settled by D54.

1. Model keys (D2): seven keys leave the shipped config (Claude's `model`, `effortLevel`,
   `advisorModel`; Codex's `model`, `model_reasoning_effort`; Pi's `defaultProvider`,
   `defaultModel`). The two `skip*PermissionPrompt` keys stay.
2. Plugin entry (D13): a repo source is fetched at the tag `v<version>` unless the entry names
   another; the helper's own entry has the same shape; the fetch records each item's checksum.
3. Read only (D18): the `--dry-run` flag goes. `npx ai-dotfiles check`, typed in the folder,
   prints the plan and writes nothing; it is the one read-only command.
4. A person's pipe scripts (D37): `init` writes `"pipe": ["security-check", "adapter"]`; a script
   is any executable that gets the plugin's temporary folder as its one argument, and exit 0
   passes; the plan names each script; `security-check` may be removed, and the plan then says so.
5. Missing apps (D41): every named app's files are written and their folders created; `init`
   lists only the apps it finds; the presence test feeds one information line.
6. Settled by D54.
7. After D50, on the owner's Mac: zkfy's hooks, MCP server and command, and web-clipper's command,
   stop with the switch unless installed by hand or by the other session's work.
   `lib/install/plugins.py` leaves this repo.
8. D45 stands beside D50: this repo's own tools stay in the core until the app-side repo exists.
9. Copilot CLI's adapter: personas in `~/.copilot/agents/*.agent.md`, MCP in
   `~/.copilot/mcp-config.json`, no commands, no global rules file found. Its docs and Gemini
   CLI's join the weekly mirror before either adapter is written.
10. A cloud session clones the person's folder and runs the one command (D51); with no terminal
    nothing waits.
11. R10: only pnpm is withdrawn. Nothing it reopened is reopened, and an MCP server's package
    stays the app side's.
12. D51: `npx ai-dotfiles` is the helper's `bin`, run by Node. It fetches the helper version
    `config.json` names, and each plugin that does not exist yet, into a temporary folder, then
    runs that helper's `install.sh` on the current folder.
13. D52: the bundle holds a checksum beside each item; without a network an item is checked
    against it, and against the lock when the lock holds the same version.
14. D53: the file's name is `rules.md`; each tool gets a real copy, not a link.
15. D54: the receipt holds a checksum per placed file, which tells "the person edited `home/`"
    (written, no wait) from "changed on this machine" (wait, backup, replace); a file equal to
    its `home/` source is left as it is.
16. Updates (D44): nothing checks for updates by itself; a person changes a version in
    `config.json` and runs again, or brings a new bundle.
17. Removals (D46): a run that removes anything waits for one key when a terminal is attached.
18. Versions (D48): exact versions only; each run writes the lock from `config.json`; the lock
    says what was installed, never what was only asked for; an unchanged version with a
    different checksum is blocked; a deleted folder loses its receipt, and a new folder's first
    run treats the placed files as not ours.
19. The app side (R9): a plugin's hook code, MCP server packages, Pi extensions, commands on PATH
    and the `journal` plugin's scheduled job are the other repo's.
20. herdr, ghostty and nvim (D41 over D33): their files are written when the app is absent too,
    and the plan names the missing app.
21. The owner's Mac moving from today's install (links into the checkout, the old receipt in
    `~/.local/state/ai-dotfiles/`) to the new one is a step of the build, not designed here.

## Open

The interview closed on 2026-12-04. The user answered the second summary with `/to-spec and
/to-tickets`, correcting nothing; the agent's reading is that the twenty readings stand, shown and
not corrected. The spec is issue #191; its 23 tickets are #192 to #214, published on 2026-12-04
as its sub-issues with their blocking edges (#213, the switch on the owner's Mac, is the
owner's). What follows is the build in slices: #192 and #206 can start at once.

Not part of this design: what R9 moved to the app side (reading 19), and each shelf repo's own
grilling with the 17 pairs, which is its own pass.
