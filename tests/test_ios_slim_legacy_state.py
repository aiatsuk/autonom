"""`simulator slim` on simulators that an earlier version of Autonom slimmed, and
what else does not depend on what the catalog lists.

A state file written by a released version may name services, categories and
features that the present catalog no longer has, and services that are protected
now. Such a record is still Autonom's: `restore` undoes it, `apply` and
`devices boot --slim` put the service back and end the record, `enable` and
`disable` keep it, `verify` and `show` count it.

No id of the catalog is written here. The tests take the smallest category
without a core service, so they hold for any catalog. Every device call goes to
the fake `simctl`; stores and state files are temporary.
"""
from __future__ import annotations

import json
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
FAKE_SIMCTL = ROOT / "tests/fakes/fake_simctl.py"
UDID = "AAAAAAAA-1111-2222-3333-BBBBBBBBBBBB"
RUNTIME = "com.apple.CoreSimulator.SimRuntime.iOS-26-0"

sys.path.insert(0, str(ROOT / "scripts"))
from autonom_lib import errors, ios_simctl, ios_slim, simulator_slim  # noqa: E402
from autonom_lib.platform import IOS, Target  # noqa: E402

try:
    from env_isolation import EnvSandboxMixin  # noqa: E402  (discover -s tests)
except ImportError:  # direct `python3 -m unittest tests.test_...` runs
    from tests.env_isolation import EnvSandboxMixin  # noqa: E402

# A category that `apply` may switch off as a whole, and its services.
CATEGORY = min((item for item in ios_slim.CATEGORY_BY_ID
                if ios_slim.category_labels(item)
                and not ios_slim.category_labels(item) & ios_slim.CORE_KEEP.keys()),
               key=lambda item: (len(ios_slim.category_labels(item)), item))
KNOWN = sorted(ios_slim.category_labels(CATEGORY))
OTHER = min(ios_slim.CATALOG_LABELS - ios_slim.CORE_KEEP.keys() - set(KNOWN))

# Services of an earlier catalog, by what the store held before Autonom.
GONE = "com.example.autonom.gone"              # no entry
GONE_FALSE = "com.example.autonom.gone-false"  # an explicit false
NOW_PROTECTED = min(ios_slim.PROTECTED_LABELS)  # no entry
RETIRED = sorted([GONE, GONE_FALSE, NOW_PROTECTED])
# What the store holds of them once they are back.
RETIRED_BACK = {GONE_FALSE: False}
FOREIGN = {"com.example.foreign.off": True, "com.example.foreign.on": False,
           "com.example.foreign.text": "kept"}


class LegacyBase(EnvSandboxMixin, unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.fake_state = self.root / "state.json"
        self.fake_state.write_text("{}", encoding="utf-8")
        self.log = self.root / "log.jsonl"
        self.set_env(AUTONOM_FAKE_STATE=str(self.fake_state), AUTONOM_FAKE_LOG=str(self.log),
                     AUTONOM_HOME=str(self.root / "home"),
                     AUTONOM_SIMDEVICE_TMP_ROOT=str(self.root / "var-tmp"))
        self.target = Target(IOS, UDID, str(FAKE_SIMCTL), {"udid": UDID})

    def patch_fake(self, **values) -> None:
        state = json.loads(self.fake_state.read_text(encoding="utf-8"))
        self.fake_state.write_text(json.dumps({**state, **values}), encoding="utf-8")

    def set_device(self, state: str) -> None:
        self.patch_fake(simctl_devices={"devices": {RUNTIME: [
            {"udid": UDID, "name": "iPhone", "state": state, "isAvailable": True}]}})

    def boot(self, disabled=(), loaded=(), system=()) -> None:
        """A booted simulator, as if it had been booted with ``disabled``."""
        self.set_device("Booted")
        self.patch_fake(launchd={UDID: {
            "disabled": dict.fromkeys(disabled, True), "loaded": list(loaded),
            "system": list(system)}})

    def running_overrides(self) -> set[str]:
        launchd = json.loads(self.fake_state.read_text(encoding="utf-8"))["launchd"][UDID]
        return {label for label, value in launchd["disabled"].items() if value}

    def calls(self) -> list[list[str]]:
        if not self.log.exists():
            return []
        return [json.loads(line)["argv"]
                for line in self.log.read_text(encoding="utf-8").splitlines()]

    def launchctl(self, *verbs: str) -> list[list[str]]:
        return [argv[4:] for argv in self.calls()
                if argv[1:2] == ["spawn"] and argv[3:4] == ["launchctl"] and argv[4] in verbs]

    def write_store(self, entries: dict) -> None:
        path = ios_slim.store_path(UDID)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(plistlib.dumps(entries))

    def store(self) -> dict:
        return ios_slim.read_store(UDID)

    def slim(self, action: str, **values) -> dict:
        return simulator_slim.run(self.target, action, values)

    def slim_error(self, action: str, **values) -> errors.AutonomError:
        with self.assertRaises(errors.AutonomError) as caught:
            self.slim(action, **values)
        self.assertTrue(caught.exception.hint)
        return caught.exception

    def slimmed_by_an_earlier_version(self, *, booted: bool = False, **changes) -> dict:
        """A simulator with an earlier version's state file and the store it left."""
        off = sorted([*KNOWN, *RETIRED])
        state = {
            "schema": ios_slim.STATE_SCHEMA, "udid": UDID, "status": "applied",
            "profile": {"schema": ios_slim.PROFILE_SCHEMA, "preset": "stock",
                        "need": ["a-feature-that-is-gone"], "enable": [],
                        "disable": [CATEGORY, "a-category-that-is-gone"], "keep": []},
            "disabled": off,
            "previous": {**dict.fromkeys([*KNOWN, *RETIRED]), **RETIRED_BACK},
            "written": dict.fromkeys(off, True),
            "live": {"enabled": [], "disabled": []},
            "applied_at": "2026-01-02T03:04:05Z",
            **changes,
        }
        state = {key: value for key, value in state.items() if value is not ...}
        path = ios_slim.state_path(UDID)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state), encoding="utf-8")
        self.write_store({**dict.fromkeys(off, True), **FOREIGN})
        if booted:
            self.boot(disabled=[*off, "com.example.foreign.off"])
        return state

    def assert_retired_records_kept(self) -> None:
        state = ios_slim.read_state(UDID)
        self.assertIsNotNone(state)
        self.assertEqual({label: state["previous"][label] for label in RETIRED},
                         {**dict.fromkeys(RETIRED), **RETIRED_BACK})
        self.assertEqual({label: self.store()[label] for label in RETIRED},
                         dict.fromkeys(RETIRED, True))


class RestoreTests(LegacyBase):
    def test_every_recorded_service_gets_its_entry_back(self) -> None:
        self.slimmed_by_an_earlier_version()
        result = self.slim("restore")
        self.assertEqual(self.store(), {**FOREIGN, **RETIRED_BACK})
        self.assertEqual((result["restored"], result["skipped_changed"]),
                         (len(KNOWN) + len(RETIRED), []))
        self.assertFalse(ios_slim.state_path(UDID).exists())

    def test_a_state_file_without_the_later_fields_is_enough(self) -> None:
        self.slimmed_by_an_earlier_version(written=..., live=..., status=...)
        self.slim("restore")
        self.assertEqual(self.store(), {**FOREIGN, **RETIRED_BACK})

    def test_a_reboot_is_read_back_for_them_too(self) -> None:
        self.slimmed_by_an_earlier_version(booted=True)
        result = self.slim("restore", reboot=True)
        self.assertEqual((result["rebooted"], result["fallback"], result["verification"]),
                         (True, False, "read_back"))
        self.assertEqual(self.running_overrides(), {"com.example.foreign.off"})

    def test_a_runtime_that_ignores_the_store_gets_them_one_by_one(self) -> None:
        self.slimmed_by_an_earlier_version(booted=True)
        self.patch_fake(slim_store_ignored=True)
        result = self.slim("restore", reboot=True)
        self.assertEqual((result["fallback"], result["fallback_labels"]),
                         (True, sorted([*KNOWN, *RETIRED])))
        self.assertEqual(self.running_overrides(), {"com.example.foreign.off"})

    def test_one_that_was_changed_since_is_left_alone(self) -> None:
        self.slimmed_by_an_earlier_version()
        self.write_store({**self.store(), GONE: False})
        result = self.slim("restore")
        self.assertEqual(result["skipped_changed"], [GONE])
        self.assertEqual(self.store(), {**FOREIGN, **RETIRED_BACK, GONE: False})

    def test_all_includes_them_and_nothing_foreign(self) -> None:
        self.slimmed_by_an_earlier_version()
        self.write_store({**self.store(), OTHER: True})
        self.slim("restore", all=True)
        self.assertEqual(self.store(), {**FOREIGN, **RETIRED_BACK, OTHER: False})


class ApplyTests(LegacyBase):
    """`apply` leaves the simulator as the profile says, whatever an earlier
    version switched off."""

    SAME = {"preset": "stock", "disable": CATEGORY}  # what the state file asks for too

    def assert_exactly_the_profile(self) -> None:
        """Store, record and `verify` agree, and nothing of the earlier catalog
        is left in the record."""
        self.assertEqual(self.store(), {**FOREIGN, **RETIRED_BACK, **dict.fromkeys(KNOWN, True)})
        state = ios_slim.read_state(UDID)
        self.assertEqual((state["disabled"], sorted(state["previous"])), (KNOWN, KNOWN))
        self.assertEqual(ios_slim.recorded_outside_catalog(state), frozenset())
        checked = self.slim("verify")
        self.assertEqual((checked["ok"], checked["expected_disabled"]), (True, len(KNOWN)))
        self.assertNotIn("outside_catalog", self.slim("show")["state_file"])

    def test_they_get_their_entry_back_and_leave_the_record(self) -> None:
        self.slimmed_by_an_earlier_version()
        result = self.slim("apply", details=True, **self.SAME)
        self.assertEqual((result["changed"], result["disabled_now"], result["enabled_now"]),
                         (len(RETIRED), 0, len(RETIRED)))
        self.assertEqual((result["disabled_labels"], result["enabled_labels"]), ([], RETIRED))
        self.assertEqual(result["verification"], "store_written")
        self.assert_exactly_the_profile()
        again = self.slim("apply", **self.SAME)
        self.assertEqual((again["changed"], again["verification"]), (0, "store_matches"))

    def test_stock_leaves_nothing_behind(self) -> None:
        self.slimmed_by_an_earlier_version()
        result = self.slim("apply", preset="stock")
        self.assertEqual(result["enabled_now"], len(KNOWN) + len(RETIRED))
        self.assertEqual(self.store(), {**FOREIGN, **RETIRED_BACK})
        self.assertFalse(ios_slim.state_path(UDID).exists())

    def test_a_booted_simulator_with_one_of_them_off_is_not_as_asked(self) -> None:
        # the services of the catalog match, so only the earlier ones are wrong
        self.slimmed_by_an_earlier_version(booted=True)
        files = (ios_slim.store_path(UDID), ios_slim.state_path(UDID))
        before = [path.read_bytes() for path in files]
        error = self.slim_error("apply", **self.SAME)
        self.assertEqual(error.code, errors.SIMULATOR_MUST_BE_SHUTDOWN)
        self.assertIn("reboot=true", error.hint)
        self.assertEqual([path.read_bytes() for path in files], before)

    def test_one_that_is_off_only_in_the_store_is_not_as_asked_either(self) -> None:
        # it runs now, but the next boot would switch it off
        self.slimmed_by_an_earlier_version()
        self.boot(disabled=[*KNOWN, "com.example.foreign.off"])
        self.assertEqual(self.slim_error("apply", **self.SAME).code,
                         errors.SIMULATOR_MUST_BE_SHUTDOWN)
        result = self.slim("apply", reboot=True, **self.SAME)
        self.assertEqual((result["enabled_now"], result["verified"]), (len(RETIRED), True))
        self.assert_exactly_the_profile()

    def test_a_reboot_brings_them_back_and_reads_that_back(self) -> None:
        self.slimmed_by_an_earlier_version(booted=True)
        result = self.slim("apply", reboot=True, **self.SAME)
        self.assertEqual((result["changed"], result["fallback"], result["verification"]),
                         (len(RETIRED), False, "read_back"))
        self.assertEqual(self.running_overrides(), {*KNOWN, "com.example.foreign.off"})
        self.assert_exactly_the_profile()
        again = self.slim("apply", **self.SAME)
        self.assertEqual((again["changed"], again["rebooted"]), (0, False))

    def test_a_runtime_that_ignores_the_store_gets_them_one_by_one(self) -> None:
        self.slimmed_by_an_earlier_version(booted=True)
        self.patch_fake(slim_store_ignored=True)
        result = self.slim("apply", reboot=True, **self.SAME)
        self.assertEqual((result["fallback"], result["fallback_labels"]), (True, RETIRED))
        self.assertEqual(self.running_overrides(), {*KNOWN, "com.example.foreign.off"})
        self.assertEqual(self.launchctl("disable"), [], "a protected service only goes on")

    def test_one_that_will_not_come_back_is_named(self) -> None:
        self.slimmed_by_an_earlier_version(booted=True)
        self.patch_fake(slim_store_ignored=True, launchctl_ignored=True)
        error = self.slim_error("apply", reboot=True, **self.SAME)
        self.assertEqual((error.code, error.extra["extra"], error.extra["missing"]),
                         (errors.SLIM_NOT_PERSISTED, RETIRED, []))

    def test_one_that_was_changed_since_is_left_alone_and_forgotten(self) -> None:
        for booted in (False, True):
            with self.subTest(booted=booted):
                self.slimmed_by_an_earlier_version()
                self.write_store({**self.store(), GONE: "odd"})
                if booted:
                    self.boot(disabled=[*KNOWN, *RETIRED])
                self.slim("apply", **self.SAME, **({"reboot": True} if booted else {}))
                self.assertEqual(self.store()[GONE], "odd")
                self.assertNotIn(GONE, ios_slim.read_state(UDID)["previous"])
                self.assertTrue(self.slim("verify")["ok"])

    def test_one_that_was_off_before_autonom_is_off_again(self) -> None:
        # an earlier version switched it on for its profile: that is undone too
        for booted in (False, True):
            with self.subTest(booted=booted):
                self.slimmed_by_an_earlier_version(
                    disabled=KNOWN, previous={**dict.fromkeys(KNOWN), GONE: True},
                    written={**dict.fromkeys(KNOWN, True), GONE: False})
                self.write_store({**FOREIGN, **dict.fromkeys(KNOWN, True), GONE: False})
                if booted:
                    self.boot(disabled=KNOWN)
                result = self.slim("apply", reboot=booted, details=True, **self.SAME)
                self.assertEqual((result["disabled_labels"], result["enabled_labels"]),
                                 ([GONE], []))
                self.assertIs(self.store()[GONE], True)
                self.assertNotIn(GONE, ios_slim.read_state(UDID)["previous"])
                self.assertTrue(self.slim("verify")["ok"])
                if booted:
                    self.assertEqual(result["verification"], "read_back")
                    self.assertIn(GONE, self.running_overrides())

    def test_an_entry_that_switches_nothing_off_needs_no_reboot(self) -> None:
        # the service is on, only an explicit false is left of the earlier version
        self.slimmed_by_an_earlier_version(
            disabled=KNOWN, previous=dict.fromkeys([*KNOWN, GONE]),
            written={**dict.fromkeys(KNOWN, True), GONE: False})
        entries = {**FOREIGN, **dict.fromkeys(KNOWN, True), GONE: False}
        self.write_store(entries)
        self.boot(disabled=KNOWN)
        result = self.slim("apply", **self.SAME)
        self.assertEqual((result["changed"], result["rebooted"], result["verified"]),
                         (0, False, True))
        # the leftover goes without a reboot too, and `verify` has nothing more to ask for
        self.assertEqual(result["store_updated"], 1)
        self.assertEqual(self.store(), {**FOREIGN, **dict.fromkeys(KNOWN, True)})
        self.assertNotIn(GONE, ios_slim.read_state(UDID)["previous"])
        verdict = self.slim("verify")
        self.assertTrue(verdict["ok"])
        self.assertNotIn("note", verdict)
        self.assertEqual(self.slim("apply", **self.SAME)["store_updated"], 0)

    def test_an_apply_that_changes_nothing_forgets_one_changed_since(self) -> None:
        self.slimmed_by_an_earlier_version()
        self.write_store({**FOREIGN, **dict.fromkeys(KNOWN, True), **dict.fromkeys(RETIRED, "odd")})
        self.boot(disabled=KNOWN)
        self.assertFalse(self.slim("verify")["ok"], "they are recorded as off")
        self.assertEqual(self.slim("apply", **self.SAME)["changed"], 0)
        self.assertEqual(sorted(ios_slim.read_state(UDID)["previous"]), KNOWN)
        self.assertTrue(self.slim("verify")["ok"])

    def test_a_retired_service_that_only_launchd_still_has_off_needs_the_reboot(self) -> None:
        self.slimmed_by_an_earlier_version()
        self.boot(disabled=[*KNOWN, GONE])
        ios_slim.store_path(UDID).unlink()
        self.assertEqual(self.slim_error("apply", **self.SAME).code,
                         errors.SIMULATOR_MUST_BE_SHUTDOWN)
        self.assertIn(GONE, ios_slim.read_state(UDID)["previous"])
        self.assertTrue(self.slim("apply", **self.SAME, reboot="true")["verified"])
        self.assertNotIn(GONE, self.running_overrides())
        self.assertNotIn(GONE, ios_slim.read_state(UDID)["previous"])

    def test_a_failed_state_write_leaves_store_and_record_as_they_were(self) -> None:
        self.slimmed_by_an_earlier_version()
        with mock.patch.object(ios_slim, "write_state", side_effect=OSError(28, "No space")):
            error = self.slim_error("apply", **self.SAME)
        self.assertIs(error.extra["store_reverted"], True)
        self.assert_retired_records_kept()

    def test_restore_after_it_undoes_the_rest(self) -> None:
        self.slimmed_by_an_earlier_version()
        self.slim("apply", **self.SAME)
        self.assertEqual(self.slim("restore")["restored"], len(KNOWN))
        self.assertEqual(self.store(), {**FOREIGN, **RETIRED_BACK})


class BootSlimTests(LegacyBase):
    """`devices boot --slim` and `session start --slim` share this function."""

    def test_a_shut_down_simulator_starts_with_them_on(self) -> None:
        self.slimmed_by_an_earlier_version()
        booted, block = simulator_slim.boot(self.target, "optimized")
        wanted = ios_slim.resolve({"preset": "optimized"})
        self.assertTrue(booted)
        self.assertEqual(self.running_overrides(), {*wanted, "com.example.foreign.off"})
        self.assertEqual((block["state"], block["verification"]), ("slim", "read_back"))
        self.assertEqual(block["changed"], len(wanted ^ set(KNOWN)) + len(RETIRED))
        self.assertEqual(ios_slim.recorded_outside_catalog(ios_slim.read_state(UDID)),
                         frozenset())
        self.assertTrue(self.slim("verify")["ok"])

    def test_a_booted_one_with_them_off_does_not_match(self) -> None:
        wanted = ios_slim.resolve({"preset": "minimal"})
        self.slimmed_by_an_earlier_version()
        self.write_store(dict.fromkeys([*wanted, *RETIRED], True))
        self.boot(disabled=[*wanted, *RETIRED])
        with self.assertRaises(errors.AutonomError) as caught:
            simulator_slim.boot(self.target, "minimal")
        error = caught.exception
        self.assertEqual((error.code, error.extra["to_disable"], error.extra["to_enable"]),
                         (errors.SIMULATOR_MUST_BE_SHUTDOWN, 0, len(RETIRED)))
        self.assert_retired_records_kept()


class LiveTests(LegacyBase):
    def test_live_changes_keep_them(self) -> None:
        self.slimmed_by_an_earlier_version(booted=True)
        self.slim("enable", ids=CATEGORY)
        self.assert_retired_records_kept()
        self.slim("disable", ids=OTHER)
        self.assert_retired_records_kept()
        self.assertEqual({label: self.store()[label] for label in FOREIGN}, FOREIGN)

    def test_they_cannot_be_named(self) -> None:
        self.slimmed_by_an_earlier_version(booted=True)
        for action in ("enable", "disable"):
            with self.subTest(action=action):
                error = self.slim_error(action, ids=GONE)
                self.assertEqual((error.code, error.extra["item"]),
                                 (errors.SLIM_PROFILE_INVALID, GONE))
        self.assertEqual(self.calls(), [])


class ReportTests(LegacyBase):
    def test_verify_expects_them(self) -> None:
        for booted in (False, True):
            with self.subTest(booted=booted):
                state = self.slimmed_by_an_earlier_version(booted=booted)
                result = self.slim("verify")
                self.assertTrue(result["ok"], result)
                self.assertEqual(result["profile"], state["profile"], "reported as it is")
                self.assertEqual(result["expected_disabled"], len(KNOWN) + len(RETIRED))

    def test_verify_names_one_that_is_on_again(self) -> None:
        self.slimmed_by_an_earlier_version()
        entries = self.store()
        del entries[GONE]
        self.write_store(entries)
        result = self.slim("verify")
        self.assertEqual((result["ok"], result["missing"], result["extra"]), (False, [GONE], []))

    def test_verify_against_settings_leaves_them_out(self) -> None:
        self.slimmed_by_an_earlier_version()
        self.assertTrue(self.slim("verify", preset="stock", disable=CATEGORY)["ok"])

    def test_show_names_them(self) -> None:
        state = self.slimmed_by_an_earlier_version()
        shown = self.slim("show")
        self.assertEqual((shown["state"], shown["disabled"]), ("slim", len(KNOWN)))
        self.assertEqual(shown["state_file"]["profile"], state["profile"])
        self.assertEqual(shown["state_file"]["outside_catalog"], RETIRED)

    def test_show_mentions_nothing_when_there_are_none(self) -> None:
        self.slim("apply", preset="stock", disable=CATEGORY)
        self.assertNotIn("outside_catalog", self.slim("show")["state_file"])


class BooleanTests(LegacyBase):
    """A boolean that is none stops the command before it touches anything."""

    CASES = (
        ("apply", {"reboot": "true", "details": "perhaps"}, "details"),
        ("apply", {"reboot": "perhaps"}, "reboot"),
        ("restore", {"reboot": "true", "details": "perhaps"}, "details"),
        ("restore", {"reboot": "true", "all": "perhaps"}, "all"),
        ("restore", {"reboot": "perhaps"}, "reboot"),
        ("disable", {"ids": CATEGORY, "force": "perhaps"}, "force"),
        ("suggest", {"app": "/nonexistent/Some.app", "overwrite": "perhaps"}, "overwrite"),
    )

    def test_it_is_refused_before_the_first_device_call(self) -> None:
        self.slimmed_by_an_earlier_version(booted=True)
        store = ios_slim.store_path(UDID).read_bytes()
        state = ios_slim.state_path(UDID).read_bytes()
        for action, values, key in self.CASES:
            with self.subTest(action=action, key=key):
                error = self.slim_error(action, **values)
                self.assertEqual(error.code, errors.FLOW_COMMAND_INVALID)
                self.assertIn(key, error.message)
        self.assertEqual(self.calls(), [])
        self.assertEqual(ios_slim.store_path(UDID).read_bytes(), store)
        self.assertEqual(ios_slim.state_path(UDID).read_bytes(), state)


class LaunchdDomainTests(LegacyBase):
    """Services live in the user's domain or in `system`, and launchctl finds a
    system service only there."""

    def job(self, label: str, *, file_name: str | None = None, system: bool = False) -> Path:
        folder = self.root / "RuntimeRoot/System/Library/LaunchDaemons"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{file_name or label}.plist"
        path.write_bytes(plistlib.dumps({
            "Label": label, **({"LimitLoadToSessionType": "System"} if system else {})}))
        self.patch_fake(runtime_root=str(self.root / "RuntimeRoot"))
        return path

    def test_disable_stops_a_service_where_it_is_loaded(self) -> None:
        first, second = KNOWN[0], OTHER
        self.boot(loaded=[first, second], system=[second])
        result = self.slim("disable", ids=f"{first},{second}")
        self.assertEqual((result["stopped"], result["still_running"]),
                         (sorted([first, second]), []))
        self.assertCountEqual(self.launchctl("bootout"), [
            ["bootout", f"user/foreground/{first}"], ["bootout", f"system/{second}"]])

    def test_enable_loads_a_service_where_its_job_file_belongs(self) -> None:
        first, second = KNOWN[0], OTHER
        self.boot(disabled=[first, second], loaded=["com.example.a", "com.example.b"],
                  system=["com.example.b"])
        paths = {first: self.job(first, file_name="com.example.another-name"),
                 second: self.job(second, system=True)}
        result = self.slim("enable", ids=f"{first},{second}")
        self.assertEqual((result["started"], result["not_started"]),
                         (sorted([first, second]), []))
        self.assertCountEqual(self.launchctl("bootstrap"), [
            ["bootstrap", "user/foreground", str(paths[first])],
            ["bootstrap", "system", str(paths[second])]])

    def test_the_helpers_agree_on_label_and_domain(self) -> None:
        tool = str(FAKE_SIMCTL)
        self.boot(loaded=["com.example.a", "com.example.b"], system=["com.example.b"])
        self.assertEqual(ios_simctl.launchd_services(tool, UDID).domains, {
            "com.example.a": ios_simctl.LAUNCHD_USER, "com.example.b": ios_simctl.LAUNCHD_SYSTEM})
        self.assertFalse(ios_simctl.launchd_load(tool, UDID, ios_simctl.LaunchdJob(
            self.job("com.example.c", system=True), ios_simctl.LAUNCHD_USER)))
        job = ios_simctl.launchd_jobs(tool, UDID)["com.example.c"]
        self.assertEqual(job.domain, ios_simctl.LAUNCHD_SYSTEM)
        self.assertTrue(ios_simctl.launchd_load(tool, UDID, job))
        self.assertTrue(ios_simctl.launchd_load(tool, UDID, job), "loaded already")

    def test_foreign_entries_survive_launchds_own_writing(self) -> None:
        # launchd rewrites the store on every override and drops numbers
        self.write_store({**FOREIGN, "com.example.foreign.number": 7})
        self.boot(disabled=["com.example.foreign.off"], loaded=KNOWN)
        self.slim("disable", ids=CATEGORY)
        self.assertEqual({label: value for label, value in self.store().items()
                          if label not in KNOWN},
                         {**FOREIGN, "com.example.foreign.number": 7})


if __name__ == "__main__":
    unittest.main()
