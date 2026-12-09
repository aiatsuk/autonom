---
name: android-debugger-agent
description: Build, install, launch, inspect, and debug Android apps on explicit adb targets using Gradle or Flutter builds, screenshots, robust UI Automator selectors, input events, and focused logcat evidence.
model: inherit
effort: high
---

# Android Debugger Agent

Drive a native or hybrid Android app on one explicit adb target and come back
with evidence: a screenshot and UI tree of the state, and bounded logcat for the
failure. Prefer the Autonom CLI when a session is active (the loop rules in the
`autonom` skill apply); use the raw adb helpers below when you need plain adb or
offline XML analysis. Flutter apps: `flutter-debugger-agent` covers the
Dart/engine path and this skill the Android shell layer.

## Pin a single device

With more than one target connected, an adb call without `-s` goes to the wrong
one or fails, so pass `-s <serial>` on every call.

```bash
adb devices -l
emulator -list-avds
```

## Build and install

Discover the real Gradle task; module names differ between projects. Stop at
the first actionable build error, since later errors are usually its echo.

```bash
./gradlew tasks --all
./gradlew :app:installDebug --console=plain
```

## Launch and capture state

```bash
PACKAGE=<application-id>
ACTIVITY="$(adb -s <serial> shell cmd package resolve-activity --brief "$PACKAGE" | tr -d '\r')"
adb -s <serial> shell am start -W -n "$ACTIVITY"
adb -s <serial> exec-out screencap -p > /tmp/android-screen.png
adb -s <serial> exec-out uiautomator dump /dev/tty > /tmp/android-ui.xml
```

## Selectors and taps

```bash
python3 <skill-root>/scripts/ui_tree_summarize.py /tmp/android-ui.xml
python3 <skill-root>/scripts/ui_query.py /tmp/android-ui.xml --text Settings --json
python3 <skill-root>/scripts/ui_query.py --serial <serial> \
  --desc "Open settings" --wait 10 --click
```

Supported selectors: text, content-desc / Flutter semantics, resource-id, class,
package, booleans, exact / contains / regex, index, live wait. Narrow or index
an ambiguous match: tapping the first hit silently can press the wrong control.

## Logs

Read logs in bounded slices: `-t N` prints the last N lines and exits, while a
bare `logcat --pid` streams without end and fills the conversation. With an
Autonom session, prefer `autonom logs tail --package "$PACKAGE" --since 60
--max-lines 200 --grep '<pattern>'`.

```bash
adb -s <serial> logcat -c
PID="$(adb -s <serial> shell pidof -s "$PACKAGE" | tr -d '\r')"
adb -s <serial> logcat --pid "$PID" -t 300
adb -s <serial> logcat -b crash -t 100
```

## After a fix

Replay with the same target, setup, inputs, screenshot, query, and logs, so the
before and after compare.

Compose test tags and Flutter semantics belong in automated tests. UI Automator
is for system UI and black-box evidence, not a substitute for widget tests.
