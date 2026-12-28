# iOS input routes and the device daemon

Read this when an iOS input fails, a reply carries `transport`, `ax_backend` or
`input_confirmed`, or you are debugging why iOS input or the tree is slow or
missing. Normal work does not need it: the replies in `SKILL.md` already tell
you what to do next.

## Which tool touched the screen (`backend`)

Every input payload (`ui tap`, `ui swipe`, `ui type`, `ui fill`, `ui key`)
names its `backend`: `helper` or `adb` on Android (see the helper section of
`SKILL.md`); `idb` or `axe` on iOS. The iOS tree always comes from idb.

On Xcode 27 an idb companion built before the fix cannot load SimulatorKit, so
the tree works while input fails with `ios_hid_framework_missing`. With AXe
installed (`brew install cameroncooke/axe/axe`) the default `--ios-hid auto`
sends input through AXe instead. `--ios-hid idb|axe` (or `AUTONOM_IOS_HID`)
pins a route, and `--axe PATH` (or `AUTONOM_AXE`) names the binary; both go
before the verb. `autonom doctor` reports `ios_tree` and `ios_hid` separately
with the fix for each. On Xcode 27 with AXe carrying input, `ios_hid.ready`
stays `false` (idb's own HID) while `ios_hid.axe_ready` and `ios_ui.ready` are
`true`: read `ios_ui` and `axe_ready`. Input works, so do not give up on it.

## The iOS device daemon (`transport`)

On the iOS idb route one small Node process per Simulator, the **device
daemon**, keeps the connection to the Simulator's one `idb_companion` open. It
holds no input call open between inputs (each ends 250 ms after its last
event), so `ui type`, idb buttons and the Canvas are not blocked by it. It
starts on the first `ui` call (Node 22+ needed), serves tree reads, `ui wait
--settled`, taps, swipes, buttons and keys, and stops by itself after
**5 minutes** with no request and no Canvas attached. `ui type`, crash
reports, file pull, screenshots, a remote companion and the XCUITest route
still use the `idb` process. There is nothing to start or stop by hand:
`session stop` leaves the daemon's companion to it (it is not reported as
`companion_left_running`), and the Canvas streams on the same companion.

Each iOS reply on the idb route says how it was served:

- `transport: daemon` — the daemon answered; `transport: subprocess` — the
  `idb` process did. With `subprocess`, `transport_reason` says why the
  daemon was not used: `daemon_disabled` (`AUTONOM_IOS_DAEMON=off`),
  `node_missing`, `daemon_start_failed`, `companion_too_old` (the companion
  is older than 1.6.4) or `daemon_unreachable`. The call still worked; only
  the speed differs, and `autonom mcp serve` goes back to the daemon by
  itself (at the next call, after a minute when the daemon had gone silent or
  took over a second to refuse, or after 10 minutes when it could not start).
- `ax_backend` — which accessibility read made the tree: `ax` (native
  screens), or `axbridge` for web content (Safari, a web view, or a native
  read that covered too little of the screen). Web page text shows up only
  in `axbridge` reads. `backend` still names the input route (`idb`, `axe`).
  While an app starts or a sheet opens, a read can take up to a second
  longer: the daemon waits for `ax` to fill. So can the first read of a
  screen that `ax` never lists well (a map, a web form inside an app); the
  reads after it do not wait, also not after a tap.
- On an observed action: `input_confirmed` (the app reported the touch) and
  `method: quiet-stream`; `ui wait --settled` also answers
  `method: quiet-stream`.

## Codes

| Code | Meaning | What to do |
| --- | --- | --- |
| `input_unconfirmed` (warning) | the input was sent once; the app did not report the touch in 500 ms (1.5 s for the first touch on a new companion or after an app launch) | read the returned screen; never resend blindly |
| `input_unconfirmed` (error) | the input was sent once, but `idb_companion` never confirmed it: another client held the Simulator's input past 15 s, or the companion was lost | run `ui tree` before you repeat it; it was not sent again |
| `ios_input_blocked` (warning) | the Simulator's HID flag is set and no Device Hub runs: input is lost | have the Simulator rebooted |
| `ios_display_not_lit` (error) | the display is not lit yet (a foldable, a display change) | wait and read again, or use a device type with one fixed display |
| `companion_too_old` (`transport_reason`) | `idb_companion` older than 1.6.4 | works through `idb`; upgrade the companion for speed |

An input whose daemon reply was lost after it was written fails
`idb_companion_unavailable`, and one the companion never confirmed fails
`input_unconfirmed`. Neither is **sent again**, because the first copy may
have landed and a second one would act twice: read the screen before doing
anything else. An input the daemon could not start within its 15 s limit is
refused unsent and goes through the `idb` process once. To rule the daemon out
while debugging, set `AUTONOM_IOS_DAEMON=off`; every call then goes through
the `idb` process.
