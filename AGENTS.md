# ai-dotfiles — maintainer notes

This repo is the **installer** that sets up a person's AI tools from a folder they own, and the core
features it can turn on. The owner's folder is the repo jasonsie/my-config; their rules, settings and plugin
list live there, not here. The mechanism, layout, glossary and standing decisions are in
[docs/how-it-works.md](docs/how-it-works.md); earlier decisions are in git history.
Every CLI reads this file as the project's instructions; there is no `CLAUDE.md`.

## Map

| Path | What | Applied by |
|---|---|---|
| `config/cloud.json` | The skills cloud sessions leave out, each with the reason, and the plugins a cloud environment clones, each at its pin | `lib/installer/cloud.py` (the skills), `scripts/cloud/setup.sh` (the plugins) |
| `scripts/cloud/` | A cloud environment's setup: `environment.sh`, pasted on claude.ai, clones this repo and runs `setup.sh` (the `ai-dotfiles` command, `config/cloud.json`'s plugins at their pins, and the hook by which a session with `AI_DOTFILES_FOLDER` set runs the installer on that folder, which brings rules, settings and skills) | the cloud environment |
| `.claude/settings.json` | The hooks a cloud session on this repo runs ("Cloud sessions" in how-it-works) | the cloud session |
| `config/upstream-docs.json` | The documentation sources mirrored for agents: each CLI's docs, Google's and Meta's style and docs-writing guides, a `when` label per page | `scripts/upstream/sync-upstream.py` (weekly workflow) |
| `skills/` | This repo's own skills, one core feature each (`lib/installer/core.json`); `skills.lock` pins adapted upstream skills; `which-skill` here is not installed (the installer generates its own) | `lib/installer/core.py` (links) |
| `starter/` | What `init` writes into a new person's folder: `config.json` (only the keys `init` takes from it) and `gitignore` (no dot, since `npm pack` leaves a `.gitignore` out) | `lib/installer/init.py` |
| `skills/web-teardown/` | The `web-teardown` command (pinned tools, a run's capture, analysis and wipe) and a reference per question; private data in `~/.local/state/web-teardown`, tools in `~/.local/share/web-teardown/tools` | `lib/installer/core.py` (links), `config/cloud.json` (local only) |
| `features/statusline/` | `statusline.py`, the status line Claude Code and Antigravity run as `ai-dotfiles statusline`: folder, branch and worktree, model with effort, version, context left, rate limits and cost. Codex lists the same items in `tui.status_line`. `statusline.ts` is Pi's footer, the same lines drawn natively; both pass the golden cases in `features/statusline/tests/statusline_cases.json` | its `feature.json`; `lib/installer/apps/` (the `statusLine` keys); `lib/installer/core.py` (copy, Pi's link) |
| `features/worktree-guard/` | The hook that, in a repo switched on, keeps each task in its own worktree and each worktree to one session, and the `ai-dotfiles worktree` commands; `limits.json` holds how many unshipped worktrees a repo may have. `worktree-flow/` is `/worktree-flow`, the person's toggle of a repo's flow switch, after their yes in a macOS dialog or, on Linux, at their terminal | its `feature.json`, read by the door and `lib/installer/core.py` |
| `features/small-commits/` | The hook that gates `git commit` on size (300 lines warn, 600 wall), subject and trailers, and the `ai-dotfiles commit check` command | its `feature.json`, read by the door, `lib/commands.py` and `lib/installer/core.py` |
| `features/herdr-title/` | The hook that, inside a Herdr pane, labels the agent's row in the sidebar type › status › result (`execute › wait › ask`) at each prompt, turn end, dialog and resume, and sorts the rows that need the person to the top: at once where a rule decides, else by Haiku through a headless `claude -p` | its `feature.json`, read by the door and `lib/installer/core.py` |
| `features/herdr-title/labels.json` | The ten types and their meanings, the label's words, the command words and skills that decide a type at once, how a prompt the user did not type starts, what makes a turn end ask or fail at once, and both model instructions (type, turn end) | `features/herdr-title/scripts/herdr_title.py` (read on every call) |
| `skills/portable-plugin/` | The rules a plugin's files follow to run in all four CLIs, the check, and the release step | `lib/installer/core.py` |
| `features/upstream-docs/` | The `upstream-docs` skill, which finds a page of the mirror and shows a section | its `feature.json` (no hooks), `lib/installer/core.py` (copies the mirror with it) |
| `features/git/` | A bundle: the git step skills (`push-branch`, `open-pr`, `approve-pr`, `archive-tag`, `merge-pr`, `prune-branch`), each with its own script, `approve`, which lands a PR by number through `approve-pr`, `archive-tag`, `merge-pr` and `prune-branch`, and `ship-pr`, an agent's finish in its worktree (checks, push, PR, worktree deleted); `scripts/git_run.py` is the runner they share | `lib/installer/core.py` (each linked by its own name); its `feature.json` (commands only), read by `lib/commands.py` |
| `scripts/agent_hooks.py` | Every CLI's hook format behind one interface, for the door, and the Event that gives a feature the command, its folder and the files of a call; `agent_hooks.ts` is Pi's extension, which sends each event to the door | `lib/installer/core.py` (Pi's link) |
| `lib/` | What the features and the installer share: `features.py` finds each feature by the `feature.json` in its folder (its hooks per CLI, their order, budgets, the cloud answer); `door.py` is `ai-dotfiles hook`, the one call per event that runs every feature wanting it; `commands.py` runs the commands a declaration adds and prints `--help` from them; `adapters/` holds, one per CLI, what differs on the hook side (tool names, where a call names its command and files, patch headers, hook events) and on the install side (the hook file's shape, an extension file, the hooks approval a CLI asks) | `scripts/ai-dotfiles` (`hook`, any other command), `lib/hook_entries.py` |
| `scripts/ai-dotfiles` | Global command: runs the door's own steps and hands every other word to `lib/commands.py`; `ai-dotfiles --help` lists them all | `lib/installer/core.py` |
| `package.json`, `bin/ai-dotfiles.js`, `bin/pack.js`, `install.sh` | The installer's package and its command (#208; the bare npm name is unregistered, so type `npx github:jasonsie/ai-dotfiles#v<version>` wherever this row says `npx ai-dotfiles`): `npx ai-dotfiles [check]`, typed in a person's folder, fetches the installer and the plugins into a temporary folder (`npm pack --ignore-scripts`), runs that installer's `install.sh` (Python 3.11: `python3 -m installer` with `lib/` on the path) and removes the folder; `install.sh` is also run by hand from a bundle; `npx ai-dotfiles pack` (`pack.js`, #210) writes that bundle, `bundle.tgz`, into the folder: the installer and every named plugin, with their checksums, nothing of the folder | a person, through `npx` |
| `lib/installer/` | The installer (spec #191): `command.py` is what `install.sh` runs (`init`, `run`, `check`, `needed`, `record`, and `pack`'s `named` and `seal`); `bundle.py` is a bundle's record (`bundle.json`) and what a run from one holds each item to; `init.py` writes a person's folder from the machine (the found apps, every feature, the first rules file, each app's declared `home` files); `run.py` takes a person's folder, the fetched items and a home folder, returns the plan as records and, applied, writes real files (`home/`'s copied path for path), the lock and the receipt; `folder.py` reads and checks `config.json`; `security.py` is the security check each new or changed plugin passes before it is placed; `requires.py` holds a plugin's declared dependencies to the plugins `config.json` names; `pipe.py` runs the person's own steps (`nodes/` scripts named in `pipe`) on each plugin's temporary copy; `settings.py` merges `config.json`'s settings keys into each app's settings file, through `settings_file.py`, the key-by-key text edits; `mcp.py` adds its MCP servers through each app's command, or its file when the app is missing; `core.py` copies the named core features' code (`core.json` lists it) into `~/.local/share/ai-dotfiles/<version>/`, links the command and their skills into it and writes the door's entries through `lib/hook_entries.py`; `guards.py` names in the plan what on the machine would undo a write (a rules override, a moved app folder, a hidden default model); `adapt.py` writes a plugin's skills, commands and personas in each app's format; `apps/<id>.json` declares each app it knows (where it reads each kind of thing, the command that tells it is installed), read by `apps.py`. The fields are in `docs/installer-folder.md` | `install.sh` (`python3 -m installer`), run by `npx ai-dotfiles` |
| `docs/upstream/` | Machine-written docs mirrors with their indexes (`INDEX.md`, `MIRROR-INDEX.*`), and skill catalogs | `scripts/upstream/` (weekly workflow) |
| `docs/agents/` | Where the engineering skills (`matt-to-spec`, `matt-to-tickets`, `matt-triage`) publish and read: issue tracker, triage labels, domain docs | the `mattpocock-skills` plugin's `matt-setup-agent-skills` skill (`/matt-setup-agent-skills`) |
| `scripts/tests/` | Unit tests for the scripts and the skills' helpers | — |
| `LICENSE`, `THIRD-PARTY-NOTICES.md`, `LICENSES/` | This repo's MIT license; every other author's license (adapted skills, docs mirrors) and the license texts | — |

`docs/` holds `how-it-works.md`, the mirror,
`agents/`, the engineering skills' setup, and `installer-folder.md`, the fields of a person's folder.

Matt's skills are named `matt-…` where agent-setup installs them; without agent-setup, and in a cloud session,
they keep their old names: drop the prefix.

## Rules for changes

- Shared behavior, native differences: do not emulate a feature a CLI lacks; document it.
- A feature never names a CLI: what differs is an adapter's (`lib/adapters`); the feature reads the Event and asks the adapter. `scripts/tests/test_cli_rule.py` fails on one that does and holds the short allow-list.
- A person's global rules are their folder's `rules.md`: only rules that apply in every repository and every
  CLI, free of `@` imports and HTML comments (Claude parses them, the other CLIs do not).
- Never symlink a CLI's settings file (the CLIs write back to them). A person's keys are in their
  `config.json`, `apps.<id>.settings`: `enforce` for safety, `default` for model choices and any value the
  CLI writes back (an enforced one never settles). A feature's own keys are `feature_settings` in
  `lib/installer/apps/`.
- Logic two skills need lives in one skill (its `scripts/`); the others import it, never copy
  it. Code every step of a bundle needs goes in the bundle's `scripts/`. A bundle
  (`features/git/`) is this repo's grouping only: the CLIs are not given the group (Claude Code reads one
  level of skill folders; Codex looks deeper but lists a skill once by its real path), so the installer links
  each skill in it by its own name.
- This repo's lists live in `config/` (`cloud.json`, `upstream-docs.json`); a feature's own live beside it
  (`features/herdr-title/labels.json`). Where an app reads things is `lib/installer/apps/<id>.json`; scripts keep
  only how each is applied.
- Never edit `docs/upstream/` by hand; the weekly sync rebuilds it. Agents read it through
  the `upstream-docs` skill; `collect-docs` adds a source.
- A newer upstream version of a pinned skill replaces ours: remove it, add theirs, re-apply its `local_edits` from
  `skills/skills.lock`, and update `skills/which-skill` (the installer places its own generated one, not this; a test
  still holds it to `skills/`).
- A skill a cloud session cannot run (it needs the Mac, or a GitHub call the cloud refuses)
  gets its reason in `config/cloud.json`.
- Keep `bin/`, `config/`, `features/`, `lib/`, `scripts/`, `starter/` and `install.sh` free of machine paths
  (`/Users/<name>`, `/opt/homebrew`); a test enforces this.
- No credentials in this repo. Per-project rules belong to each project, not here.
- A new adapted skill or docs source gets a row in `THIRD-PARTY-NOTICES.md` and, for a new
  license, its text in `LICENSES/`.
- The installer shows its plan before it writes, and `check` writes nothing. It is idempotent. It backs up a file
  that is not its own, or that changed since it wrote it, before replacing or removing it (and an app's settings, MCP
  or hook file before rewriting it), and waits for a key (when a terminal is there) before it replaces one it did not
  write, or removes one. A link or folder in the way stops the run. It removes only what its receipt lists, so a name
  gone from `config.json` is the way to remove something. A failure puts back what was written. Keep it that way and
  test it.

## Verify

```bash
python3 scripts/run_tests.py                       # Python 3.11+
shellcheck install.sh scripts/cloud/*.sh scripts/ai-dotfiles
```

## Agent skills

### Issue tracker

GitHub Issues on `jasonsie/ai-dotfiles`, through `gh`. See `docs/agents/issue-tracker.md`.

### Triage labels

The five defaults: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: the glossary and standing decisions are in `docs/how-it-works.md`; a design in progress, when there is one, is in `docs/plans/`. See `docs/agents/domain.md`.
