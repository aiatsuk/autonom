---
name: mobile-flow
description: Author, validate, and run repeatable Flow v1 files for AI agents — strict YAML flows with exact selectors, polling assertions, single-fire mutations, failure classes, and per-run event evidence via the Autonom CLI.
model: inherit
---

# Mobile Flow (Android + iOS Simulator)

## Purpose

Turn a working journey into a repeatable, reviewable flow file and run it with
exact semantics, so the same check gives the same answer next week and a
failure points at the app, not at a guess. Use it once a journey is stable;
while you are still exploring the UI, `mobile-screen` fits better.

A flow is strict YAML in the app repository (conventionally `.autonom/flows/`,
shared steps in `.autonom/subflows/`); runtime artifacts land under
`~/.autonom/sessions/<id>/flows/<run_id>/`.

The language refuses what it cannot execute exactly: unknown commands,
fuzzy-by-default matching, YAML cleverness (anchors, block scalars, tabs), and
implicit retries of mutating actions, because a silent best guess lets a flow
pass for the wrong reason. Every rejection carries `file:line:column` and a stable
`error_code`. Full reference:
<https://github.com/aiatsuk/autonom/blob/main/docs/FLOW.md>.

## CLI

```bash
# Validate (whole runFlow graph, no device needed)
python3 <autonom-root>/scripts/autonom.py flow check .autonom/flows
python3 <autonom-root>/scripts/autonom.py flow check login.yaml

# Canonical form — expands shorthand, materializes `match: exact`
python3 <autonom-root>/scripts/autonom.py flow fmt login.yaml --write
python3 <autonom-root>/scripts/autonom.py flow fmt .autonom/flows --check   # exit 1 = needs formatting
python3 <autonom-root>/scripts/autonom.py flow fmt login.yaml --write --drop-comments   # only when losing comments is intended

# Enumerate: file, id, name, tags, platforms
python3 <autonom-root>/scripts/autonom.py flow list

# Run (needs an active session — see mobile-session)
python3 <autonom-root>/scripts/autonom.py flow run login.yaml
python3 <autonom-root>/scripts/autonom.py flow run .autonom/flows --include-tag smoke --exclude-tag flaky
python3 <autonom-root>/scripts/autonom.py flow run login.yaml --secret TEST_PASSWORD --env LOCALE=en_US
python3 <autonom-root>/scripts/autonom.py flow run login.yaml --events     # NDJSON stream on stdout
python3 <autonom-root>/scripts/autonom.py flow run login.yaml --dry-run    # pre-flight only; top-level status "planned", `planned` list with runtime indexes

# Approve for promotion: N consecutive clean replays of the current bytes
python3 <autonom-root>/scripts/autonom.py teach approve login.yaml --run --minimum-runs 3 --secret TEST_PASSWORD --env LOCALE=en_US
```

`flow check` catches, without a device: negative
`timeoutMs`/`delayMs`/`durationMs`/`maxSwipes`/`chars`, a latitude or
longitude out of range, an empty selector string, and a `match: regex`
pattern that does not compile (`timeoutMs: 0` is legal: one check). An
unknown command, argument, selector field, or match mode names its closest
legal spelling (`Did you mean 'tapOn'?`). `flow fmt --write` refuses with
`comments_would_be_lost` rather than silently dropping YAML comments; in a
directory nothing is written until every file is safe.

## A minimal flow

```yaml
schema: autonom.dev/flow/v1
appId: com.example.app
name: Login
tags: [smoke, auth]
---
- launchApp
- tapOn: Sign in
- inputText:
    value: ${TEST_EMAIL}
    sensitive: true
- assertVisible:
    selector:
      id: home_screen
    timeoutMs: 7000
```

`flow fmt` expands `- tapOn: Sign in` into the explicit selector form with
`match: exact`. Selectors: `id`, `text`, `description`, `role`, plus
`enabled`/`checked`/`selected` and `index`. iOS puts the visible label in
`description`, not `text`, so cross-platform flows prefer `id`, then
`description`.

## Writing a flow

- **Credentials stay out of the file.** Pass `--secret NAME` and reference
  it as `${NAME}`; the value never enters the file, events, journal, or
  summary, so a flow can be committed and shared. An `--env` value that
  reaches a `sensitive: true` slot is treated as a secret too (redacted,
  reproduced as `--secret NAME`, and flagged with a `flow_env_value_sensitive`
  warning) — switch it to `--secret`.
- **Selectors:** prefer `id`, then unique visible text (`description` on
  iOS). Use `index` only for a justified duplicate, because it hides a bad
  selector that breaks on the next layout change.
- **No hand-written waits.** `launchApp` starts the app fresh (cleared task;
  `resume: true` continues where it was), and `inputText` polls for a focused
  field (`timeoutMs`), so a resumed subscreen or a field that is not there
  yet needs no sleep.
- **Subflows stay atomic** (login, dismiss-permissions) and `runFlow`
  composes them; recursion and paths escaping the workspace are refused.
- **Flow files are source: commit them.** If the repository blanket-ignores
  `.autonom/`, un-ignore the flows subtree (`!.autonom/flows/**`).

## Reading a run

Exit `0` passed. Exit `1` is a test failure: the app did not do what the flow
asserts, and stdout carries `status: "failed"` and
`failure.failure_class: "test_failure"`. Exit `2` means the flow or the
machine is wrong (definition or infrastructure), with the usual stderr
envelope. Read the failure evidence before re-running a `test_failure`: the
app state changed, not the harness, so a retry only repeats the failure or
hides a flake, which means the real cause stays unfixed.

How the runtime behaves:

- Assertions poll (default 10 s, per-step `timeoutMs`). Mutating steps fire
  exactly once, and a duplicate selector match refuses instead of tapping, so
  a tap cannot land twice or on the wrong twin.
- Selectors match on-screen nodes only, and duplicates and `index` are
  counted among them: iOS lists Flutter's scroll cache at a 0x0 frame, and a
  flow never asserts, taps, or counts such a node (`scrollUntilVisible` keeps
  scrolling until it is really on screen). Whitespace in a label is
  normalised, so one selector matches the label iOS joins with a newline and
  Android with a space. Before a tap on a sheet that is still animating in,
  add `waitForSettled` — it waits for a still tree and never fails the flow.
- A directory suite runs on one target and skips a flow that cannot run there
  (declared for the other platform, or an Android-only step on iOS) with a
  `flow_skipped_for_platform` warning; `flow list` shows each flow's
  inferred `platforms` up front.
- Per-step events: `~/.autonom/sessions/<id>/flows/<run_id>/events.ndjson`;
  a failing step leaves a screenshot and a hierarchy dump automatically.
- `onFlowComplete` cleanup always runs; its failures are reported separately
  (`hook_failures`) and never mask the primary outcome.
- A run that aborted on a definition or infrastructure error is a JUnit
  `<error>` (`errors="1"`), never a green suite.

### Repair brief

A test failure also carries `repair`: the `--until-step` command that
reconstructs the state the failed step assumed, `ui tree`, the old selector
as a widened `ui find … --mode contains --all`, and the re-verification
commands, with advice keyed by the error code. It names the step that ended
the run (never a recovered retry or a cleanup hook), the file that holds it
(`flow`; `root_flow` is what gets replayed), and `--secret NAME` /
`--env NAME=<value>` placeholders, never values. When the failing step's
hierarchy was captured, `candidates` ranks up to five on-screen nodes by
similarity to the failed selector, each with a ready Flow `selector` and the
`ui find` command that confirms it. Run the commands in order, confirm a
candidate, edit the YAML, and re-run; the brief never rewrites the flow for
you.

### Interrupted runs

`status: "interrupted"` (exit `1`, never a pass) means someone else took the
device: a person's first input in the Canvas, a takeover, or another holder
of the device's control lease. A flow must not fight a person or another
agent for the screen, so the lease is checked immediately before every device
action of every mutating step (also inside polling, retries and
`scrollUntilVisible` attempts). The step that was refused never ran and no
later step runs.

- `failure` carries the control code (`control_held`,
  `control_generation_stale`, `control_lease_expired`, `control_not_held`),
  `failure_class: "control_lost"`, `holder` and `generation`.
- The refused step is listed `skipped` with `skip_reason: "control_lost"`;
  the events have `flow.step.refused` then `flow.run.finished`.
- `onFlowComplete` is skipped (it would change the device); the manifest
  reads `execution_status: "broken"` and `proof` answers `inconclusive`.
- A `retry:` block never retries it. Re-run the flow yourself once
  `autonom control status` shows the device `free`; a release in the Canvas
  does not restart it.

A flow run under a claimed lease (`--control-holder` /
`AUTONOM_CONTROL_HOLDER`) stops when the lease runs out: the executor never
renews on its own, so a flow longer than the lease's TTL ends `interrupted`
with `control_lease_expired`. Acquire with a longer `--ttl` (at most 3600 s)
or run `autonom control renew` in parallel. Without a claim and with no lease
on the device a flow runs as before.

## Approving a flow

`teach approve` counts only replays whose recorded `flow_sha256` (and every
`runFlow` child's `subflow_sha256`) matches the current bytes, so an approval
always describes the flow as it is now. The receipt stores both, and
`app-skill promote` refuses a flow edited since (`flow_source_changed`). Edit,
then replay again; an mtime-preserving copy does not count.

## Done

A flow is done when `flow check` and `flow fmt --check` are clean and
`flow run` passes (exit `0`) on the target platform. For a flow headed for
promotion, `teach approve` has recorded its replays against the current
bytes. When a run fails, report the failure class, the failing step, and the
evidence (the step screenshot, hierarchy dump or `events.ndjson`), not just
the exit code.

## Failure codes

| error_code | Meaning |
| --- | --- |
| `flow_parse_error` | YAML-subset violation; `file`/`line`/`column`/`reason` extras |
| `flow_unknown_command` / `flow_command_invalid` | not a v1 command / bad arguments |
| `flow_selector_invalid` | unknown or deferred selector field, bad match mode |
| `flow_file_not_found` / `flow_path_escapes_workspace` / `flow_cycle_detected` | runFlow graph problems |
| `flow_assertion_timeout` | test failure: the asserted state never held |
| `flow_no_focused_field` | test failure: `inputText` found nothing with keyboard focus to type into (`requireFocus: false` opts out) |
| `flow_var_undefined` / `flow_secret_undefined` | `${VAR}` unresolved / `--secret` not in the environment |
| `flow_no_flows_found` | no flow files (or none match the tag filters) |
| `flow_source_changed` | `teach approve` / `app-skill promote`: the flow or a `runFlow` child changed since its replays or receipt |
| `comments_would_be_lost` | `flow fmt --write` would drop comments; pass `--drop-comments` to accept that |
| `no_active_session` | run `session start` first (see mobile-session) |
| `control_held` / `control_generation_stale` / `control_lease_expired` / `control_not_held` | the device's control lease refused a mutating step: the run ends `interrupted` (`failure_class: control_lost`), see Interrupted runs |

## Related

- `mobile-session` — owning the device session a flow runs in.
- `mobile-screen` — exploring the UI to find stable selectors first.
- `mobile-memory` — prose runbooks; convert a stable runbook into a flow.
- [FLOW.md](https://github.com/aiatsuk/autonom/blob/main/docs/FLOW.md) — the
  machine-checked language reference.
