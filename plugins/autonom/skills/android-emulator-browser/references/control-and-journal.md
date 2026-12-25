# Control handoff, shared lease and journal

Read this when an agent and a person (or two Canvases) work on one device,
when input is refused with `control_held` or `session_stopped`, or when you
need to know what the Canvas writes into the session journal.

## Handoff inside one Canvas

`pause`, `resume`, `takeover` and `release` govern WebSocket and HTTP input
alike and are checked per message. A refused message gets an error naming the
owner (or the pause) and does not reach the device. A pause, a takeover by
another origin, a disconnect or a device-server restart lifts every pointer
and key that connection held, and every client sees the new state.

## Shared control (the host lease)

Between processes (CLI agents, flows, other Canvases) each device has one
**control lease** in the machine state (`<state>/control/<platform>__<target>.json`;
`autonom control status` shows it). With no lease file everything behaves as
before. The lease exists so a person's touches and an agent's commands do not
fight over the same screen.

- **Shared** (nobody holds the lease): input is on. A person's **first input takes control by itself**, with no click: a
  touch, gesture, key, scroll, text, paste, system button, display change,
  HTTP `/tap`, `/swipe`, `/key`, `/text`, `/display`, or a Tools/Actions
  device op (permissions, location, simulate, network attach/detach/stop, app
  install, launch, open URL, language). Observation and host-side ops
  (screenshot, recording, network start, mocks) do not take it.
  - The grant raises the lease's generation, so agent commands and flows on
    that device are refused from their next device action (`control_held`; a
    running flow ends `interrupted`).
  - Input that arrives while the grant is pending waits for it in order (at
    most 2 s, then it is refused `control_not_held`).
- **A person holds it**: the Canvas renews the lease (30 s lifetime) while a
  person's page is connected or sent input in the last 30 s.
- **Someone else has control** (an agent or another Canvas): input is off and a
  click says that another client has control. An input does not take a live
  lease from someone. The page has no control buttons; to take the device a
  person runs `autonom control acquire --holder human:me --kind human --takeover`,
  then `autonom control release --holder human:me` for that target, and touches the
  Canvas. A client of the Canvas can send `{"mode":"takeover"}` instead.
- **Release** (`{"mode":"release"}` from a person while holding) frees the
  device. It does not restart an interrupted agent run; the agent re-runs or
  continues once `control status` shows the device free.
- **Idle release**: after `--control-idle SECONDS` without human input
  (default 120, range 15..3600) the Canvas releases by itself and journals a
  `control` record with mode `idle`; the next input takes control again with a
  new generation. A page that closes stops renewing, so the lease expires
  within 30 s. A lease lost to someone else or to expiry is journaled with
  mode `lost`, and every pointer and key this Canvas held is lifted.

Lease refusals answer HTTP 409 with `error_code` `control_held` (also on
`/tools/call`); a WebSocket refusal is an `error` message with `code`. Queued
input stamped before a lease change is dropped with
`control_generation_stale` (an up or key-up is still sent). `/status`, the
`state` message, `POST /control` and `/api/devices` carry `lease` (`state`,
`holder`, `generation`, `expires_at`, `mine`, `took_over_from`, `ended_by`,
`idle_s`) and `session_stopped`. HTTP input answers keep their body. Inside
one Canvas the lease is shared by all its origins: an automatic grant does not
change the local owner, so an agent client of the same Canvas keeps working
until a person sends `takeover`.

In a workspace Canvas every device passes the id of the session it started or
reused to its action bridge, tools process and log feed. When that session is
stopped elsewhere, input is refused (`session_stopped`) and the tile shows
"Session stopped"; the Canvas does not start a new one. Detach and stop
release a held lease (or leave it to expire).

## Journal

The Canvas journals into the current Autonom session when that session is on
the same target as the Canvas. With no current session, or one on another
device, every action still runs and nothing is journaled. To keep a record,
start `autonom session start --serial <adb-serial>` on the Canvas target
first. This holds for HTTP input and the scrcpy path alike.

Every completed action on the scrcpy path becomes exactly one journal entry
(`ui gesture|scroll|key|text|paste|system|control`) with its origin and
`transport: scrcpy`. On the idb path it is the same with `transport: idb`
(text there is one `ui text` entry written by the bridge as it types, naming
idb).

| Kind | One record per | Recorded |
| --- | --- | --- |
| gesture | first finger down to last finger up | `pointers`, `moves`, `duration_ms`, `start`/`end` in device pixels |
| scroll | wheel burst, ended by 400 ms of stillness or other input | `events`, `dx`, `dy` |
| key | key press, at key up (repeats included) | `key` (Android keycode) |
| text | text entry | `text_len`, and `text` unless `sensitive` |
| paste | paste | `text_len` only |
| system | button | `op` |
| control | a `control` message on `/ws/control` (pause, resume, takeover, release), a lost lease, an idle release (not the automatic grant) | `mode` (`pause`, `resume`, `takeover`, `release`, `lost`, `idle`), `owner` |

- The HTTP route `POST /control` (and `/d/<id>/control`) changes control the
  same way but journals nothing: its record is the Canvas command log and the
  lease file (`control status`). Only the lost and idle endings of a lease
  reach the journal whichever route took it.
- A display change writes one `ui display` record on every Android transport,
  with `preset`, `width`, `height`, `density` (as read back), its origin and
  the Canvas `transport`; the restore at stop writes one with origin `system`
  and preset `restore`.
- Input the Canvas lifts on pause, takeover, disconnect or restart is
  journaled like input its client released.
- Page text and key presses are journaled. Type secrets with `autonom ui type
  --sensitive` instead, so the text stays out of the session files.
- `/status` `scrcpy.journal_pending` (`idb.journal_pending` on iOS) counts
  records waiting for the bridge. The Canvas stops reading a connection's input
  while 64 of its records, or 256 in all, are unanswered, so ordinary input
  waits instead of being lost. A record produced while 256 wait (a pointer
  lifted by a takeover during a flood) is dropped and counted in
  `scrcpy.journal_dropped`.
