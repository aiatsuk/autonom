# Tools drawer

The Tools toggle in the toolbar opens a drawer with five tabs for the
Canvas's own target: App, Simulate, Network, Mocks and Logs. Read this when a
person or an agent changes permissions, location, simulations, capture, mocks
or reads the log feed through the page or through `POST /tools/call`.

On a desktop-width page the drawer takes the inspector's column (wider, about
440-520 px) and does not cover the device; the inspector and the drawer are
not open together, and the inspector toggle closes the drawer. At 760 px and
narrower it is the shared bounded overlay. The tabs are a keyboard tab list
(arrow keys, Home, End; Escape closes the drawer), light and dark follow the
system, and every device or network string is shown as text.

| Tab | What it does | Limits |
| --- | --- | --- |
| App | App id (pre-filled from the session on this target or the best-known app, editable); permissions: Android lists the app's requested runtime permissions with granted or denied and grants, revokes or resets one; iOS lists the privacy services with Grant, Revoke and Reset. App-scoped recent deeplinks, named saved locations with edit/delete. Location: latitude and longitude (checked: -90..90, -180..180) or a preset; Android reads the position back | iOS cannot read a permission or the location back, so the drawer says so and shows the last value set. The Android emulator has no location reset, so Clear is iOS only; its position moves only once an app subscribes to location updates, and the location line says whether the fix was delivered or only requested |
| Simulate | Push on both platforms: set it up and press Send (App, Title, Body, Subtitle on iOS, Badge, Sound, Silent, Data key/value rows for the link key your app reads, on Android Delivery "To the app" or "Notification shade only" and "Reach a stopped app", Edit as JSON with a raw APNs object on iOS, Preview through the read-only `push.compose`, Reset; at most 4 KB, checked in the page; remembered per platform in this browser, never the app id; see "Push notifications" in `mobile-session`), biometrics (iOS Face ID/Touch ID enroll, unenroll, success/failure; Android fingerprint readiness, enrollment settings and success/failure with configurable IDs), battery level and reset (iOS also its state), network online/offline (Android), appearance light/dark, text size, Android animation disable/restore | These controls only, and only on an emulator or Simulator; the result says whether the device confirmed the change |
| Network | Capture status (proxy, device attached yes/no/unknown, recent requests), Start capture starts the proxy and attaches the device after confirmation; Stop capture restores the previous proxy before stopping. These are the two capture controls. Unknown attachment can only be refreshed; a live request list (polled once a second while the tab is visible) with host, method, status and mocked filters; details from the redacted previews; Mock this fills the Mocks form | Needs an Autonom session on this target (`autonom session start` with the Canvas's `--serial`/`--udid`); without one the tab shows that hint and does not start a session. No raw `--capture-bodies` and no system CA installation. Details show redacted previews of at most 2 KB; Pretty also formats marked incomplete JSON. Copy loads complete redacted UTF-8 text on demand, up to 4 MiB per body. New captures retain it in private session `network/copy-bodies/` files; old truncated captures require recapture. Binary/oversized/unavailable bodies are reported explicitly |
| Mocks | The mock list with hit counts, add, edit, enable, disable, remove, and Clear all after a confirmation; validation errors are shown with their code | Mocks apply to every Autonom session on this computer (the drawer says so). Hit counts count the session on this target (0 without one). Status 100-599, body at most 32 KB |
| Logs | The live device log, optionally for one app package (iOS: process or bundle), with a level filter, a text filter, Pause (keeps polling, stops drawing), Clear and auto-scroll unless you scrolled up | At most 2000 rows in the page; the Canvas keeps the last 2000 lines (at most 1 MiB) and counts the lines it evicted before the page read them. On iOS the feed follows the current session's log stream, so it starts when that session is on this Simulator and was started with `--log-stream`; otherwise it says how to start one |

## Control and outcomes

Device changes (permissions, location, simulations, capture, mocks) follow
the handoff rules of input: while input is paused or another origin holds
control they are disabled with the reason, and the Canvas refuses them with
403 `control_refused`. Reads and the log feed are not refused for control.

A change that gets no answer within 60 s is reported as an unknown outcome and
is not retried, because a retry could apply it twice. The panel reads its
state again where the device can report it.

## What runs behind it

The drawer talks to one tools process (`scripts/autonom_canvas_tools.py`,
NDJSON over stdio). It is separate from the input bridge, so slow panel work
does not delay input or the stream. While the Logs tab is open, one
`autonom logs follow --source device` child feeds it. Both use the same
`autonom_lib` functions as the CLI and stop with the Canvas; the log child
also stops 60 s after the last read and when the drawer closes.

## Routes

They sit behind the same authorization and CSRF as every other route.

- `POST /tools/call` `{"op","payload"}`: the ops `context`, `permissions.list`,
  `permissions.set`, `location.get`, `location.set`, `location.clear`,
  `simulate`, `biometric.status`, `push.compose`, `network.status`,
  `network.capture`, `network.start`, `network.attach`, `network.detach`,
  `network.stop`, `network.requests`, `network.request`,
  `mocks.list`, `mocks.add`, `mocks.update`, `mocks.enable`,
  `mocks.disable`, `mocks.remove`, `mocks.clear`.
  - 200 `{"ok":true,"result"}` on success.
  - A refusal keeps the library's `error_code`, `error`, `hint` and
    `capability` with 400 (invalid input, consent), 404 (unknown mock, flow or
    app), 409 (unsupported here, no session on this target) or 502.
  - 403 `control_refused`; 504 `timeout` after 60 s; 502 `tools_unavailable`
    when the tools process is gone (the next call starts it again, at most
    once per 10 s).
- `GET /tools/logs?after=<seq>&limit=<1-500>`: `running`, `package`, `lines`
  (each with its `seq`), `next`, `dropped` (the lost lines between `after`
  and `next`, each counted once when `next` is passed back as `after`) and
  `error`.
- `POST /tools/logs` `{"active": true|false, "package": null|"<id>",
  "match": null|"<text>"}`: starts, restarts for another package or match, or
  stops the feed. `match` (1-200 printable ASCII characters) keeps the lines
  holding that text, case-insensitively, at the source (`logs follow
  --grep`), so a device that logs faster than a reader reads (a booted iOS
  Simulator) cannot push those lines out of the ring.

`/status` `tools` reports `available` and `logs.running`/`logs.package`.

## What is journaled

Every device change is journaled into the session on this target as
`canvas <op>` with its origin. Mock bodies, push payloads, push messages and
log text are kept out of the journal (lengths only: `payload_len`,
`message_len`); this keeps secrets and personal data out of session files. A
push Preview (`push.compose`) is not journaled at all, the Canvas writes no
log text to disk, and the push form keeps its message in this browser's
storage only, never the app id.
