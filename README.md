# ai-dotfiles

One repository that configures four AI coding CLIs on a Mac the same way: **Claude Code**,
**Codex CLI**, **Pi**, and **Antigravity** (CLI and IDE). You edit one set of rules, skills,
settings and MCP servers here; an installer links or merges them into each CLI's own folders.
Each CLI keeps its native format and features. Nothing is emulated: a feature one CLI lacks is
documented, not faked.

It is an opinionated personal setup, published so others can fork it. Expect to change the
rules in `config/global-agents.md`, the model defaults in `config/cli-settings.json`, and the
skill list to taste.

- How the pieces fit: [docs/how-it-works.md](docs/how-it-works.md)
- Notes for AI agents editing this repo: [AGENTS.md](AGENTS.md)
- Third-party code and docs it ships: [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)

## Try the new installer

A new installer is being built beside the old one ([spec #191](https://github.com/jasonsie/ai-dotfiles/issues/191)).
It sets up your AI tools from a folder you own, your config folder. You need Node with npm, Python 3.11 or
newer as `python3`, and `git`. Three commands take you from nothing to a first run:

```bash
mkdir my-config && cd my-config
npx ai-dotfiles init        # writes config.json, rules.md and home/ from what this machine has
npx ai-dotfiles             # shows the plan, waits for Enter when it replaces a file, then writes
```

`init` names the apps it finds, turns every core feature on and adds no plugin. Its `rules.md` is the first
global rules file it finds. Its `home/` holds your Ghostty, Herdr and Neovim config. Run `npx ai-dotfiles check`
to see the plan without writing anything. Every field of the
folder is in
[docs/installer-folder.md](docs/installer-folder.md).

For a machine with no network, run `npx ai-dotfiles pack` in the folder on one that has a network, and carry the
`bundle.tgz` it writes beside the folder. On the other machine:

```bash
tar -xzf bundle.tgz -C <any folder>
cd ~/my-config && <any folder>/ai-dotfiles-<version>/install.sh        # or: install.sh check
```

The package is not on npm yet, and its first release tag, `v0.1.0`, is not made. Until then the commands above
stop at the fetch.

## What it manages

| Source in this repo | What it holds | Where it lands |
|---|---|---|
| `config/ai-clis.json` | Which CLIs are on, and the path each one reads for instructions, settings, MCP, skills and hooks | Drives every step below; a CLI switched off is cleaned out |
| `config/global-agents.md` | Rules loaded in every project by every CLI | Symlinked as `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `~/.pi/agent/AGENTS.md`, `~/.gemini/GEMINI.md` |
| `config/cli-settings.json` | `enforce`: settings this repo owns (safety settings, the status line), restored on every install. `default`: values the CLI writes back itself (model choices, consent to a permission dialog), written only when the CLI has none | Merged into each CLI's settings file (never symlinked, because CLIs write to these files) |
| `config/mcp-servers.json` | MCP servers every CLI should have (today: context7 for library docs) | `claude`, `codex` and `pi mcp add`; merged into Antigravity's `mcp_config.json` |
| `config/plugins.json` | The plugins every Mac gets: each one's GitHub repo, exact version and target CLIs (today: daily-log, mattpocock-skills, web-clipper and zkfy, each for all four) | Each CLI's own plugin manager at the release tag; a plugin's `bin/` commands in `~/.local/bin` from a checkout at that tag |
| `skills/<name>/` | Shared skills. Skills adapted from other repos are pinned in `skills/skills.lock` with source, commit and license | Symlinked into `~/.claude/skills`, `~/.agents/skills` (Codex and Pi), `~/.gemini/config/skills` |
| `features/worktree-guard/` | A hook that, in a repo switched on, keeps each task in its own git worktree and each worktree to one session | Hook entries in each CLI's hook file (Codex runs it only after approval in `/hooks`); a Pi extension; `ai-dotfiles worktree` commands |
| `features/small-commits/` | A hook that gates `git commit` on size, subject and trailers | Hook entries in each CLI's hook file (Codex runs it only after approval in `/hooks`); a Pi extension; `ai-dotfiles commit check` |
| `features/herdr-title/` | A hook that, inside a [Herdr](https://herdr.dev) pane, labels the agent's row in the sidebar with what your prompt is for, whose move it is and what the move is: `execute › run` while it works, `execute › wait › ask` when it waits for your answer; rows that need you sort to the top. The words and what decides them are `features/herdr-title/labels.json` | Hook entries in Claude Code's and Codex's hook files (Codex runs it only after approval in `/hooks`); a Pi extension. Antigravity has no hook for a submitted prompt. The sidebar rows that draw the tag are set by hand in Herdr's own config |
| `features/git/` | The git skills: `approve` lands a branch the user reviewed (push, PR, approval by the repo's reviewer account, archive tag, merge, branch deleted), each step a skill of its own | Linked by name like every skill; `ai-dotfiles approve`, `ai-dotfiles git <step>`; the reviewer is cached per repo in `git config --local approve.reviewer` |
| `features/statusline/statusline.py` | The status line Claude Code and Antigravity draw: folder, branch and worktree, model with effort, version, context left, rate limits and cost | `statusLine` in both settings files runs `ai-dotfiles statusline`; Codex lists the same items in `tui.status_line`; Pi's footer has them built in |
| `config/upstream-docs.json` | The documentation sources mirrored into `docs/upstream/` | Refreshed weekly by a GitHub Action |
| `docs/upstream/` | Machine-written mirrors of each CLI's official docs and of Google's and Meta's style guides, with indexes | Read by agents through the `upstream-docs` skill; never installed |

Not managed, on purpose: credentials, sessions, plugins outside the list, local approvals and
trust decisions, and per-project rules. Each project keeps its own `AGENTS.md`.

## Requirements

- macOS. The paths in `config/ai-clis.json` are the CLIs' macOS defaults.
- Python 3.11 or newer. The stock `/usr/bin/python3` is too old; `brew install python`.
- Any subset of the four CLIs. Switch the others off in `config/ai-clis.json`.

## Install

```bash
git clone https://github.com/jasonsie/ai-dotfiles.git
cd ai-dotfiles
bash scripts/install.sh --dry-run   # preview: what would change, nothing written
bash scripts/install.sh             # apply; every file it touches is backed up first
ai-dotfiles check                   # read the live state back
```

The first run links `ai-dotfiles` into `~/.local/bin`, beside each plugin's commands, such as
`daily-log`. From then on:

```bash
ai-dotfiles [install]     # apply the setup (idempotent: a second run reports 0 changes)
ai-dotfiles update        # fast-forward this repo on main, then install
ai-dotfiles uninstall     # remove every link into this repo and every hook entry it wrote
ai-dotfiles check         # healthcheck
ai-dotfiles --help        # every command, printed from the features' declarations
```

Flags for `install`: `--dry-run` previews, `--target=<cli>` limits a run to one CLI,
`--instructions-only` links only the instruction files. An existing global instruction file
the installer did not create is left alone until you pass `--replace-instructions`.
Backups go to `~/.local/state/ai-dotfiles/`.

Uninstall restores the instruction files from before the first install and removes links,
hook entries and Pi's extension. Settings keys and MCP servers stay, because they could be
yours. After an uninstall, deleting the clone breaks nothing.

## Make it yours

- **Switch a CLI on or off.** Set `on` in `config/ai-clis.json`, then run `ai-dotfiles`.
- **Change a global rule.** Edit `config/global-agents.md`. It is live in every CLI at once,
  through the symlinks. Keep only rules that hold in every repository and every CLI.
- **Change a setting.** Add the key to `config/cli-settings.json` under `enforce` (always
  restored) or `default` (first install only), then run `ai-dotfiles`.
- **Add a skill.** Create `skills/<name>/SKILL.md`, then run `ai-dotfiles`. For a skill
  adapted from another repository, add its source, commit and license to `skills/skills.lock`
  and keep its LICENSE file in the skill folder.
- **The daily log.** The [daily-log plugin](https://github.com/jasonsie/daily-log-plugin)
  writes a daily work journal; this repo installs it at its pin. Schedule its 04:00 pass once
  with `daily-log schedule`; the plugin's README has the rest.
- **Review the weekly upstream pull request.** Every Monday a GitHub Action refreshes
  `docs/upstream/` and opens a pull request from the `upstream-sync` branch. Its description
  lists which mirrored pages changed, which changes touch this setup, and which pinned skills
  changed upstream.
- **Anything machine-specific** lives in the CLI itself. The installer leaves it alone.

## Skills included

Twenty-two skills install into every CLI from this repo, and the `mattpocock-skills` plugin adds
twenty-nine: [mattpocock/skills](https://github.com/mattpocock/skills) (MIT), lightly adapted
so the same file works in all four CLIs, from the owner's fork
[sieener/skill](https://github.com/sieener/skill). `onboard` comes from
[affaan-m/ECC](https://github.com/affaan-m/ECC) (MIT); `skills/skills.lock` records the
adaptations kept here. The `which-skill` skill routes between them all. Skills written for this repo include `worktree-guard`, `small-commits`,
`herdr-title`, the git skills (`approve` and its steps), `upstream-docs`, `collect-docs`,
`house-style`, `tutor` and `portable-plugin`.

## Verify a change

```bash
python3 scripts/run_tests.py
shellcheck scripts/*.sh scripts/ai-dotfiles
bash scripts/install.sh --dry-run        # expect 0 changes on a configured Mac
bash scripts/healthcheck.sh
```

CI runs the first two on every push.

## License

MIT. See [LICENSE](LICENSE). Adapted skills keep their authors' licenses in their folders, and
the docs mirrors under `docs/upstream/` keep their sources' terms; both are listed in
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). The repository began as a fork of
[zeuikli/claude-code-workspace](https://github.com/zeuikli/claude-code-workspace) (MIT); no
files from it remain.
