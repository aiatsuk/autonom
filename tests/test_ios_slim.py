"""`simulator slim`: switching iOS Simulator background services off.

Hermetic: every device call goes to the fake `simctl`, and the launchd
override store lives under a temporary `AUTONOM_SIMDEVICE_TMP_ROOT`, so no
real simulator and no real `/private/var/tmp` store is touched. What is
asserted is the argv that was dispatched and the files that were written.
"""
from __future__ import annotations

import itertools
import json
import os
import plistlib
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts/autonom.py"
FAKE_ADB = ROOT / "tests/fakes/fake_adb.py"
FAKE_SIMCTL = ROOT / "tests/fakes/fake_simctl.py"
UDID = "AAAAAAAA-1111-2222-3333-BBBBBBBBBBBB"
RUNTIME = "com.apple.CoreSimulator.SimRuntime.iOS-26-0"

sys.path.insert(0, str(ROOT / "scripts"))
from autonom_lib import errors, ios_simctl, ios_slim, simulator_slim  # noqa: E402
from autonom_lib import ios_slim_catalog as catalog  # noqa: E402
from autonom_lib.platform import ANDROID, IOS, Target  # noqa: E402

try:
    from env_isolation import EnvSandboxMixin  # noqa: E402  (discover -s tests)
except ImportError:  # direct `python3 -m unittest tests.test_...` runs
    from tests.env_isolation import EnvSandboxMixin  # noqa: E402

HOME = sorted(ios_slim.category_labels("home"))
SEARCH = sorted(ios_slim.category_labels("search"))
PURCHASES = sorted(ios_slim.category_labels("purchases"))  # `optimized` leaves these on
SMALL = {"preset": "stock", "disable": "home"}  # three labels: fast to drive
TOTAL = len(ios_slim.CATALOG_LABELS)


# --- pure logic ---------------------------------------------------------------------


class ResolveTests(unittest.TestCase):
    def resolve(self, **settings) -> frozenset[str]:
        return ios_slim.resolve(ios_slim.validate_profile(settings))

    def test_presets_in_order(self) -> None:
        self.assertEqual(list(ios_slim.PRESETS), ["stock", "optimized", "minimal"])
        self.assertEqual(ios_slim.DEFAULT_PRESET, "optimized")
        self.assertEqual(self.resolve(), self.resolve(preset="optimized"))

    def test_stock_disables_nothing(self) -> None:
        self.assertEqual(self.resolve(preset="stock"), frozenset())

    def test_optimized_disables_its_categories_and_leaves_the_others_whole(self) -> None:
        disabled = self.resolve(preset="optimized")
        # what USAGE.md promises an ordinary app keeps
        on = {"purchases", "links-and-sign-in", "push", "personal-data", "sharing", "files"}
        self.assertLessEqual(on, set(ios_slim.CATEGORY_BY_ID))
        for category_id in ios_slim.CATEGORY_BY_ID:
            with self.subTest(category=category_id):
                labels = ios_slim.category_labels(category_id)
                self.assertEqual(labels & disabled,
                                 frozenset() if category_id in on else labels)

    def test_minimal_disables_everything_but_the_core(self) -> None:
        self.assertEqual(self.resolve(preset="minimal"),
                         ios_slim.CATALOG_LABELS - set(ios_slim.CORE_KEEP))

    def test_core_keep_is_on_under_every_combination_of_disable(self) -> None:
        ids = list(ios_slim.CATEGORY_BY_ID)
        with_core = [item for item in ids
                     if ios_slim.category_labels(item) & set(ios_slim.CORE_KEEP)]
        self.assertTrue(with_core)
        combos = [(), tuple(ids), *((item,) for item in ids),
                  *itertools.combinations(with_core, 2)]
        for preset in ("optimized", "minimal"):
            for combo in combos:
                with self.subTest(preset=preset, disable=combo):
                    disabled = self.resolve(preset=preset, disable=list(combo))
                    self.assertFalse(disabled & set(ios_slim.CORE_KEEP))

    def test_stock_with_an_explicit_disable_is_fully_manual(self) -> None:
        for category, feature, core in (("push", "push-notifications", "com.apple.apsd"),
                                        ("links-and-sign-in", "universal-links", "com.apple.swcd"),
                                        ("personal-data", "photos", "com.apple.assetsd")):
            with self.subTest(category=category):
                disabled = self.resolve(preset="stock", disable=category)
                self.assertEqual(disabled, ios_slim.category_labels(category))
                self.assertIn(core, disabled)
                self.assertNotIn(core, self.resolve(preset="stock", disable=category,
                                                    need=feature))

    def test_need_enable_and_keep_win_over_disabling(self) -> None:
        health = ios_slim.feature_labels("healthkit")
        self.assertTrue(health)
        self.assertLessEqual(health, self.resolve(preset="minimal"))
        self.assertFalse(self.resolve(preset="minimal", need="healthkit") & health)
        self.assertFalse(self.resolve(preset="minimal", enable="search")
                         & ios_slim.category_labels("search"))
        self.assertNotIn("com.apple.cloudd",
                         self.resolve(preset="minimal", keep="com.apple.cloudd"))
        self.assertIn("com.apple.cloudd", self.resolve(preset="minimal"))
        for keeping in ({"enable": "wallet"}, {"need": "passkit"},
                        {"keep": "com.apple.passd"}):
            with self.subTest(keeping=keeping):
                self.assertNotIn("com.apple.passd",
                                 self.resolve(preset="stock", disable="wallet", **keeping))
        self.assertIn("com.apple.passd", self.resolve(preset="stock", disable="wallet"))

    def test_disable_adds_to_a_preset(self) -> None:
        self.assertEqual(self.resolve(preset="optimized", disable="purchases"),
                         self.resolve(preset="optimized") | set(PURCHASES))

    def test_nothing_outside_the_catalog_is_ever_resolved(self) -> None:
        ids = list(ios_slim.CATEGORY_BY_ID)
        for preset in ios_slim.PRESETS:
            for disable in ([], ids, ids[:5]):
                for need in ([], list(ios_slim.FEATURE_BY_ID)):
                    with self.subTest(preset=preset, disable=len(disable), need=len(need)):
                        disabled = self.resolve(preset=preset, disable=disable, need=need)
                        self.assertLessEqual(disabled, ios_slim.CATALOG_LABELS)
                        self.assertFalse(disabled & ios_slim.PROTECTED_LABELS)

    def test_resolve_ids_takes_categories_features_and_labels(self) -> None:
        labels, named, protected = ios_slim.resolve_ids(
            ["home", "weatherkit", "com.apple.cloudd"])
        self.assertLessEqual(set(HOME), labels)
        self.assertIn("com.apple.cloudd", labels)
        self.assertEqual(named, ["com.apple.cloudd"])
        # the `weatherkit` feature covers a service that is never disabled
        self.assertEqual(protected, ["com.apple.geod"])
        self.assertIn("com.apple.weatherd", labels)
        self.assertNotIn("com.apple.geod", labels)
        # and `mapkit` has no other
        self.assertEqual(ios_slim.resolve_ids(["mapkit"]),
                         (frozenset(), [], ["com.apple.geod", "com.apple.navd"]))
        for bad in ("nope", "com.apple.not.in.catalog", "com.apple.SpringBoard",
                    *catalog.PROTECTED):
            with self.subTest(bad=bad), self.assertRaises(errors.AutonomError) as caught:
                ios_slim.resolve_ids([bad])
            self.assertEqual(caught.exception.code, errors.SLIM_PROFILE_INVALID)
            self.assertEqual(caught.exception.extra["item"], bad)


class ProfileTests(EnvSandboxMixin, unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def assert_invalid(self, raw, item: str, **kwargs) -> errors.AutonomError:
        with self.assertRaises(errors.AutonomError) as caught:
            ios_slim.validate_profile(raw, **kwargs)
        error = caught.exception
        self.assertEqual(error.code, errors.SLIM_PROFILE_INVALID)
        self.assertTrue(error.hint)
        self.assertEqual(error.extra["item"], item)
        self.assertIn(item, error.message)
        return error

    def test_each_bad_field_is_named(self) -> None:
        self.assert_invalid({"presets": "optimized"}, "presets")
        self.assert_invalid({"schema": "autonom.slim-profile/v2"}, "autonom.slim-profile/v2")
        self.assert_invalid({"preset": "tiny"}, "tiny")
        self.assert_invalid({"need": ["in-app-purchase", "teleport"]}, "teleport")
        self.assert_invalid({"enable": "search,nope"}, "nope")
        self.assert_invalid({"disable": ["icloud-data", "cloud"]}, "cloud")
        self.assert_invalid({"keep": ["com.apple.unknownd"]}, "com.apple.unknownd")
        # a label that is never disabled is outside the catalog too
        self.assert_invalid({"keep": ["com.apple.SpringBoard"]}, "com.apple.SpringBoard")
        for label in catalog.PROTECTED:
            self.assert_invalid({"keep": [label]}, label)
        # a category id is not a feature id, and the other way round
        self.assert_invalid({"need": ["purchases"]}, "purchases")
        self.assert_invalid({"enable": ["in-app-purchase"]}, "in-app-purchase")

    def test_ids_of_an_earlier_catalog_are_refused_and_the_hint_says_where_to_look(self) -> None:
        path = self.root / "profile.json"
        for field, item in (("need", "storekit"), ("enable", "store"), ("disable", "mdm"),
                            ("keep", "com.example.autonom.gone")):
            with self.subTest(field=field):
                path.write_text(json.dumps({"schema": ios_slim.PROFILE_SCHEMA, field: [item]}),
                                encoding="utf-8")
                with self.assertRaises(errors.AutonomError) as caught:
                    ios_slim.load_profile(path)
                error = caught.exception
                self.assertEqual((error.code, error.extra["field"], error.extra["item"]),
                                 (errors.SLIM_PROFILE_INVALID, field, item))
                self.assertIn("simulator slim presets", error.hint)

    def test_wrong_types_are_refused(self) -> None:
        for raw in ({"need": 3}, {"enable": [1]}, {"name": 5}, {"description": ["x"]}):
            with self.subTest(raw=raw), self.assertRaises(errors.AutonomError) as caught:
                ios_slim.validate_profile(raw)
            self.assertEqual(caught.exception.code, errors.SLIM_PROFILE_INVALID)
            self.assertTrue(caught.exception.hint)
        with self.assertRaises(errors.AutonomError) as caught:
            ios_slim.validate_profile(["optimized"])
        self.assertEqual(caught.exception.code, errors.SLIM_PROFILE_INVALID)

    def test_defaults_and_comma_lists(self) -> None:
        profile = ios_slim.validate_profile({"need": " photos , healthkit,photos ", "keep": ""})
        self.assertEqual(profile, {"schema": ios_slim.PROFILE_SCHEMA, "preset": "optimized",
                                   "need": ["photos", "healthkit"], "enable": [],
                                   "disable": [], "keep": []})

    def test_profile_file_round_trip_keeps_every_field_the_resolver_reads(self) -> None:
        raw = {"schema": "autonom.slim-profile/v1", "preset": "minimal",
               "need": ["in-app-purchase", "healthkit"], "enable": ["search"],
               "disable": ["icloud-data"], "keep": ["com.apple.cloudd"],
               "name": "checkout", "description": "for pay tests"}
        path = self.root / "profile.json"
        path.write_text(json.dumps(raw), encoding="utf-8")
        loaded = ios_slim.load_profile(path)
        self.assertEqual(loaded, raw)
        self.assertEqual(ios_slim.resolve(loaded), ios_slim.resolve(raw))
        # every setting changes the result, so a dropped field would show
        for field in ("need", "enable", "keep"):
            with self.subTest(field=field):
                without = {key: value for key, value in raw.items() if key != field}
                self.assertNotEqual(ios_slim.resolve(without), ios_slim.resolve(loaded))
        self.assertNotEqual(ios_slim.resolve({**raw, "preset": "stock"}),
                            ios_slim.resolve(loaded))
        with_disable = {"preset": "optimized", "disable": ["purchases"]}
        self.assertNotEqual(ios_slim.resolve(with_disable),
                            ios_slim.resolve({"preset": "optimized"}))
        # and through the values of the control
        self.assertEqual(ios_slim.profile_from_values({"profile": str(path)}), raw)

    def test_profile_file_errors(self) -> None:
        missing = self.root / "none.json"
        broken = self.root / "broken.json"
        broken.write_text("{not json", encoding="utf-8")
        bare = self.root / "bare.json"
        bare.write_text(json.dumps({"preset": "minimal"}), encoding="utf-8")
        for path in (missing, broken, bare):
            with self.subTest(path=path.name), self.assertRaises(errors.AutonomError) as caught:
                ios_slim.load_profile(path)
            self.assertEqual(caught.exception.code, errors.SLIM_PROFILE_INVALID)
            self.assertTrue(caught.exception.hint)

    def test_profile_is_exclusive_with_the_other_settings(self) -> None:
        with self.assertRaises(errors.AutonomError) as caught:
            ios_slim.profile_from_values({"profile": "x.json", "preset": "minimal"})
        self.assertEqual(caught.exception.code, errors.SLIM_PROFILE_INVALID)
        self.assertEqual(caught.exception.extra["item"], "preset")

    def test_values_without_settings_are_the_default_preset(self) -> None:
        self.assertFalse(ios_slim.has_settings({"reboot": "true"}))
        self.assertTrue(ios_slim.has_settings({"keep": "com.apple.cloudd"}))
        self.assertEqual(ios_slim.profile_from_values({"reboot": "true"})["preset"], "optimized")


class ParserTests(unittest.TestCase):
    def test_empty_and_garbage_output(self) -> None:
        for text in ("", "\n\n", None, "disabled services = {\n}\n", "no quotes => disabled",
                     '"unterminated => disabled', '"com.apple.x" disabled'):
            with self.subTest(text=text):
                self.assertEqual(ios_slim.parse_print_disabled(text), frozenset())

    def test_mixed_spellings_and_odd_whitespace(self) -> None:
        text = ('\tdisabled services = {\n'
                '\t\t"com.apple.a" => disabled\n'
                '"com.apple.b"=>true\n'
                '   "com.apple.c"   =>    enabled   \n'
                '\t"com.apple.d" => false\n'
                '\t\t"com.apple.e"\t=>\tdisabled\r\n'
                '\t\t"com.apple.f" => Disabled,\n'
                '\t\t"com.apple.g" => disabledness\n'  # the whole word counts
                '\t\t"com.apple.h" => trueish\n'
                '\t}\n')
        self.assertEqual(ios_slim.parse_print_disabled(text),
                         {"com.apple.a", "com.apple.b", "com.apple.e", "com.apple.f"})

    def test_delta_compare_and_summary_are_scoped_to_the_catalog(self) -> None:
        current = {HOME[0], "com.example.foreign"}
        to_disable, to_enable = ios_slim.delta(current, {HOME[1], "com.example.other"})
        self.assertEqual((to_disable, to_enable), ([HOME[1]], [HOME[0]]))
        self.assertEqual(ios_slim.compare(current, {HOME[0]}),
                         {"ok": True, "missing": [], "extra": []})
        self.assertEqual(ios_slim.compare(current, {HOME[1]}),
                         {"ok": False, "missing": [HOME[1]], "extra": [HOME[0]]})
        self.assertEqual(ios_slim.summarize({"com.example.foreign"})["state"], "stock")
        partial = ios_slim.summarize({HOME[0]})
        self.assertEqual((partial["state"], partial["disabled"], partial["total"]),
                         ("partial", 1, TOTAL))
        self.assertIn("home", partial["categories"]["partial"])
        whole = ios_slim.summarize(set(HOME), expected=set(HOME))
        self.assertEqual(whole["state"], "slim")
        self.assertIn("home", whole["categories"]["off"])
        preset = ios_slim.summarize(ios_slim.resolve({"preset": "minimal"}))
        self.assertEqual((preset["state"], preset["matches_preset"]), ("slim", "minimal"))

    def test_runtime_gate(self) -> None:
        prefix = "com.apple.CoreSimulator.SimRuntime."
        cases = {"iOS-18-5": True, "iOS-18-6": True, "iOS-26-0": True, "iOS-27-2": True,
                 "iOS-18-4": False, "iOS-18-3-1": False, "iOS-17-5": False, "iOS-19": True,
                 "tvOS-18-5": True, "watchOS-11-5": True, "watchOS-11-4": False,
                 "xrOS-2-5": True, "xrOS-2-4": False, "macOS-15-0": False, "garbage": False}
        for name, expected in cases.items():
            with self.subTest(runtime=name):
                self.assertEqual(ios_slim.persistent_supported(prefix + name), expected)
        self.assertFalse(ios_slim.persistent_supported(None))
        self.assertFalse(ios_slim.persistent_supported(""))


# --- store and device ------------------------------------------------------------------


class SlimBase(EnvSandboxMixin, unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.root = root
        self.state = root / "state.json"
        self.log = root / "log.jsonl"
        self.tmp_root = root / "var-tmp"
        self.state.write_text("{}", encoding="utf-8")
        self.set_env(
            AUTONOM_FAKE_STATE=str(self.state),
            AUTONOM_FAKE_LOG=str(self.log),
            AUTONOM_HOME=str(root / "home"),
            AUTONOM_SIMDEVICE_TMP_ROOT=str(self.tmp_root),
        )
        self.env = dict(os.environ)
        self.target = Target(IOS, UDID, str(FAKE_SIMCTL), {"udid": UDID})

    # fake state -------------------------------------------------------------------
    def fake(self) -> dict:
        return json.loads(self.state.read_text(encoding="utf-8"))

    def patch_fake(self, **kwargs) -> None:
        self.state.write_text(json.dumps({**self.fake(), **kwargs}), encoding="utf-8")

    def set_device(self, state: str = "Booted", runtime: str = RUNTIME) -> None:
        self.patch_fake(simctl_devices={"devices": {runtime: [
            {"udid": UDID, "name": "iPhone 17 Pro", "state": state, "isAvailable": True}]}})

    def device_state(self) -> str:
        devices = self.fake().get("simctl_devices")
        if not devices:
            return "Shutdown"
        return next(iter(devices["devices"].values()))[0]["state"]

    def launchd_disabled(self) -> set[str]:
        entries = ((self.fake().get("launchd") or {}).get(UDID) or {}).get("disabled", {})
        return {label for label, value in entries.items() if value}

    def set_launchd(self, disabled=(), loaded=()) -> None:
        self.patch_fake(launchd={UDID: {"disabled": {label: True for label in disabled},
                                        "loaded": list(loaded)}})

    def runtime_root(self, *labels: str) -> Path:
        root = self.root / "RuntimeRoot"
        daemons = root / "System/Library/LaunchDaemons"
        agents = root / "System/Library/LaunchAgents"
        daemons.mkdir(parents=True)
        agents.mkdir(parents=True)
        for index, label in enumerate(labels):
            with ((agents if index % 2 else daemons) / f"{label}.plist").open("wb") as handle:
                plistlib.dump({"Label": label}, handle)
        self.patch_fake(runtime_root=str(root))
        return root

    def calls(self) -> list[list[str]]:
        if not self.log.exists():
            return []
        return [json.loads(line)["argv"]
                for line in self.log.read_text(encoding="utf-8").splitlines()]

    def lifecycle(self) -> list[str]:
        return [argv[1] for argv in self.calls() if argv[1:2] in (["shutdown"], ["bootstatus"])]

    def launchctl_calls(self, *verbs: str) -> list[list[str]]:
        return [argv[4:] for argv in self.calls()
                if argv[1:2] == ["spawn"] and argv[3:4] == ["launchctl"]
                and (not verbs or argv[4] in verbs)]

    # store / state file -------------------------------------------------------------
    def store_path(self) -> Path:
        return self.tmp_root / f"com.apple.CoreSimulator.SimDevice.{UDID}" / "disabled.plist"

    def write_store(self, entries: dict) -> None:
        self.store_path().parent.mkdir(parents=True, exist_ok=True)
        with self.store_path().open("wb") as handle:
            plistlib.dump(entries, handle, fmt=plistlib.FMT_XML)

    def store(self) -> dict:
        if not self.store_path().exists():
            return {}
        with self.store_path().open("rb") as handle:
            return plistlib.load(handle)

    def state_file(self) -> Path:
        return self.root / "home" / "simulator-slim" / f"{UDID}.json"

    def saved(self) -> dict:
        return json.loads(self.state_file().read_text(encoding="utf-8"))

    # running ----------------------------------------------------------------------------
    def slim(self, action: str, **values) -> dict:
        return simulator_slim.run(self.target, action, values)

    def slim_error(self, action: str, **values) -> errors.AutonomError:
        with self.assertRaises(errors.AutonomError) as caught:
            self.slim(action, **values)
        error = caught.exception
        self.assertTrue(error.code and error.message and error.hint, error.as_dict())
        return error

    def run_cli(self, *argv: str) -> tuple[int, dict]:
        completed = subprocess.run(
            [sys.executable, str(CLI), *argv],
            capture_output=True, text=True, env=self.env, timeout=120,
        )
        self.assertNotIn("Traceback", completed.stdout + completed.stderr)
        stream = completed.stderr if completed.returncode == 2 else completed.stdout
        return completed.returncode, json.loads(stream)

    def ios(self, *argv: str) -> tuple[int, dict]:
        return self.run_cli("--simctl", str(FAKE_SIMCTL), "--udid", UDID,
                            "simulator", "slim", *argv)


class StoreTests(SlimBase):
    def test_missing_store_is_nothing_disabled(self) -> None:
        self.assertEqual(ios_slim.read_store(UDID), {})
        self.assertEqual(ios_slim.store_path(UDID), self.store_path())

    def test_write_creates_the_directory_and_an_xml_plist(self) -> None:
        entries = ios_slim.merged_entries({}, disable=[HOME[1], HOME[0]], enable=[HOME[2]])
        path = ios_slim.write_store(UDID, entries)
        self.assertEqual(path, self.store_path())
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o644)
        self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
        text = path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("<?xml"))
        self.assertLess(text.index(HOME[0]), text.index(HOME[1]), "sorted keys")
        self.assertEqual(self.store(), {HOME[0]: True, HOME[1]: True, HOME[2]: False})
        self.assertEqual([item.name for item in path.parent.iterdir()], ["disabled.plist"],
                         "no temp file is left behind")

    def test_merge_keeps_foreign_entries_value_for_value(self) -> None:
        foreign = {"com.apple.runtime.own": False, "com.example.disabled": True,
                   "com.example.text": "kept", "com.example.number": 7}
        self.write_store({**foreign, HOME[0]: False})
        entries = ios_slim.read_store(UDID)
        merged = ios_slim.merged_entries(entries, disable=[HOME[0]], enable=[HOME[1]],
                                         restore={HOME[2]: None})
        ios_slim.write_store(UDID, merged)
        stored = self.store()
        for label, value in foreign.items():
            self.assertEqual(stored[label], value)
            self.assertIs(type(stored[label]), type(value))
        self.assertEqual({label: stored[label] for label in HOME[:2]},
                         {HOME[0]: True, HOME[1]: False})
        self.assertNotIn(HOME[2], stored)
        self.assertEqual(ios_slim.disabled_in(stored), {"com.example.disabled", HOME[0]})

    def test_a_label_outside_the_catalog_is_never_written(self) -> None:
        for kwargs in ({"disable": ["com.example.foreign"]},
                       {"enable": ["com.apple.SpringBoard"]},
                       {"restore": {min(catalog.PROTECTED): None}}):
            with self.subTest(kwargs=kwargs), self.assertRaises(errors.AutonomError) as caught:
                ios_slim.merged_entries({}, **kwargs)
            self.assertEqual(caught.exception.code, errors.INVALID_VALUE)

    def test_unreadable_store_is_a_clean_failure(self) -> None:
        self.store_path().parent.mkdir(parents=True)
        self.store_path().write_bytes(b"not a plist")
        with self.assertRaises(errors.AutonomError) as caught:
            ios_slim.read_store(UDID)
        self.assertEqual(caught.exception.code, errors.BACKEND_FAILED)
        self.assertTrue(caught.exception.hint)

    def test_a_damaged_store_never_escapes_as_a_traceback(self) -> None:
        self.store_path().parent.mkdir(parents=True)
        for body in (b"<plist><dict><key>a</key>",
                     b"<plist><dict><key>a</key><date>junk</date></dict></plist>",
                     b"<plist><array/></plist>"):
            self.store_path().write_bytes(body)
            for action in ("show", "apply", "verify", "restore"):
                with self.subTest(body=body, action=action):
                    error = self.slim_error(action, **({"all": "true"}
                                                       if action == "restore" else {}))
                    self.assertEqual(error.code, errors.BACKEND_FAILED)
        self.assertFalse(self.state_file().exists())

    def test_a_store_that_launchd_is_writing_anew_is_waited_for(self) -> None:
        # launchd empties the file first; a reader can come in between
        self.write_store({HOME[0]: True})
        full = self.store_path().read_bytes()
        self.store_path().write_bytes(b"")
        pauses = []

        def sleep(seconds: float) -> None:
            pauses.append(seconds)
            if len(pauses) == 2:
                self.store_path().write_bytes(full)

        with mock.patch.object(ios_slim.time, "sleep", side_effect=sleep):
            self.assertEqual(ios_slim.read_store(UDID), {HOME[0]: True})
        self.assertEqual(len(pauses), 2)
        # one that stays empty is damaged, not "nothing disabled"
        self.store_path().write_bytes(b"")
        with mock.patch.object(ios_slim.time, "sleep") as sleep, \
                self.assertRaises(errors.AutonomError) as caught:
            ios_slim.read_store(UDID)
        self.assertEqual(caught.exception.code, errors.BACKEND_FAILED)
        self.assertLess(sum(call.args[0] for call in sleep.call_args_list), 3)

    def test_an_entry_plistlib_cannot_write_back_is_a_clean_failure(self) -> None:
        with self.assertRaises(errors.AutonomError) as caught:
            ios_slim.write_store(UDID, {"com.example.huge": 1 << 70})
        self.assertEqual(caught.exception.code, errors.BACKEND_FAILED)
        self.assertTrue(caught.exception.hint)
        self.assertEqual(list(self.store_path().parent.iterdir()), [])

    def test_a_malformed_state_file_is_normalised_or_ignored(self) -> None:
        self.state_file().parent.mkdir(parents=True)
        base = {"schema": ios_slim.STATE_SCHEMA, "udid": UDID, "profile": None,
                "disabled": [HOME[0]], "previous": {HOME[0]: None}}
        self.state_file().write_text(json.dumps({**base, "live": ["x"]}), encoding="utf-8")
        self.assertEqual(ios_slim.read_state(UDID)["live"], {"enabled": [], "disabled": []})
        self.set_device("Booted")
        self.assertEqual(self.slim("disable", ids=HOME[1])["stopped"], [HOME[1]])
        self.assertEqual(self.slim("enable", ids=HOME[1])["still_disabled"], [])
        for bad in ({**base, "disabled": [3]}, {**base, "previous": []},
                    {**base, "schema": "other"}, ["list"]):
            self.state_file().write_text(json.dumps(bad), encoding="utf-8")
            self.assertIsNone(ios_slim.read_state(UDID))
        self.state_file().write_text("{broken", encoding="utf-8")
        self.assertIsNone(ios_slim.read_state(UDID))

    def test_only_an_exact_udid_names_a_store(self) -> None:
        for bad in ("all", "booted", "", "../../etc", "AAAAAAAA-1111", UDID + "\n",
                    UDID + "\n/../x"):
            with self.subTest(udid=bad), self.assertRaises(errors.AutonomError) as caught:
                ios_slim.store_path(bad)
            self.assertEqual(caught.exception.code, errors.INVALID_VALUE)
            self.assertTrue(caught.exception.hint)


class ApplyTests(SlimBase):
    def test_apply_on_a_shut_down_simulator_writes_the_store_and_the_state_file(self) -> None:
        self.write_store({"com.apple.runtime.own": False, HOME[0]: False})
        result = self.slim("apply", **SMALL)
        self.assertEqual((result["control"], result["action"]), ("slim", "apply"))
        self.assertEqual((result["changed"], result["disabled_now"], result["enabled_now"]),
                         (3, 3, 0))
        self.assertFalse(result["verified"])
        self.assertEqual(result["verification"], "store_written")
        self.assertFalse(result["rebooted"])
        self.assertEqual(self.store(), {"com.apple.runtime.own": False,
                                        **{label: True for label in HOME}})
        saved = self.saved()
        self.assertEqual(saved["profile"]["disable"], ["home"])
        self.assertEqual(saved["disabled"], HOME)
        self.assertEqual(saved["previous"], {HOME[0]: False, HOME[1]: None, HOME[2]: None})
        self.assertTrue(saved["applied_at"])
        self.assertEqual(stat.S_IMODE(self.state_file().stat().st_mode), 0o600)
        # a shut-down simulator needs no lifecycle churn and no launchctl
        self.assertEqual(self.lifecycle(), [])
        self.assertEqual(self.launchctl_calls(), [])

    def test_apply_refuses_a_booted_simulator_without_reboot(self) -> None:
        self.set_device("Booted")
        error = self.slim_error("apply", **SMALL)
        self.assertEqual(error.code, errors.SIMULATOR_MUST_BE_SHUTDOWN)
        self.assertIn("reboot=true", error.hint)
        self.assertFalse(self.store_path().exists())
        self.assertFalse(self.state_file().exists())
        self.assertEqual(self.lifecycle(), [])

    def test_apply_refuses_a_simulator_in_flux(self) -> None:
        for state in ("Booting", "Shutting Down"):
            self.set_device(state)
            error = self.slim_error("apply", reboot="true", **SMALL)
            self.assertEqual(error.code, errors.SIMULATOR_MUST_BE_SHUTDOWN)
        self.assertFalse(self.store_path().exists())

    def test_apply_with_reboot_shuts_down_writes_boots_and_reads_back(self) -> None:
        self.set_device("Booted")
        result = self.slim("apply", reboot="true", details="true", **SMALL)
        self.assertTrue(result["verified"])
        self.assertEqual(result["verification"], "read_back")
        self.assertTrue(result["rebooted"])
        self.assertFalse(result["fallback"])
        self.assertEqual(result["disabled_labels"], HOME)
        self.assertEqual(self.lifecycle(), ["shutdown", "bootstatus"])
        self.assertEqual(self.device_state(), "Booted")
        self.assertEqual(self.launchd_disabled(), set(HOME))
        # the store did the work: no per-label launchctl was needed
        self.assertEqual(self.launchctl_calls("disable", "enable"), [])
        self.assertEqual([call[0] for call in self.launchctl_calls()],
                         ["print-disabled", "print-disabled"])

    def test_apply_is_idempotent_and_does_not_reboot(self) -> None:
        self.set_device("Booted")
        self.slim("apply", reboot="true", **SMALL)
        self.log.unlink()
        again = self.slim("apply", **SMALL)  # booted, no reboot=true: still fine
        self.assertEqual(again["changed"], 0)
        self.assertTrue(again["verified"])
        self.assertFalse(again["rebooted"])
        self.assertEqual(self.lifecycle(), [])
        # and on a shut-down simulator the store is not rewritten
        self.set_device("Shutdown")
        before = self.store_path().read_bytes()
        mtime = self.store_path().stat().st_mtime_ns
        third = self.slim("apply", **SMALL)
        self.assertEqual((third["changed"], third["verification"]), (0, "store_matches"))
        self.assertFalse(third["verified"])
        self.assertEqual(self.store_path().read_bytes(), before)
        self.assertEqual(self.store_path().stat().st_mtime_ns, mtime)

    def test_apply_brings_the_simulator_to_exactly_the_profile(self) -> None:
        self.write_store({SEARCH[0]: True, "com.example.foreign": True})
        self.slim("apply", **SMALL)
        stored = self.store()
        self.assertIs(stored[SEARCH[0]], False, "a catalog label outside the profile is enabled")
        self.assertIs(stored["com.example.foreign"], True, "a foreign entry is left alone")
        self.assertEqual(self.saved()["disabled"], HOME, "only what Autonom disabled is recorded")

    def test_a_second_apply_keeps_the_first_snapshot_and_puts_back_what_it_drops(self) -> None:
        self.write_store({HOME[0]: False})
        self.slim("apply", **SMALL)
        self.slim("apply", preset="stock", disable="home,search")
        saved = self.saved()
        self.assertEqual(saved["disabled"], sorted([*HOME, *SEARCH]))
        self.assertIs(saved["previous"][HOME[0]], False)
        self.slim("apply", preset="stock", disable="search")
        stored = self.store()
        self.assertIs(stored[HOME[0]], False, "back to the value before the first apply")
        self.assertNotIn(HOME[1], stored, "an entry Autonom added is removed")
        self.assertEqual(self.saved()["disabled"], SEARCH)
        self.slim("apply", preset="stock")
        self.assertFalse(self.state_file().exists(), "nothing disabled: nothing to restore")
        self.assertEqual(self.store(), {HOME[0]: False})

    def test_fallback_sets_the_overrides_label_by_label_and_reboots_once_more(self) -> None:
        self.set_device("Booted")
        self.patch_fake(slim_store_ignored=True)
        result = self.slim("apply", reboot="true", **SMALL)
        self.assertTrue(result["verified"])
        self.assertTrue(result["fallback"])
        self.assertEqual(result["fallback_labels"], HOME)
        self.assertEqual(self.lifecycle(), ["shutdown", "bootstatus", "shutdown", "bootstatus"])
        self.assertEqual(self.launchctl_calls("disable"),
                         [["disable", f"user/foreground/{label}"] for label in HOME])
        self.assertEqual(self.launchd_disabled(), set(HOME))

    def test_overrides_that_do_not_survive_are_slim_not_persisted(self) -> None:
        self.set_device("Booted")
        self.patch_fake(slim_overrides_lost=True)
        error = self.slim_error("apply", reboot="true", **SMALL)
        self.assertEqual(error.code, errors.SLIM_NOT_PERSISTED)
        self.assertEqual(error.extra["labels"], HOME)
        self.assertEqual(error.extra["missing"], HOME)
        self.assertEqual(error.extra["extra"], [])
        self.assertEqual(self.device_state(), "Booted", "the simulator is left running")
        # the store does hold the entries, and the state file says so: restore can undo it
        self.assertEqual(self.saved()["disabled"], HOME)
        self.assertEqual(ios_slim.disabled_in(self.store()), set(HOME))
        # ... but it no longer claims the profile took
        self.assertEqual(self.saved()["status"], "not_persisted")
        self.assertIs(error.extra["store_written"], True)
        self.assertEqual(error.extra["simulator_state"], "Booted")
        self.assertIn("simulator slim restore", error.hint)
        self.assertEqual(self.slim("show")["state_file"]["status"], "not_persisted")
        drift = self.slim("verify")
        self.assertEqual((drift["ok"], drift["compared_with"], drift["missing"]),
                         (False, "state_file", HOME))
        self.assertEqual(drift["status"], "not_persisted")
        # an apply that does take says so again
        self.patch_fake(slim_overrides_lost=False)
        self.slim("apply", reboot="true", **SMALL)
        self.assertEqual(self.saved()["status"], "applied")
        self.assertEqual(self.slim("show")["state_file"]["status"], "applied")
        self.slim("restore", reboot="true")
        self.assertEqual(self.store(), {})

    def test_unsupported_runtime_is_refused_before_anything_is_written(self) -> None:
        old = "com.apple.CoreSimulator.SimRuntime.iOS-18-3"
        self.set_device("Shutdown", runtime=old)
        error = self.slim_error("apply", **SMALL)
        self.assertEqual(error.code, errors.SLIM_UNSUPPORTED_RUNTIME)
        self.assertEqual(error.extra["runtime"], old)
        self.assertIn("slim disable", error.hint)
        self.assertFalse(self.store_path().exists())
        self.assertFalse(self.state_file().exists())
        # nothing to disable is not refused
        self.assertEqual(self.slim("apply", preset="stock")["changed"], 0)

    def test_a_failed_store_write_leaves_no_state_file(self) -> None:
        self.set_device("Booted")
        boom = errors.AutonomError(errors.BACKEND_FAILED, "disk full", "free some space")
        with mock.patch.object(ios_slim, "write_store", side_effect=boom):
            error = self.slim_error("apply", reboot="true", **SMALL)
        self.assertEqual(error.code, errors.BACKEND_FAILED)
        self.assertFalse(self.state_file().exists())
        self.assertFalse(self.store_path().exists())
        self.assertEqual(self.device_state(), "Booted", "the simulator is booted again")

    def test_a_store_directory_that_cannot_be_created_is_a_clean_failure(self) -> None:
        self.tmp_root.mkdir()
        (self.tmp_root / f"com.apple.CoreSimulator.SimDevice.{UDID}").write_text("a file")
        error = self.slim_error("apply", **SMALL)
        self.assertEqual(error.code, errors.BACKEND_FAILED)
        self.assertFalse(self.state_file().exists())

    def test_a_failed_state_write_puts_the_store_back(self) -> None:
        self.write_store({"com.apple.runtime.own": False})
        before = self.store()
        with mock.patch.object(ios_slim, "write_state", side_effect=OSError(28, "No space")):
            error = self.slim_error("apply", **SMALL)
        self.assertEqual(error.code, errors.BACKEND_FAILED)
        self.assertEqual(self.store(), before)
        self.assertFalse(self.state_file().exists())
        # with no store before, none is left behind either
        self.store_path().unlink()
        with mock.patch.object(ios_slim, "write_state", side_effect=OSError(28, "No space")):
            self.slim_error("apply", **SMALL)
        self.assertFalse(self.store_path().exists())

    def test_a_revert_that_fails_is_not_reported_as_put_back(self) -> None:
        self.write_store({"com.apple.runtime.own": False})
        real = ios_slim.write_store
        calls = []

        def write(udid, entries):
            calls.append(entries)
            if len(calls) > 1:
                raise errors.AutonomError(errors.BACKEND_FAILED, "disk full", "free space")
            return real(udid, entries)

        with mock.patch.object(ios_slim, "write_state", side_effect=OSError(28, "No space")), \
                mock.patch.object(ios_slim, "write_store", side_effect=write):
            error = self.slim_error("apply", **SMALL)
        self.assertEqual(error.code, errors.BACKEND_FAILED)
        self.assertFalse(error.extra["store_reverted"])
        self.assertIn("could NOT be put back", error.hint)
        self.assertIn(str(self.store_path()), error.hint)

    def test_a_mistyped_value_key_is_refused_before_anything_happens(self) -> None:
        self.set_device("Booted")
        cases = [("apply", {"prest": "minimal", "reboot": "true"}, "prest"),
                 ("apply", {"ids": "home"}, "ids"), ("verify", {"reboot": "true"}, "reboot"),
                 ("show", {"preset": "stock"}, "preset"), ("enable", {"id": "home"}, "id"),
                 ("disable", {"ids": "home", "forced": "true"}, "forced"),
                 ("restore", {"preset": "stock"}, "preset")]
        for action, values, item in cases:
            with self.subTest(action=action, item=item):
                error = self.slim_error(action, **values)
                self.assertEqual(error.code, errors.SLIM_PROFILE_INVALID)
                self.assertEqual(error.extra["item"], item)
        self.assertEqual(self.calls(), [], "no device call")

    def test_a_failed_boot_leaves_the_state_file_matching_the_store(self) -> None:
        self.set_device("Booted")
        self.patch_fake(simctl_fail={"simctl bootstatus": [1, "Unable to boot device"]})
        error = self.slim_error("apply", reboot="true", **SMALL)
        self.assertEqual(error.code, errors.IOS_BOOT_FAILED)
        self.assertIn("Unable to boot device", error.message)
        self.assertEqual(self.saved()["disabled"], HOME)
        self.assertEqual(ios_slim.disabled_in(self.store()), set(HOME))
        # the failure says the store was written, where, and both ways out
        self.assertIs(error.extra["store_written"], True)
        self.assertEqual(error.extra["state_file"], str(self.state_file()))
        self.assertEqual(error.extra["store"], str(self.store_path()))
        self.assertEqual(error.extra["simulator_state"], "Shutdown")
        self.assertEqual(error.extra["target_id"], UDID)
        self.assertIn(f"autonom devices boot --platform ios --udid {UDID}", error.hint)
        self.assertIn(f"autonom simulator slim restore --platform ios --udid {UDID}",
                      error.hint)

    def test_a_boot_that_times_out_after_the_write_says_so(self) -> None:
        self.set_device("Booted")
        boom = subprocess.TimeoutExpired(["xcrun", "simctl", "bootstatus", UDID, "-b"], 120)
        with mock.patch.object(ios_simctl, "boot", side_effect=boom):
            error = self.slim_error("apply", reboot="true", **SMALL)
        self.assertEqual(error.code, errors.BACKEND_FAILED)
        self.assertIn("timed out", error.message)
        self.assertIs(error.extra["store_written"], True)
        self.assertEqual(error.extra["state_file"], str(self.state_file()))
        self.assertEqual(error.extra["simulator_state"], "Shutdown")
        self.assertIn("autonom devices boot", error.hint)
        self.assertIn("simulator slim restore", error.hint)

    def test_a_shutdown_that_did_nothing_writes_nothing(self) -> None:
        self.set_device("Booted")
        self.patch_fake(shutdown_ignored=True)
        error = self.slim_error("apply", reboot="true", **SMALL)
        self.assertEqual(error.code, errors.SIMULATOR_MUST_BE_SHUTDOWN)
        self.assertFalse(self.store_path().exists())
        self.assertFalse(self.state_file().exists())

    def test_only_catalog_labels_are_ever_touched(self) -> None:
        self.set_device("Booted")
        self.patch_fake(slim_store_ignored=True)
        self.set_launchd(disabled=["com.example.foreign", SEARCH[0]])
        self.write_store({"com.example.foreign": True, "com.apple.runtime.own": False})
        self.slim("apply", reboot="true", **SMALL)
        self.slim("disable", ids="search,siri")
        self.slim("enable", ids="search")
        self.slim("restore", reboot="true", all="true")
        touched = {call[1].rsplit("/", 1)[1]
                   for call in self.launchctl_calls("disable", "enable", "bootout")}
        self.assertTrue(touched)
        self.assertLessEqual(touched, ios_slim.CATALOG_LABELS)
        stored = self.store()
        self.assertIs(stored["com.example.foreign"], True)
        self.assertIs(stored["com.apple.runtime.own"], False)
        self.assertLessEqual(set(stored) - {"com.example.foreign", "com.apple.runtime.own"},
                             ios_slim.CATALOG_LABELS)
        self.assertIn("com.example.foreign", self.launchd_disabled())


class RestoreTests(SlimBase):
    def test_restore_puts_back_exactly_what_autonom_changed(self) -> None:
        self.write_store({HOME[0]: False, SEARCH[0]: True, "com.example.foreign": True})
        self.slim("apply", preset="stock", disable="home", keep=SEARCH[0])
        # someone else disables a label after the apply: not Autonom's to undo
        self.write_store({**self.store(), SEARCH[1]: True})
        result = self.slim("restore", details="true")
        self.assertTrue(result["state_file_found"])
        # the apply enabled SEARCH[0] (it was disabled, the profile wants it on):
        # that goes back too
        self.assertEqual((result["changed"], result["restored_labels"]),
                         (4, sorted([*HOME, SEARCH[0]])))
        self.assertEqual(result["skipped_changed"], [])
        self.assertEqual(result["verification"], "store_written")
        self.assertFalse(self.state_file().exists())
        self.assertEqual(self.store(), {HOME[0]: False, SEARCH[0]: True, SEARCH[1]: True,
                                        "com.example.foreign": True})

    def test_a_foreign_disable_the_profile_lifted_is_back_after_restore(self) -> None:
        # `optimized` leaves purchases on, so the apply enables a label someone
        # else had disabled; restore must not leave it enabled
        self.write_store({PURCHASES[0]: True})
        self.slim("apply", preset="optimized")
        self.assertIs(self.store()[PURCHASES[0]], False)
        saved = self.saved()
        self.assertNotIn(PURCHASES[0], saved["disabled"])
        self.assertIs(saved["previous"][PURCHASES[0]], True)
        self.assertIs(saved["written"][PURCHASES[0]], False)
        self.assertEqual(saved["status"], "applied")
        self.slim("restore")
        self.assertEqual(self.store(), {PURCHASES[0]: True})
        # on a booted simulator it is read back as disabled again
        self.set_device("Booted")
        self.set_launchd(disabled=[PURCHASES[0]])
        self.slim("apply", reboot="true", preset="optimized")
        self.assertNotIn(PURCHASES[0], self.launchd_disabled())
        result = self.slim("restore", reboot="true")
        self.assertTrue(result["verified"])
        self.assertEqual(self.launchd_disabled(), {PURCHASES[0]})
        self.assertEqual(self.store(), {PURCHASES[0]: True})

    def test_a_live_enable_leaves_no_explicit_false_behind_after_restore(self) -> None:
        self.set_device("Booted")
        self.slim("apply", reboot="true", preset="minimal")
        health = sorted(ios_slim.category_labels("health"))
        self.slim("enable", ids="health")
        self.assertEqual({self.store()[label] for label in health}, {False})
        saved = self.saved()
        self.assertEqual({saved["previous"][label] for label in health}, {None})
        self.assertFalse(set(health) & set(saved["disabled"]))
        self.slim("restore", reboot="true")
        self.assertEqual(self.store(), {}, "no entry before, no entry after")
        self.assertEqual(self.launchd_disabled(), set())

    def test_restore_leaves_an_entry_someone_else_changed_since(self) -> None:
        self.write_store({HOME[1]: False})
        self.slim("apply", **SMALL)
        # someone else enables one of them by hand after the apply
        self.write_store({**self.store(), HOME[0]: False})
        result = self.slim("restore", details="true")
        self.assertEqual(result["skipped_changed"], [HOME[0]])
        self.assertEqual(result["restored_labels"], HOME[1:])
        self.assertEqual(self.store(), {HOME[0]: False, HOME[1]: False})
        self.assertFalse(self.state_file().exists())
        # all=true is asked for everything that is disabled, whoever did it
        self.slim("apply", **SMALL)
        self.write_store({**self.store(), HOME[0]: "odd"})
        result = self.slim("restore", all="true")
        self.assertEqual(result["skipped_changed"], [HOME[0]])
        self.assertEqual(self.store(), {HOME[0]: "odd", HOME[1]: False})

    def test_a_damaged_state_file_is_not_read_as_nothing_to_restore(self) -> None:
        self.slim("apply", **SMALL)
        stored = self.store()
        for damage in ("{broken", json.dumps({"schema": "other"}), json.dumps(["list"])):
            with self.subTest(damage=damage):
                self.state_file().write_text(damage, encoding="utf-8")
                error = self.slim_error("restore")
                self.assertEqual(error.code, errors.BACKEND_FAILED)
                self.assertIn(str(self.state_file()), error.message)
                self.assertEqual(error.extra["state_file"], str(self.state_file()))
                self.assertIn("--value all=true", error.hint)
                self.assertEqual(self.store(), stored, "nothing was changed")
                self.assertTrue(self.state_file().exists())
                shown = self.slim("show")["state_file"]
                self.assertEqual((shown["exists"], shown["readable"]), (True, False))
                self.assertTrue(shown["problem"])
                self.assertNotIn("profile", shown)
                error = self.slim_error("verify")
                self.assertEqual(error.code, errors.BACKEND_FAILED)
                self.assertIn(str(self.state_file()), error.message)
                # settings need no state file
                self.assertTrue(self.slim("verify", **SMALL)["ok"])
        result = self.slim("restore", all="true")
        self.assertTrue(result["state_file_found"])
        self.assertEqual(result["restored"], 3)
        self.assertEqual(ios_slim.disabled_in(self.store()), set())
        self.assertFalse(self.state_file().exists())
        # absent is still "nothing to restore"
        self.assertEqual(self.slim("restore")["verification"], "nothing_to_restore")
        self.assertEqual(self.slim("show")["state_file"]["exists"], False)

    def test_a_boot_that_fails_after_the_restore_write_says_so(self) -> None:
        self.set_device("Booted")
        self.slim("apply", reboot="true", **SMALL)
        self.patch_fake(simctl_fail={"simctl bootstatus": [1, "Unable to boot device"]})
        error = self.slim_error("restore", reboot="true")
        self.assertEqual(error.code, errors.IOS_BOOT_FAILED)
        self.assertIs(error.extra["store_written"], True)
        self.assertIsNone(error.extra["state_file"], "the restore removed it")
        self.assertEqual(error.extra["simulator_state"], "Shutdown")
        self.assertIn("autonom devices boot", error.hint)
        self.assertIn("simulator slim restore", error.hint)
        self.assertEqual(ios_slim.disabled_in(self.store()), set())

    def test_restore_needs_shutdown_or_reboot(self) -> None:
        self.set_device("Booted")
        self.slim("apply", reboot="true", **SMALL)
        error = self.slim_error("restore")
        self.assertEqual(error.code, errors.SIMULATOR_MUST_BE_SHUTDOWN)
        self.assertTrue(self.state_file().exists())
        self.log.unlink()
        result = self.slim("restore", reboot="true")
        self.assertTrue(result["verified"])
        self.assertTrue(result["rebooted"])
        self.assertEqual(self.lifecycle(), ["shutdown", "bootstatus"])
        self.assertEqual(self.launchd_disabled(), set())
        self.assertEqual(self.store(), {})
        self.assertFalse(self.state_file().exists())

    def test_a_state_file_that_cannot_be_removed_fails_the_restore(self) -> None:
        self.write_store({"com.apple.runtime.own": False})
        self.slim("apply", **SMALL)
        with mock.patch.object(ios_slim, "delete_state", side_effect=OSError(13, "denied")):
            error = self.slim_error("restore")
        self.assertEqual(error.code, errors.BACKEND_FAILED)
        # the store is back as the state file describes it: nothing is half undone
        self.assertEqual(ios_slim.disabled_in(self.store()), set(self.saved()["disabled"]))
        self.assertFalse(ios_slim.delete_state("CCCCCCCC-1111-2222-3333-DDDDDDDDDDDD"))

    def test_the_second_shutdown_of_a_fallback_does_not_claim_nothing_was_written(self) -> None:
        self.set_device("Booted")
        self.patch_fake(slim_store_ignored=True)
        real = ios_simctl.shutdown
        count = []

        def shutdown(tool, udid):
            count.append(udid)
            if len(count) == 1:
                real(tool, udid)

        with mock.patch.object(ios_simctl, "shutdown", side_effect=shutdown):
            error = self.slim_error("apply", reboot="true", **SMALL)
        self.assertEqual(error.code, errors.SIMULATOR_MUST_BE_SHUTDOWN)
        self.assertNotIn("nothing was written", error.message)
        self.assertEqual(self.saved()["disabled"], HOME)

    def test_restore_without_a_state_file_changes_nothing(self) -> None:
        self.write_store({HOME[0]: True})
        self.set_device("Booted")
        result = self.slim("restore")
        self.assertEqual(result["changed"], 0)
        self.assertFalse(result["state_file_found"])
        self.assertIn("all=true", result["note"])
        self.assertEqual(self.store(), {HOME[0]: True})
        self.assertEqual(self.lifecycle(), [])

    def test_restore_all_re_enables_every_catalog_label(self) -> None:
        self.write_store({HOME[0]: True, SEARCH[0]: True, "com.example.foreign": True})
        result = self.slim("restore", all="true")
        self.assertEqual(result["changed"], 2)
        self.assertEqual(self.store(), {HOME[0]: False, SEARCH[0]: False,
                                        "com.example.foreign": True})

    def test_restore_falls_back_when_the_store_is_ignored(self) -> None:
        self.set_device("Booted")
        self.slim("apply", reboot="true", **SMALL)
        self.patch_fake(slim_store_ignored=True)
        result = self.slim("restore", reboot="true")
        self.assertTrue(result["fallback"])
        self.assertEqual(self.launchctl_calls("enable"),
                         [["enable", f"user/foreground/{label}"] for label in HOME])
        self.assertEqual(self.launchd_disabled(), set())


class LiveTests(SlimBase):
    def test_live_changes_need_a_booted_simulator(self) -> None:
        for action in ("enable", "disable"):
            error = self.slim_error(action, ids="home")
            self.assertEqual(error.code, errors.UNSUPPORTED_CAPABILITY)
            self.assertEqual(error.extra["state"], "Shutdown")
        self.assertEqual(self.launchctl_calls(), [])

    def test_ids_are_required_and_checked(self) -> None:
        self.set_device("Booted")
        self.assertEqual(self.slim_error("disable").code, errors.INVALID_VALUE)
        self.assertEqual(self.slim_error("enable", ids=" , ").code, errors.INVALID_VALUE)
        error = self.slim_error("disable", ids="home,nope")
        self.assertEqual(error.code, errors.SLIM_PROFILE_INVALID)
        self.assertEqual(error.extra["item"], "nope")
        self.assertEqual(self.launchctl_calls(), [])

    def test_disable_stops_services_now_and_flips_the_store(self) -> None:
        self.set_device("Booted")
        self.write_store({"com.apple.runtime.own": False})
        self.patch_fake(launchd_bootout_gone=[HOME[0]])  # exit 3: already gone, fine
        result = self.slim("disable", ids="home")
        self.assertEqual(result["stopped"], HOME)
        self.assertEqual(result["still_enabled"], [])
        self.assertEqual(result["still_running"], [])
        self.assertTrue(result["verified"])
        self.assertFalse(result["rebooted"])
        self.assertEqual(self.launchctl_calls("disable", "bootout"), [
            step for label in HOME
            for step in (["disable", f"user/foreground/{label}"],
                         ["bootout", f"user/foreground/{label}"])])
        self.assertEqual(self.lifecycle(), [])
        self.assertEqual(self.store(), {"com.apple.runtime.own": False,
                                        **{label: True for label in HOME}})
        saved = self.saved()
        self.assertEqual(saved["disabled"], HOME)
        self.assertIsNone(saved["profile"])
        self.assertEqual(saved["live"]["disabled"], HOME)
        # restore undoes a live disable too
        self.set_device("Shutdown")
        self.slim("restore")
        self.assertEqual(self.store(), {"com.apple.runtime.own": False})

    def test_live_changes_record_what_was_there_before(self) -> None:
        # no state file yet, and a label someone else had disabled
        self.set_device("Booted")
        self.set_launchd(disabled=[SEARCH[0]])
        self.write_store({SEARCH[0]: True})
        self.slim("enable", ids=SEARCH[0])
        self.assertIs(self.store()[SEARCH[0]], False)
        saved = self.saved()
        self.assertEqual((saved["previous"], saved["written"], saved["disabled"]),
                         ({SEARCH[0]: True}, {SEARCH[0]: False}, []))
        # disabling it again is back where it started: nothing left to undo
        self.slim("disable", ids=SEARCH[0])
        self.assertEqual(self.saved()["previous"], {})
        self.slim("enable", ids=SEARCH[0])
        result = self.slim("restore", reboot="true")
        self.assertTrue(result["verified"])
        self.assertEqual(self.store(), {SEARCH[0]: True})
        self.assertEqual(self.launchd_disabled(), {SEARCH[0]})

    def test_a_state_file_that_cannot_be_written_stops_a_live_change_before_it_begins(
            self) -> None:
        for action, before in (("disable", {"com.apple.runtime.own": False}),
                               ("enable", dict.fromkeys(HOME, True))):
            with self.subTest(action=action):
                self.write_store(before)
                self.set_device("Booted")
                self.set_launchd(disabled=ios_slim.disabled_in(before))
                with mock.patch.object(ios_slim, "write_state",
                                       side_effect=OSError(28, "No space")):
                    error = self.slim_error(action, ids="home")
                self.assertEqual(error.code, errors.BACKEND_FAILED)
                self.assertEqual(error.extra["state_file"], str(self.state_file()))
                self.assertNotIn("live_changed", error.extra)
                self.assertIn("No service was switched", error.hint)
                self.assertEqual(self.launchctl_calls("disable", "enable", "bootout"), [])
                self.assertEqual(self.store(), before)
        # a store-only command says what became of the store
        self.set_device("Shutdown")
        with mock.patch.object(ios_slim, "write_state", side_effect=OSError(28, "No space")):
            error = self.slim_error("apply", preset="stock", disable="search")
        self.assertNotIn("live_changed", error.extra)
        self.assertIn("was put back", error.hint)

    def test_disable_keeps_the_core_services_unless_forced(self) -> None:
        self.set_device("Booted")
        error = self.slim_error("disable", ids="home,com.apple.apsd")
        self.assertEqual(error.code, errors.INVALID_VALUE)
        self.assertIn("force=true", error.hint)
        self.assertEqual(self.launchctl_calls(), [])
        # through a category or a feature the core label is skipped and reported
        for name in ("push", "push-notifications"):
            with self.subTest(name=name):
                result = self.slim("disable", ids=f"{name},home")
                self.assertEqual(result["stopped"], HOME)
                self.assertEqual(result["still_enabled"], ["com.apple.apsd"])
                self.assertEqual(result["kept_core"], {"com.apple.apsd": "push notifications"})
                self.assertEqual(result["warnings"][0]["code"], "slim_core_kept")
                self.assertNotIn("com.apple.apsd", self.launchd_disabled())
        forced = self.slim("disable", ids="com.apple.apsd", force="true")
        self.assertEqual(forced["stopped"], ["com.apple.apsd"])
        self.assertIn("com.apple.apsd", self.launchd_disabled())

    def test_disable_reports_a_label_that_would_not_take(self) -> None:
        self.set_device("Booted")
        self.patch_fake(simctl_fail={
            f"simctl spawn {UDID} launchctl disable user/foreground/{HOME[1]}": [1, "boom"],
            f"simctl spawn {UDID} launchctl bootout user/foreground/{HOME[2]}":
                [5, "Input/output error"]})
        result = self.slim("disable", ids="home")
        self.assertEqual(result["stopped"], [HOME[0], HOME[2]])
        self.assertEqual(result["still_enabled"], [HOME[1]])
        self.assertEqual(result["still_running"], [HOME[2]])
        self.assertNotIn(HOME[1], str(self.launchctl_calls("bootout")), "left running")
        self.assertFalse(result["verified"])
        self.assertEqual(result["verification"], "mismatch")
        self.assertNotIn(HOME[1], self.store())
        self.assertEqual(self.saved()["disabled"], [HOME[0], HOME[2]])

    def test_a_feature_never_disables_a_protected_daemon(self) -> None:
        self.set_device("Booted")
        result = self.slim("disable", ids="weatherkit")
        self.assertEqual((result["stopped"], result["still_enabled"]),
                         (["com.apple.weatherd"], ["com.apple.geod"]))
        self.assertEqual(self.launchd_disabled(), {"com.apple.weatherd"})
        result = self.slim("disable", ids="mapkit")
        self.assertEqual((result["stopped"], result["still_enabled"]),
                         ([], ["com.apple.geod", "com.apple.navd"]))
        self.assertEqual(self.launchd_disabled(), {"com.apple.weatherd"})

    def test_enable_starts_services_and_flips_the_store(self) -> None:
        self.set_device("Booted")
        self.runtime_root(SEARCH[0], SEARCH[1], SEARCH[2])
        self.slim("apply", preset="stock", disable="search", reboot="true")
        self.patch_fake(simctl_fail={
            f"simctl spawn {UDID} launchctl bootstrap user/foreground "
            f"{self.root}/RuntimeRoot/System/Library/LaunchDaemons/{SEARCH[2]}.plist":
                [5, "Bootstrap failed: 5: Input/output error"]})
        self.log.unlink()
        result = self.slim("enable", ids="search")
        self.assertEqual(result["started"], SEARCH[:2])
        self.assertEqual(result["not_started"], [SEARCH[2]])
        self.assertEqual(result["on_demand"], SEARCH[3:])
        self.assertEqual(result["still_disabled"], [])
        self.assertTrue(result["verified"])
        self.assertEqual(result["warnings"][0]["code"], "slim_not_started")
        self.assertEqual(self.lifecycle(), [], "no reboot")
        self.assertEqual(self.launchctl_calls("enable"),
                         [["enable", f"user/foreground/{label}"] for label in SEARCH])
        self.assertEqual(self.launchd_disabled(), set())
        self.assertEqual(ios_slim.disabled_in(self.store()), set())
        saved = self.saved()
        self.assertEqual(saved["disabled"], [])
        self.assertEqual(saved["live"]["enabled"], SEARCH)
        # verify with no settings follows the live change
        self.assertTrue(self.slim("verify")["ok"])

    def test_enable_counts_a_job_that_is_already_loaded_as_started(self) -> None:
        self.set_device("Booted")
        root = self.runtime_root(SEARCH[0])
        self.set_launchd(disabled=[SEARCH[0]], loaded=[SEARCH[0]])
        self.patch_fake(simctl_fail={
            f"simctl spawn {UDID} launchctl bootstrap user/foreground "
            f"{root}/System/Library/LaunchDaemons/{SEARCH[0]}.plist": [37, "already loaded"]})
        result = self.slim("enable", ids=SEARCH[0])
        self.assertEqual((result["started"], result["not_started"]), ([SEARCH[0]], []))

    def test_enable_skips_what_is_already_running(self) -> None:
        self.set_device("Booted")
        self.set_launchd(loaded=[SEARCH[0]])
        result = self.slim("enable", ids=SEARCH[0])
        self.assertEqual(result["already_running"], [SEARCH[0]])
        self.assertEqual(self.launchctl_calls("enable", "bootstrap"), [])

    def test_enable_reports_an_override_that_would_not_lift(self) -> None:
        self.set_device("Booted")
        self.set_launchd(disabled=[HOME[0]])
        self.patch_fake(launchctl_ignored=True)
        result = self.slim("enable", ids=HOME[0])
        self.assertEqual(result["still_disabled"], [HOME[0]])
        self.assertEqual(result["on_demand"], [], "no job file, but it will not start either")
        self.assertFalse(result["verified"])

    def test_enable_looks_again_for_a_service_whose_load_call_failed(self) -> None:
        self.set_device("Booted")
        self.set_launchd(disabled=[HOME[0]])
        self.runtime_root(HOME[0])
        real = ios_simctl.launchd_load
        with mock.patch.object(ios_simctl, "launchd_load",
                               side_effect=lambda *args: real(*args) and False):
            result = self.slim("enable", ids=HOME[0])
        self.assertEqual((result["started"], result["not_started"]), ([HOME[0]], []))
        self.assertNotIn("warnings", result)


class ShowVerifyTests(SlimBase):
    def test_show_reads_the_store_of_a_shut_down_simulator(self) -> None:
        shown = self.slim("show")
        self.assertEqual((shown["state"], shown["disabled"], shown["total"]), ("stock", 0, TOTAL))
        self.assertEqual(shown["source"], "store")
        self.assertTrue(shown["persistent"])
        self.assertFalse(shown["state_file"]["exists"])
        self.assertEqual(shown["categories"]["on"], list(ios_slim.CATEGORY_BY_ID))
        self.slim("apply", preset="optimized", need="healthkit")
        shown = self.slim("show")
        self.assertEqual(shown["state"], "slim")
        self.assertTrue(shown["state_file"]["exists"])
        self.assertEqual(shown["state_file"]["profile"]["need"], ["healthkit"])
        self.assertIn("widgets", shown["categories"]["off"])
        self.assertIn("health", shown["categories"]["partial"])
        self.assertIn("purchases", shown["categories"]["on"])
        self.assertEqual(shown["core_keep"], {label: True for label in ios_slim.CORE_KEEP})
        self.assertEqual(self.launchctl_calls(), [])

    def test_show_reads_a_booted_simulator_back(self) -> None:
        self.set_device("Booted")
        self.set_launchd(disabled=[HOME[0], "com.example.foreign", "com.apple.apsd"])
        shown = self.slim("show")
        self.assertEqual(shown["core_keep"], {"com.apple.assetsd": True, "com.apple.swcd": True,
                                              "com.apple.apsd": False})
        self.set_launchd(disabled=[HOME[0], "com.example.foreign"])
        shown = self.slim("show")
        self.assertEqual((shown["state"], shown["disabled"], shown["source"]),
                         ("partial", 1, "launchctl"))
        self.assertEqual(shown["verification"], "read_back")
        self.assertEqual(shown["simulator_state"], "Booted")

    def test_show_reads_legacy_print_disabled_output(self) -> None:
        self.set_device("Booted")
        self.set_launchd(disabled=HOME)
        self.patch_fake(print_disabled_style="legacy")
        self.assertEqual(self.slim("show")["disabled"], 3)

    def test_show_reports_a_runtime_without_persistent_overrides(self) -> None:
        self.set_device("Shutdown", runtime="com.apple.CoreSimulator.SimRuntime.iOS-17-5")
        self.assertFalse(self.slim("show")["persistent"])

    def test_verify_reports_missing_and_extra(self) -> None:
        self.set_device("Booted")
        self.set_launchd(disabled=[HOME[0], SEARCH[0], "com.example.foreign"])
        result = self.slim("verify", **SMALL)
        self.assertFalse(result["ok"])
        self.assertEqual(result["missing"], HOME[1:])
        self.assertEqual(result["extra"], [SEARCH[0]])
        self.assertEqual((result["compared_with"], result["source"]), ("settings", "launchctl"))
        self.set_launchd(disabled=HOME)
        self.assertEqual(self.slim("verify", **SMALL)["ok"], True)
        self.assertEqual(self.launchctl_calls("disable", "enable", "bootout", "bootstrap"), [])

    def test_verify_without_settings_uses_the_state_file_or_stock(self) -> None:
        stock = self.slim("verify")
        self.assertTrue(stock["ok"])
        self.assertEqual(stock["compared_with"], "stock")
        self.assertIn("note", stock)
        self.slim("apply", **SMALL)
        ok = self.slim("verify")
        self.assertEqual((ok["ok"], ok["compared_with"], ok["source"]),
                         (True, "state_file", "store"))
        self.assertEqual(ok["profile"]["disable"], ["home"])
        self.write_store({**self.store(), HOME[0]: False})
        drift = self.slim("verify")
        self.assertEqual((drift["ok"], drift["missing"]), (False, [HOME[0]]))

    def test_verify_rejects_a_bad_setting(self) -> None:
        self.assertEqual(self.slim_error("verify", preset="tiny").code,
                         errors.SLIM_PROFILE_INVALID)


class TargetTests(SlimBase):
    def test_android_is_refused(self) -> None:
        android = Target(ANDROID, "emulator-5554", str(FAKE_ADB), {"serial": "emulator-5554"})
        for action in ("show", "apply", "restore", "enable"):
            with self.subTest(action=action), self.assertRaises(errors.AutonomError) as caught:
                simulator_slim.run(android, action, {})
            self.assertEqual(caught.exception.code, errors.UNSUPPORTED_CAPABILITY)
            self.assertEqual(caught.exception.extra["capability"], "simulator.slim")
            self.assertTrue(caught.exception.hint)

    def test_all_and_booted_are_refused(self) -> None:
        for udid in ("all", "booted"):
            target = Target(IOS, udid, str(FAKE_SIMCTL), {"udid": udid})
            for action in ("show", "apply", "restore", "disable"):
                with self.subTest(udid=udid, action=action), \
                        self.assertRaises(errors.AutonomError) as caught:
                    simulator_slim.run(target, action,
                                       {"ids": "home"} if action == "disable" else {})
                self.assertEqual(caught.exception.code, errors.INVALID_VALUE)
                self.assertTrue(caught.exception.hint)
        self.assertEqual(self.calls(), [])

    def test_an_unknown_simulator_is_refused(self) -> None:
        other = "CCCCCCCC-1111-2222-3333-DDDDDDDDDDDD"
        target = Target(IOS, other, str(FAKE_SIMCTL), {"udid": other})
        with self.assertRaises(errors.AutonomError) as caught:
            simulator_slim.run(target, "apply", {})
        self.assertEqual(caught.exception.code, errors.NO_TARGET)
        self.assertTrue(caught.exception.hint)


class SimctlWrapperTests(SlimBase):
    def test_print_disabled_is_retried_while_launchd_settles(self) -> None:
        settling = subprocess.CompletedProcess([], 1, "", "LaunchdSimError code=124")
        ready = subprocess.CompletedProcess([], 0, '"com.apple.x" => disabled\n', "")
        with mock.patch.object(ios_simctl, "LAUNCHD_SETTLE_PAUSES", (0, 0)), \
                mock.patch.object(ios_simctl, "run_simctl",
                                  side_effect=[settling, ready]) as run:
            text = ios_simctl.launchd_overrides("xcrun", UDID)
        self.assertEqual(run.call_count, 2)
        self.assertEqual(ios_slim.parse_print_disabled(text), {"com.apple.x"})

    def test_print_disabled_failure_is_a_clean_error(self) -> None:
        with self.assertRaises(errors.AutonomError) as caught:  # the fake device is shut down
            ios_simctl.launchd_overrides(str(FAKE_SIMCTL), UDID)
        self.assertEqual(caught.exception.code, errors.BACKEND_FAILED)
        self.assertTrue(caught.exception.hint)

    def test_a_spawn_that_times_out_is_a_failure_not_an_exception(self) -> None:
        timeout = subprocess.TimeoutExpired("xcrun", 1)
        with mock.patch.object(ios_simctl, "run_simctl", side_effect=timeout):
            for disabled in (True, False):
                self.assertFalse(ios_simctl.launchd_override("xcrun", UDID, HOME[0],
                                                             disabled=disabled))
            self.assertFalse(ios_simctl.launchd_stop("xcrun", UDID, HOME[0]))
            self.assertFalse(ios_simctl.launchd_load("xcrun", UDID, ios_simctl.LaunchdJob(
                Path("/x.plist"), ios_simctl.LAUNCHD_USER)))
            self.assertEqual(ios_simctl.launchd_services("xcrun", UDID), ({}, True))

    def test_runtime_root_and_job_plists(self) -> None:
        root = self.root / "RuntimeRoot"
        (root / "System/Library/LaunchAgents").mkdir(parents=True)
        job = root / "System/Library/LaunchAgents/com.apple.x.plist"
        job.write_bytes(b"")  # a file that cannot be read goes by its name
        self.patch_fake(runtime_root=str(root))
        tool = str(FAKE_SIMCTL)
        self.assertEqual(ios_simctl.device_runtime_identifier(tool, UDID), RUNTIME)
        self.assertIsNone(ios_simctl.device_runtime_identifier(tool, "nope"))
        self.assertEqual(ios_simctl.runtime_root_folder(tool, RUNTIME), root)
        self.assertIsNone(ios_simctl.runtime_root_folder(tool, "other.runtime"))
        self.assertIsNone(ios_simctl.runtime_root_folder(tool, None))
        self.assertEqual(ios_simctl.launchd_jobs(tool, UDID),
                         {"com.apple.x": ios_simctl.LaunchdJob(job, ios_simctl.LAUNCHD_USER)})
        self.assertEqual(ios_simctl.launchd_jobs(tool, "nope"), {})

    def test_the_devices_own_list_of_job_folders_comes_first(self) -> None:
        runtime = self.root / "RuntimeRoot/System/Library/LaunchDaemons"
        own = self.root / "own"
        for folder, name in ((runtime, "com.example.runtime"), (own, "com.example.own"),
                             # two files with one label: the one named after it wins
                             (own, "a-first"), (own, "com.example.twice"), (own, "z-last")):
            folder.mkdir(parents=True, exist_ok=True)
            label = "com.example.twice" if "-" in name else name
            (folder / f"{name}.plist").write_bytes(plistlib.dumps({"Label": label}))
        run = self.root / "data/var/run"
        run.mkdir(parents=True)
        (run / "launchd_bootstrap.plist").write_bytes(
            plistlib.dumps({"Bootstrap": {"Paths": [str(own)]}}))
        self.patch_fake(runtime_root=str(self.root / "RuntimeRoot"),
                        simctl_devices={"devices": {RUNTIME: [
                            {"udid": UDID, "name": "x", "state": "Booted",
                             "dataPath": str(self.root / "data")}]}})
        jobs = ios_simctl.launchd_jobs(str(FAKE_SIMCTL), UDID)
        self.assertEqual({label: job.path.stem for label, job in jobs.items()},
                         {"com.example.own": "com.example.own",
                          "com.example.twice": "com.example.twice"})


class CliTests(SlimBase):
    def test_presets_needs_no_device(self) -> None:
        code, payload = self.run_cli("simulator", "slim", "presets")
        self.assertEqual(code, 0, payload)
        self.assertEqual([item["id"] for item in payload["presets"]],
                         ["stock", "optimized", "minimal"])
        self.assertEqual([item["disabled_labels"] for item in payload["presets"]],
                         [0, len(ios_slim.resolve({"preset": "optimized"})), TOTAL - 3])
        self.assertEqual([item["disabled_categories"] for item in payload["presets"]],
                         [[], [item["id"] for item in catalog.CATEGORIES if item["optimized"]],
                          # push has one service, and that one always stays on
                          [item["id"] for item in catalog.CATEGORIES if item["id"] != "push"]])
        self.assertEqual(payload["default_preset"], "optimized")
        self.assertEqual(payload["core_keep"], ios_slim.CORE_KEEP)
        self.assertEqual(payload["protected"], catalog.PROTECTED)
        self.assertEqual((payload["total_labels"], payload["measured_on"]),
                         (TOTAL, catalog.MEASURED_ON))
        self.assertEqual(payload["profile_schema"], ios_slim.PROFILE_SCHEMA)
        # labels are counted, not listed
        self.assertEqual(payload["categories"],
                         [{**item, "labels": len(item["labels"])} for item in catalog.CATEGORIES])
        self.assertEqual([item["id"] for item in payload["features"]],
                         [item["id"] for item in catalog.FEATURES])
        self.assertEqual({item["id"]: (item["labels"], item["protected"])
                          for item in payload["features"] if item["protected"]},
                         {"alarmkit": (4, 1), "mapkit": (2, 2), "translation": (2, 1),
                          "watch-connectivity": (2, 1), "weatherkit": (2, 1),
                          "widgetkit": (4, 1)})
        self.assertEqual(set(payload["features"][0]), {"id", "name", "labels", "protected"})
        self.assertEqual(self.calls(), [], "no device call")

    def test_apply_show_verify_restore_through_the_cli(self) -> None:
        code, applied = self.ios("apply", "--value", "preset=stock", "--value", "disable=home")
        self.assertEqual(code, 0, applied)
        self.assertEqual((applied["ok"], applied["control"], applied["action"]),
                         (True, "slim", "apply"))
        self.assertEqual((applied["platform"], applied["target_id"]), ("ios", UDID))
        self.assertEqual((applied["verified"], applied["verification"]),
                         (False, "store_written"))
        code, shown = self.ios("show")
        self.assertEqual((code, shown["state"], shown["disabled"]), (0, "slim", 3))
        code, verified = self.ios("verify")
        self.assertEqual((code, verified["ok"]), (0, True))
        code, drift = self.ios("verify", "--json", json.dumps({"preset": "stock",
                                                               "disable": ["search"]}))
        self.assertEqual(code, 1, "a failed check exits 1 with the payload on stdout")
        self.assertFalse(drift["ok"])
        self.assertEqual((drift["missing"], drift["extra"]), (SEARCH, HOME))
        code, restored = self.ios("restore")
        self.assertEqual((code, restored["changed"]), (0, 3))
        self.assertEqual(self.store(), {})

    def test_profile_file_through_the_cli(self) -> None:
        path = self.root / "profile.json"
        path.write_text(json.dumps({"schema": "autonom.slim-profile/v1", "preset": "stock",
                                    "disable": ["home"], "name": "tiny"}), encoding="utf-8")
        code, applied = self.ios("apply", "--value", f"profile={path}")
        self.assertEqual(code, 0, applied)
        self.assertEqual(applied["profile"]["name"], "tiny")
        self.assertEqual(ios_slim.disabled_in(self.store()), set(HOME))

    def test_every_error_payload_has_a_code_a_message_and_a_hint(self) -> None:
        bad_profile = self.root / "bad.json"
        bad_profile.write_text("{", encoding="utf-8")
        cases = [
            (("apply", "--value", "preset=tiny"), errors.SLIM_PROFILE_INVALID),
            (("apply", "--value", "need=teleport"), errors.SLIM_PROFILE_INVALID),
            (("apply", "--value", "keep=com.apple.unknownd"), errors.SLIM_PROFILE_INVALID),
            (("apply", "--value", f"profile={bad_profile}"), errors.SLIM_PROFILE_INVALID),
            (("apply", "--value", f"profile={bad_profile}", "--value", "preset=stock"),
             errors.SLIM_PROFILE_INVALID),
            (("apply", "--value", "reboot=maybe"), errors.FLOW_COMMAND_INVALID),
            (("verify", "--value", "disable=nope"), errors.SLIM_PROFILE_INVALID),
            (("enable", "--value", "ids=home"), errors.UNSUPPORTED_CAPABILITY),
            (("disable",), errors.INVALID_VALUE),
            (("toggle",), errors.INVALID_SIMULATOR_ACTION),
        ]
        for argv, expected in cases:
            with self.subTest(argv=argv):
                code, payload = self.ios(*argv)
                self.assertEqual(code, 2, payload)
                self.assertFalse(payload["ok"])
                self.assertEqual(payload["error_code"], expected)
                self.assertTrue(payload["error"])
                self.assertTrue(payload["hint"])
        self.assertFalse(self.store_path().exists())
        self.assertFalse(self.state_file().exists())

    def test_device_errors_through_the_cli(self) -> None:
        self.set_device("Booted")
        code, payload = self.ios("apply", "--value", "preset=stock", "--value", "disable=home")
        self.assertEqual((code, payload["error_code"]), (2, errors.SIMULATOR_MUST_BE_SHUTDOWN))
        self.assertTrue(payload["hint"])
        self.patch_fake(slim_overrides_lost=True)
        code, payload = self.ios("apply", "--value", "preset=stock", "--value", "disable=home",
                                 "--value", "reboot=true")
        self.assertEqual((code, payload["error_code"]), (2, errors.SLIM_NOT_PERSISTED))
        self.assertEqual(payload["labels"], HOME)
        self.assertTrue(payload["error"] and payload["hint"])
        self.set_device("Shutdown", runtime="com.apple.CoreSimulator.SimRuntime.iOS-18-3")
        code, payload = self.ios("apply")
        self.assertEqual((code, payload["error_code"]), (2, errors.SLIM_UNSUPPORTED_RUNTIME))
        self.assertTrue(payload["error"] and payload["hint"])
        code, payload = self.run_cli("--adb", str(FAKE_ADB), "--serial", "emulator-5554",
                                     "simulator", "slim", "show")
        self.assertEqual((code, payload["error_code"]), (2, errors.UNSUPPORTED_CAPABILITY))
        self.assertTrue(payload["hint"])

    def test_capability_is_listed(self) -> None:
        from autonom_lib import providers
        self.assertIn("simulator.slim", providers.SEMANTIC_CAPABILITIES)
        ios = providers.LocalDeviceSession(self.target, {"tooling": {"idb": {"state": "ready"}}})
        with mock.patch.object(providers.LocalDeviceSession, "_device_class",
                               return_value="simulator"):
            found = {item.name: item for item in ios.capabilities().capabilities}
        self.assertEqual(found["simulator.slim"].state, "available")
        android = providers.LocalDeviceSession(
            Target(ANDROID, "emulator-5554", str(FAKE_ADB), {}), {})
        found = {item.name: item for item in android.capabilities().capabilities}
        self.assertEqual(found["simulator.slim"].state, "unavailable")


class DocsTests(unittest.TestCase):
    """What the docs and skills say about slimming matches the code."""

    def read(self, path: str) -> str:
        return " ".join((ROOT / path).read_text(encoding="utf-8").split())

    SKILLS = ("plugins/autonom/skills/ios-project-setup/SKILL.md",
              "plugins/autonom/skills/mobile-session/SKILL.md")
    GUIDES = ("README.md", "docs/USAGE.md", "docs/ARCHITECTURE.md", *SKILLS)

    def test_the_measured_figures_are_the_same_everywhere(self) -> None:
        stock, optimized, minimal = "1700 MB", "535 MB", "450 MB"
        # Not the changelog: it keeps the figures of its time.
        for path in ("docs/ARCHITECTURE.md", "docs/USAGE.md",
                     "plugins/autonom/skills/mobile-session/SKILL.md"):
            text = self.read(path)
            for figure in (stock, optimized, minimal):
                with self.subTest(path=path, figure=figure):
                    self.assertIn(f"about {figure}", text)
        for path in ("README.md", "plugins/autonom/skills/autonom/references/system-map.md"):
            with self.subTest(path=path):
                self.assertRegex(self.read(path), f"about {minimal} [a-z ]*instead of {stock}")

    def test_a_fixed_id_goes_into_the_field_that_takes_it(self) -> None:
        for path in (*self.SKILLS, "docs/USAGE.md"):
            with self.subTest(path=path):
                text = self.read(path)
                self.assertRegex(text, r"category id in `enable`")
                self.assertRegex(text, r"feature id in `need`")
                self.assertRegex(text, r"label in `keep`")
                self.assertNotIn("add it to the profile's `need`", text)

    def test_every_setting_in_an_example_is_one_the_validator_takes(self) -> None:
        found = 0
        for path in self.GUIDES:
            for field, names in re.findall(r"\b(need|enable|disable|keep)=([a-z][\w.,-]*)",
                                           self.read(path)):
                found += 1
                with self.subTest(path=path, field=field, names=names):
                    ios_slim.validate_profile({field: names.rstrip(".,")})
        self.assertGreater(found, 3)

    def test_the_protected_services_are_named_with_a_reason(self) -> None:
        text = self.read("docs/ARCHITECTURE.md")
        for label in catalog.PROTECTED:
            self.assertIn(f"`{label}`", text)

    def test_the_new_fields_and_codes_are_documented(self) -> None:
        compatibility = self.read("docs/COMPATIBILITY.md")
        row = next(line for line in (ROOT / "docs/COMPATIBILITY.md").read_text(
            encoding="utf-8").splitlines() if line.startswith("| `slim_not_persisted`"))
        self.assertIn("devices boot --slim", row)
        self.assertIn("session start --slim", row)
        for word in ("skipped_changed", "store_written", "simulator_state", "not_persisted",
                     "readable: false", "live_changed", "outside_catalog", "measured_mb",
                     *(f"`{key}`" for key in ios_slim.catalog_reply())):
            self.assertIn(word, compatibility)
        usage = self.read("docs/USAGE.md")
        for word in ("skipped_changed", "store_written", "simulator_state", "not_persisted"):
            self.assertIn(word, usage)


if __name__ == "__main__":
    unittest.main()
