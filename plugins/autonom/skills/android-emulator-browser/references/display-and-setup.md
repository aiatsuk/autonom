# Display menu, display size, rotation and the Setup checklist

Read this when you change the stream's frame rate or size, switch an Android
screen to a preset size and density, rotate the device, or need the Setup
checklist's behavior.

## Display menu (stream rate and size)

Device settings → Display: Frame rate 60, 30 or 15 fps (iOS also On change:
frames only when the screen changes) and Size Full or Half (Android half the
long side used at full size; iOS half scale), for this device only.

- The page sends `{"t":"stream","fps":15,"size":"half"}` on `/ws/control`
  (`fps` null keeps the stream's own rate). The reply is
  `{"t":"stream","ok":true,"applied":{...}}` or an error naming the allowed
  values (fps 45, or fps 0 on Android, is refused).
- iOS changes the companion stream in place, without a reconnect. Android
  restarts scrcpy and the page shows "Reconnecting…" until frames return (at
  most 10 s), at most one restart per 3 s.
- The choice is kept in the browser under `autonom.canvas.display.<device id>`
  and sent again when the control socket opens, so a reload keeps it. An
  unfocused workspace tile uses the lower of the choice and the background
  profile (30 fps, half size).
- `/status` `stream_settings` (`choice`, `fps`, `max_size`, `scale_factor`) and
  the device summary's `display_choice` report it. Without a choice, the
  defaults and `--fps` / `--max-size` apply unchanged.

## Display size (Android)

The Canvas switches the target's screen size and density with `wm size` and
`wm density`, on its own serial (`adb -s <serial>`). The emulator, the Canvas,
its device server and open pages keep running.

| Preset | Label | Size | Density |
| --- | --- | --- | --- |
| `small` | Small phone | 720x1280 | 320 |
| `pixel-10` | Pixel 10 | 1080x2424 | 420 |
| `pixel-fold` | Pixel Fold (open) | 2208x1840 | 420 |
| `pixel-fold-closed` | Pixel Fold (folded) | 1080x2092 | 420 |
| `tablet` | Tablet (API only) | 2560x1600 | 320 |
| `default` | Device default | the target's own | the target's own |

A preset runs `wm size <W>x<H>` then `wm density <D>`; `default` runs
`wm size reset` and `wm density reset`. Both values are then read back and
reported as they are in effect.

- **Size menu.** The toolbar's Size button opens a list of the five presets
  with their sizes, the one in effect checked; on wider windows the current
  size and density show beside it. It opens with a click, Enter or the arrow
  keys; arrows, Home and End move, Enter or a click chooses, and Escape, Tab or
  a click elsewhere closes it unchanged. It is disabled while this page cannot
  send input (paused, or another origin holds control) and while a change
  runs, and it is not shown on iOS. A choice goes over `/ws/control` on scrcpy
  and `POST /display` otherwise, and every open page then shows it. "Other
  size" means the device carries an override this Canvas did not make.
- **Agent API.** `{"t":"display","preset":"<id>"}` on `/ws/control` (scrcpy),
  or `POST /display` with `{"preset":"<id>"}` on every Android transport,
  under the same token or cookie plus `X-Autonom-CSRF`, Host, Origin and
  handoff rules as other input (`X-Autonom-Origin: agent` for an agent over
  HTTP). The answer comes once the change has read back:
  `{"t":"display","ok":true,"display":{"preset","width","height","density"}}`
  on the socket, `200 {"ok":true,"display":{...}}` over HTTP.
- **Refusals** run no `wm` command: an unknown preset (400, naming the valid
  ids), iOS (400, `Display presets are Android-only`), paused or owned by
  another origin (409, as for other input), a stopping Canvas (503). On the
  socket a refusal is an `error` with `for: "display"`.
- **Order.** Changes run one at a time, in arrival order with HTTP input. At
  most one waits: a newer request takes its place at the end of the queue, and
  the replaced one is answered `superseded` (`superseded: true`, HTTP 409)
  without running anything. Before a change the Canvas lifts every held finger
  and key, as a takeover does.
- **Failures.** A `wm` command that fails, or a read-back that differs from the
  preset, answers 502 (an `error` on the socket) naming the failed command and
  the size and density in effect. The Canvas keeps running, and a later change
  or the restore at stop still works.
- **Picture.** scrcpy-server follows with a new video size and key frame,
  without a restart or reconnect; as for a rotation, a finger still down is
  lifted, and a touch sent for the old size is dropped rather than landing in
  the wrong place. screenrecord restarts its shared capture; screencap needs
  nothing. HTTP taps use the size read back. While a preset is in effect,
  Autonom `ui` commands and screenshots see the new size too.
- **Status.** On Android `/status` `display` carries `width`, `height`,
  `density`, `preset` and `presets` (`id`, `label`, `width`, `height`,
  `density`; `default` has no numbers), from a `wm` reading at most 2 s old.
  `preset` is a preset id once its commands succeeded and the read-back matches
  it, `default` with no override, and `null` for an override this Canvas did
  not make. `state` messages carry `presets` and, from a reading at most 2 s
  old, `preset` and `density`. Each change prints `Display: <preset> <W>x<H> @
  <density>` and writes one `ui display` journal record.
- **Restore at stop.** Before its first change the Canvas records the target's
  size and density overrides, or their absence. On SIGINT, SIGTERM or SIGHUP it
  puts exactly those back (re-applying an earlier override, or resetting)
  within the 3 s shutdown budget, before it exits. It waits for a change
  already running; queued input and queued changes are dropped. It prints
  `Display restored: <W>x<H> @ <density>` (or `Display restore failed: ...`
  with what is in effect) and journals one `ui display` record with origin
  `system` and preset `restore`. A Canvas that changed nothing runs no `wm`
  command at stop.

Limitations, because a hard kill leaves the device changed:

- A Canvas killed with SIGKILL, or one that crashes, cannot restore: the device
  keeps the preset. Check with `adb -s <serial> shell wm size` and `wm density`
  (an `Override` line means a change is still in effect) and put it back by
  hand:

  ```bash
  adb -s <serial> shell wm size reset
  adb -s <serial> shell wm density reset
  ```

  For a device that had its own override before, set those values again
  instead (`wm size <W>x<H>`, `wm density <D>`).
- Two Canvases on one device: the second records the first one's preset as its
  original and puts that back when it stops. Stop them in the reverse order of
  their first display change, or reset by hand as above.

## Rotate (Android scrcpy)

Rotate switches the default display between portrait and landscape with
WindowManager.

- On Android 12+, which supports wm fixed-to-user-rotation, it temporarily
  locks manual rotation and overrides app-requested orientation, so the sensor
  or launcher cannot undo the click. Older Android without that WM command
  keeps the scrcpy rotation request, which auto-rotate can still undo.
- The button waits for rotation read-back. A failure is shown and the settings
  found before the first Rotate are put back.
- The original user rotation mode, stored rotation and app-orientation policy
  are kept per device and restored when that device is detached from a
  workspace Canvas, when it is reconnected, and when the Canvas stops, as
  display presets are. A Canvas killed with SIGKILL cannot restore them.

## Setup checklist

The Actions drawer's Activity tab lists the device tools: Android (adb,
emulator, scrcpy-server), iOS (xcrun simctl, idb_companion) and Optional
(ffmpeg, mitmdump), each OK, Problem or Missing.

- An item that is not OK shows its fix command with Copy. The command comes
  from the `fix` field of the `/api/health` entry (as `autonom doctor` prints
  it) and is shown and copied, not run.
- While the tab is visible and an item the device's platform needs is not OK,
  the list checks again every 5 s with `GET /api/health?refresh=1`. The Canvas
  allows one uncached check per 5 s and answers other requests from its cache
  (`cached: true`). It stops once the items are OK or the tab is hidden; an
  item that becomes OK ticks by itself.
- A workspace with no device and a needed tool missing shows Set up in its
  empty view, which opens the same checklist.
