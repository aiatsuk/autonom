---
name: flutter-memory-leaks
description: Investigate Flutter and Android memory growth using Dart retaining paths, DevTools snapshots, disposal and lifecycle review, native heap evidence, and comparable before-after flows.
model: inherit
effort: high
---

# Flutter Memory Leaks

Find out what is retained and why. Dart heap, external/graphics memory, Android
managed heap and native allocations grow for different reasons, so keep them
apart and compare equivalent idle points. The work is done when you report the
flow, device, mode, artifacts, retained types, the path or accumulation proof,
the fix, and the before/after numbers.

## Ladder

Steps 1 to 3 and 6 are an ordered capture-change-capture sequence; 4 and 5 are
where to look when the snapshots do not explain the growth.

1. Define one flow and an equivalent idle baseline.
2. Capture DevTools heap snapshots (or allocation tracing) before and after.
3. Inspect retaining paths for growing types.
4. Review disposal: controllers, streams, timers, listeners, `BuildContext`
   capture, image caches, statics, platform-channel subscriptions.
5. Escalate to platform metrics when process growth is not explained by Dart
   snapshots: `autonom metrics snapshot` / `series` on both platforms, then
   `android-memory-leaks` (`autonom metrics memory capture|analyze`) for the
   Android evidence pack.
6. Fix the retaining edge; repeat the same flow.

Read `references/memory-evidence.md`.

## Reading the evidence

- RSS/PSS growth alone is not proof: the OS and caches move it for other reasons.
- A disposed object can still be reachable; check the path.
- Forced GC or global cache wipes hide a leak and leave it in place.
- Leak-tracking libraries go in only if the repo already uses them or the user
  asks.
