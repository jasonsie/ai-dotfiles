# Rename to agent-setup

`ai-dotfiles` becomes `agent-setup`: the repo, the package, the command and the folders it keeps on a machine.
Why: the dotfiles live in a person's own folder; this repo is the tool that puts them on a machine, a new computer
or a VM. The owner agreed on the name on 2026-12-16. Nothing is renamed yet.

This plan goes into `docs/how-it-works.md` and is deleted once step 9 is done.

## What changes

| Today | After |
|---|---|
| `github:jasonsie/ai-dotfiles` | `github:jasonsie/agent-setup` |
| package `ai-dotfiles`, `bin/ai-dotfiles.js` | `agent-setup`, `bin/agent-setup.js` |
| command `ai-dotfiles`, `scripts/ai-dotfiles` | `agent-setup`, `scripts/agent-setup` |
| `~/.local/share/ai-dotfiles/`, `~/.local/state/ai-dotfiles/` | the same under `agent-setup` |
| hook entries `~/.local/bin/ai-dotfiles hook …` | `~/.local/bin/agent-setup hook …` |
| Antigravity's `ai-dotfiles-hook-*`, Pi's `ai-dotfiles-*.ts` | `agent-setup-hook-*`, `agent-setup-*.ts` |
| `AI_DOTFILES_*` variables | `AGENT_SETUP_*` |
| `/opt/ai-dotfiles*` in a cloud session | `/opt/agent-setup*` |
| bundle folder `ai-dotfiles-<version>/` | `agent-setup-<version>/` |

About 550 mentions in 88 files, the docs mirror left out.

**What keeps the old name**

- The checkout folder `~/Developer/mine/ai/ai_dotfiles`. Claude's memory and Codex's trust are stored under that
  path, so moving it loses both.
- Tags `v0.1.x`, merged PRs, closed plans and journal entries.
- `com.ai-dotfiles.daily-log-day` in the daily-log plugin, which looks for a job by its old label.

## Decisions

- **R1. The rename replaces D49**, which kept the old name until this repo and the app-side one are joined. Why not
  wait: each install and the npm release make a rename dearer. The cost: if the joined tool also installs apps,
  `agent-setup` may be too narrow.
- **R2. Two releases.** 0.1.7 understands both names and still writes the old one. 0.2.0 writes the new one. So
  there is a version to go back to that cleans up after 0.2.0; 0.1.6 would leave dead hook entries behind.
- **R3. The old command stays as a link until 0.3.0.** A session already open calls the old path. Every hook ends in
  `|| true`, so with the link gone its guards would stop without a word.
- **R4. The two folders are moved, and a link is left at each old path.** They hold worktree claims, backups and the
  three plugin checkouts that `daily-log`, `vault-knowledge` and `web-clipper` run from. The move is in the plan the
  run shows, and is undone when the run fails. If both folders exist, nothing is moved and the plan says so.
- **R5. Variables that cross versions are set under both names.** `npx` can run one version's fetcher with another
  version's installer, and a cloud session does so from the day the rename lands until `my-config` moves. So
  `…_FETCHED` and `…_CLOUD` are set twice. The ones a person sets are read under either name, the new one first.
- **R6. The old hook entries count as ours**, so a run replaces them.

## Checked on 2026-12-16

- **Hooks.** This Mac's three hook files, renamed in memory. Without R6 every hook runs twice (Claude Code 10 old
  beside 10 new, Codex 6 and 6, Antigravity 1 and 1). With it, no old entry is left.
- **Old address.** GitHub redirects clone, fetch and push after a rename. `npm pack` also followed a moved repo's old
  address (`github:zeit/ms`, now `vercel/ms`), so `v0.1.6` should stay installable. Step 2 checks it on this repo.
- **Free names.** `agent-setup` is unused on npm and under `jasonsie`.

## Steps

Each PR lands before the next step starts.

1. **Understand both names** (agent; PR, tag `v0.1.7`). R5, R6, and the worktree guard reading either command. Land
   #353 first. *Done when* tests pass for an old fetcher with a new installer and the reverse, and for hook files
   holding either name.
2. **Rename the GitHub repo** (agent, after the owner's yes). Point the checkout's `origin` at the new address. Never
   create another repo called `ai-dotfiles`: that ends the redirects. *Done when* the old address still fetches
   `v0.1.6`.
3. **Switch the names** (agent; PRs split by folder to stay under the commit size limit). The table above, R3 and
   R4. *Done when* the full test suite and the Linux run pass.
4. **Update the text** (agent; PR). README, `AGENTS.md`, `docs/`, the skills. D49 and the Glossary say the new name.
   *Done when* a search finds the old name only in the list above and in the code for R3 to R6.
5. **Try it, then tag `v0.2.0`** (agent). In throwaway home folders: a new machine, an upgrade from 0.1.6, back to
   0.1.7, and an offline bundle. *Done when* a second run plans nothing in each.
6. **Move this Mac** (agent, then the owner). The agent edits `installer` in `my-config`, shows `check`, runs it, and
   points the three plugin commands at the new folder. Then the owner:
   - approves the changed hooks in Codex with `/hooks`; until then Codex runs without the guards;
   - changes the permission `Bash(ai-dotfiles approve:*)` to `Bash(agent-setup approve:*)`;
   - restarts open sessions.
7. **Move the cloud environment** (the owner, on claude.ai). Paste the new `scripts/cloud/environment.sh` and rename
   `AI_DOTFILES_FOLDER` to `AGENT_SETUP_FOLDER`. *Done when* a new session's setup report has no FAIL line.
8. **Update the other repos' text** (agent; one PR each): daily-log, zkfy, web-clipper and one app repo. The journal
   takes a project's name from its repo, so entries say `agent-setup` from step 2 on.
9. **Drop the old name** (agent; tag `v0.3.0`). The links and the second variable names go. *Done when* no hook file,
   link or cloud setting on either machine names `ai-dotfiles`.

## Going back

Before step 6: rename the repo back; no machine has changed. After it: type `0.1.7` into `config.json` and run
again. Codex asks for its approval once more.

## Open

- **Publish `agent-setup` on npm at 0.2.0?** Recommended. The short `npx agent-setup` would then work, and nobody
  else could take the name and have their code run when someone types it. It needs the owner's npm account. Without it,
  the `github:` address works as it does today.
