# Learn skill

Bring Antigravity's built-in learn command into this repo as a shared skill for all four CLIs.
Source: the mirrored `docs/upstream/antigravity/commands/learn.md`; the prompt itself is not on
disk, so the skill is our own text written from that page. A design record; deleted once the
D2 check is done (no `docs/how-it-works.md` section: it does not describe single skills).

## Decisions

- D1. A new skill of its own, not a step added to `retro`. Retro stays a clean upstream pin
  (no `local_edits`) and keeps one job: improve the environment. This skill saves one lesson
  as a rule or skill. `which-skill` gets a look-alike line for the two.
- D2. Named `learn`, the same in every CLI, knowing it shares the name of Antigravity's
  built-in command and the docs don't say which wins. Check after install: run `/learn` in
  Antigravity and note which one answers.
- D3. A lesson for every repo lands as a PR on ai_dotfiles: `/learn` makes a worktree here
  (`worktree new docs/learn-<slug>`), edits `config/global-agents.md` or `skills/` there, and
  runs `ship-pr`; the person approves by number. Why: each CLI's global rules and skills are
  links into this repo's main checkout, which the guard closes to edits from any session.
- D4. A lesson for one project: a rule goes in the project's `AGENTS.md` (all four CLIs read
  it); a skill goes in `.agents/skills/<name>/` (Codex, Pi, Antigravity) with a
  `.claude/skills/<name>` link to it, since Claude Code reads only `.claude/skills/`. No Claude
  memory: the other CLIs would never see it. The edit follows the project's own flow
  (worktree when on, branch when off).
- D5. The proposal is one chat message: rule or skill, scope, target file, why, and the exact
  text or diff. The person changes it by replying; nothing is written before their "yes". A
  global lesson then goes up as a PR too (D3), a second check.
- D6. Only the person starts it (`disable-model-invocation: true`), as in Antigravity. An
  agent may suggest "worth a `/learn`?" but does not load it.
- D7. Runs in cloud sessions; no `config/cloud.json` entry. A project lesson is written as
  usual; a global one stops at the approved text with a line to bring it to ai_dotfiles from
  the Mac (`worktree new` and `ship-pr` are Mac-only). The skill tells the cloud by
  `ai-dotfiles worktree --help` failing: a cloud install leaves out local-only skills' commands.
- D8. Our own words, written from the design the page describes (find the lesson, rule or
  skill, update over duplicate, propose before writing, say so and stop when nothing is
  reusable; a focus after `/learn` skips the search). It ends with a credit line to
  antigravity.google/docs/commands/learn. No notices row: the Antigravity docs carry no open
  license (`THIRD-PARTY-NOTICES.md`), so no text is copied.

## Build

- `skills/learn/SKILL.md`, per D1–D8, written with `writing-for-agents`.
- `which-skill`: a situation row and a look-alike line against `retro` (a test checks it).
- After install: run `/learn` in Antigravity to see which one answers (D2).
