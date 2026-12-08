# A person's folder: the fields

The helper is the command that sets up a person's AI tools from a folder they own. That folder holds three
files with fields: `config.json`, which the person writes; `config.lock.json`, which the helper writes and the
person commits; and `.local/installed.json`, the receipt, which the helper writes and git leaves out. This page
names every field of the three. The helper's code that reads them is `lib/helper/folder.py`.

The helper is being built (spec #191). Today it places three kinds of thing from each plugin, its skills,
commands and personas, the person's `rules.md`, the settings keys and the MCP servers, for four apps: Claude Code, Codex, Pi
and Antigravity. Fields marked *read, no effect yet* are checked and accepted, so a folder written now keeps
working as later tickets give them their effect.

## `config.json`

An example:

```json
{
  "helper":   {"source": "github:jasonsie/ai-dotfiles", "version": "1.4.0"},
  "apps":     ["claude-code"],
  "features": ["small-commits", "worktree-guard"],
  "plugins":  [{"name": "skill", "source": "github:sieener/skill", "version": "1.3.1"}],
  "pipe":     ["security-check", "adapter"],
  "settings": {"claude-code": {"effortLevel": "high"}},
  "mcp":      {"context7": {"command": "npx", "args": ["-y", "@upstash/context7-mcp"]}}
}
```

| Field | Holds | Today |
|---|---|---|
| `helper` | The helper's own entry: `source` and `version`, as a plugin entry has, without `name`. Its version names the core's folder. | acts when a feature is named |
| `apps` | The apps to set up, by id: `claude-code`, `codex`, `pi`, `antigravity`, `claude-desktop`. | acts |
| `features` | The core features that are on, by name: `small-commits`, `worktree-guard`, `git`, `herdr-title`, `statusline`, `upstream-docs` (below, under the apps). | acts |
| `plugins` | The plugins, in order. Each entry is described below. | acts |
| `pipe` | The steps each plugin goes through, in order: `security-check`, your scripts under `nodes/` (below), `adapter` last. Without it, `["security-check", "adapter"]`. | acts |
| `settings` | Settings keys per app id, merged into the app's own settings file (below, under the apps). | acts |
| `mcp` | MCP servers by name, each a `command` and its `args`, added to every named app (below, under the apps). | acts |

A plugin entry:

| Field | Holds |
|---|---|
| `name` | The plugin's name. Two entries cannot share one. |
| `source` | Where it is fetched from: an npm spec, such as `github:owner/repo` or a registry name. |
| `version` | An exact version, such as `1.3.1`. |
| `tag` | Optional. The tag of a repo source to fetch; without it, the tag is `v<version>`. |

The helper refuses a `config.json` with any other field, or with a version that is not exact, and names the
field in one line. An exact version has three numbers, such as `1.3.1` or `2.0.0-rc.1`. So `latest`, `^1.2.0`,
`~1.2.0`, `1.2` and `1.2.x` are refused. Only the person's edit moves a version.

## `config.lock.json`

The lock says what was installed, so every machine installs the same thing. The person commits it. An example:

```json
{
  "plugins": {
    "skill": {"version": "1.3.1", "checksum": "sha256-tree:9f2c…", "adapter": 1}
  }
}
```

| Field | Holds |
|---|---|
| `plugins.<name>.version` | The version installed. |
| `plugins.<name>.checksum` | A checksum of the fetched plugin's files, described below. |
| `plugins.<name>.adapter` | The adapter revision. The adapter is the step that turns a plugin's files into each app's format; its revision goes up when it writes something different for the same plugin. |

The checksum is `sha256-tree:` and a SHA-256 hash. The hash covers each file of the unpacked plugin: its path
inside the plugin and a hash of its bytes, in path order. It is taken over the folder, not the archive npm makes,
so a fetch and an offline bundle give the same value.

The lock says what was installed, never what was only asked for. A plugin the security check blocks, or one
missing from the fetched items, keeps its old entry, or gets none, and its files stay; the plan names the version
asked for and the one still installed. A version typed back to an earlier one installs that one again.

A plugin exists when its version in `config.json`, its checksum in the lock and the adapter revision all match
the receipt, and it went to the same folders for the same apps. A run skips it: it is not fetched, checked or
adapted again, and the plan says `exists, skipped`. A plugin exists only when every plugin before it in
`config.json` exists too and the core's `features` are the same, so a name an earlier plugin takes up or gives up
reaches the later ones; changing the first plugin fetches all of them, and one blocked or not fetched makes the
later ones needed until it installs. A plugin kept that way keeps the names it holds. `run.needed` lists the plugins a run has to
fetch, before any fetch. A folder with a lock and no receipt (a new machine, or a folder deleted and remade)
needs every plugin, and the files already placed are not the helper's: backed up, then replaced.

## The security check

Each plugin a run installs is checked before anything of it is placed, unless this machine checked these files
already (below). The check reads the plugin's files; it never runs one, opens no connection and follows no link. One
of these blocks the plugin, which is skipped with its reasons while the other plugins go on:

- Its checksum differs from the one the fetch recorded, in `checksums.json` beside the fetched items
  (`{"<name>": "sha256-tree:…"}`), when there is one.
- Its version is the lock's but its checksum is not: a release changed under one version number.
- Its `package.json` is missing, or names another version than `config.json` asks for.
- A link in it points outside its folder.
- Its `package.json` declares an install script: `preinstall`, `install` or `postinstall`.
- A text file in it holds an invisible zero-width or bidirectional character. A byte order mark at the start of
  a file is allowed.

The plan also shows, and blocks nothing on, the count of the plugin's scripts, hook files and extension files,
and each line that pipes a download, or decoded text, into a shell. A plugin this machine's receipt shows checked,
with the same files through the same steps up to the check, is not checked again: a new adapter revision alone
adapts it unchecked. A new machine, the check put back in `pipe`, or a script added before it checks it again.

## Your own pipe steps

Each plugin a run installs goes through `pipe`, on a temporary copy: the fetched item is never changed, and only
the write after the plan and the wait reaches the apps' folders. Between the core's two steps you may add scripts
of your own: put an executable file under `nodes/` in your folder and name it in the list, such as
`["security-check", "nodes/translate.py", "adapter"]`. The script gets the copy's folder as its one argument; what
it changes there is what is placed. Exit 0 passes the plugin on; anything else skips that plugin, with the script's
last line of output as the reason, and the other plugins go on; a skipped plugin keeps what it had installed, as a
blocked one does.

A step that is neither a core step nor an executable file under `nodes/`, one that leads outside the folder
(through `..` or a link), or a list without `adapter` last, is refused with one line before anything runs. The plan
names each of your scripts and the plugins it ran on; you may take `security-check` out, and the plan then says the
check is off. The security check cannot vet your scripts, and a plugin never brings a step: a `nodes/` folder or a
pipe list inside a plugin is only its content. A script that takes the copy away, or leaves in it a link out of the
plugin or a file it cannot read, skips the plugin too; one still running after five minutes is stopped and skips
it. A plugin that exists does not go through the pipe; changing a script installs every plugin again.

## The apps

Each app the helper knows has one file in `lib/helper/apps/` that says where the app reads each kind of thing
and which command shows it is installed. An app named in `apps` gets its files whether or not it is installed;
the plan has one note that names the named apps whose command it did not find. An app not named is never
touched. The Claude desktop app gets no files: its own config file holds credentials, and its Code tab reads
Claude Code's files, which the plan says in one note.

A plugin is in Claude Code's format: `skills/<name>/`, `commands/<name>.md` and `agents/<name>.md`, the
personas. Each app gets each kind in its own place and format, from its mirrored docs:

| App | Skills | Commands | Personas | Rules |
|---|---|---|---|---|
| Claude Code | `~/.claude/skills/` | `~/.claude/commands/`, as they are | `~/.claude/agents/`, as they are | `~/.claude/CLAUDE.md` |
| Codex | `~/.agents/skills/` | `~/.codex/prompts/`; arguments counted from `$1` | `~/.codex/agents/<name>.toml` | `~/.codex/AGENTS.md` |
| Pi | `~/.agents/skills/` | `~/.pi/agent/prompts/`; arguments counted from `$1` | none | `~/.pi/agent/AGENTS.md` |
| Antigravity | `~/.gemini/config/skills/` | `~/.gemini/config/global_workflows/` | `~/.gemini/config/agents/`, name and description | `~/.gemini/GEMINI.md` |

The person's global rules are one file, `rules.md`, beside `config.json`. Each named app gets a copy, a real
file and not a link, at its rules path; an edit of `rules.md` lands on the next run with no wait. Gemini CLI
reads `~/.gemini/GEMINI.md` too, so that one file has every app that reads it as an owner and goes only when
the last leaves (Antigravity is the one declared so far). A rules file the helper did not write is backed up and
replaced after the wait, and comes back when its app leaves `config.json`. With no `rules.md`, no rules file is
written or removed, and the plan says so; the receipt keeps the rules files it had, so even an app that
leaves keeps its rules file until `rules.md` is back. An app with no global rules file is named in the plan.

`settings` holds, per app id, the keys merged into that app's settings file: Claude Code `~/.claude/settings.json`,
Codex `~/.codex/config.toml`, Pi `~/.pi/agent/settings.json`, Antigravity `~/.gemini/antigravity-cli/settings.json`.
Only a named app's keys are merged. A key is a dotted path, `statusLine` or `permissions.defaultMode`; in Codex's
TOML it is a top-level key or `table.key`, and its value is a plain value or a list of them. Each key is written in the file's own
format and every other key stays as it was; a missing file is created with the named keys only. A file that does
not parse, or holds a value the helper cannot take out (TOML written across lines), is never written, and the plan
says so. A key named in `settings` is put back on each run, whatever the file holds. A key holds its value when the file's equals it or, for an
object, holds each field named: a field the app adds on its own, as Antigravity adds `"enabled": true` to its
status line, is no difference, so it makes no plan, and a write keeps it. A merge does not wait. A key taken out
of `settings`, or whose app leaves `apps`, is taken out of the file while it still holds the value the helper
wrote; one changed since, by the app or the person, is left and listed. A value of the person's that the helper
replaced comes back when its key leaves; one the file already held is never claimed, so never taken out. The helper names no model: none of its defaults sets one, and the keys
that record consent to a permission dialog are left to the apps.

`mcp` names each server once: a name of letters, digits, `-` and `_`, its `command` and its `args`. Every named
app gets it: through the app's own `mcp add` when the app is on PATH (Claude Code, Codex, Pi), and written into
the app's file when it is missing, since a missing app has no running session that could rewrite that file:
Claude Code `~/.claude.json`, Codex `~/.codex/config.toml` (`[mcp_servers.<name>]`), Pi `~/.pi/agent/mcp.json`,
Antigravity `~/.gemini/config/mcp_config.json`. Antigravity has no such command, so it always gets its file.
After a command the helper reads the app's file back, not `mcp list` or `mcp get`, which connect to every
server; the helper never fetches a server's package and never starts one. A server started through `npx -y`
fetches its package at each start, so the plan marks it as needing the network. An entry that holds each field
named is no difference, whatever fields the app adds. A server taken out of `mcp`, or whose app leaves `apps`, is
removed while its entry still holds what the helper wrote, through `mcp remove` when the app is on PATH; one
changed since, or an entry of that name the helper did not write, is left and listed. So is a Codex server
whose table gained a table of its own, such as `[mcp_servers.<name>.env]`, while Codex is missing. A failed run takes back
each command it ran with the opposite command.

`features` turns on the core's features: the commit gate (`small-commits`), the worktree guard, the git steps
(`git`), the Herdr label (`herdr-title`), the status line and the docs skills (`upstream-docs`). The tools call
them long after a run, so the helper copies its own running code (the door, the adapters, the named features
and, for `upstream-docs`, the 24 MB docs mirror) into `~/.local/share/ai-dotfiles/<version>/`, the version
`helper` names, and points `~/.local/bin/ai-dotfiles` at it. Your folder can then move without breaking a
hook. Each named app with a hook file (Claude Code `~/.claude/settings.json`, Codex `~/.codex/hooks.json`,
Antigravity `~/.gemini/config/hooks.json`) gets one door entry per event a named feature wants; Codex runs no new
or changed entry until you approve it once in `/hooks`. Each feature's skills are links in every named app's
skill folder into that folder, as they run code beside them, and the plan marks them as the core's.
`statusline` adds each app's status line settings key. A feature not named is not copied, so its hooks do not
run; one that another needs (the git steps and the guard use each other's code) is copied without its
declaration. A new version replaces the folder; naming no feature takes out the folder, the command, the links
and every door entry, and the backups stay. Pi has no hook file and takes its status line from an extension, so
it gets only the skills. `ai-dotfiles install`, `update`, `uninstall` and `check` are today's installer's and do
not run from the copied folder.

A kind an app cannot load, such as Pi's personas, is named in the plan and nothing is written for it. Codex
marks its prompts deprecated, and Antigravity its workflows; both still load them. Hooks, MCP servers,
extensions and commands for PATH are not carried yet: the plan names each one. What a plugin ships for one tool
only, such as `.claude-plugin/`, `prompts/`, `rules/` or a root `hooks.json`, is not read. When two plugins hold
a command or a persona of one name, the earlier plugin in `config.json` places it, as with skills.

## `.local/installed.json`, the receipt

The receipt says what this machine got: every file the helper placed and a checksum of what it wrote. It stays
out of git, because one machine's paths mean nothing on another. An example:

```json
{
  "plugins": {
    "skill": {
      "version": "1.3.1", "checksum": "sha256-tree:9c0d…", "adapter": 2,
      "reads": [["skills", ".agents/skills", "markdown", ["codex", "pi"]],
                ["skills", ".claude/skills", "markdown", ["claude-code"]]],
      "after": [],
      "pipe": ["security-check", "adapter"],
      "items": [[".claude/skills", "tdd"], [".agents/skills", "tdd"]],
      "files": {
        ".claude/skills/tdd/SKILL.md": {"checksum": "sha256:4b1e…", "apps": ["claude-code"]},
        ".agents/skills/tdd/SKILL.md": {"checksum": "sha256:4b1e…", "apps": ["codex", "pi"]}
      }
    }
  }
}
```

| Field | Holds |
|---|---|
| `plugins.<name>.version`, `.checksum`, `.adapter` | What this machine installed, as the lock says it; the plugin exists while they match the lock and `config.json`. |
| `plugins.<name>.reads` | The folders it was adapted for: kind, folder, format and the apps reading it. |
| `plugins.<name>.after` | The plugins `config.json` named before it then; the order decides who holds a name. |
| `plugins.<name>.pipe` | The pipe it went through, each script with a checksum of its file. |
| `plugins.<name>.items` | The names it holds in each folder (a skill folder, a command, a persona), which a later plugin gives way to. |
| `plugins.<name>.files.<path>.checksum` | For each placed file, by its path from the home folder: `sha256:` and the hash of the bytes written. |
| `plugins.<name>.files.<path>.apps` | The apps that read that file. Codex and Pi read one skill folder, so a file there has both. |
| `plugins.<name>.files.<path>.backup` | Only when the helper replaced a file that was there: where the old file is kept, from the home folder. It stays while the file is the helper's, and holds the first file replaced, the one from before the helper. |
| `settings.<app>` | The settings file (`path`, `format`); under `keys`, each key the helper wrote with the value it wrote; under `was`, the person's value a key replaced, put back when the key leaves. |
| `mcp.<app>` | The app's MCP file (`path`) and, under `servers`, each server the helper added with the entry it added. |
| `core` | The `features` named, the core's `folder` and its `checksum`, the `links` the helper made into it (path: target), and the apps whose hook file holds door entries (`hooks`). |
| `rules.files.<path>` | The rules files written from `rules.md`, with the same `checksum`, `apps` and `backup` as a plugin's files. Present once a run has had a `rules.md`. |

A file the receipt names, still holding what the helper wrote, is replaced with no question. Two other kinds of
file in the way are replaced too, after a backup: one the receipt does not name, and one changed on this machine
since the last run. The plan names each with its backup. When a terminal is attached, the run then waits for one
key after the whole plan: Enter goes on, Ctrl-C stops and nothing is written, not even a backup. With no
terminal it never waits, and no flag changes any of this. Backups go in `~/.local/state/ai-dotfiles/helper/backups/<time>/`,
path for path, never in the person's folder. A link, or a folder where a file goes, stops the run, and nothing
is written: the helper never writes through a link. A file that already holds what the helper would write is
left as it is, and the receipt names it only if the helper wrote it before. When two plugins hold a skill of
one name, the earlier plugin in `config.json` places the whole skill.

The machine follows the folder. A file the receipt lists that this run does not place, because its plugin or
its app left `config.json` or a new release dropped it, is removed, and the lock loses a plugin no longer
named. A file that had replaced one of the person's gives that file back from its backup. A file changed on this
machine since the helper wrote it is backed up first, and the plan names the backup. A file the receipt does
not list is never touched, and a file several apps read goes only when the last of them leaves. A run that
removes anything waits for one key when a terminal is attached, as a replacement does. A skill's folder left
empty goes too; an app's own folder, such as `~/.claude/skills`, stays even when empty. A file whose backup was
deleted is removed, and the plan says the backup is gone. There is no uninstall: a `config.json` that names nothing leaves the
home folder as it was before the first run, apart from the backups, which stay. A plugin the security check
blocks keeps its files, its lock entry and its receipt entries.
