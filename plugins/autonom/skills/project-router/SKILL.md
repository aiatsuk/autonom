---
name: project-router
description: Route Flutter, native Android, native iOS, and device test/debug tasks to the smallest relevant Autonom skill set after inspecting the repository stack and runtime boundary.
model: inherit
---

# Project Router

This router picks the smallest set of stack-specific skills for the task, so
the agent does not carry skills it will not use. For the whole-system map (what
Autonom can do, the end-to-end device loop) read the `autonom` skill first. The
routing is done when you can name the skills you loaded and why; then do the
task.

## Classify before you change code or drive a device

The stack decides which skills fit, and a wrong guess sends work into the
wrong layer.

- A Flutter app has `pubspec.yaml` with a Flutter SDK dependency.
- A native Android project starts from Gradle settings and Android modules.
- A native iOS project starts from `*.xcodeproj`, `*.xcworkspace`, or `Package.swift`.
- Hybrid repositories can hold several: route by the layer being changed.

Start from the repository documentation and the project root. When the build
layout or SDK state is unclear, take the shared toolchain snapshot instead of
guessing:

```bash
python3 <plugin-root>/../../scripts/toolchain_snapshot.py . --execute
```

When the machine's capabilities are unclear, run
`python3 <autonom-root>/scripts/autonom.py doctor`: it reports which platforms
are usable and what is missing, so you learn it now and not mid-task.

Use the repository-selected Flutter SDK for executable commands. A silent
fallback to the system Flutter builds with the wrong version when the repo is
FVM-pinned, so resolve it explicitly:

```bash
python3 <marketplace-root>/scripts/flutter_exec.py --root . -- --version
```

## Which skills to load

By stack:

- Flutter feature, Dart code, widgets, navigation, tests, or package work: the
  relevant `flutter-*` skills.
- Android manifest, Gradle, Kotlin, platform channels, app links,
  notifications, permissions, or plugin native code inside a Flutter app:
  `flutter-android-platform` plus the narrow Android skill.
- Pure Kotlin or Compose project: the native Android/Compose skills.
- `*.xcodeproj`, `*.xcworkspace`, `Package.swift`, or work inside a Flutter
  app's `ios/` directory (plist, capabilities, Swift/Obj-C module, signing
  configuration): `ios-project-setup`, and `ios-debugger-agent` when the app
  must actually run.

By runtime need, only when the task needs device evidence:

- Runtime QA or UI debug on a device, emulator, or simulator: `mobile-session`
  and `mobile-screen` (Autonom CLI, via `scripts/autonom.py`) in addition to the
  stack-specific debugger (`android-debugger-agent`, `ios-debugger-agent`,
  `flutter-debugger-agent`).
- An API, request, response, mock, HAR, proxy, or "why is this call failing":
  `mobile-network`.
- A repeatable flow, regression check, smoke suite, replaying a journey, or a
  `.yaml` flow file: `mobile-flow`.
- A ticket, diff, branch, or pull request to pre-test on a device before QA
  ("pre-test this ticket", "check this PR on the emulator", "smoke-test the
  change before review", or a request for a verdict, findings, and a pack):
  `ticket-pretest` with `mobile-session` and `mobile-screen`.
- A visual mirror of the device: `android-emulator-browser`.
- Once the target app is known (a package/bundle id is in play): `mobile-memory`.
  Read `~/.autonom/apps/<package>/app.md` and any matching `flows/` runbook
  before driving the device. It holds the backend, network model, schema
  locations, and flows worked out on earlier runs, so the same digging is not
  repeated. Record a new flow there only when it is durable, reusable, and
  evidence-backed, so the notes stay trustworthy.

Load the rest on demand: every extra skill costs context and pulls the task
off focus.

## Default verification ladder

Run the narrow checks first and widen only when the change reaches shared
architecture, generated code, Gradle configuration, platform integration, or
release behavior.

For Flutter:

```bash
flutter pub get
dart format --output=none --set-exit-if-changed <changed-paths>
flutter analyze <changed-paths-or-project>
flutter test <narrow-test-path>
```

For native Android:

```bash
./gradlew <narrow-task> --console=plain
```

## Boundaries

- Flutter UI behavior is proven through widget or integration tests and a
  running Flutter app; Android views alone do not show what Flutter drew.
- Native permission dialogs, platform views, notifications, and system surfaces
  can need UI Automator, Espresso, Patrol, or manual device evidence.
- Performance and memory claims need comparable runtime captures, because
  numbers from different devices, modes or flows do not compare.
