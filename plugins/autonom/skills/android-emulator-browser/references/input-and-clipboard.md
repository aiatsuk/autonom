# Input, clipboard and scripting the control socket

Read this when keys, text or pastes do not arrive as expected, when you drive
the page from a script, or when you debug the scrcpy decoder. The short
version is in `SKILL.md`; for the iOS idb path see `ios-idb.md`.

## The scrcpy page

- It decodes with WebCodecs (`VideoDecoder`, codec string from the stream's
  SPS, low-latency mode) and shows the decoded frames in order, on scrcpy as
  on idb. At most two wait; one is drawn per screen refresh and another
  refresh is asked for while frames remain; the oldest beyond two is closed
  and counted as dropped. A frame that arrives together with the next one is
  no longer lost (keeping only the newest lost 10-20% of frames on Android);
  the queue adds about 6-13 ms of latency on average.
- The Diagnostics panel reads `transport: scrcpy (webcodecs)` with the codec,
  rendered/decoded/dropped frames, decoder queue, video size, session state,
  client counts and owner.
- Without `VideoDecoder`, when it rejects the codec, or after four refused
  video sockets, the page shows the multipart picture and says `scrcpy
  (multipart: <reason>)`. Input still goes over the control socket.
- Rotation resizes the picture and keeps input mapped. A finger still down
  when the picture changes size is lifted, because scrcpy ignores events made
  for the old size; its later moves are refused, so put it down again.
- A device server that dies is restarted after 1 s, doubling to 10 s, and the
  fingers and keys it left down are lifted through the new one. Lost sockets
  reconnect after 0.5 s, doubling to 5 s. Reconnect stream, under Stream in
  the inspector, re-opens the video socket (or the multipart stream).
- `window.autonomCanvas.stats()` returns those counters and
  `window.autonomCanvas.send(message)` sends one control message, so an agent
  driving the page can check health and send input without synthesizing
  pointer events.
- There is one device server per Canvas: it starts with the first WebSocket
  client, stops 15 s after the last one leaves, and stopping the Canvas ends
  it and removes its `adb forward`.

## Input on the scrcpy transport

Focus the screen for keys.

- **Pointer.** Down, move, up and cancel reach the device as they happen; a
  held finger stays pressed; up to 10 touches across all connections. The
  left mouse button is one finger; Ctrl- or Alt-drag is a two-finger pinch
  mirrored around the screen centre.
- **Wheel.** Wheel and trackpad deltas are scroll events on both axes at the
  pointer, not swipes.
- **Keys.** Letters, digits, punctuation, Space, Enter, Tab, Backspace,
  Delete, Escape, Insert, arrows, Home/End, PageUp/PageDown, F1-F12, numpad
  operators and modifiers go down and up with Android meta state, so Shift+A
  types `A`.
  - These keycodes stand for US key positions: a key that types another
    character than a US layout would there is sent as that character, as
    text. That covers other layouts (AZERTY, QWERTZ, Cyrillic, ...), the AltGr
    layer (Ctrl+Alt) and the macOS Option layer.
  - A dead key sends nothing; the character it composes goes as text with the
    next key.
  - Plain Ctrl and Meta chords keep their keycodes, except the Canvas
    shortcuts (see `SKILL.md`), which do not reach the device.
  - Input-method composition beyond dead keys (Chinese, Japanese or Korean
    input, for example) is not supported on the screen; use the text box.
  - Other single characters, numpad digits included, are sent as text.
    CapsLock is not sent. Leaving the screen releases held keys.
- **Text box.** It takes Unicode: up to 300 UTF-8 bytes per entry as text, a
  longer entry as a paste. Ctrl/Cmd+V on the screen pastes the browser
  clipboard. A paste or entry has to fit one 64 KiB control message after
  JSON escaping (quotes, backslashes and control characters count double or
  more); a larger one is not sent, the text box keeps it, and the page says
  why.
- **Buttons.** Back, Home, Recent apps, Rotate, Volume down, Volume up and
  Power in the pill; Up, Down, Left, Right, Enter and Delete under Keys; Wake
  screen, Notifications, Quick settings, Collapse panels and Copy device
  clipboard under Device. Copy device clipboard fetches the device clipboard
  into the text box and, when the browser allows it, the host clipboard.

On the other transports and on iOS screenshots the page offers tap, drag
(sent as a swipe on release), wheel-as-swipe, the Back, Home, Recent apps, Up,
Down, Left, Right, Enter, Delete, Wake screen and Power buttons, and
conservative ASCII typing over HTTP. On iOS it shows Home and Power, sent as
the Simulator's Home and Lock buttons; the Android-only buttons are hidden.
Structural selection (find by label or id) belongs to Autonom `ui` commands.

## The device clipboard (scrcpy)

Text with any character outside printable ASCII (tab and newline count as
ASCII), a text-box entry over 300 bytes, and every paste go through the device
clipboard. The Canvas replaces the device clipboard with that text and pastes
it into the focused field. The previous clipboard is not restored. Copies
made on the device are not pushed to the browser; use Copy device clipboard
under Device. Clipboard text is not logged or journaled.

**Ordering.** The app reads the clipboard when it handles the paste, so after
each clipboard paste the Canvas holds all further input, from every connection
and in arrival order, until the device acknowledges that paste and 200 ms more
have passed. Without an acknowledgement it goes on after 1 s and says so in
`/status` `last_error`. A burst of pastes and text lands in the order it was
sent, at up to about four pastes a second. The 200 ms wait is a heuristic: an
app that reads the clipboard later than that after the paste key can still
lose text in a fast burst of Unicode text interleaved with other input.

**Delivery is not acceptance.** A clipboard paste arrives when the focused app
handles the Android paste key (`KEYCODE_PASTE`, Android 7 and later). An app
that ignores it never gets the text, and the journal still records it: a
`text` or `paste` record means the text was sent, not that the app accepted
it. When it matters, check the field (`autonom ui find` or a screenshot), or
type ASCII, which is injected as key events.

## Driving the control socket from a script

```text
ws://127.0.0.1:<port>/ws/control?token=<token>&origin=agent   JSON text, at most 64 KiB

{"t":"touch","a":"down|move|up|cancel","id":<int>,"x":0..1,"y":0..1,"p":0..1}
{"t":"scroll","x":0..1,"y":0..1,"dx":-16..16,"dy":-16..16}
{"t":"key","a":"down|up","code":<Android keycode>,"meta":<int>,"repeat":<int>}
{"t":"text","text":"<at most 300 UTF-8 bytes>","sensitive":true|false}
{"t":"paste","text":"..."}            {"t":"clipboard-get"}
{"t":"system","op":"back|home|app-switch|power|volume-up|volume-down|wake|notifications|quick-settings|collapse|rotate|keyframe"}
{"t":"control","mode":"pause|resume|takeover|release"}      {"t":"ping","ts":<number>}
{"t":"display","preset":"small|pixel-10|pixel-fold|pixel-fold-closed|tablet|default"}
```

Coordinates are normalized to the current video. Replies are `state`, `error`
(with `for`), `clipboard`, `display` and `pong` messages. An invalid message
gets an error and changes nothing. Page connections are `human`; a token
client may pass `?origin=agent|replay|system`.
