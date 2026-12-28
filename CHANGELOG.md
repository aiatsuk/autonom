# Changelog

All notable changes to Autonom are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
semver as enforced by `scripts/validate_plugin.py` (the library version in
`scripts/autonom_lib/__init__.py` is the single source of truth).

## [Unreleased]

### Fixed

- **A session on an iOS simulator and its first screen are ready about 10 s
  sooner.** `idb` was asked for its devices twice, at the session's start and by
  `idb connect` before the first screen, and with no iPhone attached each listing
  waited 5 s for one. Autonom now has it look for simulators only. The same wait
  is gone from `doctor`, when a lost companion is replaced, and from a single
  `idb` call that finds no companion running. With `--idb` or `AUTONOM_IDB` the
  listing that `idb` itself makes when it starts a companion stays as it was:
  such a client may have a companion of its own.
- **`ui do` and the MCP tool `steps` no longer answer with an older screen on
  iOS.** After a tap that found no node, the next command in the same
  `mcp serve` process could report the screen from before its last steps.
- **`mcp serve` returns to the fast iOS route after one failed read.** It used
  to run a slower `idb` process per call until it was restarted. Now it asks the
  device daemon again at the next command, or after 60 s when the daemon had
  stayed silent, ended during a read or took over a second to refuse.
- **Android returns to the on-device helper after a failed start.** One start
  that took over 5 s, on an emulator still booting for example, kept every call
  on the slower `uiautomator` until the device rebooted. The helper is now tried
  again after a minute, then every 10 minutes, also by an open Mobile Canvas.
  `ui wait --settled` no longer counts such a failed start against its
  `--timeout-ms`, so a still screen is not reported as unsettled.

## [0.41.1] - 2026-12-28

### Fixed

- **iOS: a flow no longer changes to the slower XCUITest runner because a sheet is
  opening.** While a sheet opens, closes or changes page, idb's `ax` read holds
  little more than the app for up to 0.7 s. The device daemon then asked `axbridge`
  at once, whose answer has no usable screen frame, so the command started the
  XCUITest runner. The daemon now makes a nearly empty `ax` read again for up to 1 s
  (0.4 s once it holds more than the app; longer when idb itself answers slowly), also
  for an app that has just started. A screen that stays so, such as a map or a web form
  inside an app, costs this wait once and not at every tap, until `ax` lists a full
  screen again. Safari, and a screen whose `ax` read names a web view, are read as
  before.
- **iOS: two Autonom homes no longer fight over one simulator.** When a session of
  another `AUTONOM_HOME` had its XCUITest runner on the simulator, a second start
  ended the first runner and then failed too. The second is now refused before
  anything is built or started, with `ui_bridge_in_use`, `runner_pid` and
  `runner_home`; the first keeps working. A runner that nobody uses still ends by
  itself after five minutes. Two starts at the same moment can still collide.
- **`xcuitest_start_failed` says what happened.** The message and the new keys
  `runner_exited`, `exit_status` and `waited_s` tell a runner that exited from one
  that was not ready in time, and after how long.

## [0.41.0] - 2026-12-27

### Fixed

- **Canvas closes a downloaded capture once.** Each download of a screenshot or
  recording closed its file twice. When another file had already got the same
  number, the second close shut that one instead, and a download could answer
  404 (`capture_not_found`) for a file that was there.
- **The release bundle carries the files it points to.** `docs/`, `schemas/`,
  `SECURITY.md`, `AGENTS.md` and `THIRD_PARTY_NOTICES.md` were only in the
  repository, while the bundled README, the CLI's hints and the code named them.
- **`./install.sh --tools` installs `fb-idb` with Python 3.12.** With Python
  3.14 or newer every `idb` call failed. The commands that `doctor` and the
  guided tour print pin the same version.
- **`crash list` on iOS reads the JSON lines that current `idb` prints.** Every
  crash used to get the same broken name, so the pre-test baseline could not
  tell a new crash from a known one.
- **The Canvas no longer tells you to use a Take over button that its page does
  not have.** The documentation now says how to take a held device.
- **The Android memory capture script of `android-memory-leaks` runs on the
  bash 3.2 that macOS ships** when no serial is given.
- **`media add` names the contacts service when a contact card cannot be
  imported on a slimmed simulator** (`simulator_service_disabled`), as it does
  for photos.
- **The warnings about push and universal links on a slimmed simulator say what
  was measured.** A push sent with `simulator push send` still arrives; the app
  only gets no device token.
- **`simulator slim restore` checks its values before it changes anything.** A
  value that is not a boolean, such as `details=maybe`, was refused only after
  everything had been put back and the record of it deleted.

### Changed

- **Autonom has a new logo and new colors.** A flower with a star cut out
  replaces the robot as the plugin's icon, and the brand color in the Codex
  manifest is now `#9E1938` instead of `#00C2A8`. The icon keeps its file name,
  `assets/autonom.png`.
- **The pre-test page shows links and the selected filter in blue**
  (`#203ED1`, and the light violet `#C5BEFF` on a dark page) instead of the old
  teal. The colors of the verdicts are the same. The number in the selected
  filter is no longer faded: it had too little contrast.
- **The plugin links to <https://iatsuk.com/autonom/>**, the present address of
  the documentation, in both manifests, the READMEs and the terms.
- **The privacy and security texts name every copy of a request or response
  body that capture saves**: the preview, the redacted copy of a text body up
  to 4 MiB (since 0.37.0), and the full, unredacted one that only
  `--capture-bodies` adds.
- **iOS: an auto session returns from XCUITest to idb.** One empty idb tree used
  to move the session to the slower XCUITest runner until it ended. An empty tree
  is now read once more before the fallback, and afterwards the first read of a
  command asks idb again: after 5 s, then after twice as long per failure, up to
  once a minute. One command never mixes the two backends, an input alone never
  probes, and an explicit `--ui-backend` is never changed.
- **`simulator slim` has a new service catalog, made from our own
  measurements.** The services were switched off on iPhone 17 simulators with
  iOS 27.3 while a test app and the usual testing tools were checked.
  `simulator slim presets` says for each category what stops working without
  it. Three minutes after a boot with no app open a stock simulator took about
  1700 MB, `optimized` about 535 MB and `minimal` about 450 MB; the first boot
  of a new simulator takes more. It replaces the catalog of 0.39.0
  to 0.40.2, and these figures replace the ones given there.
- **`optimized` switches off more than before.** Among others iCloud, the
  Apple Account, access to Siri, Spotlight search, Wallet, Game Center,
  MusicKit, ShazamKit, Focus and alarms, Managed Settings and the checks for
  sensitive content are now off as well, and the document picker shows an
  error in place of the recent documents. Purchases, photos, contacts,
  calendars, website links, push and sharing stay on. `simulator slim presets`
  lists every area. If your app uses one that is off, add it: `need=icloud`,
  `need=sirikit`, `need=core-spotlight`, `need=passkit`, `need=game-center`,
  `need=document-picker` and so on. An area without such an id is kept with its
  category: `enable=focus-and-clock` for Focus, `enable=wallpaper` for the
  wallpaper.
- **`minimal` changed too.** The share sheet now opens blank, the document
  picker is nearly empty, and access to Siri, passkeys, Game Center,
  ShazamKit, Focus, alarms and Managed Settings are off. Add
  `need=share-sheet`, `need=document-picker`, `need=authentication-services`
  and so on for what your app uses.
- **Most category and feature ids of `simulator slim` changed.** A profile
  file or setting with an old id is refused with `slim_profile_invalid`, which
  names the id, and so is a service in `keep` that the catalog no longer
  lists. `simulator slim presets` lists the present ids, `show` and `suggest`
  answer with them, and `suggest` writes a new profile for an app.
- **Simulators slimmed by an earlier version are still handled.** `simulator
  slim restore` puts back everything that was recorded, and `apply` puts back
  the services that the new catalog no longer lists. What someone else changed
  since is left alone, as before. Until you apply again, `verify` reports the
  difference between the old and the new catalog (exit 1), and `--slim`
  refuses a booted simulator. Run `simulator slim apply` with your settings
  and `reboot=true` once.
- **`simulator slim presets` lists the services that always stay on, with the
  reasons.** They are the six without which the simulator or an Apple app
  failed: `com.apple.geod`, `com.apple.navd` (Maps retries without pause),
  `com.apple.translationd` (Messages and the Translation framework do),
  `com.apple.sleepd`, `com.apple.nanoregistryd` and
  `com.apple.managedconfiguration.profiled`.
- **`simulator slim` warns when a setting splits two services that need each
  other** (`slim_pair_split`), for example `disable ids=finance-kit`, which
  leaves Wallet waiting for a service that is off.
- **`simulator slim` keeps its record when a command stops halfway.** `enable`
  and `disable` now write the record before they switch anything, so `restore`
  works after launchd stopped answering, after Ctrl-C and after a kill. A
  simulator that does not finish its shutdown is booted again before the error
  comes, and only one command at a time changes its services.
- **`simulator slim apply` checks the list for the next boot as well.** On a
  booted simulator that is as asked already it used to answer `verified`
  although that list could say something else, and the next boot undid the
  slimming. Now it brings the list in line without a reboot (`store_updated`),
  and so does `--slim`.
- **`simulator slim` refuses a record or a service list it cannot read**
  (`backend_failed`) before it changes anything. `apply`, `enable`, `disable`
  and `--slim` used to write over a damaged record. `restore --value all=true`
  clears a damaged record; a service list that cannot be read has to be moved
  away, as the error says.
- **`simulator slim enable` and `disable` warn about a service that should
  always stay on and is off**, for example from an earlier version, when it
  belongs to a feature you name (`slim_protected_off`). The warning gives the
  commands that bring it back. `restore --value all=true` switches it on.
- **The reply of `simulator slim presets` changed.** In `categories`,
  `summary` replaces `description` and `downside`, `measured_mb` replaces
  `approx_memory_mb`, and `optimized` is new. `total_labels` replaces
  `catalog_labels`, `catalog_source` is gone, and `protected` and
  `measured_on` are new; each feature says in `protected` how many of its
  services always stay on.

### Added

- **Every skill has an icon.** The 25 skills are sorted into the six chapters
  of the documentation, and each chapter has its own pair of colors. A host
  that reads `agents/openai.yaml` finds the icon and the color there
  (`icon_small`, `icon_large`, `brand_color`).
- **Canvas pages and flow reports have a favicon**, so you can find their
  browser tabs. The logo's flower also stands beside the name Autonom in the
  Canvas workspace, on the pre-test page and at the foot of a flow report.
- **`docs/BRAND.md` explains the logo and the colors**: which file to use, the
  smallest size, the six palettes and what not to do. The SVG files are in
  `plugins/autonom/assets/`.
- **`validate_plugin.py` checks icons and colors.** An icon that a manifest or
  a skill names has to be a file inside that plugin or skill, and a brand color
  has to be written as `#RRGGBB`, in quotes in a YAML file.
- **`doctor` says when Node 22+ is missing for the iOS device daemon.** Without
  it every iOS read and input silently uses the slower idb process. The new
  `optional_tools.node` entry reports the version and path, and the warning
  `ios_daemon_node_unavailable` gives the fix. `--strict` is unchanged.
- **`simulator slim suggest` recognizes more of what an app uses**, such as
  CallKit, MusicKit, AlarmKit, Translation and Foundation Models. The share
  sheet and the document picker leave no trace in an app, so add `share-sheet`
  and `document-picker` to `need` yourself.

### Removed

- **The release bundle no longer carries `examples/`.**

## [0.40.2] - 2026-12-14

### Changed

- **The `steps` tool and the act-and-wait recipe show an example that works on
  both platforms.** The example selects by `visibleText` (the label, wherever
  the platform keeps it) and no longer ends in `"back"`, which iOS refuses.
  The tool description now says that step selectors match the whole value,
  while the `tap` tool matches a part, and that `"back"` is Android only. The
  `ui do` hints and its docstring use the same form.
- **The MCP tool list says what a parameter means where a wrong guess costs a
  call.** `screen.max_nodes` (default 200), `tap` `x` / `y` / `hold_ms` and
  `swipe` `from` / `to` (Android pixels, iOS points), `type_text` (the
  `no_focused_field` reply, a `!` line or an error), `key` (the iOS key names and HID code) and
  `wait.timeout_ms` (the defaults) each gain one short description.
- **The "N more" line names the flag in both forms.** It reads `(whole screen:
  --screen, or whole_screen on the MCP tools)`, so a model that only has the
  MCP tools no longer reaches for a CLI flag.
- **`mobile-screen` no longer tells an agent to act on refs.** No verb, tool
  or Flow selector takes a ref (`n5`), so step 5 of its loop now says a ref
  names a node in one outline only and to act with `--text`, `--desc`,
  `--resource-id` or `visibleText` instead.
- **Stated counts match the repository.** AGENTS.md no longer gives a stale
  test count for the unittest suite, and the plugin README says 25 skills.

### Fixed

- **`logs tail --max-lines 0` on an iOS session's stream file returns every
  line of the `--since` window.** It read one line and reported a cut
  (`total_matched=1`, `truncated=true`); like the Android and `log show`
  paths, 0 now means no line limit, with true counts. With no line limit the
  read is bounded by `--since` (30 s by default), as it is on those paths, so
  the reply is not the whole session log. A read with a line limit is
  unchanged: the last lines of the file, whatever their age.

### Added

- **`logs tail` and `crash show` say when they cut their output.** `logs tail`
  adds `total_matched` (lines that matched before the cut to `--max-lines`)
  and `truncated`; on iOS with a session's stream file the count is a lower
  bound when the file held more than four times `--max-lines`. `crash show`
  adds `preview_truncated` and `lines_total` next to its 100-line `preview`.
  All four keys are additive.

## [0.40.1] - 2026-12-09

### Fixed

- **Android: popup menus that do not take focus are in `ui tree` and `ui
  find`.** Through the on-device helper a read now lists, after the app's own
  nodes, the app's popup windows drawn above it that never become the active
  window: the text-selection menu (Cut, Copy, Paste, Share, Select all), its
  handles, and others such as a dropdown or a non-focusable Compose `Popup`.
  So `ui tap --text Copy` works without a coordinate tap. The app's nodes keep
  their refs; the keyboard, system windows and other apps are never added;
  `signals.dialog` for such a popup now lists the popup's own buttons; the
  helper's windows list adds `in_tree`. Checked live on an API 29 emulator:
  `ui tap --text Copy` copied the selected word. Limit: on API 37 the system
  draws the text-selection menu in another process and Android does not give
  its items to accessibility clients, so only the popup's window shows
  (`signals.dialog` with no buttons): take a screenshot and tap by
  coordinates there. The `uiautomator` backend still reads the active window
  only.

## [0.40.0] - 2026-12-09

### Added

- **Android clipboard: `simulator clipboard set` and `get` work on every
  Android version.** The on-device helper gained `clipboard_set` and
  `clipboard_get`: it runs as the shell user, which Android lets write the
  clipboard and read it from the background, while `cmd clipboard` is
  missing on most builds (API 29, 36 and 37). `set` is read back
  (`verified: true`) and `get` returns the text an app copied, so a "Copy"
  button can be checked directly. Without the helper `set` falls back to
  `cmd clipboard` (`backend: cmd`, `fallback_reason`), and `get` is still
  `clipboard_unavailable`, now with the reason. `simulator clipboard --text
  TEXT` is short for `--value text=TEXT`, and its text is masked in the
  session journal like `--value`. Checked live on API 29 and API 37
  emulators: Unicode, quotes and `$HOME` round-trip exactly, an app pastes
  the text, and `get` reads what an app copied.

## [0.39.1] - 2026-12-09

### Changed

- **The skills read as goals and reasons, not rule lists.** All 25 skills
  now open with their goal and when they apply, give the reason behind each
  key rule (lost or doubled input, a wrong device, a leaked token, a mocked
  screenshot taken as real) and say what done looks like. Numbered steps stay
  only where order matters. Every verb, flag, command, path, error code,
  number and table is kept. The `SKILL.md` pages shrink from 245 kB to
  204 kB: long tables and detail that only some runs need moved to
  `references/` files in `android-emulator-browser`, `mobile-screen` and
  `mobile-network`, and the iOS UI recovery block now lives once, in
  `mobile-screen`, with `mobile-session` and `ios-debugger-agent` pointing to
  it.
- **`ticket-pretest` sizes its budget from the plan.** The start example no
  longer passes a budget below the defaults (it was 200 actions and 45
  minutes). The page says to size `--max-minutes` and `--max-actions` from
  the planned checks before `pretest start`, never below the defaults, since
  the minute budget counts the model's own turns and binds first, and it
  says how to continue after `budget_exhausted` (`pretest review ...
  more-checks` with a larger budget, or a new pre-test). The code defaults
  are unchanged.

## [0.39.0] - 2026-11-27

### Added

- **Wait inside the call.** `ui wait` takes a selector (the flags of `ui
  find`) and waits until a matching node is on screen, or with `--gone` until
  none is; `network requests wait` waits until the session's proxy records a
  request matching the filters of `network requests list` (after the call
  began, or after `--since-id`), which works for any app whose traffic the
  proxy sees. The action verbs (`ui tap|swipe|pinch|type|fill|key`) take
  `--until CONDITION` (repeatable, all must hold; `--until-timeout-ms`, 10 s
  by default): `text=V`, `desc=V`, `id=V`, the same after `gone:`, or
  `request=GLOB`, whose cursor is taken before the input so a fast response
  is not missed. A wait only reads. Unmet waits exit 1 with the report on
  stdout: `ui wait` and `network requests wait` with `met: false` and the
  warning `wait_not_met`; an action keeps `ok: true` (its input was sent
  once) and adds `until_not_met`. A bad condition, or a request condition
  without a running proxy, is refused before any input.
- **`autonom mcp serve`: a persistent MCP server for the agent loop.** One
  process over stdio serves `devices`, `session_start`, `session_stop`,
  `screen`, `tap`, `type_text`, `fill`, `swipe`, `key`, `wait`, `steps`,
  `screenshot` and `autonom` (any other verb by its arguments). Every tool
  call is an Autonom command run inside that process, so nothing starts up
  per call, and the same checks, session, control lease and journal apply.
  The action tools take `until`, `shot` and `whole_screen` and answer in the
  short text of an agent-profile session whatever the session's profile.
  The plugin declares the server (`plugins/autonom/.mcp.json`); the host
  needs `autonom` on its `PATH`. Verbs that serve until stopped are refused
  through it, and follow streams need `--max-seconds`.
- **`--shot LABEL` on the action verbs.** The screenshot `autonom screenshot
  --label LABEL` takes, in the action's own call, after its `--until` wait
  and observe; the reply names it (`shot.path`). A failed capture is the
  warning `shot_failed` and never fails the action.
- **Push notifications: compose once, send on iOS and Android.**
  `simulator push compose` (read-only, no device) turns plain fields
  (`title`, `body`, `data`, `badge`, `sound`, `image`, `silent`, ...) into one
  push message (`autonom.push/v1`, new schema `schemas/push-v1.schema.json`)
  and shows the APNs payload and the Android FCM extras it becomes;
  `write=<path>` saves it and `file=<path>` loads it again. `simulator push
  send` takes the same fields or file on both platforms (a raw APNs `payload`
  on iOS works as before). On an Android emulator, `delivery=app` delivers
  the message into the app's own FCM receiver the way Google Play services
  does (needs root: a `google_apis` image; `adb root` is never run) and reads
  the shade back; `delivery=shade` posts a plain notification that belongs to
  the shell. New error code `push_not_delivered` (`reason`: `no_root`,
  `no_receiver`, `not_received`, `rejected`, and `no_visible_content` when
  the iOS Simulator refuses a push that shows nothing, which iOS 27.2 does for
  a silent push: test silent pushes on Android), warnings `push_payload_large`
  (the APNs payload or the Android extras above 4096 bytes),
  `push_notifications_denied`, `push_shade_only` and `push_silent_unconfirmed`
  (simctl took a silent push; whether the app's background handler ran is not
  known); `simulator.push` is now available on Android emulators. A message is
  checked before anything is sent: no NUL or lone surrogate in any string,
  finite numbers, at most 32 levels of nesting, at most 64 KB rendered, and in
  a file or `--json` a JSON integer `badge` and boolean `silent`/`fcm`. A
  notification in the shade that does not print as UTF-8 never fails a push
  already sent. The Canvas tools process sends a push
  `message` on Android and previews one with the read op `push.compose`,
  which the page's push form uses (below). Not covered: real FCM/APNs sends
  through Google's or Apple's servers, physical devices, Play Store images for
  `delivery=app`.

- **Mobile Canvas: set up a push and press Send, on iOS and Android.** The
  Simulate tab's Push notification row is on both platforms, with Send where
  it was and a block whose summary line shows what Send will send: App,
  Title, Body, Subtitle (iOS), Badge, Sound, Silent, Data key/value rows (the
  key your app reads a link from goes there), Delivery "To the app" or
  "Notification shade only" and "Reach a stopped app" (Android), Edit as JSON
  (a raw APNs object on iOS is sent as it is), Preview (the read-only
  `push.compose`, never leased) and Reset, with a second Send in the form's
  footer that shows its result right under it. The page checks the message before
  any call (empty, duplicate and reserved data keys, the badge, the app id,
  4 KB); the status line says where the push went and every warning in plain
  words (when notifications are not allowed for the app it says that is why
  nothing is shown), and a push the emulator did not deliver says what to do (an image
  without Play Store or shade delivery for `no_root`, open the app or "Reach a
  stopped app" for `not_received`). The message, the delivery choice and the
  open block are remembered per platform in this browser, never the app id.

- **`simulator slim`: switch iOS Simulator background services off.** A
  simulator loads several hundred launchd services, and an app under test uses
  few of them; with others off it needs much less memory. Presets `stock`,
  `optimized` (default) and `minimal`, plus `need` (features),
  `enable`/`disable` (categories), `keep` (labels) or a profile file. Photo
  import, universal links and push stay on. `apply` and `restore` write the
  shut-down simulator's launchd override store (`reboot=true` cycles it) and
  read the state back after the boot; `enable` and `disable` change a booted
  simulator live; `show`, `verify` and `presets` only read. Needs iOS 18.5 or
  newer. New error codes `slim_unsupported_runtime`, `slim_not_persisted` and
  `slim_profile_invalid`; new capability `simulator.slim`. `restore` puts back
  exactly what slimming changed: a value someone else changed since is left
  alone and listed under `skipped_changed`. A boot that fails after the store
  was written says so (`store_written`, the state file and both ways out), and
  a profile the runtime did not keep is marked `status: "not_persisted"`.
  `suggest` also reads the `*.debug.dylib` of Debug builds and every slice of
  a fat binary.
- **A slim profile for one app, slim at boot, whole-simulator memory.**
  `simulator slim suggest --value app=<.app path | bundle id>` reads the
  app's Info.plist, entitlements and frameworks and answers with the features
  it needs, the evidence for each, a ready profile (`write=<path>` saves it)
  and the apply command. `devices boot --slim <preset|profile.json>` and
  `session start --slim <...>` write the profile, boot and read it back.
  `metrics simulator` sums the host memory of every process of one booted
  simulator. A failed `media add` on a simulator whose photo service is off is
  the new code `simulator_service_disabled`; `open <http url>` and `simulator
  push send` warn (`slim_universal_links_off`, `slim_push_off`); `doctor`
  lists the booted simulators' slim state. New schema
  `schemas/slim-profile-v1.schema.json`. The skills `mobile-session` and
  `ios-project-setup` explain when to slim and how to build a profile.

### Changed

- **The start skill is the work loop, in 5 KB.** `autonom` is now one short
  page: the loop, eight rules (never `sleep`; read the reply; a line that
  starts with `!` needs you; select by meaning; a screenshot is evidence;
  known steps in one `ui do`; one explicit target; consent and honesty), the
  Android fast path and a table of five recipes of 2 to 3 KB each
  (`recipes/session.md`, `act-and-wait.md`, `mocks.md`, `evidence.md`,
  `fast-path.md`). The map it used to be is `references/system-map.md`.
  `mobile-screen` gains a "Waiting: never `sleep`" section and the text
  reply; `mobile-network` and `mobile-session` say how to wait for a request
  and for the first screen. `tests/test_skill_loop.py` parses every command
  these pages show with the real parser.
- **Flutter: hot reload, hot restart or rebuild.** `flutter-debugger-agent`
  says how to keep one debug `flutter run` alive and reach it (`--pid-file`
  with `SIGUSR1`/`SIGUSR2`, the `--machine` `app.restart` command, `flutter
  attach`), which change needs which, and to check the result with a wait
  inside the call.
- **An agent-profile session answers actions and waits in a few lines of
  text.** `ui tap|swipe|pinch|type|fill|key`, `ui do`, `ui wait` and `network
  requests wait` print the status, what changed on the screen (`changes: +A
  -R ~C` and the changed outline lines), the screenshot path and one line per
  warning instead of the JSON line. `--json` prints the JSON line with every
  key and `--screen` adds the whole outline to the text; a wrapper that
  parsed these replies in an agent-profile session passes `--json`. Other
  verbs, default sessions, error envelopes, exit codes and the journal are
  unchanged.
- **A reply says first when the fast path was not used.** The text reply
  starts with `! not on the fast path: <reason>. <hint>`, and a JSON reply
  carries `fallback_reason` and `fallback_hint` right after `ok` instead of
  at its end. An Android command that fails after the fallback now carries
  them in its error envelope too: with another tool holding UiAutomation the
  uiautomator read fails as well, and the envelope used to name only that
  (`UIAutomator returned an incomplete hierarchy`).
- **`ui wait --timeout 40` is refused** (`usage_error`, naming `--timeout-ms`
  and its unit). It was read as `--timeout-ms 40`: 40 milliseconds.

## [0.38.1] - 2026-11-10

### Changed

- **Skills keep the session's model.** Every skill's frontmatter now says
  `model: inherit`. A host applies a skill's model for one turn only, and only
  when the user types the skill: a skill the agent loaded mid-task never
  changed the model, and a typed one moved a single turn to another model,
  which makes the host read the whole conversation again and can drop earlier
  reasoning. Start the session on the model the job needs; `docs/USAGE.md` has
  the table ("Choose the model and effort for a job").
- **An effort only where a job needs `high`.** The debugger, memory-leak,
  performance, ticket pre-test, Flutter platform, release-validation and
  testing skills keep `effort: high`. `autonom-setup` (was `low`) and
  `android-app-actions` (was `medium`) no longer name one: a skill loaded
  mid-task sets the effort for the rest of the turn, so a lower setting could
  quietly weaken a debugging turn that loaded it.
- **Bounded reads in the skills.** The debugger and Flutter platform skills read
  logs in slices (`logs tail --max-lines`, `logcat -t`) instead of an open stream, the map
  and session skills read the journal with `--max`, the screen and network
  skills name `ui tree --max-nodes/--max-depth` and `network requests list
  --max/--since-id`, and the start-here skill gains "Keep the conversation
  small": bound every read, keep big artifacts on disk, hand bulk reading to a
  small helper model, pick the model once.

## [0.38.0] - 2026-11-06

### Added

- **`autonom host info`** prints this machine's host identity as JSON:
  `host_id` (`h_` + 26 base32 characters, minted once per state base into
  `<state base>/host.json`, 0600, and never overwritten), `name`,
  `autonom_version`, `platform` and `capabilities`. READONLY. A damaged file
  is refused with `host_identity_invalid` (exit 2) and left as it is.
- **Canvas screenshots of the iOS Simulator come through the companion.** The
  Capture button asks the running iOS device daemon's companion for the
  picture, so no `simctl` process starts; the reply says `source: companion`, or
  `source: simctl` with `fallback_reason` when the daemon could not serve it.
- **Opt-in macOS hardware video for the Android Canvas.** With an emulator
  listed in `~/.config/autonom/host-video.json` (AVD, serial, gRPC port),
  `autonom devices boot` starts that AVD with `-grpc <port> -grpc-use-token`
  (an emulator-control endpoint on loopback, token-protected), and Canvas
  captures its frames over that endpoint and encodes them with VideoToolbox
  on the Mac instead of on the device. A failed preparation or a capture
  that stops falls back to the Android encoder for that session. Frame size
  and rotation changes recreate the encoder. Optional `"manageCutout": true`
  hides the emulator's own cutout drawing (root, one resource overlay) from
  the first capture until the device detaches, Canvas stops or host capture
  is turned off for the session. On macOS a malformed config file makes
  `devices boot` refuse until it is fixed or removed; without the file
  nothing changes. Measured about 53 fps while scrolling, not yet 60; a
  focus-profile switch can briefly restart control and refuse the first
  tap. See `docs/canvas-host-video.md`.
- **`ui pinch` on Android and iOS.** `autonom ui pinch --at X,Y --scale S
  [--duration SECONDS]` sends a real two-finger pinch: through a short-lived
  scrcpy control session on Android (scrcpy 4.1 and Node.js) and idb's
  HIDPinch on the iOS Simulator (an idb_companion with HIDPinch and Node.js).
  Scale above 1 zooms in, below 1 out; the finger span stays on screen;
  `--observe` works as for other inputs. On Android a pinch that fails or is
  interrupted after its fingers went down lifts them before the transport
  stops; either platform replies `ui_action_uncertain` without retrying.
  An iOS session on the XCUITest or AXe route refuses pinch with
  `unsupported_capability` before any device call. `ui rotate` and
  `ui shake` are still refused; the iOS AXe and XCUITest routes have no pinch.
- **Autonom's own Android helper, built on first use.**
  `native/android/helper` is a small Java program (protocol 1, framework APIs
  only) that runs on the device as the shell user, holds one UiAutomation
  connection and answers JSON lines on the abstract socket `autonom-helper`:
  uiautomator-compatible reads of the same window with a windows list,
  touches and keys, Unicode typing and set-text, and scaled JPEG
  screenshots; it exits after 120 s without a request. Only its source is in
  the repository and the release. The first Android call that needs it
  builds the dex on the host with the local JDK (`javac --release 8`) and the
  newest SDK build-tools `d8` and platform `android.jar`, and caches it under
  `<state>/android-helper/builds/<id>/` (the id hashes the sources and the
  tool versions; one build at a time under a lock, published by rename; a
  failed build is remembered and not tried again until the sources or tools
  change). `docs/INSTALL.md` names what to install (a JDK 11 or newer, SDK
  build-tools and a platform) and what happens without it: Android calls go
  through uiautomator and adb as before and say why. `docs/ARCHITECTURE.md`
  describes the build cache, the device files, the socket, the idle stop and
  the teardown.
- **Live check of the whole Android path.**
  `tests/live/android_helper_live.py --serial emulator-<port> --avd NAME
  [--boot] --evidence-dir DIR` drives one named emulator through the CLI in
  a fresh `AUTONOM_HOME` and an agent-profile session: the first build, parity
  with uiautomator, a never-idle page, a settled navigation tap without size
  lookups, Unicode typing and `ui fill`, keyboard and dialog signals, an
  agent screenshot whose `coordinates` tap the right row, a restart after a
  kill, the replacement of a wrong-build helper, the idle stop, the fallback
  without a JDK, and a `session stop` that removes only Autonom's forward. It
  refuses a serial whose AVD name differs (also when another emulator takes
  it during the boot), boots it cold only with `--boot` (and then stops it),
  waits for a host load below 60 and for a quiet device (exit 3 when it never
  quiets), contacts no other device (its cleanup sends commands only to the
  AVD it confirmed on the serial), and writes one
  JSON report, `android-helper-live.json`, with one check per step and
  timings. `tests/live/android_helper_smoke.py` checks the helper's protocol
  directly. Neither runs in `run_checks.sh`.
- **The on-device Android helper has a host client.**
  `scripts/autonom_lib/android_helper.py` starts Autonom's own helper on
  first use (the dex built from `native/android/helper` is pushed as
  `/data/local/tmp/autonom-helper-<build>.dex`, older builds there are
  removed by exact name, and it runs detached as `autonom-helper`), reaches it
  through `adb forward tcp:0 localabstract:autonom-helper`, and opens every
  connection with `hello`: a helper of another build or protocol is quit and
  replaced before anything is sent, a dead one is restarted once. Every
  request has a unique id and a host timeout (12 s for typing, 8 s for other
  inputs and reads); an input written to the helper and not answered is
  `ui_action_uncertain` and is never sent again, a read is retried once on a
  restarted helper (the restart ends only the helper that failed the read,
  never one another caller started meanwhile), and a start that fails after
  its launch ends only what its launch added. A helper no record names
  (another state directory's, or one a record lost) that holds the socket
  is replaced like a recorded one when it answers hello at once with
  another build or protocol (quit, its verified pid killed only if it
  stays, the expected build started; once per start); while it is in a
  call (its hello stays queued for the whole 5 s start budget) it is left
  running and the call fails with `helper_busy` (`helper_foreign_pids`). A
  recorded forward port is used only while `adb forward --list` shows it
  for the device's serial (read once per CLI process per device, again
  after 30 s in a long-lived process such as the Canvas bridge); else a
  fresh forward is made and the other one left alone, so after an adb
  server restart no call reaches another device's helper. A process talks to a device's helper
  only while it holds that device's use lock (an exclusive `flock` on
  `<state>/android-helper/devices/<serial>.use.lock`, with the holder's pid
  in `<serial>.use.owner`; the system lets it go when the holder dies):
  from the connect through the hello, the request and its reply, and around
  a stop. A caller waits up to 20 s for it, then gets `helper_busy` with the
  holder's pid; holding it, a helper that does not answer hello within 2 s
  is stuck, so it is stopped (its verified pid, its own forward) and started
  once, and a read it leaves unanswered twice falls back (`auto`) or fails
  (`--ui-backend helper`). The lock is per state directory while the
  helper's socket is the device's: when `adb forward --list` shows another
  host port forwarded to the helper (another Autonom state directory), a
  silent hello may be that directory's call, so it is waited for up to 20 s
  instead, then `helper_busy` (`helper_shared_forward`) with nothing sent or
  stopped; a stop gives it the same wait before it ends the helper. The
  device record and the host
  toolchain are checked before any adb call, so a host without a JDK or SDK
  sends the device nothing; a device where the helper cannot run is
  remembered for its boot (`uiautomation_busy` for 60 s). New error code
  `android_helper_unavailable` (with `reason` and a hint).
  `autonom ui helper status` reports whether a helper runs (`running`,
  `build`, `pid`, `port`, `idle_ms`); `autonom ui helper stop`, and a new
  `session stop` teardown step `android_helper`, stop it: quit, a kill of its
  pid only while `/proc/<pid>/cmdline` names `autonom-helper`, and
  `forward --remove tcp:<its port>` only (never `--remove-all`). A session
  with no helper record sends nothing for it. `doctor` adds the capability
  `android_helper` (the tools found, whether their build is cached).
  `AUTONOM_ANDROID_UI_BACKEND` (`auto`, `helper`, `uiautomator`) names the
  preferred Android backend; the test harness defaults it to `uiautomator`.
- **Android reads and inputs go through the on-device helper.** In the
  default `auto` mode `ui tree`, `ui find` and every selector read come from
  the helper's `read` (the same uiautomator XML and node schema, read after
  500 ms without accessibility events, at most 2000 ms), so a screen that
  never goes idle is read and marked `settled: false` instead of failing
  with `ui_not_idle`; every read the helper served says so: `ui tree` and
  `ui find` add `settled` and `settle_ms`, as do an observed action's and
  `ui do`'s final `screen` and a Flow step event whose read the helper
  served (a read uiautomator served, under the opt-out or after an `auto`
  fall-back, adds neither). Tap, long
  press, swipe and key are injected by the helper with the same argument
  checks and coordinate guard (typing too: below). An observed action
  through the helper takes one round trip: the
  input comes back with its settled screen (first accessibility event at
  most 300 ms, then 500 ms quiet, at most 2000 ms for the default budget),
  and `ui wait --settled` lets the helper wait for quiet (`method:
  helper`); `screen_not_settled` is warned only when `settled` is false.
  Replies add `ui_backend`, `input_backend` and, when `auto` fell back to
  uiautomator and adb (no JDK or SDK, a failed build, a device where the
  helper cannot run, a read it failed), `fallback_reason` and
  `fallback_hint`; Flow step events carry them too. An input the helper
  did not acknowledge is `ui_action_uncertain` and is never sent again (a
  Flow step fails as infrastructure). `--ui-backend` takes `auto`, `helper`
  or `uiautomator` on Android; every verb that resolves a target (`ui`
  verbs, `ui do`, `flow run`, `report serve` and the rest) refuses a value
  of the other platform with `invalid_value` before any call to the device
  itself (finding the target may list the attached devices first); only
  `session start` on Android still stores an iOS value, as before. The
  explicit `uiautomator` choice (flag, variable, a session started with it,
  the test harness default) contacts no helper and keeps the earlier replies,
  without the provenance keys; they appear whenever the helper or `auto` is
  in play, an `auto` fall-back with its `fallback_reason` included. An
  observed input whose read after it failed is read again only within
  what is left of the observe budget. Before any `uiautomator dump` a live
  helper is stopped; the stop and the dump hold the device's use lock
  (above) together, so a stop never cuts another Autonom process's request
  and no helper starts during the dump. A call that finds another
  Autonom process using the helper past the wait fails with
  `backend_failed` (`helper_busy`; `android_helper_unavailable` under
  `--ui-backend helper`) and sends, stops and dumps nothing; `auto` does not
  fall back on it. An interrupt while the helper settles after an observed
  input it was sent is observe's interrupt (`ok: true` with `observe_error`
  `interrupted`, journaled ok, exit 130), as under uiautomator; and
  `screen_not_settled` says "still changing" only when an event came in the
  last quiet window, not when the helper had no time to wait. A key the helper cannot take (a name Autonom cannot
  number, `0`, a number above 283) and a gesture above 60000 ms go through
  adb in `auto` mode with a `fallback_reason`; settle and read waits are
  kept within the helper's 60000 ms per request (a longer `ui wait
  --settled` budget is spent over several reads). A Flow step event names
  only what served that step. Size lookups outside the coordinate guard
  (Mobile Canvas's status poll, a Canvas recording on an emulator, the Flow
  engine's cached size) stay on `wm size` and the rotation sources: they
  never start, ask or wait for the helper. Mobile Canvas bridge actions
  (taps, swipes, keys and text) follow the same backend choice as the CLI,
  so in `auto` they use the helper, which stops 2 minutes after the last of
  them; scrcpy video and streamed input are unchanged.
- **Unicode typing and `ui fill` on Android.** Through the on-device helper
  `ui type` puts any text at the cursor (accents, Cyrillic, CJK, emoji): key
  events where the keyboard map has them, set-text insertion keeping the
  text around the selection for the rest. The reply adds `method`,
  `text_after` (null for a password field, `<N chars>` with `--sensitive`)
  and `complete`; a part that does not show up stops the typing, nothing is
  sent again, and the reply says `complete: false` with the warning
  `text_incomplete`. Nothing focused is `no_focused_field`, and text that
  needs set-text in a password field, whose text cannot be read, is the new
  code `text_not_typable` instead of overwriting it; any other field that
  shows no text counts as empty and is typed into (an empty field reports
  no text the same way; a custom field that hides its text from
  accessibility could have it replaced). The new
  verb `autonom ui fill TEXT` replaces a field's whole text: the field named
  by the selector flags of `ui tap`, or the focused one; `--sensitive` and
  the observe flags as for `ui type`. A node that is not editable is
  refused before any input. Through the helper it taps the field, finds it
  again on the screen after the tap (the keyboard may move it), sets the
  text only while that field has input focus (else the new code
  `fill_target_mismatch`) and reads it back (`text_after`, `complete`,
  `text_matches` except for a password field). The uiautomator/adb way taps
  the field, deletes its text with `KEYCODE_MOVE_END` and one `KEYCODE_DEL`
  per character the tree shows, and types with `adb shell input text`. iOS
  answers `unsupported_on_platform` (use `ui type`). A fill is journaled and
  masked like `ui type`, is a mutating verb under the control lease, and a
  recorded fill compiles to `tapOn`, `eraseText` and `inputText`.
- **Android reads say when a keyboard or a dialog shows.** `ui tree`, an
  observed action's `screen` and `ui do`'s final `screen` add
  `signals: {keyboard, dialog}`. `keyboard` comes from the helper's windows
  (`visible`, `package`, `bounds`) and is null, unknown, for a read
  uiautomator served in an `auto` fall-back. `dialog` names a runtime
  permission dialog (`permission`), a framework alert (`alert`) or a dialog
  in its own window (`window`): another application window over the app,
  or a modal dialog such as a Compose one, seen from the active window
  leaving the screen partly uncovered (Android leaves the app's window
  beneath a modal dialog out of the windows list), with its `package`,
  `title` and `buttons`; null when none. Reporting
  only: nothing is clicked. The explicit `uiautomator` choice keeps the
  earlier reply without `signals`.
- **Small screenshots for agents.** `autonom screenshot --agent
  [--max-edge N]`, and a plain `screenshot` in an agent-profile session on
  Android, ask the on-device helper for a JPEG (quality 80) whose long edge
  is at most N pixels (default 1000, never upscaled), saved as `.jpg`. The
  reply adds `format`, `screen`, `scale` and a `coordinates` note that turns
  image pixels into `ui tap --x/--y` values (a 1080x2400 screen gives a
  450x1000 image and `scale` 2.4). Without the helper it is the full-size PNG with
  `scale` 1 and `fallback_reason`; an `--out x.jpg` (or `.jpeg`) is then
  written as `x.png`, the reply's `path`/`copies` name that file, and a
  warning `out_renamed` gives `requested` and `written`. `--no-agent` keeps
  the PNG in an agent session, and so does a plain `screenshot --out
  NAME.png` there; an agent screenshot whose `--out` does not end in
  `.jpg`/`.jpeg` is `invalid_value` before any capture. No image is written
  under another format's suffix.
  Other screenshots, iOS and Flow `takeScreenshot` are unchanged.
  `shots show` reads a JPEG's size, and shot numbers count `.jpg` files
  too.
- **Mocks match on request contents and can edit the real response.**
  `network mock add|update` take request conditions that must all hold,
  together with URL, method and host: `--query NAME[=GLOB]` (decoded values,
  case-sensitive glob), `--request-header 'NAME[: GLOB]'`, `--body-contains
  TEXT` and `--body-json PATH=VALUE` (a dotted path such as `items.0.qty`;
  VALUE is JSON when it parses, else text). Request bodies are read only for
  a body condition, decoded by their encoding, and never match above 1 MiB.
  `--rewrite` lets the request reach the real server and edits its answer:
  `--status` (else the real status is kept), `--header` (set),
  `--remove-header`, `--json-set PATH=VALUE`, `--json-remove PATH`,
  `--replace OLD NEW`, or a whole `--json` / `--body-file`; `--delay` holds
  the edited response, and `--hang` with `--rewrite` is refused. Body edits
  are all or nothing: one that cannot apply leaves the body byte-identical,
  keeps the status and header edits, and records `rewrite.error`
  (`path_not_found: PATH`, `not_json`, `not_text`, `body_too_large` above
  8 MiB, `undecodable_encoding`, `body_unreadable`); a rule removed or
  disabled meanwhile (`rule_gone`) or malformed by hand (`invalid_rule`)
  changes nothing. Each flag repeats up to 20 times with values up to 2048
  characters; a malformed one is `invalid_value` and nothing is stored.
  `update` replaces a list that is given and adds `--clear-conditions` and
  `--clear-edits`. Flow records add `mock_kind` (`respond`, `rewrite`) and,
  for an edited flow, `upstream_status` and `rewrite: {applied, error}`; HAR
  adds `_autonom.mock_kind`. `mock list|show` add `mode`, `conditions`,
  `condition_summary`, `edits` and `edit_summary`, and print secret
  condition, JSON-set and header values as `<redacted>`. The session journal
  masks the values of the new flags and keeps only their names and counts
  (`query=2`); pre-test steps list `mode` and a `conditions` count. The
  Canvas Mocks form gains Fake response and Edit real response modes,
  condition and edit rows, timing and messages beside each invalid field.
  The new flags must be spelled in full. Older releases ignore the new
  fields: there a rule with conditions matches more requests, and a rewrite
  rule is treated as a respond rule.

### Changed

- **The iOS Canvas streams on change, sized to the tile, and stops when
  nobody watches.** Without a Display choice the iOS stream sends a frame
  only when the screen changes, plus a key frame for every page that joins
  (a still screen costs almost nothing; a fixed rate from the Display menu
  is honored). Pages report their tile size and visibility: the stream is
  scaled to the largest visible tile, stops within about 2 s when no tile is
  visible and comes back with a key frame within 1 s. Boot state and
  orientation come as events from the iOS device daemon, so the Canvas and
  the workspace no longer run `simctl` or orientation reads on a timer for a
  device that gets them; with an older daemon the session reads its own
  companion only while a tile shows the device.
- **The iOS device daemon finds idb's companion in the process table.** It no
  longer reads idb's state file (`/tmp/idb/state`) or `AUTONOM_IDB_STATE_FILE`
  (the CLI still does): it uses the live `idb_companion` started with
  `--udid <UDID> --grpc-domain-sock <dir>/<UDID>_companion.sock`, as
  `idb connect` starts one (one whose socket file exists, then the highest
  pid, when there are several; only the user's own processes are read),
  else runs `idb connect` as before. A companion that serves only TCP (`--grpc-port`)
  is not used; when `idb connect` leaves none on a domain socket, the start
  fails with `companion_start_failed` and a message that says so (or that
  the `ps` scan itself failed). When the
  `ps` before `idb connect` fails, the companion found after it is used but
  not owned (idb connect may have reused another session's), so the daemon
  never stops it.
- **Every `session list` entry carries `profile`.** It reads `default` for a
  session started without `--profile` and for one an older version started;
  before, only a non-default session had the key.
- **Android key names are checked.** Every Android key — `ui key`, a Flow
  `pressKey` (in `flow run` and `ui do`) and a Mobile Canvas bridge key — is
  a `KEYCODE_[A-Z0-9_]+` name, a bare upper-case name (`[A-Z][A-Z0-9_]*`,
  such as `BACK` or `HOME`, sent as `KEYCODE_BACK`, `KEYCODE_HOME`) or a
  decimal key number of 1 to 4 digits (up to 9999, above every Android key
  code); anything else (shell text, spaces, lower case, punctuation, an
  empty word, a longer number) is `invalid_value` before any call to the
  device itself (without `--serial`, finding the target may list the
  attached devices first).
  Before, the word reached the device shell unquoted. iOS keys are
  unchanged.
- **Android typing the adb way refuses what it cannot type.** Under
  `--ui-backend uiautomator` (the test harness default) or after an `auto`
  fall-back, `ui type`, `ui fill`, a Flow `inputText`/`pasteText` and Mobile
  Canvas text take printable ASCII only: other text is `text_not_typable`
  with a hint (the helper types it) before any input, instead of being
  dropped or mangled by `adb shell input text`.
- **No per-tap size lookups on Android.** The coordinate guard takes the
  screen size from the read the command made (the helper read's display, or
  the root node of the `uiautomator dump`, which uiautomator clips to the
  display as it is now), else from the geometry the latest read recorded
  (in the command, or the session's new `android_geometry`, written by a
  helper read and by `ui tree`), else from one lookup (the helper's
  display, else `wm size` and the rotation sources). A point refused on a
  size it did not look up is decided again on one fresh lookup, so a
  rotation since the read, or a dialog whose root covers less than the
  display, never refuses a valid point; a size an earlier command left in
  the session accepts a point without a lookup only when the point also
  fits that size turned, so a rotation since never sends a point off the
  screen. On both backends a selector tap
  makes no `wm size`, `dumpsys` or `settings get` call (its own read gives
  the size). A tap after `ui tree` in the same session makes none for a
  point inside both the recorded size and that size turned (inside
  1080x1080 for a recorded 1080x2400); any other point is decided on one
  fresh lookup, which is one `display` request through the helper and `wm
  size` and the rotation sources on the uiautomator path. A coordinate tap
  with no read and nothing recorded still looks up once.
- **The skills teach the on-device Android helper.** `mobile-screen` has
  sections on the helper (what serves a reply, the fallback with
  `fallback_reason` and its hint, the `--ui-backend uiautomator` opt-out and
  `--ui-backend helper`, `ui helper status|stop` to free the device for
  uiautomator2, Appium or a raw dump, `ui_action_uncertain` and
  `helper_busy`), on typing and `ui fill` (`text_after`, `complete`,
  `text_matches`, `text_not_typable`, `fill_target_mismatch`), on the
  keyboard and dialog `signals` (reporting only: deciding which button to tap
  is the agent's job) and on `screenshot --agent` with its coordinate note.
  Its `screen_not_settled` guidance now fits the helper path: the helper
  waits for the input's first event and then for 500 ms of quiet, at most
  2 s, so the warning means the screen really kept changing, and a screen
  that never goes quiet stays `settled: false` however long one waits; the
  note that the warning is common, where one read takes about 2 s, is kept
  for the uiautomator fallback. The `autonom` start-here skill names the
  helper, `ui fill`, `ui helper stop` and agent screenshots in its map and
  verb catalog.

### Fixed

- **A literal `%s` typed on Android arrives as `%s`.** `adb shell input
  text` reads `%s` as a space; the text is now sent in two calls cut
  between the `%` and the `s`.
- **Only a real idb companion counts as one.** A process is taken for a
  simulator's `idb_companion` only when its program is `idb_companion` (or a
  script of that name an interpreter runs) and `--udid` is followed by
  exactly that UDID. Before, any process whose command line contained both
  strings counted: it made the companion an idb call started look as if it
  had been running already, so that companion was never registered and
  `session stop` left it running, and a registry row whose pid such a
  process had taken over could be signalled. Such a process is now never
  registered, reported or stopped.

## [0.37.0] - 2026-11-05

### Added
- **Agent profile.** `autonom session start --profile agent` stores the
  profile in the session record (`session show` reports it; `session list`
  adds `profile` to the entry of a non-default session). In that session
  `ui tree` prints the compact outline unless `--format json` is given, and
  the action verbs return the new screen (below) unless `--no-observe` is
  given. `--profile default`, no `--profile`, and sessions started by older
  versions behave as before; the profile applies only to its own target.
- **The screen after an action.** `ui tap` (long press included), `ui type`,
  `ui swipe` and `ui key` take `--observe` / `--no-observe` and
  `--observe-timeout-ms` (default 3000). With observe on, the screen is
  given time to settle after the input (idb `ui quiet` then one read on the
  iOS idb route, polling elsewhere, as `ui wait --settled`), and the reply
  adds `screen` (`outline`, `count`, `truncated`, `saved`), `changes`
  (`added`, `removed`, `changed` and up to 20 outline lines marked `+`, `-`
  or `~`), `changes_baseline` and `foreground` (`app` and, when known,
  `screen`: the Android package and resumed activity, the iOS app label
  and first heading). The baseline of `changes` is never an extra read:
  the command's own full read before the input (`pre_read`: a selector
  tap's read, `ui type`'s focus read, or on the iOS idb route the
  `describe-all` the coordinate guard looked the screen size up with);
  else the session's latest saved tree of the target (`saved_tree`), but
  only when it was read the way observe reads (no `--all`,
  `--interactable` or `--max-depth`, `--max-nodes` 200, not cut); else
  none: `changes` is null, `changes_baseline: none`, and the additive
  `changes_baseline_reason` says why (for example `saved tree read with
  --interactable`, or a tree saved by an older version or another command,
  which does not record how it was read). Trees read differently are
  never compared, so an unchanged screen no longer shows nodes as gone or
  new. The read is saved to the session's tree history like `ui tree`;
  every tree `ui tree` or observe saves now records how it was read
  (additive `read_shape`: `source`, `filter`, `max_depth`, `max_nodes`,
  `truncated`; the `ui tree` reply itself is unchanged).
  Observe only reads, so the input is still sent once, and its failure
  never fails the action: the reply keeps `ok: true` and adds
  `observe_error` (`code`, `message`). An interrupt (Ctrl-C) while
  observing stops it: the input was already sent, so the reply still says
  `ok: true`, with `observe_error` `interrupted` (run `autonom ui tree`, do
  not send the input again) and whatever was already read (`screen`,
  `changes`, `screen.saved`), and the action is journaled ok; the command
  then exits 130 as any interrupt does, so `&&` chains and `set -e` scripts
  stop. After `ui type --sensitive` the value is kept out of
  everything observe reports or saves, also when the field reformats,
  splits or cuts it: the text and description of every editable or
  focused node, and of any node that may show the value or a part of it
  (the whole value however spaced, a run of 4 or more of its letters and
  digits, any one-character text), read `<N chars>`.
- **`ui do`: several steps in one call.** `autonom ui do` reads Flow v1
  steps from stdin, as a JSON array of step objects
  (`[{"tapOn":{"text":"General"}},{"assertVisible":{"text":"About"}}]`) or
  as a YAML step list (the `- command` lines of a flow file, without its
  header), and runs them in the active session through the flow executor:
  exact selectors, polling assertions, single-fire mutations, and the
  session's app id for steps that act on the app. Selector fields may be
  written directly under the command as the short form of `selector:`. It
  stops at the first failing step and prints one reply with `ok`,
  `status`, `run_id`, the step results (`index`, `step`, `command`,
  `status`, `duration_ms`, `error_code`), `failure` (`step`, `index`,
  `command`, `code`, `message`, `failure_class`) and the final screen as an
  observed action returns it (`screen`, `changes`, `foreground`; settled
  within `--observe-timeout-ms`, default 3000). Sensitive values read
  `<N chars>` there, as after `ui type --sensitive`, each value matched on
  its own and N its own length. Two kinds of value are masked: the value an
  `inputText` or `setClipboard` step types or sets when the step says
  `sensitive: true` or that value names a sensitive variable, exactly as
  sent, with its `${NAME}` filled in as at that step (a `runFlow` `env:`
  value included; a value written out in a `sensitive: true` step is known
  before any step runs); and the value of every sensitive variable (stored
  by a `sensitive: true` `copyTextFrom` or `setClipboard`, or by a
  `setClipboard` whose value names one; `COPIED_TEXT`, which `pasteText`
  types, included), recorded after each step, so it stays masked after a
  later step sets the same variable again. A step that only uses a
  sensitive variable inside a longer string (an `openLink` URL, an
  `assertVisible` text, a selector) masks that variable's value, not the
  whole string. With several values, an editable or focused node that shows
  none of them reads its own length. It exits 0 when every step
  passed and 1 when one failed, as `flow run`; a backend failure inside a
  step is the error envelope (exit 2), as in `flow run`, and adds `step`,
  the input step it came from. A problem with the input (not
  JSON or a step list, an unknown command, a wrong argument, `runFlow
  file:`, an app step without a session app id, an Android-only step on
  iOS, an item line with nothing after its `- `) is `invalid_value` naming
  the step and the problem, before any step runs. It is a flow verb under
  the control lease. A `ui do` run has no flow file, so `replay` of it is
  refused (`replay_manifest_invalid`, whose hint says to send the steps
  again or save them as a flow file; no file of the steps is written, so a
  sensitive value never sits on disk), and `flow create --from-session`,
  `teach compile` and `pretest flow-draft` skip it with a
  `ui_do_not_compilable` warning instead of leaving it out silently.
- **Compact nodes say whether a field takes text and hides it.** Additive
  `editable` (Android: an EditText or one of its subclasses, or a node with a
  hint; iOS: text fields, secure fields, text views and search fields) and
  `password` (UI Automator's `password` on Android; secure fields on iOS), on
  both platforms.
- **Boot any device from the page.** The picker lists every AVD and available
  iOS Simulator of this machine with Boot, after the `--bootable` entries
  (which keep their `@PORT`); the list is read again every 30 s.
  `--bootable-only` keeps it to the `--bootable` entries. Simulators show their
  name and iOS version.
- **Canvas keyboard shortcuts.** The device page takes the Simulator.app
  chords, Cmd on macOS and Ctrl elsewhere: Cmd+Shift+H Home, Cmd+L Lock,
  Cmd+Up and Cmd+Down volume, Cmd+Left and Cmd+Right rotate, Cmd+S
  screenshot and Cmd+R start or stop recording (as the Actions drawer's
  buttons), and on Android Cmd+Backspace Back and Cmd+O Recent apps. A chord
  runs the same path as its button, stops the browser's own action (save
  page, reload) and never acts while focus is in a text field of the page;
  it never reaches the device as a META or CTRL key. On iOS rotate says
  "Rotate is not available on iOS yet" and sends nothing. Other chords keep
  their behavior: Android gets them with their meta state, iOS ignores
  them, Cmd/Ctrl+V pastes and the workspace's Ctrl+Alt hotkeys work. Button
  tooltips name their chord and Device settings lists the shortcuts (10 on
  Android, 6 on iOS).
- **Canvas Display menu.** Device settings has Frame rate (60, 30, 15 fps,
  and On change on iOS) and Size (Full, Half) for this device's stream,
  sent as `{"t":"stream","fps":...,"size":...}` on `/ws/control`; the server
  refuses other values with an error that names the allowed ones. iOS
  changes the companion stream in place; Android restarts scrcpy with the
  new max fps and max size and shows "Reconnecting…" until frames return (at
  most 10 s). The choice is kept per device in the browser
  (`autonom.canvas.display.<device id>`) and applied again after a reload;
  an unfocused workspace tile uses the lower of the choice and the
  background profile. `/status` adds `stream_settings`, the device summary
  `display_choice`. Without a choice `--fps`, `--max-size` and the defaults
  apply as before.
- **Canvas Setup checklist.** The Activity tab's Tool health list is now a
  Setup checklist grouped Android, iOS and Optional, each item OK, Problem
  or Missing, with the command that fixes it and a Copy button; the Canvas
  never runs the command. `/api/health` entries add `fix` (the command
  `autonom doctor` prints, or its hint) and `group`, and the answer adds
  `cached`. While the tab is visible and a needed item is not OK the list
  checks again every 5 s with `?refresh=1`, which the server grants once per
  5 s per Canvas, and stops when the items are OK or the tab is hidden. An
  empty workspace with a needed tool missing shows Set up, which opens the
  checklist.
- **Live check for the three.** `tests/live/canvas_shortcuts_live.mjs
  --platform android --create-avd` or `--platform ios --create-simulator`
  creates its own AVD or Simulator, checks the shortcuts, the Display menu
  and (Android) the checklist ticking by itself in a real browser, writes
  `canvas-shortcuts-<platform>.json` to `--evidence-dir` and deletes the
  device again; `--help` touches no device.
- **iOS device daemon.** On the iOS idb route one Node process per
  Simulator (`ios-device-daemon.mjs`, Node 22+, started on first use) keeps
  the Simulator's one `idb_companion` connection open and serves tree reads,
  `ui wait --settled`, taps, swipes, buttons and keys over a private Unix
  socket, so a call no longer starts an `idb` process. The parsers read the
  same `idb` output as before. `ui type`, crash, file pull, `screenshot`, a
  remote companion and the XCUITest route stay on the `idb` process. The
  daemon uses the companion idb's state file lists, else starts one with
  `idb connect` so `ui type` reuses it too, starts a lost one again, never
  boots, reboots or erases a Simulator, and stops after 5 minutes with no
  request and no Canvas attached, ending only a companion it started.
  Registry and log in `$AUTONOM_HOME/iosd/`. `AUTONOM_IOS_DAEMON=off` sends
  every call through the `idb` process as before.
- **The daemon never holds the Simulator's input.** `idb_companion` 1.6.4
  serves one `hid` call at a time, so the daemon keeps no `hid` call open: it
  primes input with one key-up at start, and each call ends 250 ms after its
  last event (10 s while a press is held). `idb ui text`, idb's buttons and
  the Canvas are not blocked by it, and the Canvas ends its own calls the
  same way. An input's reply waits for the companion's status on its call,
  behind another client's call if need be, within one limit counted from the
  input's arrival: 15 s plus the input's own duration
  (`AUTONOM_IOSD_HID_WAIT_MS` overrides it), so the reply always comes before
  the CLI stops waiting (20 s for a plain input; an observed one replies
  within the observe timeout plus 20 s, the CLI waits it plus 25 s). At
  the limit the call is cancelled, so nothing is performed later; an input
  that could not start by then is refused unsent and goes through the `idb`
  process once. The daemon's `status` reply adds `hid_calls`,
  `hid_idle_closes`, `hid_lost` and `hid_open`.
- **No silent input loss.** An input whose events `idb_companion` never
  confirmed (lost with the companion, or cut at the limit) fails with the
  `error_code` `input_unconfirmed` (stage `after_connection`,
  `unconfirmed_events`, a hint to read the screen first) instead of
  `ok: true`, and is never sent again, through the daemon or `idb`. An input
  whose reply was lost after it was written still fails
  `idb_companion_unavailable`. The Canvas counts such events in `/status`
  `idb.hid_lost` and reports each loss as an error.
- **How a call was served.** iOS replies on the idb route add `transport`
  (`daemon` or `subprocess`), `transport_reason` when the daemon was wanted
  and not used (`daemon_disabled`, `node_missing`, `daemon_start_failed`,
  `companion_too_old`, `daemon_unreachable`) and `ax_backend`: `ax` by
  default, `axbridge` with the interactable filter for web content, where
  `ax` misses the page text (Safari). `backend` still names the input route.
- **Confirmed input on the observe path.** An observed tap, swipe or key on
  the daemon route is one request: the input, up to 500 ms for the app's
  `touches_completed` (1.5 s for the first touch on a new companion or a
  reopened quiet stream, and for the first touch after an app was launched,
  relaunched or brought to the front, which the app reports late; the daemon
  also serves only once its quiet stream sent its first event, before which a
  touch is not reported), a 300 ms grace period that runs while the companion's
  status on the input is still on its way, a wait for quiet, one read. The
  reply adds `input_confirmed` and `method: quiet-stream`; an input the app
  did not confirm adds the warning `input_unconfirmed`, or
  `ios_input_blocked` with a hint to reboot the Simulator when its HID flag
  is set with no Device Hub running, and stays `ok: true`: the input was sent
  once. A quiet stream that is stuck (`idb_companion` 1.6.4 at times ends
  with one BUSY report whose pending signals include RUN_LOOP_IDLE and then
  reports no touch on any stream until it is replaced: seen on a freshly
  booted Simulator under load and after about six app relaunches) is only
  suspected after 3 s of that silence, since a healthy companion idling on
  the Home screen can stay silent the same way: the daemon then opens a probe
  stream, and only when two such streams in a row (a healthy companion's
  probe stream is itself silent at times) send no other report within 2 s
  each (log `quiet_probe`) is a companion the daemon started replaced, at
  most once every 30 s; from the third replacement in a row with no sign in
  between that the new companion was healthy (a report other than that BUSY,
  a confirmed touch or a probe that answered; a target change is none) the
  gap doubles each time (30 s, 30 s, 60 s, 120 s, ... up to 10 minutes), and
  never while the host's 1-minute load is above 6 per CPU, 60 on 10 CPUs
  (log `quiet_suspect` reason `host_load`: under that load healthy companions
  answer probes too slowly, and each replacement starts a replacement
  companion on a host already short of time; touches go to the current
  companion once), while
  no request runs or before the next touch
  (inside the touch's deadline; when the probes and the replacement do not
  fit in it, the touch goes to the current companion and is reported as it
  is), so the touch is reported; one it did not start is left
  running (log `quiet_stuck`) and its touches stay unconfirmed. A tap after which
  the app sends no quiet event (the Back tap in Settings) returns after the
  grace period instead of waiting out the timeout. `ui wait --settled`
  answers `method: quiet-stream`. A read of a display that is not
  lit yet fails with `ios_display_not_lit` after one retry; a companion older
  than 1.6.4 is `companion_too_old` and falls back to the `idb` process.
- **One companion for the Canvas and the agent.** The Canvas idb transport
  streams on the daemon's companion instead of starting its own (`/status`
  `idb.companion_source`, `daemon_attached`, `daemon_fallback`), connects
  again when the daemon starts a lost companion, and keeps the daemon alive
  while it is attached. With the daemon off or unable to serve it runs its
  own companion as before.
- **Live check for the daemon.** `tests/live/ios_daemon_live.py --part cli
  --create-simulator` creates its own Simulator and measures `ui tree`
  (daemon off, then on), the General and Back taps, a tap that changes
  nothing, a Safari page read and the idle stop, with medians, p95 and the
  host load; `--part canvas` checks one companion with the Canvas streaming,
  `ui type` reusing it and video coming back after the companion is killed.
  Each tap must send exactly one HID touch down/up pair, counted inside the
  daemon's own process by a hook the script loads through `AUTONOM_NODE`.
  Both write their JSON to `--evidence-dir`, delete the Simulator and the
  temporary home at the end, and `--help` touches no device.

### Changed
- **Canvas workspace tiles keep the device page's controls.** Each tile has
  its own Settings and Inspector again; Capture keeps screenshots, recording
  and the gallery (on macOS with a button that opens the captures folder in
  Finder), and input, clipboard paste and device actions sit in Inspector.
  The Actions dock is on the single-device Canvas too. Theme and display are
  grouped in general settings, and Device settings adds a device language
  menu (on iOS it asks before the restart a language change needs). The
  Tools drawer's Simulate tab adds text-size and (Android) animation
  simulations and biometric enroll and status; its App tab can edit and
  delete saved locations and newly lists recent deep links. Network has
  one-step Start capturing (start and attach). The network inspector shows
  Pretty and Raw bodies and copies a complete redacted body, also without
  `--capture-bodies` (previews stay redacted and capped at 2 KB; full
  redacted bodies up to 4 MiB are kept privately with the session's
  artifacts).
- **Original device frames.** Frames use the locally installed Android SDK
  skins and iOS DeviceKit artwork for the selected model, the same geometry
  in the preview and in PNG and MP4 exports; missing artwork is reported
  instead of a generic frame, and no vendor artwork is bundled. A recording
  keeps the frame it started with.
- **Lighter Android encoding and recordings.** Software H.264 defaults to a
  1280 px long side at 30 fps (explicit settings and hardware defaults are
  kept), and emulator recordings are bounded to a 1280 px long side at
  4 Mbps.
- **Emulator boots on macOS run as a launchd job (all callers).** On macOS
  every emulator boot, `autonom devices boot --avd` and `autonom tour` as
  well as the Canvas picker, now starts the emulator as an owned, single-run
  Interactive launchd job with `-no-window -no-snapshot -gpu host`, so it no
  longer inherits a background caller's scheduling policy; the job is
  removed on shutdown or failure. This changes the old behavior: there is
  no emulator window and every boot is a cold boot. A launchd error is a
  `backend_failed` error with no silent fallback, which happens without a
  logged-in desktop session (for example over SSH).
  `AUTONOM_EMULATOR_LAUNCH_MODE=direct` keeps the previous direct launch.
  Linux is unchanged.
- **Paste into the emulator.** Clipboard text is inserted with one Ctrl+V
  after the clipboard is acknowledged, keeping queued input in order.
- **`session stop` leaves the daemon's companion alone.** A companion a live
  iOS device daemon started is stopped by the daemon's idle rule; `session
  stop` no longer kills it or names it in `companion_left_running`.
- **Skill model and effort.** Every skill's frontmatter now names a `model`,
  and an `effort` where it matters. The debugger, memory-leak, performance
  and ticket pre-test skills ask for opus at high effort; `autonom-setup`
  asks for sonnet at low; `android-app-actions` for sonnet at medium; the
  Flutter platform, release-validation and testing skills for sonnet at high.
  Skills that other skills load mid-flow (the start-here map, the router, the
  session, screen, network, memory and flow manuals, the canvas skill, both
  project-setup skills and `toolchain-doctor`) use `model: inherit` with no
  effort, so loading them does not change the turn's model or effort. Hosts
  that do not read these keys ignore them.
- **The interrupt envelope has a code and a hint.** A command cut by Ctrl-C
  or SIGINT still exits 130 with `"error": "interrupted"` on stderr, and the
  envelope now also carries `error_code: interrupted` (a new code) and a
  hint (it may have stopped partway; read the screen before running it
  again), like every other failure; the journal entry carries the code.
- **Every JSON reply is one line.** The CLI prints each JSON reply on stdout
  as one compact line (`{"ok":true,...}`) instead of indented over many
  lines, for every caller and profile, with the same keys, values and key
  order; error envelopes on stderr were already one line. Parse replies as
  JSON (`python3 -m json.tool` shows one indented).
- **`ui wait --settled` on iOS asks idb whether the app is quiet, then reads
  once.** On the idb route, when the installed idb has `ui quiet`, idb waits
  up to `--timeout-ms` for the frontmost app to hold quiet for `--quiet-ms`
  and the tree is read a single time (`method: idb-quiet`, `snapshots: 1`,
  `quiet_state`, `busy_signals`); an app still busy at the deadline is
  `settled: false` with that read made. An idb without the command, or a
  failed call, polls the tree as before within what is left of the budget
  (`method: poll`, `quiet_fallback`). A dead companion is pruned and idb
  asked once more with only what is left of the budget, never the whole
  budget again. Every `ui wait --settled` reply now
  carries `method`; Android, the XCUITest route and Flow's `waitForSettled`
  keep polling.
- **The outline shows on/off state.** `ui tree --format outline` prints
  `checked` or `unchecked` on every checkable node (an off switch printed no
  state word, so "off" and "not a switch" read the same), and `editable` and
  `password` on text fields; `selected`, `focused`, `disabled`, `clickable`,
  `scrollable` and `offscreen` are kept.
- **An Android dump read gets at most one more read.** A dump without
  `</hierarchy>` (cut off mid-transition, or uiautomator's "could not get idle
  state") is read again after 0.5 s as before, and that second read always
  happens; one more read follows only when it can start within 2 s of the end
  of the first bad read. A dump that takes about 2 s, as on an emulator, gets
  the two reads it always had.
- **An iOS tap or swipe reads the screen once.** On the idb and AXe routes
  the coordinate guard of `ui tap` (long press and double tap included) and
  `ui swipe` takes the screen size from the accessibility read the command
  already made (a selector tap's own read), else from the size recorded for
  the simulator by an earlier `ui tree` or lookup, instead of a second full
  `describe-all`. A point refused on such a size is checked again on one
  fresh lookup before it is refused, so a stale size never refuses a valid
  point; with nothing known the size is looked up once per command (once for
  both ends of a swipe). The XCUITest route still refuses input when no
  geometry is known.
- **An iOS idb call no longer lists every process on the Mac when the
  simulator's companion is already running.** When idb's registry
  (`/tmp/idb/state`, or `AUTONOM_IDB_STATE_FILE`) lists a local companion for
  the UDID whose process is alive, idb uses it and starts none, so the `ps`
  scans that look for a new companion are skipped. Otherwise a companion the
  call starts is still registered to the session, as before.
- **Faster CLI start.** The launcher `autonom-setup` writes runs the runtime
  without `python -B`, and the installer precompiles the runtime with the
  same interpreter (also a runtime that was already in place), so each call
  loads bytecode instead of compiling the library again; the runtime digest
  still ignores `__pycache__`. A launcher written by an older version keeps
  `-B` until the runtime is installed again. Report, campaign, metrics,
  network and atlas modules are imported only by the commands that use them,
  so `ui tree` and the other quick verbs no longer load `ssl`, `http.client`,
  `urllib.request`, `xml.sax`, `zipfile` or `statistics`.
- **The skills teach the agent loop.** `mobile-screen` teaches
  `session start --profile agent`, reading the new screen from an action's
  `screen`, `changes` and `foreground` instead of a separate `ui tree`, and
  `ui do` for a path whose steps are known; the `autonom` start-here skill
  names the agent profile and `ui do` in its loop and verb catalog.
  On a `screen_not_settled` warning `mobile-screen` says to carry on when the
  returned `screen` already shows what was expected and to re-read only when
  it does not (common on Android, where one read takes about 2 s).
- **The edge-case kit's `slow` and `timeout` cases use a mock** instead of
  `simulator network shape`: `network start`, `network attach`,
  `network mock add --match '<url glob>' --delay 3` (for `timeout`:
  `--hang`), `network requests list`, `network mock remove <id>`. One request
  is slowed or held, on Android and on the iOS Simulator. `pretest kit`, the
  ticket-pretest skill's kit table and its kit reference list the same verbs.
- **The flow run evidence page** shows a request that never completed as
  "never completed (<error_kind>)" instead of "status None"; a completed
  request still shows its status.
- **Every Canvas is a workspace.** `canvas serve --serial X` (also `--udid`,
  `--target` or one `--device`) now starts a workspace Canvas with that device
  in its first tab, so the page always offers tabs, Attach, Boot and the 1-4
  tile split. When that workspace is already running, the command attaches the
  device to it and prints its URL (`already_running: true`, each attach result
  under `devices`; a refusal there carries its `error_code` and `hint` and does
  not fail the command). The one-device page of before stays behind the new
  `--single` flag. A workspace Canvas is not owned by a session, so
  `session stop` no longer ends a Canvas started with `--serial`; stop it with
  `autonom canvas stop`.
- **Devices find room side by side.** A device attached without a tab (the
  `--serial`/`--device` devices at start, `canvas attach` without `--tab`,
  `POST /api/devices` without `tab`) goes to the active tab and grows its
  layout up to four tiles before another tab with room, or a new tab, is used.
  Two `--device` at start now share one two-tile tab instead of two tabs.

### Fixed
- **A screen that never goes idle is named, not called mid-transition.**
  When the last read of an Android tree read prints "could not get idle
  state" (an animation, a video, a timer or a spinner keeps the screen
  changing), it fails with the new `ui_not_idle` code instead of
  `backend_failed` "incomplete hierarchy (… mid-transition)"; the hint says
  `autonom screenshot` still reads the screen and `ui wait --settled` does not
  help. The reads are the same as before, plus at most one more within 2 s.
  Flow treats `ui_not_idle` exactly like `backend_failed`: the `inputText`
  focus poll reads again after either until its timeout, no other step reads
  again after either, and both are infrastructure failures, so Flow files
  behave as before.
- **AXe taps land.** The AXe fallback sends a tap (and each tap of a double
  tap) as a touch held for 0.12 s (`axe touch -x X -y Y --down --up --delay
  0.12`) instead of `axe tap`, which lifted at once and missed every tap of a
  live A/B run (15 of 15). A long press keeps its own duration.
- **A dead idb companion is recovered inside the failing call.** An idb call
  that fails before it reaches the companion (its socket is gone, `[Errno 2]
  No such file or directory`, as after the companion was killed, or the
  connection is refused) prunes idb's registry (`idb list-targets`) and is
  sent once more, whatever the command, since nothing reached the simulator.
  Before, only a refused connection was retried, and only when the prune
  dropped an entry, so a killed companion failed every verb until something
  else ran `idb list-targets`. A failure after the connection was made
  (`Connection reset`, a terminated stream, `StatusCode.UNAVAILABLE`) is sent
  once more only for a read (`ui describe-all`, `ui describe-point`,
  `screenshot`, `list-apps`, `crash list`, `ui quiet`); an input (`ui tap`,
  `ui swipe`, `ui text`, `ui key`, `ui button`) is never sent again and fails
  `idb_companion_unavailable`, whose hint now says the input may or may not
  have been delivered and to read the screen before repeating it. A remote
  companion (`--idb-host`) gets the same single retry but is never pruned.
  Only what idb prints on stderr is read for these signs: a failure with
  nothing on stderr says `idb ui text failed (1)` (the command words, never
  the typed text or other values) and is `backend_failed`, sent once, so
  typed text such as "errno 61" can no longer send `ui text` again.
- **A damaged pre-test record refuses Canvas input and warm-up taps like the
  other guard refusals:** the Canvas bridge journals the refused input with
  `pretest_damaged`, and `pretest warmup` lists it in `refusals` and stops the
  walk instead of trying the next hint.
- **`docs/COMPATIBILITY.md` lists the 0.36.2 error codes** (`clipboard_unavailable`,
  `pretest_damaged`, `race_needs_count`, `check_not_ended`, `git_missing`) and
  the emissions that changed: Android `simulator clipboard get`, pre-test git
  failures and `--env` on the pre-test verbs.
- **Missing from the 0.36.2 notes:** an inline `--json` mock body that looks
  like JSON (starts with `{` or `[`) is served with an implicit
  `Content-Type: application/json` whenever no Content-Type `--header` is
  given, also next to other headers; a header-only `network mock update` that
  names no Content-Type keeps it.
- **A Canvas tile whose first status poll failed now opens its fast video.**
  A tile whose first `/status` failed (an iOS Simulator booted from the
  Canvas, still starting up) started the multipart stream; once the next poll reported `idb` it opened
  only `/ws/control`, so the tile stayed on the slow multipart picture
  with no `/ws/video` client. The page now switches to
  WebCodecs whenever the transport is fast, and keeps multipart only for a
  fallback that stays (no `VideoDecoder`, a rejected codec, the video
  WebSocket refused).

## [0.36.2] - 2026-10-20

### Added
- **Marketplace runtime setup.** The setup skill installs the GitHub Release
  matching the plugin version, verifies SHA-256 and the CLI version, and
  returns an absolute launcher path usable from Desktop and CLI. It preserves
  previous runtimes, refuses unrelated files and active device sessions, and
  supports repeat installation without a source checkout.
- **Slow and stuck mocks.** `network mock add|update --delay SECONDS`
  (0 < s ≤ 120) answers late without holding other requests; `--hang` holds
  the request until the rule is removed or disabled (it then goes upstream)
  or 120 s pass (it is then killed and recorded incomplete). The two exclude
  each other (`invalid_value`, hint "delay is seconds in (0, 120], e.g. 2.5");
  `mock list` shows `delay_s` / `hang`.
- **Requests that never complete are recorded.** A client abort, an upstream
  error or the hang cap writes one record with `completed: false` and
  `error_kind` (`client_abort`, `upstream_error`, `hang_cap`, `other`), never
  headers or bodies; `network requests` and the pre-test pack list them.
- **`pretest check amend <check-id> --verdict V --note TEXT`** corrects the
  verdict of an ended check of the active pre-test (an `amended` event in
  `checks.ndjson`, schema `pretest-check-v1`); the summary and the pack use
  the latest verdict. Refused with `check_not_ended`, `unknown_check`,
  `pretest_finalized`, `invalid_verdict` or `no_active_pretest`.
- **Race checks need a count.** `pretest check end --verdict pass` of a
  `double-tap` check needs `--observed-count N` (`race_needs_count`
  otherwise); the count is stored on the check and leads its note in
  `summary.md` and `summary.json`.
- **`pretest stop --force`** stops a pre-test whose record is damaged and
  keeps the file as `pretest.json.damaged`.
- **Android emulator network controls are read back.** `simulator network`
  shape/offline/online reports `verified: true` only when the read-back
  matches, else `verified: false` with `verified_reason`. On the iOS Simulator
  `simulator network` is still refused with `unsupported_capability`.
- **A flow picked by pull-request tag for the other platform** is still
  selected, with the warning `flow <name> is for <platform>` in `proof`
  (`flow_warnings` and `warnings`), in `pretest start` (`flow_warnings`) and in
  the pre-test context (`flows.warnings`).
- **Skill notes:** `--log-stream` on iOS for `pretest health` app logs, the
  app language by launch arguments, the Android clipboard recipe and the
  race-count rule.

### Changed
- **The capture proxy connects upstream lazily** (`connection_strategy=lazy`),
  so a mock answers even when the real host is unreachable; the live pre-test
  script no longer writes that setting itself.
- **`--body-file` mocks get a Content-Type from the extension** (`.json`,
  `.html`/`.htm`, `.txt`, `.xml`, `.png`, `.jpg`/`.jpeg`, else
  `application/octet-stream`) when no Content-Type `--header` is given; an
  explicit header wins. The journal masks only secret-looking header values,
  so `Content-Type` stays readable.
- **Android `ui screen` and coordinate checks follow the rotation**: rotation
  1 or 3 swaps width and height.
- **Flow evidence `always`** takes the screenshot right after the step's
  action, before its wait or assertion.
- **The a11y small-target rule** also checks nodes that look interactive
  without being clickable (buttons, links, switches, text fields, an action
  trait), so Flutter iOS controls are seen.
- **A Canvas client without `origin`, or with any value that is not exactly
  `human`, `agent`, `replay` or `system`, counts as an agent**; the page sends
  `origin: "human"` for its own input.
- **Each warning is printed once** in a command's output.
- **Requests that never complete in pre-test health:** an unmocked request
  that ended in an upstream error or a timeout shows as a "Request never
  completed" automatic signal (unconfirmed, like other automatic signals); a
  request the app cancelled itself (`client_abort`) and a request a `hang`
  mock held until the cap (`hang_cap`, always mocked) are not failures and
  create no finding. The pack's requests per check keep
  `completed: false` and `error_kind` and read "never completed (<kind>)".
- **A replayed race check needs a count to pass:** `pretest rerun` ends a
  `double-tap` check whose flow passed `inconclusive`, with a note naming
  `pretest check amend … --observed-count N`; other cases are unchanged.

### Fixed
- **Directory submission sources** split the Canvas implementation into smaller
  modules; the iOS companion starts with an isolated environment.
- **Public listing links** point to the documentation website and published
  terms of service. The release bundle includes the terms and privacy policy.
- **Bundles built on macOS** exclude AppleDouble metadata so the same archive
  validation works on macOS and Linux.
- **Android `clipboard get`** answers `clipboard_unavailable` ("Android does
  not let a shell read the clipboard (Android 10+)") with a hint: paste into a
  text field and read it with `ui find`.
- **A damaged active `pretest.json`** no longer disables the guard: guarded
  device actions refuse with `pretest_damaged` and send nothing, and
  `pretest status` reports `status: damaged` with the reason.
- **`ui swipe --duration`** must be finite and in (0, 60] seconds;
  `--duration=-inf` was a raw error and negative values were accepted.
- **Tampered or already packed pre-tests** name the right next step
  (`report verify <pack>` or a new pre-test) instead of "pack again".
- **`--evidence shot:<n>`** takes ASCII digits only; anything else is
  `evidence_ref_unknown`.
- **`pretest start` git errors** say what is wrong: `git_missing` when git is
  not on `PATH`, `--repo <path> is not a directory`, or git's own first error
  line.
- **Untracked files in the diff context** are read without following
  symlinks or blocking on FIFOs; skipped paths are listed in
  `skipped_untracked`.
- **A flow file that is not UTF-8** is listed invalid (`not UTF-8 text`)
  instead of aborting `pretest start`.
- **A JSON line that is not an object in `network/flows.jsonl`** is skipped
  and counted; `pretest events`, `network requests` and `network requests
  follow` (count on the eof line as `skipped`) no longer crash.
- **Long digit strings** in `--observed-count` (more than 9 digits) are
  `invalid_value`, and in `shot:<n>` refs `evidence_ref_unknown`, never a raw
  error; `--delay` takes a plain decimal only (`2_5` and `1e1` are
  `invalid_value`).
- **HAR export of incomplete requests** gives `response.status` 0 (an
  integer, as HAR 1.2 requires) instead of `null`, and keeps
  `_autonom.completed: false` and `_autonom.error_kind`; completed requests
  export as before.
- **A `network/flows.jsonl` line that raises `RecursionError` when read**
  (nested past the JSON parser's limit), or one that is not a JSON object, is
  skipped by `pretest health`, `pretest pack` (including a finding's steps),
  `pretest events`, `network requests`, `network requests follow` (with or
  without filters) and `request:<id>` evidence refs instead of crashing them;
  the pre-test's journal and check and finding logs skip such a line the same
  way. The readers that also check depth (the network store's, the
  pre-test store's line readers and the request readers of `pretest health`
  and `pretest pack`) skip a line nested deeper than their limit too, with the
  same result on every Python version: the network store counts it as
  `invalid_flow_record` whether `json.loads` refuses it (Python 3.11) or reads
  it, and only a line that is not JSON counts as `truncated_flow_record`.
  `network requests follow` also skips and
  counts a record whose `id` is not a string instead of failing on it.
- **Android rotation lookup** that times out keeps the natural screen size
  instead of failing the command.
- **`pretest pack` checks that `--out` can be written** before it ends open
  checks, and reopens them if the bundle write still fails.
- **Smaller messages:** `--ticket <dir>` says the ticket must be a file;
  `--env NAME` without `=` names the NAME=VALUE form (`invalid_value` on the
  pre-test verbs); a missing `--flows` directory and `flow-draft --out ''`
  are `invalid_value`; `flow-draft` says what it wrote and where, and with
  `--pack` suggests `pretest rerun` only when rerun would replay the written
  file (else `flow run <draft>`); repro commands in `summary.json` and
  `index.html` drop `--adb <path>`.

## [0.36.1] - 2026-10-16

### Fixed
- **The Canvas names who it took over from.** After Take over the page reads
  "You have control · took over from agent '<label>'", and `control status`
  gains `took_over_from` (the replaced holder's `kind`, `id` and `label`) while
  that lease is held, renewals included; it is `null` otherwise. The field is
  additive.
- **The Canvas start line no longer names one agent host.** `canvas serve`
  prints "Open this exact URL in your agent's visible side-panel browser"
  instead of naming Codex, so it reads right in any agent with a side
  browser.

## [0.36.0] - 2026-10-13

### Added
- **Ticket pre-test (`autonom pretest`).**
  `pretest start --ticket FILE|- --base REF` starts one pre-test per session
  with the masked ticket, the diff context (hunk ranges, renames, binaries,
  the selected flows, Runtime Map hints) and a device baseline;
  `pretest status|context|stop|list` read and close it. While a check is open
  (`pretest check add|begin|end|list`) every journal entry, note, screenshot,
  saved `ui tree` and action detail carries `pretest_id` and `check_id`.
  `pretest finding add|list` records findings with evidence refs checked at
  write time; `pretest flows` runs the selected flows as regression checks;
  `pretest health` reports new crashes, grouped error logs, failed requests
  and metrics leads as automatic findings; `pretest pack` writes an
  integrity-checked pack with `summary.json`, a paste-ready `summary.md` and an
  offline `index.html`, and `report verify` checks it, nested flow bundles
  included. `pretest review <pack> approve|more-checks|return-to-dev` records a
  QA decision outside the integrity set (`more-checks` starts a linked child
  pre-test with the pack's context but the reviewer's own app, budget,
  forbidden text and allowed apps, never the pack's), `pretest review-status` reads it back, and `pretest kit` lists the
  18 edge cases. New error codes: `no_active_pretest`,
  `pretest_already_active`, `pretest_finalized`, `check_already_open`,
  `no_open_check`, `unknown_check`, `invalid_verdict`, `unknown_finding`,
  `invalid_severity`, `evidence_ref_unknown`, `budget_exhausted`,
  `forbidden_action`, `app_not_allowed`, `review_needs_finding`,
  `not_automatic`, `profile_invalid`, `not_a_pretest_pack`, `draft_unavailable`.
- **Regression drafts, reproducibility and reruns (`autonom pretest`).**
  `pretest flow-draft <finding-id>` compiles the finding's check into a draft
  flow under `.autonom/flows/drafts/` (tag `draft`, `properties.covers` set to
  the changed files, validated by `flow check`, recorded on the finding;
  `--pack` drafts from a pack without changing it). `pretest repro <finding-id>
  --times N` replays the draft 1 to 10 times and records `reproduced: k/N`,
  `stability` and the run ids on the finding (refused on a pack with
  `pretest_finalized`); N is always the number asked for, so a run with no
  verdict (broken, aborted, refused by a guard) stops repro and records
  nothing. `pretest rerun <pack> [--check ID]...` starts a linked
  child pre-test that runs the chosen checks' flows and drafts on the current
  build; its pack shows each check before and after, and the parent pack is
  never changed. `draft_unavailable` names a finding or check with nothing to
  replay.
- **Budgets and forbidden actions while a pre-test is active.** Mutating
  verbs, the Android `open` included, and each flow input step count against
  `--max-actions`/`--max-minutes`; taps on text matching `--forbid-text` and
  apps outside `--allow-app` are refused before any input reaches the device.
  The `ui tree` accessibility recovery relaunch is never counted or refused.
  Without an active pre-test nothing changes.
- **App profile, warm-up, accessibility and analytics checks (`autonom pretest`).**
  The app profile is read from the workspace's
  `.autonom/apps/<app-id>/profile.yaml`, else from
  `~/.autonom/apps/<app-id>/profile.yaml`, and `pretest context` reports the
  one used; it names a login and a warm-up flow, test accounts by environment
  variable name only, fixtures, flaky screens and analytics event rules, and a
  credential-shaped value refuses it (`profile_invalid`, schema
  `schemas/pretest-profile-v1.schema.json`). `pretest warmup` runs the login and
  warm-up flows, updates the Runtime Map and reports each screen hint as
  `reached` (recorded selector taps replayed), `unreplayable`, `known` or
  `unknown`. `pretest a11y [--check ID]` writes automatic findings for
  unlabelled controls, tap targets under 48 dp (Android) or 44 pt (iOS) and
  duplicate labels, with node bounds and the saved tree as evidence.
  `pretest events [--check ID]` matches the profile's event rules against the
  captured requests of the check window, reports matched (with request ids),
  missing and unexpected events, writes a finding per missing event, and never
  copies a request body value.
- **Pre-test packs show what the device saw.** Each check lists the requests
  captured in its window (method, host, path without the query, status,
  mocked, duration; at most 200, `requests_truncated` counts the rest; never
  headers or bodies) in `checks/<id>.json`, `summary.json`, `summary.md` and
  `index.html`. Screenshots taken while mocks were active are marked
  (`mocked: true`, `mocks_active`; "(mocked data)"; a "Mocked" tag). Each
  step lists only the mocks active at its time, with their current status:
  while a pre-test is active every `network mock` change (and `pretest start`)
  journals the registry as a `mock_state` entry. A finding's steps run from its
  check start to its latest evidence. `summary.md` gives each not covered,
  blocked or open check with its note. `index.html` opened from disk shows the
  review commands with the pack's real, shell-quoted directory, and the
  verdict reason names the check title. `pretest flows` prints a `flows` list
  (`flow`, `check_id`, `run_id`, `status`, `verdict`).
- **`autonom session list` and session labels.** `session list` prints the
  live sessions of this machine (`--all` adds stopped ones) as
  `{"ok", "sessions", "count"}`, each with `session_id`, `platform`,
  `target_id`, `label`, `started_at`, `stopped_at`, `started_by`, `current`
  and `live`; target flags filter it, it needs no session and never touches
  a device. An unreadable record is skipped with a `session_unreadable`
  warning. `session start --label TEXT` (1-64 printable characters) stores a
  name for people; older records list with `label: null`.
- **Host-wide control lease.** One lease file per target in the machine state
  (`<state>/control/<platform>__<target>.json`), written only under a lock,
  with a holder (`kind` agent or human, `id`, `label`), a generation that
  only grows (it survives release and expiry), an expiry and an operation id
  per admitted action. New verbs `control status [--all]`, `control acquire
  --holder ID [--kind] [--label] [--ttl] [--takeover]`, `control release` and
  `control renew`, and the global claim flags `--control-holder`,
  `--control-generation` and `--operation-id` (env `AUTONOM_CONTROL_HOLDER`,
  `AUTONOM_CONTROL_GENERATION`; exact spellings only). Once a lease exists,
  every device-changing verb, mutating flow step, Canvas input and Canvas
  Tools/Actions device op is admitted only for the holder's claim, checked
  immediately before the device is touched; refusals are the new codes
  `control_held`, `control_generation_stale`, `control_lease_expired` and
  `control_not_held` with the holder, generation and a hint. Reading
  (trees, screenshots, recordings, logs, journal) is never gated, and
  `ui tree` under someone else's lease skips its accessibility recovery.
  Admitted actions carry `control` in their JSON and `operation_id` in the
  journal.
- **Shared control in the Mobile Canvas.** A person's first input on a
  device nobody holds takes the human lease automatically (no click), so
  agents and flows on that device stop before their next device action.
  An input refused because the device stream is still starting takes no
  lease.
  **Take over** replaces a live holder, **Hand back** frees the device, and
  the Canvas releases by itself after `--control-idle SECONDS` without input
  (default 120, 15..3600; new `canvas serve` flag) or about 30 s after the
  page closes. The page shows Shared, "You have control", or who has control
  with Take over; `/status`, state messages, `POST /control` and
  `/api/devices` carry `lease` and `session_stopped`; lost and idle-released
  leases are journaled as `control` records (modes `lost`, `idle`), as are
  Take over and Hand back sent over `/ws/control` (not through HTTP
  `POST /control`).
- **Explicit session binding in the Canvas.** A workspace Canvas passes each
  device's session id to its action bridge, tools process and log feed; a
  session stopped elsewhere refuses input (`session_stopped`) and shows as
  stopped instead of journaling into another session.

### Changed

- `pretest health` also counts app error records logged at any level (JSON or
  `key=value` `level` error/fatal/severe) and Flutter `FLUTTER_ERROR` /
  `══╡ EXCEPTION CAUGHT` markers as error log groups.
- `pretest check end` of an ended check is always refused with
  `no_open_check`, also with the same verdict (it used to return ok and drop
  the new note).
- `pretest context` keeps hunk-header `functions` for code files only, never
  an import or package line.
- `pretest a11y` allows 0.5 dp (or pt) for rounding: a 47.6 dp target is not
  flagged.
- An Android `open` that would show the system app chooser (a link no app has
  verified) is refused as such (`chooser: true`), not as app "android".
- Every guarded point tap during a pre-test reads a fresh UI tree (nothing is
  reused between taps, so a screen change cannot let a forbidden control
  through); rapid repeat taps are slow during a pre-test (one tree read each).
- `pretest start` and `pretest review ... more-checks` refuse `--max-minutes`
  and `--max-actions` values that are not finite positive numbers (NaN, inf, 0,
  negatives, text) with `invalid_value` and a hint.
- An app profile's `accounts` may only name environment variables starting
  with `AUTONOM_` or `PRETEST_`; any other name is `profile_invalid`, and
  warm-up never reads other variables.
- `ui swipe --duration` is documented as seconds and refuses values over 60
  (`invalid_value`, "seconds, e.g. 0.4").
- **Flow runs can end `interrupted`.** A lease refusal inside a run ends it
  with status `interrupted` (`flow run` exit 1, `failure_class:
  "control_lost"`, the refused step `skipped`, a `flow.step.refused` event,
  no `onFlowComplete`, manifest `execution_status: "broken"`). A `retry:`
  block never retries it; `proof` answers `inconclusive` for it and the
  suite report no longer shows such a suite as passed.
- **`report suite`, `control renew` and dry runs under a lease.** `report
  suite` exits 1 for an interrupted run and lists it under `failures`; the
  `interrupted` count and a per-failure `status` appear only when such a run
  is present, so a suite without one answers exactly as in 0.35.1. `control
  renew` and an in-place `control acquire` without `--ttl` keep the lease's
  own TTL instead of the kind default, and `flow run --dry-run` stays
  read-only and is not refused under someone else's lease.
- **Collision-safe action details.** Detail files keep their
  `NNNN_<slug>.json` names but are numbered after the highest existing index
  and written by hard link (or `O_EXCL`), so concurrent writers never share
  or overwrite one; a detail that cannot be written becomes an
  `evidence_write_failed` warning in the command's JSON instead of an error,
  and the device input is never repeated.
- **Compatibility.** With no lease file for a target and no person's Canvas
  input on it, every verb, flow, Canvas route and bridge op answers exactly
  as in 0.35.1. The one intentional change: a person's first Canvas input now takes the
  host-wide human lease, so CLI agents and flows on that device are refused
  until Hand back, idle release or expiry. Admission is checked just before
  each device call, not atomically with it: a takeover in that window lets
  one already admitted input through (milliseconds for flows and the Canvas,
  up to one UI snapshot for a selector `ui tap`/`ui type`). The lease
  coordinates cooperating processes of one user and is not a security
  boundary: any process of that user can take over with `--kind human`.
  See `docs/COMPATIBILITY.md`.
- **Control lease and ticket pre-test together.** The lease is checked
  before the pre-test guard on every path (verbs, flow steps, Canvas bridge
  and tools, warm-up replay taps), so a refused lease never uses pre-test
  budget. `pretest flows`, `repro`, `rerun` and `warmup` run their flows
  under the lease like `flow run`; the other `pretest` verbs need no lease.
  An interrupted run makes its pre-test check `blocked`.

### Fixed
- **Canvas bridge requests are no longer lost to adb.** The action bridge and
  the tools process gave every child process their request pipe as standard
  input, and `adb shell` forwards what it reads there to the device: a request
  written while one ran (such as a person's first touch right after a screen
  size read) was never answered. Children now read the null device. A touch
  whose down is refused answers once; its moves and up are dropped without a
  "Pointer N is not down" error.

## [0.35.1] - 2026-10-10

### Fixed
- **iOS fast Canvas follow-ups (#38).** A stream restarted on the same call
  (a forced key frame, a profile change, the Simulator booting again) that
  then sends no frame is ended after 10 s and opened again. A HID write that
  takes longer than 5 s but is then taken by the companion now journals its
  action. A video `stop()` whose Stop was written but never answered ends the
  stream as abnormal, so the companion is replaced, as `restart()` does. The
  deadline of a unary companion call keeps the event loop alive, so an
  awaited call is rejected instead of dropped. `doctor` lists
  `AUTONOM_IDB_COMPANION_BIN` among the active overrides. The iOS live script
  keeps typed test words out of the `ui tree` errors it reports.
- **Canvas Rotate on Android sticks.** On Android 12+ Rotate now switches the
  default display with a temporary WindowManager manual rotation
  (`wm user-rotation lock` and `wm fixed-to-user-rotation enabled`), so
  auto-rotation and an orientation-locked launcher no longer turn it back.
  The page waits for the rotation to read back, shows a failure and puts the
  original settings back. The original rotation mode, stored rotation and
  app-orientation policy are kept per device and restored on detach,
  reconnect and Canvas stop. Android 11 and older keep the scrcpy request.
- **Network stop restores the device first.** `network stop`, `network detach`,
  `session stop` and the Canvas Tools Stop now put the Android emulator's
  proxy settings back and verify them before the capture proxy is stopped, so
  the device is never left pointing at a dead local proxy. A failed restore
  keeps the proxy running with an actionable hint and the snapshot for a
  retry; a device whose proxy was changed outside Autonom is left alone and
  the stop finishes with a `device_proxy_changed_externally` warning. Stop and
  detach are bound to the session of the device they name and refuse
  another target (`session_target_mismatch`).

## [0.35.0] - 2026-10-10

### Added
- **Canvas workspace with several devices.** `autonom canvas` (or
  `canvas serve` with no target) starts a workspace Canvas with no device and
  no session that keeps running until Ctrl+C or `autonom canvas stop`. The
  page has in-page tabs (at most 8), each a split of 1-4 tiles with its own
  `/c/<tab id>` URL; a device lives in one tab, and other tabs offer "Move
  here". Attaching a device starts its own Autonom session (`session start
  --alongside`, never touching `current.json`) or reuses the live one on that
  target; detaching ends only sessions the Canvas started. The focused tile
  streams at full rate and the others at a background profile (device
  summaries and `/status` report the planned profile and, as
  `profile_applied`, the one the stream runs after a restart that worked); one device's
  crash restores that device only. Tabs and the devices attached at stop are
  saved per workspace (`--workspace NAME`, `--ephemeral`). New `canvas serve`
  flags: `--device PLATFORM:ID`, `--split`, `--workspace`, `--ephemeral`,
  `--bootable avd:NAME[@PORT]|simulator:UDID`, `--shutdown-booted`,
  `--install-root DIR`, `--captures-dir DIR`; `--port 0` picks a free port.
  New verbs `canvas stop`, `canvas attach`, `canvas detach` and `canvas
  list`, and the codes `canvas_not_found`, `canvas_ambiguous` and
  `workspace_in_use`. A second `autonom canvas` for a running workspace
  prints its URL instead of starting another.
- **Canvas Actions drawer.** Per device: screenshot, recording (up to
  180 s), install from `--install-root` folders only, launch, open link, app
  language, a captures gallery in `~/Downloads/Autonom/<device>/` (200 files
  or 2 GB per device, oldest deleted with a notice), the command log and
  tool health.
- **Mobile Canvas Tools drawer.** A Tools button in the Canvas toolbar opens
  a drawer with five tabs for the Canvas's own target. It takes the
  inspector's column on a desktop-width page (the two are never open
  together) and is a full-width sheet at phone width; keyboard tabs, light
  and dark. App: the app id (from the session on this target or the
  best-known app, editable); Android lists the app's requested runtime
  permissions with their granted state and grants, revokes or resets one,
  iOS grants, revokes or resets a privacy service and says it cannot read the
  state back; location by latitude and longitude or a preset, with an honest
  Android read-back (delivered, or requested only until an app subscribes),
  Clear on iOS only (the emulator has no reset). Simulate: push (iOS),
  biometrics, battery, network online/offline (Android) and appearance, only
  what the platform supports. Network: status, start after a confirmation
  that names the MITM effect, attach, detach, stop, a live request list with
  host, method, status and mocked filters, redacted previews only, and Mock
  this; it needs an Autonom session on this target and never starts one.
  Mocks: list with hit counts, add, edit, enable, disable, remove and clear
  after a confirmation, with the note that mocks apply to every Autonom
  session on this Mac. Logs: the live device log, optionally for one
  package, with level and text filters, pause, clear and at most 2000 rows
  (on iOS only when the session on this Simulator has `--log-stream`).
- **Canvas tools routes.** `POST /tools/call`, `GET /tools/logs` and
  `POST /tools/logs` behind the Canvas authorization and CSRF, served by a
  separate NDJSON tools process (`scripts/autonom_canvas_tools.py`) and one
  `logs follow --source device` child per Canvas (2000 lines / 1 MiB ring,
  stopped 60 s after the last read, on close and at Canvas stop; an optional
  `match` text keeps only the lines holding it, at the source). Device
  changes follow the handoff rule (403 `control_refused`), a call waits at
  most 60 s (504 `timeout`), a gone tools process answers 502
  `tools_unavailable` and is restarted at most once per 10 s, and input and
  the stream never wait for it. Every change is journaled as `canvas <op>`
  with its origin, without mock bodies, push payloads or log text. `/status`
  adds `tools`.
- **Live check** `tests/live/canvas_tools_live.mjs` drives the real Canvas
  `/tools` routes on a test emulator or Simulator with a temporary
  `AUTONOM_HOME`, checks each panel's device effect, restores what it changed,
  and with `--ui` checks the drawer in headless Chromium at 1440x900 and
  390x844, light and dark.

### Changed
- `autonom canvas serve` with no target or device flag now starts a workspace
  Canvas instead of picking the session's target or the only ready device.
  Pass `--serial`, `--udid`, `--target` or one `--device` for the
  single-device Canvas, which is unchanged (same node command line, page,
  routes and process owner).

## [0.34.0] - 2026-10-06

### Added
- **iOS Canvas volume buttons.** On the idb transport the dock's Volume down
  and Volume up (and `{"t":"system","op":"volume-up"|"volume-down"}`) press
  the Simulator's own VOLUME_DOWN and VOLUME_UP buttons; the Mac's volume is
  untouched. The journal bridge maps `KEYCODE_VOLUME_UP`/`KEYCODE_VOLUME_DOWN`
  to them for iOS and presses them with `idb ui button` (the `ui` key path
  takes only the buttons every iOS input backend has), and HTTP `POST /key`
  now accepts both names on either platform.
- **iOS Canvas clipboard.** On the Simulator's own Mac, `clipboard-get` reads
  the Simulator clipboard (`xcrun simctl pbpaste <udid>`; empty answers no
  text) and `paste` sets it (`xcrun simctl pbcopy <udid>`) at its place in the
  input order, then types the text when it fits idb's text path: plain ASCII
  (printable characters and newline) of at most 300 bytes. Other text is only
  set, and the reply says to touch and hold a text field and choose Paste,
  since Cmd+V through idb does not paste text set from the Mac. The page
  sends a paste, and text longer than 300 bytes or not plain ASCII, as a paste
  when the `state` message says `clipboard: true`. Clipboard text is never
  logged or journaled (one `paste` record with its length). A Canvas not
  running on macOS refuses both with a message and runs no simctl command.
- **iOS Canvas pinch.** A second pointer of the same connection, or the
  page's Ctrl/Alt-drag (now also on iOS), makes a pinch that is sent once,
  when either pointer lifts, as idb's canned HIDPinch: center at the midpoint
  where the pointers started, radius half their start distance, scale end
  distance / start distance, and the time they took, at most 2 s. idb 1.6.4
  has no live second finger, so nothing moves until the release and there is
  no two-finger pan or rotate. The page's mirrored finger comes first, so a
  Ctrl/Alt pinch sends no touch down or up at all; two real fingers that land
  one after the other tap at the first one's spot before the pinch, since
  every single finger is live. One `gesture` record with `pointers: 2`. A
  pointer from another connection, or a third one, is still refused. The idb
  client gains `encodeHidEvent({ pinch })` (HIDEvent field 4) and
  `IdbHidStream.pinch()`.
- **Live check `controls`.** `tests/live/canvas_ios_live.mjs --case controls`
  presses Volume up and down through the control socket and reads the
  Simulator's `sim_volume` rise and return, pastes `autonom-clip-test` and
  reads it back, and sends a mirrored pinch then a tap, checking the journal.
- **Android Canvas stream size follows the encoder.** Without `--max-size`,
  the scrcpy transport runs the pushed scrcpy-server once per device with
  `list_encoders=true` (at most 3 s, the answer kept for restarts) before its
  first stream: a device with only software H.264 encoders (every emulator)
  streams at most 2048 on the longer side, one with a hardware H.264 encoder
  (phones) streams native size, and a list that fails or says neither keeps
  1280. `--max-size N` still wins and no probe runs; `--max-size 0` (also in
  `autonom canvas serve`) is native size, and the screenrecord stream reads
  it as 4096 wide. The Canvas prints the chosen size, `/status` `scrcpy`
  reports `max_size`, `max_size_source`, `encoder` and `encoder_name`, and
  the Android `state` message carries `max_size` and `encoder` of the
  transport in use (after a fallback to screenrecord its width, with the new
  `/status` `screenrecord_max_size`; `scrcpy` then names no size). On the API 36
  emulator (`-gpu host -cores 8`) 2048 (912x2048) gives about 58 fps, 0.981
  SSIM against a native screenshot and about 30% less host CPU than native;
  the live bench presented a median of 57 fps at the new default. The live
  check `tests/live/canvas_scrcpy_live.mjs` gains `--max-size` and records
  the chosen size and encoder in its bench report. The performance notes
  replace the 52-54 fps native figure with the measured table.

### Fixed
- **An empty Canvas number flag is refused.** `--max-size ""` (and any other
  integer flag of the canvas server given an empty value) was read as 0; it
  is now an error, since 0 means native size.
- **A Canvas page that fell behind always gets the current pause and owner
  state.** A page more than 64 KiB behind skips state messages and was caught
  up only when its socket emptied, or before a video packet if it was by then
  under 64 KiB again. A page on a slow link whose backlog never emptied could
  keep showing an old state (for example "paused" after input resumed). It
  now gets the current state ahead of the next video packet or control reply
  it is sent, whatever its backlog, and states are skipped only while the
  socket owes a drain event, so a socket with a higher high-water mark than
  Node's default still catches up. The journal flood test's waits now run on
  while the Canvas makes progress and report which client fell behind.

## [0.33.0] - 2026-10-05

### Added
- **iOS Canvas at 60 fps (idb transport).** On an iOS Simulator `canvas serve
  --transport auto` now streams the Simulator's own H.264 at up to 60 fps and
  full resolution into the WebCodecs page when idb_companion is found
  (`--idb-companion PATH`, the new `AUTONOM_IDB_COMPANION_BIN`, or `PATH`;
  `AUTONOM_IDB_COMPANION` keeps its meaning, the remote companion of idb
  calls, and is never read by the Canvas; `--transport idb` requires a
  usable binary and refuses with `tool_missing`, `capability: "canvas.idb"`,
  from the CLI and from the canvas server alike). The Canvas starts and owns one companion on
  a private socket, shares its one stream with every tab (a late tab starts
  at the cached key frame; a key frame every 2 s, forced by Stop and Start
  only when one does not come), always ends a stream with Stop, restarts the
  companion after a stream ends without one (also when a forced restart's
  Stop is not written or not answered, before any new Start, so two encoders
  never run), restarts the stream when the
  Simulator boots again, and stops 15 s after the last page. The page shows
  the decoded frames in order, one per screen refresh with at most two
  waiting, so a frame that arrives together with the next one is no longer
  lost (Android does the same, see Changed). The page turns
  the portrait picture for the Simulator's orientation (`orientation` and
  `rotation` in `state` and `/status` `idb`). Input on `/ws/control` is live:
  one finger over the companion's HID stream (a second pointer is refused),
  the wheel as a short drag that never taps (it starts inside the screen and
  always moves past the tap slop), Home and Power as Home and Lock, and text
  through the action bridge, all in one ordered queue, so input sent after
  text waits until it is typed, under the same authentication and handoff
  rules as Android (pause and takeover are checked again when each queued
  item runs); a finger or button held down when the companion is lost is
  lifted through the next companion; each
  completed action is one journal record with `transport:
  idb`. Without idb_companion, or when the stream cannot start, the Canvas
  falls back to screenshots and `/status` `fallback_reason` says why.
  `tests/live/canvas_ios_live.mjs` measures decoded, dropped, presented and
  distinct-frame fps in headed Chromium (a static control window, then
  Settings flung for 10 s), frame intervals, host load, SSIM outside the
  screen's rounded corners and camera cutout, sharing and input on a test
  Simulator.

### Changed
- **Android Canvas at 60 fps.** The scrcpy page now shows decoded frames in
  order like the iOS page: at most two wait, one is drawn per screen refresh,
  and only a third waiting frame is dropped (keeping only the newest lost
  10-20% of frames). The default `--bit-rate` is 12 Mbit/s instead of 8
  (scrcpy, idb and screenrecord), so a frame at 60 fps gets about 90% of the
  bits it had at about 36 fps and 8 Mbit/s (8 Mbit/s would leave 60%). The `bench` case of
  `tests/live/canvas_scrcpy_live.mjs` now drives the finger from a 16 ms
  timer, measures in headed off-screen Chromium through Playwright
  (`--headless`, `--playwright`, `--seconds`), and reports device-produced,
  received, decoded, presented and distinct fps per second, latency and host
  load; it passes on a presented median of at least 55 fps with a distinct
  median of at least 45. On the API 36 test emulator (`-gpu host -cores 8
  -memory 4096`, 570x1280 video) it measured 59.4 device, 58.9 decoded, 59
  presented and 59 distinct fps, none dropped, and 99 ms median (117 ms p95)
  from touch to picture.

### Fixed
- **iOS Canvas shows the screen on Xcode 27.** Since Xcode 27, `simctl io
  screenshot -` writes a file named `-` in the working directory instead of
  PNG on stdout, so the iOS Canvas sent no frames and left a stray `-` file.
  The Canvas now captures into a private temporary file and removes it.
- **iOS Canvas can press Home.** The page's Home and Power buttons sent
  Android key names that iOS refuses, so the iOS page hid its buttons and a
  Simulator had no Home from the Canvas. The bridge now presses the
  Simulator's Home and Lock buttons for them, and the iOS page shows Home and
  Power; the Android-only buttons stay hidden.

## [0.32.0] - 2026-10-04

### Added
- **Mobile Canvas display presets (Android)** — the Canvas switches its
  target's screen size and density live, with `wm size` and `wm density` on
  its own serial, while the emulator, the Canvas, its device server and open
  pages keep running: `small` (Small phone, 720x1280 @ 320), `pixel-11`
  (Pixel 11, 1080x2424 @ 420), `pixel-fold` (Pixel Fold open, 2208x1840 @
  420), `tablet` (Tablet, 2560x1600 @ 320) and `default` (the device's own).
  A person picks one from the Size menu in the page toolbar; an agent sends
  `{"t":"display","preset":...}` on `/ws/control` or `POST /display`, under
  the same authentication and handoff rules as input. An unknown preset, iOS,
  a paused Canvas or another owner is refused without running any `wm`
  command; changes run one at a time, a newer waiting request supersedes the
  older one, and held fingers and keys are lifted first. scrcpy follows the
  new size without a restart, screenrecord restarts its capture. `/status`
  `display` and the `state` message gain `preset`, `density` and `presets`,
  read from the device at most every 2 s; each change is one `ui display`
  journal record. When it stops on SIGINT, SIGTERM or SIGHUP, the Canvas puts
  back the size and density it found before its first change (a Canvas killed
  with SIGKILL cannot; the skill gives the `wm size reset` / `wm density
  reset` commands). The page itself is rebuilt to an Apple-style layout: a
  slim toolbar, the device in a frame that follows the video, a floating pill
  of device buttons and an inspector, light and dark themes, and a phone
  layout with 44 px targets; element ids and `window.autonomCanvas` are kept.
  Compatibility notes are in `docs/COMPATIBILITY.md`.
- **iOS UI recovery through an optional XCUITest backend.** A new
  `--ui-backend auto|idb|xcuitest` (also `AUTONOM_UI_BACKEND`, and stored by
  `session start --ui-backend`) chooses who serves the iOS tree and input.
  `auto` (the default) keeps idb, with `--ios-hid auto|idb|axe` routing its
  input exactly as before; only when an app session's idb tree is empty, has
  no usable root frame, or fails does it switch to the bundled targetless
  UI-test runner (`native/ios`), and it records `fallback_reason`
  (`empty_accessibility_tree`, `invalid_accessibility_geometry`, or the idb
  error code). The runner serves tree, find, selector and coordinate taps
  (by element reference when the node came from its own tree), long press,
  swipe, text and Home through a nonce-bound mailbox in the Simulator
  container; it needs full Xcode, builds on first use (cached by source and
  Xcode version; builds with Xcode 27), exits after five idle minutes, is
  registered to the session with a process signature, and is stopped by
  `session stop`. Every runner input is sent once: a lost answer is
  `ui_action_uncertain`, never repeated and never re-sent through idb or AXe.
  iOS results and flow events carry `ui_backend`, `input_backend`,
  `fallback_reason` and `geometry` when a UI read or input measured them, and
  the input verbs report `backend: xcuitest`.
- **Screen geometry is validated, not guessed** — a zero or missing root
  frame is no longer a screen and child extents are no longer taken as its
  size; Autonom then measures Simulator points from the device type's screen
  scale (`capabilities.plist` on Xcode 27, `profile.plist` before) checked
  against a fresh screenshot's pixels and orientation. While the XCUITest
  runner serves the session, an input whose screen size cannot be established
  is refused before dispatch with `display_geometry_unavailable`; the idb/AXe
  route still sends it unguarded, as before.
- **`--session-id` on every device verb** — binds one invocation to a
  session without moving the current pointer. A stopped session is accepted
  only by read-only verbs (`journal`, `shots`, `logs`, `report` except
  `report serve`, `session show|outputs`; others answer `session_stopped`;
  its journal and `session.json` never change after the stop), another
  target's flags
  answer `session_target_mismatch`, and `session start` refuses it. `session
  stop` is journaled after teardown. Journal appends allocate sequence numbers
  under a file lock.
- **Measured UI readiness** — `capabilities --probe` reads the current UI
  once; a UI read in the last minute refines the installed-tooling view of
  `ui.accessibility` (a degraded tree and its reason), and while the runner
  serves a session `ui.input` is the runner's. Flows that require
  `ui.accessibility` or `ui.input` on iOS measure once in preflight.
- New additive error codes: `session_stopped`, `session_target_mismatch`,
  `display_geometry_unavailable`, `ui_action_uncertain`, `app_id_required`,
  `ui_bridge_in_use`, `xcuitest_unavailable`, `xcuitest_build_failed`,
  `xcuitest_start_failed`, `xcuitest_timeout`, `xcuitest_failed`,
  `stale_ui_element`, `no_focused_field`.
- `tests/live/ios_ui_recovery_live.py`, the live check of the runner on an
  isolated simulator. The release archive now carries `native/` and
  `examples/`.
- The live check now also drives text entry, long press, swipe and Home
  through the runner in Settings, each with its own pass/fail field and an
  observed outcome (the field's value, the text edit menu, newly revealed
  rows, Settings leaving the runner's tree); of the typed text only its
  length reaches the evidence. Its `ok` also requires the simulator to end in
  the state it started in and the expected Xcode major version
  (`--expect-xcode-major`, default 27). The idb baseline now runs first, on
  the fresh boot.

### Fixed
- **A runner request racing `session stop` no longer starts a runner after
  the stop (#31).** `session stop` now writes `stopping_at` on the session
  record, atomically and under the record lock, before its first teardown
  step. A runner request refuses a stopping or stopped session with
  `session_stopped` when it starts, again under the Simulator's request
  lock, and once more right before it would launch a new runner (after the
  build, which takes at least a second); the checks read the session's own
  `session.json`, so a stop that already removed the current pointer is
  seen too. A stop that aborts before the session is stopped (a failed
  accessibility restore keeps the pointer) withdraws only its own owner token
  (`stopping_tokens`): the mark stays while another `session stop` is still
  tearing down, and once none is left the session stays usable.
  `session.save` keeps whatever mark the file holds, so a
  command holding an older copy neither drops nor revives it. Records from
  earlier versions have no mark and behave as before. Closes #31: the window
  in which a request could pass both checks and start a runner registered to
  a stopped session is gone, so that runner no longer waits out its
  5-minute idle timeout or needs `autonom cleanup`.
- An unanswered runner tap under `--ui-backend auto`, in an invocation that
  follows the session's persisted runner observation, is covered by a
  regression: one runner request, `ui_action_uncertain`, nothing through idb
  or AXe.
- **Canvas Upgrade fallback accepts a zero `Content-Length` (#20).** On Node
  versions that ignore `shouldUpgradeCallback`, a bodiless request with an
  `Upgrade` header and `Content-Length: 00` got a 400. Any run of zeros now
  means no body; a signed, empty or non-numeric length is still refused.
- Steadier Canvas tests on busy CI runners (#22): the input tests allow up
  to 10 s (was 3-5 s) for multi-step device exchanges such as clipboard
  holds, the journal flood test gives a lagging client up to 10 s to catch
  up, and state messages serialize the presets list once.

## [0.31.2] - 2026-10-03

### Fixed
- Redraw the plugin's directory icon as a rounded chip with transparent
  corners and the glyph centred at 76% fill, so it fills its tile and reads as
  an app icon on dark and light listings instead of a small mark in a white
  box. The file shrinks from 770 KB to 88 KB.
- Rename the scrcpy version pattern constant in `scrcpy-lib.mjs` from
  `VERSION_TOKEN` to `VERSION_NUMBER`. It matches version numbers, not
  credentials, and the directory scanner read the old name as a credential
  read. No behaviour change.

## [0.31.1] - 2026-10-03

### Fixed
- Declare the compact app-and-orbit PNG as the plugin's directory icon so it
  appears on the first public listing submission.
- Add documentation, support, and privacy links to the directory manifest.

## [0.31.0] - 2026-10-03

Deterministic capture state and a repair hand-off: the noise that makes two
captures of one screen differ is pinned before a capture.

Then a hardening pass: every feature exercised again on emulators and
simulators and against fakes, with a regression test for each defect found.
It brings AXe as an iOS input backend for Xcode 27 (where an older idb
companion can no longer inject touches), agent ergonomics
(`ui wait --settled`, an outline tree, ranked repair candidates,
did-you-mean hints), honest `verified` read-backs on every simulator control,
and stricter secret hygiene on device input, the journal, captured URLs, and
approvals.

Then fixes for Flutter apps on an Android emulator and an iOS
simulator: off-screen nodes, iOS logs of a Flutter `Runner`, process
ownership, attachment evidence, flows, and metrics, each with a regression
test against the fakes. The non-additive changes are listed in
`docs/COMPATIBILITY.md`.

Then the Mobile Canvas scrcpy transport: on Android the Canvas streams the
device's own H.264 from scrcpy-server 4.1 into a WebCodecs page and sends
touch, wheel, keys, text and the clipboard to the device as they happen,
without ffmpeg and without an npm dependency. Its compatibility notes are in
`docs/COMPATIBILITY.md` too.

### Added
- **Transparent Android network capture, no app change** — the fix for
  Flutter apps, whose requests were not captured: `dart:io` ignores
  Android's global `http_proxy` and apps targeting API 24+ do not trust
  user-store CAs, so the device-proxy + user-CA path saw nothing. Now
  `devices boot --avd X --http-proxy HOST:PORT` launches the emulator routed
  through the proxy at the network level (a launch-time flag; it cannot be
  applied to a running emulator), and `network attach --system-ca` installs
  the MITM CA into the SYSTEM trust store of a rooted `google_apis` emulator —
  reversibly (a tmpfs over the store plus a bind into each zygote mount
  namespace, cleared by a reboot) and API-aware (the APEX conscrypt store with
  the `nsenter` bind on API≥34, `/system/etc/security/cacerts` below). The
  install is verified from the zygote mount namespace, not a plain `adb shell`,
  and the real result rides on `system_ca.verified` / `checked_via`; a failed
  verify is a non-fatal `system_ca_unverified` warning, not a false success.
  Because the emulator is routed through the proxy at launch, every flow on the
  proxy is counted as the device's (all arrive from `127.0.0.1` by design; a
  host process using the port would be counted too, acceptable on a dedicated
  test host): `network status` answers `attached: true`, `evidence:
  transparent_proxy`, `unattributed_flow_count: 0`, and `network requests` lists
  all flows. That holds only while the process registry still shows the
  emulator booted routed through the proxy; after `devices shutdown` or an
  unrouted reboot, status answers `attached: false`, `evidence:
  transparent_route_gone` (unless a guest-network `10.0.2.x` flow still proves
  attachment), and loopback flows are unattributed again.
  `--system-ca` is refused (`reason: app_proxy_attached`) while an app-proxy
  attach is active, so the device's saved proxy is never lost; `network detach`
  first. The session records
  `capture_mode: "transparent"`; `network status` also reports the installed
  `system_ca`. It refuses cleanly — `unsupported_capability` with a `capability`
  extra — on a non-rootable / Play image (`network.system_ca`) or when the
  emulator was not booted proxy-routed (`network.transparent_capture`, with a
  hint to reboot). Verified live on API ≥ 34 (APEX conscrypt); the API < 34
  `/system/etc/security/cacerts` remount is implemented but not yet
  device-verified. The device-proxy + user-CA path stays as the fallback for
  non-rootable devices, now marked `capture_mode: "app_proxy"`, with the honest
  warning that Flutter and pinned traffic are not captured that way. A recorded
  flow's `host` is now the requested name (mitmproxy's `pretty_host`: Host
  header / `:authority`) instead of the CONNECT target, which is an IP under
  `-http-proxy`; host-based mocks match on the same name, so `network requests
  list --host` and `network mock add --host` work in transparent mode. The IP
  stays available as an additive `server_ip`.
- **`autonom tour`** — the guided first run: what the harness has (verb
  families), the usual workflow, an inventory of this Mac's emulators and
  simulators, and an offer to boot one, own a session, and walk three
  screens into the Settings app (Android: Network & internet → Internet;
  iOS: General → About) with a screenshot, UI hierarchy and device log at
  every step, an HTML/JUnit report, an integrity bundle, and a written
  account (`tour.md`). `--run` performs it (a TTY is asked first, in
  English), `--human` prints the Markdown instead of JSON, `--flow` walks
  your own flow, `--shutdown` powers off what the tour booted. The walk is an
  ordinary Flow v1 file under `scripts/autonom_lib/tours/`, run with evidence
  mode `always`: before/after frames, hierarchy, and logs stay attached to
  the action that produced them, so a click is one report step rather than a
  click followed by a duplicate screenshot step, and every tap or back is
  followed by an assertion that the screen it left is gone. `--run` refuses
  while a session is active (`session_already_active`), refuses an unknown
  `--avd`, a platform/target mismatch, and several candidates without a
  target (listing them), and on iOS checks that the tree and input backends
  are ready (idb, or AXe for input) before it boots anything. Whatever
  fails after boot — a flow failure, an exception, Ctrl-C — the tour's
  session is stopped and `--shutdown` is honoured. Reports are written
  `0600` and the Next hints are commands that work once the tour is over.
- **`simulator status-bar pin`** on both platforms: full battery and
  signal, no notification icons, and the real ticking clock, so a
  before/after screenshot diff shows only what the app changed. iOS uses
  `simctl status_bar override` (no `--time` unless `time=9:41` is given).
  Android defaults to a *live* mode — battery through `dumpsys battery`,
  cellular bars through the emulator console, notification icons through
  `cmd statusbar send-disable-flag` — because SystemUI demo mode freezes
  the clock at the moment it is entered (measured: 73 s later the bar still
  showed the entry minute). `hhmm=0941`, `wifi=`, `mobile=`, `datatype=`, or
  `mode=demo` switch to demo mode knowingly; `override` always uses it.
  `clear` undoes both modes. A SystemUI without the disable flag is reported
  with `status_bar_notification_icons_unsupported` rather than assumed.
- **`simulator keyboard pin|reset|show`** (iOS): autocorrect, prediction, and
  auto-capitalisation off and the locale set, written with `plistlib` into
  the shut-down simulator's preference store and read back for `verified`.
  `pin` snapshots the values it replaces under
  `$AUTONOM_HOME/simulator-prefs/<udid>.json` and `reset` restores them
  (a region-override locale such as `en_US@rg=gbzzzz` survives a pin/reset
  round trip); without a snapshot, `reset` deletes the owned keys.
  `reboot=true` cycles a booted device; a booted one without it is refused
  with the new `simulator_must_be_shutdown`; a device with no data directory
  with `simulator_data_not_found`. Android refuses with
  `unsupported_capability` because the settings live inside Gboard.
  `AUTONOM_CORESIMULATOR_DEVICES` relocates the Devices directory.
- **Flow repair brief:** a test failure in `flow run` carries `repair` — the
  `--until-step` prefix replay, `ui tree`, the old selector as a widened
  `ui find … --mode contains --all`, a labelled screenshot, and the
  re-verification commands, plus advice keyed by the error code and the
  events path as evidence. Definition/infrastructure failures get none.
- `screenshot`, `shots show`, and the shot index report `width`/`height`
  from the PNG header, so an agent knows the capture's coordinate space.
- `devices` adds `avd_profiles` (hardware profile, screen size and density,
  API level, ABI from each AVD's ini files; nulls when unreadable) and names
  the `avd` a running emulator booted from via its console.
- `doctor` reports every active `AUTONOM_*` override under `overrides` and
  warns with `override_path_missing` when a binary override points at
  nothing — the stale-environment trap that made a present tool read as
  missing.

- **Device sweep fixes (every verb exercised on a real emulator and
  simulator, 2026-09-02):**
  - Argument errors are one JSON envelope with `error_code: usage_error`
    and the usage line in `hint`, at every parser level — never argparse
    prose (an unknown verb, `ui tap --all`, `session launch --arg --es`).
  - `simulator biometric` on iOS works: `xcrun simctl` has no `biometric`
    subcommand (it had never worked); enroll/unenroll/match/nonmatch now
    post the Simulator's Darwin notifications through `simctl spawn
    notifyutil`.
  - `ui type` warns `no_focused_field` when nothing on screen reports
    keyboard focus, and the flow `inputText` command polls for a focused
    node (up to `timeoutMs`) and fails with `flow_no_focused_field`
    instead of typing into nothing and passing. `requireFocus: false` opts
    out.
  - idb verbs that die with a companion "Connection refused" prune stale
    companion registrations (`idb list-targets`) and retry once — the
    failure mode that took every idb verb down for the rest of a session.
  - `file ls`/`file pull` on a release or system app refuse with
    `app_not_debuggable` instead of listing run-as's complaint as a file.
  - `ui tap` with neither a selector nor coordinates refuses with
    `selector_required` instead of `ambiguous_selector: matched 78 nodes`.
  - `capabilities` no longer needs a session: with `--serial`/`--udid` (or a
    sole ready target) it snapshots that target.
  - `doctor` warns `device_attached_to_foreign_proxy` for a running
    emulator whose global proxy points at another session's live proxy —
    the one case `device_may_be_left_attached` cannot see because the proxy
    is alive.
  - `ui tree` reports `truncated` when `--max-nodes` cut the list and
    `screen` (the bounds' coordinate space) for live trees; the
    `coordinate_space_mismatch` hint is per platform.
  - `flow run --dry-run` lists `planned` steps; flow error messages and the
    repair brief show resolved env values (`text: bluetooth`, not
    `text: ${QUERY}`) unless a secret is involved.
  - `location set` on the Android emulator says `delivery:
    on_subscription`: the fix reaches the location manager only once an app
    subscribes, so `location get` cannot confirm it.
  - Flow `launchApp` starts the app fresh (launcher activity on a cleared
    task on Android, terminate-then-launch on iOS); `resume: true` keeps the
    old resume-where-it-was behaviour. `session launch --fresh` does the
    same from the CLI. Measured cause: a resumed task put a flow's first
    selector on a subscreen or, with Android Settings, in another package's
    search activity that `stopApp` never touches.
  - `teach approve --run` performs the required consecutive replays itself
    instead of only counting past ones.
  - `flow export --format maestro` exports a timed `assertVisible` /
    `assertNotVisible` as `extendedWaitUntil` with the timeout instead of
    refusing.
  - `location get` on Android reports `requested` and `delivered` against
    the fix this session set, so a Googleplex answer after `location set`
    reads as "not delivered yet", not as a broken set.
  - A UIAutomator dump cut short by a screen transition is retried once and
    then refused as `backend_failed`; any remaining bare `ValueError` in a
    verb answers with `error_code: invalid_value` instead of no code at all.
  - `metrics snapshot` on Android reads the app's CPU line even when
    `dumpsys cpuinfo` prefixes the percentage with a sign (` +0% pid/app`),
    which an API-37 emulator does; it used to report `cpu_unavailable`.
  - `file ls` on iOS names a system app's missing data container
    (`app_not_installed`, simctl's literal `(null)`) and a missing path
    inside a real container, instead of listing nothing.
  - `doctor` no longer reports a live proxy owned by another session as an
    orphan *and* as foreign at the same time.
  - `record stop` with nothing recording answers `was_recording: false`
    with `path: null` instead of a phantom `latest.mp4`; `devices shutdown`
    on a stopped simulator reports `already_stopped`; `network requests
    list --mocked` is a bare flag; the xctrace "not supported on this
    platform" failure says to use a physical device.

- **AXe as the iOS input backend.** Xcode 27 moved `SimulatorKit.framework`
  to `Contents/SharedFrameworks`, and an idb companion built before that
  still looks in `Library/PrivateFrameworks`, so every touch fails while the
  accessibility tree keeps working. `ui tap`, `ui swipe`, `ui type`,
  `ui key`, and the flow `longPressOn`/`doubleTapOn` commands can now go
  through [AXe](https://github.com/cameroncooke/AXe)
  (`brew install cameroncooke/axe/axe`): `--ios-hid axe` /
  `AUTONOM_IOS_HID=axe` forces it, the default `auto` uses idb and switches
  to AXe only when idb's HID is known broken and AXe is installed, and
  `idb` pins idb with no fallback. `--axe PATH` / `AUTONOM_AXE` names the
  binary. The tree stays on idb. Typed text reaches AXe through stdin, so a
  leading dash is never read as a flag. Every `ui` input payload names its
  `backend` (`adb`, `idb`, or `axe`).
- **`doctor` understands Xcode 27:** it reports where SimulatorKit is, the
  `idb_companion` build, and whether AXe is installed, and splits iOS
  readiness into `capabilities.ios_tree` and `capabilities.ios_hid`. A
  companion that cannot load SimulatorKit marks HID not ready with the fix
  (`brew update && brew upgrade idb-companion`, or install AXe) in the
  warning; an invalid `AUTONOM_IOS_HID` is warned. An idb failure that says
  SimulatorKit is required for HID surfaces as the new
  `ios_hid_framework_missing` with the same fix.
- **`simulator animations pin|reset|show`** (Android): the window,
  transition, and animator scales to 0 so a capture never lands mid-animation;
  `pin` snapshots what it replaces and `reset` restores it (a scale that was
  unset is deleted again). iOS has no host-level switch and refuses with
  `unsupported_capability`.
- **`ui wait --settled`** polls the tree until two consecutive snapshots
  match for `--quiet-ms` (default 500), bounded by `--timeout-ms`; it
  reports `settled`, `snapshots`, `changes`, and `elapsed_ms`, and exits 1
  with a `screen_not_settled` warning when the screen never held still.
- **`ui tree --format outline`** prints one indented line per node instead
  of the nodes array, and `--interactable` keeps only nodes an agent can act
  on (buttons, fields, switches, …).
- A `ui find`/`ui tap` `--text` miss whose value matches a node's `desc`
  says so (`label_is_in_desc` warning, a `--desc` hint): the visible label
  lives in `desc` on iOS, and in the content-description of Flutter (and
  image button) labels on Android.
- **Repair `candidates`:** when the failing step's hierarchy was captured,
  the repair brief ranks up to five on-screen nodes by similarity to the
  failed selector, each with a ready Flow `selector` (and the `index` that
  picks it when a label is shared) and the `ui find` query that confirms it;
  for `ambiguous_selector` it lists every match with its distinguishing
  fields. The flow is never rewritten.
- **Did-you-mean hints:** an unknown flow command, argument, selector
  field, or match mode names its closest legal spelling (`Did you mean
  'tapOn'?`) ahead of the full list.
- `flow fmt --write --drop-comments` rewrites a file even though canonical
  output loses its comments; the preview reports how many would go.
- `teach approve --run` accepts `--env KEY=VALUE` and `--secret NAME` for the
  replays it performs.
- The iOS `session start --log-stream` file is filtered to the app's
  subsystem or executable (narrowed to the app by binary UUID when it is
  read) and capped on disk: `AUTONOM_IOS_LOG_MAX_MB` (default 50) with one
  rotation.
- JUnit export and `report suite` emit `errors` and an `<error>` case for a
  run that aborted on a definition or infrastructure error, and the suite
  JSON carries the matching broken and JUnit counts.
- `proof --base` selects a parent flow when only a `runFlow` child changed,
  counts untracked files as changes, lists flows that fail to load under
  `invalid_flows` instead of skipping them, marks a pass that leaves changed
  files uncovered as `partial`, and prints repo-relative paths.
- `atlas update --app-id X` ingests only screens whose foreground package
  is X (no edge spans a foreign screen) and records `last_seen` from the
  observation time; `atlas diff` refuses a file that is not an atlas.
- Android `permissions grant|revoke` accept short names (`camera`,
  `location` for the whole group) mapped to `android.permission.*`;
  `permissions reset` reports `scope` and the `revoked` list.
- Emulators started by `devices boot` are registered as harness-owned, so
  `doctor` no longer lists a running one as an orphan, and `devices
  shutdown` releases the entry.
- A failed `session start --install/--launch` rolls the new session back and
  names it in `session_rolled_back`.
- Every `simulator` control reports `verification` (`read_back`,
  `mismatch`, `unavailable`, `unsupported`) next to `verified`; an
  Android live status-bar pin carries a `signal_unstable` warning because
  the emulator's signal cannot be read back.
- `network status` adds `attach_state` (`automated`, `manual`,
  `not_attached`) alongside the unchanged `attached`.
- Suite discovery reports skipped non-flow YAML files as a
  `flow_files_skipped` warning with the reason, and `flow run` warnings reach
  the run summary.
- `AUTONOM_IDB_STATE_FILE` points at the idb client's companion registry.
- `session launch --fresh --activity C` starts that activity on a cleared
  task.
- **Flow `waitForSettled`** (declared `since` 0.31.0): polls the UI tree
  until it holds still — the engine of `ui wait --settled` — with
  `timeoutMs` (default 5000) and `quietMs` (default 500, capped at
  `timeoutMs`); it never fails the flow, and a tree still moving at the
  deadline is `settled: false` plus a `screen_not_settled` run warning.
  Maestro's `waitForAnimationToEnd` imports as it and it exports as that.
- `open <url>` on Android sends the VIEW intent with `am start -W` and
  reports `handled_by` — the activity that took the URL — plus the launch
  report; a URL that opened the system chooser warns `url_opened_chooser`,
  one nothing took `url_not_handled`. iOS answers `handled_by: "unknown"`
  (`simctl openurl` cannot say).
- `session start` reports what `--install` and `--launch` did: `installed`
  and `launched` (the app id with the iOS `pid`, or the Android `mode`,
  `component` and `am start -W` report).
- A single-file `flow run` result carries `runs: [<its run>]`, the list a
  directory run has, next to its existing keys.
- Every match `ui find` reports carries the `index` that selects it — with
  `--all` and without (null for an off-screen match no index reaches).
- `ui wait --settled` (and a flow's settle result) reports `dump_ms`, the
  slowest dump, and `stable_ms`, how long the last tree held still.
- iOS nodes carry `long_clickable` (always false: accessibility has no
  long-press trait) and `checkable` (true for toggles), so a node's key set
  is identical on both platforms again; Android nodes carry UI Automator's
  `long-clickable` and `checkable`.
- `simulator clipboard get` reads the iOS pasteboard (`simctl pbpaste`) and
  verifies it; `simulator push send` takes `app_id` from the session when it
  is left out (`app_id_source`); `capabilities` lists `simulator.keyboard`.
- Android `logs tail` and `logs follow --source device` report the
  `filter` a `--package` used (`uid`, `pid`, `none`), with
  `log_filter_degraded` when it is not the uid and
  `process_name_not_filtered` for a `com.x:remote` process name; iOS
  `logs tail` names the `executable` its predicate matched.
- `network status` reports `target_flow_count`, `unattributed_flow_count`,
  `recent_user_agents` and a `reason`, and raises `persistent_mocks_active`
  as `network start` and `doctor` do.
- `processes` lists session-owned background processes (`background`: the
  iOS log-stream writer, `canvas serve` pairs, idb companions Autonom's own
  idb calls started) and `group_remnants`; `cleanup` reports
  `skipped_unverified`, `group_remnants`, `skipped_group_remnants` with
  `unverified_skipped` / `group_remnant_left_running` warnings; `doctor`
  names every group remnant with its inspection hint.
- `session stop` reaps every registry row the session owns
  (`session_processes` in `teardown`, `process_teardown` on the record) and
  names an idb companion it did not start (`companion_left_running`) or a
  group remnant (`group_remnant_left_running`) instead of killing it.
- `session outputs` lists `metrics/` and `recordings/` artifacts
  (`followable`, `directory` for an Instruments `.trace`) with an `open` /
  `xdg-open` hint where the host has one.
- `flow create` names what it cannot compile instead of dropping it:
  `launch_args_not_compilable` (a `session launch`'s `--activity`/`--arg`/
  `--setenv`), `clear_state_not_compilable_on_ios`, `uninstall_not_compilable`,
  `open_url_not_compilable` (no scheme) and `open_url_not_recoverable`.
- `metrics snapshot` on Android adds `cpu_sampling` (how the CPU figure was
  obtained) and a `cpu_stale` warning; `metrics frames capture` warns
  `no_frames` at the top level for a window of zero HWUI frames.
- **Mobile Canvas scrcpy transport (Android)** — `canvas serve --transport
  scrcpy`, and `auto` whenever a scrcpy-server 4.1 is found, runs one
  scrcpy-server per Canvas through an `adb forward` and forwards its H.264
  packets byte for byte over the authenticated `/ws/video` WebSocket: no
  ffmpeg, no transcoding. The page decodes them with WebCodecs (codec string
  from the SPS, low-latency mode, newest frame only) and falls back to the
  multipart picture, with its reason, when the browser cannot. A late joiner
  starts at the last key frame; a client more than 4 MiB behind skips to the
  next one while the others keep streaming. `/ws/control` carries real-time
  touch (down, move, up and cancel, held fingers, up to 10 pointers,
  Ctrl/Alt-drag pinch), wheel and trackpad scroll on both axes, key down/up
  with Android meta state, Unicode text, paste, a device clipboard fetch, and
  Back, Home, App switch, Power, Volume, Wake, Notifications, Quick settings,
  Collapse and Rotate. Input after a paste through the device clipboard waits
  for the device's acknowledgement (at most 1 s) and 200 ms more, so a burst
  of text and pastes lands in the order it was sent. Keys of non-US layouts, of the AltGr and
  macOS Option layers and after a dead key type their own characters (input
  methods beyond dead keys are not covered). Rotation keeps input mapped; a
  device server that dies is restarted (1 s doubling to 10 s) while pages stay
  connected, and pages reconnect by themselves. A finger or key left down by a
  rotation or by a server that died is lifted, so none stays pressed on
  Android. The server starts with the first WebSocket client and stops 15 s
  after the last one leaves; stopping the Canvas ends it and removes the
  `adb forward`. `/status` gains `fallback_reason` and a `scrcpy` block
  (version, source, session state, size, packets, bytes, key frames,
  restarts, client counts, `journal_pending`, `journal_dropped`), and
  `window.autonomCanvas` exposes the page's counters and a `send()` for
  agents that drive the page. The WebSocket server and the scrcpy wire format
  are written by hand; the encoders are tested against scrcpy's own
  serialization test bytes.
- **scrcpy-server discovery** — `--scrcpy-server PATH` (with
  `--scrcpy-version` when the file name does not say), then
  `AUTONOM_SCRCPY_SERVER`, `SCRCPY_SERVER_PATH`, then the server an installed
  `scrcpy` ships beside itself. The first source that is set decides, and a
  broken one is reported rather than skipped. Only 4.1 is used, and Autonom
  never downloads a server. `canvas serve` gains `--scrcpy-server`,
  `--scrcpy-version`, `--max-size` and `--bit-rate`; `--transport scrcpy`
  without a usable server fails naming `canvas.scrcpy` and `brew install
  scrcpy`. `doctor` reports `optional_tools.scrcpy` (never part of
  `--strict`) and lists the two variables among its overrides;
  `scripts/bootstrap.sh` reports scrcpy as an optional tool and installs it
  with `--install --with-scrcpy`.
- **Journal for streamed input** — the Canvas bridge gains a `record`
  operation that journals an action the Canvas already performed and never
  actuates. The scrcpy path writes exactly one entry per completed gesture,
  wheel burst, key press, text entry, paste, system button and handoff change
  (`ui gesture|scroll|key|text|paste|system|control`, with its origin and
  `transport: scrcpy`), rebuilt from an allowlist so clipboard and sensitive
  text never reach it. Pointers and keys the Canvas lifts on a pause, a
  takeover, a disconnect or a server restart are journaled like released
  ones.
- `tests/live/canvas_scrcpy_live.mjs`, a live acceptance and benchmark run
  against one explicit `--serial` (cases `picture`, `bench`, `tabs`,
  `restart`, `input`, `journal`, one JSON report each in `--evidence-dir`),
  in its own temporary `AUTONOM_HOME` and never run by the gate.

### Changed
- `run_checks.sh` runs the unit suite through `tests/run_parallel.py`: one
  module per process (the slowest split per TestCase class), twice-CPU-count
  workers (`AUTONOM_TEST_JOBS`), a scratch
  `AUTONOM_HOME` each, the environment guards around every module, and the
  `tty_guard` refusing stdin in every worker. One pass replaces the serial
  suite plus its second `tty_guard` pass: about 70 s instead of 14 minutes
  on a 10-core Mac. `AUTONOM_SKIP_TTY_GUARD` is gone; CI job timeouts drop
  from 35 to 15 minutes.
- CI: pull requests run one Linux job on the minimum supported Python 3.11
  (including the `tty_guard` pass); the macOS job runs Python 3.14 on pushes to
  `main` only and skips `tty_guard` (`AUTONOM_SKIP_TTY_GUARD=1`). Local
  `run_checks.sh` is unchanged.
- `session start` refuses with the new `session_already_active` (naming the
  live session and hinting `session stop`) instead of silently replacing
  the current session and orphaning its proxy and recorders.
- `simulator` controls whitelist their actions: an unknown action (or a
  text-size category that does not exist) is `invalid_simulator_action` with
  `valid_actions`, refused before any device command. It used to surface as
  `flow_command_invalid`.
- `verified` is true only after a read-back that matches. Controls with
  nothing to read back (iOS battery, Android network and biometric, iOS
  status-bar pin, …) now answer `verified: false` with the reason in
  `verification`; an Android API without `cmd clipboard` refuses
  `clipboard set` with `unsupported_capability` (`reason:
  clipboard_unsupported`, `supported: false`) instead of a verified set.
- Android `permissions reset` revokes only the named package's granted
  runtime permissions (`pm revoke`); it used to run `pm reset-permissions`,
  which takes no package and reset every app on the device.
- `flow fmt --write` refuses with the new `comments_would_be_lost` when the
  canonical output would drop comments, leaving the file unchanged, unless
  `--drop-comments` is passed. In a directory nothing is written when any
  file would lose comments.
- `flow check` is stricter: a negative `timeoutMs`/`delayMs`/`durationMs`/
  `maxSwipes`/`chars`, a latitude or longitude out of range, an empty
  selector string, and a regex that does not compile are positioned errors
  (`timeoutMs: 0` stays legal). A UTF-8 byte-order mark is accepted.
- `flow export --format maestro` writes `launchApp resume` as
  `stopApp: false`, quotes every scalar YAML would misread, escapes an exact
  selector so it stays exact through repeated import/export, keeps regex
  selectors free of extra wrappers, refuses an `inputText` timeout and a
  postcondition instead of dropping them, and collects every refusal with its
  line rather than stopping at the first.
- `flow import` (Maestro) accepts `launchApp` `stopApp` (`true` is a fresh
  launch, `false` is `resume`) and maps text patterns back to the plainest
  Flow mode: an escape-only pattern (`Sign\ in`) becomes exact text,
  `(?i)literal` becomes `caseInsensitiveExact`, and `.*literal.*` becomes
  `contains`, so import-export-import is stable.
- `flow run --dry-run` answers top-level `status: "planned"` where it used
  to answer `"passed"` — a script that checked `status == "passed"` on a dry
  run must check `"planned"` now. The `planned` list numbers steps exactly as
  the executor does at runtime (pre-order across `runFlow` children and
  hooks), so an index read off it is a valid `--until-step`; an entry after a
  `retry`, a `while:` repeat, or a `when:` runFlow carries `index_exact:
  false` because its runtime index can shift. `--until-step` now trims the
  plan too.
- `teach approve` counts only replays whose recorded `flow_sha256` (and
  every `subflow_sha256`) equals the current bytes; `--minimum-runs` must be
  at least 1. A legacy manifest without a hash is counted by the Teach
  ledger's hash, else only when the file has not been modified since that
  run started; only those mtime-bound replays are listed as
  `legacy_unhashed` in the receipt, with a `legacy_unhashed_replays`
  warning.
- The idb stale-companion retry happens at most once and only for
  "Connection refused" — a failure that never delivered the action — and,
  when the companion registry is readable, only if pruning actually removed
  an entry. A reset connection is never retried, so a tap or typed string
  is never sent twice.
- `doctor --strict` that fails now answers `ok: false` with
  `strict_failures`, not only exit 1; a probe that times out on a slow
  device is a warning naming the target instead of an aborted doctor.
- Boolean flags (`--clickable`, `--enabled`, …) accept only
  true/false/1/0/yes/no; a selector plus coordinates on `ui tap`, or half a
  coordinate pair, is a `usage_error`.
- `network mock add` without `--url`/`--match` is `selector_required`; a
  body that looks like JSON must parse, `--status` must be 100..599, and a
  `--header` without `Name: value` is refused.
- On iOS `network attach` adds `attach_state: manual` next to the unchanged
  `attached: "unknown"`; the manual steps now describe the host Mac's system
  proxy, since the Simulator has no Wi-Fi proxy pane.
  `network status` keeps its `attached` value types.
- A malformed regular expression anywhere (`logs tail --grep`,
  `ui find --mode regex`) is `invalid_value` before the device is touched;
  `logs follow --grep` keeps answering `backend_failed` for compatibility.
- Flags that have no effect on the target platform (`--activity` on iOS,
  iOS-only launch flags or `session clear --strategy` on Android,
  `--log-stream` on Android) produce a `flag_ignored_on_platform` warning
  instead of being dropped silently.
- `simulator status-bar override` on Android now enters demo mode explicitly
  and accepts `battery`, `plugged`, `wifi`, `wifi_level`, `mobile`,
  `mobile_level`, `datatype`, and `notifications` alongside `hhmm`; an unknown
  key is refused before anything is broadcast.
- The fake `simctl` now moves a device to `Shutdown` on `shutdown`, so a
  shutdown/write/boot sequence is proven by the device list.
- **`ui tap` and `ui find` resolve on-screen matches first.** Duplicates and
  `--index` are counted among the matches that can be on screen — exactly
  as a flow counts — and every match only when none is; `ui find` without
  `--all` answers the node `ui tap` would act on. On iOS an off-screen copy
  (Flutter's scroll cache) had made a selector unique on Android
  `ambiguous_selector`, and `--index` picked another node than the flow did.
- `ui find --all` lists on-screen matches first (tree order), then the
  off-screen ones, so position *i* is what `--index i` selects.
- **Android resume launch uses `am start -W`** on the launcher activity with
  the launcher's own intent flags (`0x10200000`) instead of `monkey`, whose
  freeze/thaw reset a pinned orientation; `monkey` remains only for a
  package without a resolvable launcher activity. `session launch` reports
  `component` and the `launch` report; an explicit `--activity` resume waits
  too (`-W`).
- **`network status` counts only the target's traffic.** A flow is evidence
  only when its client is the target: an Android emulator guest flow proves
  attachment (`target_flows`); loopback flows are unattributed and the
  device's proxy setting, read back, decides (`device_setting`,
  `device_proxy_cleared_externally`, `setting_unreadable` when adb cannot
  read it). On iOS host and Simulator traffic are indistinguishable, so it
  stays `"unknown"` (`host_traffic_indistinguishable`). `recent_flows` is no
  longer answered: a host `curl` through the proxy used to read as attached.
- iOS `network attach` answers `mode: "manual"`, matching `attach_state`
  (it said `"automated"` next to `attach_state: manual`); `mechanism` names
  what was automated. It also warns `flutter_proxy_hook_required`: `dart:io`
  ignores the proxy environment unless the app sets `HttpClient.findProxy`.
- `report suite --last N` covers the latest run of each of the N most
  recently run flows: a re-run replaces its flow's earlier run instead of
  pushing another flow out of the window. `report history --last` still
  counts runs.
- `flow export --format maestro` exports a tap's `timeoutMs` (`tapOn`,
  `longPressOn`, `doubleTapOn`) as `extendedWaitUntil: {visible: <selector>,
  timeout: N}` followed by the tap (`optional` carried over) instead of
  refusing it; on import an optional pair of that shape folds back into the
  tap's `timeoutMs`, and any other optional wait refuses.
- `flow check` / `flow list` report the `platforms` a flow can really run
  on: `requires.platform`, else both minus iOS when a step that runs there
  is Android-only (`back`, `clearState`, `setOrientation`,
  `launchApp.clearState`, a `KEYCODE_*` key); iOS `flow run` refuses the same
  steps at pre-flight from the same table.
- `flow run <dir>` skips a flow whose platforms exclude the target (declared
  for the other platform, or an Android-only step on iOS) with a
  `flow_skipped_for_platform` warning (`skipped_flows`) instead of aborting
  the suite at that flow's pre-flight refusal; a suite of which nothing can
  run is `flow_no_flows_found`. A flow refused for anything else, such as a
  missing capability, still stops the suite.
- Android `logs tail --package` / `logs follow --source device --package`
  narrow by the app's uid on API 31+ (its lifecycle lines included, earlier
  processes of the app too), by the running pid on older APIs, else to lines
  naming it; an unknown package is `app_not_installed` instead of a
  screenful of other apps' lines.
- `cleanup` kills a registered process only after `ps` confirms it still
  runs the recorded command (`pid_reused`, `unverified_skipped` otherwise),
  and by default only when it is orphaned (its session stopped, its
  supervisor died, or it has no owner and no intact artifacts directory);
  `cleanup --all` also stops the `background` category. A process group
  whose recorded leader is gone is never signalled (`group_remnant`): its id
  may belong to someone else by now.
- `metrics snapshot` on Android measures CPU now — two `/proc` reads 0.5 s
  apart, on the one-core scale (a process busy on two cores reads 200) —
  and uses `dumpsys cpuinfo`, whose window may have closed minutes earlier,
  only as the fallback.
- `metrics frames capture` drops gfxinfo's `percentile_*_ms` and
  `janky_percent` for a window of zero frames (they were the histogram's top
  bucket and a meaningless 0%).
- `metrics trace --preset simpleperf` records `--app <id>` with
  `cpu-cycles` when `simpleperf list hw` lists it and `cpu-clock` otherwise
  (an emulator has no PMU); `metrics list-presets` marks `hitches`
  `unsupported_on_simulator`, and the iOS frames refusal points at a physical
  device, `flutter-summary` and `time-profiler` instead of `hitches`.
- `simulator push send` without `app_id` (and no session app) or a payload
  is `invalid_value` (was `flow_command_invalid`); Android `simulator
  clipboard get` is `unsupported_on_platform` (was `invalid_simulator_action`).
- `logs follow` ends with eof reason `max_lines` when a final unterminated
  fragment reaches `--max-lines` (was `stream_ended`).
- Registry rows drop detail keys whose value is null and store a `command`
  redacted.
- `canvas serve --transport auto` on Android prefers scrcpy, then
  `screenrecord` + ffmpeg, then `screencap`, and names the reason for a
  fallback at startup and in `/status`. `--fps` is passed on only when given:
  the multipart default stays 15, and scrcpy streams at up to 60 fps unless
  capped.
- All multipart pages of one Canvas (screenrecord + ffmpeg, screencap, iOS
  screenshots) share one capture loop instead of each starting its own, and
  a page more than 2 MiB behind skips frames instead of buffering them.
- A reloaded Canvas page resumes its session from its cookie, through a
  same-origin fetch only.
- `scripts/bootstrap.sh` refuses an argument it does not know (exit 2).
- Bump the library and both plugin manifests to `0.31.0`, so plugin caches
  keyed by version pick up everything in this release.
- The Mobile Canvas skill's description and its Codex listing describe the
  live scrcpy video and real-time control instead of an MJPEG bridge, and the
  skill says how to stop the Canvas.

### Removed
- The `android-smoke` workflow and `scripts/ci/android_smoke.sh`. It booted
  an API-30 emulator on every push to main only to tap a row in the
  preinstalled Settings app, touched no app under test and no network path,
  and never checked that the tap changed the screen. CI now runs no device;
  device runs stay manual and are judged by before/after artifacts.

### Fixed
- A process that has exited but whose parent has not reaped it yet (a
  zombie) no longer counts as alive: stopping one returns at once instead of
  waiting out the 5 s termination timeout and SIGKILLing a corpse; `logs
  follow` no longer tails the file of such a dead writer, and `doctor` reports
  it as a stale background pid.
- The iOS bounded log writer installs its stop handler before it starts
  `log stream`: a stop that landed in between used to end the writer and
  leave `log stream` running with nobody to stop it.
- `simulator status-bar pin` validates every key and value before the
  first device command (a bad `hhmm` no longer enters demo mode, a bad signal
  level no longer sets the battery); a live pin after a demo pin leaves demo
  mode first so the clock ticks again; the signal is pinned with an explicit
  RSSI after the profile; battery is verified by the exact level line.
- `status-bar clear` restores the battery and signal state recorded before
  the first pin (a pre-existing battery override survives) instead of
  resetting state the pin never owned; the snapshots live under
  `$AUTONOM_HOME/simulator-state/<target>.json`.
- A live Android `status-bar pin` no longer drifts between captures. On a
  real API 36 emulator the cellular bars fell to none and the battery icon
  vanished within 80 s of the pin (and with no pin at all), so no one-shot
  command holds the bar; the pin now records its values and
  `autonom screenshot`, flow `takeScreenshot`, and flow step/failure
  evidence re-send them right before the frame, then wait 400 ms for
  SystemUI to redraw. The screenshot payload and the flow event carry
  additive `repinned` and `repinned_controls`; nothing is re-sent after
  `clear`, over a demo-mode pin, or on iOS, whose simctl overrides persist.
- On iOS `status-bar pin` refuses the Android-only keys `mode`, `hhmm`,
  `wifi`, `mobile`, and `notifications` with a hint naming the iOS
  equivalent, rather than forwarding them to simctl.
- Repeated `simulator keyboard pin` calls merge only keys not yet recorded,
  so `reset` restores the state before the first pin; a locale pin keeps the
  region in `AppleLanguages`. `reboot=true` confirms the device reached
  `Shutdown` before writing and refuses Booting or Shutting Down states.
- `simulator biometric match|nonmatch` posts the Face ID notification on
  Face ID devices and the Touch ID one otherwise (both when the device type
  does not say, reported as `biometry`); `text-size` and `appearance` are read back on
  both platforms; the iOS clipboard is read back.
- Android launches work on an AVD without a hardware keyboard: the `monkey`
  fallback passes `--pct-syskeys 0`, and an `am start` that prints `Error:`
  with exit status 0 is a failure, not a launch.
- `session uninstall` reports a failed uninstall as `ok: false` on both
  platforms.
- `file pull` of a missing Android file no longer writes run-as's complaint
  as the file, `file ls` of a missing directory is not a listing, an unknown
  package is `app_not_installed` rather than `app_not_debuggable`, and an iOS
  pull of a directory is a typed error instead of a traceback.
- An unknown Android permission is `invalid_value` with a hint naming the
  `android.permission.*` form, and an undeclared one points at the manifest,
  instead of `backend_failed` with a Java trace.
- A focused non-editable node (a button) no longer counts as a verified
  `ui type` target on Android.
- `ui tree --max-nodes` reports `truncated` exactly when nodes were cut, for
  dumps and live trees.
- `logs follow --source device` on Android starts at the device's now
  (`logcat -T`) unless `--from-start`; the session's only device-log stream
  is the default source.
- `journal --session-id` works without `--follow`, `shots show` accepts the
  relative path `shots list` prints, and `shots list --max` must be >= 0.
- `--idb-host/--idb-port` and `AUTONOM_IDB_COMPANION` add `--companion
  host:port` to every idb call.
- The repair brief points at the step that ended the run — never a retry
  attempt a later attempt recovered, never a failing cleanup hook — names
  the file that contains it (`flow`, with `root_flow` for the replay),
  computes `--until-step` as the last completed step that is not an
  enclosing block, maps every selector field (`visibleText` as `--text` and
  `--desc`), keeps `--mode regex`, and carries `--secret NAME` /
  `--env NAME=<value>` placeholders; its advice matches the codes flows
  actually produce.
- Flow `inputText` with `timeoutMs: 0` checks focus once, and an incomplete
  dump while the field's screen comes up is polled again instead of
  aborting.
- Directory suites skip App Skill overlays (`.autonom/apps/**`) and files
  that declare another schema, so a workspace with a promoted skill no
  longer fails with `flow_parse_error`; a `runFlow` cycle names the step
  that closes it.
- Teach compile counts a closing assertion's selector toward confidence and
  gives zero confidence (needs review) when nothing was proven.
- An output path that cannot be written (`screenshot --out`, `network
  export`, `report export`, `file pull --out` onto a directory) is
  `output_not_writable` before the device is touched; a missing `--dump`
  file carries an error code; a usage error's hint is the usage of the verb
  that rejected the flag; Python older than 3.11 is named in a
  `tool_missing` envelope.
- `record start --name` cannot escape the session directory; `note add`
  refuses empty text; `metrics series` needs a positive count and interval;
  canvas values are validated before anything starts.
- `network start` keeps the library's warnings (`proxy_already_running`
  when a live proxy has a different port or body setting) and no longer
  claims full-body capture when the proxy it reused does not capture
  bodies.
- The tour's teardown is `try/finally` (session stopped, `--shutdown`
  honoured on failure and interrupt), an explicit target that is not
  running is an envelope rather than a traceback, and its tests never reach
  the host's real simctl, adb, or idb.
- The built-in tours pass on current targets. On Android 16 (API 36) a
  Settings sub-screen's title is the collapsing toolbar's description, not a
  text row, so the Android tour asserts the "Network & internet" and
  "Internet" titles by `description`; the iOS 26.5 Simulator Settings home
  has no Wi-Fi or Bluetooth rows, so the iOS tour recognises the home by
  `Accessibility` (Wi-Fi and Bluetooth still count where they are shown)
  and opens General by its `com.apple.settings.general` id.
- `doctor` keeps only version fields of the companion's output.
- `session stop` succeeds when the session's emulator or simulator no longer
  exists: the session is cleared with a `stale_target` warning (and
  `stale_target: true`), and the device-side proxy restore is skipped rather
  than failed. The `session_already_active` refusal names the session's
  target, says `autonom session stop` clears it even if that target is gone,
  and carries `stale_target: true` when it is.
- `devices shutdown` (and the tour's shutdown) restores a status-bar and
  animations pin before `emu kill`. Emulators quickboot from the snapshot the
  kill saves, so a pinned device came back with the battery override, hidden
  notification icons, and zeroed animation scales, while the shutdown had
  already dropped the record that could undo them. A record taken on the
  same emulator (AVD name and boot id match) is now restored exactly as
  `status-bar clear` and `animations reset` would, status bar first, and
  reported in the additive `pins_restored` key; a record from another AVD or
  boot sends nothing (`stale_pin_dropped` warning), and a failed restore
  warns `pin_restore_failed` — either way the emulator is killed and the
  record dropped.
- Docs: on API 36 emulators SystemUI may not draw the battery glyph although
  `dumpsys battery` reports the pinned level; on Xcode 27 with AXe carrying
  input, `doctor` shows `ios_hid.ready: false` with `ios_hid.axe_ready` and
  `ios_ui.ready` true, and agents are told to read those instead of giving up.
- **Off-screen iOS nodes.** iOS lists Flutter's scroll cache at a 0x0 frame:
  `ui tap` tapped the screen's origin and reported success, `assertVisible`
  passed on such a node, and `scrollUntilVisible` "found" one without
  scrolling. They are now marked `visible: false` (live trees and `--dump`
  alike), `ui tap` refuses them with the new `element_offscreen` (nothing is
  dispatched), and flows select on-screen nodes only; a flow that still meets
  `element_offscreen` classifies it as a test failure. The repair brief ranks
  and indexes on-screen candidates, so its confirming `ui find` resolves to
  the suggested node.
- Selectors normalise whitespace (`exact`, `contains`, both case modes): iOS
  joins a merged Flutter label with a newline, Android with a space, and one
  selector matched on one platform only. `regex` sees the raw value.
- `ui type` names the focused editable field (Android reported window focus
  on a FrameLayout ahead of the focused EditText), and `--interactable` no
  longer keeps Flutter's focusable-only static labels while keeping
  long-press-only and checkable controls.
- `ui wait --settled` never starts a snapshot it cannot finish before
  `--timeout-ms`, and one slow first dump no longer ends the wait early.
- iOS toggles report `checked` from `AXValue` (`1`/`0`, `on`/`off`), so
  `assertChecked` can pass on iOS, and count as clickable.
- **iOS logs of a Flutter app.** The predicate looked for the bundle id's
  last component while every Flutter app's process is `Runner`, so
  `logs tail --package` returned only `log show`'s trailer. `logs tail`,
  `logs follow` (live and from the session's file) and `--log-stream` now
  match the installed app (its executable, narrowed by binary UUID: see
  the next entry), so another Flutter app on the same simulator never
  leaks in; the `log` tool's banner and trailer are never returned as log
  lines.
- **iOS logs after a reinstall.** The unified log keeps reporting the
  container path at which it first saw a binary's UUID, so once the same
  build had been uninstalled and installed again (`session clear --strategy
  reinstall`, or by hand) every record named a deleted directory and the
  installed-bundle-path predicate matched none of them: on a Flutter app
  `--log-stream` wrote 0 bytes and `logs tail --package` returned 0 lines
  while the app ran. The `log` predicate now names the app's executable,
  and its records are kept on the client by the image UUID each one
  carries (`processImageUUID` / `senderImageUUID`) against the installed
  binary's Mach-O LC_UUIDs — read by a bounded stdlib parser, thin or
  universal — so another Flutter `Runner` is still kept out. `logs tail`
  narrows `log show` output the same way, and the session records the
  UUIDs (`log_stream_image_uuids`) so its stream file stays readable once
  the app is gone or replaced. `logs follow` narrows the same way live,
  from the current session's file (with the UUIDs it recorded) and in a
  `--session-id` replay — which matches the session's own app by the
  identity its stream recorded, and any other `--package` by its installed
  binary. `logs tail` and the follow's `eof` line report the `image_uuids`
  they matched on. The stream file itself keeps every same-named app's raw
  records (a build installed while it runs must not be lost), so a read of
  it without `--package` — `logs follow` by default, `--source log_stream`,
  `--path logs/stream.ndjson` (or a hard link to it), `logs tail` — is
  narrowed to the session's app, by the identity its stream recorded; the
  simulator is asked only when that install is gone, belongs to another
  app, or was never recorded, for at most 5 s. Any other `--path` is read
  raw.
- A session's log-stream writer under a non-ASCII `AUTONOM_HOME` is
  recognised again: `ps` ran under the caller's locale, and with
  `LC_ALL=C` macOS prints `café` as `cafM-CM-)`, so the writer read as a
  stranger, was left running, and lost its registry row. `ps` now always
  runs under a UTF-8 locale. `session stop` keeps a log-stream row whose
  own signature still matches the live process (or that `ps` could not
  render), and a row that records only the bare stream path no longer
  lets `cleanup` or `session stop` signal a `tail -f` of that file.
- The session's iOS log stream survives the device moving under it:
  `simulator keyboard pin` with `reboot=true` and `session clear --strategy
  reinstall` restart it (`log_stream_restarted`, `log_stream_pid`), or warn
  `log_stream_stopped` when it cannot be restarted.
- The bounded log writer can no longer lose the previous rotation when
  `session stop` lands mid-rotation.
- No pid read back from a session file is signalled unverified any more. The
  log-stream restart after a reboot never signals the old writer (the
  shutdown already ended it) and after a reinstall stops it only once its
  command line is the bounded writer of the session's stream file — the
  writer's own script line plus the file as a whole argument followed by
  its cap, so `tail -f <file>` or a writer of `<file>.bak` never qualifies;
  a recorded pid that now runs something else gets a new stream started
  instead of being taken for the writer. `session stop` checks the
  log-stream writer and the screen recorder the same way (`recordVideo`,
  the UDID and the path; `screenrecord`, the device file and `-s <serial>`
  as adjacent whole arguments, so `R58M123` never claims `R58M123ABCD`'s
  recorder), and so do `record stop` and `record start`; a pid `ps` cannot
  vouch for is skipped with an `unverified_skipped` warning. An unrelated
  process whose pid had been reused used to receive SIGTERM, then SIGKILL.
  A registry row whose signature is empty (`""`, `[]`) is never signalled
  either: it used to be killed unchecked, as if it had none.
- An `idb_companion` registry row records the simulator's UDID next to the
  binary, so a pid reused by another simulator's companion is never taken
  for it.
- Android `network attach` refuses with `backend_failed` when adb cannot
  read the current global proxy; adb's error text used to be saved as the
  previous proxy and written back to the device by `detach`.
- `ui wait --settled` and flow `waitForSettled` no longer claim "the tree was
  still changing" when it was not: with one ~2 s Android dump in a 3 s
  budget the warning says settling could not be confirmed, how long a dump
  took, and how far to raise the timeout; a tree that changed and then held
  still for less than the quiet window is said to have done exactly that.
  Each case has one hint. Same code (`screen_not_settled`) and exit status.
- iOS `crash list` reports a listing idb could not produce (its companion
  was lost) as an error instead of `count: 0`; `permissions` checks the
  service against this Xcode's `simctl help privacy`; the iOS status bar,
  battery and biometric enrollment are read back for `verified`; simctl
  probes never raise.
- iOS `simulator clipboard get` with no usable `xcrun` is `simctl_not_found`
  like every other control (was `backend_failed`).
- Android `battery set` under a live status-bar pin updates the pin, so the
  next capture no longer undoes it.
- The iOS log-stream writer, `canvas serve` (now supervised in its own
  process group, node child and all) and the idb companions Autonom's idb
  calls start are in the process registry, so `processes`, `cleanup --all`
  and `session stop` can find them. Ending the CLI running `canvas serve`
  with SIGTERM, SIGHUP or Ctrl-C takes node and its children down; after a
  SIGKILL, which cannot be caught, the node child is listed as an orphan and
  `cleanup` reaps its process group.
- `canvas serve`'s supervisor signals the child's process group before
  reaping the child: a reaped leader frees its pid, and with it the group
  id, which a new process group could take before the signal was sent.
- Command-line redaction in the registry is linear: an unanchored URL
  pattern made a 400 KB argv take minutes, on every idb call once companion
  discovery ran there; discovery also redacts only a bounded head of each
  `ps` line.
- `flow create` reads journal argv as the parser does: `open <url> --serial
  S` compiles to `openLink: <url>`, `session launch` to `launchApp: {resume:
  true}`, `session launch --fresh` to the fresh `launchApp`; `flow check`
  refuses an `openLink` URL without a scheme.
- `simpleperf` failed on emulators with the default `cpu-cycles` event (no
  PMU).
- The fake emulator and fake adb write their state atomically and read it
  patiently, and the endless iOS log-stream test waits on progress instead
  of a timer — the two CI flakes of the hardening pass.
- The Canvas detected device H.264 by looking for `--output-format` in
  `screenrecord --help`, which Android 16 (API 36) no longer lists although
  `--output-format=h264` still works, so those targets fell back to
  screenshots. It now runs `screenrecord --output-format=h264 --time-limit 1`
  for at most 5 s and looks for an H.264 SPS.
- The Canvas bridge journaled into the current session whatever its target,
  so a Canvas on one device wrote its actions into the journal of a session
  on another. It now journals only when the current session is on the
  Canvas target (same `target_id`, and same platform); otherwise the action
  still runs and nothing is journaled.

### Security
- A live status-bar pin (and the animation/status-bar snapshot `clear` and
  `reset` restore) is bound to the emulator it was taken on: its AVD name
  (`adb emu avd name`) and boot id (`/proc/sys/kernel/random/boot_id`). The
  record lives under the adb serial, which names a console port, so an
  emulator killed without a clear used to hand its pin to whatever emulator
  took the port next — possibly the user's own AVD — before every capture.
  Now a mismatched, legacy, or unverifiable record is dropped without a
  single pin command (`stale_pin_dropped: true` plus a warning on
  `screenshot`, flow capture events, `clear`, `reset`, and a new `pin`),
  `devices shutdown` and `devices boot` drop the serial's record outright
  (`pin_record_dropped` / `stale_pin_dropped`), and a pin on a device whose
  boot identity cannot be read warns `pin_not_device_bound` and is never
  replayed. iOS records need no guard: they are keyed by the simulator UDID.
- Text sent through the Android device shell — `ui type`, flow
  `inputText`, and `simulator clipboard set` — is single-quoted, so
  `; & | $ \` ( ) < > " '` arrive as literal characters and can never form a
  second shell command.
- The journal resolves each argv token against the real parser (canonical
  option, dest, and the spelling as typed) and writes, per token, the most
  masked of that parser-resolved scrub, the argv-only scan, and the previous
  release's exact rule, so it is never less masked than before. `ui type
  --sensitive` text, every abbreviation of a secret-bearing flag in both
  `--flag value` and `--flag=value` form, `--token`, and every
  `KEY=VALUE` option value (`--env`, `--setenv`, …, journaled as
  `KEY=<redacted>`) are masked wherever they appear; credentials inside
  ordinary values (`?token=`, `password=`) are content-scrubbed.
- Sensitive query and fragment values (`token`, `access_token`, `api_key`,
  `key`, `secret`, `password`, `auth`, `session`, `signature`, `code`, AWS
  signature keys, and similar; decoded, case-insensitive) and the password
  in `user:password@host` are redacted in captured URLs and referers before
  they are stored, and again in `network requests list/show` and HAR export.
- `teach approve` binds an approval to the flow's content: the receipt
  records `flow_sha256` and `subflow_sha256`, a changed `runFlow` child
  refuses with the new `flow_source_changed`, and `app-skill promote`
  refuses a flow whose bytes differ from its receipt. An edit that
  preserves the file's mtime no longer passes as a replay.
- A `flow run --env K=V` whose value reaches a `sensitive: true` slot
  (directly or through a `runFlow` `env:`) is treated as a secret: redacted
  from manifest, events, and reports, recorded under `secret_names`,
  reproduced as `--secret K`, and named in a `flow_env_value_sensitive`
  warning.
- Command lines stored in the process registry, and those `processes` and
  `doctor` discover, are redacted: values of secret-named options
  (`--token`, `--api-key`, `--password=`, `PASS=`), `name=value` pairs whose
  name looks secret, and URL userinfo (`scheme://<redacted>@host`). A
  `canvas serve --token` never appears in `processes` or `doctor`; the
  supervised canvas rows carry no command line at all.
- Every Canvas request and WebSocket upgrade must carry `Host:
  127.0.0.1:<port>` or `localhost:<port>` (DNS-rebinding guard). A WebSocket
  upgrade needs the session cookie plus its CSRF value in the `csrf` query
  and the Canvas `Origin`, or the access token; a foreign `Origin` is refused
  whatever it carries, because browsers apply no CORS to WebSockets. The
  page cannot be framed (`frame-ancestors 'none'`, `X-Frame-Options: DENY`,
  framed loads refused), since another local port is the same site and
  shares the cookie.
- Control messages are validated strictly (finite numbers, ranges, enums, an
  Android keycode allowlist, at most 64 KiB), and an invalid one is answered
  without touching the device. Canvas memory stays bounded whatever a client
  sends: reading pauses while the device, the connection's replies or the
  journal are behind, a connection that keeps sending past 1 MiB of held
  input is closed with 1013, and a full journal queue drops and counts
  records (`journal_dropped`). A client that already holds the token or the
  cookie can still slow input or delay journaling; that is accepted, as it
  can drive the device anyway.
- On the scrcpy transport, Unicode text (anything outside printable ASCII)
  and every paste go through the device clipboard and replace its content.
  Clipboard text is never logged or journaled, and the HTTP `/text` endpoint
  keeps its ASCII-only rule.

## [0.30.2] - 2026-10-01

### Changed
- Bump the library and both plugin manifests to `0.30.2`.
- Tighten the wording of the `autonom`, `mobile-flow`, `mobile-screen`, and
  `mobile-session` skills: the evidence ladder asks agents to climb as far as
  the claim needs and name the rung reached, and notes about past behaviour
  ("used to", "no longer", "existing workflows are unchanged") now state the
  current behaviour only. The Android `session launch` note also says when
  `monkey` is still used.

## [0.30.1] - 2026-09-30

### Added
- The Autonom entry skill instructs agents to check for updates at the start
  of a new task. The setup skill documents comparing plugin and CLI versions,
  downloading updates
  from the configured source, refreshing Codex and Claude Code through their
  native commands, and verifying the installed files before a new agent session.

### Changed
- Bump the library and both plugin manifests to `0.30.1` so agent caches can
  distinguish the updated package with the compact app-and-orbit icon.
- Correct the setup skill's inventory to 24 skills and include update requests
  in its discovery description and UI prompt.

## [0.30.0] - 2026-08-28

Autonom now covers the whole loop end to end: strict portable flows, semantic
provider preflight, teaching and reusable app skills, continuous step
evidence, immutable report bundles, deterministic replay, campaign-level CI,
and one Android/iOS Mobile Canvas control plane.

### Added
- **Report Model v2 and immutable bundles:** canonical run, case, attempt,
  action, artifact, environment, setup, and replay records; content-addressed
  blobs; integrity verification; separate mutable annotations; complete
  per-step screenshot, hierarchy, log, and request deltas.
- **First-class exports and gates:** Allure 3 result files, compact agent JSON,
  JUnit, CSV, metrics, explicit gate rules, retry/flaky history, supervised CI
  shards, deterministic pack/merge/finalize, and independent publication.
- **Teach and App Skills:** marked journal ranges compile into reviewed flows;
  promotion requires three clean replays and stores only the fixed portable
  `.autonom/apps/<app-id>` contract.
- **Provider and setup contracts:** immutable semantic capability snapshots,
  preflight before mutation, a recorded Setup Catalog, explicit side effects,
  postconditions, simulator controls, and typed unsupported combinations.
- **Unified Mobile Canvas:** authenticated browser bootstrap, HttpOnly session
  cookies, CSRF checks, persistent journaled input, Android H.264 streaming,
  screenshot fallback, iOS Simulator point/pixel mapping, and explicit
  human/agent/replay control ownership.
- **Portable replay and Runtime Map:** bundle-contained flow graphs, replay to
  a stable step or checkpoint, and a descriptive `runtime-map` alias for the
  observed-only Atlas graph.

### Changed
- The event stream uses the ordered `autonom.event/v1` envelope with stable
  identity, monotonic and wall clocks, origin, attempt linkage, and
  pre-persistence redaction.
- The HTML evidence report has keyboard navigation, filtering, stable step
  anchors, first-causal-failure links, setup/capability inspection, and clear
  separation between execution status and proof verdict.

## [0.29.0] - 2026-08-28

The evidence report now covers the step-level debugging loop.

### Added
- **Manifest v3 step records:** stable source/runtime IDs, source columns,
  redacted canonical arguments, start/end timestamps, matched accessibility
  target bounds, pre/postcondition fingerprints, checkpoint indexes, exact
  execution commands, and step-correlated scrubbed network previews.
- **Addressable evidence UI:** every step has a direct timeline anchor and
  panels for before/after screenshots, matched-target highlighting, UI
  hierarchy diff, device logs, and request/response previews. An unattached
  network capture is explicitly unavailable instead of looking like an empty
  request list.
- **Portable prefix replay:** `flow run --until-step N` reconstructs state
  from the flow start, stops after the selected runtime step with status
  `replayed`, and skips cleanup hooks so the state remains inspectable.
  `--evidence` and repeatable `--collect` flags control the replay bundle.
- **Local report controls:** `report serve` binds to loopback and adds a
  token-protected replay button to each recorded step. Browser input is
  restricted to an existing run and step; it cannot provide a command or
  arbitrary path.
- `checkpoint` now captures its configured screenshot and hierarchy evidence
  and is recorded as an addressable replay boundary.

### Changed
- Evidence mode `always` captures both sides of every step so screenshot and
  hierarchy comparisons have a real before/after pair.
- Network records include millisecond boundaries for honest step correlation;
  headers and bodies remain scrubbed before they reach disk or the report.
- Prefix replay runs are reported separately and do not fail a session suite.

## [0.28.5] - 2026-08-20

Three fixes, each pinned by a regression test.

### Fixed
- **`when.envEquals` skip reasons leaked `--secret` values.** A mismatched
  condition printed both sides verbatim into events, the manifest, HTML, and
  JUnit. The reason now names the variable only when either side is a secret
  or a `sensitive:` runtime value.
- **Recovered `retry` attempts failed CI JUnit.** The executor keeps every
  attempt in `manifest.steps`; `report export --format junit` (and the suite
  document) counted those retained failures. Superseded attempts are now
  `<skipped message="retried"/>` and do not increment `failures`.
- **`requires.capabilities` was accepted and ignored.** The schema now
  freezes the capability names (`ui.accessibility`, `screenshots`, `logs`,
  `network.capture`); preflight raises `flow_requirements_unmet` before the
  first mutation when the session cannot provide a declared facility.

## [0.28.4] - 2026-08-17

Manifest v2 and evidence-integrity fixes for the 0.28.x releases. The manifest
is the report protocol, and it was missing most of what a real report needs.

### Added
- **Manifest `schema_version: 2`** (additive; v1 manifests still render):
  wall-clock `started_at_ms`/`finished_at_ms` on the run and every step, the
  `selector` actually used per step, block spans for `group`/`repeat`/`retry`/
  `runFlow` (`blocks`, with iteration and attempt ranges, kept out of `steps`
  so JUnit keeps counting the same cases), `depth`/`parent_index`/
  `retry_attempt`, flow metadata (`tags`, `properties`, `description`, `env`,
  `secret_names`, `converted_from`, `workspace_root`, `evidence_mode`), and
  `artifact_steps` — the authoritative artifact→step ledger.

### Fixed
- **Reports called deliberate skips failures.** An `optional: true` step keeps
  the error it tolerated, and both suite renderers printed that error in
  failure red regardless of the step's status — a skipped step looked like a
  defect on every page. The error block is now gated on `status: failed`;
  a skip shows its reason with the tolerated code as muted text.
- **A frame too large to inline silently disappeared** from the single-run
  report (`_MAX_INLINE_IMAGE`, 2 MB — an ordinary 1080×2400 emulator frame
  exceeds it): the report then read as "nothing was captured". Oversized
  frames now render a placeholder naming the file and its size.
- **The sensitive guardrail stopped at the single-run report.** The suite and
  per-flow pages never looked at `sensitive`, and their assets were written
  0644. Both now carry the ⚠ banner, and a sensitive run keeps the whole
  output tree owner-only.
- `suite.xml` was hard-coded 0600 while everything around it was 0644 — the
  one file CI actually consumes was the one CI could not read.
- `report suite --detailed` never pruned its output: `runs/` and `assets/`
  from an earlier, different run survived into the new site and read as
  current evidence. Both are rebuilt from scratch (inside `--out` only).
- **`flow export --format maestro` dropped arguments silently** — `optional`,
  `reason`, `label` and `eraseText.chars` vanished, directly contradicting the
  profile's "convert faithfully or refuse" contract. They now carry over
  (Maestro has equivalents for all of them), and a per-command `timeoutMs`,
  which Maestro cannot express, refuses with a pointer to `extendedWaitUntil`.
  The refusal hint no longer claims `retry`/`scrollUntilVisible` are
  Autonom-only — both are Maestro commands that this release imports.
- An `AutonomError` raised while **evaluating** a `runFlow when:` or a
  `repeat while:` clause produced no step outcome at all: it unwound past the
  timeline, so the manifest showed no failing step. The failure now lands on
  the step that owns the condition.
- **An aborted run left no evidence at all.** An infrastructure or
  flow-definition failure raised straight out of `run()`, so `_write_manifest`
  never executed: the one run a human most needs to inspect had no manifest and
  no report. The error is now recorded (status, `primary_error`), the manifest
  is written, and the envelope still reaches the CLI unchanged (exit 2).
- **`takeScreenshot` frames were invisible in the suite site.** They carry a
  user label, not a `step-N` name, so the renderer filed them under step 0 —
  a bucket no step ever has — copying megabytes to disk that no page
  referenced. Frames are now mapped through the manifest ledger; the executor
  records a step for every capture, including `takeScreenshot`, which
  previously emitted no evidence event at all.
- **A screenshot label could impersonate a step number.** `takeScreenshot:
  step-1-decoy` filed its frame under step 1 and rendered it beside an
  unrelated command. Filenames are no longer parsed for step numbers.
- `report suite --detailed` was a no-op: the multi-page site was built
  whenever `--screenshots` was not `none` (its default is `failed`), so the
  documented single-page default never existed. The flag now gates the site.
- A malformed `match: regex` no longer reads as a clean negative in
  assertions (`select_all` shared `no_matching_node` with "invalid regular
  expression"), and a bad regex inside a **relational anchor** raises the
  positioned envelope instead of a raw `re.error` traceback.

## [0.28.3] - 2026-08-17

Suite-level evidence: running many flows produced as many separate
reports and no way to see the run as a whole.

### Added
- `autonom report suite [--session ID] [--last N] [--out DIR] [--open]` —
  one page over every flow run in the session: totals (flows / passed /
  failed / total step time), a failures-first list, then every flow as an
  expandable block with its steps, durations and reproduction command
  (failed flows expanded by default). Same containment rules as the
  per-run report: no external fetch, everything escaped. Screenshots stay
  in the per-run reports — inlining dozens of runs would produce a
  multi-hundred-megabyte page.
- The same command writes `suite.xml`, a single JUnit `<testsuites>`
  document with one `<testsuite>` per flow — the shape CI dashboards
  expect. Exits 1 when any flow failed, 0 otherwise.
- `report suite --relative-to DIR` strips that prefix from flow paths and
  reproduction commands, so a report committed to a repository carries
  repo-relative paths (`autonom flow run .autonom/flows/…`) instead of one
  machine's home directory.
- `report suite --detailed` writes a small static site instead of a single
  page: `index.html` linking to `runs/<run_id>.html` per flow, each step
  with its screenshots, the device-log window captured at the failure and a
  link to the hierarchy dump. `--screenshots none|failed|all` controls whose
  frames are copied into `assets/` (default `failed`) — a whole suite's
  frames are ~100 MB, which is why nothing is inlined as base64 here.

## [0.28.2] - 2026-08-17

Selector fidelity for Maestro import on Flutter apps: the imported file
executed but matched nothing.

### Added
- New selector field **`visibleText`** — the label a user or screen reader
  sees, wherever the platform stored it (`text` on Android views, the
  accessibility label on Flutter/iOS). One cross-platform field for flows
  that must run on both, while `text`/`description` stay strict
  single-attribute matches.

### Fixed
- **Maestro's `text` now imports as `visibleText`, not `text`.** Upstream,
  `text` matches the union of text / hintText / accessibilityText
  (`Filters.kt`); importing it as our strict `text` attribute meant every
  Flutter and iOS flow converted cleanly and then matched nothing —
  precisely the "parses but means something else" failure the profile
  exists to prevent. A Maestro flow now passes unchanged through `flow run`.
  `flow export` maps `visibleText` back to Maestro `text`.

## [0.28.1] - 2026-08-17

Maestro Core Profile v2: engine-only commands — value extraction without a
script engine, bounded iteration, and composition completion. No new device
substrate; everything rides on the existing selector engine and gesture
paths.

### Added
- **Run-scope variables, no JS**: `copyTextFrom` (selector → node text,
  description fallback; empty read = new test-failure code
  `flow_copy_empty`), `setClipboard` (literal), both into `into: NAME` or
  the implicit `COPIED_TEXT`; `pasteText` types it. Host-side only — the OS
  clipboard is untouched (exactly Maestro's semantics). Precedence env <
  variable < secret; `sensitive: true` redacts like secret input.
  Pre-flight is order-aware: use-before-definition, a name colliding with
  env/secrets (new code `flow_var_conflict`), and `pasteText` with nothing
  copied refuse statically; definitions inside `repeat` or a `when:`-guarded
  `runFlow` do not escape, and cleanup hooks see only `onFlowStart`
  definitions.
- **Bounded `repeat`** (leaves the deferred list): mandatory `times` 1–25,
  `while:` (`visible`/`notVisible`) checked before each iteration, per-block
  `iterations`/`stop_reason` in events; composition does not nest inside;
  violations are the new `flow_repeat_invalid`. No `allowMutations` gate —
  declared iteration is not failure recovery.
- **Composition completion**: `runFlow` accepts inline `commands:`
  (anonymous subflow; parent frame visible, `env:` overlays); `swipe`
  accepts `from: <selector>` (anchored at the element's center, clamped);
  `scroll` (one upward swipe); `scrollUntilVisible.centerElement` (≤3
  corrective micro-swipes along the scroll axis); `tapOn.repeat`/`delayMs`
  (2–10 declared taps); selector relation `containsDescendants` (any-depth,
  leaves the deferred fields).
- **Import widened accordingly**: the clipboard trio, `scroll`, bounded
  `repeat` (unbounded/JS `while` refuses), inline `runFlow.commands`,
  `swipe.from`, `scrollUntilVisible.centerElement`, `tapOn` `repeat`/`delay`
  all convert from Maestro files; their `_UNSUPPORTED_HINTS` entries are
  gone.

### Fixed
Hardening, each pinned by a test:
- **Relational selector constraints were silently dropped in every
  assertion/condition path** (pre-existing since 0.20.1): `assertVisible`/
  `assertNotVisible`/`waitUntil`/`scrollUntilVisible` and `when:` conditions
  matched on plain fields only, so an impossible relation could produce a
  false PASS (and a true one a false FAIL). All matching now routes through
  one relations-aware selection (`flow/selectors.select_all`); in an
  assertion context an absent geometric anchor means "not present", never an
  error.
- A `runFlow` file reference nested inside `group` escaped both walkers —
  `flow check` skipped its existence/cycle/containment checks and `flow run`
  crashed with a raw KeyError; both walkers now descend into every nested
  command list.
- Variable-name conflicts are checked against every name declared anywhere
  in the flow graph (child header envs, `runFlow env:` overlays), so a
  runtime variable can never silently shadow a subflow's own env; an inline
  `runFlow env:` can no longer shadow a secret; `pasteText` honors an
  env-declared `COPIED_TEXT`; a pre-flight memo hit still contributes the
  subflow's definitions (valid flows were refused); cleanup-hook definitions
  no longer leak between failure-isolated cleanup steps.
- `scrollUntilVisible` + `centerElement` no longer crashes with a raw
  IndexError when relations filter everything out, and its ambiguity
  semantics are explicit: centering needs exactly one match
  (`ambiguous_selector` otherwise, including mid-centering).
- The run-level `sensitive` flag now sees `sensitive: true` in hooks, nested
  command lists, and subflows — not just top-level root steps.
- `_swipe_from`/`_center_node` recover from a mid-flow rotation
  (COORDINATE_SPACE_MISMATCH refresh-and-retry) like `_tap`/`_swipe` do.
- Export refuses the new inline `runFlow.commands`, `tapOn.repeat`, and
  `swipe.from` instead of crashing (KeyError) or silently dropping arguments;
  `retry` refuses `repeat` inside (it hid mutating children from the
  `allowMutations` scan).
- The canonical emitter wrote every `when`-kind argument as `when:` — a
  `repeat.while` would have round-tripped as `when` (caught by the new
  round-trip tests before it could ship).

## [0.28.0] - 2026-08-17

Maestro Core Profile v2: import courtesy. A real-world Maestro file now runs
through Autonom without a separate conversion step, and the most common idioms
that used to die as raw parse errors import cleanly — while the native Flow v1
grammar stays exactly as strict as before.

### Added
- The strict parser accepts single-line flow mappings
  (`tapOn: {text: X, index: 1}`) in an opt-in mode used only by the Maestro
  importer — flat, scalar values only, every malformed shape a positioned
  `flow_parse_error` (new reason slugs `nested_flow_mapping`,
  `unterminated_flow_mapping`). Hand-written Flow v1 files still refuse
  `{...}` with reason `flow_mapping`.
- `flow run|check|fmt|list` execute Maestro files directly: a flow file whose
  header has no `schema:` field is converted on the fly through the importer —
  same refusals as `flow import`, nested `runFlow` children convert too.
  Converted runs carry `converted_from: maestro` in `flow.run.started` and the
  run summary; `flow fmt` prints the canonical Flow v1 text as the migration
  path — and `flow fmt --write` never rewrites a Maestro source in place (the
  entry reports `converted_from` + `write_skipped`; conversion to a file is
  always the explicit `flow import --out`).
- Import profile widened: header `properties`/`onFlowStart`/`onFlowComplete`
  (`url` refuses — no web target); map forms of `inputText` (`text`),
  `eraseText` (`charactersToErase`), `openLink` (`link`), `takeScreenshot`
  (`path`); `scrollUntilVisible` (`element`/`direction`; time/speed tunables
  refuse toward `maxSwipes`); `retry` (`maxRetries`+1→`maxAttempts`, capped
  at 3 attempts total, mutating children get an explicit
  `allowMutations: true` because that is Maestro's semantics); Maestro's
  on-selector `label`/`optional` move to the command (`optional` on tap
  commands only, with a generated `reason:`; an optional assertion refuses);
  `label` imports on every mapped command.

### Fixed
Hardening, each pinned by a test:
- Non-integer values where the importer expects a number (`swipe.duration`,
  `extendedWaitUntil.timeout`, `eraseText`, selector `index`) refuse with a
  positioned `unsupported_flow_command` instead of an uncaught traceback —
  and so does every malformed value shape (`properties: oops`, `env: oops`,
  a list under `retry`/`swipe`/`tapOn`, a scalar under `extendedWaitUntil`),
  which previously crashed with AttributeError and, through the auto-detect
  loader, could kill a whole `flow check <dir>` sweep.
- Maestro's YAML 1.1 boolean spellings (`True`, `yes`, `on`, …) normalize on
  import for `optional`/`enabled`/`clearState`; unrecognized spellings
  refuse. Previously `optional: True` silently imported as *not* optional.
- Convertible-but-invalid constructs (nested retry, negative `maxRetries`,
  empty `commands`, state-only selectors, malformed env names) refuse at
  their position in the *source* file; a validation error escaping the
  canonical rebuild is reported as a conversion failure instead of
  presenting canonical-text coordinates as source positions.
- Flow-mapping values keep mid-word apostrophes plain (`{text: Don't
  allow}`) — a quote is a quote only at value start, as in YAML.
- `docs/FLOW.md` prose caught up with the shipped surface: relational
  selectors and `retry` are implemented (not "deferred"), and `optional`
  applies to all three tap commands, not `tapOn` alone.

## [0.27.3] - 2026-08-15

### Fixed
Fixes for 0.26.0–0.27.2, each pinned by a regression test:

- iOS pid resolution dropped its `pgrep -f <bundle-id>` fallback: the
  CLI's own command line contains the bundle id (`--app-id …`), so a dead
  app could "resolve" to the autonom process itself and `metrics
  snapshot` would silently measure the wrong program. A missing pid is
  now always an `app_not_running` refusal.
- Same-second metrics artifacts no longer overwrite each other: all
  writers share one naming owner (`metrics/artifacts.py` — `{stamp}-
  {label}` order everywhere, 0600, `-2`/`-3` suffixes on collision), so
  `metrics series --interval 0` keeps every sample. A snapshot's raw
  dump is now `…-meminfo.raw.txt` so `metrics memory analyze` (glob
  `*-meminfo.txt`) can never fold snapshots into a capture-pack series.
- A consumer closing the NDJSON pipe (`… follow | head`) ends the stream
  cleanly (exit 0) instead of a BrokenPipeError traceback; stalled
  device calls (`dumpheap`, simpleperf, a wedged adb) fail as one
  `backend_failed` envelope instead of an uncaught TimeoutExpired.
- `follow` reads files in binary with exact byte offsets: text-mode
  `tell()` returns an opaque cookie mid-multibyte-character, which could
  misread rotation and replay the whole file; reads are also bounded
  (1 MiB slices) and `follow_poll` never sleeps past `--max-seconds`.
  `--grep` is now case-insensitive like `logs tail`/`journal --grep`;
  a process stream's final unterminated line is emitted, not dropped.
- iOS `logs follow --source device` honors `--session-id` (replays that
  session's recorded stream, refuses if none), applies `--package` when
  tailing a stream file, and falls back to live `log stream` when the
  recorded file's writer is dead — a stale file no longer shadows live
  logs.
- `autonom proof` shares `--env`/`--secret` handling with `flow run`: a
  malformed `--env` is a hard `flow_command_invalid` refusal instead of
  a silently dropped override that could pass a diff under the wrong
  config. `parse_cpuinfo` can no longer credit `com.example.app` with
  `com.example.app.dev`'s CPU line. `metrics memory capture` warns when
  gfxinfo fails instead of silently omitting the artifact; `metrics
  memory analyze` without a session hints at `--dir` (the flag it
  actually has); Flutter frame-key preference is deterministic; `metrics
  frames reset` joined the bare-host sweep.

## [0.27.2] - 2026-08-15

### Added
- Metrics depth:
  `metrics memory capture` writes the Android evidence pack (metadata,
  meminfo, proc status, gfxinfo, optional HPROF with `--no-hprof` for
  non-debuggable builds; the remote dump is always cleaned up) and
  `metrics memory analyze` runs the series math over captured meminfo
  files. `metrics memory warn` posts the simulated memory-warning
  notification on the iOS Simulator (best-effort, and says so).
- `metrics frames reset|capture` wraps gfxinfo with a best-effort summary
  (unknown API shapes stay honest: raw artifact + `parsed: false`);
  `metrics frames flutter-summary` is the CLI twin of the
  flutter-performance-audit script, pinned by an equivalence test.
- `metrics trace --preset simpleperf|gfxinfo-flow|allocations|
  time-profiler|leaks|hitches` records heavy profiles with an explicit
  duration into session `metrics/` — missing tools are `tool_missing` with
  an install hint, platform mismatches `preset_unavailable`, profiler
  failures `trace_failed` with the stderr tail. xctrace argv is fake-
  tested; real-Xcode recording remains a manual checklist item (⚠️ in
  CAPABILITIES).
- Skills now lead with the CLI (`android-memory-leaks`,
  `android-runtime-performance`, `flutter-performance-audit`,
  `flutter-memory-leaks`, `ios-debugger-agent`, `mobile-session`,
  `autonom`); the standalone scripts remain for hosts without a session.
- Metrics shipped as 0.27.0–0.27.2; versions 0.16–0.19 were not released.

## [0.27.1] - 2026-08-15

### Added
- Metrics foundation. `metrics snapshot` answers "how is the app right now":
  Android reads `dumpsys meminfo` + `/proc/<pid>/status` + best-effort
  `cpuinfo`; iOS measures the Simulator process **on the host** (`ps`
  RSS/CPU + data-container size) and carries `metric_semantics` +
  `limitations` saying exactly that — the two are never comparable 1:1.
  Partial data prefers `ok: true` with `warnings[]`.
- `metrics series` takes N spaced snapshots (or reads them back with
  `--from-dir`) and reports first/last/delta/slope per metric with
  `directional_growth_leads` — the algorithm is the proven one from the
  android-memory-leaks skill script, and equivalence tests pin the two to
  the same fixtures. The interpretation line is contract: a lead is never
  called a leak.
- `metrics list-presets` reports which heavy profilers this host can run;
  `doctor` gains a `metrics` capability block (optional profilers never
  fail `--strict`). Snapshot artifacts land under session `metrics/`
  (0600), raw meminfo text beside the JSON.
- Process identity helper: pid via `pidof -s` (Android) / `launchctl list` +
  `pgrep` (iOS Simulator); failures carry `sources_tried`. New stable
  error codes: `app_not_running`, `tool_missing`, `preset_unavailable`,
  `trace_failed`.

## [0.27.0] - 2026-08-15

### Added
- Live session observation. `session outputs` catalogs every followable
  session file — registered `streams[]` plus a conventional scan of `output/`,
  `logs/`, `network/` — with `abs_path` and a copy-pasteable `shell_hint`
  (`tail -f …`) for a human's second terminal.
- `logs follow` streams a session file (`--path`, `--source output:<name>`,
  or a stream id) or the device log (`--source device`) as NDJSON lines,
  always bounded by `--max-seconds` / `--max-lines`, with `--grep`,
  `--from-start`, and rotation-aware tailing. Files are confined to the
  session artifacts dir (`path_forbidden`).
- `network requests follow` polls the flow store and emits only new flows
  as NDJSON; `network requests list --since-id` pages from a cursor (an
  unknown cursor returns everything plus a `since_id_not_found` warning,
  never a silent empty). `journal --follow` tails the session timeline.
- Session records register their long-lived writers: the iOS `--log-stream`
  file and the mitm flow store appear in `session.json` `streams[]`; older
  sessions fall back to the directory scan.
- New stable error codes: `stream_not_found`, `path_forbidden`. Every
  follow ends with one `{"kind": "eof", "reason": …}` line — the NDJSON
  streaming exception is documented in COMPATIBILITY.md alongside
  `flow run --events`.

## [0.26.0] - 2026-08-15

### Added
- Local PR Proof: `autonom proof --base <ref>` reads the git diff, selects
  the smallest sufficient flow suite deterministically (changed flow files,
  `properties.covers` globs, `pull-request` tags), runs it against the
  active session, and writes `proof.json` + a one-screen `proof.md`.
  Verdicts are fixed and never upgraded: pass / fail / not_covered
  (uncovered changed files listed by name; exit 1) / blocked /
  inconclusive (exit 2).


## [0.25.0] - 2026-08-15

### Added
- Atlas-lite: a local observed-only application graph. Screen fingerprints
  are computed from snapshots the executor already holds (free) and ride in
  run events; `atlas update` folds runs and manual tap details into
  `~/.autonom/apps/<app-id>/atlas/graph.json` — screens keyed by a
  volatility-resistant structure hash (clocks, counters, list length, and
  the status bar do not move identity; real state changes become variants),
  transitions labeled by the triggering command with evidence references.
  `atlas show|coverage|paths|export|diff` query it; coverage explicitly
  reports the unknown as unknown.


## [0.24.0] - 2026-08-15

### Added
- Evidence bundle per flow run: `flows/<run_id>/manifest.json`
  (schema-versioned status, step records, artifact inventory, reproduction
  command), failure log windows beside the screenshots and hierarchy dumps,
  and run-scoped screenshot grouping under `shots/<run_id>/`.
- `autonom report build|open|export` — a fully self-contained HTML report
  (inline data: screenshots, restrictive CSP, everything escaped — UI text
  is hostile input) and JUnit XML for CI, rendered from the manifest alone
  so a report can be rebuilt from the same run forever.


## [0.23.0] - 2026-08-15

Session → Flow: a recorded session becomes a replayable flow.

### Added
- Instrumented `ui tap|type|find`: each action writes an owner-only detail
  record (proven selector, matched node, surrounding tree, typed text or —
  with the new `ui type --sensitive` — only its length) under
  `<session>/actions/`, linked from the journal via the `detail` key.
- `flow create --from-session <id|current>` compiles the journal + details
  into a validated canonical flow: proven selectors verbatim, explicit
  `--index` carried as explicit `index`, sensitive input as `${SECRET_n}`
  (never stored, credential-shaped fields auto-detected), the final
  verifying `ui find` as the closing assertion, coordinate taps and
  point swipes reported as warnings instead of approximated; the response
  includes a quality report and the exact replay command.
- End-to-end proof in tests: a fake-driver session records, compiles,
  passes `flow check`, and replays green with `--secret` — with the secret
  absent from every artifact.


## [0.22.0] - 2026-08-15

### Added
- Maestro Core Profile import/export (`flow import`, `flow export --format
  maestro`). Regex-by-default matching converts honestly (metacharacter-free
  patterns become `match: exact`; real patterns anchor as `^(?:...)$` regex);
  everything outside the profile — scripts, JS interpolation, point
  coordinates, random input — refuses with a positioned
  `unsupported_flow_command`, and an ambiguous conversion never produces a
  file that silently means something else. Imports validate end-to-end
  before they are written.


## [0.21.0] - 2026-08-15

Flow v1 surface completion; ten executor/language defects fixed.

### Added
- Relational selectors: `above`, `below`, `leftOf`, `rightOf` (pure edge
  geometry against a provably unique anchor), `childOf` (ancestors),
  `containsChild` (direct children) — powered by an additive `parent` ref
  every compact-node snapshot now carries.
- `focused` selector/state field on both platforms; iOS `AXFocused` was
  misfiled under `focusable` and is now mapped correctly (iOS `focusable`
  reads false — the platform has no such concept).
- Commands: `longPressOn` (Android zero-distance swipe / idb `--duration`),
  `doubleTapOn`, `setOrientation` (Android `user_rotation`; refuses on iOS;
  invalidates the executor's cached screen size), `retry:` (explicit,
  max 3 attempts, `onlyOn` code filter, mutations demand
  `allowMutations: true`, no nesting/runFlow inside, every attempt in the
  journal and events), `group:` (labeled boundary events).
- CLI: `ui tap --duration MS` long-presses via the same adapters.


## [0.20.2] - 2026-08-15

Flow DSL v1: composition, suites, packaging.

### Added
- `runFlow` execution: children run inline with the root `appId` inherited
  and their own env frame (child header env < runFlow env < `--env` <
  secrets); child hooks do not run; the graph was already statically
  contained and cycle-checked.
- Hooks: `onFlowStart` aborts the run when it fails; `onFlowComplete` runs
  after pass and fail with each command isolated — failures are reported as
  `hook_failures` and never mask the primary outcome; failure evidence is
  captured before cleanup.
- `when:` conditions on runFlow (platform / visible / notVisible /
  envEquals, AND semantics); a false condition skips with the reason.
- Tag-filtered directory suites: `flow run <dir> --include-tag --exclude-tag`.
- Remaining commands: `scrollUntilVisible` (bounded, single-fire swipes),
  `assertEnabled`, `assertChecked`, `setLocation`, `setPermissions`,
  `addMedia`.
- Evidence policy honored: `mode: always` captures per step,
  `beforeMutation`/`afterAssertion` in custom mode, `minimal` disables
  automatic captures; unsupported collect kinds warn.
- The CI emulator smoke now ends with a real
  `flow run tests/fixtures/flows/settings_smoke.yaml`.
- New `mobile-flow` skill (the 24th) + routing/docs sweep.

## [0.20.1] - 2026-08-15

Flow DSL v1: the executor.

### Added
- `autonom flow run <file>` — executes one flow against the active session:
  pre-flight against the resolved target before any mutation, polling
  assertions (`time.monotonic`, injectable clock, default 10 s / 500 ms),
  single-fire mutations (a tap polls only while zero nodes match, then the
  ambiguity-refusing selection applies once), `--env`/`--secret`
  (values never enter artifacts), `--events` NDJSON streaming, `--dry-run`.
- Failure taxonomy: exit `1` + `failure_class: test_failure` on stdout for
  assertion timeouts and selector misses; exit `2` with an additive
  `failure_class` field for definition/infrastructure errors.
- Per-run `flows/<run_id>/events.ndjson` (versioned envelope, chmod 600),
  slim `flow_step` journal lines, failure evidence (screenshot + hierarchy).
- `role` selector field in the shared engine and `--role` on `ui find|tap`
  (additive; the 0.4.0-compat path is regression-tested).
- `ui.tap`/`ui.swipe` accept a cached `screen=` size, removing the extra
  accessibility dump per action on iOS.
- Contract probes `flow_check`, `flow_run_pass`, `flow_run_test_failure`
  (golden extended by hand; the probe harness now reads stdout for exit-1
  reports).

### Fixed
- The journal choke point recorded handlers that returned nonzero as
  `ok: true`; it now journals the real outcome (`doctor --strict`,
  `flow fmt --check`, and `flow run` test failures were all affected).

## [0.20.0] - 2026-08-15

Flow DSL v1: the language and its static tools
(versions 0.16–0.19 were not released).

### Added
- `scripts/autonom_lib/flow/` — a stdlib-only strict YAML-subset flow
  language: positioned parser (every rejected construct carries
  `file`/`line`/`column`/`reason`), typed command registry with mutating
  flags and failure classes, `runFlow` graph validation with
  symlink-resolved workspace containment and cycle refusal, and a
  deterministic canonical emitter.
- CLI verbs `flow check`, `flow fmt [--write|--check|--diff]`, `flow list`.
- `docs/FLOW.md` — the language reference, with its surface machine-checked
  against the registry by `tests/test_docs_flow_surface.py`.
- New `error_code` family `flow_*` (network capture's `flow_not_found` is
  untouched and reserved to it).
- Test corpus and suites: parser accept/reject table, canonical round-trip
  and idempotence properties, schema and validator rules, bare-host entries.

## [0.15.2] - 2026-08-15

Reliability and release-engineering foundation. No CLI verbs or flags changed.

### Added
- GitHub Actions: `checks` (full `run_checks.sh` on ubuntu + macOS with pinned
  Python/Node, mandatory shellcheck, actionlint), `android-smoke` (real API-30
  emulator driving the Settings app through the CLI on pushes to main), and
  `release` (tag-gated tarball + `SHA256SUMS` upload).
- `tests/env_isolation.py` — shared save-and-restore environment sandbox for
  tests, plus first/last alphabetical guard modules that fail the suite when
  any test mutates `os.environ` without restoring it.
- `docs/COMPATIBILITY.md` — the written CLI compatibility policy that the
  contract golden, docs-surface gate, and error-code rules already enforce.
- This changelog.

### Fixed
- Test isolation: `tests/test_devices_lifecycle.py` and two sites in
  `tests/test_network.py` deleted ambient `AUTONOM_HOME` (and, in one case,
  `CI`) from the process environment instead of restoring them; six more test
  call sites reached the operator's real `~/.autonom` when `AUTONOM_HOME` was
  unset. The suite now leaves the environment and the real machine store
  untouched, in any test order.
- `scripts/build_release.sh`: version is read via the library (the same
  resolver `validate_plugin.py` trusts) instead of a brittle grep; required
  bundle files are pre-flighted loudly instead of silently skipped; checks run
  before staging; `dist/SHA256SUMS` is emitted.
- `scripts/run_checks.sh` redirects `AUTONOM_HOME` to a scratch directory for
  the whole run, prunes `dist/` from shell sweeps, and can require shellcheck
  (`AUTONOM_REQUIRE_SHELLCHECK=1`, set by CI).

## [0.15.1] - 2026-08-07

Initial public baseline (commit `c63e32e`): session/device lifecycle, UI
tree/find/tap, screenshots with embedded provenance, logs and crash access,
consent-gated network interception with redaction and HAR export, process
registry, journal, and 23 portable agent skills.
