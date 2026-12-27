<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="plugins/autonom/assets/autonom-logo-dark.svg">
    <img src="plugins/autonom/assets/autonom-logo-light.svg" alt="Autonom" width="340">
  </picture>
</h1>

**Universal mobile test and debug harness for AI coding agents.**

Autonom gives Codex, Claude, Grok, and other skill-compatible agents repeatable
workflows to **test and debug Android and iOS apps**: own a target session, see
what is on screen (compact accessibility tree + screenshot), tap/type/gesture by
semantics, pull logs and crash reports, drive device state, and climb an evidence
ladder through builds, UI checks, performance, memory, and release validation.

The same verbs work on an Android emulator and an iOS Simulator, and the compact
node schema is identical on both, so one skill body drives either platform.

Skills are portable `SKILL.md` packages. The **CLI control plane** — installed
as `autonom` — is the stable JSON API. Helpers stay dependency-light. No MCP
server is required; `autonom mcp serve` is an optional one that serves the
agent loop as tools from one long-lived process.

**Shipped:** Android emulator + iOS Simulator sessions, UI trees, semantic
find/tap/gestures, screenshots and recordings, logs and crashes, deep links,
permissions, location, media and container files, consent-gated HTTP(S) capture
and mocking, a per-session journal of every action, and **Flow v1** —
repeatable flow files with exact selectors, polling assertions, and failure
classes ([`docs/FLOW.md`](docs/FLOW.md)), plus Maestro import/export,
Teach recording and approved App Skills, addressable per-step evidence reports
(HTML/JUnit/Allure/agent/CSV/metrics), portable integrity-checked Report Bundle
v2, baseline replay/checkpoints, supervised CI campaigns, Mobile Canvas, an
observed Runtime Map, local PR proof
(`autonom proof --base`), a **ticket pre-test** (`autonom pretest`: one ticket
and its diff checked on the device under an action budget and forbidden-tap
rules, with checks, findings, device-health deltas, an integrity-checked pack
with `summary.md` and an offline `index.html`, and a local QA review loop),
live session watch (`session outputs`,
`logs follow`, `network requests follow`), and an `autonom metrics` family
(memory, CPU, frames, traces), and deterministic capture state — a pinned
status bar on both platforms, a pinned keyboard/locale on iOS, and system
animations off on Android — with a `repair` hand-off (including ranked
on-screen candidates) on every failed flow step. iOS input runs through idb
or, where Xcode 27 broke an older idb companion, through AXe. Domain packs for
Flutter, native Kotlin/Jetpack Compose, and iOS.

## Why Autonom

- **Agent-portable** — one skill pack for Codex, Claude, Grok, or any skill host.
- **CLI + skills** — agents shell out to one JSON CLI; not locked to a single MCP.
- **Accessibility-first** — compact UI trees for structure; screenshots for proof.
- **Routing first** — `project-router` loads the smallest relevant skill set.
- **Evidence second** — code → tests → device flow → tree/shot/logs → before/after.
- **Runtime-honest tooling** — inspect local SDKs; never hard-code “latest”.
- **Safe Mobile Canvas** — fragment-bootstrap localhost control for Android and iOS.

## Control plane

Installed as `autonom` (or run `python3 scripts/autonom.py …` from a checkout
without installing):

```bash
autonom tour              # what Autonom has, how to use it, and a guided walk on your device
autonom doctor            # what can this machine actually do?
autonom devices           # Android + iOS in one list (each has a `running` flag)
autonom devices boot --avd Pixel_9          # start an emulator and wait for boot
autonom devices shutdown --serial emulator-5554

# Android
autonom session start --serial emulator-5554 --app-id com.example.app

# iOS Simulator (boots it if needed)
autonom session start --platform ios --target <UDID> \
  --install build/ios/iphonesimulator/Runner.app --launch --app-id com.example.app

# Same verbs on either platform
autonom ui wait --settled --timeout-ms 5000  # until two consecutive trees match
autonom ui wait --text "Welcome"             # until such a node is on screen (--gone: until none is)
autonom ui tap --text "Orders" --until gone:text=Loading --shot "orders"   # tap, wait, screenshot: one call
autonom ui tree
autonom ui tree --format outline --interactable   # one line per actionable node
autonom ui find --desc "Log In" --mode exact
autonom ui tap --desc "Continue"
autonom simulator status-bar pin            # full battery and signal: diff-stable screenshots
autonom devices boot --udid <UDID> --slim minimal   # iOS: background services off, about 450 MB instead of 1700 MB
autonom simulator push send --value title="Order shipped" --value data.order_id=42   # iOS, or the app's FCM receiver on an emulator
autonom screenshot --label "after login"    # reports width/height too
autonom logs tail --package com.example.app --since 60
autonom location get                        # current position (Android)
autonom crash list
autonom open "myapp://order/42"

# Pre-test one ticket and its diff, then hand QA a verified pack
autonom pretest start --ticket ticket.md --base main --ticket-ref APP-7
autonom pretest check add "Results appear after a search" --kind ticket
autonom pretest check begin chk-1           # evidence from here on is filed under chk-1
autonom pretest check end chk-1 --verdict pass
autonom pretest flows                       # the selected regression flows, one check each
autonom pretest pack                        # summary.md + index.html; `report verify` checks it
autonom pretest review <pack> approve       # QA: approve | more-checks | return-to-dev

# Everything above is journaled; add a note, read the run back, then stop
autonom note add "login works; the 500 retry path is missing"
autonom journal
autonom session stop
```

Sessions live under `~/.autonom/sessions/<id>/` (machine-global, found from any
directory), and every verb plus your notes are appended to that session's
`journal.ndjson`. Every command prints JSON; expected failures print
`{"ok": false, "error_code": "...", "hint": "..."}` on stderr with exit code 2,
so an agent branches on a stable code instead of parsing prose. A second
`session start` while one is live is refused (`session_already_active`), and
`verified: true` on a `simulator` control means the state was read back,
never only that the command ran.

Several agents and people can share one machine. `session start --alongside
--label NAME` keeps one live session per device, and `session list` shows
them. Who may change a device right now is its **control lease**
(`autonom control status|acquire|renew|release`): with no lease nothing
changes; once someone holds it, other agents' device-changing commands are
refused with `control_held` (nothing runs) and a running flow ends
`interrupted`. A person's first input in the Mobile Canvas takes the lease
automatically; it ends after an idle timeout (`canvas serve --control-idle`,
120 s by default) or when the page closes.

On iOS the tree comes from idb; input goes through idb, or AXe
(`brew install cameroncooke/axe/axe`) when `doctor` reports idb's HID broken —
see [`docs/INSTALL.md`](docs/INSTALL.md) for the Xcode 27 fix. When idb cannot
read the tree of an app session, the bundled XCUITest runner takes over
([`docs/IOS_UI_RECOVERY.md`](docs/IOS_UI_RECOVERY.md)).

See `docs/CAPABILITIES.md` for the full capability matrix.

## Included skills

### Routing and shared workflow

- `autonom` — start here: the whole-system map (what it does, how, how to use it)
- `project-router` — narrows that map to the stack-specific skills for a task
- `toolchain-doctor`
- `autonom-setup` — build, carry, and install the harness itself
- `mobile-session` — explicit target session, global `~/.autonom/sessions/` artifacts, journal
- `mobile-screen` — accessibility tree, find/tap/gestures, screenshot
- `mobile-network` — consent-gated HTTP(S) capture, mocking, HAR export
- `mobile-flow` — repeatable Flow v1 files: strict YAML, exact selectors, polling assertions, failure classes
- `mobile-memory` — per-app knowledge and flow runbooks under `~/.autonom/apps/`
- `ticket-pretest` — pre-test one ticket and its diff on a device before QA: plan checks, the 18-case edge-case kit, findings with evidence, pack, honest verdict

### Flutter

- `flutter-debugger-agent`
- `flutter-testing`
- `flutter-performance-audit`
- `flutter-memory-leaks`
- `flutter-android-platform`
- `flutter-release-validation`

### iOS

- `ios-project-setup`
- `ios-debugger-agent`

### Native Android and Compose

- `android-project-setup`
- `android-debugger-agent`
- `android-emulator-browser`
- `android-app-actions`
- `android-runtime-performance`
- `android-memory-leaks`
- `compose-performance-audit`

## Install

### One command

```bash
git clone https://github.com/aiatsuk/autonom.git && cd autonom
```

or download `autonom-<version>.tgz` from the
[releases page](https://github.com/aiatsuk/autonom/releases) and unpack it.
Then, in that folder:

```bash
./install.sh          # checkbox picker: device tools, Claude, Codex, Grok
./install.sh --all    # headless: everything
./install.sh claude codex
```

The `autonom` CLI always lands on PATH; device tools and each agent are
opt-in checkboxes (flags when there is no terminal). The same script ships
inside the release bundle. Per-agent routes below do the same one layer at a
time.

### Codex

Install from the GitHub-backed marketplace in Codex Desktop or CLI:

```bash
codex plugin marketplace add aiatsuk/autonom --json
codex plugin add autonom@autonom --json
codex plugin list --marketplace autonom --json
```

In Desktop, you can also add `aiatsuk/autonom` in the plugin marketplace UI
and install **Autonom**. This is a GitHub marketplace source, not a GitHub
Actions Marketplace listing or an update to the OpenAI curated store.

Start a **new chat/session** and ask:

> Use autonom-setup to install the runtime matching this plugin, then run
> version and doctor. Report the plugin version and runtime version.

The setup skill downloads the matching GitHub Release, checks its SHA-256,
and installs the CLI without cloning the repository. Python 3.11+ is required.
It returns an absolute executable path for Desktop environments where
`~/.local/bin` is not on PATH. Device SDKs remain a separate setup step.
The plugin contains the skills and declares one optional MCP server
(`autonom mcp serve`, started by the host when `autonom` is on its PATH); the
skills work without it.

For updates, refresh the marketplace and reinstall the plugin, then run setup
in a new session. The default source follows the repository's default branch.
Its matching release may not yet exist, in which case setup reports that and
leaves the CLI intact until publication.

For a reproducible **fresh** install, add `--ref v0.40.2` to the marketplace
registration command. A pinned tag stays pinned on upgrade. Changing an
existing ref requires replacing the marketplace registration; adding the same
marketplace with another ref is refused. Preserve installed options and scope
before deliberately changing that source; do not remove it for routine updates.

```bash
codex plugin marketplace upgrade autonom --json
codex plugin add autonom@autonom --json
```

Local development:

```bash
codex plugin marketplace add /absolute/path/to/autonom
codex plugin add autonom@autonom
```

### Claude Code

```bash
claude plugin marketplace add aiatsuk/autonom   # or /absolute/path/to/autonom
claude plugin install autonom@autonom
```

From a checkout: `./scripts/install_claude.sh` (same commands; falls back to
loose skills in `~/.claude/skills` when the `claude` CLI is absent). Skills
load namespaced as `autonom:<name>`.

### Grok

```bash
./scripts/install_skills.sh grok
```

### Any skill-compatible agent

```bash
./scripts/install_skills.sh --link /path/to/agent/skills
# or a durable copy:
./scripts/install_skills.sh --copy /path/to/agent/skills
```

See `docs/INSTALL.md` for uninstall, prefixes, and details.

## Local validation

From a git checkout (the release bundle does not carry the tests):

```bash
./scripts/run_checks.sh
# or
make check
```

Checks do not require Flutter or the Android SDK. Domain skills discover those
tools only when a target project needs them.

## Emulator browser

```bash
autonom canvas serve --serial emulator-5554
```

The command prints a tokenized `127.0.0.1` URL. Open that exact URL in your
agent’s browser side panel. On Android `--transport auto` uses scrcpy-server
4.1 when it is installed, then the device's H.264 `screenrecord` through
`ffmpeg`, then a persistent screenshot stream. An iOS Simulator
(`--platform ios`) is mirrored as live H.264 through `idb_companion` when it
is installed, and from `simctl` screenshots otherwise. Home, Power and the
volume buttons press the Simulator's Home, Lock and volume buttons (volume needs
`idb_companion`); the other Android key buttons have no iOS equivalent.

Every Canvas is a workspace: in-page tabs of 1-4 device tiles, devices
attached, booted and detached while it runs (each with its own automatic
Autonom session), until `autonom canvas stop`. `autonom canvas` starts it
empty; `autonom canvas serve --serial <serial>` (or
`--platform ios --udid <udid>`) puts that target in the first tab, or attaches
it to the workspace that is already running. `--single` keeps the one-device
page, supervised and owned by the session on that target.

Browser mirroring is visual proof and interaction support, not a performance
benchmark. Use a physical device plus native profilers for frame-rate review.

## Documentation

- `docs/INSTALL.md` — Codex / Claude / Grok / generic install
- `docs/CAPABILITIES.md` — Android/iOS capability matrix, full CLI surface, environment overrides
- `docs/ARCHITECTURE.md` — routing, CLI control plane, evidence, security
- `docs/PRODUCT_ARCHITECTURE.md` — providers, Teach, Report Model v2, replay, CI, Canvas, Runtime Map
- `docs/COMPATIBILITY.md` — the frozen CLI contract (error codes, response keys, exit codes)
- `docs/FLOW.md` — Flow v1: the strict flow language, runner, recording, reports, atlas, proof
- `docs/USAGE.md` — ready-to-use prompts and workflows
- `docs/IOS_UI_RECOVERY.md` — the XCUITest fallback when idb cannot read an iOS app
- `docs/CANVAS_UI.md` — Mobile Canvas page components and behaviour, for contributors
- `docs/canvas-host-video.md` — optional macOS host video capture for Android emulators
- `docs/BRAND.md` — the logo, the six palettes and where the files are
- `CHANGELOG.md` — release history
- `SECURITY.md` — the enforced security model (MITM, consent, redaction)
- `AGENTS.md` — short operating contract for any consuming agent

## Repository policy

- Preserve the target repository’s architecture and dependency conventions.
- Select one explicit device whenever more than one target is attached.
- Use the narrowest useful checks first, then broaden when shared behavior or a
  platform boundary changed.
- Separate code-backed findings from runtime evidence.
- Compare performance and memory captures only when device, build mode, flow,
  and configuration are equivalent.
- Never expose signing secrets, tokens, keystores, or `.env` contents in logs.

## License

MIT. See `LICENSE`.

## Terms and privacy

See the [terms of service](https://autonom.yatsuk.me/docs/terms/)
([repository copy](TERMS.md)) and [privacy policy](PRIVACY.md).
