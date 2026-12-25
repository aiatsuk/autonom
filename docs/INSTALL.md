# Install Autonom on any agent

Autonom ships as portable `SKILL.md` packages plus Claude Code and Codex
marketplace metadata. The same skill bodies work across agents that load skill
directories.

## One-command install

Get a copy first: clone the repository, or download `autonom-<version>.tgz`
from the [releases page](https://github.com/aiatsuk/autonom/releases) and
unpack it.

```bash
git clone https://github.com/aiatsuk/autonom.git && cd autonom
```

Then, in that folder:

```bash
./install.sh          # interactive checkboxes: device tools, Claude, Codex, Grok
./install.sh --all    # headless: everything
./install.sh --tools --claude   # any subset; positional `claude codex grok` works too
./install.sh --cli-only         # just `autonom` on PATH
./install.sh --link ~/.my-agent/skills   # + skills into any skill root (--copy for a snapshot)
./install.sh --prefix /opt/autonom       # bundle home (default ~/.local/share/autonom)
```

The `autonom` CLI is always installed; everything else is opt-in. On a TTY the
picker preselects what the machine can plausibly use (detected `claude`/`codex`
CLIs, an existing `~/.grok`). Without a terminal it never prompts: no flags
means CLI only, plus a note about the available flags. From a git checkout it
installs in place; from an extracted bundle it first copies itself to
`AUTONOM_PREFIX` (default `~/.local/share/autonom`), after which the extracted
folder can be deleted. The sections below run the same layers one at a time.

## Prerequisites

- `git`, `python3` ≥ 3.11 (CI tests 3.11 on pull requests and `main`, and 3.14
  on release tags), `node` ≥ 22 (Mobile Canvas, `ui pinch`, the iOS
  device daemon and the test suite need it)
- for the test suite: `openssl` on `PATH`; `shellcheck` recommended
  (mandatory in CI)
- Android SDK / Flutter only when you run those domain skills against a target

Nothing below is needed to install the skills or run `./scripts/run_checks.sh`.
Each tool is discovered at runtime and unlocks one capability; `autonom doctor`
reports exactly which are present and prints the install command for the rest.

### Device tools, the short way

`./install.sh --tools` (or `./scripts/bootstrap.sh --install` directly) fetches
the mechanical ones — adb, mitmproxy, idb — through `brew`, `pipx`, or
`apt-get`. Without `--install` the script only reports what is missing and the
exact command for each. It also reports the optional scrcpy, which it
installs only with `--install --with-scrcpy` and whose absence never fails
the check. The manual sections below explain what those commands
do and cover the traps the automation cannot decide for you.

### Android targets

Android platform-tools on `PATH`, or pass `--adb /path/to/adb`
(or set `AUTONOM_ADB`).

#### Optional: a JDK and SDK build-tools for the on-device helper

Android screen reads and input are fastest through Autonom's own helper, a
small program that runs on the device (see
[Android on-device helper](ARCHITECTURE.md#android-on-device-helper)). It
ships as Java source only and is built on the host the first time an Android
call needs it (a few seconds), then cached. The build needs:

- a **JDK, 11 or newer** (17 or 21 recommended; `javac --release 8` needs 9,
  and the `d8` of build-tools 35 and 36 runs on Java 11):
  `$JAVA_HOME/bin/javac`, else `javac` on `PATH`. On macOS the
  `/usr/bin/javac` stub counts only when `/usr/libexec/java_home` finds an
  installed JDK, so point `JAVA_HOME` at a Homebrew JDK;
- **Android SDK build-tools** (for `d8`) and an **SDK platform** (for
  `android.jar`), the newest of each, found in the first of `$ANDROID_HOME`,
  `$ANDROID_SDK_ROOT`, the SDK that holds your `adb`, `~/Library/Android/sdk`
  and `~/Android/Sdk` that has them (a `d8` on `PATH` is never used).

```bash
brew install openjdk@21                                  # macOS; any JDK 11+ elsewhere
export JAVA_HOME="$(brew --prefix openjdk@21)/libexec/openjdk.jdk/Contents/Home"
sdkmanager "build-tools;36.0.0" "platforms;android-36"   # or Android Studio's SDK Manager
autonom doctor     # capabilities.android_helper: the tools found and whether their build is cached
```

The device needs Android 8.0 (API 26) or newer. **Without these tools
nothing breaks:** every Android call goes through `uiautomator dump` and
`adb shell input` as before, and the device gets nothing from the helper.
That way is slower (a read takes about 2 s instead of tens of milliseconds,
and a screen that never goes idle cannot be read), types printable ASCII
only (other text is refused with `text_not_typable`), reports no keyboard
signal and makes full-size PNGs instead of agent JPEGs. Each such reply
says so with `fallback_reason` (for example `javac not found`) and a
`fallback_hint` naming what to install. A build that fails is remembered
and not tried again until the sources or the tools change.
`--ui-backend uiautomator` or `AUTONOM_ANDROID_UI_BACKEND=uiautomator` turns
the helper off on purpose; `--ui-backend helper` makes a missing toolchain an
`android_helper_unavailable` error instead of a fallback.

#### Optional: scrcpy for the Mobile Canvas

`autonom canvas serve` mirrors an Android target fastest through
scrcpy-server 4.1: the device's own H.264 is decoded in the page, and touch,
keys and the clipboard go to the device as they happen. Without it,
`--transport auto` falls back to `screenrecord` + ffmpeg or to screenshots
and says why. Autonom never downloads the server; a package manager provides
it:

```bash
brew install scrcpy                               # macOS
sudo apt-get install scrcpy                       # Linux; distribution packages may predate 4.1
./scripts/bootstrap.sh --install --with-scrcpy    # either of the above, through the bootstrap
```

`./install.sh --tools` does not install scrcpy. The Canvas finds the server
in this order and uses the first source that is set, reporting it when it is
broken instead of trying the next:

1. `canvas serve --scrcpy-server PATH` (add `--scrcpy-version 4.1` when the
   file name does not say the version);
2. `AUTONOM_SCRCPY_SERVER`, then `SCRCPY_SERVER_PATH` — a file named
   `scrcpy-server-v4.1` (or `.jar`), since its version is read from the name;
3. the server an installed `scrcpy` ships under `<prefix>/share/scrcpy/`, at
   the version `scrcpy --version` prints.

`autonom doctor` reports the result under `optional_tools.scrcpy` and never
fails `--strict` over it. Only 4.1 is accepted: after an upgrade to another
scrcpy release the Canvas falls back until Autonom supports that version.

The decoded picture needs a browser with an H.264 WebCodecs `VideoDecoder`;
any other browser gets the multipart picture with the same streamed input.
Emulators encode H.264 in software, so start one with `-gpu host` for a
usable frame rate (in one measurement a `-no-window` emulator in its default
GPU mode rendered about 13 fps, and `-gpu host` about 38), and lower
`canvas serve --max-size` for more frames.

### iOS Simulator targets (macOS only)

Session, screenshot, logs, deep links, permissions, location, media, and recording
need only Xcode:

```bash
xcode-select -p
xcrun simctl list devices available
```

The UI uses idb first and can recover through the bundled XCUITest runner when
an explicit app session is selected. Full Xcode is required for XCUITest; its
first use builds and caches the helper. See [UI recovery](IOS_UI_RECOVERY.md).
Install idb for the primary backend and additional hardware gestures:

```bash
brew tap facebook/fb
brew trust --formula facebook/fb/idb-companion   # Homebrew refuses untrusted taps
brew install idb-companion

brew install python@3.12 pipx
pipx install --python "$(brew --prefix python@3.12)/bin/python3.12" fb-idb
idb list-targets
```

`./install.sh --tools` runs the same steps when `idb` is missing, except that
it does not install `pipx` itself.

**Two traps worth knowing, because neither error message explains itself:**

1. `fb-idb` does not work on Python 3.14 or newer: it calls
   `asyncio.get_event_loop()`, which became a hard error there. That is why the
   command above pins Python 3.12. If you installed `fb-idb` without the pin and
   every `idb` call dies with `RuntimeError: There is no current event loop`,
   reinstall it:

   ```bash
   brew install python@3.12
   pipx reinstall fb-idb --python "$(brew --prefix python@3.12)/bin/python3.12"
   ```

2. `brew install idb-companion` fails with *"Refusing to load formula from
   untrusted tap"* until the `brew trust` line above is run, and the error names
   neither the tap nor the fix. Prefer the `--formula` form so the grant covers
   one formula rather than the whole tap.

`idb_companion` prints an objc class-collision warning on stderr (it loads Apple
private frameworks). It is cosmetic.

#### Xcode 27: tree works, taps fail

Xcode 27 moved `SimulatorKit.framework` from `Library/PrivateFrameworks` to
`Contents/SharedFrameworks`. An `idb_companion` built before that still looks
in the old place, so `ui tree` works while every tap, swipe, and typed string
fails with `ios_hid_framework_missing`. `autonom doctor` says so: it reports
where SimulatorKit is, the companion build, and `capabilities.ios_hid.ready:
false` next to a working `capabilities.ios_tree`. Either fix works:

```bash
# upgrade the companion (and the client with it)
brew update && brew upgrade idb-companion
pipx upgrade fb-idb

# or install AXe, which drives the simulator HID on its own
brew install cameroncooke/axe/axe
```

With AXe installed, the default `--ios-hid auto` keeps using idb for the tree
and sends input through AXe whenever idb's HID is known broken. Force a route
with `--ios-hid idb|axe` (or `AUTONOM_IOS_HID`) and point at a binary outside
`PATH` with `--axe PATH` (or `AUTONOM_AXE`). Run `autonom doctor` again
afterwards: `ios.hid_backend` names the backend input will use, and `checks`
lists each prerequisite with its fix.

#### Remote iOS targets

The idb client can drive a companion on another Mac, so a Linux orchestrator can
use a Mac simulator farm:

```bash
export AUTONOM_IDB_COMPANION=mac-farm-01:10882
```

Every idb call then carries `--companion mac-farm-01:10882`; `--idb-host` and
`--idb-port` set the same endpoint per invocation.

### Verify what you have

```bash
python3 scripts/autonom.py doctor
```

## Where Autonom writes

Nothing lands in the project directory unless you ask for a file there (for
example, `pretest flow-draft` writes `.autonom/flows/drafts/`).

| Path | Holds |
| --- | --- |
| `~/.autonom/sessions/<id>/` | one run: `session.json`, `journal.ndjson`, shots, trees, logs, network flows, recordings, crashes, pulled files |
| `~/.autonom/apps/<package>/` | per-app knowledge and flow runbooks (`mobile-memory`) |
| `~/.local/state/autonom/` | mock registry, process registry, the mitmproxy CA (mode `0700`), and the snapshots `simulator … pin` takes so `clear`/`reset` can restore the device (`simulator-state/`, `simulator-prefs/`), and what `simulator slim restore` puts back (`simulator-slim/`; without it a slimmed simulator stays slim until `restore --value all=true`) — `$XDG_STATE_HOME/autonom` when that is set |
| `~/.local/state/autonom/android-helper/` | the Android helper's build cache (`builds/<id>/classes.dex`, a `builds/<id>.failed` note for a build that failed, `build.lock`, `tool-versions.json`) and one record per device (`devices/<serial>.json` and its locks, mode `0700`). Deleting it costs one rebuild |
| `~/Downloads/Autonom/<device>/` | Mobile Canvas screenshots and recordings, at most 200 files or 2 GB per device (the oldest are deleted). `--captures-dir` or `AUTONOM_CAPTURES_DIR` moves it |
| `~/.cache/autonom/` | caches of device frames, device languages and the macOS host video helper; safe to delete |

`AUTONOM_HOME` moves the `~/.autonom` and `~/.local/state/autonom` paths under
one root, not the captures or the caches. Session artifacts can hold
screenshots, logs, and captured traffic, and the captures folder can hold
screenshots and recordings: treat both as sensitive and delete them when an
investigation ends.

Binary paths can be pinned without flags: `AUTONOM_ADB`, `AUTONOM_SIMCTL`,
`AUTONOM_IDB`, `AUTONOM_AXE`, `AUTONOM_EMULATOR`, `AUTONOM_MITMDUMP`; the
scrcpy-server file with `AUTONOM_SCRCPY_SERVER` or `SCRCPY_SERVER_PATH`.

On an Android target, the Mobile Canvas scrcpy transport pushes its server
to `/data/local/tmp/autonom-scrcpy-4.1.jar` and, while it streams, holds one
`adb forward`, which it removes when it stops.

The on-device helper is pushed as `/data/local/tmp/autonom-helper-<build>.dex`
(about 50 KB; one build at a time, an older one is removed by name when a new
build starts) and writes start and exit lines, never request content, to
`/data/local/tmp/autonom-helper.log`. While it runs it is a process named
`autonom-helper` holding the device's UiAutomation and one
`adb forward tcp:<port> localabstract:autonom-helper`. It exits by itself
after 2 minutes without a call; `autonom ui helper stop` and `session stop`
end it at once and remove only that forward.

## Put `autonom` on PATH

Every example can be run as `python3 <autonom-root>/scripts/autonom.py …`, which
needs no installation at all. To get the shorter `autonom …` form:

```bash
./scripts/install_cli.sh                    # symlink into ~/.local/bin
./scripts/install_cli.sh --bin-dir /usr/local/bin
./scripts/install_cli.sh --copy             # a launcher script instead of a symlink
./scripts/install_cli.sh uninstall
```

A symlink rather than a package install: the CLI is one stdlib-only script, so
there is no virtualenv, no pip, and no build step — and an edit in the
repository takes effect on the next invocation. The script resolves its own
library directory, so the link works from any directory.

If `~/.local/bin` is not on your `PATH` the installer says so and prints the
line to add. Verify with:

```bash
autonom version
autonom doctor
```

## Codex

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

Local checkout:

```bash
codex plugin marketplace add /absolute/path/to/autonom
codex plugin add autonom@autonom
```

Start a new Codex thread after install so the skill index reloads.

See [Claude Code](#claude-code) below for what the MCP server is and what it
needs.

## Claude Code

Install as a plugin — skills load namespaced as `autonom:<name>`:

```bash
claude plugin marketplace add aiatsuk/autonom   # or /absolute/path/to/checkout
claude plugin install autonom@autonom
```

From a checkout or extracted bundle, `./scripts/install_claude.sh` runs the
same two commands and is safe to re-run.

Installed plugins are copied into a versioned cache, not referenced live.
After the source changes, run `claude plugin update autonom@autonom` (or
re-run the script); releases bump the version precisely so the cache notices.

Start a new Claude session after install so the plugin loads.

The plugin also declares an MCP server, `autonom mcp serve`: the agent loop
(`tap`, `wait`, `screen`, ...) as tools whose calls run inside one long-lived
process, with no start-up per call. It needs `autonom` on the `PATH` Claude
Code starts with ([Put `autonom` on PATH](#put-autonom-on-path)); without it
the server is listed as failed in `/mcp` and the skills work as before. To
add it by hand to any MCP host: command `autonom`, arguments `mcp serve`.

### Fallback: loose skills

Without the `claude` CLI (`install_claude.sh` falls back to this on its own),
the same skill bodies install as plain directories:

```bash
./scripts/install_skills.sh claude
# or explicit:
./scripts/install_skills.sh --link ~/.claude/skills
```

Claude then discovers each skill as `autonom-<name>` (directory-name prefix,
collision-safe). Reinstalling sweeps previous `autonom-*` entries first, so a
skill renamed or removed from the package does not linger as a stale copy.

## Grok

```bash
./scripts/install_skills.sh grok
# or:
./scripts/install_skills.sh --link ~/.grok/skills
```

## Generic / other agents

Any agent that loads directories of the form:

```text
<skill-root>/<skill-name>/SKILL.md
```

can consume Autonom:

```bash
./scripts/install_skills.sh --link /path/to/agent/skills
./scripts/install_skills.sh --copy /path/to/agent/skills   # offline copy instead of symlinks
```

Optional prefix (default `autonom-`):

```bash
./scripts/install_skills.sh --link ~/.my-agent/skills --prefix ""
```

## Verify

From a git checkout (the release bundle does not carry the tests):

```bash
./scripts/run_checks.sh
```

Checks do not need Flutter, the Android SDK, a JDK, Xcode, idb, or mitmproxy. The
suite sets `AUTONOM_ANDROID_UI_BACKEND=uiautomator`, so no test builds or starts the
Android helper unless it asks for a fake one; `AUTONOM_REQUIRE_ANDROID_BUILD=1` runs
the one test that builds the real helper with this machine's JDK and SDK. The suite
includes a sweep that runs every CLI verb with an empty `PATH` and asserts each
one fails with a single machine-readable `error_code` instead of a traceback, so
"green on a bare machine" is an actual check rather than an assumption.

## Uninstall

Claude Code plugin:

```bash
claude plugin uninstall autonom@autonom
claude plugin marketplace remove autonom
```

Loose skills:

```bash
./scripts/install_skills.sh uninstall claude
./scripts/install_skills.sh uninstall grok
./scripts/install_skills.sh uninstall --link /path/to/agent/skills
```

Codex: remove the marketplace plugin with the normal Codex plugin commands.
