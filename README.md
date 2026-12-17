# ai-dotfiles

An installer that sets up your AI tools from a folder you own, plus the features it can turn on. The tools:
**Claude Code**, **Codex CLI**, **Pi**, **Antigravity** (CLI and IDE), Gemini CLI and Copilot CLI, with
config files for Herdr, Ghostty and Neovim. You keep one folder with your rules, settings, MCP servers and
plugin list; the installer writes each tool's own files from it. Each tool keeps its native format and
features. Nothing is emulated: a feature one tool lacks is documented, not faked.

It is an opinionated personal setup, published so others can use or fork it.

**The default config and these plugins have moved to [agent-setup](https://github.com/jasonsie/agent-setup)**
(`npx github:jasonsie/agent-setup`): one repo, one default config, the same on every device. This repo stays
as reference and keeps running the features agent-setup does not carry yet. In agent-setup, Matt Pocock's
skills are named `matt-…`; here they keep their old names.

- How the pieces fit: [docs/how-it-works.md](docs/how-it-works.md)
- Every field of your folder: [docs/installer-folder.md](docs/installer-folder.md)
- Notes for AI agents editing this repo: [AGENTS.md](AGENTS.md)
- Third-party code and docs it ships: [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)

## Requirements

- macOS or Linux (WSL on Windows).
- Node 20.17 or newer in 20, or 22.9 or newer, with npm 11 or newer.
- Python 3.11 or newer as `python3`. The stock macOS one is too old; `brew install python`.
- `git`.

The apps themselves are yours to install. The installer writes their files either way, and names the ones it
did not find.

## Install

The package is not on npm yet, so name a release tag. `v0.1.9` is an example; use the newest `v` tag of this
repo.

```bash
mkdir my-config && cd my-config
npx github:jasonsie/ai-dotfiles#v0.1.9 init    # writes config.json, rules.md and home/ from what this machine has
npx github:jasonsie/ai-dotfiles#v0.1.9         # shows the plan, then writes
npx github:jasonsie/ai-dotfiles#v0.1.9 check   # shows the plan and writes nothing
```

`init` names the apps it finds, turns every core feature on and adds no plugin. Its `rules.md` is the first global
rules file it finds, and `home/` holds your Ghostty, Herdr and Neovim config. When a run would replace a file it did
not write, or remove one, it waits for Enter. It backs up a file that is not its own, or that changed since it wrote
it, before replacing or removing it. Commit the folder, except `.local/`, which `init` leaves out for you.

Without a network, run `pack` in the folder on a machine that has one, and carry the `bundle.tgz` it writes
beside the folder:

```bash
npx github:jasonsie/ai-dotfiles#v0.1.9 pack
# on the other machine
tar -xzf bundle.tgz -C <any folder>
cd ~/my-config && <any folder>/ai-dotfiles-<version>/install.sh        # or: install.sh check
```

## Update

Change a version in `config.json` (the installer's, or a plugin's) and run again. Versions are exact, and
nothing moves one but your edit. Going back is typing the earlier version. A name you take out of
`config.json` is taken off the machine on the next run, so there is no separate removal command.

## What it manages

| In your folder | Where it lands |
|---|---|
| `config.json`: `apps` (each with its `settings`), `features`, `plugins`, `mcp` | each app's skill, command and persona folders, settings file, MCP file and hook file; the core in `~/.local/share/ai-dotfiles/<version>/` and `~/.local/bin/ai-dotfiles` |
| `rules.md` | each app's global rules file, as a copy |
| `home/` | the same paths under your home folder, as copies |
| `nodes/` | your own pipe steps, run on each plugin |

The core features this repo ships:

| Feature | What it does |
|---|---|
| `worktree-guard` | In a repo switched on, keeps each task in its own git worktree and each worktree to one session; `ai-dotfiles worktree` commands. Codex runs its hook only after approval in `/hooks` |
| `small-commits` | Gates `git commit` on size, subject and trailers; `ai-dotfiles commit check` |
| `herdr-title` | Inside a [Herdr](https://herdr.dev) pane, labels the agent's row with what your prompt is for, whose move it is and what the move is (`execute › wait › ask`). The words are in `features/herdr-title/labels.json`. Antigravity has no hook for a submitted prompt. The sidebar rows that draw the label are set by hand in Herdr's own config |
| `git` | `approve <n>` lands a PR you reviewed (approval by the repo's reviewer account, archive tag, merge, branch deleted), each step a skill of its own; the reviewer is cached per repo |
| `statusline` | The status line in Claude Code and Antigravity (folder, branch and worktree, model, context left, rate limits, cost); Codex lists the same items; Pi's footer draws them |
| `upstream-docs` | Agents read the mirrored docs of each CLI and of Google's and Meta's style guides |
| one per skill of `skills/` | `collect-docs`, `herdr`, `house-style`, `learn`, `onboard`, `portable-plugin`, `tutor`, `web-teardown` |

`config/upstream-docs.json` lists the documentation sources a weekly GitHub Action mirrors into
`docs/upstream/`.

Not managed, on purpose: credentials, sessions, local approvals and trust decisions, app installs, and
per-project rules. Each project keeps its own `AGENTS.md`.

## Make it yours

Everything personal is in your folder, never in this repo.

- **Choose apps and features.** Add or remove a name in `apps` or `features`, then run again.
- **Change a global rule.** Edit `rules.md`, then run. Keep only rules that hold in every repository and CLI.
- **Change a setting.** Add the key under `apps.<id>.settings` as `{"enforce": value}` (put back every run) or
  `{"default": value}` (written only when missing).
- **Add a plugin.** Add `{"name", "source", "version"}` to `plugins`. Its skills, commands and personas are
  placed; its hooks, MCP servers and commands for PATH are not yet.
- **Add a skill to this repo.** Create `skills/<name>/SKILL.md`, then add it to `lib/installer/core.json` and
  `package.json`'s `files`. For a skill adapted from another repository, add its source, commit and license to
  `skills/skills.lock` and keep its LICENSE file in the skill folder.
- **Review the weekly upstream pull request.** Every Monday a GitHub Action refreshes `docs/upstream/` and
  opens a pull request from the `upstream-sync` branch. Its description lists which mirrored pages changed,
  which changes touch this setup, and which pinned skills changed upstream.
- **Anything machine-specific** lives in the app itself. The installer leaves it alone.

## Skills included

Each skill of this repo is part of a core feature and installs only when `config.json` names it. Plugins add
more: the owner's folder pins `mattpocock-skills`, [mattpocock/skills](https://github.com/mattpocock/skills)
(MIT), lightly adapted so the same file works in all four CLIs, from the owner's fork
[sieener/mattpocock-skills](https://github.com/sieener/mattpocock-skills). `onboard` comes from
[affaan-m/ECC](https://github.com/affaan-m/ECC) (MIT); `skills/skills.lock` records the adaptations kept here.
After a run the installer writes a `which-skill` that lists what is installed. Skills written for this repo
include `worktree-guard`, `small-commits`, `herdr-title`, the git skills (`approve` and its steps),
`upstream-docs`, `collect-docs`, `house-style`, `tutor` and `portable-plugin`.

## Verify a change

```bash
python3 scripts/run_tests.py
shellcheck install.sh scripts/cloud/*.sh scripts/ai-dotfiles
```

CI runs both on every push.

## License

MIT. See [LICENSE](LICENSE). Adapted skills keep their authors' licenses in their folders, and
the docs mirrors under `docs/upstream/` keep their sources' terms; both are listed in
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). The repository began as a fork of
[zeuikli/claude-code-workspace](https://github.com/zeuikli/claude-code-workspace) (MIT); no
files from it remain.
