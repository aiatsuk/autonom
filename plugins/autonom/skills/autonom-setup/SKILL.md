---
name: autonom-setup
description: Install, update, or hand off the Autonom harness — the CLI plus all skills — on a machine or in an agent. Use when checking for a newer Autonom version, downloading and installing an update in Codex or Claude Code, setting up a new machine, or packaging the harness for handoff.
model: inherit
---

# Autonom Setup

The goal is a machine where the skills load in the agent and the `autonom` CLI
runs against a real device, and you can show that it does. Autonom is a plugin:
25 skills plus a dependency-free CLI they drive. This skill checks and installs
updates, or packages the whole thing into one file you can carry to another
machine and install with one command.

The artifact is a tarball, not a compiled binary: the CLI is stdlib-only Python
(nothing to compile), and the network addon must be a real file on disk because
`mitmdump` loads it by path. One file to copy, one command to install.

## Install the runtime after a marketplace install

The plugin carries skills; the runtime is downloaded separately. For a released
plugin, run the helper bundled beside this SKILL.md, using the skill directory
that is actually loaded. A guessed cache version or an older curated copy can
install a runtime that does not match the skills.

```bash
python3 <this-skill-directory>/scripts/install_runtime.py
```

It needs Python 3.11+. The helper reads the plugin manifest, downloads only the
matching release from `aiatsuk/autonom`, verifies `SHA256SUMS`, validates the
archive and runtime version, and checks for active device sessions. On success
its JSON gives `version`, `runtime`, `executable`, `sha256`, `on_path` and `next`.
Run the returned absolute `executable` with `version` and `doctor`, and use that
path for later commands if `on_path` is false or PATH resolves an older
installation. A missing device tool in `doctor` is a separate prerequisite, not
an install failure: report it accurately and install SDKs only if the user asks.

Defaults: runtimes under `~/.local/share/autonom-runtimes/`, launcher at
`~/.local/bin/autonom`. Options: `--runtime-dir <dir>`, `--bin-dir <dir>`;
`AUTONOM_BIN_DIR` also sets the launcher directory. Keep existing custom paths;
this helper does not use the standalone bundle installer's `AUTONOM_PREFIX`.
Old runtimes stay available for existing processes and a repeated installation
verifies and reuses the same runtime. Do not delete a runtime still in use: a
running device session may be executing from it.

Errors are JSON on stderr, exit 2. The launcher changes only after all checks
pass, so a failed install leaves the old one working.

- `release_unavailable`: the exact version is not downloadable yet. Retry after
  publication or select a published plugin tag. Do not install a different
  version, since skills and runtime would no longer match.
- `active_session`: defer until the user's device work ends. An uncertain
  session store also blocks the switch.
- `destination_exists`: the helper preserved unrelated files or a modified
  runtime. Report the path and use a separate install directory rather than
  deleting it.

## Check and install updates

Read [references/updates.md](references/updates.md) when checking freshness or
updating an existing install. Compare the agent's installed plugin version and
`autonom version` separately with the configured source, because plugin updates
do not install the CLI. For GitHub installs, check `aiatsuk/autonom` on `main`,
refresh the named marketplace, then update Autonom through the agent's native
plugin commands. Verify the installed manifest and files, and start a new agent
session so the refreshed skills load. Keep the user's existing scope and
source, and defer changes during an active device session.

## Build the bundle

```bash
./scripts/build_release.sh
# -> dist/autonom-<version>.tgz  (CLI + library + all skills + manifest)
```

The bundle carries its own `install.sh`, so the target needs nothing but
`python3` 3.11 or newer and, for real device work, `node` 22 or newer (Mobile
Canvas, `ui pinch`, the iOS device daemon) and the device tools (`adb`,
`xcrun`, `idb`, `mitmdump`) that `doctor` checks.

## Install on another machine

Copy `dist/autonom-<version>.tgz` over any transport, then:

```bash
tar xzf autonom-<version>.tgz
./autonom-<version>/install.sh          # checkbox picker: tools, Claude, Codex, Grok
./autonom-<version>/install.sh --all    # headless: everything
./autonom-<version>/install.sh claude   # or any explicit subset
```

`install.sh` copies the bundle to a stable home (`AUTONOM_PREFIX`, default
`~/.local/share/autonom`) so the extracted folder can be deleted afterwards,
puts `autonom` on `PATH`, installs the selected device tools and agents, and
verifies with `autonom doctor`. Headless runs never prompt, so no flags means
CLI only. Overrides: `AUTONOM_PREFIX`, `AUTONOM_BIN_DIR`.

## Into each agent

Use `install.sh <target>`, or run the layer directly:

```bash
./scripts/install_claude.sh              # Claude Code plugin (marketplace + install)
./scripts/install_codex.sh               # Codex plugin (marketplace + add)
./scripts/install_skills.sh grok         # ~/.grok/skills
./scripts/install_skills.sh --link <dir> # any skill-root, by symlink
./scripts/install_skills.sh --copy <dir> # by copy (no live repo)
```

Claude and Codex install Autonom as a plugin from the bundle's marketplace
manifests and copy it into a versioned cache. After the source changes, re-run
the script, or `claude plugin update autonom@autonom` /
`codex plugin add autonom@autonom`, so the cache catches up; the version is
bumped on every release exactly so those caches notice. Skills load namespaced
(`autonom:mobile-network`). Without the `claude` CLI the Claude path falls back
to loose `autonom-*` skills in `~/.claude/skills`.

## Verify it actually works

`doctor` reports what is present; a green install means installed, not proven.
Confirm the chain end to end on a connected device:

```bash
autonom doctor                     # tools + capabilities + session + orphans
autonom devices                    # a real device/simulator is listed
autonom session start --platform android --target <id>
autonom ui tree --max-nodes 5      # a real tree comes back
autonom session stop
```

If a step fails, `doctor`'s per-tool `state` and install hint name what is
missing. Say so and stop there; carrying on as if the install worked produces
confusing failures later.

## Done

Setup is done when the reported `executable` (or `autonom` on `PATH`) prints the
expected `version`, `doctor` has been read, and the device chain above returned
a real tree, or you state which step could not run (no device attached, a
missing tool) and why. For an update, the installed plugin version and
`autonom version` are both reported against the source, and the user is told
to start a new agent session. For a handoff, the `.tgz` path is reported.

## Knowledge stays behind

The bundle ships the skills, not the per-app knowledge under `~/.autonom/apps/`
(see `mobile-memory`). That store is machine-local and per-person; it
accumulates on each machine as work happens and is not part of the handoff.

## Related

- `mobile-session`, `mobile-screen`, `mobile-network` — the verbs the CLI exposes.
- `mobile-memory` — per-app knowledge, kept out of the bundle on purpose.
- `toolchain-doctor` — reading `autonom doctor` output.
