# CLI compatibility policy

Autonom's CLI is consumed by agents that branch on machine-readable output.
This document is the written half of a policy the repository already enforces
mechanically; every rule below names its enforcement point. Rules may be
strengthened, never silently weakened.

## Error codes

- `error_code` values may be **added but never repurposed or removed** —
  host agents branch on them (`scripts/autonom_lib/errors.py`, module
  docstring).
- The code `flow_not_found` belongs to **network capture** (a recorded HTTP
  request is a "flow" in mitmproxy's vocabulary; `scripts/autonom_lib/network/store.py`).
  It is reserved there forever. The Flow DSL uses a distinct
  code family (`flow_file_not_found`, `flow_parse_error`, …) and must never
  mint `flow_not_found`.
- Codes added in 0.31.0, pinned by `tests/test_error_codes_additive.py`
  together with every older value:

  | Code | Emitted by |
  | --- | --- |
  | `session_already_active` | `session start` and `tour --run` while a session is live (it used to be replaced silently) |
  | `ios_hid_framework_missing` | iOS input when idb's companion cannot load SimulatorKit (Xcode 27 with an old companion) |
  | `output_not_writable` | an `--out`/`--har`/export path that cannot be written, checked before the device is touched |
  | `invalid_simulator_action` | a `simulator` control given an action or category it does not have |
  | `flow_source_changed` | `teach approve` / `app-skill promote` when the flow or a `runFlow` child changed since its runs or receipt |
  | `comments_would_be_lost` | `flow fmt --write` on a file whose comments the canonical output would drop |
  | `signal_unstable` | a warning `code`, not an error: the Android live status-bar pin cannot read the signal back |
  | `stale_ref`, `run_not_found`, `step_not_found` | reserved; no verb emits them yet |

  `selector_required` already existed; it now also answers `ui find` and
  `network mock add` without a target. `report_merge_conflict` and
  `gate_failed` are reserved too; no verb emits them yet.
- Warning codes added in the same release (a `warnings[].code`, never an
  `error_code`, so not in `errors.py`): `stale_pin_dropped` — a status-bar or
  animation record taken on another emulator (or an earlier boot) on the same
  serial was dropped unsent; `pin_not_device_bound` — the emulator's boot
  identity could not be read, so the pin is not re-asserted; `stale_target` —
  `session stop` cleared a session whose target no longer exists. The
  matching response keys `stale_pin_dropped`, `pin_record_dropped`, and
  `stale_target` are additive.
- **One emitted code changed:** an unknown `simulator` action used to fail
  with `flow_command_invalid` and now fails with `invalid_simulator_action`.
  `flow_command_invalid` itself is unchanged and still answers bad
  `--value` keys and values. An agent that matched the old code for unknown
  actions should match both.
- 0.31.0 also adds one UI code, pinned by `tests/test_fix_ui_core.py`
  (`ErrorCodeTests`):

  | Code | Emitted by |
  | --- | --- |
  | `element_offscreen` | `ui tap` (and a long press) on a node that is not laid out on screen — iOS lists Flutter's scroll cache at a 0x0 frame, and the tap used to land on the screen's origin and report success. The envelope carries `ref`, `bounds` and `match_count`; nothing is dispatched. A flow classifies it as `test_failure` |

- **Other emitted codes that changed in 0.31.0** — each used to be the
  wrong answer, and each is pinned by a regression test:

  | Situation | Was | Now |
  | --- | --- | --- |
  | `simulator push send` without `app_id` (and no session app) or without a JSON `payload` | `flow_command_invalid` | `invalid_value`, with `missing` |
  | Android `simulator clipboard set` on a build without `cmd clipboard` (API 36) | exit 0, `ok: true`, `supported: false` and a `clipboard_unsupported` warning | exit 2, `unsupported_capability` (`reason: clipboard_unsupported`, `supported: false`) |
  | Android `simulator clipboard get` | `invalid_simulator_action` (there was no `get`) | `unsupported_on_platform` — `get` exists now and reads the iOS pasteboard |
  | iOS `simulator clipboard get` with no usable `xcrun` | `backend_failed` ("could not read the pasteboard") | `simctl_not_found`, like every other control |
  | Android `logs tail --package X` / `logs follow --source device --package X` where X is not installed | exit 0 with unfiltered (or no) lines | `app_not_installed` |
  | `ui tap` on a node with no area | exit 0, a tap at (0, 0) | `element_offscreen` |
  | `ui tap` / `ui find` whose selector matched one node on screen and an off-screen copy (iOS) | `ambiguous_selector` | the on-screen node; `--index` counts on-screen matches, so an index past them is `selector_index_out_of_range` (every match is counted only when none is on screen) |
  | `flow run <dir>` with a flow whose platforms exclude the target (`requires.platform` names the other platform, or an Android-only step on iOS — `flow_validator.flow_platforms`) | the suite aborted with that flow's pre-flight code (`unsupported_on_platform`, `unsupported_key_for_platform`, or `flow_requirements_unmet` for the declared platform) | the flow is skipped with a `flow_skipped_for_platform` warning and listed in `skipped_flows`; when no flow can run, `flow_no_flows_found` (with `skipped`). Only a platform mismatch is skipped: a flow refused for anything else — a missing capability from `requires.capabilities` or `setup` (`flow_requirements_unmet` from the provider pre-flight) — still stops the suite as before, and a single file is still refused at its step |
  | Android `network attach` when adb cannot read the current global proxy | exit 0; adb's error text was saved as the previous proxy and written back to the device by `detach` | `backend_failed` before anything is written |

- Other warning codes added in 0.31.0 (`warnings[].code`, never an
  `error_code`): `url_opened_chooser`, `url_not_handled` (`open`);
  `unverified_skipped` (a recorded pid that `ps` cannot vouch for was not
  signalled: `cleanup`, `session stop`, `record stop`, and the log-stream
  restart after `simulator keyboard pin` / `session clear --strategy
  reinstall`);
  `log_filter_degraded`, `process_name_not_filtered` (Android `logs tail` /
  `logs follow --package`); `log_stream_stopped` (`simulator keyboard pin`
  with a reboot, `session clear --strategy reinstall`);
  `companion_left_running` and `group_remnant_left_running` (`session stop`;
  the latter also `cleanup` and `doctor`);
  `flow_skipped_for_platform` (`flow run <dir>`); `no_frames` (`metrics frames
  capture`); `cpu_stale` (`metrics snapshot`); `flutter_proxy_hook_required`
  (iOS `network attach`); `screen_not_settled` (flow `waitForSettled`);
  `launch_args_not_compilable`, `clear_state_not_compilable_on_ios`,
  `uninstall_not_compilable`, `open_url_not_compilable`,
  `open_url_not_recoverable` (`flow create`).
  `network status` now raises `persistent_mocks_active` as `network start`
  and `doctor` do.
- Shared control (0.36.0) adds four codes, `control_held`,
  `control_generation_stale`, `control_lease_expired` and `control_not_held`,
  and the warning codes `evidence_write_failed` and `session_unreadable`; see
  [Concurrent sessions and shared control](#concurrent-sessions-and-shared-control-0360).
- The ticket pre-test follow-ups (0.36.2) add five codes,
  `clipboard_unavailable`, `pretest_damaged`, `race_needs_count`,
  `check_not_ended` and `git_missing`, and change three emissions; see
  [Ticket pre-test follow-ups](#ticket-pre-test-follow-ups-0362).
- Android reads (0.37.0) add one code, `ui_not_idle`, and change one
  emission (a screen that never goes idle was `backend_failed`); see
  [Android reads: never-idle screens and element state](#android-reads-never-idle-screens-and-element-state-0370).
- The agent profile (0.37.0) adds one code, `interrupted` (the exit-130
  envelope of an interrupt now carries `error_code` and `hint` like every
  other envelope; it had neither), and one warning code,
  `ui_do_not_compilable`; see
  [Agent profile, one-line JSON and observe](#agent-profile-one-line-json-and-observe-0370).
- The iOS device daemon (0.37.0) adds five codes, `input_unconfirmed` (a
  warning code, and an `error_code` for an input whose events
  `idb_companion` did not confirm), `ios_input_blocked` (a warning code),
  `ios_display_not_lit` (an `error_code`), `companion_too_old` and
  `daemon_unreachable` (values of the new `transport_reason` key, and the
  daemon's own error codes), and no emission on the `idb` process changes; see
  [iOS device daemon](#ios-device-daemon-0370).
- The Android helper (0.38.0) adds one code, `android_helper_unavailable`,
  and the warning code `invalid_android_ui_backend` (`doctor`); see
  [Android helper: lifecycle and `ui helper`](#android-helper-lifecycle-and-ui-helper-0380).
  Routing the Android `ui` verbs through the helper adds no code; see
  [Android UI through the helper](#android-ui-through-the-helper-reads-inputs-settle-and-the-guard-0380).
- Android typing (0.38.0) adds two codes, `text_not_typable` and
  `fill_target_mismatch`, the warning codes `text_incomplete` and
  `text_mismatch`, and a new emission of `no_focused_field` (the Android
  helper) and of `invalid_value` (`ui key` names); see
  [Android typing, `ui fill` and key names](#android-typing-ui-fill-and-key-names-0380).
- Simulator slimming (0.39.0) adds four codes, `slim_unsupported_runtime`,
  `slim_not_persisted`, `slim_profile_invalid` and
  `simulator_service_disabled`, and the warning codes `slim_not_started`,
  `slim_core_kept`, `slim_universal_links_off` and `slim_push_off`; 0.41.0
  adds the warning codes `slim_pair_split` and `slim_protected_off`; see
  [Simulator slimming](#simulator-slimming-0390).
- Push compose and Android delivery (0.39.0) add one code, `push_not_delivered`
  (`reason`: `no_root`, `no_receiver`, `not_received`, `rejected`, and on iOS
  `no_visible_content`), the warning codes `push_payload_large`,
  `push_notifications_denied`, `push_shade_only` and
  `push_silent_unconfirmed`, and change two emissions: `simulator push send`
  on an Android emulator was `unsupported_capability` and now delivers, and a
  push the iOS Simulator refuses for showing nothing was `backend_failed`; see
  [Push compose and Android delivery](#push-compose-and-android-delivery-0390).

## Response shape

- **JSON is printed on one line.** Every JSON reply on stdout is one compact
  line (`separators=(",", ":")`, non-ASCII text as is), for every caller and
  every session profile, with the same keys, values and key order the
  indented form had; stderr error envelopes and NDJSON streams were already
  one line per object. Pinned by `tests/test_one_line_json.py` and the
  `ui tap` pin in `tests/test_control_cli.py`; see
  [Agent profile, one-line JSON and observe](#agent-profile-one-line-json-and-observe-0370).
- Response keys are **additive-only**. Removing, retyping, or renaming a key
  fails `tests/contract_probe.py` `compare()` against
  `tests/fixtures/android_contract_golden.json`.
- The golden is **never regenerated in a feature PR**: `contract_probe.py
  --write` re-blesses whatever the current build emits, silently erasing the
  protection. New probes are appended to the fixture by hand.
- `--serial` and the `serial` response key are **permanent**
  (`scripts/autonom_lib/platform.py`; guarded by
  `tests/test_contract_golden.py`). Device-touching payloads always merge
  `target.identity()` — `platform`, `target_id`, and `serial` on Android.
- Success payloads carry `"ok": true`. Soft problems ride in a `warnings`
  array whose entries use the key `code`; hard failures use `error_code`.
  This asymmetry is frozen as-is — smoothing it over would break both kinds
  of consumer.
- **`verified` means read back.** A payload says `verified: true` only when
  the state it set was read from the device afterwards and matched. Where
  nothing can be read back the key stays and answers `false`, and a
  `verification` key says why (`read_back`, `mismatch`, `unavailable`,
  `unsupported`, or a reason string). Consumers that treated `verified` as
  "the command ran" must look at `ok` instead; `verified: false` with
  `ok: true` is a success whose effect is unconfirmed.
- iOS `network attach` keeps answering `attached: "unknown"` and adds
  `attach_state: "manual"` next to it; its `mode` changed from `"automated"`
  to `"manual"`, so the two no longer contradict each other (`mechanism`
  names what was automated). `network status` keeps `attached` as a bool or
  `"unknown"` exactly as before.
- **Transparent Android capture is additive.** `network attach --system-ca`
  answers `mode: "transparent"` with `capture_mode: "transparent"`,
  `http_proxy_routed`, and `system_ca` (`{installed, hash, api, method,
  reversible, verified, checked_via}`); the app-proxy path now also carries
  `capture_mode: "app_proxy"` in the session network record. `network status`
  gains `capture_mode` (and, on the transparent path, `system_ca` and
  `http_proxy_routed`). `devices boot --http-proxy HOST:PORT` adds `http_proxy`
  to the boot payload. No existing key changed type or meaning. The refusals
  reuse the existing `unsupported_capability` code (never a new code) with a
  `capability` extra: `network.system_ca` on a non-rootable / Play image
  (`reason: adb_root_refused|adb_root_unavailable|physical_device`), and
  `network.transparent_capture` when the emulator was not booted proxy-routed
  (`reason: emulator_not_proxy_routed`, with `expected`/`observed`) or while an
  app-proxy attach is active (`reason: app_proxy_attached`, with
  `device_proxy`; `network detach` restores the device's saved global proxy
  first — switching modes on top of it would lose that value).
- **`network status` in transparent mode** answers `attached: true` with a new
  additive `evidence` value `"transparent_proxy"`, `target_flow_count ==
  recent_flow_count`, and `unattributed_flow_count: 0`, while the process
  registry still shows the session's emulator booted routed through the
  recorded proxy (a registry read, never a device call). Every flow on the
  proxy is then *counted* as the device's regardless of its `client_ip` (all
  `127.0.0.1` by design); a host process using the port would be counted too,
  which is the accepted default on a dedicated test host. The loopback
  attribution heuristic (`scripts/autonom_lib/network/attachment.py`) is
  skipped only in that case. Once the route is gone (`devices shutdown`, or a
  reboot without `--http-proxy`) status answers `attached: false` with the
  added `evidence` value `"transparent_route_gone"` and a `reason` (unless a
  guest-network `10.0.2.x` flow still proves attachment, as on the app-proxy
  path); loopback
  flows are unattributed again, and the device proxy setting is not read
  (transparent mode never wrote one). `network requests` never filtered by
  client attribution, so it lists these flows either way; `attachment.py` value
  types are unchanged (`transparent_proxy` and `transparent_route_gone` are
  added `evidence` strings).
- **`system_ca_unverified`** is an added `warnings[].code` (never an
  `error_code`, so not in `errors.py`): `network attach --system-ca` installed
  the CA but could not confirm it from a zygote mount namespace. The attach
  still stands (`attached: true`) with `system_ca.verified: false` — HTTP is
  captured and the change is reversible.
- **Verification scope.** The transparent path is verified live only on
  **API >= 34** (APEX conscrypt, `method: apex_conscrypt`). The API < 34 path
  (`method: system_cacerts`, the `/system/etc/security/cacerts` remount) is
  implemented but **not yet verified on a device**; it is documented as such and
  not claimed to work.
- **A recorded flow's `host` is the requested name.** The addon
  (`scripts/autonom_lib/network/mitm_addon.py`) used to record
  `flow.request.host`, which is the CONNECT target; under the emulator's
  `-http-proxy` every CONNECT names an IP, so `host` read that IP while
  the app asked for a name, and `network requests list --host` and
  `network mock add --host` both missed every flow. `host` (and host-based mock
  matching) now use mitmproxy's `pretty_host` — the Host header / `:authority`,
  falling back to `request.host`. When the CONNECT target is a literal IP that
  differs from the name, it is kept in an additive `server_ip` field. The key
  set and type are unchanged; the value differs only where the Host header and
  the CONNECT target disagree (in practice, the transparent path). Flows recorded
  earlier keep their stored `host`.

### Behaviour and value changes (0.31.0)

Key sets stay additive except where a row says a key is dropped; these
change what a value means or what a verb does, so an agent that branched on
the old answer must read them.

| Verb | Before | Now |
| --- | --- | --- |
| `network status` | any flow in the last minute made `attached: true, evidence: recent_flows` — a host `curl` through the proxy included | a flow counts only when its client is the target: Android guest flows (`10.0.2.x`) give `target_flows`; loopback flows are unattributed (the emulator's NAT and a host process look the same) and the device's proxy setting, read back, decides (`device_setting`, `device_proxy_cleared_externally`, or `setting_unreadable` when adb cannot read it); on iOS traffic never proves attachment (`"unknown"`, `host_traffic_indistinguishable`, with a `reason`). `recent_flows` is never answered; `target_flow_count`, `unattributed_flow_count`, `recent_user_agents` are additive |
| `ui find --all` | matches in tree order | on-screen matches first (tree order), then off-screen ones — position *i* is what `--index i` selects; each match carries `index` (null for an off-screen match no index reaches while another is on screen). With no match on screen the order is the tree's, as before |
| `ui find` (no `--all`), `ui tap` | every match counted, off-screen copies included | on-screen matches first (see the code table above) — the node `ui tap` acts on is the node `ui find` answers; its match carries the additive `index` too (the `--index` that selects it) |
| `ui wait --settled`, flow `waitForSettled` | an unsettled result always read "the tree was still changing … (0 change(s) over 1 snapshots)" | "still changing" only when the last snapshot was a change; "the tree changed N time(s), then held still for X ms, less than the Y ms quiet window" when it settled too late; "could not confirm the screen settled: only 1 snapshot fit in N ms (a dump takes ~M ms); raise --timeout-ms" (or identical snapshots that held still for less than the quiet window) when nothing was seen changing — with one hint per case. Same code (`screen_not_settled`), same exit 1 / `ok: false`; the result gains `dump_ms` (the slowest dump) and `stable_ms` (how long the last tree held still) |
| `session stop`, `record stop`, `record start` | signalled (or, for `record start`, trusted) the log-stream and recorder pids stored in the session file | a pid is signalled only once its command line shows it is still that process — whole arguments, never substrings: the bounded writer's own script line plus the session's stream file followed by its cap (not `tail -f <file>`, not `<file>.bak`); `recordVideo`, the UDID and the recording path; `screenrecord`, `/sdcard/autonom-recording.mp4` and the adjacent pair `-s <serial>` (a session on `R58M123` never claims `R58M123ABCD`'s recorder) — and, where there is a registry row, its signature too; otherwise nothing is sent (`unverified_skipped` warning when `ps` cannot say) and `session stop` adds `teardown_verification`. `teardown[].detail` keeps its bool type |
| log-stream restart (`simulator keyboard pin` reboot, `session clear --strategy reinstall`) | — (new in 0.31.0) | a reboot never signals the old writer; a reinstall stops it only once verified. A recorded pid that now runs something else is not the writer, so a new stream is started; one `ps` cannot vouch for is left alone with no second writer (`unverified_skipped`) |
| `metrics frames capture` | a window of 0 frames reported gfxinfo's `percentile_*_ms` (its histogram's top bucket, 4950 ms) and `janky_percent: 0` | those keys are **dropped** for 0 frames, and `no_frames` is warned (also at the top level) |
| `metrics snapshot` (Android) | `cpu.process_percent` from `dumpsys cpuinfo`, whose window may have closed minutes earlier | a fresh sample (two `/proc` reads 0.5 s apart) on the one-core scale (two busy cores read 200); cpuinfo only as the fallback, with its window in the additive `cpu_sampling` and a `cpu_stale` warning when old |
| `metrics trace --preset simpleperf` | `simpleperf record -p <pid>` with the default event | `record --app <id> -e cpu-cycles` when `simpleperf list hw` lists it, else `cpu-clock` |
| `metrics list-presets` | `hitches` available wherever xctrace is | `hitches` is `available: false`, `reason: unsupported_on_simulator` (Instruments refuses it on the Simulator) |
| `session launch` (Android, resume) | `monkey` (which reset a pinned rotation) | `am start -W -n <launcher> -a MAIN -c LAUNCHER -f 0x10200000`, the launcher's own intent, with `component` and the `launch` report; `monkey` only when no launcher activity resolves. An explicit `--activity` resume now waits (`-W`, 60 s) |
| `processes` | `live`, `orphans`, `stale_entries`, `harness` | adds `background` (session-owned log streams, canvas pairs, companions) and `group_remnants`; `live` stays proxies only |
| `cleanup` (default) | killed any registered orphan | kills a registered non-proxy process only while it runs the recorded command and (its session stopped, or it is a supervised child whose supervisor died, or it has no owner and no intact artifacts directory). Never: harness rows (emulators), a running session-less supervisor, a child whose supervisor lives, a live session's rows, or a group whose leader is gone |
| `cleanup --all` | proxies | also the `background` category, under the same checks |
| `cleanup` results | `terminated`, `termination_failed` | actions may also be `already_exited`, `pid_reused`, `unverified_skipped`, `group_remnant` (no signal sent for the last three); adds `skipped_unverified`, `group_remnants`, `skipped_group_remnants`; `still_live` counts `background` too |
| `session stop` | stopped the recorded log-stream pid, recorder, proxy | also terminates every registry row the session owns (after a signature check) and records `process_teardown`; a companion it did not start and a group remnant are reported, never killed |
| process registry rows | detail keys stored as given | keys whose value is null are dropped; a `command` is stored redacted; a `signature` may be a list of marks that must all appear (an `idb_companion` row records the binary and its simulator's UDID; a log-stream row the writer's script line and ` <stream file> `). A log-stream row whose signature is a bare stream path (written before that) matches only the bounded writer of exactly that file, never `tail -f <file>`. `ps` is read under a UTF-8 locale whatever the caller's, so a path under a non-ASCII `AUTONOM_HOME` is compared as itself; `session stop` keeps a log-stream row whose own signature still matches the live process, and one `ps` could not render (`unverified_skipped`) |
| `cleanup`, `session stop` on a row whose `signature` is empty (`""`, `[]`, `[""]`, null) | signalled without any check (an empty signature was skipped as if absent) | `unverified_skipped`, never signalled: an empty mark matches every command line. Only a row with no `signature` key keeps the unchecked stop — a proxy found by its command line in the same scan, and rows written before signatures existed (harness emulator rows have none too, but are never stopped here) |
| `logs follow` | a final unterminated fragment that reached `--max-lines` ended with eof reason `stream_ended` | `max_lines` |
| `logs tail` | `count`, `lines`: the last `--max-lines` lines, with no sign that older ones matched | adds `total_matched` (lines that matched before the cut; at least that many when an iOS stream file held more than four times `--max-lines`) and `truncated` (older matching lines were left out; with such an iOS stream file it means the older lines were not searched) |
| `logs tail --max-lines 0` on an iOS session's stream file | one line, reported as a cut (`total_matched=1`, `truncated=true`) | every line of the `--since` window (30 s by default), with true counts; a read with a line limit is unchanged (the last lines, whatever their age) |
| `crash show` | `preview` of the first 100 lines, with no sign that the report had more | adds `preview_truncated` (the report is longer than the preview) and `lines_total` (its line count); `saved` still holds the whole report when a session is active |
| `logs tail` / `logs follow` (Android `--package`) | `--pid` of a running process, else every line | the app's uid on API 31+ (and the lifecycle lines naming it; earlier processes of the app included), the running pid on older APIs (`log_filter_degraded`), else lines naming it; `filter` is reported; `com.x:remote` filters by `com.x`'s uid with `process_name_not_filtered` |
| `logs tail` / `logs follow` / `--log-stream` (iOS `--package`) | a predicate on the bundle id's last component, which never names a Flutter app's `Runner` | The `log` predicate (`log stream`, `log show`) is the subsystem or the executable (`processImagePath`/`senderImagePath ENDSWITH "/Runner"`), else a distinctive last component — never the container path: after a reinstall of the same build the unified log keeps reporting the first container the binary was seen at. It admits every app with that executable name (every Flutter app is a `Runner`), so lines are narrowed on the client by image UUID: a record whose `processImageUUID` or `senderImageUUID` is one of the installed binary's LC_UUIDs (or one the session recorded) is kept whatever its path, and one whose UUIDs are all other is dropped even under the app's path; with no UUID known, the installed bundle path, else the executable, decides as before. `--package` narrows `logs tail` (the session's stream file, else `log show`, whose output it used to take as the predicate gave it) and `logs follow --source device` — live, from the current session's file (plus the UUIDs that session recorded) and in a `--session-id` replay — to that app; `logs follow --path`/`--source <stream id>` take no package (as before, `--package` is ignored there). The replay matches the session's own app (`--package` equal to its `app_id`) by the identity its stream recorded — `log_stream_executable`, `log_stream_image_uuids`, without asking the device — and any other `--package` by its installed binary, resolved fresh (it used to apply the recorded executable to whatever package was asked for). The session's `--log-stream` file holds the raw records of every same-named app, and they count against the writer's cap (`AUTONOM_IOS_LOG_MAX_MB`, one rotation): a chatty other `Runner` rotates the app's own records out sooner. They are not dropped when written, deliberately: a build installed while the stream runs (outside Autonom) has UUIDs the writer does not know, and a write-time filter would lose its records for good; read against the installed binary, they are kept. So a read of the session's own stream file (`logs/stream.ndjson` or its `.1` rotation — the same file, so a hard link or a case variant on a case-insensitive volume counts too) without `--package` is narrowed to the session's app: `logs follow` by default, with `--source log_stream` or `--path logs/stream.ndjson[.1]`, `logs follow --source device` from the session's file or in a `--session-id` replay, and `logs tail`. The recorded identity is used at once — `log_stream_executable`, `log_stream_image_uuids`, and the binary at `log_stream_bundle_path` read again from disk while that install is still there — with no device asked. That install counts only while its `Info.plist` names the session's `app_id`: a recorded path now holding another app's bundle is treated as gone, and a bundle whose `Info.plist` names another identifier never lends its binary's UUIDs (a missing or unreadable plist, or one naming no identifier, still falls back to the executable name when the binary is looked up). Only for the current session, and only when that install is gone (a reinstall, perhaps of another build), belongs to another app or was never recorded, is the simulator asked for the installed app, for at most 5 s, and a probe that fails or times out keeps the recorded identity without an error. A package-less `--session-id` replay never asks the device (nor one whose `--package` is the session's app; another `--package` is resolved from its installed binary, as above); the file is read raw when the session has no app or nothing identifies it — a past session that recorded no identity, a current one that recorded none and whose app is not installed. Any other `--path` is followed raw, as before; a live `logs follow --source device` without `--package` is the whole device log, and so is `logs tail` from `log show` without one. `session outputs` lists the file with a `follow_hint` (`logs follow --path logs/stream.ndjson`, narrowed as above) and a `shell_hint` (`tail -f`), which shows the raw file. Flow evidence (`--collect logs`, failure evidence) and report bundles never read the stream file: the evidence is `log show`, narrowed to the session's app when it has one. The session record gains the additive `background.log_stream_image_uuids` and `background.log_stream_bundle_path` — what the writer was started with, taken from the lookup that named its predicate; `logs tail` and the follow's `eof` line gain the additive `image_uuids` (sorted) when records were matched by UUID, and `logs tail` reports `executable` for a package-less read of the stream too. The `log` tool's banner and trailer are dropped. |
| `flow check`, `flow list` | `platforms` was `requires.platform` or both | inferred: both minus iOS when a step that runs there is Android-only |
| `report suite --last N` | the N most recent runs | the latest run of each of the N most recently run flows (a re-run replaces its flow's earlier run); `report history --last` still counts runs |
| `flow export --format maestro` | a tap with `timeoutMs` refused | exported as `extendedWaitUntil: {visible: <selector>, timeout: N}` then the tap |
| `session outputs` | session streams and the journal | also `metrics/` and `recordings/` entries (additive `followable`, `directory`); the open hint is `open` on macOS, `xdg-open` where installed, absent otherwise |

`waitForSettled` is a new Flow command (additive), declared `since` 0.31.0,
the release that carries it.

### Mobile Canvas scrcpy transport (0.31.0)

No `error_code` is added. `canvas serve` refuses with existing codes, checked
before node starts:

| Situation | Code |
| --- | --- |
| `--scrcpy-version` that does not look like `4.1`, `--scrcpy-version` without `--scrcpy-server`, a `--scrcpy-server` that is not a file, `--max-size` outside 320..4096, `--bit-rate` outside 100000..100000000 | `invalid_value` |
| `--transport scrcpy` or `--scrcpy-server` for an iOS Simulator | `unsupported_on_platform`, `capability: "canvas.scrcpy"` |
| `--transport scrcpy` when no source is configured at all (no flag, no `AUTONOM_SCRCPY_SERVER`, no `SCRCPY_SERVER_PATH`, no `scrcpy` on `PATH`) | `tool_missing`, `tool: "scrcpy"`, `capability: "canvas.scrcpy"`, with the install hint |

A configured server that is missing or is not 4.1 is found by the Canvas
itself: with `--transport scrcpy` it exits non-zero with one stderr line
that starts `android-emulator-browser: canvas.scrcpy:` and carries the
install hint; with `auto` it falls back and says why. The Canvas speaks the
scrcpy 4.1 protocol only (scrcpy keeps no compatibility between releases),
so upgrading scrcpy turns the transport off until Autonom supports the new
version; nothing else breaks.

| Surface | Before | Now |
| --- | --- | --- |
| `canvas serve --transport auto` on Android | `screenrecord` + ffmpeg, else `screencap` | scrcpy when a scrcpy-server 4.1 resolves (`--scrcpy-server`, `AUTONOM_SCRCPY_SERVER`, `SCRCPY_SERVER_PATH`, an installed `scrcpy`), then `screenrecord` + ffmpeg, then `screencap`. On scrcpy the page streams over `/ws/video` and sends input over `/ws/control` instead of `/stream.mjpeg` and the HTTP input endpoints. `--transport screenrecord` or `screencap` keeps the earlier choice |
| `canvas serve --fps` | always forwarded, default 15 | forwarded only when given: the multipart default stays 15, and scrcpy caps at 60 unless `--fps` is given |
| `/status` | — | `transport` may be `scrcpy`; additive `fallback_reason` (null unless `auto` on Android skipped a transport) and `scrcpy` (null unless a 4.1 server resolved: `version`, `server_path`, `source`, `session_state`, `width`, `height`, `packets`, `bytes`, `key_frames`, `restarts`, `video_clients`, `control_clients`, `journal_pending`, `journal_dropped`) |
| Android H.264 detection (`screenrecord_h264`, `/stream.h264`, the `screenrecord` transport) | `--output-format` listed by `screenrecord --help` | a `screenrecord --output-format=h264 --time-limit 1` run of at most 5 s must yield an H.264 SPS. API 36 targets, whose help omits the hidden option although it works, now get `screenrecord_h264: true`; Canvas start can take up to 5 s longer on a device without H.264 output |
| Any Canvas request or upgrade whose `Host` is not `127.0.0.1:<port>` or `localhost:<port>` | served | 403 `Host not allowed`; a port forward must keep the Canvas port and use one of those names |
| A plain HTTP request that carries an `Upgrade` header but is not a WebSocket handshake for `/ws/video` or `/ws/control` (`Upgrade: h2c` from `curl --http2` or Java's HttpClient) | served | still served by the normal handler; on Node versions whose `http.createServer` ignores `shouldUpgradeCallback`, on a connection closed after the answer, and there a request with a body (any `Transfer-Encoding`, or a `Content-Length` other than zero) gets 400 asking to resend it without the `Upgrade` header, while a zero `Content-Length` (`0`, `00` or any run of zeros) is accepted as no body |
| The page loaded in a frame | shown | refused: 403 for framed loads (`Sec-Fetch-Dest` iframe, frame, embed, object, fencedframe), `frame-ancestors 'none'`, `X-Frame-Options: DENY` |
| `POST /auth` without a token | 401 | with a valid session cookie, from a same-origin fetch, `{"ok": true, "csrf": ...}` so a reloaded page resumes; otherwise 401, or 403 for another origin |
| Multipart clients (`/stream.mjpeg`) | one capture loop per page | one shared loop per Canvas; a client more than 2 MiB behind skips frames |
| `doctor` | — | additive `optional_tools.scrcpy` (`state`, `ready`, `optional`, `capability`, `path`, `server_path`, `version`, `required_version`, `source`, `install_hint`, `error`), kept out of `tools` so it never affects `--strict`; `overrides` may list `AUTONOM_SCRCPY_SERVER` and `SCRCPY_SERVER_PATH` |
| `doctor` | — | additive `optional_tools.node` (`state`, `ready`, `optional`, `capability`, `path`, `version`, `required_version`, `source`, `install_hint`, `error`), never part of `--strict`; warning code `ios_daemon_node_unavailable` when simctl and idb work, the iOS device daemon is not turned off, and no Node 22+ is found |
| `scripts/bootstrap.sh` | arguments other than `--install` ignored | `--with-scrcpy` added (with `--install`, installs scrcpy); any other argument prints the usage and exits 2; an "Optional tools" section reports scrcpy without ever failing the check |
| Journal | — | the scrcpy path adds the verbs `ui gesture`, `ui scroll`, `ui paste`, `ui system` and `ui control`, and writes `ui key` and `ui text`, all with argv `ui <kind> <canvas>` and a `canvas-<kind>` action detail carrying `transport: "scrcpy"`. Its `key` is the numeric Android keycode where the HTTP path writes a `KEYCODE_*` name |

`/tap`, `/swipe`, `/key`, `/text`, `/control`, `/frame`, `/stream.mjpeg`,
`/stream.h264` and the iOS path keep their behaviour; `/control` now also
lifts the pointers and keys of WebSocket connections it refuses. `/text`
keeps its conservative ASCII rule; Unicode text exists only on the scrcpy
transport, where it replaces the device clipboard.

### Mobile Canvas display presets (0.32.0)

Additive. No `error_code`, CLI verb or flag is added, and a Canvas that never
changes the display runs no `wm` command and behaves as before.

| Surface | Before | Now |
| --- | --- | --- |
| `POST /display` | 404 | `{"preset": "small" \| "pixel-10" \| "pixel-fold" \| "pixel-fold-closed" \| "tablet" \| "default"}` (0.37.0 replaced `pixel-11` with `pixel-10` and added `pixel-fold-closed`), under the token or cookie plus `X-Autonom-CSRF`, `Host` and handoff rules of `/tap`. 200 `{"ok": true, "display": {"preset", "width", "height", "density"}}` once the change reads back; 400 for an unknown preset (naming the valid ids) or on iOS (`Display presets are Android-only`); 409 when paused, owned by another origin, or replaced by a newer request (`superseded: true`); 502 when a `wm` command fails or the read-back differs (naming the command and the values in effect); 503 while the Canvas stops. A refused request runs no `wm` command |
| `POST /tap`, `POST /swipe` | `x`, `y` (`x1`, `y1`, `x2`, `y2`, `duration`) in display pixels | additive optional `dw`, `dh`: the display size the points were computed for. When both are given and differ from the size read back when the input's turn comes, the points are scaled to that size, so a page that has not yet polled a display change made elsewhere still taps where it shows; the page sends them once it knows the size. 400 (`dw and dh must both be integers from 1 to 10000`) with no device action when only one is given or either is not such an integer. Requests without them, as agents send, behave as before |
| `/ws/control` | `{"t": "display"}` refused as an unknown message type | `{"t": "display", "preset": ...}` accepted under the handoff rules; replies `{"t": "display", "ok": true, "display": {...}}`, or `error` with `for: "display"` (and `superseded: true` for a replaced request) |
| `/status` `display` (Android) | `width`, `height` from the action bridge | `width`, `height` and the additive `density` from `wm size` / `wm density`, read at most every 2 s (the bridge's size when `wm` cannot be read); additive `preset` (a preset id, `default`, or null for an override the Canvas did not make) and `presets` (`id`, `label`, `width`, `height`, `density`; `default` has no numbers). iOS unchanged |
| `state` message | — | additive `presets`, and `preset` and `density` from a reading at most 2 s old |
| `window.autonomCanvas.stats()` | — | additive `display` (`preset`, `density`, `picker`, `pickerDisabled`) |
| Journal | — | adds the verb `ui display` (argv `ui display <canvas>`, a `canvas-display` action detail) with `preset` (a preset id, or `restore` for the stop-time restore by `system`), `width`, `height`, `density`, origin and `transport` (`scrcpy`, `screenrecord` or `screencap`). The bridge allowlist grows by this kind only |
| Canvas stdout | — | `Display: <preset> <W>x<H> @ <density>` per change; `Display restored: <W>x<H> @ <density>` or `Display restore failed: ...` at stop |
| Canvas stop (SIGINT, SIGTERM, SIGHUP) | ends the device server and its `adb forward` | also puts back the size and density overrides found before the first display change, within the 3 s shutdown budget; nothing when the Canvas made no change |
| The page | one side panel of text buttons | rebuilt: toolbar with the Android Size menu, device frame, a pill of icon buttons, an inspector, light and dark themes. Every control stays reachable, several under a new name: Apps is Recent apps, Vol − and Vol + are Volume down and Volume up, Wake is Wake screen, Alerts is Notifications, Quick is Quick settings, Collapse is Collapse panels, Clipboard is Copy device clipboard, Type text is Send, and the ↑ ↓ ← → text buttons are icon-only buttons named Up, Down, Left and Right. Back, Home, Recent apps, Rotate, Volume down, Volume up and Power (the pill) and Delete (Keys) are icon-only buttons named by `aria-label` and tooltip; Enter keeps its text; Reconnect stream moves under Stream in the inspector. Take control and Pause input buttons are new, and the ids `video`, `screen`, `status`, `text`, `clipboard`, `device`, `refresh`, `window.autonomCanvas` and its `stats()` / `send()` keep their meaning; the status text now sits in the collapsed Diagnostics panel |

A Canvas killed with SIGKILL leaves the preset on the device until
`adb -s <serial> shell wm size reset` and `wm density reset`; a second Canvas
on the same device takes the first one's preset as its original. Both are
documented in the `android-emulator-browser` skill.

### Mobile Canvas iOS idb transport (0.33.0)

Additive. No `error_code` is added. `canvas serve` gains `--transport idb`
and `--idb-companion PATH` and refuses with existing codes, checked before
node starts:

| Situation | Code |
| --- | --- |
| `--idb-companion` that is not an executable file, without `--transport idb` | `invalid_value` |
| `--transport idb` or `--idb-companion` for an Android target | `unsupported_on_platform`, `capability: "canvas.idb"` |
| `--transport idb` without a usable idb_companion: `--idb-companion`, else `AUTONOM_IDB_COMPANION_BIN`, else `idb_companion` on `PATH`, where a set flag or variable that is not an executable file is reported, not skipped (`AUTONOM_IDB_COMPANION` is never read) | `tool_missing`, `tool: "idb_companion"`, `capability: "canvas.idb"`, with the install hint |

The canvas server started directly makes the same two `canvas.idb` refusals
with the same JSON object on stderr and exit code 2.

| Surface | Before | Now |
| --- | --- | --- |
| `canvas serve --transport auto` on an iOS Simulator | `simctl` screenshots, input over HTTP | idb when idb_companion is found: the page streams H.264 over `/ws/video` and sends input over `/ws/control`, as on scrcpy; screenshots otherwise, with `fallback_reason`. `--transport screencap` keeps the earlier choice. A Canvas on a machine with idb_companion installed now starts one companion process while a page is open |
| `/status` | — | `transport` may be `idb`; `fallback_reason` is also set for `auto` on iOS; additive `idb` (null unless idb_companion resolved: `companion_path`, `source`, `session_state`, `companion_pid`, `width`, `height`, `points`, `orientation`, `rotation`, `packets`, `bytes`, `key_frames`, `restarts`, `companion_starts`, `streams_opened`, `stream_restarts`, `forced_key_frames`, `hid_events`, `video_clients`, `control_clients`, `journal_pending`, `journal_dropped`) |
| `state` message on iOS | — | additive `orientation` and `rotation` (clockwise degrees the page turns the portrait picture); Android `state` messages are unchanged |
| `/ws/video`, `/ws/control` on iOS | 409 | served on the idb transport; a second pointer, Android keycodes, paste, clipboard, Back, volume, rotate, notifications and display presets are answered with an `error` naming why |
| Journal records | `transport: scrcpy` | the bridge also accepts `transport: idb` for every kind except `display`; iOS text from the control socket is a `ui text` entry whose detail names `transport: idb` |
| `AUTONOM_IDB_COMPANION` | `host:port` of a remote companion | unchanged; the Canvas never reads it |
| `AUTONOM_IDB_COMPANION_BIN` | — | new: the Canvas's idb_companion binary, after `--idb-companion` and before `PATH` |

### Mobile Canvas Android 60 fps (0.33.0)

No flag, code or field is added or removed.

| Surface | Before | Now |
| --- | --- | --- |
| `canvas serve --bit-rate` default (scrcpy, idb, screenrecord) | 8000000 | 12000000, so each frame at 60 fps gets about 90% of the bits it had at about 36 fps and 8 Mbit/s (8 Mbit/s would leave 60%); `--bit-rate` still overrides it, and the out-of-range hint says `The default is 12000000.` |
| scrcpy page presentation | only the newest decoded frame waits for a screen refresh; an earlier one is closed and counted in `framesDropped` | decoded frames are shown in order, at most two waiting, one per refresh; only a third waiting frame is dropped. `framesRendered` rises and `framesDropped` falls for the same stream; latency grows by about 6-13 ms on average |

### Mobile Canvas iOS volume, clipboard and pinch (0.34.0)

Additive: messages that were refused on the iOS idb transport now act. The
message shapes are unchanged; replies and the `state` field are additive.

| Surface | Before | Now |
| --- | --- | --- |
| iOS `/ws/control`: a second pointer of the same connection | `error` (one finger at a time) | the pair is one pinch, sent when either pointer lifts as one idb HIDPinch (center, radius, scale, duration of at most 2 s) and journaled as one `gesture` with `pointers: 2`; nothing moves before the release; a pointer from another connection or a third pointer is still refused (`one finger at a time`). A pair that starts with a mirrored finger (id `-1000 - id`, as the page's Ctrl/Alt-drag sends it first) sends no touch down or up at all, only the HIDPinch. Limitation: when two real fingers come one after the other, the first is live like any single finger, so it has already touched down and lifts where it is when the second lands: the Simulator sees a tap or short drag there before the pinch (holding every first finger back would delay every ordinary tap) |
| iOS `/ws/control` `{"t":"system","op":"volume-up"\|"volume-down"}` and the bridge's `KEYCODE_VOLUME_UP`/`KEYCODE_VOLUME_DOWN` | `error` / passed through as Android key names | the Simulator's VOLUME_UP/VOLUME_DOWN buttons, one `system` record each (the bridge presses them with `idb ui button`); the page shows Volume down and up on the idb transport |
| iOS `/ws/control` `{"t":"clipboard-get"}` | `error` (clipboard not available) | `{"t":"clipboard","text":...}` from `xcrun simctl pbpaste <udid>` (`null` for an empty clipboard), an `error` for `clipboard-get` when simctl fails; on a Canvas not running on macOS an `error` naming why, with no simctl command run |
| iOS `/ws/control` `{"t":"paste","text":...}` | `error` (no clipboard paste) | the Simulator clipboard is set with `xcrun simctl pbcopy <udid>` in input order, then the text is typed when it is plain ASCII (printable characters and newline, the only ones idb's text path types) of at most 300 bytes (`{"t":"paste","typed":true}`, journaled by the bridge as one `ui paste` with the length only) or otherwise only set (`{"t":"paste","typed":false,"message":...}` saying why it was not typed and to touch and hold, then Paste, and one `paste` record); errors for `paste` when simctl fails or control was taken; refused off macOS like `clipboard-get` |
| iOS `state` message | `orientation`, `rotation` | adds `clipboard` (true when paste and clipboard-get reach the Simulator clipboard) |
| HTTP `POST /key` | `KEYCODE_VOLUME_UP`/`KEYCODE_VOLUME_DOWN` refused (`400 Unsupported key code`) | accepted on both platforms and passed to the action bridge: the device's volume key on Android, the Simulator's volume button on iOS |

### Mobile Canvas Android stream size (0.34.0)

No `error_code` is added. The scrcpy default size changes and `0` becomes a
valid `--max-size`; `/status` and `state` fields are additive.

| Surface | Before | Now |
| --- | --- | --- |
| scrcpy stream size without `--max-size` | 1280 on the longer side | follows the device's H.264 encoder, read once per device with scrcpy-server `list_encoders=true` (at most 3 s, kept for restarts): 2048 when every H.264 encoder is software (every emulator), native size with a hardware one (phones), 1280 when the list fails or says neither |
| `--max-size` (canvas server and `canvas serve`) | 320..4096 | `0` (native size) or 320..4096; an explicit value is used as given and no encoder probe runs; the screenrecord stream reads 0 as 4096 wide and keeps 1280 by default; out of range is still `invalid_value`, now naming 0 and the encoder default; an empty value is refused instead of read as 0 |
| `/status` `scrcpy` | — | adds `max_size` (0 is native), `max_size_source` (`explicit`, `encoder`, `default`), `encoder` (`software`, `hardware` or null) and `encoder_name`; all null until the first session chose, and null while scrcpy is not the transport in use (after an `auto` fallback) |
| `/status` | — | adds `screenrecord_max_size`: the width the screenrecord stream is scaled to while screenrecord is the transport (0 reads as 4096), else null |
| Android `state` message | — | adds `max_size` and `encoder` of the transport in use: scrcpy's size and encoder, screenrecord's width with `encoder` null, or both null on screencap |
| Canvas stdout | — | one `Stream size: ...` line when the size is chosen, and again only when it changes |
| `tests/live/canvas_scrcpy_live.mjs` | — | `--max-size PX` is handed to every Canvas; the bench report's `stream` (and each run's) records `max_size`, `max_size_source`, `encoder`, `encoder_name` and the video size |

Measured on the API 36 emulator (`-gpu host -cores 8 -memory 4096`,
1080x2424; every encoder software), ranges over several runs on a quiet host.
This replaces the earlier note that native size reaches only about 52-54 fps,
which came from 4 vCPUs and a loaded host:

| `--max-size` | Video | Device fps (median) | Presented fps (median) | Host CPU busy | SSIM vs native |
| --- | --- | --- | --- | --- | --- |
| 0 (native) | 1080x2424 | 55.8-58.5 | 55.5-58 | 39-53% | 0.9993 |
| 2048 (software default) | 912x2048 | 57.9-58.0 | 57.5-58 | 33-34% | 0.981 |
| 1920 | 854x1920 | 56-59 | 56-59 | 32-34% | 0.959 |
| 1600 | 712x1600 | 58.7-59.5 | 58.5-59 | 32-33% | 0.973 |
| 1280 (probe-failure default) | 570x1280 | 57.6-58.8 | 57.5-58 | 28-30% | 0.977 |

At the new default on a host at load average 4-5 the live bench presented a
median of 57 fps (runs 52, 59, 57) with 84.5 ms median latency.

### Compact Android software-encoder preview (0.37.0)

Without an explicit `--max-size`, software H.264 encoders use 1280 px on the
longer side instead of 2048. Hardware encoders still use native resolution,
and an unreadable encoder list still falls back to 1280. Software encoders
default to a 30 fps cap; hardware or unknown encoders keep 60 fps. An explicit
`--fps` overrides either default. Bitrate, background profile, device display
size and capture resolution are unchanged. `--max-size 2048` or `--max-size 0`
remains available for larger previews. This reduces encoded pixels by about
61% at the same aspect ratio; it is not a measured CPU improvement. The
benchmark table above was taken before this change.

### Mobile Canvas web controls (0.35.0)

Additive. No CLI verb, flag, `error_code` or output field changes: the CLI
handlers for `network start`, `network stop`, `network attach` and
`network status` and the mock registry now share small helpers with the
Canvas tools process, with the same output. The Canvas page gains a Tools drawer; the Canvas server gains these
routes and fields (all behind the existing authorization, POST behind CSRF):

| Surface | Before | Now |
| --- | --- | --- |
| `POST /tools/call` `{"op","payload"}` | 404 | the drawer's operations (`context`, `permissions.list`/`set`, `location.get`/`set`/`clear`, `simulate` with the controls `push`, `biometric`, `battery`, `network`, `appearance` only, `network.status`/`start`/`attach`/`detach`/`stop`/`requests`/`request`, `mocks.list`/`add`/`update`/`enable`/`disable`/`remove`/`clear`); 200 `{"ok":true,"result":{...}}`. Unknown op: 400 `flow_command_invalid`. A device change while input is paused or another origin holds control: 403 `control_refused` (reads are never refused). A library refusal keeps its `error_code`, `error`, `hint` and `capability`: 400 for invalid input and consent codes, 404 for `mock_not_found`, `flow_not_found`, `app_not_installed`, 409 for `unsupported_on_platform`, `unsupported_capability`, `no_active_session`, `session_target_mismatch`, `emulator_only`, `proxy_not_running`, `physical_device_attach_unsupported`, 502 otherwise. 504 `timeout` after 60 s (the late reply is dropped, nothing is retried); 502 `tools_unavailable` when the tools process is gone, restarted by the next call at most once per 10 s |
| `GET /tools/logs?after=&limit=` | 404 | `{"ok","running","package","lines":[{"seq",...}],"next","dropped","error"}`; `limit` 1-500; `dropped` counts the seqs in (`after`, `next`] that are not in the buffer (evicted by its bound, or a line too long to keep; never the lines a feed restart cleared), so each lost line is counted once by a reader that passes `next` back as `after`, and that reader adds the reads up. `next` is the last returned seq when `limit` cut the page short, else the newest seq, so lost lines at the end are passed too |
| `POST /tools/logs` `{"active","package","match"}` | 404 | starts, restarts (another package or match) or stops the one `autonom logs follow --source device` child of the Canvas; `package` matches `^[A-Za-z0-9_.]{1,255}$` or is null; `match` is 1-200 printable ASCII characters or null, and keeps only the lines holding that text (case-insensitive, passed as an escaped `--grep`); the answer echoes `match`; never refused for control. On iOS it starts only when the current session is on this Simulator, else `running: false` with an `error` naming `autonom session start --platform ios --udid <udid> --log-stream` |
| `/status` | — | adds `tools`: `{"available": bool, "logs": {"running": bool, "package": str\|null}}` |
| Journal of the session on the Canvas target | — | one `canvas <op>` action per device change with its origin; mock bodies and push payloads appear only as lengths, log text never |
| Canvas server options | — | `--tools PATH` (the tools process script) and `--autonom PATH` (the CLI the log feed runs), for tests |

Limits: network capture and request lists need an Autonom session on this
target (the drawer never starts one); request details are the redacted
previews only (never full bodies); mocks are machine-wide and their hit counts
count only this target's session; iOS cannot read permissions or the location
back; the Android emulator has no location reset (Clear is iOS only, and a
direct Android `location.clear` is 409 `unsupported_on_platform`).

### Canvas workspace and several devices (0.35.0)

Mostly additive; one intentional change. Codes added (pinned by
`tests/test_error_codes_additive.py`): `canvas_not_found` (no live Canvas
matches `--port` or `--workspace`, or none runs), `canvas_ambiguous` (several
run and neither was given; extra `canvases`), `workspace_in_use` (another
Canvas holds the workspace lock; extras `pid`, `port`), and for the Actions
drawer `recording_not_active`, `capture_not_found`, `capture_too_large`,
`install_not_configured`, `install_path_not_allowed`, `install_failed`.

| Surface | Before | Now |
| --- | --- | --- |
| `autonom canvas` | usage error (a subcommand was required) | a workspace Canvas, as `canvas serve` with no target or device flag |
| `canvas serve` with no target or device flag | the session's target or the only ready device | **intentional change:** a workspace Canvas (no device, no session, open until Ctrl+C or `canvas stop`); pass `--serial`, `--udid`, `--target` or one `--device` for the single-device Canvas |
| `canvas serve --serial X` / `--platform ios --udid U` / one `--device PLATFORM:ID` | — | unchanged: the same node command line byte for byte, stdout, page, routes, headers, `/status`, state messages and process owner (the session on that target). `--install-root` and `--captures-dir` are appended only when given |
| `canvas serve --port` | 1..65535 | 0..65535; 0 picks a free port (the printed URL names it) |
| `canvas serve` new flags | — | `--device PLATFORM:ID` (repeatable, at most 8), `--split`, `--workspace NAME` (`^[A-Za-z0-9._-]{1,40}$`), `--ephemeral`, `--bootable avd:NAME[@PORT]` / `simulator:UDID` (at most 8), `--shutdown-booted`, `--install-root DIR` (repeatable), `--captures-dir DIR`. `--ephemeral`, `--bootable` and `--shutdown-booted` need a workspace (`invalid_value` otherwise); `--device` with a target flag is `usage_error`; mixed platforms need `--transport auto`. No flag starts with `--to`, so `--to` and `--tok` still mean `--token` |
| A workspace Canvas already running | — | `autonom canvas` for the same workspace prints `{"ok": true, "already_running": true, "port", "pid", "workspace", "url"}` (the URL with its `#token=`) and starts nothing |
| Workspace Canvas process | — | registered with no session owner (`session stop` never reaps it) and with `workspace` detail |
| `canvas stop [--port N \| --workspace NAME \| --all]` | — | `POST /api/stop` with the Bearer token, waits up to 10 s, then SIGTERM only when the pid still runs `android-emulator-browser.mjs`; `{"ok", "stopped": [{"port", "pid", "workspace"}]}` (`terminated`, `still_running` when they apply) |
| `canvas attach [--port \| --workspace] <target flags> [--tab ID\|NAME]` | — | `{"ok", "port", "device", "attached", "tab"}`; API refusals keep their `error_code`, `hint` and extras, plus `status` and `port` |
| `canvas detach [--port \| --workspace] (--device-id ID \| <target flags>)` | — | `{"ok", "port", "detached", "session_stopped"}` |
| `canvas list` | — | `{"ok", "canvases": [{"port", "pid", "url", "mode", "workspace", "tabs": [{"id", "name", "devices"}]}]}`, never a token; discovery files whose pid is gone are removed |
| Canvas files | — | `<state>/canvas/<port>.json` (discovery, 0600, removed at stop), `<state>/canvas/workspaces/<name>.json` (tabs, 0600) and `<name>.lock`; `<state>` is `AUTONOM_HOME`, else `$XDG_STATE_HOME/autonom`, else `~/.local/state/autonom` |
| Sessions | — | the workspace Canvas starts `session start --alongside --started-by canvas:<port>:<pid>` per attached device or reuses the live one on that target; `current.json` is never written by it; detach and stop end only the sessions it started |
| Captures | — | the Actions drawer saves to `~/Downloads/Autonom/<device>/` (`--captures-dir`, `AUTONOM_CAPTURES_DIR`); at 200 files or 2 GB per device folder the oldest indexed captures are deleted |

### Concurrent sessions and shared control (0.36.0)

Additive, with one intentional change (the Canvas's automatic human lease).
Error codes added (pinned by `tests/test_error_codes_additive.py`, emitted
only once a lease exists or a claim is given):

| Code | Emitted by |
| --- | --- |
| `control_held` | a device-changing command, flow step, Canvas input or Tools op while another live holder has the target's control lease; `control acquire` against a live holder (with `takeover_requires: "human"` for an agent's `--takeover`) |
| `control_generation_stale` | a claim whose generation is older than the lease's (the holder was taken over), or a release/renew at another generation; Canvas input queued before a lease change (HTTP 409) |
| `control_lease_expired` | the claim's own lease expired (no revival by `renew`) |
| `control_not_held` | a claim without that lease (no lease file, a free lease, another expired holder), or a release/renew of a lease the caller does not hold; a Canvas input whose automatic grant was not a valid grant or did not answer within 2 s (a dead bridge is 502) |

Every control refusal is the usual envelope (exit 2) plus `platform`,
`target_id`, `capability: "control.lease"`, `generation`, `holder`,
`expires_at`, and `claimed_holder`/`claimed_generation` when a claim was
given. Warning codes added (`warnings[].code`, never an `error_code`):
`evidence_write_failed` (an action detail could not be saved; the device
action ran once and the command still exits 0) and `session_unreadable`
(`session list --all` skipped a record).

| Surface | Before | Now |
| --- | --- | --- |
| No lease file for a target and no human Canvas input on it | — | every CLI verb, flow, Canvas route, WebSocket message, bridge and tools op behaves and answers exactly as before: no `control` key, same exit codes, same journal entries |
| `session list [--all]` | — | `{"ok", "sessions": [{"session_id", "platform", "target_id", "label", "started_at", "stopped_at", "started_by", "current", "live"}], "count"}` (`warnings` only when non-empty); read-only, no device call, target flags filter it. Since 0.38.0 every entry adds `"profile"` after `"live"`: `"default"` for a session started without `--profile` and for a record written before profiles existed |
| `session start --label TEXT` | — | 1..64 printable characters (`invalid_value` otherwise), stored as the record's `label` and echoed in the start payload; records without it read `label: null`. `--la` still means `--launch` |
| `session start` refusals, `--alongside`, `--started-by`, `current.json`, `--session-id` rules, `session_target_mismatch`, `session stop` | — | unchanged |
| `control status [--all]`, `control acquire --holder ID [--kind] [--label] [--ttl] [--takeover]`, `control release`, `control renew` | — | new verbs; JSON answers `acquired`/`renewed`/`taken_over`/`released`/`was_expired`, `lease`, `generation`, `state`, the target identity, and `env` (`AUTONOM_CONTROL_HOLDER`, `AUTONOM_CONTROL_GENERATION`) for acquire and renew. Holder id `^[A-Za-z0-9._:@-]{1,128}$`, label 1..80 printable characters, TTL 5..3600 s (agent default 60, human 30) |
| Global `--control-holder ID`, `--control-generation N`, `--operation-id ID` | — | before or after the verb, exact spellings only (no abbreviation); flags win over `AUTONOM_CONTROL_HOLDER`/`AUTONOM_CONTROL_GENERATION`; `--control-generation` without a holder is `usage_error`. No existing option changed meaning |
| Success payload of an admitted device-changing verb or flow | — | gains `control: {"generation", "holder_id", "operation_id"}` only when a lease file existed for the target or a claim was given; journal entries then carry `operation_id` |
| `ui tree` under someone else's lease | — | still exits 0 with its tree and the `sparse_accessibility_tree` warning, but skips the implicit accessibility recovery (no settings write, force-stop or relaunch) |
| Flow run status | `passed`, `failed`, `replayed` | unchanged, plus `interrupted` (exit 1 from `flow run`) only after a lease refusal: `failure.failure_class: "control_lost"`, the refused step `skipped` with `skip_reason: "control_lost"`, a `flow.step.refused` event, no `onFlowComplete`, manifest `execution_status: "broken"`, `proof_verdict: "inconclusive"`. `proof` answers `inconclusive` for an interrupted run (still `fail` when another run failed); the suite HTML marks it not passed; `retry:` never retries it |
| `report suite` | exit 1 and `failures` only for `failed` runs | also exit 1 for an `interrupted` run, listed under `failures`; the `interrupted` count and a failure entry's `status` (any status other than `failed`) are added only when such a run is present, so a suite without one answers with the same keys and values as before |
| `control renew`, `control acquire` by the live holder (in place), without `--ttl` | — | keep the lease's own TTL (a lease acquired with `--ttl 600` renews for 600 s), not the kind default |
| `flow run --dry-run` under someone else's lease | — | read-only: plans the steps (`status: "planned"`, exit 0) and is never refused; a real run under the same lease is still refused |
| `canvas serve --control-idle SECONDS` | — | 15..3600 (`invalid_value` otherwise, before node starts), passed to node only when given, so the node argv of a Canvas without it is unchanged byte for byte |
| Single-device Canvas (`canvas serve --serial X`) | — | same node argv, stdout, routes, headers and `/status` keys; additions are `lease` and `session_stopped` in `/status`, state messages, `POST /control` and `/api/devices` (the `/d/<id>/status` `device` keys are unchanged) |
| A person's first Canvas input on a device nobody holds | the input ran; agents kept working | **intentional change:** the Canvas takes the host-wide human lease first, so CLI agents and flows on that device are refused `control_held` until a release, idle release (`--control-idle`, default 120 s) or expiry (about 30 s after the last page closes). The Canvas's own answers, journal and local owner rule stay as before: HTTP input bodies are unchanged, the automatic grant journals nothing, and agent input of the same Canvas is still admitted |
| Canvas lease refusals | — | HTTP input and `/tools/call` answer 409 with `error_code` (`control_held`, `control_generation_stale`, `control_lease_expired`, `control_not_held`, `session_stopped`, `session_target_mismatch`, `session_not_found`); pause and local-owner refusals keep their old answers (409 without `error_code`; 403 `control_refused` on `/tools/call`); WebSocket `error` messages add `code` |
| Canvas `control` journal records | modes `pause`, `resume`, `takeover`, `release` | adds `lost` (the lease moved to another holder or expired) and `idle` (idle release) |
| Bridge and tools NDJSON requests | `id`, `op`, `payload`, `origin` | unchanged without the new optional `session_id` and `control`; with them, a stopped, missing or foreign session is refused before any device action; new bridge ops `control-acquire`, `control-release`, `control-renew`, `control-status`; the tools `context` answer adds `session_id` |
| Action detail names | `NNNN_<slug>.json`, numbered by count | same pattern, numbered after the highest existing index and written by hard link or `O_EXCL`, so concurrent writers never share or overwrite a name; readers unchanged |

Residual: admission is checked immediately before each device call, not
atomically with it. A Take over that lands in that window lets one already
admitted input through: milliseconds for flow steps and Canvas input, up to
one UI snapshot (about 1-3 s) for a selector `ui tap` or `ui type`, which
admit once when their target is resolved.

Residual: the lease is a coordination rule between cooperating
processes of one user, not a security boundary. An agent's `control acquire
--takeover` is refused (`takeover_requires: "human"`), but any process of the
same user can pass `--kind human --takeover`, or reuse the holder id and
generation that a refusal or `control status` shows. Lease files are mode
0600 in a 0700 directory, so other users cannot read or forge them.

Journal note: a Take over or Hand back sent as a `control` message over
`/ws/control` writes a `control` journal record; the same change through
HTTP `POST /control` writes none (only the Canvas command log). Lost and
idle endings are journaled either way.

### Ticket pre-test follow-ups (0.36.2)

Error codes added (pinned by `tests/test_error_codes_additive.py`):

| Code | Emitted by |
| --- | --- |
| `clipboard_unavailable` | Android `simulator clipboard get`: Android does not let a shell read the clipboard (Android 10+); the hint says to paste into a text field and read it with `ui find`. Since the helper clipboard (0.40.0) only when the on-device helper cannot serve the read |
| `pretest_damaged` | a guarded device action (a CLI verb, a flow step, a Canvas input of any origin but `human`, a warm-up tap) and the pre-test verbs that need the active record while its `pretest.json` is unreadable; nothing is sent. `pretest status` answers `status: damaged` instead, and `pretest stop --force` recovers the record (also `pretest_damaged` when it cannot) |
| `race_needs_count` | `pretest check end --verdict pass` of a `double-tap` check without `--observed-count N`; `pretest check amend --verdict pass` of one when neither `--observed-count` nor a count stored at `check end` exists |
| `check_not_ended` | `pretest check amend` of a check that is added or open, not ended |
| `git_missing` | `pretest start` when git is not on `PATH` |

**Emitted codes that changed:**

| Situation | Was | Now |
| --- | --- | --- |
| Android `simulator clipboard get` | `unsupported_on_platform` | `clipboard_unavailable` (iOS `clipboard get` is unchanged) |
| `pretest start` git failures | `backend_failed` | `invalid_value` when git fails (a bad ref, not a repository; `reason` is git's first error line) or `--repo` is not a directory; `git_missing` when git is not on `PATH`. A git call that times out is still `backend_failed` |
| `--env` without `NAME=` on the pre-test verbs (`pretest flows`, `pretest repro`, `pretest rerun`, `pretest warmup`) | `flow_command_invalid` | `invalid_value` (`flag: "--env"`). `flow run` and `proof` keep `flow_command_invalid` |

An agent that matched an old code for these situations should match both.

### Every Canvas is a workspace (0.37.0)

No `error_code` is added. Scripts that need the one-device page add `--single`.

| Surface | Before | Now |
| --- | --- | --- |
| `canvas serve --serial X` / `--udid U` / `--target T` / one `--device` | the single-device Canvas, owned by the session on that target | **intentional change:** a workspace Canvas (`default` unless `--workspace`) with that device in its first tab; no session owner, so `session stop` and `cleanup` for that session leave it running |
| the same, while that workspace runs | — | no second server: `{"ok", "already_running": true, "port", "pid", "workspace", "url", "devices": [{"id", "attached", "tab"} or {"id", "attached": false, "error_code", "error", "hint"}]}`, exit 0; a Canvas that answers badly is `backend_failed` there. The second start's `--bootable`, `--bootable-only`, `--shutdown-booted` and `--ephemeral` are not applied to the running Canvas |
| `canvas serve --single` | — | new: the single-device Canvas, node argv byte for byte as before; needs one target (`usage_error` otherwise) and refuses `--split`, `--workspace`, several `--device` (`usage_error`), `--ephemeral`, `--bootable`, `--bootable-only`, `--shutdown-booted` (`invalid_value`) |
| `canvas serve --split` | a workspace even with one target | accepted, no effect |
| `canvas serve --bootable-only` | — | new: the page boots only the `--bootable` entries |
| node argv of a workspace Canvas | — | adds `--discover-bootable` unless `--bootable-only` |
| `GET /api/targets` `bootable` | the `--bootable` entries, `label` = AVD name or UDID | the `--bootable` entries, then every other AVD and available iOS Simulator (`discovered: true` is not exposed); each entry adds `runtime` (`"iOS 27.0"` or `null`); a Simulator's `label` is its name |
| `POST /api/boot` | `boot_not_allowed` outside `--bootable` | allowed for every listed entry; `boot_not_allowed` for anything the machine does not list |
| `POST /api/devices` without `tab` (and `canvas attach` without `--tab`, and a page boot with no tab) | the active tab; `tab_full` when it has no empty tile | the active tab, its layout grown up to 4 tiles, else another tab with room, else a new tab; `tab_limit` (409, existing code) when 8 tabs are full; a device already placed stays in its tab (`attached: false`). The room is made only after the target checks pass, and a grown layout or new tab is taken back when the attach fails |
| two or more `--device` at start | one tab each when the first tab is full | side by side in the first tab (grown up to 4 tiles) |

### Android reads: never-idle screens and element state (0.37.0)

Error code added (pinned by `tests/test_android_read_fixes.py` and
`tests/test_error_codes_additive.py`):

| Code | Emitted by |
| --- | --- |
| `ui_not_idle` | any Android tree read (`ui tree`, `ui find`, `ui tap` and the other verbs that select a node, flow steps) whose last read printed "could not get idle state" and no XML (seen with exit 0; a failing exit, which is never read again, counts too): the screen keeps changing (an animation, a video, a timer, a spinner), so uiautomator could not read it. The hint names `autonom screenshot`, which still reads the screen, and says `ui wait --settled` does not help. The reads before it are the same as before, plus at most one more within 2 s (see below). It used to be `backend_failed` "incomplete hierarchy (the screen was probably mid-transition)". Flow treats `ui_not_idle` exactly like `backend_failed`: the `inputText` focus poll reads again after either until its timeout, no other step reads again after either, and a flow classifies both as `infrastructure` |

**Emitted code that changed:**

| Situation | Was | Now |
| --- | --- | --- |
| Android tree read on a screen that never goes idle | `backend_failed` ("UIAutomator returned an incomplete hierarchy (the screen was probably mid-transition)") | `ui_not_idle`, when the last read said "could not get idle state"; the same reads as before, plus at most one more within 2 s |

An agent that matched `backend_failed` for this situation should match both.

Only a read uiautomator serves can end in `ui_not_idle`. Since the on-device
helper (the `auto` default, below), such a screen is read through the helper
after at most 2000 ms and marked `settled: false`; `ui_not_idle` remains
under the explicit `uiautomator` choice and after an `auto` fall-back. See
[Android UI through the helper](#android-ui-through-the-helper-reads-inputs-settle-and-the-guard-0380).

| Surface | Before | Now |
| --- | --- | --- |
| Android dump read that ends without `</hierarchy>` (cut off while an activity switches in, or uiautomator's "could not get idle state") | read twice, 0.5 s apart, then `backend_failed` | the same two reads (the second one always, however slow the first was), plus at most one more read 0.5 s after the second, only when it can start within 2 s of the end of the first bad read; a dump that takes about 2 s, as on an emulator, gets the two reads it always had. Then `ui_not_idle` when the last read said "could not get idle state", else the same `backend_failed` |
| Flow steps that read the tree | a screen that never went idle came back as `backend_failed`: the `inputText` focus poll read again after it until its timeout, every other step failed on it | the same, under `ui_not_idle`: Flow treats `ui_not_idle` exactly like `backend_failed`, so Flow files behave as before. A screen that is still for one of the dump's reads passes as before, since the dump itself reads again |
| Compact nodes (Android and iOS: `ui tree`, `ui find`, saved trees, flow hierarchy evidence) | — | additive `editable` (Android: an EditText or a subclass, or a node with a `hint`; iOS: a text field, secure field, text view or search field) and `password` (Android: UI Automator's `password`; iOS: a secure text field). Where Autonom asks whether a node takes text (`ui type`'s focus check, the `inputText` focus poll, `--interactable`), an Android node with a `hint` now counts as a text field too |
| `ui tree --format outline` | a state word only when true: `clickable scrollable focused selected checked`, then `disabled`, `offscreen` | every checkable node says `checked` or `unchecked` (an off switch printed no state word); `editable` and `password` when true; in the order `clickable scrollable focused selected checked`/`unchecked` `editable password disabled offscreen` |

### Agent profile, one-line JSON and observe (0.37.0)

Pinned by `tests/test_agent_profile.py`, `tests/test_one_line_json.py`,
`tests/test_observe.py`, `tests/test_ui_do.py` and
`tests/test_error_codes_additive.py`. One error code is added:

| Code | Emitted by |
| --- | --- |
| `interrupted` | the exit-130 envelope on stderr of any command cut by an interrupt (Ctrl-C, SIGINT): `{"ok": false, "error_code": "interrupted", "error": "interrupted", "hint": ...}`, the hint saying the command may have stopped partway and to read the screen (`autonom ui tree`) before running it again. It used to be `{"ok": false, "error": "interrupted"}` with neither `error_code` nor `hint`; `error` and exit 130 are unchanged, and the journal entry of the command now carries the code. The same word is `observe_error.code` of an action whose observing was interrupted (exit 130 too, with its `ok: true` reply on stdout instead of the envelope) |

One warning code is added (a `warnings[].code`, never an `error_code`):
`ui_do_not_compilable` — `flow create --from-session`, `teach compile` and
`pretest flow-draft` over a journal holding a `ui do`: its steps came on
stdin and are not in the journal, so they are not compiled; the warning
carries `seq` and the run's `run_id` and counts in `quality.skipped`. Before
this, such an entry was left out without a word.

| Surface | Before | Now |
| --- | --- | --- |
| Every JSON reply on stdout | indented over many lines (`indent=2`) | one line, `{"ok":true,...}`: the same keys, values and key order. A consumer that parses the reply (whole stdout, or one reply per line) is unaffected; one that matched the indented text must parse it instead. People can pipe it to `python3 -m json.tool` |
| `session start` | — | additive `--profile default\|agent` (spelled in full only, so `--p` still means `--platform`); the session record and the `session start`/`session show` replies carry `profile` (`default` when not given). A record written by an older version has no `profile` and is a default session |
| `session list` | entry keys `session_id platform target_id label started_at stopped_at started_by current live` | the same keys in the same order, then `profile` on every entry (pinned by `tests/test_session_list.py` too): `default` for a session started without `--profile` or with `--profile default` and for a record an older version wrote without the key, `agent` for an agent-profile session. A consumer that pinned the exact keys of a default entry sees this one more |
| idb companion tracking (`session stop`, `cleanup`, the companion an idb call starts) | a process was taken for a simulator's `idb_companion` when its command line contained `idb_companion` and the UDID anywhere | only when its program is `idb_companion` (argv[0]'s base name, or argv[1]'s when argv[0] is an interpreter, as a shebang script runs) and `--udid` is followed by exactly that UDID as a whole argument (pinned by `tests/test_companion_matcher.py`). A process that merely names both (`python3 -c ... idb_companion --udid <UDID>`) is never registered, never listed in `companion_left_running` and never signalled (a registry row whose pid now runs one answers `pid_reused`), and no longer counts as a companion already running, so the companion an idb call starts beside it is registered and stopped with the session. `ps` joins arguments with spaces, so a companion whose program path holds whitespace is not recognised |
| `ui tree` without `--format` | `nodes` | `nodes` as before, except in an agent-profile session on the same target (or, for `--dump`, the invocation's session): `format: outline` and `outline` instead of `nodes`, exactly as `--format outline` prints. `--format json` prints `nodes` in every session |
| `ui tap`, `ui type`, `ui swipe`, `ui key` | — | additive `--observe`, `--no-observe`, `--observe-timeout-ms MS` (default 3000; below 0 is `invalid_value` before any input), spelled in full only. Observe is on with `--observe`, or in an agent-profile session on the same target without `--no-observe`; otherwise the reply and the device calls are what they were |
| Reply of an observed action | — | additive `screen` (`outline`, `count`, `truncated`, `saved` when the tree was written), `changes` (`added`, `removed`, `changed`, `lines`: at most 20 outline lines marked `+ `, `~ ` or `- `; null when there is no baseline), `changes_baseline` (`pre_read`, `saved_tree` or `none`), `changes_baseline_reason` (only with `none`: why there is no baseline, e.g. `saved tree read with --interactable`, `saved tree does not record how it was read (...)`, `no saved tree in this session`) and `foreground` (`app`, and `screen` when known). The baseline is the command's own full read before the input (`pre_read`: a selector tap's read, `ui type`'s focus read, or on the iOS idb route the `describe-all` the coordinate guard looked the screen size up with), taken from what the process already holds, never an extra read; else the session's latest saved tree of the target, only when its `read_shape` says it was read the way observe reads (filter `default`, `max_depth` null, `max_nodes` 200, `truncated` false); else none. A tree read with `--all`, `--interactable`, `--max-depth` or another `--max-nodes`, a cut one, and one without `read_shape` (an older version, the pre-test a11y check) is never compared. On an observe failure the reply keeps `ok: true` and exit 0 and carries `observe_error` (`code`, `message`, `hint` when there is one) instead of those keys. An interrupt (Ctrl-C, SIGINT) while observing ends observing at once. The input was already sent, so stdout still carries the reply with `ok: true` and `observe_error` `code: interrupted` (the message says the input was sent and which part of observe was cut; the hint says to run `autonom ui tree` and not to send the input again), beside what observe had already obtained: `screen` once the settle and its read ended (a read of a settle that was cut is not reported), `changes` and `changes_baseline` once compared, `screen.saved` once saved, and, when only the Android foreground lookup (`dumpsys`) was cut, `foreground` with `app` alone. The journal records the action ok; the command then exits 130, the status of any interrupt, so `cmd && next` and `set -e` scripts stop as before (before this, an interrupt at that point printed only the exit-130 `interrupted` envelope on stderr, journaled as failed). A second interrupt while that reply is printed or journaled, or one that lands after observe returned and before the reply is printed, still ends with that envelope. After `ui type --sensitive` the typed value never appears in these keys or in the saved tree: the `text` and `desc` of every editable or focused node, and of any node that may show the value or a part of it (the whole value however spaced, grouped or capitalised; a run of 4 or more of its letters and digits, the whole value when shorter; any one-character text), read `<N chars>` (N, the typed length). Warnings: `screen_not_settled` (the screen did not settle within `--observe-timeout-ms`; the screen is still reported) and `evidence_write_failed` (the tree could not be saved) |
| Session tree history | trees from `ui tree` and the pre-test a11y check | also one tree per observed action, the same shape as `ui tree`'s plus `purpose: observe` and `after` (the verb); `latest.json` follows it. Every tree `ui tree` or observe saves adds `read_shape`: `source` (`ui_tree` or `observe`), `filter` (`default`, `all`, `interactable` or `all+interactable`), `max_depth` (null without a limit), `max_nodes` and `truncated`. The `ui tree` reply does not carry it |
| Device calls of an observed action | — | after the input only reads: the settle's reads (idb `ui quiet` then one tree read on the iOS idb route; tree reads until two match elsewhere) and, on Android, one `dumpsys activity activities`. No read is added before the input and no input is ever sent again |
| `replay --run` (or `--bundle`) of a `ui do` run | — | `replay_manifest_invalid` (an existing code) naming the run: its steps came on stdin (`flow_path: "<stdin>"`), so there is no flow file to replay; the hint says to send the steps to `ui do` again or save them as a flow file and use `flow run`. No file of the steps is written for replay, so a sensitive value a step types never sits on disk |
| iOS idb input that fails with nothing on stderr | `error` was `idb <argv> failed (<exit>)`, the whole argv with the typed text, and that text was read for connection words (a typed `errno 61` sent `ui text` again after a prune) | `error` names the command words only (`idb ui text failed (1)`) and only idb's own stderr is classified: such a failure is `backend_failed`, never retried, and the input is sent once |

### Agent fast loop: waits, text replies, the fast-path line and `--shot` (0.39.0)

Pinned by `tests/test_wait.py` and `tests/test_brief.py`. No error code is
added. Three warning codes are added (a `warnings[].code`, never an
`error_code`): `wait_not_met` (`ui wait` by selector and `network requests
wait` that ended unmet), `until_not_met` (an action whose `--until` ended
unmet, or whose wait failed; the hint says the input was sent and must not be
sent again) and `shot_failed` (an action whose `--shot` took no screenshot).

| Surface | Before | Now |
| --- | --- | --- |
| `ui wait` | `--settled` only; without it `usage_error` | one condition: `--settled`, or the selector flags of `ui find` (`--text`, `--desc`, `--resource-id`, `--class-name`, `--package`, `--role`, `--clickable`, `--enabled`, `--mode`, `--case-sensitive`, `--index`) with optional `--gone`, all spelled in full only. By selector the reply is `ok`, `wait` (`visible` or `gone`), `selector`, `mode`/`case_sensitive`/`index` when not the defaults, `met`, `count` (on-screen matches in the last read; null when that read failed), `reads`, `elapsed_ms`, `timeout_ms`, `error` (`code`, `message`) when the last read failed, and the target identity; unmet is `ok: false`, `met: false`, the warning `wait_not_met` and exit 1. Only on-screen nodes count. `--settled` together with a selector, `--gone` without a selector, and no condition are `usage_error`. The `--settled` reply is unchanged |
| `ui wait --timeout N` | `--timeout` (and every other abbreviation of `--timeout-ms`) was read as `--timeout-ms`: `--timeout 40` waited 40 ms | `--timeout-ms` is spelled in full only; an abbreviation is `usage_error`, and the message names `--timeout-ms` and its unit. `--quiet` and the other abbreviations resolve as before |
| `network requests wait` | — | a new read-only verb: `--host`, `--method`, `--status`, `--path`, `--mocked` (the filters of `network requests list`), `--since-id ID`, `--timeout-ms N` (10000), `--json`. Only requests recorded after the call began count, or after `--since-id` (an unknown id counts every recorded request and adds the warning `since_id_not_found`). Reply: `ok`, `wait: request`, the filters given (`path`, `host`, `method`, `status`, `mocked`), `met`, `request` (`id`, `method`, `host`, `path`, `status`, `mocked`, `duration_ms`; `completed: false` for a request that never completed), `elapsed_ms`, `timeout_ms`; unmet is `ok: false`, `met: false`, `wait_not_met` and exit 1. Without a running proxy it is `proxy_not_running` |
| `ui tap`, `ui swipe`, `ui pinch`, `ui type`, `ui fill`, `ui key` | — | additive `--until CONDITION` (repeatable), `--until-timeout-ms MS` (10000; below 0 is `invalid_value`), `--shot LABEL`, `--json`, `--screen`, spelled in full only. A condition is `text=V`, `desc=V`, `id=V`, the same after `gone:`, or `request=GLOB`; anything else is `invalid_value` (`flag: --until`), and a request condition without a session (`no_active_session`) or a running proxy (`proxy_not_running`) is refused, all before any input. The reply adds `until`: `met`, `elapsed_ms`, `timeout_ms`, `reads`, `conditions` (each as given, with `met`, `count` for a node, `request` for a request), or `met: false` and `error` when the wait itself failed. Unmet: `ok` stays `true`, the warning `until_not_met` is added and the command exits 1 (the journal records it as not ok). With `--until` the input is not sent as one observed round trip (the Android helper does not settle for it, the iOS daemon does not `act`): observe settles and reads after the wait, so `screen` is the one the wait ended on and `input_confirmed` is not reported. `--shot` adds `shot` (`path`, `label`, `width`, `height`, and `format`, `screen`, `scale`, `coordinates` for an agent screenshot) and files the image like `autonom screenshot --label`; a failed capture is the warning `shot_failed` beside `ok: true`. Without these flags the reply and the device calls are what they were |
| Replies of `ui tap\|swipe\|pinch\|type\|fill\|key`, `ui do`, `ui wait`, `network requests wait` in an agent-profile session | the JSON line | a few lines of text (`autonom_lib/brief.py`): the status line, `until met in N ms: ...`, `screen: <app> <screen>, N nodes`, `changes: +A -R ~C` with the changed outline lines (the whole outline when there is no baseline), `shot: <path>`, then one `! <code>: <error> <hint>` line per warning and `! observe failed (...)` for `observe_error`. `--json` prints the JSON line exactly as before; `--screen` adds the whole outline to the text. The text is not a parsing contract: a wrapper that parsed these replies in an agent-profile session must pass `--json`. Errors are still the JSON envelope on stderr, the journal still records the whole reply, and the exit codes are unchanged. Every other verb, and every session that is not agent-profile, prints JSON as before |
| A reply that carries `fallback_reason` | `fallback_reason` and `fallback_hint` were the last keys | they follow `ok` (same keys and values); a text reply starts with `! not on the fast path: <fallback_reason>. <fallback_hint>` |
| Error envelope of an Android command that failed after auto fell back from the helper | `ok`, `error_code`, `error`, `hint` | additive `fallback_reason` and `fallback_hint` right after `ok` (not under the explicit `uiautomator` choice, whose envelope is unchanged). `error_code`, `error` and `hint` are what they were |
| `ui do` | — | additive `--json` and `--screen` (see the row above) |
| `autonom screenshot` | — | unchanged; `--shot` uses the same code path |

### MCP server for the agent loop (0.39.0)

Pinned by `tests/test_mcp_server.py`. No error or warning code is added.

| Surface | Before | Now |
| --- | --- | --- |
| `autonom mcp serve` | — | a new verb: a persistent MCP server over stdio whose tool calls are Autonom commands run in the server process. Tools, argument names and reply wording are described in `docs/CAPABILITIES.md`; the replies are text for an agent, not a parsing contract (the `autonom` tool prints a verb's own JSON line). It is never journaled itself; every command a tool runs is journaled as if typed |
| Verbs run through the server | — | `canvas`, `canvas serve`, `report serve` and `mcp serve` are `usage_error` (they serve until stopped); `logs follow`, `network requests follow` and `journal --follow` are `usage_error` without `--max-seconds`. Outside the server these verbs are unchanged |
| Plugin manifests | skills only | `plugins/autonom/.mcp.json` declares the server (`command: autonom`, `args: ["mcp", "serve"]`) and `.codex-plugin/plugin.json` points at it (`mcpServers`). A host that loads plugin MCP servers starts it per session; when `autonom` is not on that host's `PATH` the server fails to start and the skills work as before |

### iOS device daemon (0.37.0)

Additive: on by default, and `AUTONOM_IOS_DAEMON=off` (also `0`, `false`,
`no`) restores the `idb` process for every call. Pinned by
`tests/test_ios_daemon_client.py`, `tests/ios-device-daemon.test.mjs`,
`tests/canvas-multi-device.test.mjs` and `tests/test_error_codes_additive.py`.
Codes added (in `scripts/autonom_lib/errors.py`):

| Code | Emitted by |
| --- | --- |
| `input_unconfirmed` | a warning (`warnings[].code`): an observed tap or swipe served by the daemon whose `touches_completed` did not come within 500 ms (1.5 s for the first touch on a new companion's quiet stream and for the first touch after an app was launched or brought to the front). The reply stays `ok: true` with `input_confirmed: false` and the screen read after it; the input was sent once and is never sent again. Also an `error_code` (stage `after_connection`, `unconfirmed_events`, the daemon's hint) for a tap, swipe, button or key, observed or not, whose events `idb_companion` never confirmed: lost with the companion, or cancelled at the daemon's wait limit. It is never sent again, through the daemon or `idb` |
| `ios_input_blocked` | a warning in place of `input_unconfirmed` when the daemon finds the cause: the Simulator's `com.apple.coredevice.dtuhidd.active` flag is 1 and no Device Hub process runs. The hint says to reboot the Simulator; Autonom never boots, reboots or erases one |
| `ios_display_not_lit` | `ui tree` and every other daemon read that hits a display that is not lit yet (a foldable or a display change), after at most one retry |
| `companion_too_old` | `transport_reason` when the installed `idb_companion` is older than 1.6.4 (no `accessibility_quiescence`); the daemon then serves nothing and the call goes through the `idb` process |
| `daemon_unreachable` | `transport_reason` when no daemon answered before the request was written, a read got no reply, or the daemon refused an input unsent because it could not start before its wait limit; the call goes through the `idb` process once (a read only with what is left of its budget, an input only when it was never written). A long-lived process (`mcp serve`) asks the daemon again: at its next command when the daemon refused within a second, after 60 s when the refusal took longer, or the daemon took the request and stayed silent, or the connection was lost during a read |

| Surface | Before | Now |
| --- | --- | --- |
| iOS idb route: `ui tree`, `ui find`, selector lookups, `ui wait --settled`, `ui tap`, `ui swipe`, `ui key` (buttons and keys) | one `idb` process per call | served by one Node daemon per Simulator (`ios-device-daemon.mjs`, Node 22+, started on first use), which keeps the companion connection open. The `idb` stdout and exit status the parsers read are the same, so `nodes`, `outline` and every other key are unchanged. `ui type`, crash, file pull, `screenshot`, a remote companion (`--idb-host`, `AUTONOM_IDB_COMPANION`) and the XCUITest route stay on the `idb` process |
| Reply of an iOS verb on the idb route | — | additive `transport` (`daemon` or `subprocess`); `transport_reason` when the daemon was wanted and not used (`daemon_disabled`, `node_missing`, `daemon_start_failed`, `companion_too_old`, `daemon_unreachable`); `ax_backend` (`ax` or `axbridge`) after a daemon read. `backend` keeps naming the input route (`idb` or `axe`) |
| Tree read on the daemon route | idb's default backend | `ax` by default; `axbridge` with the interactable filter when the frontmost app is Safari or its `ax` tree holds a web view, when the `ax` read covers less than half of the screen below the status bar, or when `ax` fails with "No translation object". Web page text (Safari) now appears in the tree. An `ax` read that covers too little, or whose app has no frame yet, is first made again for up to 1 s (0.4 s once it holds more than the app; a repeat that hangs is given up after 2 s). What is left after that wait is remembered for the app and not waited for again until an `ax` read covers enough. Safari, and a screen whose `ax` read names a web view, are not waited for; a web page inside an app that `ax` does not name is |
| Observed `ui tap`, `ui swipe`, `ui key` on the daemon route | input, `idb ui quiet`, then one `describe-all` | one daemon request: the input, up to 500 ms for `touches_completed` (1.5 s for the first touch on a new companion's quiet stream and for the first touch after an app was launched or brought to the front), a 300 ms grace period, a wait for quiet within `--observe-timeout-ms`, one read. The reply adds `input_confirmed` (true or false) and `method: quiet-stream`; the other observe keys are as before. `ui type` keeps its text on the `idb` process |
| `ui wait --settled` on the daemon route | `method: idb-quiet` | `method: quiet-stream`, answered from the daemon's open quiet stream; the other keys and the exit status are as before |
| An input whose daemon reply was lost after it was written | — | `idb_companion_unavailable` with stage `after_connection` and the existing hint that it may have been delivered; it is never sent again through `idb` (the existing after-connection classification) |
| An input the daemon sent whose events `idb_companion` never confirmed | — | `input_unconfirmed` (`error_code`, stage `after_connection`, `unconfirmed_events`, a hint to read the screen first), never `ok: true`; it is never sent again, through the daemon or `idb`. An observed input fails the same way, without the observe keys |
| Daemon input beside other clients | — | `idb_companion` 1.6.4 serves one `hid` call at a time, so the daemon holds none open: it primes with one key-up at start, and each call ends 250 ms after its last event (10 s while a press is held), so `idb ui text`, idb's buttons and Canvas input are not blocked by it. An input's reply waits for the companion's status, behind another client's call if need be, up to one limit from its arrival: 15 s plus the input's duration (`AUTONOM_IOSD_HID_WAIT_MS` overrides it), inside the CLI's 20 s plain-input budget (an observed input replies within the observe timeout plus 20 s; the CLI waits it plus 25 s). At the limit the call is cancelled, so nothing is performed later; an input that could not start by then is refused unsent and goes through the `idb` process once. The daemon's `status` reply adds `hid_calls`, `hid_idle_closes`, `hid_lost` and `hid_open` |
| `session stop` | named every idb companion it did not start in `companion_left_running` | a companion a live daemon started is left to the daemon and not named; any other companion is reported as before |
| Machine state | — | `$AUTONOM_HOME/iosd/` (else `~/.autonom/iosd/`): `<UDID>.json` (schema `autonom-iosd/v1`: daemon pid, socket, companion pid, socket and `owned`, Xcode, CoreSimulator and companion versions, start time, idle limit), `<UDID>.log` (ops and timings only) and two lock files; the socket is `$TMPDIR/autonom-iosd-<12 hex>/d.sock` in a 0700 directory, at most 103 bytes. The process registry gains rows of kind `iosd`. Older versions ignore the directory |
| Companion lifetime | each `idb` call could start a companion; the Canvas ran its own | one companion per Simulator: the live one idb started for it, found in the process table (`idb_companion --udid <UDID> --grpc-domain-sock <dir>/<UDID>_companion.sock`; used, never stopped by the daemon; the daemon reads none of idb's files, and a companion that serves only TCP is not used), else one the daemon starts with `idb connect` and restarts after a crash (0.5 s growing to 5 s). The daemon stops after 5 minutes with no request and no Canvas attached, and then ends only a companion it started (`idb disconnect`, SIGTERM, SIGKILL after 3 s) |
| Canvas idb transport | its own companion on a private socket | the daemon's companion (`attach`, then its own gRPC session for video; `detach` when the device leaves); a private companion only with `AUTONOM_IOS_DAEMON=off` or a daemon that cannot serve. `/status` `idb` adds `companion_source` (`daemon` or `private`), `daemon_attached`, `daemon_fallback`, `companion_attaches` and `hid_lost` (input events the companion never confirmed, each also reported as an error). The Canvas, too, ends each `hid` call 250 ms after its last event (10 s while a press is held) |

### Mock matching and response rewrite (0.38.0)

Additive: a rule without the new fields is stored, matched, listed and
exported exactly as before, and a missing `mode` means `respond`. Pinned by
`tests/test_mock_match.py`, `tests/test_mock_rewrite.py`,
`tests/test_mock_cli.py`, `tests/test_canvas_tools.py`,
`tests/canvas-mock-form.test.mjs` and `tests/canvas-tools-page.test.mjs`. No
error code is added: a malformed condition or edit, or a combination that
makes no sense, is `invalid_value` naming the flag, and nothing is stored.

| Surface | Before | Now |
| --- | --- | --- |
| `network mock add\|update` | URL, method, host, status, headers, body, note, `--delay`, `--hang` | additive `--query NAME[=GLOB]`, `--request-header 'NAME[: GLOB]'`, `--body-contains TEXT`, `--body-json PATH=VALUE`, `--rewrite` / `--no-rewrite`, `--remove-header NAME`, `--json-set PATH=VALUE`, `--json-remove PATH`, `--replace OLD NEW` (each repeatable, at most 20 per flag, 2048 characters per value); `update` adds `--clear-conditions` and `--clear-edits`. The new flags match only when spelled in full; `--j`, `--b`, `--he…` keep meaning `--json`, `--body-file`, `--header`. On `update` a repeated flag that is given replaces that whole list. `--hang` with `--rewrite`, an edit flag without `--rewrite`, and a whole body with body edits are `invalid_value` |
| `network mock add --rewrite` without `--status` | — (a rule without `--status` answered 200) | the stored `response.status` is `null` and the real status is kept; a respond rule without `--status` is still 200 |
| Registry rule (`registry.json`) | `id`, `enabled`, `match` (`url_glob`, `method`, `host`, `ignore_query`), `response`, `note`, timing | additive `mode: "rewrite"` (absent for a respond rule), `match.query` and `match.headers` (`[{name, value}]`, `value` null for "present"), `match.body` (`contains`: texts; `json`: `[{path, value}]`), `rewrite` (`remove_headers`, `json_set`, `json_remove`, `replace: [{find, with}]`), each written only when not empty. A hand-edited rule with malformed conditions never matches; a malformed rewrite rule changes nothing and records `invalid_rule`; an unknown `mode` never matches |
| `network mock add\|update\|list\|show\|enable\|disable` output | the stored rule | the rule with secret values masked as `<redacted>` (request-header conditions on sensitive headers, secret-looking query names, `--body-json` / `--json-set` values under a credential field name, sensitive response headers), plus `mode` and `conditions`, and when not empty `condition_summary`, `edits` and `edit_summary`. The stored rule keeps the real values; `<redacted>` sent back unchanged in an update keeps the stored value |
| Flow record (`flows.jsonl`, `network requests list\|show`) | `mocked`, `mock_id` | additive `mock_kind` (`respond`, `rewrite`, or `null`); a flow a rewrite rule edited adds `upstream_status` and `rewrite: {applied, error}` (edit names and an error reason, never values). `status` and the body preview are the edited response. A rewrite flow whose server failed is incomplete (`upstream_error`) with its `mock_id` and `mock_kind`, without `rewrite` |
| HAR export | `_autonom`: `id`, `mocked`, `mock_id` | additive `_autonom.mock_kind` for records that carry `mock_kind`; older records export exactly as before |
| Canvas `mocks.add` / `mocks.update` | URL glob, method, host, ignore query, status, headers, body, note | additive `mode`, `query`, `request_headers`, `body_contains`, `body_json`, `remove_headers`, `json_set`, `json_remove`, `replace` (JSON lists; absent or null keeps the stored list, `[]` clears it; at most 32 KiB together), `delay_s`, `hang`; `mocks.update` adds `clear_status` and `clear_body`. `mocks.add` without `status` in `rewrite` mode keeps the real status. `mocks.list` and the add and update answers mask secret values as the CLI does |
| Session journal of `network mock add\|update` | values of `--json`, `--header` masked | the condition and edit flags stay, their values masked, followed by a count word per kind (`query=2`, `request_header=1`, `body_contains=1`, `body_json=1`, `remove_header=1`, `json_set=1`, `json_remove=1`, `replace=1`). The journaled `mock list` result keeps `id`, `enabled`, `mode`, `conditions`, `edits`, `hits`, `delay_s`, `hang`, the match without query values, and `status`; never condition or edit values, headers, bodies or notes. Canvas `mocks.add` / `mocks.update` journal words are counts too (`remove_headers=1`) |
| Pre-test `mock_state` and `mocks_active` | `id`, URL glob, `method`, `host`, `status`, `enabled` | additive `mode` (rewrite rules only) and `conditions` (a count, when there are any) |
| Older releases reading this registry | — | they ignore `mode`, conditions and edits: a rule with conditions matches more requests there, and a rewrite rule acts as a respond rule (it fakes the answer instead of editing the real one). Disable such rules before going back to an older release |

### iOS Canvas on the daemon (0.38.0)

Additive, except the default iOS Canvas frame rate: a Canvas without a Display
choice now streams "On change" (`stream_settings.fps: 0`) instead of 60 fps; a
fixed rate chosen in the Display menu is honored as before. Pinned by
`tests/canvas-ios-unify.test.mjs`, `tests/ios-device-daemon.test.mjs`,
`tests/test_ios_daemon_client.py` and `tests/test_canvas_actions.py`.

- `/status` `idb` adds `booted`, `target_state`, `frames_per_second`,
  `watchers`, `video_stopped`, `video_stops` and `daemon_subscribed`;
  `stream_settings.scale_factor` now follows the largest visible tile (the
  workspace device summary's `scale_factor` is still the profile's limit).
- The video socket (`/ws/video`) accepts a page message `{t:"watch",
  visible, width, height, dpr}`; a page that never sends it counts as a
  visible tile at full size (as before).
- The iOS device daemon adds the ops `subscribe` (lines `{event: "state" |
  "orientation", ...}`) and `screenshot {format, scale}`; a daemon that
  refuses `subscribe` keeps working, with the Canvas reading its own
  companion while a tile shows the device.
- The Canvas tools `capture.screenshot` reply adds `source` (`companion` or
  `simctl`, iOS only) and `fallback_reason` when `simctl` took the picture.

### Android helper: lifecycle and `ui helper` (0.38.0)

Autonom's own on-device helper (`native/android/helper`, protocol 1) is
started, checked and stopped by the host client
`scripts/autonom_lib/android_helper.py`. Pinned by
`tests/test_android_helper_client.py`, `tests/test_doctor.py`,
`tests/test_verb_classification.py`, `tests/test_control_cli.py` and
`tests/test_error_codes_additive.py`. One error code is added:

| Code | Emitted by |
| --- | --- |
| `android_helper_unavailable` | the helper client when the helper cannot serve a call, before anything was sent to it: no `javac`, `d8` or `android.jar` (no adb call at all then), a helper build that failed, a device where it cannot run (API below 26: remembered for that boot; `uiautomation_failed` or no hello within 5 s of its start: tried again after 60 s, then every 10 minutes, and after a reboot; `uiautomation_busy`: remembered for 60 s), an adb failure while starting it, a read that was not answered twice, or another Autonom process using the device's helper past the use-lock wait (`helper_busy: true`, `helper_owner_pid` when known; nothing was sent or stopped), or a start that found a helper this state directory did not start holding the device's socket while in a call (its hello stayed queued for the whole 5 s start budget; `helper_busy: true`, `helper_foreign_pids`; that helper is left running), or a start that found a helper of another build on the socket again after replacing one (it does not replace twice; nothing remembered). The envelope carries `reason` (what a fallback reports as `fallback_reason`) and a hint naming what to install, set or stop. Where auto mode falls back instead, nothing is emitted; auto does not fall back on `helper_busy` (it is `backend_failed` with the same keys) |

| Surface | Before | Now |
| --- | --- | --- |
| `ui helper status\|stop` | — | new Android verbs (iOS: `unsupported_on_platform`). `status` is read-only and starts nothing: `{"ok", "running", "build", "pid", "port", "idle_ms", "idle_limit_ms", ...identity}`, plus `protocol`, `sdk_int`, `started_at` while it runs, `answering: false` and `error` for a recorded helper that does not answer, `other_pids` for `autonom-helper` processes this state directory did not start, `unavailable` (`code`, `reason`, `at`) for a remembered failure; its hello restarts the helper's idle clock. `stop` (mutating under the control lease) answers `stopped`, `was_running`, `pid`, `port`, `build`, `quit`, `killed`, `forward_removed` (`kill_verification` when a recorded pid was not the helper); when adb cannot tell whether the recorded pid is still the helper (a timed-out `cat /proc/<pid>/cmdline`, or adb's own failure such as `error: device offline`; the device's "No such file or directory" or "No such process", in any wording, means gone), it kills nothing, removes no forward, keeps the pid in the device record and fails with `backend_failed`, and a helper restart, the end of a stuck helper and the replacement of a dead helper or one of another build do the same, so the call falls back or fails (`android_helper_unavailable` under `--ui-backend helper`) and no second helper is started; with no record it answers `stopped: false` without a device call. Both hold the device's use lock for their hello: `stop` waits up to 20 s and, past that, fails with `android_helper_unavailable` (`helper_busy`) and stops nothing; holding it, a helper that does not answer hello is stuck and is killed (its verified pid) without a quit (`stuck: true`); while `adb forward --list` shows another host port forwarded to the helper (another Autonom state directory), `stop` first waits up to 20 s for that hello, so a call of that directory that ends in time is not cut. `status` waits up to 2 s; while another Autonom process holds the lock it sends nothing and adds `in_use` (`{"pid"}`, null when unknown), with `running`, `build` and `pid` as the record has them; when the lock file cannot be made it sends nothing either (`answering: null`, `error`) |
| `session stop` (Android) | — | a teardown action `android_helper` after `network_stop`: the helper recorded for the session's serial is stopped as `ui helper stop` does (same detail). With no record its detail is `{"was_running": false}` and nothing reaches the device; on a target that is gone only the record is dropped (`skipped: stale_target`). No warning is added either way |
| What the client sends | — | `adb push` of `/data/local/tmp/autonom-helper-<build>.dex` (other `autonom-helper-*.dex` files there removed by exact name), a detached `app_process` start named `autonom-helper` with `--idle-ms 120000`, `adb forward tcp:0 localabstract:autonom-helper` (a recorded port is used, and reused, only while `forward --list` shows `<serial> tcp:<port> localabstract:autonom-helper` for this target's serial, read once per CLI process per device (a long-lived process, such as the Mobile Canvas bridge, reads it again when its reading is 30 s old): hello names no device, so after an adb server restart a host port listed for another serial, or not at all, is never sent to, quit through or removed; a fresh forward for the serial is made instead, `ui helper status` answers `answering: false` with an `error` for it, and `ui helper stop` ends the recorded pid without a quit), and on stop `forward --remove tcp:<recorded port>` only when listed for the serial, never `--remove-all`; `kill` only of a pid whose `/proc/<pid>/cmdline` starts with `autonom-helper`. An input written to the helper and not answered is `ui_action_uncertain` (`request_id`, `op`, `backend: "helper"`) and is never sent again. A read that is not answered is sent once more after a restart that kills only the helper that failed it, and only while the device record still names its pid (a helper another caller started meanwhile is left running and serves the retry). A start that fails after its launch (no hello, an adb failure or timeout, no forward port, a record that cannot be written) ends what its launch added and removes its forward: only `autonom-helper` pids that `pidof` did not show before the launch, each verified; a helper that was already running is never killed by that cleanup, and a launched pid adb cannot check is not killed but kept in the device record with its forward, checked again by the next call before it starts anything. When such a helper holds the socket (the new one exits with `socket_in_use`), its hello decides: one that answers with the expected build serves the call; one that answers at once with another build or protocol is idle and is replaced as a recorded one is: `quit` on its own connection, a `kill` of its pid only if it is still there 1 s later and `/proc/<pid>/cmdline` still names `autonom-helper`, then the expected build is started again (once per start: a second helper of another build on the socket makes the call unavailable, nothing remembered); one whose hello stays queued behind its call until the 5 s start budget ends is busy: the call fails with `helper_busy` (`helper_foreign_pids`, `backend_failed` in auto, `android_helper_unavailable` under `--ui-backend helper`), nothing is remembered, nothing is killed and that helper is left running (it stops by itself 2 minutes after its last call) |
| Use lock | — | a process talks to a device's helper only while it holds an exclusive `flock` on `<state>/android-helper/devices/<serial>.use.lock` (the connect, the hello, the request and its reply, the read retry; a stop; a status hello; on a device with a helper record, the stop before a `uiautomator dump` and the dump together), plus a lock per serial for the threads of one process; the record lock is taken only inside it. The holder writes `{"pid", "since"}` to `<serial>.use.owner`, and the system lets the lock go when its process dies. A caller waits up to 20 s for it (`status` 2 s); past that another Autonom process is using the helper: nothing is sent, stopped or dumped, and the call fails with `backend_failed` (auto: `backend`, `helper_busy: true`, `reason` starting `helper_busy:`, `helper_owner_pid` when known) or `android_helper_unavailable` (`--ui-backend helper`, `ui helper stop`) with the same keys. Holding the lock, a helper whose hello is not answered within 2 s is stuck: its verified pid is killed, its recorded forward removed, and it is started once. The lock is per state directory, the helper's socket the device's: while `adb forward --list` shows another host port forwarded to this device's `localabstract:autonom-helper` (another Autonom state directory, under its own lock), an unanswered hello may be that directory's call, so hello is sent again and waited for up to 20 s; still unanswered, the call fails as above with `helper_shared_forward` (`tcp:<port>`) and nothing is sent or stopped (`ui helper stop` ends the helper after that wait). That check is one `forward --list`, made only after a hello went unanswered |
| `doctor` `capabilities` | `android`, `ios_session`, `ios_ui`, `network`, `ios_tree`, `ios_hid` | the same plus `android_helper`: `ready` (adb, the tools, no failed build), `needs`, `backend`, and, unless `AUTONOM_ANDROID_UI_BACKEND=uiautomator` (then `reason` says so and no tool is asked), `tools`, `javac`, `d8`, `android_jar`, `build`, `cached`, `failed`, `reason`, `hint`. It is not in `tools`, so `--strict` is unchanged. A consumer that pinned the exact capability keys sees one more |
| Environment | — | `AUTONOM_ANDROID_UI_BACKEND` (`auto`, `helper`, `uiautomator`; anything else is `invalid_value`, and a `doctor` warning `invalid_android_ui_backend`). The test harness sets `uiautomator`. `AUTONOM_REQUIRE_ANDROID_BUILD=1` (tests only) runs the one test that builds the real helper with the machine's JDK and SDK, and makes a missing toolchain fail it instead of skipping it. The build reads `JAVA_HOME`, `PATH`, `ANDROID_HOME` and `ANDROID_SDK_ROOT` (see `docs/INSTALL.md`) |
| Machine state | — | `<state>/android-helper/devices/<serial>.json` (`serial`, `port`, `pid`, `build`, `started_at`, `last_request_at`, `unavailable`), a `.lock` beside it, and the use lock `<serial>.use.lock` with its owner file `<serial>.use.owner` (the `devices` directory is made with mode `0700`); the build cache `<state>/android-helper/builds/<id>/` (`classes.dex` and a `complete` marker; `builds/<id>.failed` with the tool output's tail for a build that failed, not tried again for that id), `build.lock` and `tool-versions.json`; `<state>` is `AUTONOM_HOME`, else `XDG_STATE_HOME/autonom`, else `~/.local/state/autonom` |
| Device state | — | `/data/local/tmp/autonom-helper-<build>.dex` (the only `autonom-helper-*.dex` kept: another build's is removed by exact name when a build starts; it stays after a stop), `/data/local/tmp/autonom-helper.log` (start and exit lines), a process named `autonom-helper` while the helper runs (it exits 120 s after its last request), and one `adb forward tcp:<port> localabstract:autonom-helper` per state directory using the device |

### Android UI through the helper: reads, inputs, settle and the guard (0.38.0)

The Android `ui` verbs are served by the on-device helper or by
uiautomator and adb input. Pinned by
`tests/test_android_helper_backend.py`, `tests/test_ui_rotation.py` and
`tests/test_startup_imports.py`. No error code is added: the helper path
uses `android_helper_unavailable`, `ui_action_uncertain`, `backend_failed`
and `invalid_value`, all listed above.

| Surface | Before | Now |
| --- | --- | --- |
| `--ui-backend` | `auto\|idb\|xcuitest` (iOS); on an Android target the value was ignored | also `helper` and `uiautomator`. An Android target takes `auto\|helper\|uiautomator`, an iOS target `auto\|idb\|xcuitest`; a value of the other platform is `invalid_value` (`flag`, `value`, `platform`) before any call to the device itself (finding the target may list the attached devices first), on every verb that resolves a target: the `ui` verbs, `ui do`, `flow run`, `proof`, `replay`, `report serve` (before its server starts), `devices boot`/`shutdown` and the rest, since the value reaches every read and input of the invocation. On an iOS target that includes `session start` (before the session exists), as the flag's choices refused an Android value before. One exception on Android, kept as it was: `session start` still stores an iOS value, from which its Android verbs then read no choice. `AUTONOM_ANDROID_UI_BACKEND` and the stored session choice pick the Android backend when the flag is absent; `auto` is the default |
| `--ui-backend uiautomator` / `AUTONOM_ANDROID_UI_BACKEND=uiautomator` (the test harness default) / a session started with `--ui-backend uiautomator` | — | the explicit opt-out: the `uiautomator dump` and `adb shell input` commands and the replies from before the helper, byte for byte, so a reply carries no `ui_backend`, `input_backend` or `fallback_reason`; no helper is built, pushed or contacted. The provenance keys appear whenever the helper or the automatic choice is in play: a read or input the helper served, and an `auto` fall-back to uiautomator and adb, with its `fallback_reason`. Only the coordinate guard's size lookups shrink (below), and a helper still alive from an earlier call is stopped before the first dump |
| Android `ui tree`, `ui find`, selector reads (auto or helper) | `uiautomator dump`; a never-idle screen was `ui_not_idle` | the helper's `read`: the same XML and node schema, read after 500 ms without accessibility events (at most 2000 ms). A screen that never goes quiet is still read, and every read the helper served says whether it got there: `ui tree` and `ui find` add `settled` (false then) and `settle_ms`, as do an observed action's `screen`, `ui do`'s final `screen` (and the trees they save) and a Flow `flow.step.finished` payload whose `screen` fingerprint came from a helper read (a `waitForSettled` step keeps its own settle); the helper path never answers `ui_not_idle`. A read uiautomator served (the opt-out, or after an `auto` fall-back, which names its `ui_backend` and `fallback_reason`) adds neither key. `ui tree`'s `screen` comes from the read's display (no `wm size` call) |
| Android `ui tap`, long press, `ui swipe`, `ui key` (auto or helper) | `adb shell input` | injected by the helper (`backend: "helper"`), same argument checks, coordinate guard, reply keys and exit codes; an input that is not observed does not wait for a settle. `ui key` sends a key number: a `KEYCODE_*` name Autonom cannot number, `0` (`KEYCODE_UNKNOWN`) or a number above 283 (the highest API 26, the helper's minimum, knows) goes through `adb shell input keyevent` as given (a bare name with `KEYCODE_` in front) in auto mode, with `fallback_reason` and `fallback_hint`; with `--ui-backend helper` an unknown name and `0` are `invalid_value`, and a higher number goes to the helper, whose device decides (`backend_failed`, `helper_error: bad_request`, nothing performed, when it does not know it). A long press or swipe of 0 ms reaches the helper as 1 ms and a negative one as 300 ms (as `adb shell input swipe` reads them); one above 60000 ms (one helper request's limit) goes through adb in auto mode with `fallback_reason` and is `invalid_value` with `--ui-backend helper`. `ui type` goes through the helper too; see [Android typing, `ui fill` and key names](#android-typing-ui-fill-and-key-names-0380) |
| Android replies (auto or helper) | — | additive `ui_backend` (`helper` or `uiautomator`: what served the latest read; for an input without a read, `helper` for a helper input and `uiautomator` once auto fell back, absent for an input auto sent with adb for a reason of its own), `input_backend` (`helper` or `adb`) after a read or an input of the invocation, and, when auto did not use the helper, `fallback_reason` (what was missing or failed: `javac not found`, a failed build, a remembered device failure, `the helper could not read the screen (...)`) and `fallback_hint` (what to install, set or stop); the rest of that invocation stays on uiautomator and adb, and each later reply says so; an input auto sent with adb for its own reason (a key or gesture above) leaves the rest on the helper. A Flow `flow.step.finished` payload of a step that read or sent carries the same keys for that step's own reads and inputs (an assertion after a tap names no `input_backend`) |
| An input written to the helper and not acknowledged | — | `ui_action_uncertain` (`request_id`, `op`, `backend: "helper"`), exit 2; never re-sent by the helper, adb or a Flow `retry`; a Flow step fails as `infrastructure`. An error reply to an input is `backend_failed` with `helper_error` (`inject_failed`/`internal`: it may have been injected in part) and is not re-sent either |
| Observed actions (`--observe`, agent profile) through the helper | settle by polling reads | the input asks for its settle and the screen after it in the same request (first accessibility event at most 300 ms, then 500 ms without events, ending 2000 ms after the input for the default 3000 ms `--observe-timeout-ms`; a longer budget less one second, at most 60000 ms, one helper request's limit; a shorter one whole): no read of observe's own. When the read after such an input fails (`read_error`), observe reads once more within what is left of the budget counted from the end of the input (a helper start before the input and a gesture's own length are not spent; with nothing left, one read that does not wait), so the budget holds. An input that went through adb is observed by one helper read that waits for quiet within the budget. The reply adds `settled` and `settle_ms`; `screen_not_settled` is warned only when `settled` is false, and its text names the accessibility events the helper saw (`busy`). It says the screen was still changing only when an event came within the last quiet window of a wait at least that long; with no wait (a 0 ms budget asks for `settle: false`), a wait shorter than the quiet window, or no event seen, it says settling could not be confirmed, or that the screen may have just settled, and how much to raise the budget. An interrupt (Ctrl-C, SIGINT) while the helper settles after an observed input, once its request was written, is observe's interrupt: the reply is `ok: true` with `observe_error` `interrupted` (the input was sent: do not send it again), the journal records the action ok, and the command exits 130; an interrupt before the request was written is still the exit-130 envelope, with nothing sent |
| `ui wait --settled` through the helper | `method: poll` | `method: helper`: one read that waits for `--quiet-ms` without events within `--timeout-ms` (`snapshots: 1`, `settle_ms`, `busy` when not settled; exit 1 then). A `--timeout-ms` above 60000 (one helper request's limit) is spent over several such reads until one is settled (`snapshots` counts them); a `--quiet-ms` above 60000 is polled (`method: poll`) through helper reads. When that read falls back to uiautomator it polls within what is left, not counting the time of a helper that did not start or answer, starting from the uiautomator read the fallback made, and adds `quiet_fallback` |
| Coordinate guard on Android (both backends) | `wm size` plus the rotation sources before every tap, long press and swipe | the size of the read this command made (a selector tap's own read: the helper read's `display`, or the root node of the `uiautomator dump`, whose bounds uiautomator clips to the display in its current rotation; the dump's size is kept for this invocation only, as a dialog's root covers less than the display), else the geometry the latest read recorded: in this invocation, or the session's new record key `android_geometry` (`width`, `height`, `rotation`, written by a helper read and by `ui tree`'s `screen`, only when it changed), else one lookup (the helper's `display`, else `wm size` and the rotation sources). A point refused on a size it did not look up is decided again on one fresh lookup, so a rotation since the read, or a dialog's smaller root, never refuses a valid point. A size this command measured accepts a point as it is; a size an earlier command left in the session (`android_geometry`) accepts one without a lookup only when the point is inside both that size and its transpose, and any other point is decided on one fresh lookup, so a rotation since that command never sends a point off the screen (recorded 1080x2400, turned to 2400x1080: `ui tap --x 500 --y 2000` is `coordinate_space_mismatch` after one lookup). A caller that passes the size (the Flow executor's cache) makes no lookup. A selector tap (one dump, then `input tap` on the uiautomator backend) makes no `wm size`, `dumpsys input`, `dumpsys window` or `settings get` call. A tap after `ui tree` in the same session makes none only for a point inside both the recorded size and its transpose (inside 1080x1080 for a recorded 1080x2400); any other point is decided on one fresh lookup: one `display` request through the helper, `wm size` and the rotation sources on the uiautomator path. A coordinate tap with no read in its command and nothing recorded looks up once. Size lookups outside the guard (Mobile Canvas's status poll and its recordings on an emulator, the Flow engine's cached size) stay `wm size` and the rotation sources on every backend and never start, ask or wait for the helper |
| Before a `uiautomator dump` | — | a helper this state directory recorded as running on the device is stopped first (quit, the verified pid, its own forward), whether the dump comes from the explicit `uiautomator` backend, a fallback or the sparse-tree recovery; with no helper record nothing is added to the adb calls. The stop and the dump hold the device's use lock together (taken only when a helper record exists), so the stop never cuts another Autonom process's request and no helper of this state directory starts during the dump; holding it, a helper that does not answer is stuck and is ended (its verified pid, its forward) before the dump, after a wait of up to 20 s for its hello while another Autonom state directory forwards to it. When another process keeps the lock past the 20 s wait, nothing is stopped and no dump is made (uiautomator cannot read beside the helper): the read fails with `backend_failed` (`backend: "uiautomator"`, `helper_busy: true`, `helper_owner_pid` when known) |
| Mobile Canvas bridge actions (Android) | `adb shell input` | taps, swipes, keys and text that the Canvas sends through its bridge (`scripts/autonom_canvas_bridge.py`) follow the normal Android backend choice: in `auto` the helper serves them (started on first use, with the same use lock, single-fire input and fallback rules), and it stops by itself 2 minutes after the last Canvas action. Canvas status polls and recording size lookups stay on `wm size` and the rotation sources, so an open Canvas page alone never starts the helper or keeps it alive; scrcpy video and scrcpy-streamed input are unchanged |

### Android typing, `ui fill` and key names (0.38.0)

Typing on Android goes through the on-device helper, a new verb `ui fill`
replaces a field's text, and `ui key` checks its key name.
Pinned by `tests/test_android_text_fill.py`, `tests/test_security_hardening.py`,
`tests/test_journal.py`, `tests/test_fix_flows.py`, `tests/test_flow_compiler.py`,
`tests/test_verb_classification.py`, `tests/test_control_cli.py` and
`tests/test_error_codes_additive.py`. Two error codes are added:

| Code | Emitted by |
| --- | --- |
| `text_not_typable` | `ui type`, `ui fill`, and every other Android typing (a Flow `inputText` or `pasteText`, Mobile Canvas text) when the text cannot be typed the way the call sends it, before anything is typed: on the uiautomator/adb way (`--ui-backend uiautomator`, the test harness default, or an `auto` fall-back) any character outside printable ASCII (space to `~`; `characters`, `first_position`, `backend: "adb"`, and `fallback_reason` after a fall-back; the characters themselves are never named), and through the helper text that needs set-text in a password field, whose current text cannot be read, when it is not known to be empty (`helper_error`, `op`, `backend: "helper"`). Any other field that shows no text counts as empty and is typed into, as Android reports an empty field without a hint the same way (a custom field that hides its text from accessibility could have it replaced) |
| `fill_target_mismatch` | `ui fill` through the helper when the field that has input focus after the focusing tap is not at the target's bounds (the tap did not focus it); nothing was typed (`helper_error`, `op: "set_text"`, `backend: "helper"`) |

| Surface | Before | Now |
| --- | --- | --- |
| Android `ui type` (auto or helper) | `adb shell input text` (spaces as `%s`; non-ASCII dropped or mangled silently) | the helper's `type`: any Unicode text at the cursor (key events where the keyboard map has them, set-text insertion keeping the text before and after the selection for the rest). The reply adds `method` (`keys`, `set_text`, `mixed`), `text_after` (what the field shows; null when it cannot be read, a password field; `<N chars>`, N the typed text's length, with `--sensitive`) and `complete` (true; null when the field cannot be read; false when a part did not show up in time, typing stopped there and nothing was sent again, with the warning `text_incomplete`). Nothing focused, or a focused view that is not a text field, is `no_focused_field` (`helper_error` `no_focus`/`not_editable`; before, adb typed into nothing with only the `no_focused_field` warning, which the uiautomator/adb way still gives). An observed `ui type` asks for its settle and screen in the same request. Empty text sends nothing through the helper |
| Android typing the uiautomator/adb way | any text sent as one `input text` argument | printable ASCII only, else `text_not_typable` before any input (whoever types: `ui type`, `ui fill`, Flow `inputText`/`pasteText`, Mobile Canvas text); a literal `%s` arrives as `%s` (the text is sent in two `input text` calls cut between its `%` and `s`, since `input text` reads `%s` as a space); text without one is the same single call as before. Replies unchanged (no new keys under the explicit opt-out) |
| `ui fill TEXT` | — | new Android verb (iOS: `unsupported_on_platform` with a hint to use `ui type`, before any call to the simulator itself; finding the target may list the simulators first). The selector flags of `ui tap` name the field, or without them the focused field; `--sensitive`, `--observe`, `--no-observe`, `--observe-timeout-ms` as for `ui type`. One read; a target that is not editable is refused before any input (`invalid_value` with `reason: "not_editable"` and `node`; without a selector `no_focused_field`, also when nothing is focused). Through the helper: a tap at the field's centre (with a selector) that settles and reads the screen after it, the field found again there with the same selector (the keyboard may move it), then `set_text` with `expect_bounds` (`fill_target_mismatch` when another field has focus) and its read-back. The adb way: the tap, `input keyevent KEYCODE_MOVE_END` plus one `KEYCODE_DEL` per character the tree shows in the field (at least one; at most 100 keys per call), then `input text`. Reply: `ok`, `filled` (the text, or `<N chars>` with `--sensitive`, then `sensitive: true`), `ref`, `field` (`ref`, `role`, `resource_id`, `desc`), `tapped`, `x`/`y` when tapped, `backend`, `method` (`set_text` through the helper, `keys` the adb way), through the helper `text_after`, `complete` and, except for a password field, `text_matches` (null when the field shows no text; warning `text_mismatch` when false), the adb way `deleted`; `detail`, observe keys and the provenance keys as for the other inputs. A MUTATING verb under the control lease; the pre-test guard counts a fill with a selector as a tap (with the forbidden-text check on the field) and a type. Exit 0 once the text was set, whatever `text_matches` says |
| Journal and records of `ui fill` | — | the entered text is masked like `ui type`'s (`<N chars>`, with or without `--sensitive`) wherever it sits in argv; selector values are kept. The action detail (`kind: "fill"`) keeps the text only without `--sensitive`, as `ui type`'s does |
| Flow compiler (`flow create --from-session`, `teach compile`, `pretest flow-draft`) | — | a recorded `ui fill` compiles to `tapOn` with the field's selector (none for a fill of the focused field), `eraseText` (`chars` when the field showed more than 50 characters) and `inputText` (`${SECRET_n}` with `sensitive: true` for `--sensitive` or a credential-shaped field; no `inputText` for an emptied field); without a detail record it is skipped with the warning `filled_text_not_recorded` |
| Android `ui key`, Flow `pressKey` (`flow run`, `ui do`) and Mobile Canvas bridge keys | any word reached `adb shell input keyevent` | a `KEYCODE_[A-Z0-9_]+` name, a bare upper-case name `[A-Z][A-Z0-9_]*` sent as `KEYCODE_<name>` (`ui key BACK` sends `KEYCODE_BACK`, as `input keyevent BACK` resolved it before), or a decimal key number of 1 to 4 digits (up to 9999, above every Android key code); anything else (shell text, spaces, lower case, punctuation, an empty word, `KEYCODE_` alone, a longer number) is `invalid_value` before any call to the device itself (without `--serial`, finding the target may list the attached devices first): for `ui key` an envelope with `flag: "keycode"` and `value`, for a Flow step a failed step (`invalid_value`, failure class `infrastructure`). The `ui key` reply's `keycode` is the word as given. iOS keys are unchanged |

### Android keyboard and dialog signals, agent screenshots (0.38.0)

Android reads report a keyboard and a dialog, and `screenshot` can make a
small JPEG for an agent. Additive; no error code is added
(`invalid_value`, `unsupported_on_platform`, `android_helper_unavailable` and
`backend_failed` are listed above), and one warning code, `out_renamed` (a
`warnings[].code`, never an `error_code`: an agent screenshot's PNG fallback
written under its `.jpg`/`.jpeg` `--out` name with `.png`). Pinned by `tests/test_android_signals.py`,
`tests/test_agent_screenshot.py` and `tests/test_screenshot_evidence.py`.

| Surface | Before | Now |
| --- | --- | --- |
| Android `ui tree` (auto or helper), an observed action's `screen` and `ui do`'s final `screen` | — | additive `signals: {"keyboard", "dialog"}` (for `ui tree` at the top level after `settle_ms`; for observe inside `screen`), also in the tree they save. `keyboard`: `{"visible", "package", "bounds"}` from the helper's windows list (`visible: false` with nulls when no input-method window shows), `null` (unknown) for a read uiautomator served in an `auto` fall-back (no extra device call). `dialog`: `{"kind", "package", "title", "buttons": [{"label", "resource_id"}]}` with `kind` `permission`, `alert` or `window` (helper reads only, not in split screen: another application window over the app's, or a modal dialog seen from the active window leaving the screen partly uncovered: the active application window and every listed window together leave at least 10% of the read's `display` uncovered, as a modal Compose dialog does, since Android then leaves the app's window beneath it out of the windows list), `title` null when unknown, at most 8 buttons; `null` when none. Reporting only: nothing is clicked. After `ui type --sensitive` a title or label that may show the value reads `<N chars>`; after `ui do`, every sensitive value of the batch is matched on its own, N its own length |
| The same reads under the explicit `uiautomator` choice (flag, `AUTONOM_ANDROID_UI_BACKEND=uiautomator`, a session started with it, the test harness default) | — | unchanged: no `signals` key, the same reply byte for byte |
| `screenshot --agent [--max-edge N]`; a plain `screenshot` in an agent-profile session on Android | the full-size PNG | the helper's JPEG (quality 80, long edge at most N, default 1000, never upscaled), named `NNNN_HHMMSS_<label>.jpg`; the reply adds `format: "jpeg"`, `screen` `[width, height]`, `scale` (screen long edge / image long edge, a number such as `2.4`) and `coordinates` (`image pixel (x, y) → ui tap --x round(x*S) --y round(y*S)` with S filled in); `width`/`height` are the image's, read from its start-of-frame header; `metadata_embedded: false` (a JPEG carries no `iTXt`); the `shots/index.jsonl` row adds `format`, `screen` and `scale`. An agent screenshot (`--agent`, `--max-edge`, or the agent-profile default) with an `--out` not ending in `.jpg` or `.jpeg` is `invalid_value` before any capture (hint: use a .jpg name or drop --agent), so a JPEG is never written under another suffix; in an agent-profile session a plain `screenshot --out NAME.png` (no `--agent`, no `--max-edge`) is the full-size PNG, the file type asked for winning. Without the helper the PNG fallback is never written under the `.jpg`/`.jpeg` `--out` name: it goes to the same path with `.png` (a file already there is replaced, as `--out` replaces one), `path`/`copies` name that file, and `warnings` adds `{"code": "out_renamed", "requested": "<x.jpg>", "written": "<x.png>", "hint": "the helper was not available, so this is the full-size PNG"}`. No image is written under another format's suffix. `--no-agent` keeps the full-size PNG in an agent session |
| The same without the helper | — | the full-size PNG and its index row, plus `format: "png"`, `screen` (the PNG's size), `scale: 1`, `coordinates` and `fallback_reason` (`fallback_hint`): no JDK or SDK, a device where the helper cannot run, a helper another Autonom process is using (the screencap does not cut that call), a reply without a usable JPEG, or the `uiautomator` choice (no helper is contacted). Under `--ui-backend helper` an unusable helper is `android_helper_unavailable` and an unusable reply `backend_failed` (`helper_error`), with nothing written |
| `screenshot --max-edge` | — | from 16 to 100000, else `invalid_value` before any device call; also `invalid_value` without agent mode (`--no-agent`, or outside an agent-profile session without `--agent`). `--agent` and `--max-edge` are matched only when spelled in full |
| `screenshot --agent` / `--max-edge` on iOS | — | `unsupported_on_platform` before any capture; a plain iOS `screenshot` (agent session included) is unchanged |
| `screenshot` without `--agent` outside an agent-profile session, Flow `takeScreenshot`, iOS | the PNG | unchanged: the same file, reply keys and index row |
| `shots show` | the PNG's header size and embedded metadata | also a JPEG's size from its frame header; its `metadata` is empty (a JPEG's metadata is in the index row) |
| Shot numbering | counted `*.png` | counts `*.png` and `*.jpg` together, so a number is never used twice |

### Simulator slimming (0.39.0)

A new simulator control, `simulator slim`, switches iOS Simulator background
services off. Everything is additive: no existing verb, key or code changes.
Pinned by `tests/test_ios_slim.py`, `tests/test_verb_classification.py`,
`tests/test_control_cli.py`, `tests/test_docs_cli_surface.py` and
`tests/test_error_codes_additive.py`; the app analysis, slim at boot,
whole-simulator memory and the guard by `tests/test_ios_slim_suggest.py`,
`tests/test_slim_boot.py`, `tests/test_metrics_simulator.py` and
`tests/test_slim_guard.py`; the catalog, earlier versions and failures halfway
by `tests/test_ios_slim_catalog.py`, `tests/test_ios_slim_legacy_state.py` and
`tests/test_ios_slim_failures.py`. Four error codes are added:

| Code | Emitted by |
| --- | --- |
| `slim_unsupported_runtime` | `simulator slim apply`, `devices boot --slim` and `session start --slim` with anything to disable on a runtime older than iOS 18.5, the lowest version Autonom accepts (`runtime`); nothing is written. The limit was set, not measured: the measurements were made on iOS 27.3 |
| `slim_not_persisted` | `simulator slim apply` / `restore` with `reboot=true`, `devices boot --slim` and `session start --slim` when the booted simulator still does not show the overrides after the store write, a per-label `launchctl` pass and a second reboot (`labels`, `missing`, `extra`, `state_file`, `store_written`, `store`, `simulator_state`). The state file stays and is marked `status: "not_persisted"`. After `restore`, or an `apply` that leaves nothing off, there is none any more: `state_file` is null and the hint names `restore` with `all=true` |
| `slim_profile_invalid` | a slim setting or profile file that names an unknown field, preset, category id, feature id (one of an earlier catalog included) or a label outside the catalog, a protected label, a wrong `schema`, `profile=` combined with other settings, an unreadable profile file, or a `--value` key the action does not take (`field`, `item`); nothing is written |
| `simulator_service_disabled` | iOS `media add` whose import failed while the service for it is switched off by slimming: `com.apple.assetsd` for photos and videos, `com.apple.contactsd` for a contact card (`service`, `backend_error`); the hint is `autonom simulator slim enable --value ids=<service>` |

| Surface | Before | Now |
| --- | --- | --- |
| `simulator slim presets` | — | read-only, needs no device: `presets` (id, description, `disabled_labels`, `disabled_categories`), `default_preset`, `core_keep`, `categories` (`id`, `name`, `summary`, `measured_mb`, `labels`: how many, `optimized`: whether that preset switches it off), `features` (`id`, `name`, `labels` and `protected`: how many), `protected` (label to reason: never switched off), `total_labels`, `measured_on` (the runtime the catalog was measured on), `profile_schema` |
| `simulator slim show` | — | read-only: `state` (`stock`, `slim`, `partial`), `disabled`, `total`, `categories` (`on`, `off`, `partial`), `matches_preset`, `source` (`launchctl` on a booted simulator, else `store`), `simulator_state`, `runtime`, `persistent`, `core_keep`, `state_file` (`exists`, `path`; a readable file adds `readable: true`, `status` (`applied`, `not_persisted`), `profile`, `disabled`, `changed`, `live`, `applied_at`, and `outside_catalog` when it records labels the present catalog does not list; a file that is there and cannot be used is `exists: true`, `readable: false`, `problem`) |
| `simulator slim apply` | — | values `preset`, `need`, `enable`, `disable`, `keep`, or `profile=<path>`; `reboot=true`, `details=true`. Reply: `profile`, `desired_disabled`, `persistent`, `changed`, `disabled_now`, `enabled_now`, `store`, `state_file`, `rebooted`, after a reboot `fallback` (with `fallback_labels` when true), with `details=true` `disabled_labels` and `enabled_labels`, `verified`, `verification` (`read_back` after a boot the verb made, `store_written` or `store_matches` on a simulator left shut down). A booted simulator without `reboot=true` is `simulator_must_be_shutdown`, unless it already matches (then `changed: 0`, no reboot, and `store_updated`: how many entries of the list for the next boot had to be brought in line). A state file or store that cannot be used is `backend_failed` before anything changes, also when the simulator matches. Warning `slim_pair_split` when the settings leave a service on and switch off the one it needs (`service`) |
| `simulator slim suggest` | — | read-only, values `app=<path to .app \| bundle id>` (a path needs no device; a bundle id is looked up with `simctl get_app_container <udid> <bundle> app`), `preset` (default `minimal`), `write=<path>`, `overwrite=true`. Reply: `app`, `need`, `evidence` (`feature`, `source`, `detail`; at most 60, with `truncated`), `already_core`, `profile` (`autonom.slim-profile/v1`), `estimate` (`disabled_labels`, `kept_for_need`, `catalog_labels`), `limitations`, `written`, `next`. Errors: `install_path_not_found` (`path`), `invalid_value` (not an `.app` bundle, no `app`, an existing `write` target without `overwrite=true`), `app_not_installed`, `no_target` (a bundle id without a simulator), `output_not_writable` |
| `devices boot --slim`, `session start --slim` | — | `--slim <preset \| profile path>` (iOS): a shut-down simulator gets the profile written, is booted and read back, and the reply adds `slim` (`state`, `disabled`, `verified`, `verification`, `preset`, `profile`, `changed`, `fallback`); a booted simulator that already matches answers `changed: 0` with a `note` (its store is brought in line when it says something else), one that differs is `simulator_must_be_shutdown`; a state file or store that cannot be used is `backend_failed`; `slim.warnings` can hold `slim_pair_split`; Android is `unsupported_capability`. Without `--slim` both verbs are unchanged |
| `metrics simulator` | — | read-only, iOS: `metric_semantics: "ios_simulator_tree_footprint_v1"`, `root_pid`, `processes`, `footprint_bytes`, `cpu_percent`, `top` (5 largest: `name`, `pid`, `bytes`), `slim` (`state`, `disabled`, `total`, `source`: always the store), `source`, `limitations`. A simulator that is not booted and Android are `unsupported_capability` |
| `media add` (iOS) | the backend error | when the import fails and `com.apple.assetsd` (for a `.vcf` file `com.apple.contactsd`) is disabled in the simulator's override store: `simulator_service_disabled` (`service`, `backend_error`) with the `simulator slim enable` command; any other failure is unchanged |
| `open <http(s) url>` (iOS), `simulator push send` | — | still run; add a warning `slim_universal_links_off` (`com.apple.swcd` disabled) / `slim_push_off` (`com.apple.apsd` disabled) with `service` and the enable command. The lookup reads the store file only; if it cannot be read there is no warning |
| `doctor` | — | adds `ios.booted_simulators`: `[{udid, slim_state, disabled}]` from the device list and each store file; not part of health or `--strict` |
| `simulator slim verify` | — | read-only: `ok`, `missing`, `extra`, `expected_disabled`, `compared_with` (`settings`, `state_file`, `stock`), and with `state_file` its `status`. Drift answers on stdout with `ok: false` and exit code 1, as `ui settle` does. Without settings, a state file that is there and unreadable is `backend_failed` (`state_file`); with settings it is not read. `note` when the record names services or ids of another catalog |
| `simulator slim enable` / `disable` | — | values `ids=<category ids, feature ids or labels>`; booted simulator only (`unsupported_capability` otherwise), no reboot. Both: `labels` (how many), `store_updated`. `enable`: `started`, `not_started` (warning `slim_not_started`), `already_running`, `on_demand` (no job file to load), `still_disabled`. `disable`: `stopped`, `still_enabled`, `kept_core` (warning `slim_core_kept`), `still_running`, `persistent`; a core service named by its label needs `force=true` (`invalid_value`), a protected one is always refused (`slim_profile_invalid`). Both: warning `slim_pair_split` when a service stays on and the one it needs is off, and `slim_protected_off` when a protected service among the chosen ones is off; a state file that cannot be used is `backend_failed` before anything changes |
| `simulator slim restore` | — | puts back exactly what `apply`, `enable` and `disable` changed (state file): the entry each label had before, or no entry when there was none; with `all=true` it also switches on every other catalog service that is off, the protected ones included. Reply: `state_file_found`, `changed` and `restored` (the same number), `skipped_changed`, `store`, `rebooted`, `verified`, `verification`, with `details=true` `restored_labels`. `skipped_changed` lists the labels whose entry no longer holds what Autonom wrote (someone else changed it since); they are left alone. Without a state file and without `all=true` it answers `changed: 0` with a `note`; a state file that is there and unreadable is `backend_failed` (`state_file`) unless `all=true` |
| boot after a store write | the boot error alone | `simulator slim apply` / `restore` with `reboot=true`, `devices boot --slim` and `session start --slim`: when the boot or `bootstatus` fails or times out after the store was written, the error keeps its code (`ios_boot_failed`, `backend_failed`, `simulator_must_be_shutdown`) and adds `store_written`, `store`, `state_file` (null when there is none), `simulator_state` and a hint naming the ways out: retry `autonom devices boot`, or, when there is a record, `autonom simulator slim restore`; after a `restore`, whose record is gone, the same with `all=true` |
| `simulator slim enable` / `disable` that fails after the first live change | `live_changed`, `live_enabled` / `live_disabled` when the state file could not be written | after every failure the error adds `live_changed: true` with `live_enabled` / `live_disabled` (the labels already changed in the running simulator) and `live_recorded: true`: the state file is written before the first change, so `restore` undoes them. The same goes for an interrupt, whose error stays the plain `interrupted`, and for a killed process. When the state file cannot be written, the error is `backend_failed` and no service is switched |
| `capabilities` | — | adds `simulator.slim` (iOS Simulator only) |
| Control lease | — | `presets`, `show`, `suggest` and `verify` are READONLY, as is `metrics simulator`; `apply`, `enable`, `disable` and `restore` are MUTATING |
| State | — | `$AUTONOM_HOME/simulator-slim/<UDID>.json`, else `$XDG_STATE_HOME/autonom/simulator-slim/`, else `~/.local/state/autonom/simulator-slim/` (`status`, `profile`, `disabled`, `previous`, `written`, `pending`, `live`, `applied_at`) and `<UDID>.lock`, held by the one command that changes the simulator (a second one waits up to 30 s, then `backend_failed`); `session stop` and `cleanup` leave the file and the simulator's overrides alone |

In 0.41.0 the service catalog is made anew from our own measurements. That
changes ids, what the presets switch off, and one reply. The keys of `simulator
slim presets` that are renamed or dropped are an exception to the additive
rule; no error code changes, and two warning codes are new.

| Surface | Before | Now |
| --- | --- | --- |
| `simulator slim presets`, `categories` | `description`, `downside`, `approx_memory_mb` | `summary` (one text for both), `measured_mb`, and `optimized` |
| `simulator slim presets`, top level | `catalog_labels`, `catalog_source` | `total_labels`; `catalog_source` is dropped; adds `protected` and `measured_on`. Each feature adds `protected` |
| what `optimized` switches off | among others iCloud, the Apple Account, access to Siri, Spotlight search, Wallet, Game Center, MusicKit, ShazamKit, Focus and alarms, Managed Settings, checks for sensitive content and the recent documents of the document picker worked | they are off as well (`presets` lists every area). Purchases, website links, push, photos, contacts, calendars and sharing stay on. An app that uses one that is off names it: `need=icloud`, `need=sirikit`, `need=core-spotlight`, `need=passkit`, `need=game-center`, `need=document-picker` and so on; `enable=focus-and-clock` keeps Focus, and `enable=wallpaper` the wallpaper, which was off before too |
| what `minimal` switches off | the share sheet, access to Siri, passkeys, Game Center, ShazamKit, Focus, alarms and Managed Settings worked | they are off as well, and the document picker is nearly empty: `need=share-sheet`, `need=sirikit`, `need=authentication-services`, `need=game-center`, `need=shazamkit`, `need=alarmkit`, `need=family-controls`, `need=document-picker`, and `enable=focus-and-clock` for Focus |
| `apply`, `enable`, `disable`, `devices boot --slim` and `session start --slim` with a state file that cannot be used, or an override store that cannot be read | a damaged state file was written over | `backend_failed` before anything changes; `simulator slim restore` with `all=true` clears a damaged state file |
| category and feature ids in settings, `ids=` and profile files | the ids of the earlier catalog | the ids that `presets` lists; a few are the same. Any other is `slim_profile_invalid` with `field` and `item`, before anything is written, and so is a service in `keep` that the catalog no longer lists. The replies of `show` and `suggest` use the new ids. A category no longer shares a service with another one |
| a simulator slimmed by 0.39.0 to 0.40.2 | — | `restore` puts back every recorded entry, in the catalog or not. `apply`, `devices boot --slim` and `session start --slim` put back the recorded services that the catalog no longer lists (counted in `changed`, compared after the boot, then dropped from the record); `enable` and `disable` keep the record. `verify` compares them too, `show` lists them in `state_file.outside_catalog`. A stored profile with old ids is shown as it is. Until you apply again, `verify` reports the difference between the old and the new catalog (exit 1), and `--slim` refuses a booted simulator. Run `simulator slim apply` with your settings and `reboot=true` once |
| `simulator slim` with `reboot=true` when the simulator does not finish its shutdown | `simulator_must_be_shutdown` with `state` | the same, after an attempt to boot it again (`simulator_state`: how it was left) |
| `simulator slim apply` and `--slim` on a booted simulator that is as asked already | `verified: true`, the store was not looked at | the same, and a store that says something else is brought in line without a reboot (`store_updated` in the reply of `apply`, `note` in that of `--slim`) |
| `simulator slim apply` and `restore` with `reboot=true` when the store or the state file cannot be written | `backend_failed`; the simulator was booted again without a word about it | the same, and the error adds `rebooted` and `simulator_state` |
| `simulator slim enable` and `disable` when the state file cannot be written | `backend_failed` after the services were switched, without a record | `backend_failed` before any service is switched |
| `simulator slim apply` and `restore` when something else boots the simulator, which was shut down, during the write | `ok: true` with `verification: "store_written"`, although it ran with the earlier services | `simulator_must_be_shutdown` with `store_written: true`, `store`, `state_file` and `simulator_state`; the list counts from the next boot |
| `--slim` on a booted simulator that differs, with a runtime older than iOS 18.5 | `simulator_must_be_shutdown` | `slim_unsupported_runtime`, because a shutdown would not help |
| two commands that change the services of one simulator at the same time | both ran, and records could be lost | the second one waits up to 30 s, then `backend_failed` |
| `simulator slim restore` with a value that is not a boolean, such as `details=maybe` | the error came after the restore was done and the state file deleted | refused before anything changes |

### Push compose and Android delivery (0.39.0)

A push is described once as a push message (`autonom.push/v1`,
`schemas/push-v1.schema.json`, `scripts/autonom_lib/push_message.py`) and
rendered for each platform; `simulator push send` now also delivers on an
Android emulator (`scripts/autonom_lib/android_push.py`). `push send` with a
raw `payload` on iOS is unchanged: the same `simctl push` argv, reply keys,
errors and slim warning. Pinned by `tests/test_push.py`,
`tests/test_canvas_tools.py`, `tests/canvas-tools-server.test.mjs`,
`tests/canvas-push-form.test.mjs`, `tests/canvas-tools-page.test.mjs`,
`tests/test_verb_classification.py` and `tests/test_error_codes_additive.py`.
One error code is added:

| Code | Emitted by |
| --- | --- |
| `push_not_delivered` | `simulator push send` on an Android emulator with `delivery=app` when the push did not reach the app (`reason`, `capability: "simulator.push"`, `app_id`). `no_root`: neither adbd runs as root (`id -u`) nor `su 0 id -u` prints `0` (a Play Store image has no su); nothing was sent; the hint names a `google_apis` image, `receiver=`/`action=` and `delivery=shade`. `no_receiver`: the package has no receiver for `com.google.android.c2dm.intent.RECEIVE`; nothing was sent; the hint names `receiver=`/`action=` and `delivery=shade`. `not_received`: the broadcast answered `result=0` (`receiver_result: 0`; the app is stopped or was never started: launch it once or pass `include_stopped=true`). `rejected`: any other result than `-1` and `0` (`receiver_result`). On the iOS Simulator, `no_visible_content`: `simctl push` failed with `UNErrorDomain` code 1401 (`Notification has no user visible content`) or 2002 (`No content that needs to alert`), as iOS 27.2 answers a silent push or one with only a badge or a sound; composed and raw payloads alike (was `backend_failed` with the `autonom doctor` hint); message `the Simulator refused a push with no alert text`, the hint says to add a title or body and that a silent push is tested on Android |

Warning codes (on an `ok: true` reply, `{code, error, hint}`):
`push_payload_large` (`bytes`, `limit`, `platform`: the APNs payload is above
4096 bytes, `compose` and iOS `send`, simctl still decides; or the Android
extras, keys plus values in UTF-8, are above 4096 bytes, `compose` and Android
`delivery=app`, which real FCM would refuse and the emulator still takes),
`push_notifications_denied` (`permission`: a notification message to an app
on API 33+ that has not been granted `android.permission.POST_NOTIFICATIONS`;
the hint is `autonom permissions grant notifications <app_id>`; a failed
lookup, the API level included, adds no warning and never stops the push),
`push_shade_only` (always with `delivery=shade`: the notification belongs to
`com.android.shell`, the app's code did not run and a tap opens nothing) and
`push_silent_unconfirmed` (iOS `send` of a composed `silent` message that
simctl accepted, as iOS 26.4 does: whether the app ran its background handler
is not known).

What a message may hold is checked before anything renders or is sent
(`invalid_value` naming the `field`; the schema says the same where JSON Schema
can): no string anywhere, key or value, has a NUL character or a lone
surrogate; numbers are finite (no `NaN` or `Infinity`, so every reply is strict
JSON); `data`, `ios` and `android` nest at most 32 levels of objects and arrays;
a message whose render is over 65536 bytes on either platform is refused
(`bytes`, `limit`, `platform`), so a huge body never becomes an adb line. In a
file or a `--json` object `badge` is a JSON integer and `silent`/`fcm` JSON
booleans (`"3"` and `"true"` are refused; `--value` text is parsed). An empty
key in `data` or `android` is refused by both the schema and the validator.

| Surface | Before | Now |
| --- | --- | --- |
| `simulator push compose` | — | read-only, needs no device and resolves no target (works without adb or simctl). Message fields from `--json` and `--value` (`title`, `subtitle`, `body`, `badge`, `sound`, `category`, `thread`, `channel`, `image`, `silent`, `data`, `data.<key>`, `message_id`, `fcm`, `ios`, `android`, `name`, `description`), `file=<path>` (a saved message, command-line fields laid over it), `platform=ios\|android`, `write=<path>`, `overwrite=true`. Reply: `control`, `action: "compose"`, `message` (normalized, with `schema`), `message_id` (generated for the preview, never written unless given), `ios: {payload, bytes, over_limit}`, `android: {extras, kind: "notification"\|"data"}`, `notes` (an `ios:` line for a `silent` message: simctl may refuse it or take it unconfirmed), `warnings` (`push_payload_large` per platform), `written` (path or null), `next` (the `push send --value file=<path>` line, or null). Errors: `invalid_value` (`field`, `missing`, `path`: an unknown field, a bad type, `silent` with a title, subtitle or body, a reserved `data` key, a message with nothing to show, a raw `payload` or a raw APNs file, a value of `push send` such as `app_id`, an existing `write` target without `overwrite=true`, a missing or unreadable file), `output_not_writable` |
| `simulator push send` (iOS) | — | unchanged with a raw `payload` (or `file=` holding an object with a top-level `aps`). With message fields or a message file the push is rendered (the `compose` iOS payload) and sent the same way; the reply adds `composed: true`, `message_id`, `kind`, `payload_bytes`, the `push_payload_large` warning above 4096 bytes and, for a `silent` message simctl took, `push_silent_unconfirmed`. A simctl refusal for no visible content (`UNErrorDomain` 1401 or 2002) is `push_not_delivered` `no_visible_content` for composed and raw payloads; every other simctl failure stays `backend_failed`, and a raw payload's success reply is unchanged. New refusals (`invalid_value`): `delivery` other than `app`, a raw `payload` together with message fields or a file, and, without a raw `payload`, any unknown value and, beside message fields, the Android values `receiver`, `action`, `include_stopped` and the compose values `write`, `overwrite`, `platform` (the raw `payload` path still ignores values it does not use). With nothing given the error is the same (`push send needs payload (a JSON object)`) and its hint also names the message fields. `--value` without `=` no longer echoes the value in its error (`flow_command_invalid`, every control) |
| `simulator push send` (Android emulator) | `unsupported_capability` | message fields or a message file (a raw APNs `payload` is `invalid_value` with the message-field hint). `delivery=app` (default): `pm path` (else `app_not_installed`), root through adbd or `su 0` (else `push_not_delivered` `no_root`; `adb root` is never run), the FCM receiver (`cmd package query-receivers`, else `no_receiver`), one `am broadcast [--include-stopped-packages] -a com.google.android.c2dm.intent.RECEIVE -p <app>` with one `--es` per extra, then the read-back. `receiver=<pkg>/<class>` (or `.Class`) sends with `-n`, `action=` changes the intent action; either skips the receiver check, is sent as the shell when there is no root (`route: "shell"`) and accepts `result=0`. Reply: `control`, `app_id`, `app_id_source`, `composed`, `message_id`, `kind`, `delivery: "app"`, `route` (`root`, `su`, `shell`), `receiver_result`, `extras_count`, `receiver` and `intent_action` when given, `verified`, `verification` (`read_back`: a new `dumpsys notification --noredact` record of the app shows the title, or the body without a title, within 3 s; `not_in_shade`: none did, a foreground app handles the message itself; `receiver_accepted`: a data-only message; device output is decoded with bad bytes replaced, so a record that cannot be read is not confirmed, never an error), and `push_payload_large` when the extras are above 4096 bytes. `delivery=shade` (API 29+, else `unsupported_capability` with `api_level`): `cmd notification post -S bigtext [-t <title>] autonom_push_<message_id> <body or title>` as the shell, never through su; reply `delivery: "shade"`, `owner: "com.android.shell"`, `tag`, `verified` from a 3 s read-back of that tag (else `not_in_shade` with `verification_detail`), and always `push_shade_only`; `app_id` is not needed (null when there is none). Every text argument is shell-quoted; no error and no journal entry holds the notification text. A physical phone is refused as before |
| `capabilities` | `simulator.push` unavailable on Android | available on an Android emulator too |
| Control lease | `simulator push` all MUTATING | `compose` is READONLY, `send` stays MUTATING |
| Mobile Canvas tools | `simulate` push iOS only, `payload` only | `simulate` push `send` on Android too; values `payload` (raw APNs, iOS only) or `message` (a push message object or its JSON text, at most 4096 bytes), `app_id`, `delivery`, `include_stopped`; the journal keeps `payload_len` / `message_len`, never the text. New read op `push.compose` (`{"message", "platform"}`): the `simulator push compose` reply, no device call, not journaled, not leased. `push_not_delivered` is HTTP 409 and keeps `reason`. `context.simulate` lists `push` on an Android emulator. The page's push form sends `{app_id, message}` (iOS: `{app_id, payload}` for a raw APNs object), on Android plus `delivery` and, for `app`, a boolean `include_stopped` (`app_id` left out for `shade` when there is none) |
| Mobile Canvas push form | iOS only: a bundle id and a raw APNs JSON textarea | both platforms (`canvas-push-form.mjs`): App, Title, Body, Subtitle (iOS), Badge, Sound, Silent, Data key/value rows, Delivery and Reach a stopped app (Android), Edit as JSON (the textarea keeps the id `tools-push-payload`; it goes back to the fields only when the form can show every field), Preview (`push.compose`, read-only, never leased, nothing journaled; a raw APNs object is shown locally) and Reset, with a second Send left of Preview in the form's footer (`tools-push-send`: the same values, the same lease rule, and both Sends busy together while a push is on its way); a Send from the footer also shows its result, errors and hints included, in a `role="status"` line under the footer buttons (`tools-push-status`), cleared when the message is edited. Checked in the page before any call: an app id (except shade), a title, body, data or Silent, the badge (a whole number 0 or more), data keys (empty skipped; duplicate and reserved `aps`, `from`, `message_type`, `collapse_key`, `google.*`, `gcm.*` refused), shade needs a title or a body, at most 4096 bytes as compact UTF-8 JSON, JSON mode text parses to an object, a raw APNs object only on iOS. The status line comes from the reply (`delivery`, `verified`, `verification`) and every warning (`not_in_shade` with `push_notifications_denied` says nothing is shown because notifications are not allowed); `push_not_delivered` with `reason` `no_root`, `not_received` or `no_receiver` shows what to do in the page's words, other errors the server's message and hint. Kept in `localStorage` under `autonom.canvas.push.v1:<platform>` (the fields, the JSON text, the delivery choice, Reach a stopped app and the open block; never the app id); a broken value restores the defaults (title `Autonom`, body `Hello from the Canvas`) |

### Android popup windows in the tree (0.40.1)

A helper read adds the app's popup windows that do not take focus, so never
become the active window: before, the text-selection menu (Cut, Copy, Paste)
could only be tapped by coordinates. No error code is added or repurposed.
Pinned by `PopupWindowTests` in `tests/test_android_helper_backend.py`.

| Surface | Before | Now |
| --- | --- | --- |
| Android `ui tree`, `ui find`, selector reads (auto or helper) | the active window only | also the app's popups above it, after the active window's nodes (bottom to top, at most 8): `application` windows other than the active one, on a higher layer, on the display, whose root is of the active window's package. The active window's nodes and their refs are unchanged; the keyboard, system windows and other apps' windows are never added. On API 37 the text-selection menu's items are drawn by another process and are not readable: only the popup's frame is read |
| `signals.dialog` `kind: window` for such a popup | `buttons` only from the app's nodes under the popup | the popup's own buttons (for the text-selection menu: Cut, Copy, Paste, Share, Select all) |
| Helper protocol 1 `read` | `xml` with one root | `xml` may have more roots, each `index="0"` (as the multi-window dump of AndroidX UiAutomator); every `windows[]` entry adds `in_tree` (true for the active window and each popup in `xml`). A new helper build replaces the running one on first use |
| The `uiautomator` backend | — | unchanged: the active window only (`uiautomator dump` has no multi-window option) |

### Android clipboard through the helper (0.40.0)

`simulator clipboard set` and `get` work on an Android emulator of any
version: the on-device helper runs as the shell user, which Android lets write
the clipboard and read it from the background (`READ_CLIPBOARD_IN_BACKGROUND`),
while `cmd clipboard` is missing on most builds (API 29, 36 and 37 answer "No
shell command implementation."). No error code is added or repurposed. Pinned
by `ClipboardTests` in `tests/test_android_helper_backend.py` and
`ClipboardGetTests` in `tests/test_control_cli.py`.

| Surface | Before | Now |
| --- | --- | --- |
| Android `simulator clipboard set` | `cmd clipboard set text`: `verified: false` where it exists, `unsupported_capability` (`reason: clipboard_unsupported`) where it does not | through the helper: `backend: helper`, read back (`verified: true`, `verification: read_back`; `mismatch`, or `unavailable` with `verification_detail`, when the read-back differs or fails). Without the helper (`--ui-backend uiautomator`, or a helper that cannot run or answers an error) `cmd clipboard` as before, with `backend: cmd` and `fallback_reason`; where that is missing too, still `unsupported_capability` (`reason: clipboard_unsupported`), adding `helper_reason`. Under `--ui-backend helper` a helper that cannot serve is `android_helper_unavailable`, an error reply `backend_failed` (`helper_error`). A `clipboard_set` the helper took and did not answer is `ui_action_uncertain` (`op: clipboard_set`, `backend: helper`): it is never sent again, through the helper or `cmd clipboard`, and the hint says to check with `simulator clipboard get`. Under `--ui-backend uiautomator` the reply adds `backend: cmd` and `fallback_reason`, the only change to that opt-out's replies |
| Android `simulator clipboard get` | always `clipboard_unavailable`, before any device command | the clipboard text through the helper (`text`, null when empty or not text; `length`; `backend: helper`; `verified: true`). `clipboard_unavailable` only when the helper cannot serve; its message adds why (`the Android clipboard could not be read: <reason>`), it carries `reason`, `valid_actions` is `["set", "get"]`, and the hint names `ui helper status` before the paste recipe |
| `simulator clipboard --text TEXT` | — | additive: the text `set` puts on the clipboard, the same as `--value text=TEXT`; the session journal masks it (only under `simulator clipboard`: a selector's `--text` stays readable) |
| Helper protocol 1 | — | additive ops `clipboard_set` (`text` → `performed`, `matches`, `read_error`) and `clipboard_get` (→ `text`); the set text is never echoed. A new helper build replaces the running one on first use, as for any source change |

### iOS UI recovery and `--session-id` (0.32.0)

Additive, with two behaviour changes listed at the end. A host that passes
neither `--ui-backend` nor `--session-id`, on a screen whose idb tree is
usable, sees the same results plus additive keys.

| Surface | Before | Now |
| --- | --- | --- |
| `--ui-backend auto\|idb\|xcuitest` | — | new flag (before or after the verb), `AUTONOM_UI_BACKEND`, and `session start --ui-backend`, stored as the session's `ui_backend_preference`. `auto` is the default and keeps idb; after a fallback to XCUITest it returns to idb once idb answers a later probe (before: the session stayed on XCUITest); `--ios-hid` still routes idb-side input (idb or AXe) |
| `--session-id ID` | `session outputs`, `journal` and `logs follow` only, to read a past session | every device verb, and the top-level parser (`autonom --session-id ID report build`). The command uses that session's record and artifacts, and an active session's journal, and never moves the current pointer. The three read-only uses keep working, also on stopped sessions, as do `shots`, `report` (except `report serve`, whose `/replay` drives the device: `session_stopped`) and `session show`; nothing rewrites a stopped session's `session.json`; a stopped session's journal never grows, and the command is journaled in the current session, if any, as before. `current` means the current session. A command without `--session-id` whose target flags name another device is still journaled in the current session |
| iOS input verbs | `backend`: `idb` or `axe` | also `xcuitest` when the runner served the input |
| iOS results (`ui *`, `screenshot`, flow events, journal summaries) | — | additive `ui_backend`, `input_backend`, `fallback_reason` and `geometry` when the invocation read the UI or sent input; flow events carry the first three |
| iOS compact nodes | — | additive `xcuitest_ref` on nodes from the runner's tree |
| `capabilities` | — | additive `--probe` (reads the current UI once). On iOS a UI read in the last 60 s refines `ui.accessibility` (`degraded` with the `fallback_reason` as reason); while the runner serves the session, `ui.input` is `available` after a runner input in the last 60 s, else `degraded`. Without such a read the installed-tooling values are unchanged |
| Flow preflight | — | a flow requiring `ui.accessibility` or `ui.input` on iOS reads the UI once first; a failed read leaves the tooling values to decide |
| Session record | — | additive `ui_backend_preference`, `ui_observation` and the stopping mark `stopping_at` plus `stopping_tokens` (written by `session stop` before its teardown: `stopping_at` is when the first active stop began, `stopping_tokens` holds one owner token per `session stop` still tearing down; a stop that aborts before the session is stopped withdraws only its own token, and the mark is dropped once no token is left; kept beside `stopped_at` afterwards; a bare `stopping_at` without `stopping_tokens` counts as one stop in progress; absent on records from earlier versions, which behave as before) |
| Machine state | — | `$AUTONOM_HOME/xcuitest/` (or `~/.autonom/xcuitest/`): cached runner builds and per-simulator runner state, mode `0700`; the process registry gains rows of kind `xcuitest` with a signature and process group |
| `session stop` teardown | — | the stopping mark (`stopping_at`, `stopping_tokens`) is written on the session record before any teardown step, and while any `session stop` still holds it an XCUITest runner request for that session answers `session_stopped` (also right before a new runner would start). Then an `xcuitest` action first: the runner is asked to stop and, if it does not exit, ended through its registry row; once it has exited, this run's result bundle, any older ones of that Simulator and the runner log are deleted, while a newer runner started concurrently and still alive keeps its own bundle and log (a new runner deletes the bundles an ended runner left; a runner that never got ready deletes its bundle and the runner log) |
| Error codes | — | `session_stopped`, `session_target_mismatch`, `display_geometry_unavailable`, `ui_action_uncertain`, `app_id_required`, `ui_bridge_in_use`, `xcuitest_unavailable`, `xcuitest_build_failed`, `xcuitest_start_failed`, `xcuitest_timeout`, `xcuitest_failed`, `stale_ui_element`, `no_focused_field` (the last three come from the runner). `ui_bridge_in_use` also refuses a start while a runner of another Autonom home is alive on the simulator, then with `runner_pid` and `runner_home` in place of `session_id`. `xcuitest_start_failed` adds `runner_exited` (true or false), `exit_status` (null when the runner did not exit, negative when a signal ended it) and `waited_s` |

Behaviour changes:

- An iOS tap, long press, double tap or swipe whose screen size cannot be
  established is still dispatched unguarded on the idb/AXe route, as before
  (Canvas taps, sessions without `--app-id`, a zero root frame under
  `--ui-backend idb`). Only while the XCUITest runner serves the session is
  such input refused with `display_geometry_unavailable` before anything is
  sent: the runner maps coordinates in the points of the screen it reports.
  The guard's screen size no longer falls back to the widest child extent; a
  tree without a usable root frame is measured from the Simulator device type
  (`capabilities.plist` on Xcode 27, `profile.plist` before) and a screenshot
  instead, and is left unguarded when that fails too.
- With `auto`, an app session whose idb tree is empty, has no usable root
  frame, or fails is served by the XCUITest runner when full Xcode is
  present, instead of returning the empty tree or the idb error.

## Exit codes and streams

- `0` success · `2` expected failure (`AutonomError` as one JSON object on
  **stderr**: `{"ok": false, "error_code", "error", "hint"}`) · `130`
  interrupt (the `interrupted` envelope on stderr: `error_code` and `error`
  `interrupted` and a `hint`, since 0.37.0; it carried only
  `"error": "interrupted"` before; an action interrupted while it observes the
  new screen prints its `ok: true` reply with
  `observe_error` `interrupted` on stdout instead, see
  [Agent profile, one-line JSON and observe](#agent-profile-one-line-json-and-observe-0370)).
  Argument errors (unknown verb, misspelt flag, a value that looks like an
  option) are the same envelope with `error_code: usage_error` and the usage
  line in `hint` — never argparse prose. `doctor` exits `0` unless `--strict`
  (then `1` when unhealthy, with `ok: false` and `strict_failures`) — a
  diagnostic that fails is useless in a pipeline (`scripts/autonom.py`).
  `ui wait --settled` exits `1` when the screen never settled within
  `--timeout-ms`, like `flow run`'s test failures; so do `ui wait` by
  selector and `network requests wait` that ended unmet, and an action verb
  whose `--until` ended unmet (its reply keeps `ok: true`: the input was
  sent).
- `flow run` classifies a failure with `failure_class`. `test_failure`, and
  `control_lost` when the run lost the control lease (its status is then
  `interrupted`), exit `1` with the class under `failure` in the result.
  `flow_definition` and `infrastructure` exit `2`; the stderr envelope
  carries the class when a step failed.
- stdout carries exactly **one JSON document** per invocation (one line since
  0.37.0; it was pretty-printed before); human prose and consent prompts go
  to stderr. Documented exceptions are the short text replies of the act and
  wait verbs in an agent-profile session (`--json` prints the JSON line; see
  [Agent fast loop](#agent-fast-loop-waits-text-replies-the-fast-path-line-and---shot-0390)),
  `mcp serve` (stdout carries MCP messages only), and the opt-in streaming
  modes — `flow run --events`, `logs follow`,
  `network requests follow`, `journal --follow` — which emit NDJSON (one JSON
  object per line, ending with a `{"kind": "eof"}` line) and are never used by
  the repository's own gates — and `tour --human`, which prints the Markdown
  account for a person instead of the envelope.

## Documentation gates

- Every CLI verb and long flag must appear in `docs/CAPABILITIES.md`
  `## CLI surface`, in both directions
  (`tests/test_docs_cli_surface.py`).
- Every verb must fail on a bare host with one machine-readable `error_code`
  and no traceback (`tests/test_bare_host.py`).

## Versioning and releases

- Single version source: `scripts/autonom_lib/__init__.py` `__version__`.
  The two plugin manifests must match it (`scripts/validate_plugin.py`), and
  the release workflow refuses a `v*` tag that disagrees
  (`.github/workflows/release.yml`).
- Releases are built by `scripts/build_release.sh` (tarball + `SHA256SUMS`)
  and published from tags; `CHANGELOG.md` carries the notes.
- Supported interpreter: Python >= 3.11 (`MIN_PYTHON` in `scripts/autonom.py`).
  CI tests 3.11 on Linux, on pull requests and on `main`; newer Pythons and
  the macOS-only tests run in the local gate (`scripts/run_checks.sh`) on a
  Mac. Raising it is a breaking change recorded here and in `CHANGELOG.md`. An older interpreter gets a
  `tool_missing` envelope (exit 2), never a traceback.
