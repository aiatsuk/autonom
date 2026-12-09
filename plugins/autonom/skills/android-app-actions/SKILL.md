---
name: android-app-actions
description: Design, implement, and validate Android deep links, verified App Links, launcher shortcuts, external intents, and Assistant-facing actions through one typed and sanitized routing model.
model: inherit
---

# Android App Actions

Every external entry into the app (link, shortcut, notification, widget,
Assistant) goes through one routing model. A small surface is easier to
validate and keeps outsiders away from screens they should not reach. The work
is done when each action has been invoked on a target and landed on the right
destination.

## Design

1. List one to three high-value destinations or verbs the user actually needs.
2. Map each to the thinnest surface that fits: App Link / deep link, static or
   dynamic shortcut, notification action, widget action, or Assistant capability.
3. Funnel all external entry points through a single typed destination or
   domain-command type; parallel routers for links, shortcuts, notifications
   and widgets drift apart and each needs its own validation.
4. Validate and sanitize host, path, and query parameters before navigation or
   business logic runs. Inbound ids, hosts, paths and query values come from
   outside the app, so treat them as untrusted.
5. Expose destinations, not the navigation tree: every exposed screen is an
   entry an outsider can reach.

## Verify on a target

Compiling XML or manifests proves nothing about routing. Invoke the action on a
device and confirm the destination: cold start, warm start, duplicate launch,
back stack, bad input, and missing content.

```bash
adb -s <serial> shell am start -W \
  -a android.intent.action.VIEW \
  -d "https://example.com/path?item=123" \
  <package>
```

For Flutter, keep URI parsing and destination mapping unit-testable in Dart;
manifest verification and system launch remain Android concerns.
