# iOS Simulator fast transport (idb)

How the Canvas streams and drives an iOS Simulator through `idb_companion`.
Read it when `--platform ios` behaves differently from Android, or when you
debug the idb stream, input or clipboard. The launch flags and the binary
lookup are in `SKILL.md`.

## Video

- With the first page the Canvas opens one H.264 stream from the Simulator's
  companion (the iOS device daemon's, else its own on a private socket): full
  resolution scaled to the tile (1206x2622 on an iPhone 17 at full size),
  about 12 Mbit/s.
- It sends a frame when the screen changes ("On change",
  `stream_settings.fps: 0`) plus a key frame for every page that joins, so a
  still screen costs almost nothing. A fixed rate chosen in the Display menu
  is honored.
- The page decodes it with WebCodecs exactly like scrcpy video (`/ws/video`
  SESSION, CONFIG, PACKET).

## Sized to the tile, stopped when unwatched

Each page reports its tile's size and visibility on its video socket:
`{t:"watch", visible, width, height, dpr}`. A page that never says counts as
a full-size tile.

- The stream follows the largest visible tile (`/status`
  `stream_settings.scale_factor`, at most the Display choice). A resize burst
  is one restart after it settles.
- It stops within about 2 s once no tile is visible (`idb.video_stopped`;
  input stays up). A page shown again gets a key frame within 1 s. Flaps
  shorter than 500 ms change nothing.

## One stream, no leaks

Every tab shares one stream, because a second stream would halve the frame
rate of both. A tab that joins later starts at the cached last key frame.

- On change, a key frame asked for comes at once by Stop and Start on the same
  stream, at most once per interval. At a fixed rate a tab waits for the next
  periodic key frame; when none comes within 2.5 s the Canvas forces one, at
  most once every 5 s.
- Every stream ends with an explicit Stop. A stream that ends without one (a
  dropped connection, a crashed companion) may leave its encoder running
  inside the companion, so that companion is ended and a new one started,
  after 0.5 s doubling to 5 s. The same holds for a forced Stop and Start whose
  Stop cannot be written or is not answered within 2 s: no Start goes to that
  companion, so two encoders never run.
- The stream stops 15 s after the last page leaves. Stopping the Canvas
  detaches from the iOS device daemon, which ends its companion after 5 idle
  minutes. A companion of the Canvas's own (`/status` `idb.companion_source`
  `private`) is ended with the Canvas; after a SIGKILL
  `pgrep -fl "idb_companion --udid"` may show one left behind, to be ended by
  hand.

## Restart and rotation come from events

Boot state and orientation arrive as events from the iOS device daemon
(`subscribe`); the Canvas runs no timed `simctl` or orientation reads
(`/status` `idb.daemon_subscribed`).

- A Simulator that shuts down shows "The Simulator is shut down" at once
  (`idb.booted: false`, `idb.target_state`), and the stream restarts once it
  is Booted again.
- The daemon reads the orientation while a tile shows the device. With a
  daemon from before events (or `AUTONOM_IOS_DAEMON=off`) the session reads
  its own companion over gRPC while a tile shows the device, and stops
  reading when none does.
- The picture stays portrait when the Simulator rotates. The `state` message
  and `/status` `idb` carry `orientation` and `rotation` (clockwise degrees),
  and the page turns the picture upright. A finger down during a rotation is
  lifted.

## Capture

The Capture button takes the picture through the daemon's companion
(`source: companion`, no simctl process). When no daemon runs for the
Simulator or it cannot serve it, `simctl io screenshot` does (`source:
simctl`, with `fallback_reason`).

## Input

Everything below goes through one queue, in message order. Each touch, wheel,
button or pinch event is written to the HID stream, and each text typed or
clipboard set or read runs, before the next item starts, so input sent after
text or a paste waits until it is done. Pause and takeover are checked again
when each queued item runs; input refused by then is dropped (each dropped
text gets an error), except an UP that lets go of what the Simulator holds
down. When the companion or its stream is lost, whatever it held down is
lifted through the next companion, even when its UP was still queued.

- **One finger.** Down, move and up reach the Simulator live over the
  companion's HID stream (a held finger moves by repeated touch-down at the
  new point), in logical points of the current orientation. A pointer from
  another connection, or a third one, is refused with a message while the
  first keeps working.
- **Wheel.** A wheel burst is one short synthetic drag that lifts once the
  wheel is still (so no fling) and does not tap. It goes down at an anchor at
  least 32 points inside every edge (where the pointer is, moved inward near
  an edge), its first move goes at least 16 points in the wheel's direction
  (past the iOS tap slop, even for a tiny trackpad delta), and at the screen
  edge it lifts and starts over from the anchor.
- **Buttons.** Home, Power, Volume up and Volume down press the Simulator's
  Home, Lock, Volume up and Volume down buttons (its own volume; the Mac's
  stays as it is).
- **Text.** Up to 300 bytes per entry, also characters typed on the screen,
  typed through the action bridge like HTTP text.
- **Not on iOS.** Android keycodes, Back, rotate, notifications and display
  presets are refused with a message, and the page hides them.

### Pinch

idb 1.6.4 has no live second finger, only a canned two-finger pinch. A second
pointer of the same connection therefore makes the pair a pinch that is sent
once, when either pointer lifts: one HIDPinch whose center is the midpoint
where the two started, radius half their start distance, scale end distance /
start distance, and duration the time they took (at most 2 s). Nothing moves
on the Simulator until the release, and there is no two-finger pan or rotate.
A rotation, pause, takeover or disconnect drops a pinch not sent yet. The
journal gets one `gesture` record with `pointers: 2`.

The page's Ctrl- or Alt-drag works on iOS too: its mirrored finger
(`-1000 - id`, sent first) marks the pair as a pinch from its first message
and holds it back, so no touch down or up reaches the Simulator, only the one
HIDPinch at the release.

Limitation: for two real fingers (a touch screen, or two pointers sent by a
client) the first finger is live, as every single finger is. When the second
lands later, the first has already touched down and lifts where it is, so the
Simulator sees a tap (or a short drag) at the first finger's spot before the
pinch. Holding back every first finger would avoid that but delay every
ordinary tap. A client that knows it starts a pinch sends a mirrored
(`-1000 - id`) finger first.

### Clipboard

On a Canvas that runs on the Simulator's Mac:

- `clipboard-get` reads the Simulator clipboard with `xcrun simctl pbpaste
  <udid>` (empty, or a fresh Simulator's "no items", answers no text).
- `paste` sets it with `xcrun simctl pbcopy <udid>`, then types the text
  through the action bridge when it is plain ASCII (printable characters and
  newline, the only ones idb's text path has keys for) of at most 300 bytes.
  Other text is only set: the reply says why, and touching and holding a text
  field, then Paste, inserts it (Cmd+V through idb does not paste text set
  from the Mac).
- The page's paste, and text longer than 300 bytes or not plain ASCII, go as a
  paste. The page has no Copy device clipboard button on iOS.
- One `paste` record with the text length; clipboard text is not logged or
  journaled. The `state` message says `clipboard: true` when this works. A
  Canvas not running on macOS (its Simulator is on another Mac) refuses both
  with a message and runs no simctl command.

## Fallback

Without idb_companion, or when the first stream fails to start, `auto` serves
screenshots and `/status` `fallback_reason` says why. A browser without
WebCodecs gets the multipart picture with input still on the control socket.

## Not equal to Android

- One live finger (the HID touch has no finger id); two pointers are one pinch
  sent at release, with no live motion, pan or rotate.
- A paste is typed only when it is plain ASCII of at most 300 bytes.
- The clipboard works on the Simulator's own Mac.
- No key frame on demand, and the portrait picture is turned by the page.
- No Back, notifications or display presets.
- Home takes about 0.5 s because iOS waits for a possible double press.
