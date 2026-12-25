"""Regressions for what a sweep of the verbs on live devices found.

Every case here reproduces a behaviour observed on a real emulator or
simulator with the fakes, so the fix is pinned without the hardware: an
argparse failure that was prose, a biometric control that had never worked,
typing that landed nowhere and passed, a companion registration that took
every idb verb down, and a handful of answers that were technically true and
practically useless.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts/autonom.py"
FAKE_ADB = ROOT / "tests/fakes/fake_adb.py"
FAKE_SIMCTL = ROOT / "tests/fakes/fake_simctl.py"
FAKE_IDB = ROOT / "tests/fakes/fake_idb.py"
UI_FIXTURE = ROOT / "tests/fixtures/ui_dump.xml"
UI_FOCUSED = ROOT / "tests/fixtures/ui_dump_focused.xml"
IOS_FIXTURE = ROOT / "tests/fixtures/idb_describe_all_sample.json"
IOS_TEXTFIELD = ROOT / "tests/fixtures/idb_describe_all_textfield.json"
PASS_FLOW = ROOT / "tests/fixtures/flows/contract_pass.yaml"
UDID = "AAAAAAAA-1111-2222-3333-BBBBBBBBBBBB"

sys.path.insert(0, str(ROOT / "scripts"))
from autonom_lib import errors, processes  # noqa: E402

try:
    from env_isolation import EnvSandboxMixin  # noqa: E402  (discover -s tests)
except ImportError:  # direct `python3 -m unittest tests.test_...` runs
    from tests.env_isolation import EnvSandboxMixin  # noqa: E402

try:
    from process_isolation import own_entries  # noqa: E402  (discover -s tests)
except ImportError:  # direct `python3 -m unittest tests.test_...` runs
    from tests.process_isolation import own_entries  # noqa: E402


class SweepBase(EnvSandboxMixin, unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.home = root / "home"
        self.state = root / "state.json"
        self.log = root / "log.jsonl"
        self.state.write_text("{}", encoding="utf-8")
        self.set_env(
            AUTONOM_FAKE_STATE=str(self.state),
            AUTONOM_FAKE_LOG=str(self.log),
            AUTONOM_HOME=str(self.home),
            AUTONOM_ADB=None, AUTONOM_SIMCTL=None, AUTONOM_IDB=None,
        )
        self.env = dict(os.environ)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def set_state(self, **kwargs) -> None:
        self.state.write_text(json.dumps(kwargs), encoding="utf-8")

    def argv_log(self, tool: str) -> list[list[str]]:
        if not self.log.exists():
            return []
        return [json.loads(line)["argv"]
                for line in self.log.read_text(encoding="utf-8").splitlines()
                if json.loads(line)["tool"] == tool]

    def run_raw(self, *argv: str) -> subprocess.CompletedProcess[str]:
        completed = subprocess.run(
            [sys.executable, str(CLI), *argv],
            capture_output=True, text=True, env=self.env, timeout=120, cwd=self.tmp.name,
        )
        self.assertNotIn("Traceback", completed.stdout + completed.stderr)
        return completed

    def run_cli(self, *argv: str) -> tuple[int, dict]:
        completed = self.run_raw(*argv)
        stream = completed.stdout if completed.returncode in (0, 1) else completed.stderr
        return completed.returncode, json.loads(stream)

    def android(self, *argv: str) -> tuple[int, dict]:
        return self.run_cli("--adb", str(FAKE_ADB), "--serial", "emulator-5554", *argv)

    def ios(self, *argv: str) -> tuple[int, dict]:
        return self.run_cli("--simctl", str(FAKE_SIMCTL), "--idb", str(FAKE_IDB),
                            "--udid", UDID, *argv)


class UsageErrorTests(SweepBase):
    def test_unknown_verb_is_a_json_envelope(self) -> None:
        code, payload = self.run_cli("bogus")
        self.assertEqual(code, 2)
        self.assertEqual(payload["error_code"], errors.USAGE_ERROR)
        self.assertIn("invalid choice", payload["error"])
        self.assertIn("usage:", payload["hint"].lower())

    def test_a_flag_the_verb_lacks_is_a_json_envelope(self) -> None:
        code, payload = self.run_cli("ui", "tap", "--text", "x", "--all")
        self.assertEqual(code, 2)
        self.assertEqual(payload["error_code"], errors.USAGE_ERROR)
        self.assertIn("--all", payload["error"])

    def test_an_option_shaped_value_is_a_json_envelope(self) -> None:
        """`session launch app --arg --es` — the real mistake from the sweep."""
        code, payload = self.run_cli("session", "launch", "com.example.app", "--arg", "--es")
        self.assertEqual(code, 2)
        self.assertEqual(payload["error_code"], errors.USAGE_ERROR)
        self.assertIn("--arg", payload["error"])


class CapabilitiesWithoutSessionTests(SweepBase):
    def test_explicit_target_needs_no_session(self) -> None:
        code, payload = self.android("capabilities")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["target_id"], "emulator-5554")
        self.assertIsNone(payload["session_id"])
        names = {item["name"]: item["state"] for item in payload["capabilities"]}
        self.assertEqual(names["ui.accessibility"], "available")
        self.assertEqual(names["network.capture"], "unavailable")


class TapAndTypeTests(SweepBase):
    def test_tap_with_nothing_to_tap_is_refused_by_name(self) -> None:
        self.set_state(ui_dump=str(UI_FIXTURE))
        code, payload = self.android("ui", "tap")
        self.assertEqual(code, 2)
        self.assertEqual(payload["error_code"], errors.SELECTOR_REQUIRED)
        dumps = [argv for argv in self.argv_log("adb") if "uiautomator" in argv]
        self.assertEqual(dumps, [], "refused before touching the device")

    def test_type_warns_when_nothing_has_focus(self) -> None:
        self.set_state(ui_dump=str(UI_FIXTURE))
        code, payload = self.android("ui", "type", "hello")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["typed"], "hello")
        self.assertEqual([w["code"] for w in payload["warnings"]], ["no_focused_field"])
        typed = [argv for argv in self.argv_log("adb") if argv[-3:-1] == ["input", "text"]]
        self.assertEqual(len(typed), 1, "the CLI still types; it just says what it saw")

    def test_type_names_the_focused_field(self) -> None:
        self.set_state(ui_dump=str(UI_FOCUSED))
        code, payload = self.android("ui", "type", "hello")
        self.assertEqual(code, 0, payload)
        self.assertNotIn("warnings", payload)
        self.assertEqual(payload["focused"]["resource_id"], "com.example.app:id/search")

    def test_ios_type_reports_focus_as_unverified_when_a_field_exists(self) -> None:
        """idb's dump has no focus attribute (checked on a Simulator), so iOS
        can only say whether a text field is on screen."""
        self.set_state(idb_describe_all=str(IOS_TEXTFIELD))
        code, payload = self.ios("ui", "type", "hello")
        self.assertEqual(code, 0, payload)
        self.assertNotIn("warnings", payload)
        self.assertEqual(payload["focused"]["role"], "textfield")
        self.assertEqual(payload["focus"], "unverified")
        self.set_state(idb_describe_all=str(IOS_FIXTURE))
        code, payload = self.ios("ui", "type", "hello")
        self.assertEqual([w["code"] for w in payload["warnings"]], ["no_focused_field"])

    def test_off_screen_tap_hint_is_per_platform(self) -> None:
        code, android = self.android("ui", "tap", "--x", "99999", "--y", "5")
        self.assertEqual(android["error_code"], errors.COORDINATE_SPACE_MISMATCH)
        self.assertIn("Android coordinates are pixels", android["hint"])
        self.set_state(idb_describe_all=str(IOS_FIXTURE))
        code, ios = self.ios("ui", "tap", "--x", "99999", "--y", "5")
        self.assertEqual(ios["error_code"], errors.COORDINATE_SPACE_MISMATCH)
        self.assertIn("points, not pixels", ios["hint"])


class IncompleteDumpTests(SweepBase):
    def test_a_mid_transition_dump_is_retried_once(self) -> None:
        self.set_state(ui_dump=str(UI_FIXTURE), ui_dump_incomplete=1)
        code, payload = self.android("ui", "tree")
        self.assertEqual(code, 0, payload)
        self.assertGreaterEqual(payload["count"], 4)
        dumps = [a for a in self.argv_log("adb") if "uiautomator" in a]
        self.assertEqual(len(dumps), 2)

    def test_a_dump_that_stays_incomplete_fails_by_name(self) -> None:
        self.set_state(ui_dump=str(UI_FIXTURE), ui_dump_incomplete=5)
        code, payload = self.android("ui", "tree")
        self.assertEqual(code, 2)
        self.assertEqual(payload["error_code"], errors.BACKEND_FAILED)
        self.assertIn("mid-transition", payload["error"])

    def test_a_bare_value_error_carries_a_code(self) -> None:
        """`ui tree --dump` on a truncated file used to answer without error_code."""
        broken = Path(self.tmp.name) / "half.xml"
        broken.write_text(UI_FIXTURE.read_text(encoding="utf-8")[:200], encoding="utf-8")
        code, payload = self.run_cli("ui", "tree", "--dump", str(broken))
        self.assertEqual(code, 2)
        self.assertEqual(payload["error_code"], errors.INVALID_VALUE)


class TreeTests(SweepBase):
    def test_max_nodes_says_it_truncated_and_names_the_screen(self) -> None:
        self.set_state(ui_dump=str(UI_FIXTURE))
        code, payload = self.android("ui", "tree", "--max-nodes", "3")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["count"], 3)
        self.assertTrue(payload["truncated"])
        self.assertEqual(payload["screen"], [1080, 1920])
        code, whole = self.android("ui", "tree")
        self.assertNotIn("truncated", whole)


class FileAndLocationTests(SweepBase):
    def test_run_as_refusal_is_an_error_not_a_file(self) -> None:
        self.set_state(run_as_refused="run-as: package not an application: com.android.settings")
        code, payload = self.android("file", "ls", "--app-id", "com.android.settings")
        self.assertEqual(code, 2)
        self.assertEqual(payload["error_code"], errors.APP_NOT_DEBUGGABLE)
        self.assertIn("debuggable", payload["hint"])
        code, pull = self.android("file", "pull", "files/x", "--app-id", "com.android.settings",
                                  "--out", str(Path(self.tmp.name) / "x"))
        self.assertEqual(pull["error_code"], errors.APP_NOT_DEBUGGABLE)

    def test_ios_system_app_without_a_data_container_is_named(self) -> None:
        """simctl prints the literal "(null)" with exit 0 for a system app; that
        used to become a Path that exists nowhere and an empty listing."""
        self.set_state(container="(null)", simctl_devices={"devices": {
            "com.apple.CoreSimulator.SimRuntime.iOS-26-0": [
                {"udid": UDID, "name": "iPhone 17 Pro", "state": "Booted", "isAvailable": True}]}})
        code, payload = self.ios("file", "ls", "--app-id", "com.apple.Preferences")
        self.assertEqual(code, 2)
        self.assertEqual(payload["error_code"], errors.APP_NOT_INSTALLED)
        self.assertIn("System apps", payload["hint"])

    def test_ios_missing_path_inside_a_real_container_is_named(self) -> None:
        container = Path(self.tmp.name) / "container"
        (container / "Documents").mkdir(parents=True)
        self.set_state(container=str(container))
        code, payload = self.ios("file", "ls", "--app-id", "com.example.app")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["entries"], ["Documents/"])
        code, payload = self.ios("file", "ls", "Library", "--app-id", "com.example.app")
        self.assertEqual(code, 2)
        self.assertEqual(payload["error_code"], errors.BODY_FILE_NOT_FOUND)

    def test_debuggable_app_lists_normally(self) -> None:
        code, payload = self.android("file", "ls", "--app-id", "com.example.app")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["entries"], ["files", "shared_prefs"])

    def test_location_set_states_its_delivery(self) -> None:
        code, payload = self.android("location", "set", "55.751244,37.618423")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["delivery"], "on_subscription")
        self.assertIn("location get", payload["note"])


class LifecycleAnswerTests(SweepBase):
    def test_record_stop_with_nothing_recording_invents_no_path(self) -> None:
        self.android("session", "start", "--app-id", "com.example.app")
        code, payload = self.android("record", "stop")
        self.assertEqual(code, 0, payload)
        self.assertFalse(payload["was_recording"])
        self.assertIsNone(payload["path"])
        self.assertEqual(payload["bytes"], 0)

    def test_shutdown_of_a_stopped_simulator_says_so(self) -> None:
        code, payload = self.ios("devices", "shutdown")
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload["stopped"])
        self.assertTrue(payload["already_stopped"])
        shutdowns = [argv for argv in self.argv_log("simctl") if argv[1:2] == ["shutdown"]]
        self.assertEqual(shutdowns, [], "no shutdown sent to a device that is down")
        self.ios("devices", "boot")
        code, payload = self.ios("devices", "shutdown")
        self.assertFalse(payload["already_stopped"])

    def test_mocked_is_a_bare_flag(self) -> None:
        completed = self.run_raw("network", "requests", "list", "--mocked")
        payload = json.loads(completed.stderr)
        self.assertNotEqual(payload["error_code"], errors.USAGE_ERROR)


class BiometricTests(SweepBase):
    def _device(self, name: str, device_type: str) -> None:
        self.set_state(simctl_devices={"devices": {
            "com.apple.CoreSimulator.SimRuntime.iOS-26-0": [
                {"udid": UDID, "name": name, "deviceTypeIdentifier": device_type,
                 "state": "Booted", "isAvailable": True}]}})

    def test_ios_biometric_posts_darwin_notifications(self) -> None:
        """The default fake device is an iPhone 17 Pro: a Face ID device, whose
        Simulator menu listens on the `pearl` names, not `fingerTouch`."""
        for action, expected in (
            ("enroll", ["-s", "com.apple.BiometricKit.enrollmentChanged", "1",
                        "-p", "com.apple.BiometricKit.enrollmentChanged"]),
            ("match", ["-p", "com.apple.BiometricKit_Sim.pearl.match"]),
            ("nonmatch", ["-p", "com.apple.BiometricKit_Sim.pearl.nomatch"]),
        ):
            with self.subTest(action=action):
                code, payload = self.ios("simulator", "biometric", action)
                self.assertEqual(code, 0, payload)
                # Enrollment is read back with `notifyutil -g`; a match is not.
                self.assertEqual(payload["verified"], action == "enroll", payload)
                argv = [call for call in self.argv_log("simctl") if "-p" in call][-1]
                self.assertEqual(argv[:4], ["simctl", "spawn", UDID, "notifyutil"])
                self.assertEqual(argv[4:], expected)
        code, payload = self.ios("simulator", "biometric", "wink")
        self.assertEqual(code, 2)
        self.assertEqual(payload["error_code"], errors.INVALID_SIMULATOR_ACTION)
        self.assertIn("match", payload["valid_actions"])

    def test_touch_id_devices_get_the_finger_touch_names(self) -> None:
        self._device("iPhone SE (3rd generation)",
                     "com.apple.CoreSimulator.SimDeviceType.iPhone-SE-3rd-generation")
        code, payload = self.ios("simulator", "biometric", "match")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["biometry"], "touch")
        self.assertEqual(self.argv_log("simctl")[-1][4:],
                         ["-p", "com.apple.BiometricKit_Sim.fingerTouch.match"])

    def test_an_unknown_device_type_gets_both_families(self) -> None:
        self._device("Custom Sim", "com.example.SimDeviceType.Unknown")
        code, payload = self.ios("simulator", "biometric", "nonmatch")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["biometry"], "unknown")
        posted = [argv[-1] for argv in self.argv_log("simctl") if "notifyutil" in argv]
        self.assertEqual(posted, ["com.apple.BiometricKit_Sim.pearl.nomatch",
                                  "com.apple.BiometricKit_Sim.fingerTouch.nomatch"])


class IdbCompanionRetryTests(SweepBase):
    def test_stale_companion_is_pruned_and_the_verb_retried_once(self) -> None:
        self.set_state(
            idb_describe_all=str(IOS_FIXTURE),
            idb_fail_until_pruned={"ui describe-all": [
                1, "Failed to connect to companion at address DomainSocketAddress(...): "
                   "[Errno 61] Connection refused"]},
            simctl_devices={"devices": {"com.apple.CoreSimulator.SimRuntime.iOS-26-0": [
                {"udid": UDID, "name": "iPhone 17 Pro", "state": "Booted", "isAvailable": True}]}},
        )
        code, payload = self.ios("ui", "tree")
        self.assertEqual(code, 0, payload)
        self.assertGreaterEqual(payload["count"], 3)
        idb = [argv[:2] for argv in self.argv_log("idb")]
        self.assertEqual(idb.count(["ui", "describe-all"]), 2)
        self.assertIn(["list-targets"], [argv[:1] for argv in self.argv_log("idb")])

    def test_a_companion_that_stays_down_fails_once_with_the_code(self) -> None:
        self.set_state(
            idb_fail={"ui describe-all": [1, "Failed to connect to companion: Connection refused"]},
            simctl_devices={"devices": {"com.apple.CoreSimulator.SimRuntime.iOS-26-0": [
                {"udid": UDID, "name": "iPhone 17 Pro", "state": "Booted", "isAvailable": True}]}},
        )
        code, payload = self.ios("ui", "tree")
        self.assertEqual(code, 2)
        self.assertEqual(payload["error_code"], errors.IDB_COMPANION_UNAVAILABLE)
        idb = [argv[:2] for argv in self.argv_log("idb")]
        self.assertEqual(idb.count(["ui", "describe-all"]), 2, "exactly one retry")


class DoctorForeignProxyTests(SweepBase):
    def test_emulator_routed_through_another_sessions_live_proxy_is_named(self) -> None:
        network = self.home / "sessions" / "s_old" / "network"
        network.mkdir(parents=True)
        (network / "proxy.json").write_text(json.dumps({"pid": os.getpid(), "port": 8080}),
                                            encoding="utf-8")
        processes.register("proxy", os.getpid(), port=8080, session_id="s_old",
                           artifacts_dir=str(network))
        self.set_state(devices=[["emulator-5554", "device", ""]],
                       settings={"http_proxy": "10.0.2.2:8080"})
        code, report = self.run_cli("doctor", "--adb", str(FAKE_ADB))
        self.assertEqual(code, 0)
        warning = next(w for w in report["warnings"]
                       if w["code"] == "device_attached_to_foreign_proxy")
        self.assertEqual(warning["target_id"], "emulator-5554")
        self.assertEqual(warning["session_id"], "s_old")
        self.assertIn("network detach", warning["hint"])

    def test_an_owned_live_proxy_is_not_also_an_orphan(self) -> None:
        """One process, one answer: a proxy whose session directory and
        proxy.json are intact is `foreign` (live, not ours), never an orphan —
        doctor used to say both when no session was current."""
        network = self.home / "sessions" / "s_old" / "network"
        network.mkdir(parents=True)
        (network / "proxy.json").write_text(json.dumps({"pid": os.getpid(), "port": 8080}),
                                            encoding="utf-8")
        processes.register("proxy", os.getpid(), port=8080, session_id="s_old",
                           artifacts_dir=str(network))
        self.set_state(devices=[], settings={"http_proxy": ":0"})
        code, report = self.run_cli("doctor", "--adb", str(FAKE_ADB))
        self.assertEqual(code, 0)
        # discovery is machine-wide: another test's proxy is not an orphan here
        self.assertEqual([o for o in own_entries(report["orphans"], self.home)
                          if o["kind"] == "proxy"], [])
        self.assertIn("foreign_proxy_running", [w["code"] for w in report["warnings"]])

    def test_no_proxy_setting_means_no_warning(self) -> None:
        self.set_state(devices=[["emulator-5554", "device", ""]], settings={"http_proxy": ":0"})
        code, report = self.run_cli("doctor", "--adb", str(FAKE_ADB))
        self.assertNotIn("device_attached_to_foreign_proxy",
                         [w["code"] for w in report["warnings"]])


class FlowSweepTests(SweepBase):
    def _flow(self, name: str, body: str) -> Path:
        path = Path(self.tmp.name) / name
        path.write_text("schema: autonom.dev/flow/v1\nappId: com.example.app\n"
                        f"name: {name}\n---\n{body}", encoding="utf-8")
        return path

    def test_dry_run_lists_what_it_would_run(self) -> None:
        self.set_state(ui_dump=str(UI_FIXTURE))
        self.android("session", "start", "--app-id", "com.example.app")
        code, payload = self.android("flow", "run", str(PASS_FLOW), "--dry-run")
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload["dry_run"])
        self.assertEqual(payload["steps"], [])
        self.assertTrue(payload["planned"])
        self.assertEqual(payload["planned"][0]["index"], 1)
        self.assertIn("command", payload["planned"][0])

    def test_input_text_refuses_to_type_into_nothing(self) -> None:
        self.set_state(ui_dump=str(UI_FIXTURE))
        self.android("session", "start", "--app-id", "com.example.app")
        flow = self._flow("type.yaml", "- inputText:\n    value: hello\n    timeoutMs: 300\n")
        code, payload = self.android("flow", "run", str(flow))
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["failure"]["error_code"], errors.FLOW_NO_FOCUSED_FIELD)
        self.assertEqual(payload["failure"]["failure_class"], "test_failure")
        typed = [argv for argv in self.argv_log("adb") if argv[-3:-1] == ["input", "text"]]
        self.assertEqual(typed, [], "nothing may be typed when nothing has focus")

    def test_input_text_types_once_a_field_has_focus(self) -> None:
        self.set_state(ui_dump=str(UI_FOCUSED))
        self.android("session", "start", "--app-id", "com.example.app")
        flow = self._flow("type.yaml", "- inputText:\n    value: hello\n")
        code, payload = self.android("flow", "run", str(flow))
        self.assertEqual(code, 0, payload)
        typed = [argv for argv in self.argv_log("adb") if argv[-3:-1] == ["input", "text"]]
        self.assertEqual(len(typed), 1)

    def test_ios_input_text_needs_a_field_on_screen(self) -> None:
        booted = {"devices": {"com.apple.CoreSimulator.SimRuntime.iOS-26-0": [
            {"udid": UDID, "name": "iPhone 17 Pro", "state": "Booted", "isAvailable": True}]}}
        self.set_state(idb_describe_all=str(IOS_FIXTURE), simctl_devices=booted)
        self.ios("session", "start", "--app-id", "com.example.app")
        flow = Path(self.tmp.name) / "ios_type.yaml"
        flow.write_text("schema: autonom.dev/flow/v1\nappId: com.example.app\nname: t\n---\n"
                        "- inputText:\n    value: hello\n    timeoutMs: 300\n", encoding="utf-8")
        code, payload = self.ios("flow", "run", str(flow))
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["failure"]["error_code"], errors.FLOW_NO_FOCUSED_FIELD)
        self.set_state(idb_describe_all=str(IOS_TEXTFIELD), simctl_devices=booted)
        code, payload = self.ios("flow", "run", str(flow))
        self.assertEqual(code, 0, payload)
        typed = [argv for argv in self.argv_log("idb") if argv[:2] == ["ui", "text"]]
        self.assertEqual(len(typed), 1)

    def test_require_focus_false_opts_out(self) -> None:
        self.set_state(ui_dump=str(UI_FIXTURE))
        self.android("session", "start", "--app-id", "com.example.app")
        flow = self._flow("type.yaml", "- inputText:\n    value: hello\n    requireFocus: false\n")
        code, payload = self.android("flow", "run", str(flow))
        self.assertEqual(code, 0, payload)

    def test_failure_messages_show_resolved_env_values(self) -> None:
        self.set_state(ui_dump=str(UI_FIXTURE))
        self.android("session", "start", "--app-id", "com.example.app")
        flow = Path(self.tmp.name) / "env.yaml"
        flow.write_text("schema: autonom.dev/flow/v1\nappId: com.example.app\nname: env\n"
                        "env:\n  QUERY: nope\n---\n- assertVisible:\n    selector:\n"
                        "      text: ${QUERY}\n    timeoutMs: 300\n", encoding="utf-8")
        code, payload = self.android("flow", "run", str(flow), "--env", "QUERY=bluetooth")
        self.assertEqual(code, 1, payload)
        self.assertIn("bluetooth", payload["failure"]["error"])
        self.assertNotIn("${QUERY}", payload["failure"]["error"])
        self.assertIn("autonom ui find --text bluetooth --mode contains --all",
                      payload["repair"]["commands"])

    def test_secrets_stay_unresolved_in_messages(self) -> None:
        self.set_state(ui_dump=str(UI_FIXTURE))
        self.android("session", "start", "--app-id", "com.example.app")
        flow = self._flow("secret.yaml", "- assertVisible:\n    selector:\n"
                          "      text: ${PIN}\n    timeoutMs: 300\n")
        self.env["PIN"] = "123456"
        code, payload = self.android("flow", "run", str(flow), "--secret", "PIN")
        self.assertEqual(code, 1, payload)
        self.assertNotIn("123456", json.dumps(payload))


class CpuinfoTests(unittest.TestCase):
    def test_signed_percentages_are_parsed(self) -> None:
        """` +0% 12772/com.example.sampleapp` is what an API-37 emulator prints for a
        process new to the sampling window; it read as "no line for the app"."""
        from autonom_lib.metrics import meminfo
        text = ("CPU usage from 421923ms to 121917ms ago:\n"
                "  9.6% 449/android.hardware.graphics.composer3-service.ranchu: 0.5% user\n"
                " +0% 12772/com.example.sampleapp: 0% user + 0% kernel\n"
                " +1.5% 3982/com.android.settings: 1% user + 0.5% kernel / faults: 3 minor\n")
        self.assertEqual(meminfo.parse_cpuinfo(text, "com.example.sampleapp"), 0.0)
        self.assertEqual(meminfo.parse_cpuinfo(text, "com.android.settings"), 1.5)
        self.assertIsNone(meminfo.parse_cpuinfo(text, "com.android.settings.dev"))


class FreshLaunchTests(SweepBase):
    def _flow(self, body: str, name: str = "f.yaml") -> Path:
        path = Path(self.tmp.name) / name
        path.write_text("schema: autonom.dev/flow/v1\nappId: com.example.app\nname: t\n---\n"
                        + body, encoding="utf-8")
        return path

    def test_launch_app_clears_the_task_by_default(self) -> None:
        self.set_state(ui_dump=str(UI_FIXTURE))
        self.android("session", "start", "--app-id", "com.example.app")
        code, payload = self.android("flow", "run", str(self._flow("- launchApp\n")))
        self.assertEqual(code, 0, payload)
        starts = [a for a in self.argv_log("adb") if "0x10008000" in a]
        self.assertEqual(len(starts), 1)
        self.assertIn("com.example.app/.MainActivity", starts[0])
        self.assertNotIn("--activity-new-task", starts[0], "not an am option")
        self.assertEqual([a for a in self.argv_log("adb") if "monkey" in a], [])

    def test_resume_true_brings_the_task_back_without_clearing_it(self) -> None:
        """`resume: true` starts the launcher activity with the launcher's own
        flags (NEW_TASK | RESET_TASK_IF_NEEDED): no CLEAR_TASK, and no monkey,
        whose rotation freeze/thaw undid a pinned orientation."""
        self.set_state(ui_dump=str(UI_FIXTURE))
        self.android("session", "start", "--app-id", "com.example.app")
        code, payload = self.android("flow", "run",
                                     str(self._flow("- launchApp:\n    resume: true\n")))
        self.assertEqual(code, 0, payload)
        self.assertEqual(len([a for a in self.argv_log("adb") if "0x10200000" in a]), 1)
        self.assertEqual([a for a in self.argv_log("adb") if "monkey" in a], [])
        self.assertEqual([a for a in self.argv_log("adb") if "0x10008000" in a], [])

    def test_no_launcher_activity_falls_back_to_resume(self) -> None:
        self.set_state(ui_dump=str(UI_FIXTURE), no_launcher=["com.example.app"])
        self.android("session", "start", "--app-id", "com.example.app")
        code, payload = self.android("flow", "run", str(self._flow("- launchApp\n")))
        self.assertEqual(code, 0, payload)
        self.assertEqual(len([a for a in self.argv_log("adb") if "monkey" in a]), 1)

    def test_ios_launch_app_terminates_first(self) -> None:
        booted = {"devices": {"com.apple.CoreSimulator.SimRuntime.iOS-26-0": [
            {"udid": UDID, "name": "iPhone 17 Pro", "state": "Booted", "isAvailable": True}]}}
        self.set_state(idb_describe_all=str(IOS_FIXTURE), simctl_devices=booted)
        self.ios("session", "start", "--app-id", "com.example.app")
        code, payload = self.ios("flow", "run", str(self._flow("- launchApp\n")))
        self.assertEqual(code, 0, payload)
        verbs = [a[1] for a in self.argv_log("simctl") if a[1:2] in (["terminate"], ["launch"])]
        self.assertEqual(verbs[-2:], ["terminate", "launch"])

    def test_session_launch_fresh_flag(self) -> None:
        code, payload = self.android("session", "launch", "com.example.app", "--fresh")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["mode"], "fresh")
        self.assertEqual(payload["component"], "com.example.app/.MainActivity")
        code, payload = self.android("session", "launch", "com.example.app")
        self.assertEqual(payload["mode"], "resume")


class TeachApproveRunTests(SweepBase):
    def test_run_performs_the_replays_and_approves(self) -> None:
        self.set_state(ui_dump=str(UI_FIXTURE))
        self.android("session", "start", "--app-id", "com.example.app")
        flow = Path(self.tmp.name) / "taught.yaml"
        flow.write_text("schema: autonom.dev/flow/v1\nid: flow_deep_taught\n"
                        "appId: com.example.app\nname: taught\n---\n"
                        "- assertVisible:\n    selector:\n      text: Settings\n",
                        encoding="utf-8")
        code, payload = self.android("teach", "approve", str(flow), "--minimum-runs", "2")
        self.assertEqual(code, 2)
        self.assertEqual(payload["error_code"], errors.TEACH_APPROVAL_BLOCKED)
        code, payload = self.android("teach", "approve", str(flow), "--minimum-runs", "2", "--run")
        self.assertEqual(code, 0, payload)
        self.assertEqual([r["status"] for r in payload["replays"]], ["passed", "passed"])
        self.assertEqual(len(payload["clean_replays"]), 2)
        self.assertTrue(Path(payload["receipt"]).exists())

    def test_run_stops_at_the_first_failed_replay(self) -> None:
        self.set_state(ui_dump=str(UI_FIXTURE))
        self.android("session", "start", "--app-id", "com.example.app")
        flow = Path(self.tmp.name) / "broken.yaml"
        flow.write_text("schema: autonom.dev/flow/v1\nid: flow_deep_broken\n"
                        "appId: com.example.app\nname: broken\n---\n"
                        "- assertVisible:\n    selector:\n      text: Nope\n    timeoutMs: 200\n",
                        encoding="utf-8")
        code, payload = self.android("teach", "approve", str(flow), "--minimum-runs", "3", "--run")
        self.assertEqual(code, 2)
        self.assertEqual(payload["error_code"], errors.TEACH_APPROVAL_BLOCKED)
        self.assertEqual(len(payload["replays"]), 1)
        self.assertEqual(payload["failure"]["error_code"], errors.FLOW_ASSERTION_TIMEOUT)


class MaestroExportTests(SweepBase):
    def test_timed_visibility_assertion_exports_as_extended_wait(self) -> None:
        flow = Path(self.tmp.name) / "wait.yaml"
        flow.write_text("schema: autonom.dev/flow/v1\nappId: com.example.app\nname: w\n---\n"
                        "- assertVisible:\n    selector:\n      text: Settings\n    timeoutMs: 8000\n"
                        "- assertNotVisible:\n    selector:\n      id: spinner\n    timeoutMs: 3000\n",
                        encoding="utf-8")
        out = Path(self.tmp.name) / "wait.maestro.yaml"
        code, payload = self.run_cli("flow", "export", str(flow), "--format", "maestro",
                                     "--out", str(out))
        self.assertEqual(code, 0, payload)
        text = out.read_text(encoding="utf-8")
        self.assertIn("- extendedWaitUntil:", text)
        self.assertIn("    visible:", text)
        self.assertIn("    notVisible:", text)
        self.assertIn("    timeout: 8000", text)
        self.assertIn("    timeout: 3000", text)

    def test_timed_tap_exports_as_a_wait_then_the_tap(self) -> None:
        flow = Path(self.tmp.name) / "tap.yaml"
        flow.write_text("schema: autonom.dev/flow/v1\nappId: com.example.app\nname: t\n---\n"
                        "- tapOn:\n    selector:\n      text: Go\n    timeoutMs: 8000\n",
                        encoding="utf-8")
        out = Path(self.tmp.name) / "tap.m.yaml"
        code, payload = self.run_cli("flow", "export", str(flow), "--format", "maestro",
                                     "--out", str(out))
        self.assertEqual(code, 0, payload)
        self.assertIn("    timeout: 8000\n- tapOn:\n", out.read_text(encoding="utf-8"))


class LocationDeliveryTests(SweepBase):
    def test_get_reports_requested_versus_delivered(self) -> None:
        self.android("session", "start", "--app-id", "com.example.app")
        self.android("location", "set", "48.8566,2.3522")  # Paris; the fake reports Moscow
        code, payload = self.android("location", "get")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["requested"]["latitude"], 48.8566)
        self.assertFalse(payload["delivered"])
        self.assertIn("subscribes", payload["note"])
        self.android("location", "set", "55.751244,37.618423")  # what the fake reports
        code, payload = self.android("location", "get")
        self.assertTrue(payload["delivered"])
        self.assertNotIn("note", payload)

    def test_get_without_a_request_is_unannotated(self) -> None:
        code, payload = self.android("location", "get")
        self.assertEqual(code, 0, payload)
        self.assertNotIn("requested", payload)


class TraceHintTests(SweepBase):
    def test_simulator_only_instrument_names_the_real_fix(self) -> None:
        self.set_state(
            xctrace=True,
            xctrace_fail="Run issues were detected: * [Error] Hitches is not supported on this platform.",
            simctl_devices={"devices": {"com.apple.CoreSimulator.SimRuntime.iOS-26-0": [
                {"udid": UDID, "name": "iPhone 17 Pro", "state": "Booted", "isAvailable": True}]}},
        )
        code, payload = self.ios("metrics", "trace", "--preset", "hitches", "--duration", "1",
                                 "--app-id", "com.example.app",
                                 "--out", str(Path(self.tmp.name) / "trace"))
        self.assertEqual(code, 2, payload)
        self.assertEqual(payload["error_code"], errors.TRACE_FAILED)
        self.assertIn("physical device", payload["hint"])


if __name__ == "__main__":
    unittest.main()

class FingerprintReadinessTests(unittest.TestCase):
    def setUp(self):
        from autonom_lib.platform import Target
        self.target = Target("android", "emulator-5554", "/fake/adb", {})

    def run_touch(self, count, operation, finger=7, action="match"):
        from unittest.mock import patch
        from autonom_lib import simulator
        dump = json.dumps({"prints": [{"id": 10, "count": count}, {"id": 0, "count": 5}]}) + "\nCurrent operation: " + operation
        calls = []
        def adb(target, args):
            calls.append(args)
            return "10" if args == ["shell", "am", "get-current-user"] else dump if args == ["shell", "dumpsys", "fingerprint"] else "OK"
        with patch.object(simulator, "_adb", side_effect=adb):
            try:
                return simulator.apply(self.target, "biometric", action, {"finger_id": finger}), calls
            except errors.AutonomError as exc:
                return exc, calls

    def test_unenrolled_current_user_is_not_masked_by_another_user(self):
        result, calls = self.run_touch(0, "null")
        self.assertIsInstance(result, errors.AutonomError)
        self.assertIn("No fingerprints", str(result))
        self.assertFalse(any("emu" in call for call in calls))

    def test_enrollment_accepts_touches_before_any_fingerprint_is_saved(self):
        result, calls = self.run_touch(0, "[FingerprintEnrollClient]")
        self.assertFalse(result["verified"])
        self.assertEqual(calls[-1], ["emu", "finger", "touch", "7"])

    def test_idle_authentication_is_refused(self):
        result, calls = self.run_touch(1, "null")
        self.assertIsInstance(result, errors.AutonomError)
        self.assertIn("No fingerprint authentication", str(result))
        self.assertFalse(any("emu" in call for call in calls))

    def test_authentication_accepts_configured_id_but_does_not_claim_success(self):
        result, calls = self.run_touch(1, "[FingerprintAuthenticationClient]")
        self.assertFalse(result["verified"])
        self.assertEqual(calls[-1][-1], "7")

    def test_invalid_id_is_rejected_before_any_device_call(self):
        result, calls = self.run_touch(1, "null", "1;bad")
        self.assertIsInstance(result, errors.AutonomError)
        self.assertEqual(calls, [])

    def test_nonmatch_uses_the_separate_unenrolled_id(self):
        result, calls = self.run_touch(1, "[FingerprintAuthenticationClient]", 2147483647, "nonmatch")
        self.assertEqual(result["action"], "nonmatch")
        self.assertFalse(result["verified"])
        self.assertEqual(calls[-1], ["emu", "finger", "touch", "2147483647"])

    def test_nonmatch_cannot_accidentally_enroll_the_failure_id(self):
        result, calls = self.run_touch(0, "[FingerprintEnrollClient]", 2147483647, "nonmatch")
        self.assertIsInstance(result, errors.AutonomError)
        self.assertFalse(any("emu" in call for call in calls))

    def test_nonmatch_refuses_an_unknown_operation(self):
        result, calls = self.run_touch(1, "[UnknownClient]", 2147483647, "nonmatch")
        self.assertIsInstance(result, errors.AutonomError)
        self.assertFalse(any("emu" in call for call in calls))
