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

