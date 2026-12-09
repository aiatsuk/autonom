# Deterministic captures

Read this before capturing screenshots you intend to compare (before/after,
visual diffs) or before typing text on iOS that must be exact.

Two screenshots of the same screen differ by the battery glyph and the signal
bars unless the status bar is pinned, and a before/after comparison then
reports a change the app never made. Pin it once per session, on either
platform, before the first capture you intend to compare. The clock stays
real, because evidence should say when it was taken; the marketing 9:41 is one
key away:

```bash
python3 <autonom-root>/scripts/autonom.py simulator status-bar pin        # full battery, full signal, no notification icons, real clock
python3 <autonom-root>/scripts/autonom.py simulator status-bar pin --value hhmm=0941   # Android: 9:41 via demo mode (clock frozen); iOS: time=9:41
python3 <autonom-root>/scripts/autonom.py simulator status-bar clear      # restore the live bar when done
```

On Android the default pin never enters SystemUI demo mode, because demo mode
freezes the clock at the moment it is entered; `hhmm=`, `wifi=`, `mobile=`, or
`mode=demo` opt into it when a fixed clock or shaped Wi-Fi bars matter more
than a ticking one. `values.mode` in the response says which path ran. The
emulator's signal cannot be read back, so a live Android pin carries a
`signal_unstable` warning and does not claim the signal as verified. The
emulator's bars and battery icon drift within a minute of any pin, so
`autonom screenshot` and flow captures re-send the live pin right before the
frame (`repinned: true` in the response); take evidence through them, not a
raw `adb screencap`. `status-bar clear` restores the battery and signal state
recorded before the first pin.

A pin is bound to the emulator it was set on (AVD name and boot id): an
emulator that took the same serial later (another AVD, or a reboot) never
receives it. The record is dropped instead (`stale_pin_dropped: true` and a
warning), and `devices shutdown` / `devices boot` drop it outright; pin again
on the new device. On API 36 emulators SystemUI may not draw the battery glyph
at all even though `dumpsys battery` reports the pinned level, so a missing
battery icon in a capture is the emulator's, not the pin's or the app's.

On Android, turn system animations off before comparing captures, and wait for
the screen to settle:

```bash
python3 <autonom-root>/scripts/autonom.py simulator animations pin        # window, transition, animator scales to 0
python3 <autonom-root>/scripts/autonom.py ui wait --settled
python3 <autonom-root>/scripts/autonom.py simulator animations reset      # restores what the first pin replaced
```

iOS has no host-level animation switch (`unsupported_capability`). Every
`simulator` control answers `verified: true` only after reading the state
back; otherwise `verified: false` with the reason in `verification`.

## Exact typed text on iOS

`ui type` on iOS is at the mercy of autocorrect: a non-English keyboard can
rewrite typed text mid-flow. Pin the keyboard and locale on the **shut-down**
simulator before typed text must be exact (`reboot=true` lets the verb cycle a
booted one):

```bash
python3 <autonom-root>/scripts/autonom.py simulator keyboard pin --value locale=en-US --value reboot=true
python3 <autonom-root>/scripts/autonom.py simulator keyboard show          # pinned: true|false, per key; backup: true while pinned
python3 <autonom-root>/scripts/autonom.py simulator keyboard reset         # restores the values pin replaced
```

`pin` snapshots the keys it overwrites (a region-override locale, a keyboard
setting a human chose) and `reset` puts them back, so a shared simulator
leaves a test the way it entered it. Pair every pin with a reset.

Android has no host-level keyboard store (the settings live inside Gboard), so
`simulator keyboard` refuses there with `unsupported_capability`; turn
suggestions off in the field or the keyboard app instead.

## Screenshot size and coordinates

Every `screenshot` (and `shots show`) reports `width` and `height` from the
image itself. On iOS that is **pixels** while the tree and `ui tap` speak
points; on Android a PNG is whatever the AVD's screen is, and an agent JPEG is
scaled down (convert with its `scale` and `coordinates`, see `SKILL.md`). State
the space you computed in when you report a coordinate.
