---
name: learn
description: Save a lesson from this session (a correction, a constraint the agent kept missing, a setup that finally worked) as a rule or a skill, through a proposal the person approves.
disable-model-invocation: true
argument-hint: "[the lesson to save] or nothing (finds it in the session)"
---

# Learn

Agents forget a session when it ends; a **lesson** survives only as a rule or a skill a later
session reads. Each step ends on its criterion.

## 1. Find the lesson

- **The person named it** (`/learn always run vitest with --pool=forks`): that is the lesson;
  go to step 2.
- **Bare `/learn`**: read the session for corrections ("no", "instead", "that failed"), set each
  failed attempt beside the fix that worked, and name the pivotal change and its root cause.

Done when you can state the lesson in one sentence with its root cause. When the session holds
nothing a later session would reuse, say so and stop.

## 2. Classify and scope

- **Rule**: a constraint to keep in mind always: a guardrail, an invariant, a format ("commits
  follow Conventional Commits", "never import `internal/` across packages").
- **Skill**: a procedure loaded on demand: steps, a flag combination, a cheat sheet ("how to
  regenerate the protobuf bindings and fix the three places they break").

- **Global**: holds in every repository and every CLI.
- **Project**: holds in this repository only. When unsure, project.

| | Project | Global (the ai_dotfiles repo) |
|---|---|---|
| Rule | the project's `AGENTS.md` (create it when missing) | `config/global-agents.md` |
| Skill | `.agents/skills/<name>/SKILL.md`, with a link `.claude/skills/<name>` → `../../.agents/skills/<name>` | `skills/<name>/SKILL.md` |

Every CLI reads the project's `AGENTS.md` and `.agents/skills/`, except Claude Code for skills,
which reads only `.claude/skills/`: hence the link. Each CLI's global instructions and skill
folders link to the global files; find the ai_dotfiles checkout by resolving the link of this
skill's own folder.

## 3. Find its home

Search the rules and skills in scope for one the lesson touches. Prefer an **update**: a rule or
skill that was used and failed, was stale, or missed this edge case gets the fix, never a second
file beside it. For a new file, read a neighbour and match its frontmatter and layout.

Done when you hold one target file, existing or new, and the exact text to add or change.

## 4. Propose

Send one message, then wait:

1. **Lesson**: the one sentence from step 1.
2. **Kind and scope**: rule or skill; project or global, and why.
3. **Target**: the file path, new or updated.
4. **Change**: the exact text, or a diff for an update.

The person changes it by replying; send the revised proposal each time. Write nothing until
they say yes.

## 5. Apply

- **Project**: edit in the project's own flow: in a repo whose worktree flow is on, the
  `worktree-guard` skill; otherwise a branch. Commit with the `small-commits` skill.
- **Global**: in the ai_dotfiles checkout, run `ai-dotfiles worktree new docs/learn-<slug>`,
  edit there following that repo's `AGENTS.md` (a rule in `config/global-agents.md` holds for
  every repository and every CLI; a new skill gets its `which-skill` line), commit, and run
  the `ship-pr` skill. Report the PR number: the person approves it like any other.
- **Global, and `ai-dotfiles worktree --help` fails** (a cloud session has no worktree
  commands): stop at the approved text, and tell the person to bring it to ai_dotfiles from
  the Mac.

Done when the change is committed, or the PR is open, or the person holds the global text.

Modeled on Antigravity's `/learn` command (https://antigravity.google/docs/commands/learn).
