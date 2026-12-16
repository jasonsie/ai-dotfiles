# A person's folder: the fields

The installer is the command that sets up a person's AI tools from a folder they own. That folder holds three
files with fields: `config.json`, which the person writes; `config.lock.json`, which the installer writes and the
person commits; and `.local/installed.json`, the receipt, which the installer writes and git leaves out. This page
names every field of the three. The installer's code is in `lib/installer/`; `folder.py` there reads them.

The installer places three kinds of thing from each plugin (its skills, commands and personas), the person's
`rules.md` and `home/` files, the settings keys and the MCP servers, for six AI tools: Claude Code, Codex, Pi,
Antigravity, Gemini CLI and Copilot CLI; `home/` also carries Herdr, Ghostty and Neovim files.

## Running it

In your folder, with Node (20.17 or newer in 20, or 22.9 or newer), npm 11 or newer, Python 3.11 as `python3`, and
`git` for a repo source (npm runs it to fetch one). An older npm is refused: it runs a package's `prepare` script
while fetching it.

```text
npx ai-dotfiles init     in an empty folder: write config.json, rules.md, home/ and .gitignore
npx ai-dotfiles          fetch, plan, wait when a file is replaced or removed, write
npx ai-dotfiles check    fetch and plan; nothing written; exit 1 while the plan is not empty
npx ai-dotfiles pack     fetch everything into bundle.tgz, for a machine with no network; nothing installed
```

A file the run would write or remove that changed after the plan was made, say by an app saving its settings
while the run waited, stops it: it names the file, puts back what it had written and exits 1. Run it again. A
file saved again after the run wrote it is left as saved and named as not put back, and the backups are kept;
one an app's own command of the run also rewrote (Gemini CLI's settings file holds its MCP servers) is put back.

The name `ai-dotfiles` is not registered on npm, so never type the bare form. Type
`npx github:jasonsie/ai-dotfiles#v<version>` wherever this page says `npx ai-dotfiles`, the version being a release
tag, such as `v0.1.7`.

`init` uses the installer it came with and fetches nothing. Its `config.json` names the apps it finds (the
app's command on PATH, or one of its declared files there), every core feature, no plugin and the default
pipe. `rules.md` is the first global rules file it finds, in the order of the apps' declarations; a rules file
with other text is named, since the first run backs it up and replaces it. `home/` gets the files each found
app's declaration lists under `home`: a file as it is, a folder's regular files without `.git`, logs, sockets,
links, `.env`, `.pem` or `.key` files. It reads nothing else: no settings file, no MCP file, nothing of the
Claude desktop app. In a folder that holds a `config.json` it refuses. The first run after it replaces nothing
it copied, since each file equals its source.

The command reads `config.json`, fetches the installer `installer` names and each plugin that does not exist
yet into one temporary folder, runs that installer's `install.sh` on your folder, and removes the temporary
folder, whatever happened. Each fetch is `npm pack` with the package's scripts turned off; its checksum is
recorded for the security check. A plugin's repo source is fetched at its release tag `<name>--v<version>`,
`name` being the entry's, and the installer's at `v<version>`; an entry's `tag` replaces either. A folder source
is fetched as it is; a registry name at its exact version. A fetched installer of another version than the
one named stops the run. Windows is refused in one line; so is a `python3` older than 3.11, before anything
is written.

`install.sh` is one file with two callers: the command, and a person who unpacked a bundle (below) and runs it
from their folder (`<that folder>/install.sh [run|check]`). By hand it runs only from a bundle: with no
`plugins/bundle.json` it refuses, since nothing there could be checked. Two flags exist for tests and rare
cases, neither needed: `--person <folder>` (default: the folder it is run in) and `--home <folder>` (default: your
home folder). `--fetched` is `install.sh`'s own, always `plugins/` beside it; one you pass is overridden. `npx` passes
none of them. The installer's package is `ai-dotfiles` on npm, its version in `package.json`; a release is the tag `v<version>`.

In a cloud session (`docs/how-it-works.md`, Cloud sessions) the setup runs it with `AI_DOTFILES_CLOUD=1`: the
skills in `config/cloud.json`'s `local_only` are not placed, a plugin's of the same name too, nor is a core feature
whose skills are all in that list.

### Without a network

`npx ai-dotfiles pack`, on a machine with a network, writes `bundle.tgz` into your folder. It holds one folder,
`ai-dotfiles-<version>/`: the installer at the version `installer` names, with its `install.sh`, and every plugin
`config.json` names (also one that exists on this machine) in `plugins/`. It holds nothing of your folder, so one
bundle serves every folder that names the same versions; your folder travels by itself, with its lock. `init`'s
`.gitignore` leaves `bundle.tgz` out of git, and a killed pack's partial one with it.

```text
with a network   cd ~/my-config && npx ai-dotfiles pack     -> bundle.tgz
without          tar -xzf bundle.tgz -C <any folder>        unpack it anywhere
                 cd ~/my-config && <any folder>/ai-dotfiles-<version>/install.sh [run|check]
                 delete <any folder>/ai-dotfiles-<version>
```

The run opens no connection and gives the plan and the files a run with a network gives. Beside the plugins the
bundle holds `checksums.json`, each plugin's checksum as every fetch records it, and `bundle.json`, which only
`pack` writes: the installer's version and each of its files' checksums, and each plugin's version. A run from a
bundle holds every item to them, whatever `pipe` names:

- An installer that differs from the one recorded, or whose version is not the one `config.json` names, stops
  the run before anything is written; the first changed, extra or missing file is named.
- A plugin whose files differ from its recorded checksum, or that has none, or whose version is the lock's but
  whose checksum is not, is blocked; the other plugins go on.
- A plugin `config.json` names and the bundle lacks, or holds at another version, is one `not fetched` line; the
  rest installs.

The checksums catch an item that changed after the bundle was made. They do not say who made the bundle: carry
it as you would carry the installer itself.

## `config.json`

An example:

```json
{
  "installer": {"source": "github:jasonsie/ai-dotfiles", "version": "1.4.0"},
  "apps": {
    "claude-code": {"settings": {"model": {"default": "opus"}}},
    "codex":       {"settings": {"sandbox_mode": {"enforce": "workspace-write"}}},
    "pi":          {},
    "antigravity": {"off": true}
  },
  "features": ["small-commits", "worktree-guard"],
  "plugins":  [{"name": "skill", "source": "github:sieener/skill", "version": "1.3.1"},
               {"name": "kit", "source": "github:someone/kit", "version": "0.2.0", "apps": ["claude-code"]}],
  "pipe":     ["security-check", "adapter"],
  "mcp":      {"context7": {"command": "npx", "args": ["-y", "@upstash/context7-mcp"]}}
}
```

| Field | Holds |
|---|---|
| `installer` | The installer's own entry: `source` and `version`, as a plugin entry has, without `name`. Its version names the core's folder. It is not a plugin: it runs first, and its version decides which fields are valid. It is read when a feature is named. |
| `apps` | The apps to set up, by id: `claude-code`, `codex`, `pi`, `antigravity`, `gemini`, `copilot`, `claude-desktop`, `herdr`, `ghostty`, `nvim`. An app is on when its key is present; its block is described below. |
| `features` | The core features that are on, by name: `small-commits`, `worktree-guard`, `git`, `herdr-title`, `statusline`, `upstream-docs`, and one per skill of this repo's own: `collect-docs`, `herdr`, `house-style`, `learn`, `onboard`, `portable-plugin`, `tutor`, `web-teardown` (below, under the apps). |
| `plugins` | The plugins, in order. Each entry is described below. |
| `pipe` | The steps each plugin goes through, in order: `security-check`, your scripts under `nodes/` (below), `adapter` last. Without it, `["security-check", "adapter"]`. |
| `mcp` | MCP servers by name, each a `command`, its `args` and optionally `apps`, added to every app that is on or to the apps named (below, under the apps). |

A plugin entry:

| Field | Holds |
|---|---|
| `name` | The plugin's name: a letter or digit, then letters, digits, `.`, `_` or `-`; not `bundle.json` or `checksums.json`, which the bundle keeps beside the plugins. Two entries cannot share one, nor two that differ only in case. |
| `source` | Where it is fetched from: an npm spec, such as `github:owner/repo` or a registry name. |
| `version` | An exact version, such as `1.3.1`. |
| `tag` | Optional. The tag of a repo source to fetch; without it, the tag is `<name>--v<version>`, which `claude plugin tag` writes. |
| `apps` | Optional. The app ids the plugin goes to; without it, every app that is on. Codex, Pi, Gemini CLI and Copilot CLI read one skill folder, so a plugin named for one of them is read by all four. |

A plugin's manifest may declare `dependencies` (`.claude-plugin/plugin.json`): names (`"name"` or
`"name@marketplace"`) or `{"name", "version"}` objects, whose `marketplace` key is accepted and ignored. The version
is a range of `^`, `~`, `=`, `>=`, `>`, `<=`, `<` or a version, several
space-separated meaning all. List a dependency before the plugin that needs it in `plugins`: a dependent whose
dependency is listed at or after it, or itself, is blocked, which also rules out a cycle. A dependent is held to what
is installed after the run for the plugins before it: a dependency that is blocked or not fetched counts at its old
version, or as not installed, so it blocks the dependent too, on this run and on every later one. A dependent is
blocked as well when it goes to an app its dependency does not reach (among the apps that take plugins; Codex, Pi,
Gemini CLI and Copilot CLI share one skill folder, so a dependency that goes to one reaches all four), when a
dependency is not named or is out of range, or when a range cannot be read. A pre-release version meets a range only
when the range names a pre-release of the same major.minor.patch, as in npm (`^1.3.2-sieener.0`).

A change to a dependency that would take from a plugin installed after the run what it has now is held back: a new
version out of the range it was in, a removal from `config.json`, fewer apps, or a move after the dependent with such a
change. Only the change itself counts: what was not met before (a version already out of range, an app the dependency
never reached) holds nothing back. The dependency stays as installed, and the plan names the plugin and version that
need it once the run is done: `zkfy 1.10.1 stays installed and needs web-clipper ^2; 3.0.0 not installed; 2.2.1 stays
installed`, `zkfy 1.11.0 is placed and needs …` when that plugin moves in the same run, or, for a removal, `not removed:
zkfy 1.10.1 stays installed and needs it`. A hold the plan's own result no longer needs (the dependent moved to a
version that does not need it) is let go. A held removal is the one exception to "the machine follows the folder": its
files stay, and the plugins after it are not fetched again for it. It stays held, and the plan shows it on every run,
until `config.json` changes: the dependent moves to a version that accepts the change, or leaves. A dependency not
installed before has nothing to hold. Planning again after a hold re-runs the pipe and the security check. A held
change of a dependency `config.json` still names, a new version or the same version for fewer apps (`the narrower apps
not applied`), is fetched on every run while it is held, with the plugins after it. A hold let go and needed again
stays, and its line says it is held from an earlier pass of the plan; in that rare case the plan settles over two runs, the second
holding what the first one's result needs.

A plugin is also blocked when its manifest names it other than `name` does: the `name` of `.claude-plugin/plugin.json`,
else of `package.json` without its `@scope/`. With neither, nothing is checked. This holds for every source.

An app's block:

| Field | Holds |
|---|---|
| `off` | Optional, `true` or `false`. `true` keeps the block in `config.json` and treats the app as absent: its files, keys and servers go. |
| `settings` | Optional. Settings keys merged into the app's own settings file (below, under the apps). Each key's value is wrapped in its mode: `{"enforce": value}` is put back on each run, `{"default": value}` is written only when the file lacks the key. |

An app with nothing to set is `{}`.

The installer refuses a `config.json` with any other field, or with a version that is not exact, and names the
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
the receipt, it went to the same folders for the same apps, and the plugins before it that `config.json` names, at
their versions and for its apps, still meet the dependencies the receipt holds for it (a plugin installed that
`config.json` no longer names counts as listed first, as installed). A run skips it: it is not fetched, checked or
adapted again, and the plan says `exists, skipped`. A plugin exists only when every plugin before it in
`config.json` exists too and the core's `features` are the same, so a name an earlier plugin takes up or gives up
reaches the later ones; changing the first plugin fetches all of them, and one blocked or not fetched makes the
later ones needed until it installs. A plugin kept that way keeps the names it holds. `run.needed` lists the plugins a run has to
fetch, before any fetch. A folder with a lock and no receipt (a new machine, or a folder deleted and remade)
needs every plugin, and the files already placed are not the installer's: backed up, then replaced.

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

Each app the installer knows has one file in `lib/installer/apps/` that says where the app reads each kind of thing
and which command shows it is installed. An app named in `apps` gets its files whether or not it is installed;
the plan has one note that names the named apps whose command it did not find. An app not named is never
touched. The Claude desktop app gets no files: its own config file holds credentials, and its Code tab reads
Claude Code's files, which the plan says in one note.

A plugin is in Claude Code's format: `skills/<name>/`, `commands/<name>.md` and `agents/<name>.md`, the
personas. Skills are also found in the folders its `.claude-plugin/plugin.json` lists in `skills` (a skill
folder or a folder of them, added to `skills/`, as Claude Code reads it); a path that leaves the plugin or is
missing, and two skills of one name, block the plugin. Each app gets each kind in its own place and format, from its mirrored docs:

| App | Skills | Commands | Personas | Rules |
|---|---|---|---|---|
| Claude Code | `~/.claude/skills/` | `~/.claude/commands/`, as they are | `~/.claude/agents/`, as they are | `~/.claude/CLAUDE.md` |
| Codex | `~/.agents/skills/` | `~/.codex/prompts/`; arguments counted from `$1` | `~/.codex/agents/<name>.toml` | `~/.codex/AGENTS.md` |
| Pi | `~/.agents/skills/` | `~/.pi/agent/prompts/`; arguments counted from `$1` | none | `~/.pi/agent/AGENTS.md` |
| Antigravity | `~/.gemini/config/skills/` | `~/.gemini/config/global_workflows/` | `~/.gemini/config/agents/`, name and description | `~/.gemini/GEMINI.md` |
| Gemini CLI | `~/.agents/skills/` | `~/.gemini/commands/<name>.toml`; `$ARGUMENTS` becomes `{{args}}` | `~/.gemini/agents/`, name and description | `~/.gemini/GEMINI.md` |
| Copilot CLI | `~/.agents/skills/` | none | `~/.copilot/agents/<name>.agent.md`, name and description | `~/.copilot/copilot-instructions.md` |

Gemini CLI's formats are from `gemini/cli/skills.md`, `gemini/cli/custom-commands.md`, `gemini/core/subagents.md`
and `gemini/cli/gemini-md.md` under `docs/upstream/`. Gemini CLI has no positional argument, so `$0` or
`$ARGUMENTS[0]` stays as written. In a command's body it runs `!{…}` as a shell command and puts a file's content
in place of `@{…}`, and its docs give no escape, so a command whose body holds `!{` or `@{` is not written for it:
the plan names the command and says why. A persona's name there holds lowercase letters, digits, `-` and `_` only,
so one with any other is not written for it and the plan says so. For skills it reads the shared
`~/.agents/skills/`, which its docs call the interoperable path (`gemini/cli/skills.md`), and nothing is written to
`~/.gemini/skills/`: a copy in both would make it warn of a conflict for each skill. Copilot CLI's are from
`copilot/reference/copilot-cli-reference/cli-command-reference.md`, `cli-config-dir-reference.md` beside it and
`copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions.md`; they document commands for a
repository only, so it gets none.

The person's global rules are one file, `rules.md`, beside `config.json`. Each named app gets a copy, a real
file and not a link, at its rules path; an edit of `rules.md` lands on the next run with no wait. Antigravity
and Gemini CLI both read `~/.gemini/GEMINI.md`, so that one file has each of them that is named as an owner and
goes only when the last leaves. A rules file the installer did not write is backed up and
replaced after the wait, and comes back when its app leaves `config.json`. With no `rules.md`, no rules file is
written or removed, and the plan says so; the receipt keeps the rules files it had, so even an app that
leaves keeps its rules file until `rules.md` is back. An app with no global rules file is named in the plan.

An `AGENTS.override.md` beside Codex's rules file hides it when it has content, and beside Pi's even when empty. The
plan warns and the rules file is still written, since the override is your file: the rules take effect once you
empty or remove it for Codex, and once you remove it for Pi. The plan also warns when
`CLAUDE_CONFIG_DIR`, `CODEX_HOME` or `PI_CODING_AGENT_DIR` points a named app away from the folder the installer
writes, since the app then reads none of it there. A warning is a line at the end of the plan, as
`warning  Codex: CODEX_HOME is /elsewhere, but the installer writes ~/.codex`: it neither makes the plan non-empty
nor changes `check`'s exit code.

An app's `settings` holds the keys merged into that app's settings file: Claude Code `~/.claude/settings.json`, Codex
`~/.codex/config.toml`, Pi `~/.pi/agent/settings.json`, Antigravity `~/.gemini/antigravity-cli/settings.json`, Gemini
CLI `~/.gemini/settings.json` (`gemini/reference/configuration.md`), Copilot CLI `~/.copilot/settings.json`
(`cli-config-dir-reference.md`; it may hold comments). Only the keys of an app that is on are merged. A key is a dotted
path, `statusLine` or `permissions.defaultMode`; in Codex's TOML it is a top-level key or `table.key`, and its value is
a plain value or a list of them. Each key is written in the file's own format and every other key stays as it was; a
missing file is created with the named keys only. An app with no key named has its file left unread. A JSON file with
comments is read past them, and keys it already holds need no write, so it stays as it is; a key that needs a write is
one blocked line that names the comments, since a write would lose them (TOML edits keep them). A file that does not
parse, or holds a value the installer cannot take out (TOML written across lines), is never written, and the plan says
so. A settings, MCP or hook file the installer creates is `0o600`; one already there keeps its mode. An `enforce` key is
put back on each run, whatever the file holds. A `default` key is written only while the file lacks it and is never
claimed: from then on it is the app's, so `/model` changes it for good, and taking it out of `config.json`, or turning
an `enforce` key into a `default` one, leaves the file as it is. A key holds its value when the file's equals it or, for
an object, holds each field named: a field the app adds on its own, as Antigravity adds `"enabled": true` to its status
line, is no difference, so it makes no plan, and a write keeps it. A merge does not wait. A Pi `defaultModel` that the
`enabledModels` the merge leaves does not take in is blocked, with its `defaultProvider`, and the rest of the run
applies, since Pi would hide the value. A pattern takes it in as a glob or an exact id of `provider/model` or the bare
model, in any case, with or without a `:<level>` suffix; one with no glob also matches part of the model, alone or after
`provider/`, and one with a space is taken as a display name, as Pi's fuzzy match may. A default the file holds that the
`enabledModels` the merge leaves hides, with nothing blocked, is a warning on every run while `config.json` sets one of
those three keys. A `defaultModel` with no `defaultProvider` is neither: Pi ignores it. An `enforce` key taken out of
`settings`, or whose app leaves `apps`, is taken out of the file while it still holds the value the installer wrote; one
changed since, by the app or the person, is left and listed. A value of the person's that the installer replaced comes
back when its key leaves; one the file already held is never claimed, so never taken out. The installer names no model:
none of its own keys sets one, and the keys that record consent to a permission dialog are left to the apps. A key's
value is always wrapped, so a value that is itself an object, such as a status line, is never mistaken for the wrapper;
a bare value, both modes or another mode is refused, and the error names the key.

`mcp` names each server once: a name of letters, digits, `-` and `_`, its `command`, its `args` and optionally
`apps`, the app ids it goes to. Every app that is on, or each one `apps` names, gets it: through the app's own
`mcp add` when the app is on PATH (Claude Code, Codex, Pi, Gemini CLI, Copilot CLI), and written into
the app's file when it is missing, since a missing app has no running session that could rewrite that file:
Claude Code `~/.claude.json`, Codex `~/.codex/config.toml` (`[mcp_servers.<name>]`), Pi `~/.pi/agent/mcp.json`,
Antigravity `~/.gemini/config/mcp_config.json`, Gemini CLI `~/.gemini/settings.json`
(`gemini/tools/mcp-server.md`), Copilot CLI `~/.copilot/mcp-config.json`
(`copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers.md`). Antigravity has no such command, so it
always gets its file. Gemini CLI's docs advise against `_` in a server's name, so the plan notes one on the line that adds it; the
server is still added.
An app's MCP file that holds comments, such as Gemini CLI's `settings.json`, is read past them, and is only ever
changed through the app's own command, which keeps them; with the app missing the file is not written and the
plan says why.
After a command the installer reads the app's file back, not `mcp list` or `mcp get`, which connect to every
server; the installer never fetches a server's package and never starts one. A server started through `npx -y`
fetches its package at each start, so the plan marks it as needing the network. An entry that holds each field
named is no difference, whatever fields the app adds. A server taken out of `mcp`, or whose app leaves `apps`, is
removed while its entry still holds what the installer wrote, through `mcp remove` when the app is on PATH; one
changed since, or an entry of that name the installer did not write, is left and listed. So is a Codex server
whose table gained a table of its own, such as `[mcp_servers.<name>.env]`, while Codex is missing. A failed run takes back
each command it ran with the opposite command.

`features` turns on the core's features: the commit gate (`small-commits`), the worktree guard, the git steps
(`git`), the Herdr label (`herdr-title`), the status line, the docs skills (`upstream-docs`) and this repo's own
skills, a feature each under the skill's name; `web-teardown` also gets its command, `~/.local/bin/web-teardown`.
What a skill writes into its own folder, as `house-style` does with its `STYLE.md`, lives in the copied code, and a
new installer version replaces it. The apps call them long after a run, so the installer copies its own running code (the door, the adapters, the named features
and, for `upstream-docs`, the 24 MB docs mirror) into `~/.local/share/ai-dotfiles/<version>/`, the version
`installer` names, and points `~/.local/bin/ai-dotfiles` at it. Your folder can then move without breaking a
hook. Each named app with a hook file (Claude Code `~/.claude/settings.json`, Codex `~/.codex/hooks.json`,
Antigravity `~/.gemini/config/hooks.json`) gets one door entry per event a named feature wants; Codex runs no new
or changed entry until you approve it once in `/hooks`. Each feature's skills are links in every named app's
skill folder into that folder, as they run code beside them, and the plan marks them as the core's.
`statusline` adds each app's status line settings key. A feature not named is not copied, so its hooks do not
run; one that another needs (the git steps and the guard use each other's code) is copied without its
declaration. A new version replaces the folder; naming no feature takes out the folder, the command, the links
and every door entry, and the backups stay. While a named feature has hooks, the core also links
`~/.local/state/ai-dotfiles/python3`, which the door starts, to the Python the installer runs on (in a venv, its
base Python), never to a shim or a Python older than 3.11 (the plan says so). Another link there is replaced, a file blocks
it, and it goes with the last such feature. Pi has no hook file, so the core links the files its extensions
folder (`~/.pi/agent/extensions/`) loads into the copied code: the hooks extension once a named feature hooks into
Pi, the footer once `statusline` is named. The door does not speak Gemini CLI's or Copilot CLI's hooks yet, so
those get only the skills, and neither gets a status line key. The linked `ai-dotfiles` command runs the door,
the status line and the features' own commands (`ai-dotfiles --help` lists them); installing and checking are
`npx ai-dotfiles`.

A persona keeps its `tools`, `model` and `disallowedTools` for Claude Code only: the names are Claude Code's own. So a persona meant
to be limited, such as a read-only reviewer, is not limited elsewhere: in Codex, Gemini CLI and Copilot CLI it has
every tool, and in Antigravity the app's default tools; in all four it runs on the session's model, and none of
its `disallowedTools` is taken away. The plan names
each such persona and app when the plugin is installed or updated, or the app is new to it.

A kind an app cannot load, such as Pi's personas, is named in the plan and nothing is written for it. Codex
marks its prompts deprecated, and Antigravity its workflows; both still load them. Hooks, MCP servers,
extensions and commands for PATH are not carried yet: the plan names each one. What a plugin ships for one tool
only, such as `.claude-plugin/`, `prompts/`, `rules/` or a root `hooks.json`, is not read.

## `home/`, files copied path for path

`home/` in your folder mirrors your home folder path for path: `home/.config/ghostty/config` becomes
`~/.config/ghostty/config`. Each file is copied, a real file and never a link. It takes its source's mode whenever the
installer writes it (its content changed), so a mode change alone in `home/` is not carried to the machine; onto a file
already there, group and others get no permission that file did not give them. Nothing is renamed or generated, and what
is not in the tree, such as the logs and sockets beside a config file, is never touched. A file that already equals its
source is left as it is, and the receipt records it as claimed. Files go to their paths whether or not the app is
installed.

A claimed file was yours before the first run. Its first replacement is backed up and waited for. Taken out of
`home/` unchanged, it stays where it is; taken out after a replacement, your original comes back.

Your folder wins. A copy that differs from what the last run wrote was changed on this machine: the plan says "changed
on this machine since the last run", and the run waits for one key, backs the file up and replaces it. To keep the
machine's version, copy it into `home/` first. A file you edited in `home/`, while the machine's copy still holds what
was last written, is written with no wait, unless the file is claimed. A file the installer wrote is removed on the
next run once it leaves `home/`, and a file of yours it had replaced comes back. Some files are left and named in the
plan, and what an earlier run copied there stays: a link in `home/`, a file that cannot be read, a path the installer
writes for an app (a folder it reads, its settings, MCP or hook file, `rules.md`'s copies; compared without case, as a
Mac's disk does), and your folder itself when it sits under your home folder. Finder's `.DS_Store` files are skipped.
A folder in `home/` that cannot be read stops the run.

## Name clashes and `which-skill`

When two plugins hold a skill, a command or a persona of one name, the earlier plugin in `config.json` places it,
whole; an item of the core's (a feature's skill, or the generated `which-skill`) wins over every plugin. The other
is not placed, and the plan names it and the winner: `shadowed tool: its skill alpha gives way to kit, earlier in
config.json`. A core skill keeps its name even where a folder of yours holds its place and its link is not made.
Nothing is renamed or prefixed, and the run goes on; a plugin may not be named `core` or `which-skill`. Reorder `plugins` to change the winner; the
files are then replaced with no wait, as they are the installer's.

After the clashes, the run writes `which-skill/SKILL.md` into each skill folder: a table of the skills active
there (the core's and the winning plugins'), each with its frontmatter `description` (one line, wrapped, or a
`|` or `>` block), and *(you type)* on one whose
frontmatter says `disable-model-invocation: true`. It changes as the plugin list does; with no skill left, it goes.

## `.local/installed.json`, the receipt

The receipt says what this machine got: every file the installer placed and a checksum of what it wrote. It stays
out of git, because one machine's paths mean nothing on another. It is `0o600`, since it holds values read from
your settings files. An example:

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
      "skills": {"tdd": {"description": "Build or fix test-first.", "person_only": false}},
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
| `plugins.<name>.reads` | The folders it was adapted for: kind, folder, format and the apps reading it, among those the plugin goes to. |
| `plugins.<name>.after` | The plugins `config.json` named before it then; the order decides who holds a name. |
| `plugins.<name>.pipe` | The pipe it went through, each script with a checksum of its file. |
| `plugins.<name>.requires` | Only when the manifest declares dependencies: each as [name, range or `null`]. Once the plugins before it no longer meet them, the plugin no longer counts as installed. |
| `plugins.<name>.items` | The names it holds in each folder (a skill folder, a command, a persona), which a later plugin gives way to. |
| `plugins.<name>.skills` | Each of its skills' `description` and whether only a person starts it, for `which-skill`. |
| `plugins.<name>.files.<path>.checksum` | For each placed file, by its path from the home folder: `sha256:` and the hash of the bytes written. |
| `plugins.<name>.files.<path>.apps` | The apps that read that file. Codex, Pi, Gemini CLI and Copilot CLI read one skill folder, so a file there has each of them that is named. |
| `plugins.<name>.files.<path>.backup` | Only when the installer replaced a file that was there: where the old file is kept, from the home folder. It stays while the file is the installer's, and holds the first file replaced, the one from before the installer. |
| `settings.<app>` | The settings file (`path`, `format`); under `keys`, each key the installer wrote with the value it wrote; under `was`, the person's value a key replaced, put back when the key leaves. |
| `mcp.<app>` | The app's MCP file (`path`) and, under `servers`, each server the installer added with the entry it added. |
| `core` | The `features` named, the core's `folder` and its `checksum`, the `links` the installer made into it (path: target), and the apps whose hook file holds door entries (`hooks`). |
| `which-skill.files.<path>` | The generated `which-skill` in each skill folder, with the same `checksum`, `apps` and `backup` as a plugin's files. |
| `home.files.<path>` | The files copied from `home/`, with the same `checksum` and `backup` as a plugin's files (`apps` is empty); `claimed` marks one that was already there and no run has written. |
| `rules.files.<path>` | The rules files written from `rules.md`, with the same `checksum`, `apps` and `backup` as a plugin's files. Present once a run has had a `rules.md`. |

A file the receipt names, still holding what the installer wrote, is replaced with no question. Two other kinds of file
in the way are replaced too, after a backup: one the receipt does not name, and one changed on this machine since the
last run. The plan names each with its backup. When a terminal is attached, the run then waits for one key after the
whole plan: Enter goes on, Ctrl-C stops and nothing is written, not even a backup. With no terminal it never waits, and
no flag changes any of this. Backups go in `~/.local/state/ai-dotfiles/installer/backups/<time>/`, path for path, never
in the person's folder; `backups/` and each `<time>/` folder are `0o700`. A link, or a folder where a file goes, stops
the run, and nothing is written: the installer never writes through a link. A file that already holds what the installer
would write is left as it is, and the receipt names it only if the installer wrote it before or it matches a file in
`home/`. When two plugins hold a skill of one name, the earlier plugin in `config.json` places the whole skill (see Name
clashes).

The machine follows the folder. A file the receipt lists that this run does not place, because its plugin or its app
left `config.json` or a new release dropped it, is removed, and the lock loses a plugin no longer named. A file that
had replaced one of the person's gives that file back from its backup. A file changed on this machine since the
installer wrote it is backed up first, and the plan names the backup. A file the receipt does not list is never
touched, an unchanged claimed `home/` file is left where it is, and a file several apps read goes only when the last
of them leaves. A run that removes anything waits for one key when a terminal is attached, as a replacement does. A
skill's folder left empty goes too; an app's own folder, such as `~/.claude/skills`, stays even when empty. A file
whose backup was deleted is removed, and the plan says the backup is gone. There is no uninstall: a `config.json` that
names nothing, with `home/` deleted, removes what the installer placed and puts back each file it had replaced. What
stays: the backups; each `default` key; the settings, MCP and hook files a run created, emptied of its entries; app
folders; the `home/` copies while `home/` holds them; and each unchanged claimed file. A plugin the security check
blocks keeps its files, its lock entry and its receipt entries.
