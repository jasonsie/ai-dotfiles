# ai-dotfiles — maintainer notes

This repo is the single source for the owner's **global** AI CLI setup: Claude Code,
Codex CLI, Pi, and Antigravity. The mechanism and layout are in
[docs/how-it-works.md](docs/how-it-works.md); earlier decisions are in git history.
Every CLI reads this file as the project's instructions; there is no `CLAUDE.md`.

## Map

| Path | What | Applied by |
|---|---|---|
| `config/ai-clis.json` | Which CLIs are on, and where each reads things; the desired state | every step, via `lib/install/installer.py` |
| `config/global-agents.md` | Global rules for every CLI, live through links | `lib/install/instructions.py` |
| `config/cli-settings.json` | Per-CLI `enforce` keys (safety settings, the status line) and `default` keys (model choices, permission-dialog consent) | `lib/install/settings.py` |
| `config/mcp-servers.json` | Shared MCP servers | `lib/install/mcp.py` |
| `config/plugins.json` | The plugin list: each plugin's GitHub source, pin (exact version) and target CLIs; daily-log, the daily logger's command, writer and session reader, is one ([daily-log plugin](https://github.com/jasonsie/daily-log-plugin)) | `lib/install/plugins.py` |
| `config/cloud.json` | The skills cloud sessions leave out, each with the reason, and the plugins a cloud environment clones, each at its pin | `lib/helper/cloud.py` (the skills), `scripts/cloud/setup.sh` (the plugins) |
| `scripts/cloud/` | A cloud environment's setup: `environment.sh`, pasted on claude.ai, clones this repo and runs `setup.sh` (the `ai-dotfiles` command, `config/cloud.json`'s plugins at their pins, and the hook by which a session with `AI_DOTFILES_FOLDER` set runs the helper on that folder, which brings rules, settings and skills) | the cloud environment |
| `.claude/settings.json` | The hooks a cloud session on this repo runs ("Cloud sessions" in how-it-works) | the cloud session |
| `config/upstream-docs.json` | The documentation sources mirrored for agents: each CLI's docs, Google's and Meta's style and docs-writing guides, a `when` label per page | `scripts/upstream/sync-upstream.py` (weekly workflow) |
| `skills/` | Shared skills; `skills.lock` pins adapted upstream skills | `lib/install/skills.py` |
| `skills/web-teardown/` | The `web-teardown` command (pinned tools, a run's capture, analysis and wipe) and a reference per question; private data in `~/.local/state/web-teardown`, tools in `~/.local/share/web-teardown/tools` | `lib/install/skills.py` (links), `config/cloud.json` (local only) |
| `scripts/statusline.py` | The status line Claude Code and Antigravity run as `ai-dotfiles statusline`: folder, branch and worktree, model with effort, version, context left, rate limits and cost. Codex lists the same items in `tui.status_line`. `statusline.ts` is Pi's footer, the same lines drawn natively; both pass the golden cases in `scripts/tests/statusline_cases.json` | `lib/install/settings.py` (the `statusLine` keys); `lib/install/skills.py` (Pi's link) |
| `skills/worktree-guard/` | The hook that, in a repo switched on, keeps each task in its own worktree and each worktree to one session, and the `ai-dotfiles worktree` commands; `limits.json` holds how many unshipped worktrees a repo may have | its `feature.json`, read by the door and `lib/install/hooks.py` |
| `skills/worktree-flow/` | `/worktree-flow`, the person's toggle of a repo's flow switch, after their yes in a macOS dialog or, on Linux, at their terminal | `lib/install/skills.py` |
| `features/small-commits/` | The hook that gates `git commit` on size (300 lines warn, 600 wall), subject and trailers, and the `ai-dotfiles commit check` command | its `feature.json`, read by the door, `lib/commands.py` and `lib/install/hooks.py` |
| `features/herdr-title/` | The hook that, inside a Herdr pane, labels the agent's row in the sidebar type › status › result (`execute › wait › ask`) at each prompt, turn end, dialog and resume, and sorts the rows that need the person to the top: at once where a rule decides, else by Haiku through a headless `claude -p` | its `feature.json`, read by the door and `lib/install/hooks.py` |
| `features/herdr-title/labels.json` | The ten types and their meanings, the label's words, the command words and skills that decide a type at once, how a prompt the user did not type starts, what makes a turn end ask or fail at once, and both model instructions (type, turn end) | `features/herdr-title/scripts/herdr_title.py` (read on every call) |
| `skills/portable-plugin/` | The rules a plugin's files follow to run in all four CLIs, the check, and the release step | `lib/install/skills.py` |
| `skills/git/` | A bundle: the git step skills (`push-branch`, `open-pr`, `approve-pr`, `archive-tag`, `merge-pr`, `prune-branch`), each with its own script, `approve`, which runs them in order, and `ship-pr`, an agent's finish in its worktree (checks, push, PR, worktree deleted); `scripts/git_run.py` is the runner they share | `lib/install/skills.py` (each linked by its own name); its `feature.json` (commands only), read by `lib/commands.py` |
| `scripts/agent_hooks.py` | Every CLI's hook format behind one interface, for the door, and the Event that gives a feature the command, its folder and the files of a call; `agent_hooks.ts` is Pi's extension, which sends each event to the door | `lib/install/skills.py` (Pi's link) |
| `lib/` | What the features and the installer share: `features.py` finds each feature by the `feature.json` in its folder (its hooks per CLI, their order, budgets, the cloud answer); `door.py` is `ai-dotfiles hook`, the one call per event that runs every feature wanting it; `commands.py` runs the commands a declaration adds and prints `--help` from them; `adapters/` holds, one per CLI, what differs on the hook side (tool names, where a call names its command and files, patch headers, hook events) and on the install side (settings format, the `mcp add` command and key, a file that shadows the instructions, the hook file's shape, an extension file, the hooks approval a CLI asks) | `scripts/ai-dotfiles` (`hook`, any other command), `lib/install/hooks.py` |
| `scripts/ai-dotfiles` | Global command: runs the door's own steps and hands every other word to `lib/commands.py`; `ai-dotfiles --help` lists them all | `lib/install/skills.py` |
| `lib/install/installer.py` | What every step shares: reading `ai-clis.json`, safe writes | — |
| `lib/install/steps.py`, `lib/install/run.py` | `steps.py` is the one ordered list of the install steps (`STEPS`) and the options each step gets; each step module adds `SUMMARY`, `UNDO`, `execute(options)` and optionally `CLOUD_SKIP`, `checks(options)`. `run.py` is `install`, `uninstall` (reversed), `check` (the healthcheck's step lines) and `help` over that list | `scripts/install.sh`, `scripts/uninstall.sh`, `scripts/healthcheck.sh` |
| `lib/install/hooks.py` | One door entry per event in each CLI's native hook file, from the features' declarations; ours are found by their command; each feature's old entries and other retired ones taken out; the door's Python linked | — |
| `lib/install/plugins.py` | Each listed plugin at its release tag through each CLI's own plugin manager, read back after; each manifest checked at its tag (name, dependencies); its bin/ commands linked into `~/.local/bin` from a checkout at the tag; a receipt tells installed from taken over; every outside command through one runner | — |
| `lib/install/launchd.py` | Removes the daily-log pass's LaunchAgent it once scheduled, found by its marker; the daily-log plugin schedules its own (`daily-log schedule`) | — |
| `package.json`, `bin/ai-dotfiles.js`, `bin/pack.js`, `install.sh` | The installer's package and its command (#208): `npx ai-dotfiles [check]`, typed in a person's folder, fetches the installer and the plugins into a temporary folder (`npm pack --ignore-scripts`), runs that installer's `install.sh` (Python 3.11: `python3 -m helper` with `lib/` on the path) and removes the folder; `install.sh` is also run by hand from a bundle; `npx ai-dotfiles pack` (`pack.js`, #210) writes that bundle, `bundle.tgz`, into the folder: the installer and every named plugin, with their checksums, nothing of the folder | a person, through `npx` |
| `lib/helper/` | The portable helper (spec #191), built beside the installer it replaces at the switch: `command.py` is what `install.sh` runs (`init`, `run`, `check`, `needed`, `record`, and `pack`'s `named` and `seal`); `bundle.py` is a bundle's record (`bundle.json`) and what a run from one holds each item to; `init.py` writes a person's folder from the machine (the found apps, every feature, the first rules file, each app's declared `home` files); `run.py` takes a person's folder, the fetched items and a home folder, returns the plan as records and, applied, writes real files (`home/`'s copied path for path), the lock and the receipt; `folder.py` reads and checks `config.json`; `security.py` is the security check each new or changed plugin passes before it is placed; `pipe.py` runs the person's own steps (`nodes/` scripts named in `pipe`) on each plugin's temporary copy; `settings.py` merges `config.json`'s settings keys into each app's settings file, through `settings_file.py`, the key-by-key text edits the installer shares; `mcp.py` adds its MCP servers through each app's command, or its file when the app is missing; `core.py` copies the named core features' code (`core.json` lists it) into `~/.local/share/ai-dotfiles/<version>/`, links the command and their skills into it and writes the door's entries through `lib/hook_entries.py`, which the installer shares; `adapt.py` writes a plugin's skills, commands and personas in each app's format; `apps/<id>.json` declares each app it knows (where it reads each kind of thing, the command that tells it is installed), read by `apps.py`. The fields are in `docs/helper-folder.md` | `install.sh` (`python3 -m helper`), run by `npx ai-dotfiles` |
| `docs/upstream/` | Machine-written docs mirrors with their indexes (`INDEX.md`, `MIRROR-INDEX.*`), and skill catalogs | `scripts/upstream/` (weekly workflow) |
| `docs/agents/` | Where the engineering skills (`to-spec`, `to-tickets`, `triage`) publish and read: issue tracker, triage labels, domain docs | `skills/setup-agent-skills/` (`/setup-agent-skills`) |
| `scripts/tests/` | Unit tests for the scripts and the skills' helpers | — |
| `LICENSE`, `THIRD-PARTY-NOTICES.md`, `LICENSES/` | This repo's MIT license; every other author's license (adapted skills, docs mirrors) and the license texts | — |

`scripts/install.sh` runs the install steps listed in `lib/install/steps.py` (`--help` names them),
`scripts/uninstall.sh` reverses them; `scripts/healthcheck.sh` verifies live state. A new step is
one module in `lib/install/` and one line in `steps.py`. `docs/` holds `how-it-works.md`, the mirror,
`agents/`, the engineering skills' setup, and `helper-folder.md`, the fields of a person's folder.

## Rules for changes

- Shared behavior, native differences: do not emulate a feature a CLI lacks; document it.
- A feature never names a CLI: what differs is an adapter's (`lib/adapters`); the feature reads the Event and asks the adapter. `scripts/tests/test_cli_rule.py` fails on one that does and holds the short allow-list.
- `config/global-agents.md` holds only rules that apply in every repository and every CLI.
  Keep it free of `@` imports and HTML comments: Claude parses them, the other CLIs do not.
- Never symlink a CLI's settings file (the CLIs write back to them); add keys to
  `cli-settings.json`, under `enforce` for settings this repo owns (safety, the status line) or
  `default` for model choices and any value the CLI writes back (an enforced one never settles).
- Logic two skills need lives in one skill (its `scripts/`); the others import it, never copy
  it. Code every step of a bundle needs goes in the bundle's `scripts/`. A bundle
  (`skills/git/`) is this repo's grouping only: the CLIs read one level of skill folders, so
  the installer links each skill in it by its own name.
- The Mac's lists live in `config/`; a feature's own live beside it (`features/herdr-title/labels.json`).
  CLIs and their paths are in `ai-clis.json`, documentation sources in `upstream-docs.json`;
  scripts keep only how each is applied.
- Never edit `docs/upstream/` by hand; the weekly sync rebuilds it. Agents read it through
  the `upstream-docs` skill; `collect-docs` adds a source.
- A newer upstream version of a pinned skill replaces ours: remove it, add theirs, re-apply
  its `local_edits` from `skills/skills.lock`, and update `which-skill` (a test checks it).
- A skill a cloud session cannot run (it needs the Mac, or a GitHub call the cloud refuses)
  gets its reason in `config/cloud.json`.
- Keep `config/`, `lib/` and `scripts/` free of machine paths (`/Users/<name>`, `/opt/homebrew`);
  a test enforces this.
- No credentials in this repo. Per-project rules belong to each project, not here.
- A new adapted skill or docs source gets a row in `THIRD-PARTY-NOTICES.md` and, for a new
  license, its text in `LICENSES/`.
- Every installer writes by default, previews with `--dry-run`, has `--uninstall`, is
  idempotent, backs up before writing, refuses to overwrite what it did not create, and
  rolls back on failure. Keep it that way and test it.

## Verify

```bash
python3 scripts/run_tests.py                       # Python 3.11+
shellcheck install.sh scripts/*.sh scripts/cloud/*.sh scripts/ai-dotfiles
```

## Agent skills

### Issue tracker

GitHub Issues on `jasonsie/ai-dotfiles`, through `gh`. See `docs/agents/issue-tracker.md`.

### Triage labels

The five defaults: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: the glossary and standing decisions are in `docs/how-it-works.md`; a design in progress, when there is one, is in `docs/plans/`. See `docs/agents/domain.md`.
