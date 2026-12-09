---
name: flutter-testing
description: Design and run a layered Flutter test strategy across unit, widget, golden, integration, platform-channel, and native-UI tests with focused commands and reproducible device setup.
model: inherit
effort: high
---

# Flutter Testing

Pick the narrowest layer that proves the behavior: narrow tests are fast and
fail for one reason. The work is done when the highest-signal cases for the
change (happy, boundary, failure, lifecycle, accessibility, platform) have
tests that ran and passed.

| Layer | Owns |
| --- | --- |
| unit | pure mapping, validation, state, repositories |
| widget | UI states, semantics, forms, callbacks without a full device |
| golden | visual contracts with pinned fonts/locale/size/renderer |
| integration_test | full Flutter flows on a real target |
| native | Kotlin/plugin implementation |
| Patrol / Espresso / UI Automator | permissions, notifications, platform views |

```bash
python3 <marketplace-root>/scripts/flutter_exec.py --root . -- --version
```

Read `references/testing-boundaries.md` when Flutter and native UI meet.

## Approach

Read the change, acceptance criteria, nearby tests, and past flakes. Write the
highest-signal missing tests first, run them, fix what the failures show, then
widen the suite.

```bash
flutter test test/path/to/test.dart
flutter test --plain-name "specific behavior"
flutter test integration_test/app_test.dart -d <device-id>
```

Use `flutter drive` only when the project's driver/lab requires it.

## Stability

Flaky tests cost more than missing ones. Prefer type/text/semantics/key
finders. Avoid unbounded `pumpAndSettle` when animations or streams never
idle, since it hangs. Control clocks, randomness, network, and storage.

## Platform channels

Fake the Dart side, unit-test native handlers, and keep one device path for
each critical channel.
