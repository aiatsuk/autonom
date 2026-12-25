# Autonom — how the whole harness works

The map behind the short work loop in [`../SKILL.md`](../SKILL.md): how the
harness is built, every verb, where files live and how backends recover. Read
the part you need; the loop and its recipes come first.

Autonom lets an AI agent **test and debug a real mobile app** on an Android
emulator or an iOS Simulator, with evidence. The same verbs work on both
platforms.

## When this applies

Any task about a *running* app: reproduce a bug, walk a flow, check a screen,
read logs, see what the app sent and how it reacts to a bad response, profile,
or validate a release. If the task is only about *writing* code, route straight
to the stack skills via `project-router`.

## How it is built (the mental model)

Three layers, and it helps to know which is which:

1. **The CLI control plane** — `scripts/autonom.py` (installed as `autonom`).
   One dependency-free JSON API. Every reply is one line of JSON (a stream, one
   line per event); in an agent-profile session the act and wait verbs answer
   in a few lines of text instead, and `--json` prints their JSON line. An
   expected failure
   prints `{"ok": false, "error_code": "...", "hint": "..."}` on stderr with exit
   code 2, so you branch on a stable code, never parse prose. This is the source
   of truth; the skills are how to use it well.
2. **Thin verb-skills** — `mobile-session`, `mobile-screen`, `mobile-network`
   wrap the CLI verbs with the judgement to use them.
3. **Knowledge** — `mobile-memory` (`~/.autonom/apps/<pkg>/`) carries what was
   learned about an app once, so a flow is replayed, not re-derived.

Sessions, mocks, the process registry, and per-app knowledge are all
**machine-global** under `~/.autonom/` — a run is not tied to the directory it
was launched from, and the active session is found from anywhere.

## First moves

If `autonom` is missing after a marketplace install, use `autonom-setup` to
install the matching release runtime. Use the absolute executable path it
returns when Desktop or the shell has a different PATH.

At the start of a new Autonom task, check the installed plugin and CLI versions
against their configured source once. Use `autonom-setup` and its
[update procedure](../../autonom-setup/references/updates.md) to download and
install a newer version when needed. Keep the existing agent scope and source;
defer updates while a device session is active so its tools stay consistent.
If the source cannot be reached, report that the update check is inconclusive
and work with the installed version.

```bash
autonom doctor          # what can this machine actually do? tools, session, orphans
autonom devices         # Android + iOS in one list; each entry has a `running` flag
```

`doctor` is honest: green means installed, not proven. If something is missing it
names the exact fix.

## The end-to-end loop

```bash
# 1. Own a target (boot it first if needed)
autonom devices boot --avd Pixel_9                 # or --udid <sim>; session start also boots a sim
autonom session start --serial emulator-5554 --app-id com.example.app --profile agent
                                                   # agent profile: outline trees, actions return the new screen

# 2. See the screen, then act by meaning (not coordinates)
autonom ui tree                                    # compact outline of the screen
autonom ui tap --desc "Log In" --until text="Welcome"   # reply: status, screen, changes
autonom ui type "test-user"                        # into the focused field
echo '[{"tapOn":{"visibleText":"Profile"}},{"assertVisible":{"visibleText":"Sign out"}}]' \
  | autonom ui do                                  # a known path in one call; stops at the first failing step

# 3. Watch what happens
autonom session outputs                            # what is followable + tail -f hints
autonom logs follow --source device --grep 'Error' --max-seconds 60   # live, bounded NDJSON
autonom network start --i-understand-mitm          # decrypt + record (consent-gated)
autonom network attach --i-understand-mitm
autonom network requests list --host api.example.com --status 401
autonom metrics snapshot --label baseline          # memory/CPU point, honest semantics

# 4. Force a failure and check the UI reacts
autonom network mock add --url '.../v1/login' --status 500 --json '{"error":"x"}'
autonom ui tap --desc "Log In"
autonom ui find --text "Something went wrong"

# 5. Capture evidence + record what you did
autonom screenshot --task login --label "500 error state"
autonom note add "login shows the generic error banner on 500; retry works" --task login

# 6. Read the run back, then clean up
autonom journal --max 50                           # the last 50 entries of this session's timeline
autonom session stop                               # tears down proxy/stream best-effort
```

Everything from step 1–6 is appended to the session **journal** automatically
(`~/.autonom/sessions/<id>/journal.ndjson`): every verb, its scrubbed arguments,
the result, and your notes. `autonom journal --kind note` / `--verb 'ui tap'`
reads it back — the record you use to re-check or hand off a flow.

## The agent profile

Start the sessions you drive with `session start --profile agent`. In that
session `ui tree` prints the compact outline, and `ui tap`, `ui type`,
`ui fill`, `ui swipe` and `ui key` wait for the screen to settle and report it in the same
reply, as a few lines of text: the status, `screen:` (the app and screen now
showing) and `changes:` (what appeared, went or changed). `--json` prints the
JSON line with every key (`screen.outline`, `changes`, `foreground`), and
`--screen` adds the whole outline to the text. Read the next step from that
reply instead of calling `ui tree` after every action; an `observe failed`
line (`observe_error`) means the input was sent and only the read failed, so
read the tree and never repeat the input. `--until` waits in the same call
for a node, for a node to go, or for a request the proxy records; `--shot
LABEL` takes the evidence screenshot. `ui do` runs a path whose steps you
already know (Flow v1 steps on stdin) in one call and stops at the first
failing step. Without the profile every command replies as before;
`--observe` asks for the new screen on one command, `--no-observe` skips it.
`mobile-screen` has the details.

## Android: the on-device helper

On Android, Autonom reads the screen and sends input through its own small
helper program on the device, built on the first Android call from the local
JDK and Android SDK and cached. A read takes tens of milliseconds instead of
the ~2 s of `uiautomator dump`, a screen that never goes idle is still read
(`settled: false`), any text can be typed (`ui type`, and `ui fill` to
replace a field's text), reads report a keyboard or a dialog in `signals`
(reporting only: nothing is clicked for you), and `screenshot --agent` makes a
small JPEG whose `coordinates` note converts image pixels to `ui tap` values.

- Without a JDK or SDK the same commands work through uiautomator and adb
  input; the reply says so with `fallback_reason` and a `fallback_hint`.
  `--ui-backend uiautomator` (or `AUTONOM_ANDROID_UI_BACKEND=uiautomator`)
  opts out on purpose.
- The helper holds the device's UiAutomation until 2 minutes after its last
  call. Before uiautomator2, Appium or another UiAutomation tool uses the
  device, run `autonom ui helper stop` (`ui helper status` says whether one
  runs); `session stop` stops it too.

## What you can do (verb catalog)

| Area | Verbs |
| --- | --- |
| Discover | `doctor`, `devices`, `devices boot/shutdown` |
| Session | `session start/show/list/stop/launch/force-stop/clear/uninstall` (`session start --label`, `session start --profile agent`, `session list [--all]`) |
| Shared control | `control status/acquire/renew/release` — the device's control lease; claim it with `--control-holder`/`--control-generation` |
| Screen | `ui tree/find/wait/tap/swipe/type/fill/key/do` (`ui wait --settled` or by selector with `--gone`, `ui tree --format outline`, `--observe`/`--no-observe`, `--until`, `--shot`, `--json` and `--screen` on the actions, `ui fill` to replace a field's text on Android, `ui do` for several Flow steps from stdin in one call); `find`/`tap` resolve on-screen matches first, and a node that is not on screen is `visible: false` in the tree and refused by `tap` (`element_offscreen`); `pinch/rotate/shake` are refused on both platforms; Android input via the on-device helper or adb, iOS input via idb or AXe, named in `backend`; `ui helper status/stop` for the Android helper |
| First run | `tour` — overview, the workflow, this machine's targets, and `--run` to walk three screens into Settings: before/after screenshots, hierarchy, and device log attached to each tap or back, an assertion that the screen changed after each, an HTML/JUnit report, and a written account |
| Evidence | `screenshot` (with `width`/`height`; `--agent` on Android: a small JPEG with `scale` and a tap-coordinate note), `shots list/show`, `record start/stop`, `note add/list`, `journal` |
| Slim simulators (iOS) | `simulator slim suggest\|apply\|verify\|restore`, `devices boot --slim`, `metrics simulator` — background services off, about 450 MB per simulator instead of 1700 MB with `minimal`; see `mobile-session` |
| Deterministic state | `simulator status-bar pin\|clear` (both platforms), `simulator keyboard pin\|reset\|show` (iOS), `simulator animations pin\|reset\|show` (Android) — remove clock, battery, animation, and autocorrect noise from before/after comparisons; `verified` only after a read-back |
| Device state | `open` (deep link; Android names the activity that took it in `handled_by`), `permissions`, `location` (iOS + Android emulator), `media add`, `file ls/pull` |
| Push notifications | `simulator push compose\|send` — describe a push once (`title`, `body`, `data`, ...); iOS through `simctl push`, an Android emulator into the app's own FCM receiver (a `google_apis` image) or a plain notification in the shade; see `mobile-session` |
| Diagnostics | `logs tail`, `crash list/show` |
| Live observation | `session outputs`, `logs follow`, `network requests follow`, `journal --follow` — bounded NDJSON streams |
| Metrics | `metrics snapshot/series/list-presets`, `metrics memory capture/analyze/warn`, `metrics frames …`, `metrics trace --preset …` |
| Network | `network start/stop/status/attach/detach`, `network requests list/show/wait`, `network mock …`, `network export --har` |
| Flows | `flow check/fmt/list/run` — repeatable Flow v1 files with exact selectors and failure classes |
| Ticket pre-test | `pretest start/context/kit/check/finding/flows/health/pack/review/rerun` — one ticket and its diff checked on the device under an action budget and forbidden-tap rules, packed with an honest verdict (`ticket-pretest`) |
| Housekeeping | `processes`, `cleanup` |

## Which skill for what

- **`project-router`** — load next: classifies the repo and narrows to the
  stack-specific skills. This skill is the map; the router is the dispatcher.
- **`toolchain-doctor`** — read `autonom doctor`, inspect SDK/toolchain state.
- **`mobile-session`** — own a target, the artifact dirs, the journal.
- **`mobile-screen`** — trees, semantic find/tap, gestures, screenshots.
- **`mobile-network`** — capture, mock, HAR — consent-gated MITM.
- **`mobile-flow`** — repeatable Flow v1 files: author, validate, run, replay.
- **`mobile-memory`** — read/write per-app knowledge and flow runbooks.
- **`ticket-pretest`** — pre-test a ticket, PR or diff on a device before QA:
  plan checks, run them with evidence, pack, report the verdict.
- **`android-debugger-agent` / `ios-debugger-agent` / `flutter-debugger-agent`**
  — build-run-inspect for a specific stack.
- Domain packs — `flutter-*`, native `android-*` / `compose-*` — for testing,
  performance, memory, release validation, platform layers.
- **`autonom-setup`** — install, check for updates, refresh the plugin and CLI,
  or hand the harness off to another machine/agent.

## The evidence ladder

Each rung is stronger evidence than the one before it. Climb as far as the
claim needs, and say which rung the evidence reached:

```
code → unit/widget test → integration on an explicit target →
screenshot + UI tree + logs → profile / memory / network → before/after replay
```

## Keep the conversation small

Every reply you read is carried through the rest of the session, so read in slices:

- **Bound every read.** `logs tail --max-lines N --grep P`, `logs follow --max-seconds S
  --max-lines N`, `journal --max N` (or `--kind` / `--verb` / `--grep`), `network requests
  list --max N --since-id F`, `ui tree --format outline --interactable` (`--max-nodes` /
  `--max-depth` on a very large screen).
- **Big artifacts stay on disk.** A HAR, a heap dump, a trace report or a full log is cited by
  path or evidence ref; open only the part a finding needs.
- **Hand bulk reading to a helper** when the host can start one: give a long log, a HAR or a
  trace report to a small, fast model and take back the lines that matter with file and line.
  A wrong summary is cheap to check against the file. Taps, edits and judgement stay with the
  main agent.
- **Pick the model once.** These skills never ask for a model (some ask for high effort): start
  the session on the model the job needs and keep it. Switching mid-session makes the host
  re-read the whole conversation and can drop earlier reasoning.

## Rules that keep the work honest

- **Consent is real.** `network start/attach` decrypt traffic and change device
  config: they need their `--i-understand-mitm` (and `--install-ca`) flag every
  time, plus a typed phrase on a terminal. Consent is never cached.
- **Exit 0 ≠ it worked.** A tap returning ok does not prove the screen changed.
  Read the action's `changes` and `screen` (agent profile or `--observe`), or
  compare before/after trees or screenshots.
- **A mocked screenshot is a lie waiting to happen.** Captures taken while a mock
  is active are flagged `screenshot_shows_mocked_data`; never present them as real
  backend behaviour.
- **Never surface secrets** — tokens, keystores, `.env`. The journal and captures
  mask credential-shaped values by default; keep it that way.
- **One explicit target.** With more than one device attached, pass `--target` /
  `--serial` / `--udid`; ambiguity is an error listing candidates, never a guess.
- **iOS text lives in `desc`** (from `AXLabel`), not `text` — select with `--desc`.
- **Signals report, they never act.** An Android `signals.dialog` names a
  permission dialog, an alert or a dialog in its own window (`window`: a
  popup, or a modal dialog such as a Compose one, seen from the active
  window leaving the screen partly uncovered) over the app; deciding which
  button to tap is your job, and Autonom never dismisses it for you.
- **An agent screenshot is not in screen pixels.** Tap from the tree; when
  you must tap something only the image shows, convert with the reply's
  `coordinates` note.
- **A person can take the device.** In the Mobile Canvas a person's first
  input on a device nobody holds takes its control lease; from then on your
  device-changing commands are refused `control_held` (exit 2, nothing ran)
  and a running flow ends `interrupted`. Do not retry in a loop: wait until
  `autonom control status` reads `free` (idle release after 120 s,
  or the page closed), then re-run. To keep a device for a longer job,
  `control acquire --holder agent:<name>` and pass the printed claim; a
  person can still take over, and your next action then fails
  `control_generation_stale`.

## Where things live

```
~/.autonom/sessions/<id>/   shots, trees (full history), logs, network, recordings,
                            crashes, files, journal.ndjson, session.json,
                            flows/<run_id>/events.ndjson  (flow run evidence)
~/.autonom/apps/<package>/  per-app knowledge: app.md, flows/, bodies/  (mobile-memory)
~/.local/state/autonom/     mocks registry, process registry, control/ leases, android-helper/
                            (helper builds, per-device records)  (machine-level, persistent)
```
Flow *files* are repository source (conventionally `.autonom/flows/` in the
app repo — see `mobile-flow`); only run artifacts land under `~/.autonom`.

## Backend recovery and explicit sessions

Keep device actions inside the Autonom CLI, including screenshots and recovery.
`--session-id <id>` binds one command to that session (its artifacts and journal)
without changing the current session. A stopped session stays readable (`journal`,
`shots`, `logs`, `report` but not `report serve`, `session show|outputs`) and refuses
everything else with `session_stopped`; another target's flags are refused with `session_target_mismatch`.
One session per machine store still applies: `session start` refuses a second one
unless `--alongside` (one live session per target); `autonom session list` shows
the live ones with their labels and which is `current`.
A stopped session's journal never grows: a command that names it is journaled in the
current session, if there is one.

On iOS, `--ui-backend auto` tries idb (its input still routed by `--ios-hid`, AXe
included) and falls back to the bundled XCUITest runner when idb's tree is empty, has
no usable root frame, or fails; the runner then serves both tree and input. An app
session with `--app-id` and full Xcode are required for the optional runner; its first
use builds and starts the helper. `--ui-backend xcuitest` selects it directly;
`--ui-backend idb` isolates idb diagnosis. The option on `session start` persists the
choice. `capabilities --probe` measures current UI readiness; without a recent read,
`ui.accessibility` describes installed tooling only.

On Android, `--ui-backend auto` uses the on-device helper and falls back to
`uiautomator dump` and adb input with `fallback_reason`; `--ui-backend helper`
refuses to fall back (`android_helper_unavailable`), `--ui-backend uiautomator`
never builds, starts or asks the helper, and `session start` persists the choice.

For duplicate labels use the observed identifier or add `--role button --mode exact`.
A `stale_ui_element` refusal happened before input: refresh the tree and reselect.
A `ui_action_uncertain` result means input may have happened: inspect the screen
before doing anything else and never automatically repeat the mutation.
A `display_geometry_unavailable` refusal must not be worked around with guessed scale.
Screenshots remain `autonom screenshot` even when the tree is empty.

Android launcher failures can be handled with
`session launch <app> --activity <component>`; normal launch now resolves the
launcher Activity automatically.
Use before/after trees or screenshots to verify the actual result. Fallback choices
and flow steps remain in the session journal. Implementation details:
<https://github.com/aiatsuk/autonom/blob/main/docs/IOS_UI_RECOVERY.md>.

## Related

- [`../SKILL.md`](../SKILL.md) — the work loop; `../recipes/` — one step each.
- `project-router` — narrows to the stack.
- `mobile-session`, `mobile-screen`, `mobile-network`, `mobile-memory` — the verbs.
- [USAGE.md](https://github.com/aiatsuk/autonom/blob/main/docs/USAGE.md) and
  [CAPABILITIES.md](https://github.com/aiatsuk/autonom/blob/main/docs/CAPABILITIES.md)
  — deeper reference.
