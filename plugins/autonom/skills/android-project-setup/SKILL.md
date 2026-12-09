---
name: android-project-setup
description: Create, inspect, or modernize native Android modules with Kotlin, Gradle, Compose, SDK configuration, version catalogs, and compatibility checks based on the active repository and official guidance.
model: inherit
---

# Android Project Setup

Change the smallest coherent surface that the repository already uses: a small
patch is easy to review and to prove, while broad rewrites hide the change that
broke the build. The work is done when the narrowest Gradle tasks that cover the
change pass.

## Read first

Read settings, module builds, version catalogs, wrapper, `gradle.properties`,
manifests, build logic, and CI. Run `scripts/toolchain_snapshot.py` instead of
trusting a hardcoded version matrix, which goes stale. For version-sensitive
work (AGP, Kotlin, Gradle, libraries) re-check the official docs.

Then classify the task as a new module, a focused dependency change, or a
toolchain migration, and keep the existing dependency-management and
architecture conventions when they are coherent.

## Defaults

- Checked-in Gradle wrapper only, so every machine builds with the same Gradle.
- Versions live in the existing catalog or shared build logic.
- Stable production dependencies unless a required API needs a preview artifact.
- Prefer KSP when supported; keep a processor migration out of unrelated work.
- `minSdk` follows product policy; `compileSdk` / `targetSdk` changes need
  platform review.
- AGP built-in Kotlin only after verifying the active AGP migration guide.
- No dynamic dependency versions: builds stop being reproducible.
- No generic template pasted over a live project.
- Keep unrelated changes apart: no broad dependency upgrades during a
  feature-only task, and no package rename plus architecture rewrite plus
  toolchain bump in one change unless the user asked for all of it.
- A "latest" claim needs an observed snapshot and a dated official source.

## Verify

Apply a minimal patch and run the narrowest tasks that prove it. Discover tasks
with `./gradlew tasks --all`.

```bash
./gradlew help --console=plain
./gradlew :app:assembleDebug --console=plain
./gradlew :app:testDebugUnitTest --console=plain
./gradlew :app:lintDebug --console=plain
```
