---
name: toolchain-doctor
description: Inspect Flutter, Dart, Gradle, Android Gradle Plugin, Kotlin, SDK levels, Java, adb devices, and repository-pinned toolchain configuration without asserting stale latest versions.
model: inherit
---

# Toolchain Doctor

The goal is an accurate picture of the toolchain a project really uses, so a
build fix or upgrade rests on observed versions and not on memory of what is
"latest". Use it before project creation, SDK upgrades, Gradle migrations,
broken builds, or any claim about installed tool versions.

## Snapshot

```bash
python3 <repository-or-plugin-root>/scripts/toolchain_snapshot.py . --execute --json
```

It reads declarations first and runs local commands only with `--execute`. It
never labels a version as "latest", because release lines move faster than any
skill text. For migrations, re-check `references/official-sources.md`.

## What to read before editing

Versions in these places can disagree with each other, and the disagreement is
often the bug:

- `pubspec.yaml`, `.fvmrc`, `.fvm/`, `analysis_options.yaml`
- Android Gradle settings/modules, catalogs, wrapper, `gradle.properties`
- CI scripts and documented commands
- `flutter --version --machine`, `flutter doctor -v`, `dart --version`
- `./gradlew --version`, `java -version`, `adb devices -l`

Use `fvm flutter` when the repo is FVM-pinned and `fvm` is available; the bare
`flutter` on PATH may be a different version than the one the project pins.

## Working practice

- Re-check official docs for version-sensitive work; remembered versions go stale.
- Keep toolchain migrations separate from feature work, so a break can be
  traced to one of them.
- Leave a live project's configuration in place instead of pasting a generic
  template over it; the template drops local pins and fixes.
- Change the one thing that conflicts. Upgrading everything to fix one
  conflict creates new ones.

## Done

Report the exact observed versions (Flutter, Dart, Gradle, AGP, Kotlin, Java,
SDK levels, attached devices), where each came from (declaration or executed
command), and the compatibility error text verbatim when there is one.
