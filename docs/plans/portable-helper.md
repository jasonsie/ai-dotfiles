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
  | `statusline` | none | 2 files, 812 lines | two enforced settings keys, a Pi extension, the `statusline` command | a local gateway for limits (optional) |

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

