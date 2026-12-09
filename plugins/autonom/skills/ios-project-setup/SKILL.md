---
name: ios-project-setup
description: Inspect an iOS project's real layout for AI agents — resolve workspace vs project, schemes, configurations, bundle identifiers, simulator destinations, and the built .app path without hard-coding versions.
model: inherit
---

# iOS Project Setup

## Purpose

Establish what this repository actually builds before running anything, so the
session installs the right `.app` under the right bundle id. Every value below is
read from the project. Versions change and projects pin their own, so report the
Xcode, Swift and deployment-target versions the project declares and do not call
any of them "latest" or "recommended". The work is done when you can state the
workspace or project, scheme, bundle id, destination UDID and built `.app` path.
For build, run and evidence, continue with `ios-debugger-agent`.

## 1. Toolchain, as installed

```bash
xcode-select -p
xcodebuild -version
xcrun simctl list runtimes
python3 <autonom-root>/scripts/autonom.py doctor
```

## 2. Workspace or project

```bash
ls *.xcworkspace *.xcodeproj Package.swift 2>/dev/null
```

| Found | Build with |
| --- | --- |
| `*.xcworkspace` | `-workspace <name>.xcworkspace` — required when CocoaPods is used |
| `*.xcodeproj` only | `-project <name>.xcodeproj` |
| `Package.swift` | `swift build` / `swift test` |
| `ios/` inside a Flutter app | drive Flutter; touch Xcode only for native/platform work |

A Flutter repository has `pubspec.yaml` with a Flutter SDK dependency and an `ios/`
directory containing `Runner.xcworkspace`. Route Dart work to the `flutter-*`
skills; use this skill for signing, capabilities, plist, or native module work.

## 3. Schemes, configurations, destinations

```bash
xcodebuild -list -workspace <name>.xcworkspace
xcodebuild -showBuildSettings -scheme <Scheme> | grep -E 'PRODUCT_BUNDLE_IDENTIFIER|PRODUCT_NAME|IPHONEOS_DEPLOYMENT_TARGET|CONFIGURATION_BUILD_DIR'
xcrun simctl list devices available
```

Take the bundle id from `PRODUCT_BUNDLE_IDENTIFIER` rather than reading `Info.plist`
directly — the plist usually contains `$(PRODUCT_BUNDLE_IDENTIFIER)`, and per-flavor
schemes can differ.

Destination for a simulator build:

```text
-destination 'platform=iOS Simulator,id=<UDID>'      # exact, preferred
-destination 'platform=iOS Simulator,name=iPhone 17 Pro'
```

Prefer the UDID from `autonom devices --platform ios`: a name can match several
runtimes.

## 4. Locate the built `.app`

```bash
# Flutter
build/ios/iphonesimulator/Runner.app

# xcodebuild with an explicit derived-data path
build/DerivedData/Build/Products/<Configuration>-iphonesimulator/<PRODUCT_NAME>.app
```

Pass that path to `session start --install`. Storing it in the session is what lets
`session clear` do a full uninstall + reinstall later.

## 5. Flavors and configurations

Multi-flavor apps usually carry one scheme per flavor and per-configuration
`PRODUCT_BUNDLE_IDENTIFIER` values. Confirm which scheme maps to which bundle id
with `-showBuildSettings` before installing, so the session's `--app-id` matches
what was actually built.

## Build a slim profile for this app

A slimmed simulator uses about a third of the memory or less
(`mobile-session`, "Slim simulators"). The profile says which system features
the app needs.

1. Scan the built app (read-only):
   `autonom simulator slim suggest --value app=<path to .app>` — `need`,
   the `evidence` for each feature, and `limitations`.
2. Read the project for what a binary scan cannot see: features reached only
   at runtime or through web views, sign-in methods, background tasks, and
   the flows named in the ticket or task. Two things the scan never finds,
   because they are part of UIKit: the share sheet (`share-sheet`) and the
   ordinary document picker (`document-picker`).
   List each as feature id + file reference + why
   (`autonom simulator slim presets` lists the feature ids).
3. Write `.autonom/slim-profile.json` (`write=.autonom/slim-profile.json` on
   the scan, then add your features to `need`); keep preset `minimal` unless
   a listed need says otherwise. State in two lines what was kept and what
   was dropped on purpose, so a reader can judge the trade-off.
4. Apply and check: `autonom devices boot --udid <UDID> --slim
   .autonom/slim-profile.json`, `autonom simulator slim verify`, then run the
   task. When something system-level fails on a slim simulator, suspect
   slimming first: `simulator slim show`, `simulator slim enable --value
   ids=<category, feature or label>`, retry, and if that fixes it add the
   same id to the profile under the field that takes it: a category id in
   `enable`, a feature id in `need`, a single label in `keep`.

A profile written for an earlier version can hold ids that are gone. It is
refused with `slim_profile_invalid`, which names the id. Note what you had
added by hand, scan the app again with `write=.autonom/slim-profile.json` and
`overwrite=true`, then add those items with the ids that `presets` lists.

## Accessibility readiness

`ui find` selects by label and identifier. Before a UI-automation pass, check the
app exposes them:

- SwiftUI — `.accessibilityLabel("Log In")`, `.accessibilityIdentifier("login_button")`
- UIKit — `accessibilityLabel`, `accessibilityIdentifier`
- Flutter — `Semantics(label: ..., identifier: ...)`

An identifier is worth more than a label: it survives localization, so a selector
built on it does not break when the app is translated.

## Limits

- Signing settings, certificates, provisioning profiles and entitlements stay
  untouched during a build or test task: changing them can break the team's
  releases, and the task did not ask for it.
- Keep secrets out of logs (keychain contents, API keys, `.env` values); logs get
  shared.
- Use the repository's existing build entry point; a second one produces binaries
  the team does not ship.

## Related

- `ios-debugger-agent` — build, run, and gather evidence
- `autonom` — the work loop
- `mobile-session`, `mobile-screen`
- `project-router` — decide whether iOS skills are needed at all
