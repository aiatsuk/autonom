---
name: compose-performance-audit
description: Audit Compose performance from code and runtime evidence, focusing on invalidation scope, stability, lazy identity, effects, layout, draw work, images, and comparable profiling captures.
model: inherit
effort: high
---

# Compose Performance Audit

Find unnecessary recomposition, layout, and draw work with a code review plus
comparable runtime captures. Code signals suggest where to look; a capture
shows whether it matters. The work is done when you report the flow, device,
mode, code findings, capture artifacts, the fix, and before/after metrics with
units.

Start by naming one screen and one user-visible symptom (jank, slow open,
scroll hitch), so every finding ties to something a user feels. Then trace
state owners (which state reads invalidate which composables) and capture a
comparable profile (Macrobenchmark, Perfetto, or Studio) on an explicit target
and mode. After the smallest fix, re-run the same flow.

## Code signals

- Parameters whose stability is unclear, and `key` / identity in lazy lists.
- Effect scopes (`LaunchedEffect`, `DisposableEffect`, `SideEffect`).
- Unstable lambdas / objects crossing composition boundaries without remember.
- Reading broad state higher than needed.
- Lazy items without stable keys.
- `derivedStateOf` misused or missing where it would shrink invalidation.
- Expensive work in composition, and intrinsic measurements.
- Excessive modifiers (clip / graphicsLayer / shadow) and layout thrash;
  layout that measures children twice without need.
- Images decoded at full resolution for small on-screen size.

## Runtime signals

Frame time, recomposition counts (when available), overdraw, and timeline
sections. Emulator numbers are directional only, so use a physical device for
claims users will feel.
