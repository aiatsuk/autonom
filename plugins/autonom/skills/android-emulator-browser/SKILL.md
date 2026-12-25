---
name: android-emulator-browser
description: "Mirror and control an Android target or iOS Simulator in a browser through the authenticated Autonom Mobile Canvas: live H.264 decoded with WebCodecs and real-time input from scrcpy on Android and from an idb_companion on the iOS Simulator, with screenrecord and screenshot fallbacks."
model: inherit
---

# Mobile Canvas browser

The Canvas streams one explicit target into a localhost browser page, so a
person can watch it live, take over the screen, and so you can leave visual
proof. Use it when a human wants to see or drive the device, or when you need
a live picture and real-time input. For finding and tapping elements by
meaning use `autonom ui` (the `mobile-screen` skill); for sessions see
`mobile-session`; for traffic and mocks outside the page see `mobile-network`.

Install and launch the app first. HTTP input (`/tap`, `/swipe`, `/key`,
`/text`) uses the same Autonom action pipeline and journal as CLI input. On the
scrcpy and idb transports the Canvas writes streamed input to the device
itself (the scrcpy control socket, or the HID stream of the Simulator's idb_companion),
because a process hop per pointer move is too slow, and then journals one
record per completed action through the same bridge. The browser is not a
second runner.

The setup is done when the page is open, the picture moves (the `fps` in the
caption under the device on scrcpy and idb, the Stream `Frames` count
otherwise), and you can name the transport in use. See "Evidence to record" for
what to keep.

Deeper detail lives in `references/`, read on demand:

| File | Read it for |
| --- | --- |
| `ios-idb.md` | the iOS idb stream, input, pinch, clipboard, restarts |
| `input-and-clipboard.md` | scrcpy page, keys, text, device clipboard, scripting `/ws/control` |
| `tools-drawer.md` | App, Simulate, Network, Mocks, Logs tabs and `/tools/*` routes |
| `control-and-journal.md` | handoff, host lease, `control_held`, journal records |
| `display-and-setup.md` | Display menu, size presets (`wm`), Rotate, Setup checklist |
| `performance.md` | frame-rate measurements and the `--max-size` trade-off |

## Launch

```bash
autonom canvas serve --platform android --serial <adb-serial> --transport auto

autonom canvas serve --platform android --serial <adb-serial> --transport scrcpy --max-size 1024

autonom canvas serve --platform ios --target <simulator-udid> --transport auto

autonom canvas serve --platform ios --target <simulator-udid> --transport screencap
```

Each of these starts a workspace Canvas with that target in its first tab (see
Workspace below): the page can attach other running devices, boot new ones and
show up to four side by side. If the workspace is already running, the command
attaches the target to it and prints its URL instead of starting another
(`already_running: true`, the attach result under `devices`). Add `--single`
for the one-device page of before (no tabs, attach or boot), owned by the
session on that target.

Open the printed fragment-token URL in the agent browser panel. The page
exchanges it for an HttpOnly cookie and removes the fragment; a reload keeps
the session through the cookie. The startup lines name the chosen transport
and, for `auto`, why a faster one was skipped. Leave the process running and
confirm the picture moves before calling the setup successful.

Stop the Canvas with Ctrl+C in its terminal. For a background run, send
SIGTERM to the `autonom canvas serve` process (a job started in the background
from a script ignores SIGINT), or run `autonom canvas stop`, which finds the
Canvas from its discovery file and asks it to stop. Stopping ends the scrcpy
device server, removes its `adb forward`, and puts back the display size and
density if the Canvas changed them (see `references/display-and-setup.md`); on
iOS it sends Stop on the video stream and detaches from the iOS device daemon,
whose idb_companion stays until the daemon has been idle for 5 minutes. A
companion the Canvas started for itself is ended.

## Workspace: several devices, tabs, automatic sessions

```bash
autonom canvas                                   # a workspace with no device, port 3277
autonom canvas serve --port 0 --workspace qa     # another workspace on a free port
autonom canvas serve --serial <adb-serial>       # a workspace with that device in tab 1
autonom canvas serve --device android:emulator-5580 --device ios:<udid>
autonom canvas serve --bootable avd:Pixel_9@5586 --shutdown-booted --install-root ~/src/app/build
autonom canvas serve --bootable-only --bootable avd:Pixel_9   # boot only the listed devices
autonom canvas list
autonom canvas attach --serial <adb-serial> [--tab <tab id or name>]
autonom canvas detach --serial <adb-serial>      # or --device-id android~<serial>
autonom canvas stop [--port N | --workspace NAME | --all]
```

Every `canvas serve` without `--single` starts a **workspace Canvas**. Without
a target it holds no device at first; with `--serial`, `--udid`, `--target` or
`--device` those devices are placed in the first tab, side by side (the tab
grows to the next layout, up to four tiles, before a new tab is made). It keeps
running when the last device or tab goes away and stops with Ctrl+C or
`autonom canvas stop`; a `session stop` does not end it. A second
`autonom canvas` for the same workspace prints the running one's URL
(`already_running: true`) and attaches the devices it names (each result under
`devices`, a refusal with its `error_code` and `hint`).

The page has in-page tabs (at most 8), each a split of 1-4 tiles with its own
URL `/c/<tab id>`, so a tab can also open in its own browser window. An empty
tile is a picker: running targets with Attach, devices already in another tab
with "Move here" (a device lives in one tab), and devices to boot with Boot:
the `--bootable` entries first (an `@PORT` is kept), then every other AVD and
available iOS Simulator of this machine (listed again every 30 s);
`--bootable-only` keeps the list to the `--bootable` entries. A Canvas holds at
most 8 devices.

- **Sessions are automatic.** Attaching starts an Autonom session for that
  device (`session start --alongside`, not written to `current.json`) or reuses
  the live session on that target; detaching ends the sessions the Canvas
  started. An agent's `--serial X` commands bind to the session on X, so both
  journal together. A tile shows "No Autonom session: …" with Reconnect when
  the start failed, and "Session stopped" (input refused, `session_stopped`)
  when its session was stopped elsewhere. `autonom session list` shows every
  live session.
- **Shared control.** A person's first input on a tile takes that device's
  control lease, so agents on it are refused until it is released or idle
  (`--control-idle`, default 120 s); see `references/control-and-journal.md`.
- **Focus.** One tile is focused (click it, or Ctrl+Alt+1..4; Ctrl+Alt+Left/Right
  switch tabs). It streams at full rate; the others drop to at most 30 fps and
  1024 px (Android) or half scale (iOS), and tiles of tabs no window shows stop
  streaming.
- **Isolation.** A crash or a dead action bridge in one device restores that
  device alone; an offline target turns its tile amber and comes back by
  itself.
- **Persistence.** Tabs and the devices attached at stop are saved per
  workspace; a restart restores the tabs and attaches the devices that are
  running. `--ephemeral` neither reads nor saves the file.
- **Actions drawer** (single-device Canvas and per workspace tile, next to
  Tools): screenshot, recording (up to 180 s), install a build from an
  `--install-root` folder (no upload; without a root it explains the flag),
  launch, open link, app language, and a gallery of the captures in
  `~/Downloads/Autonom/<device>/` (`--captures-dir`, `AUTONOM_CAPTURES_DIR`; at
  200 files or 2 GB the oldest are deleted and the gallery says so). Open in
  Finder opens that device folder on macOS. The single-device drawer shows
  Capture and Gallery; workspace tiles also expose app/install actions. The
  command log and the Setup checklist sit under Activity.
- `canvas attach`/`detach` answer with the API's own `error_code` and `hint`
  (`tab_full`, `device_in_other_tab`, `target_not_found`, `device_limit`, …);
  `canvas_not_found` and `canvas_ambiguous` mean no Canvas or several matched.

## Transport modes

| Mode | Android | iOS Simulator |
| --- | --- | --- |
| `auto` | scrcpy when a scrcpy-server 4.1 is found, else `screenrecord` + ffmpeg, else `screencap`; `/status` `fallback_reason` names what was skipped and why | idb when idb_companion is found, else screenshots; `/status` `fallback_reason` says why |
| `scrcpy` | the device's own H.264 from scrcpy-server 4.1, decoded in the page, with real-time input; refuses to start (`canvas.scrcpy`) without a usable server | refused |
| `idb` | refused | the Simulator's H.264 from an idb_companion (the iOS device daemon's, else the Canvas's own), decoded in the page, with real-time input; refuses to start (`canvas.idb`) without idb_companion |
| `screenrecord` | device H.264 → ffmpeg → MJPEG; fails loudly when ffmpeg or device H.264 output is missing | refused |
| `screencap` | multipart screenshots, at most 10 fps, no ffmpeg | `simctl` screenshots |

Device H.264 support is probed by running `screenrecord --output-format=h264`
for a second, because Android 16 (API 36) no longer lists that hidden option in
`screenrecord --help`. When the probe succeeds Android also exposes
authenticated Annex-B H.264 at `/stream.h264`. iOS screenshots use public
`simctl` with idb input; pixel-to-point mapping is handled by the Canvas status
channel. All multipart pages of one Canvas share one capture loop.

### Frame rate, size and bit rate

- `--fps` caps the multipart stream (default 15). It applies to scrcpy and idb
  when given. Otherwise scrcpy is capped at 30 for software encoders and 60 for
  hardware or unknown ones, and idb has no fixed rate. Both send frames when
  the screen changes.
- `--max-size` is the longer side of the scrcpy video and the width of the
  MJPEG stream; `--max-size 0` is native size. The idb stream ignores it: its
  size follows the largest visible tile, up to full resolution. The
  screenrecord stream keeps 1280 unless `--max-size` says otherwise (0 there is
  4096 wide).
- Without `--max-size`, scrcpy follows the device's H.264 encoder. Before its
  first stream the Canvas runs the pushed scrcpy-server once per device with
  `list_encoders=true` (at most 3 s, the answer kept for restarts). Software
  encoders (`(sw)`, as on every emulator) cap the longer side at 1280, a
  hardware encoder (`(hw)`, as on phones) streams native size, and a list that
  fails or says neither keeps 1280.
- The Canvas prints the choice (`Stream size: 1280 on the long side (software
  H.264 encoder c2.android.avc.encoder)`). `/status` `scrcpy` reports
  `max_size` (0 is native), `max_size_source` (`explicit`, `encoder` or
  `default`), `encoder` and `encoder_name`, and the Android `state` message
  carries `max_size` and `encoder`; all are null until the first session
  chose. They describe the transport in use: once `auto` has fallen back,
  `/status` `scrcpy` names no size, `screenrecord_max_size` gives the width the
  screenrecord stream is scaled to (null on any other transport), and the
  `state` message carries that width with `encoder` null, or nulls on
  screencap.
- `--bit-rate` defaults to 12 Mbit/s, on idb and screenrecord too. A lower rate
  leaves fewer bits for each frame at 60 fps.

For frame-rate numbers and the `-gpu host` advice see `references/performance.md`.

## scrcpy-server

The Canvas speaks the scrcpy 4.1 protocol and does not download the server.
It uses the first source that is set and reports a broken one instead of
trying the next:

1. `--scrcpy-server PATH`, with `--scrcpy-version 4.1` when the file name does
   not say `scrcpy-server-v4.1`;
2. `AUTONOM_SCRCPY_SERVER`;
3. `SCRCPY_SERVER_PATH`;
4. `scrcpy` on `PATH`: the server installed beside it
   (`<prefix>/share/scrcpy/scrcpy-server`, found through Homebrew's symlink),
   at the version `scrcpy --version` prints.

A file named by a variable takes its version from its name alone
(`scrcpy-server-v4.1`, optionally `.jar`); `4.1-rc1` is not 4.1. `autonom
doctor` shows the same resolution under `optional_tools.scrcpy` (`source`,
`server_path`, `version`, `ready`, `install_hint`) and does not fail `--strict`
over it. Install with `brew install scrcpy`, `sudo apt-get install scrcpy`
(distribution packages may predate 4.1), or `scripts/bootstrap.sh --install
--with-scrcpy`. Another scrcpy release turns the transport off: `auto` falls
back and says why.

## iOS Simulator fast transport (idb)

On the iOS Simulator `--transport auto` prefers `idb` when it finds
idb_companion: `--idb-companion PATH`, else `AUTONOM_IDB_COMPANION_BIN`, else
`idb_companion` on `PATH`. `AUTONOM_IDB_COMPANION` is not read for this: it is
the `host:port` of a remote companion that every `autonom ui` idb call uses, so
a binary path there breaks those calls. A flag or variable that names no
executable is reported in `fallback_reason`, not skipped. Install with
`brew install facebook/fb/idb-companion`. `--transport idb` refuses to start
without it (`tool_missing`, `capability: "canvas.idb"`); on Android it is
refused. Streaming, input, pinch, clipboard and restart behavior are in
`references/ios-idb.md`.

## The page

The toolbar holds Canvas settings on the left, with Tools, Device actions and
Inspector. The device frame follows the video's aspect ratio without masking
its corners. The caption reports rendered fps (zero when no new frames arrive),
round-trip time and transport.

- **Dock.** The compact dock offers Back, Home, Recent apps, Screenshot,
  Start/Stop recording, Rotate and Power; iOS keeps its supported subset.
- **Inspector.** It has a text field and Send, a volume row, a grid of device
  actions, and Stream metrics with technical Details
  and Diagnostics. Device controls keep accessible names and check
  transport/lease availability.
- **Narrow windows.** At 760 px and narrower, Tools, Device actions and
  Inspector share one bounded right-hand overlay; fields and buttons keep
  desktop density, and the Inspector does not move below the device. Escape and
  each panel's close button dismiss it.
- **Settings.** Canvas settings groups Theme (Auto/Light/Dark) and Android
  Device dimensions in compact rows, and closes with Escape, its close button,
  or a click outside. The theme is browser-local, synchronized across workspace
  tiles; Auto tracks the system. Device settings offer a frame on/off switch
  tied to the selected model; missing original assets are reported explicitly
  and no generic frame is substituted. A workspace exposes Device settings and
  Inspector per tile, and its general settings hold the shared theme. Panel
  buttons track closes from inside the embedded page, including Escape. The
  display preset menu anchors to its trigger.
- **Stable ids for scripts.** The element ids `video`, `screen`, `status`,
  `text`, `clipboard`, `device` and `refresh`, and `window.autonomCanvas`.

### Keyboard shortcuts

Simulator.app chords, Cmd on macOS and Ctrl elsewhere, while the screen or the
page has focus and focus is not in a text field of the page:

| Chord | Action |
| --- | --- |
| Cmd+Shift+H | Home |
| Cmd+L | Lock (Power) |
| Cmd+Up / Cmd+Down | Volume up / down |
| Cmd+Left / Cmd+Right | Rotate (Android; iOS shows "Rotate is not available on iOS yet" and sends nothing) |
| Cmd+S | Screenshot, as the Actions drawer's button |
| Cmd+R | Start or stop recording, as the Actions drawer's button |
| Cmd+Backspace | Back (Android) |
| Cmd+O | Recent apps (Android) |

A shortcut runs its button's own path (`{"t":"system","op":...}`, or the
drawer's `capture.screenshot` / `record.start` / `record.stop` calls) and stops
the browser's own action (save page, reload); it does not reach the device as
a key event. Every other chord behaves as before: Android gets it with META or
CTRL meta state (Cmd+A goes as A with META), iOS ignores it, Cmd/Ctrl+V pastes
and the workspace's Ctrl+Alt+1..4 and Ctrl+Alt+Left/Right work, also inside a
tile. Tooltips name the chord ("Home (⌘⇧H)") and Device settings lists the
platform's shortcuts (10 on Android, 6 on iOS).

## Input in short

- **scrcpy:** pointer down/move/up/cancel live (up to 10 touches), Ctrl- or
  Alt-drag as a two-finger pinch, wheel as scroll events, keys with Android
  meta state, Unicode through the text box (300 UTF-8 bytes per entry, longer as
  a paste). Full key rules, the clipboard path and the ordering wait after a
  paste are in `references/input-and-clipboard.md`.
- **Delivery is not acceptance.** A `text` or `paste` journal record means the
  text was sent, not that the app took it. A paste needs an app that handles
  `KEYCODE_PASTE`, so check the field (`autonom ui find` or a screenshot) when
  it matters.
- **Scripts.** `/ws/control` takes JSON messages (touch, scroll, key, text,
  paste, system, control, display) and `window.autonomCanvas.send(message)`
  sends one without synthesizing pointer events; the message list is in
  `references/input-and-clipboard.md`.
- **Handoff.** `pause`, `resume`, `takeover` and `release` govern WebSocket and
  HTTP input alike. A refused message gets an error naming the owner and does
  not reach the device. Between processes, each device has a control lease: a
  person's first input takes it and agent commands are refused `control_held`
  until it is released or idle. If an agent run was interrupted, check
  `autonom control status` and re-run once the device is free. Details in
  `references/control-and-journal.md`.

## Journal

The Canvas journals into the current Autonom session when that session is on
the same target. With no current session, or one on another device, every
action still runs and nothing is journaled, so start `autonom session start
--serial <adb-serial>` on the Canvas target first to keep a record. Each
completed scrcpy or idb action is one `ui gesture|scroll|key|text|paste|system|control`
entry with its origin and `transport`. Page text and key presses are journaled,
so type secrets with `autonom ui type --sensitive`. The record table and the
backpressure limits are in `references/control-and-journal.md`; Tools drawer
changes are journaled as `canvas <op>` without mock bodies, push payloads or
log text (`references/tools-drawer.md`).

## Security

- The Canvas binds `127.0.0.1` with a random token by default. Do not expose it
  publicly: anyone with a forwarded port and the bootstrap token can drive the
  device.
- Every request and WebSocket upgrade must carry `Host: 127.0.0.1:<port>` or
  `localhost:<port>` (DNS-rebinding guard), so a forward must keep the port.
- A WebSocket upgrade needs the session cookie plus that session's `csrf`
  query value and the Canvas `Origin`, or the token (`?token=` or
  `Authorization: Bearer`). A foreign `Origin` is refused whatever it carries.
- The page cannot be framed (`frame-ancestors 'none'`, `X-Frame-Options:
  DENY`, framed loads refused), and a reload gets its CSRF value back from the
  Canvas's own origin alone.
- Messages are validated strictly (finite numbers, ranges, enums, a key
  allowlist, sizes) before anything reaches the device.
- Memory stays bounded under load, but input is not rate-limited: a client that
  already holds the token or cookie can flood the control socket and make input
  slow, delay journaling, or get closed (1013). That is accepted, since such a
  client can drive the device anyway.
- `--no-auth` is for isolated local debugging; it removes the token check.

## Evidence to record

For a report that ends the work, keep: a side-panel screenshot, platform and
target id, the Diagnostics panel's transport and decoder lines,
`fallback_reason`, `scrcpy.version`/`scrcpy.source`,
`scrcpy.max_size`/`scrcpy.encoder` (the stream size and the encoder behind it)
(`idb.companion_path`/`idb.source` and `idb.streams_opened` on iOS), the display
preset, size and density from `/status`, package/activity, variant, control
owner, and the exact flow replayed. For Tools drawer work, record the ops
called and their results, leaving out mock bodies, push payloads or messages,
and log text.
