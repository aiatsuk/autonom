"""`simulator slim` when something goes wrong halfway, and what it records then.

A live change that stops early, a simulator that is slow to shut down, entries of
other software in the store, services that need each other. Hermetic like
test_ios_slim.py: the fake `simctl` and a temporary override store.
"""
from __future__ import annotations

import datetime
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from autonom_lib import errors, ios_simctl, ios_slim, simulator, simulator_slim  # noqa: E402
from autonom_lib import ios_slim_catalog as catalog  # noqa: E402

try:
    from test_ios_slim import HOME, SEARCH, SMALL, UDID, SlimBase  # noqa: E402
except ImportError:  # direct `python3 -m unittest tests.test_...` runs
    from tests.test_ios_slim import HOME, SEARCH, SMALL, UDID, SlimBase  # noqa: E402

NUMBER = "com.example.foreign.number"  # launchd drops such an entry when it writes
PROTECTED = min(ios_slim.PROTECTED_LABELS)
TIMED_OUT = subprocess.TimeoutExpired(["/usr/bin/xcrun", "simctl"], 60)


class FailureBase(SlimBase):
    def in_turn(self, module, name: str, *outcomes) -> mock._patch:
        """Patch a function: per call an error to raise, or None for the real one.
        After the last outcome every call is real."""
        real, left = getattr(module, name), list(outcomes)

        def call(*args, **kwargs):
            outcome = left.pop(0) if left else None
            if outcome is not None:
                raise outcome
            return real(*args, **kwargs)
        return mock.patch.object(module, name, side_effect=call)

    def damage_the_state_file(self) -> None:
        self.state_file().parent.mkdir(parents=True, exist_ok=True)
        self.state_file().write_text("{", encoding="utf-8")


class LiveChangeTests(FailureBase):
    """`enable` and `disable` that end before their last step."""

    def no_answer(self) -> errors.AutonomError:
        return errors.AutonomError(errors.BACKEND_FAILED, "no answer", "Wait and retry.")

    def test_a_read_back_that_fails_leaves_a_record_of_the_change(self) -> None:
        self.set_device("Booted")
        self.set_launchd(loaded=HOME)
        with self.in_turn(ios_simctl, "launchd_overrides", self.no_answer()):
            error = self.slim_error("disable", ids="home")
        self.assertEqual(error.message, "no answer")
        self.assertEqual((error.extra["live_changed"], error.extra["live_recorded"]),
                         (True, True))
        self.assertEqual(error.extra["live_disabled"], HOME)
        self.assertIn(HOME[0], error.hint)
        self.assertIn(f"simulator slim restore --platform ios --udid {UDID}", error.hint)
        self.assertEqual(ios_slim.disabled_in(self.store()), set(HOME))
        self.assertEqual((self.saved()["disabled"], self.saved()["live"]["disabled"]),
                         (HOME, HOME))
        self.slim("restore", reboot="true")
        self.assertEqual((self.launchd_disabled(), self.store()), (set(), {}))

    def test_the_same_for_enable(self) -> None:
        self.write_store({label: True for label in HOME})
        self.set_device("Booted")
        self.set_launchd(disabled=HOME)
        with self.in_turn(ios_simctl, "launchd_overrides", None, self.no_answer()):
            error = self.slim_error("enable", ids="home")
        self.assertEqual(error.extra["live_enabled"], HOME)
        self.assertEqual(ios_slim.disabled_in(self.store()), set())
        self.assertEqual(self.saved()["previous"], dict.fromkeys(HOME, True))
        self.slim("restore", reboot="true")
        self.assertEqual(self.launchd_disabled(), set(HOME))

    def test_an_interrupt_leaves_a_record_of_what_was_done(self) -> None:
        self.set_device("Booted")
        self.set_launchd(loaded=HOME)
        with self.in_turn(ios_simctl, "launchd_override", None, KeyboardInterrupt()), \
                self.assertRaises(KeyboardInterrupt):
            self.slim("disable", ids="home")
        self.assertEqual(self.launchd_disabled(), {HOME[0]})
        self.assertEqual(ios_slim.disabled_in(self.store()), {HOME[0]})
        self.assertEqual(self.saved()["live"]["disabled"], [HOME[0]])
        self.assertEqual(self.saved()["disabled"], [HOME[0]])
        # the call that was cut off is recorded too: launchd may still carry it out
        self.assertEqual(self.saved()["pending"], {HOME[1]: True})
        self.assertTrue(self.slim("verify")["ok"])
        result = self.slim("restore", reboot="true")
        self.assertEqual((result["changed"], result["skipped_changed"]), (1, []))
        self.assertEqual((self.launchd_disabled(), self.store()), (set(), {}))

    def test_a_call_that_launchd_carries_out_after_the_interrupt_can_be_undone(self) -> None:
        real = ios_simctl.launchd_override
        for action, before in (("disable", {}), ("enable", dict.fromkeys(HOME, True))):
            with self.subTest(action=action):
                self.write_store(before)
                self.set_device("Booted")
                self.set_launchd(disabled=before)
                late = []

                def interrupted(*args, **kwargs):
                    late.append((args, kwargs))
                    raise KeyboardInterrupt
                with mock.patch.object(ios_simctl, "launchd_override", side_effect=interrupted), \
                        self.assertRaises(KeyboardInterrupt):
                    self.slim(action, ids="home")
                self.assertEqual(self.store(), before)
                for args, kwargs in late:
                    real(*args, **kwargs)
                self.assertNotEqual(self.store(), before)
                self.slim("restore", reboot="true")
                self.assertEqual((self.store(), self.launchd_disabled()), (before, set(before)))

    def test_a_recorded_service_keeps_its_record_when_a_call_is_cut_off(self) -> None:
        self.slim("apply", **SMALL)
        self.patch_fake(launchd={UDID: {"disabled": dict.fromkeys(HOME, True)}})
        self.set_device("Booted")
        with self.in_turn(ios_simctl, "launchd_override", KeyboardInterrupt()), \
                self.assertRaises(KeyboardInterrupt):
            self.slim("enable", ids="home")
        self.assertEqual(self.saved()["written"], dict.fromkeys(HOME, True))
        self.slim("restore", reboot="true")
        self.assertEqual((self.launchd_disabled(), self.store()), (set(), {}))

    def test_a_late_call_is_undone_also_for_a_service_that_was_switched_before(self) -> None:
        self.set_device("Booted")
        real = ios_simctl.launchd_override
        for late in (True, False):
            with self.subTest(late=late):
                self.slim("disable", ids=HOME[0])
                self.slim("enable", ids=HOME[0])
                calls = []

                def interrupted(*args, **kwargs):
                    calls.append((args, kwargs))
                    raise KeyboardInterrupt
                with mock.patch.object(ios_simctl, "launchd_override", side_effect=interrupted), \
                        self.assertRaises(KeyboardInterrupt):
                    self.slim("disable", ids=HOME[0])
                for args, kwargs in calls if late else ():
                    real(*args, **kwargs)
                self.assertEqual(self.launchd_disabled(), {HOME[0]} if late else set())
                self.slim("restore", reboot="true")
                self.assertEqual((self.launchd_disabled(), self.store()), (set(), {}))

    def test_a_late_call_that_a_later_command_finds_done_is_settled(self) -> None:
        self.set_device("Booted")
        with self.in_turn(ios_simctl, "launchd_override", KeyboardInterrupt()), \
                self.assertRaises(KeyboardInterrupt):
            self.slim("disable", ids=HOME[0])
        ios_simctl.launchd_override(self.target.tool, UDID, HOME[0], disabled=True)
        self.slim("disable", ids=HOME[0])
        self.assertEqual((self.saved()["pending"], self.saved()["written"]), ({}, {HOME[0]: True}))
        self.slim("restore", reboot="true")
        self.assertEqual((self.launchd_disabled(), self.store()), (set(), {}))

    def cut_off(self, verb: str, outcome: BaseException):
        """`launchctl <verb>` of the first service ends with ``outcome``: (the patch,
        a function that makes launchd carry the call out after all)."""
        real, late = ios_simctl.run_simctl, []

        def run(xcrun, args, **kwargs):
            if args[2:4] == ["launchctl", verb] and args[4].endswith("/" + HOME[0]):
                late.append((xcrun, args, kwargs))
                raise outcome
            return real(xcrun, args, **kwargs)

        def carry_out() -> None:
            while late:
                xcrun, args, kwargs = late.pop()
                real(xcrun, args, **kwargs)
        return mock.patch.object(ios_simctl, "run_simctl", side_effect=run), carry_out

    def test_a_late_call_that_lands_while_the_record_is_made_is_in_it(self) -> None:
        looks = {"time-out": (simulator_slim._Simulator, "disabled", TIMED_OUT),
                 "Ctrl-C": (simulator_slim._LiveChange, "_switched_so_far", KeyboardInterrupt())}
        for verb, before in (("disable", {}), ("enable", dict.fromkeys(HOME, True)),
                             ("enable", None)):  # None: Autonom itself switched them off
            for name, (owner, look, outcome) in looks.items():
                with self.subTest(verb=verb, before=before, name=name):
                    self.set_device("Booted")
                    self.write_store(before or {})
                    self.set_launchd(disabled=before or ())
                    if before is None:
                        self.slim("disable", ids="home")
                    cut, carry_out = self.cut_off(verb, outcome)
                    real = getattr(owner, look)

                    def then_it_lands(this, real=real, carry_out=carry_out):
                        seen = real(this)
                        carry_out()
                        return seen
                    with cut, mock.patch.object(owner, look, then_it_lands):
                        if name == "Ctrl-C":
                            with self.assertRaises(KeyboardInterrupt):
                                self.slim(verb, ids="home")
                        else:
                            self.assertFalse(self.slim(verb, ids="home")["verified"])
                    self.assertEqual(HOME[0] in self.launchd_disabled(), verb == "disable")
                    result = self.slim("restore", reboot="true")
                    self.assertEqual((result["skipped_changed"], result["verified"]), ([], True))
                    self.assertEqual((self.store(), self.launchd_disabled()),
                                     (before or {}, set(before or ())))

    def test_a_call_that_ran_out_of_time_is_recorded_although_the_command_ends(self) -> None:
        self.set_device("Booted")
        real, late = ios_simctl.run_simctl, []

        def slow(xcrun, args, **kwargs):
            if args[2:4] == ["launchctl", "disable"] and args[4].endswith(HOME[0]):
                late.append((xcrun, args, kwargs))
                raise TIMED_OUT
            return real(xcrun, args, **kwargs)
        with mock.patch.object(ios_simctl, "run_simctl", side_effect=slow):
            result = self.slim("disable", ids="home")
        self.assertEqual((result["still_enabled"], result["verified"]), ([HOME[0]], False))
        for xcrun, args, kwargs in late:
            real(xcrun, args, **kwargs)
        self.assertEqual(self.launchd_disabled(), set(HOME))
        self.slim("restore", reboot="true")
        self.assertEqual((self.launchd_disabled(), self.store()), (set(), {}))

    def test_a_process_that_is_killed_leaves_the_record(self) -> None:
        self.set_device("Booted")

        def killed(*_args, **_kwargs):
            raise SystemExit(143)
        # what a kill leaves is what is on disk before any cleaning up
        with self.in_turn(ios_simctl, "launchd_override", None, None, SystemExit(143)), \
                mock.patch.object(simulator_slim._LiveChange, "finish", side_effect=killed), \
                self.assertRaises(SystemExit):
            self.slim("disable", ids="home")
        self.assertEqual(self.launchd_disabled(), set(HOME[:2]))
        self.slim("restore", reboot="true")
        self.assertEqual((self.launchd_disabled(), self.store()), (set(), {}))

    def test_a_store_that_cannot_be_replaced_afterwards_leaves_the_record(self) -> None:
        self.write_store({NUMBER: 7})
        self.set_device("Booted")
        failure = errors.AutonomError(errors.BACKEND_FAILED, "the list cannot be written", "Retry.")
        with mock.patch.object(ios_slim, "write_store", side_effect=failure):
            error = self.slim_error("disable", ids="home")
        self.assertEqual((error.extra["live_disabled"], error.extra["live_recorded"]),
                         (HOME, True))
        self.assertIn("simulator slim restore", error.hint)
        self.slim("restore", reboot="true")
        self.assertEqual(self.launchd_disabled(), set())

    def test_an_interrupt_between_the_two_files_is_covered_too(self) -> None:
        self.set_device("Booted")
        with self.in_turn(ios_slim, "write_state", None, KeyboardInterrupt()), \
                self.assertRaises(KeyboardInterrupt):
            self.slim("disable", ids="home")
        self.assertEqual(ios_slim.disabled_in(self.store()), set(HOME))
        self.assertEqual((self.saved()["disabled"], self.saved()["pending"]), (HOME, {}))
        # `apply` has changed nothing else yet, so it goes back
        self.set_device("Shutdown")
        before, record = self.store(), self.saved()
        with self.in_turn(ios_slim, "write_state", KeyboardInterrupt()), \
                self.assertRaises(KeyboardInterrupt):
            self.slim("apply", preset="stock", disable="search")
        self.assertEqual((self.store(), self.saved()), (before, record))

    def test_an_interrupt_after_a_file_was_finished_leaves_the_pair_as_written(self) -> None:
        def then_interrupted(name, skip=0):
            real, left = getattr(ios_slim, name), [None] * skip

            def call(*args, **kwargs):
                if left:
                    left.pop()
                    return real(*args, **kwargs)
                patcher.stop()
                real(*args, **kwargs)
                raise KeyboardInterrupt
            patcher = mock.patch.object(ios_slim, name, side_effect=call)
            patcher.start()
        # the state file was written
        then_interrupted("write_state")
        with self.assertRaises(KeyboardInterrupt):
            self.slim("apply", **SMALL)
        self.assertEqual(ios_slim.disabled_in(self.store()), set(HOME))
        self.assertEqual(self.saved()["disabled"], HOME)
        # a live change that had not begun yet leaves the record as it was
        self.patch_fake(launchd={UDID: {"disabled": dict.fromkeys(HOME, True)}})
        self.set_device("Booted")
        before = self.saved()
        then_interrupted("write_state")
        with self.assertRaises(KeyboardInterrupt):
            self.slim("enable", ids="home")
        self.assertEqual(self.saved(), before)
        # and one that was done keeps the earlier values
        then_interrupted("write_state", skip=1)
        with self.assertRaises(KeyboardInterrupt):
            self.slim("enable", ids="home")
        self.assertEqual(self.saved()["pending"], {})
        self.assertEqual(self.saved()["previous"], dict.fromkeys(HOME))
        self.assertEqual(self.saved()["live"], {"enabled": HOME, "disabled": []})
        # the state file was removed
        self.set_device("Shutdown")
        then_interrupted("delete_state")
        with self.assertRaises(KeyboardInterrupt):
            self.slim("restore")
        self.assertEqual((self.store(), self.state_file().exists()), ({}, False))

    def test_an_interrupted_call_that_launchd_carried_out_counts(self) -> None:
        self.set_device("Booted")
        real = ios_simctl.launchd_override

        def interrupted(*args, **kwargs):
            real(*args, **kwargs)
            raise KeyboardInterrupt
        with mock.patch.object(ios_simctl, "launchd_override", side_effect=interrupted), \
                self.assertRaises(KeyboardInterrupt):
            self.slim("disable", ids="home")
        self.assertEqual(self.saved()["disabled"], [HOME[0]])

    def test_a_service_somebody_else_lifted_meanwhile_is_not_called_disabled(self) -> None:
        self.write_store({HOME[0]: True})
        self.set_device("Booted")

        def lifted(*_args, **_kwargs):
            self.write_store({HOME[0]: False})
            raise KeyboardInterrupt
        with mock.patch.object(ios_simctl, "launchd_override", side_effect=lifted), \
                self.assertRaises(KeyboardInterrupt):
            self.slim("disable", ids="home")
        self.assertEqual(self.store(), {HOME[0]: False})

    def test_a_failure_before_the_first_change_changes_nothing(self) -> None:
        self.set_device("Booted")
        with self.in_turn(ios_simctl, "launchd_services", KeyboardInterrupt()), \
                self.assertRaises(KeyboardInterrupt):
            self.slim("disable", ids="home")
        self.assertFalse(self.state_file().exists())
        self.assertFalse(self.store_path().exists())

    def test_services_that_were_off_already_are_not_called_changed(self) -> None:
        self.write_store(dict.fromkeys(HOME, True))
        self.set_device("Booted")
        self.set_launchd(disabled=HOME)
        with self.in_turn(ios_simctl, "launchd_overrides", self.no_answer()):
            error = self.slim_error("disable", ids="home")
        self.assertNotIn("live_changed", error.extra)
        self.assertEqual(error.hint, "Wait and retry.")
        self.assertFalse(self.state_file().exists())

    def test_a_second_command_waits_and_then_says_that_it_changed_nothing(self) -> None:
        self.set_device("Booted")
        real, refused = ios_simctl.launchd_override, []

        def another_one_meanwhile(*args, **kwargs):
            if not refused:
                profile = self.root / "home.json"
                profile.write_text('{"schema": "autonom.slim-profile/v1"}', encoding="utf-8")
                for command in (lambda: self.slim("enable", ids="home"),
                                lambda: self.slim("restore", reboot="true"),
                                lambda: self.slim("apply", preset="stock", reboot="true"),
                                lambda: simulator_slim.boot(self.target, str(profile))):
                    with self.assertRaises(errors.AutonomError) as caught:
                        command()
                    refused.append(caught.exception)
                self.assertFalse(self.slim("show")["persistent"] is None, "reading is no conflict")
            return real(*args, **kwargs)
        with mock.patch.object(simulator_slim, "LOCK_WAIT", 0), \
                mock.patch.object(ios_simctl, "launchd_override",
                                  side_effect=another_one_meanwhile):
            self.assertTrue(self.slim("disable", ids="home")["verified"])
        self.assertEqual({(error.code, "nothing was changed" in error.message)
                          for error in refused}, {(errors.BACKEND_FAILED, True)})
        self.assertEqual((len(refused), self.saved()["disabled"]), (4, HOME))
        # the lock went with the command
        self.assertTrue(self.slim("restore", reboot="true")["verified"])

    def test_a_wrong_setting_is_refused_without_waiting_for_the_other_command(self) -> None:
        self.set_device("Booted")
        for action, values in (("apply", {"preset": "tiny"}), ("enable", {"ids": ""}),
                               ("disable", {"ids": "home", "force": "perhaps"}),
                               ("restore", {"reboot": "perhaps"})):
            with self.subTest(action=action), simulator_slim._alone(self.target):
                error = self.slim_error(action, **values)
                self.assertNotIn("another command", error.message)
        self.assertEqual(self.launchctl_calls("disable", "enable"), [])

    def test_a_folder_that_cannot_be_written_is_refused_before_any_change(self) -> None:
        self.set_device("Booted")
        self.state_file().parent.parent.mkdir(parents=True, exist_ok=True)
        self.state_file().parent.write_text("a file, not a folder", encoding="utf-8")
        for action, values in (("disable", {"ids": "home"}),
                               ("apply", {**SMALL, "reboot": "true"})):
            error = self.slim_error(action, **values)
            self.assertEqual(error.code, errors.BACKEND_FAILED)
            self.assertIn("nothing was changed", error.message)
        self.assertEqual(self.lifecycle() + self.launchctl_calls("disable"), [])

    def test_an_error_offers_no_undo_for_what_is_back_at_its_earlier_entry(self) -> None:
        self.write_store(dict.fromkeys(HOME, False))
        self.set_device("Booted")
        self.slim("disable", ids="home")
        with self.in_turn(ios_simctl, "launchd_override", None, self.no_answer()):
            error = self.slim_error("enable", ids="home")
        self.assertEqual(error.extra["live_enabled"], [HOME[0]])
        self.assertNotIn("undoes this", error.hint)
        self.assertEqual(sorted(self.saved()["previous"]), HOME[1:])

    def test_an_entry_launchd_drops_after_the_record_was_written_comes_back(self) -> None:
        self.write_store({NUMBER: 7})
        self.set_device("Booted")
        real = ios_slim.write_state

        def then_launchd_writes(udid, state):
            real(udid, state)
            if not state["pending"]:  # the last record of the command
                self.write_store(dict.fromkeys(HOME, True))
        with mock.patch.object(ios_slim, "write_state", side_effect=then_launchd_writes):
            self.slim("disable", ids="home")
        self.assertEqual(self.store(), {NUMBER: 7, **dict.fromkeys(HOME, True)})

    def test_an_entry_somebody_else_writes_meanwhile_stays(self) -> None:
        self.write_store({NUMBER: 7})
        self.set_device("Booted")
        real = ios_simctl.launchd_overrides

        def meanwhile(*args):
            self.write_store({**self.store(), NUMBER: 8})
            return real(*args)
        with mock.patch.object(ios_simctl, "launchd_overrides", side_effect=meanwhile):
            self.slim("disable", ids="home")
        self.assertEqual(self.store()[NUMBER], 8)

    def test_a_service_launchd_refuses_to_enable_is_not_called_enabled(self) -> None:
        self.write_store({HOME[0]: True})
        self.set_device("Booted")
        self.set_launchd(disabled=[HOME[0]])
        self.runtime_root(HOME[0])
        with mock.patch.object(ios_simctl, "launchd_override", return_value=False):
            result = self.slim("enable", ids=HOME[0])
        self.assertEqual((result["not_started"], result["still_disabled"], result["verified"]),
                         ([], [HOME[0]], False))
        self.assertNotIn("warnings", result)

    def test_a_service_is_stopped_although_its_disable_call_got_no_answer(self) -> None:
        self.set_device("Booted")
        self.set_launchd(loaded=HOME)
        real = ios_simctl.launchd_override

        def unanswered(xcrun, udid, label, **kwargs):
            done = real(xcrun, udid, label, **kwargs)
            return done and label != HOME[1]
        with mock.patch.object(ios_simctl, "launchd_override", side_effect=unanswered):
            result = self.slim("disable", ids="home")
        self.assertEqual((result["stopped"], result["still_running"]), (HOME, []))
        self.assertCountEqual([argv[1] for argv in self.launchctl_calls("bootout")],
                              [f"user/foreground/{label}" for label in HOME])
        self.assertEqual(self.fake()["launchd"][UDID]["loaded"], [])

    def test_an_unusable_state_file_is_refused_before_any_change(self) -> None:
        self.set_device("Booted")
        self.damage_the_state_file()
        for action in ("enable", "disable"):
            with self.subTest(action=action):
                error = self.slim_error(action, ids="home")
                self.assertEqual(error.code, errors.BACKEND_FAILED)
                self.assertEqual(error.extra["state_file"], str(self.state_file()))
                self.assertIn("all=true", error.hint)
        self.assertEqual(self.launchctl_calls("enable", "disable", "bootout", "bootstrap"), [])
        self.assertEqual(self.state_file().read_text(encoding="utf-8"), "{")


class RecordTests(FailureBase):
    """What the state file says after several commands."""

    def test_the_number_one_is_not_the_boolean_true(self) -> None:
        # launchd takes only the boolean, so the entry 1 leaves the service on
        self.write_store({HOME[0]: 1})
        self.slim("apply", **SMALL)
        self.assertIs(self.store()[HOME[0]], True)
        self.assertEqual(self.saved()["previous"][HOME[0]], 1)
        self.assertNotIsInstance(self.saved()["previous"][HOME[0]], bool)
        self.write_store({**self.store(), HOME[1]: 1})  # somebody else, since
        result = self.slim("restore")
        self.assertEqual(result["skipped_changed"], [HOME[1]])
        self.assertEqual(self.store(), {HOME[0]: 1, HOME[1]: 1})
        self.assertNotIsInstance(self.store()[HOME[0]], bool)

    def test_an_earlier_value_json_cannot_hold_counts_as_no_entry(self) -> None:
        odd = [datetime.datetime(2026, 1, 1), b"data", {"a": 1}]
        self.write_store(dict(zip(HOME, odd)))
        self.slim("apply", **SMALL)
        self.assertEqual(self.saved()["previous"], dict.fromkeys(HOME))
        self.assertEqual(self.slim("restore")["changed"], len(HOME))
        self.assertEqual(self.store(), {})

    def test_the_last_live_change_of_a_service_is_the_one_that_counts(self) -> None:
        self.slim("apply", **SMALL)
        self.patch_fake(launchd={UDID: {"disabled": dict.fromkeys(HOME, True)}})
        self.set_device("Booted")
        self.slim("enable", ids=HOME[0])
        self.assertEqual(self.saved()["live"], {"enabled": [HOME[0]], "disabled": []})
        self.assertEqual(self.slim("verify")["expected_disabled"], len(HOME) - 1)
        self.slim("disable", ids=HOME[0])
        self.assertEqual(self.saved()["live"], {"enabled": [], "disabled": [HOME[0]]})
        self.assertTrue(self.slim("verify")["ok"])
        # an `apply` that finds nothing to change ends the live lists as well
        self.assertEqual(self.slim("apply", **SMALL)["changed"], 0)
        self.assertEqual(self.saved()["live"], {"enabled": [], "disabled": []})

    def test_apply_forgets_an_entry_that_somebody_else_changed(self) -> None:
        self.slim("apply", **SMALL)
        self.write_store({**self.store(), HOME[0]: False})
        self.slim("apply", preset="stock", disable="search")
        self.assertNotIn(HOME[0], self.saved()["previous"])
        self.slim("restore")
        self.assertEqual(self.store(), {HOME[0]: False})

    def test_restore_all_does_not_call_skipped_what_it_switched_on(self) -> None:
        gone = "com.example.earlier-catalog"
        self.slim("apply", **SMALL)
        state = self.saved()
        for key, value in (("previous", None), ("written", True)):
            state[key][gone] = value
        state["written"][HOME[0]] = False  # recorded as on, and off again since
        ios_slim.write_state(UDID, state)
        self.write_store({**self.store(), gone: "changed", "com.example.foreign": True})
        result = self.slim("restore", all="true", details="true")
        self.assertEqual(result["skipped_changed"], [gone])
        self.assertEqual(result["restored_labels"], HOME)
        self.assertEqual(self.store(), {HOME[0]: False, gone: "changed",
                                        "com.example.foreign": True})
        self.write_store({gone: True})
        state["written"][gone] = False
        ios_slim.write_state(UDID, state)
        self.assertEqual(self.slim("restore", all="true")["skipped_changed"], HOME)
        self.assertEqual(self.store(), {gone: False})

    def test_entries_launchd_drops_come_back_also_when_nothing_changes(self) -> None:
        foreign = {NUMBER: 7, "com.example.foreign.off": True}
        self.write_store({**dict.fromkeys(HOME, True), **foreign})
        self.set_device("Booted")
        self.set_launchd(disabled=[*HOME, "com.example.foreign.off"])
        self.assertEqual(self.slim("disable", ids="home")["store_updated"], 0)
        self.assertEqual(self.store(), {**dict.fromkeys(HOME, True), **foreign})
        self.assertFalse(self.state_file().exists(), "nothing to undo")

    def test_verify_says_when_the_record_is_from_another_catalog(self) -> None:
        self.slim("apply", **SMALL)
        self.assertNotIn("note", self.slim("verify"))
        state = self.saved()
        old_service = {**state, "previous": {**state["previous"], PROTECTED: None},
                       "disabled": sorted([*state["disabled"], PROTECTED])}
        old_id = {**state, "profile": {**state["profile"], "need": ["no-such-feature"]}}
        for name, content in (("service", old_service), ("id", old_id)):
            with self.subTest(names=name):
                ios_slim.write_state(UDID, content)
                note = self.slim("verify")["note"]
                self.assertIn("earlier version", note)
                self.assertIn(f"simulator slim apply --platform ios --udid {UDID}", note)
        self.assertNotIn("note", self.slim("verify", **SMALL), "settings were given")


class StoreAndLaunchdDifferTests(FailureBase):
    """The store and the running launchd need not say the same."""

    OTHER = "com.example.only-launchd-knows"

    def test_apply_lifts_what_only_one_of_them_has_off(self) -> None:
        values = {"preset": "stock", "disable": "search", "reboot": "true"}
        for store, launchd in (({HOME[0]: True}, []), ({}, [HOME[0]])):
            with self.subTest(store=store, launchd=launchd):
                self.write_store(store)
                self.set_device("Booted")
                self.set_launchd(disabled=launchd)
                self.assertTrue(self.slim("apply", **values)["verified"])
                self.assertIs(self.store()[HOME[0]], False)
                self.slim("restore", reboot="true")
                self.assertEqual(self.store(), store)

    def test_the_profile_wins_over_an_earlier_entry_that_was_off(self) -> None:
        # such a record is not written any more, but a state file may hold one
        self.slim("apply", **SMALL)
        state = self.saved()
        ios_slim.write_state(UDID, {**state, "status": "something else", "previous":
                                    {**state["previous"], HOME[0]: True}})
        self.assertEqual(self.slim("show")["state_file"]["status"], ios_slim.STATUS_APPLIED)
        self.slim("apply", preset="stock", disable="search")
        self.assertIs(self.store()[HOME[0]], False)

    def test_apply_brings_the_store_in_line_without_a_reboot(self) -> None:
        # launchd is as asked, and the next boot would follow the store
        for store, launchd, values in (({}, HOME, SMALL),
                                       (dict.fromkeys(HOME, True), [], {"preset": "stock"})):
            with self.subTest(store=store):
                self.write_store(store)
                self.set_device("Booted")
                self.set_launchd(disabled=launchd)
                result = self.slim("apply", **values)
                self.assertEqual((result["changed"], result["store_updated"],
                                  result["rebooted"], result["verified"]), (0, 3, False, True))
                self.assertEqual(ios_slim.disabled_in(self.store()), set(launchd))
                self.assertEqual(result["state_file"], str(self.state_file()))
                self.assertEqual(self.slim("apply", **values)["store_updated"], 0)
                self.slim("restore", reboot="true")
                self.assertEqual(self.store(), store)

    def test_boot_slim_does_the_same(self) -> None:
        profile = self.root / "home.json"
        profile.write_text('{"schema": "autonom.slim-profile/v1", "preset": "stock", '
                           '"disable": ["home"]}', encoding="utf-8")
        self.set_device("Booted")
        self.set_launchd(disabled=HOME)
        for note in ("brought in line", "nothing changed"):
            booted, block = simulator_slim.boot(self.target, str(profile))
            self.assertEqual((booted, block["changed"], block["verified"]), (False, 0, True))
            self.assertIn(note, block["note"])
            self.assertEqual(ios_slim.disabled_in(self.store()), set(HOME))

    def test_enable_lifts_what_only_the_store_has_off(self) -> None:
        self.write_store({HOME[0]: True})
        self.set_device("Booted")
        self.set_launchd(loaded=HOME)
        self.assertTrue(self.slim("enable", ids="home")["verified"])
        self.assertIs(self.store()[HOME[0]], False)
        # services that were on already belong to the live list too
        self.assertEqual(self.saved()["live"]["enabled"], HOME)

    def test_restore_brings_back_a_service_whose_entry_somebody_removed(self) -> None:
        self.set_device("Booted")
        self.slim("disable", ids="home")
        self.store_path().unlink()
        self.assertEqual(self.slim_error("restore").code, errors.SIMULATOR_MUST_BE_SHUTDOWN)
        result = self.slim("restore", reboot="true")
        self.assertEqual((result["skipped_changed"], result["rebooted"], result["verified"]),
                         (HOME, True, True))
        self.assertEqual((self.launchd_disabled(), self.state_file().exists()), (set(), False))

    def test_boot_slim_writes_no_store_for_a_runtime_that_does_not_keep_it(self) -> None:
        profile = self.root / "home.json"
        profile.write_text('{"schema": "autonom.slim-profile/v1", "preset": "stock", '
                           '"disable": ["home"]}', encoding="utf-8")
        self.set_device("Booted", "com.apple.CoreSimulator.SimRuntime.iOS-17-0")
        self.set_launchd(disabled=HOME)
        self.assertIn("nothing changed", simulator_slim.boot(self.target, str(profile))[1]["note"])
        self.assertFalse(self.store_path().exists() or self.state_file().exists())

    def test_boot_slim_says_so_when_a_shutdown_would_not_help(self) -> None:
        self.set_device("Booted", "com.apple.CoreSimulator.SimRuntime.iOS-17-0")
        with self.assertRaises(errors.AutonomError) as caught:
            simulator_slim.boot(self.target, "minimal")
        self.assertEqual(caught.exception.code, errors.SLIM_UNSUPPORTED_RUNTIME)

    def test_restore_all_lifts_what_only_launchd_has_off(self) -> None:
        self.set_device("Booted")
        self.set_launchd(disabled=[HOME[0]])
        result = self.slim("restore", all="true", reboot="true", details="true")
        self.assertEqual(result["restored_labels"], [HOME[0]])
        self.assertEqual(self.store(), {HOME[0]: False})

    def test_an_entry_launchd_writes_from_its_memory_stays(self) -> None:
        self.set_device("Booted")
        self.set_launchd(disabled=[self.OTHER])
        self.slim("disable", ids="home")
        self.assertEqual(self.store(), dict.fromkeys([*HOME, self.OTHER], True))
        self.assertNotIn(self.OTHER, self.saved()["previous"])

    def test_a_replacement_that_fails_leaves_no_temporary_file(self) -> None:
        path = self.root / "file"
        path.write_text("old", encoding="utf-8")
        before = sorted(self.root.iterdir())
        with mock.patch.object(ios_slim.os, "replace", side_effect=OSError(5, "I/O error")), \
                self.assertRaises(OSError):
            ios_slim.replace_file(path, b"new", 0o644)
        self.assertEqual(sorted(self.root.iterdir()), before)
        self.assertEqual(path.read_text(encoding="utf-8"), "old")


class ProtectedOffTests(FailureBase):
    """A service that has to stay on and is off, from an earlier version."""

    def test_enable_does_not_call_it_done(self) -> None:
        feature = next(item["id"] for item in catalog.FEATURES if PROTECTED in item["labels"])
        self.set_device("Booted")
        self.assertTrue(self.slim("enable", ids=feature)["verified"])
        self.set_launchd(disabled=[PROTECTED])
        result = self.slim("enable", ids=feature)
        self.assertEqual((result["still_disabled"], result["verified"]), ([PROTECTED], False))
        warning, = result["warnings"]
        self.assertEqual(warning["code"], "slim_protected_off")
        self.assertIn(PROTECTED, warning["error"])
        for way in ("simulator slim apply", "simulator slim restore"):
            self.assertIn(way, warning["hint"])
        self.assertEqual(self.launchd_disabled(), {PROTECTED})

    def test_disable_does_not_call_it_enabled(self) -> None:
        feature = next(item["id"] for item in catalog.FEATURES if PROTECTED in item["labels"]
                       and ios_slim.feature_labels(item["id"]))
        self.set_device("Booted")
        self.assertIn(PROTECTED, self.slim("disable", ids=feature)["still_enabled"])
        self.set_launchd(disabled=[PROTECTED])
        result = self.slim("disable", ids=feature)
        self.assertNotIn(PROTECTED, result["still_enabled"])
        self.assertIn("slim_protected_off", [item["code"] for item in result["warnings"]])
        self.assertIn(PROTECTED, self.launchd_disabled())

    def test_a_core_service_that_is_off_already_is_not_called_kept(self) -> None:
        self.set_device("Booted")
        for off, kept in (([], ["com.apple.apsd"]), (["com.apple.apsd"], [])):
            with self.subTest(off=off):
                self.set_launchd(disabled=off)
                result = self.slim("disable", ids="push")
                self.assertEqual((list(result["kept_core"]), result["still_enabled"]),
                                 (kept, kept))
                self.assertEqual("warnings" in result, bool(kept))

    def test_naming_it_says_how_to_get_it_back(self) -> None:
        for action in ("enable", "disable"):
            error = self.slim_error(action, ids=PROTECTED)
            self.assertIn(catalog.PROTECTED[PROTECTED], error.message)
            self.assertNotIn("never switched off", error.message)
            self.assertIn("restore --value all=true", error.hint)

    def test_restore_all_switches_it_on_without_a_usable_record(self) -> None:
        self.write_store({PROTECTED: True, HOME[0]: True, "com.example.foreign": True})
        self.damage_the_state_file()
        result = self.slim("restore", all="true", details="true")
        self.assertEqual(result["restored_labels"], sorted([PROTECTED, HOME[0]]))
        self.assertEqual(self.store(), {PROTECTED: False, HOME[0]: False,
                                        "com.example.foreign": True})


class PairTests(FailureBase):
    """A service that is on while the one it needs is off."""

    PAIR = next(pair for pair in catalog.PAIRS if pair["label"] in SEARCH)

    def check(self, warnings: list[dict]) -> None:
        self.assertEqual([item["code"] for item in warnings], ["slim_pair_split"])
        self.assertEqual(warnings[0]["service"], self.PAIR["needs"])
        for part in (self.PAIR["label"], self.PAIR["needs"], self.PAIR["effect"]):
            self.assertIn(part, warnings[0]["error"])
        self.assertIn("ids=" + self.PAIR["needs"], warnings[0]["hint"])

    def test_a_profile_that_splits_a_pair_is_carried_out_with_a_warning(self) -> None:
        values = {"preset": "stock", "disable": "search", "keep": self.PAIR["label"]}
        self.check(self.slim("apply", **values)["warnings"])
        self.assertNotIn(self.PAIR["label"], self.store())
        profile = self.root / "profile.json"
        ios_slim.replace_file(profile, (
            '{"schema": "autonom.slim-profile/v1", "preset": "stock", "disable": ["search"],'
            f' "keep": ["{self.PAIR["label"]}"]}}').encode(), 0o600)
        self.check(simulator_slim.boot(self.target, str(profile))[1]["warnings"])

    def test_live_changes_warn_about_the_pairs_they_touch(self) -> None:
        self.set_device("Booted")
        self.check(self.slim("disable", ids=self.PAIR["needs"])["warnings"])
        self.assertNotIn("warnings", self.slim("disable", ids="home"), "not its doing")
        self.assertNotIn("warnings", self.slim("disable", ids="search"))
        self.check(self.slim("enable", ids=self.PAIR["label"])["warnings"])
        self.assertNotIn("warnings", self.slim("enable", ids="core-spotlight"))

    def test_presets_split_none(self) -> None:
        for preset in ios_slim.PRESETS:
            self.assertEqual(ios_slim.split_pairs(ios_slim.resolve({"preset": preset})), [])


class ShutdownTests(FailureBase):
    def setUp(self) -> None:
        super().setUp()
        self.set_device("Booted")
        for patcher in (mock.patch.object(simulator_slim, "SHUTDOWN_WAIT", 0.2),
                        mock.patch.object(simulator_slim.time, "sleep")):
            patcher.start()
            self.addCleanup(patcher.stop)

    def looks(self, *states) -> mock._patch:
        """What the device list says after the shutdown, call by call; then the truth."""
        real, left = simulator_slim._Simulator.look, list(states)
        return mock.patch.object(
            simulator_slim._Simulator, "look", autospec=True,
            side_effect=lambda device: left.pop(0) if left else real(device))

    def test_shutting_down_and_a_list_that_cannot_be_read_are_waited_for(self) -> None:
        for states in (["Shutting Down", "Shutting Down"], [None], [None, "Shutting Down"]):
            with self.subTest(states=states), self.looks(*states):
                result = self.slim("apply", **SMALL, reboot="true")
                self.assertTrue(result["rebooted"] and result["verified"])
                self.slim("restore", reboot="true")

    def test_a_shutdown_that_timed_out_and_worked_counts(self) -> None:
        real = ios_simctl.shutdown

        def slow(*args):
            real(*args)
            raise TIMED_OUT
        with mock.patch.object(ios_simctl, "shutdown", side_effect=slow):
            result = self.slim("apply", **SMALL, reboot="true")
        self.assertTrue(result["rebooted"] and result["verified"])

    def test_a_simulator_that_got_stuck_is_booted_again(self) -> None:
        with mock.patch.object(simulator_slim._Simulator, "look",
                               return_value="Shutting Down"), \
                mock.patch.object(ios_simctl, "boot") as boot:
            error = self.slim_error("apply", **SMALL, reboot="true")
        self.assertEqual(error.code, errors.SIMULATOR_MUST_BE_SHUTDOWN)
        self.assertEqual(error.extra["state"], "Shutting Down")
        self.assertIn("nothing was written", error.message)
        boot.assert_called_once()
        self.assertFalse(self.store_path().exists())

    def test_one_that_never_went_down_is_left_alone(self) -> None:
        self.patch_fake(shutdown_ignored=True)
        with mock.patch.object(ios_simctl, "boot") as boot:
            error = self.slim_error("apply", **SMALL, reboot="true")
        self.assertEqual(error.extra["state"], "Booted")
        boot.assert_not_called()


class RebootTests(FailureBase):
    def test_a_reboot_gives_the_session_its_log_stream_back(self) -> None:
        self.set_device("Booted")
        extra = {"log_stream_restarted": True, "warnings": [{"code": "log_stream_stopped"}]}
        with mock.patch.object(simulator, "restart_session_log_stream",
                               side_effect=lambda *a, **k: dict(extra)) as restart:
            result = self.slim("apply", **SMALL, keep=[], reboot="true")
            restart.assert_called_once_with(self.target, cause="reboot")
            self.assertTrue(result["log_stream_restarted"])
            self.assertEqual(result["warnings"], [{"code": "log_stream_stopped"}])
            self.assertTrue(self.slim("restore", reboot="true")["log_stream_restarted"])
            self.assertEqual(restart.call_count, 2)
            # without a reboot there is nothing to bring back
            self.set_device("Shutdown")
            self.slim("apply", **SMALL)
            self.assertEqual(restart.call_count, 2)

    def test_a_write_that_fails_after_the_shutdown_says_that_it_rebooted(self) -> None:
        self.set_device("Booted")
        with mock.patch.object(simulator, "restart_session_log_stream",
                               return_value={}) as restart:
            with self.in_turn(ios_slim, "write_state", OSError(28, "No space")):
                error = self.slim_error("apply", **SMALL, reboot="true")
            self.assertEqual((error.extra["rebooted"], error.extra["simulator_state"]),
                             (True, "Booted"))
            self.assertIn("booted again", error.hint)
            with self.in_turn(ios_slim, "write_state", OSError(28, "No space")), \
                    self.in_turn(ios_simctl, "boot", TIMED_OUT):
                error = self.slim_error("apply", **SMALL, reboot="true")
            self.assertEqual((error.extra["rebooted"], error.extra["simulator_state"]),
                             (False, "Shutdown"))
            self.assertIn("devices boot", error.hint)
            restart.assert_called_once()

    def test_an_interrupt_while_writing_boots_the_simulator_again(self) -> None:
        self.set_device("Booted")
        with self.in_turn(ios_slim, "write_state", KeyboardInterrupt()), \
                self.assertRaises(KeyboardInterrupt):
            self.slim("apply", **SMALL, reboot="true")
        self.assertEqual(simulator_slim._Simulator(self.target).state, "Booted")

    def test_a_failed_boot_offers_only_the_ways_out_that_exist(self) -> None:
        def failed(call) -> errors.AutonomError:
            with self.in_turn(ios_simctl, "boot", TIMED_OUT):
                return call()
        self.set_device("Shutdown")
        error = failed(lambda: self.assert_boot_fails("stock"))
        self.assertIn("nothing was written", error.hint)
        self.assertNotIn("simulator slim restore", error.hint)
        self.assertFalse(error.extra["store_written"])
        self.set_device("Shutdown")
        self.slim("apply", **SMALL)
        error = failed(lambda: self.assert_boot_fails("optimized"))
        self.assertIn("already written", error.hint)
        self.assertIn("simulator slim restore", error.hint)
        self.set_device("Booted")
        self.set_launchd(disabled=ios_slim.disabled_in(self.store()))
        error = failed(lambda: self.slim_error("apply", preset="stock", reboot="true"))
        self.assertIn("already written", error.hint)
        self.assertNotIn("simulator slim restore", error.hint)

    def test_a_simulator_that_something_else_boots_meanwhile_is_not_called_done(self) -> None:
        real = ios_slim.write_store
        for action, values in (("apply", SMALL), ("restore", {})):
            with self.subTest(action=action):
                self.set_device("Shutdown")

                def and_boot(*args, **kwargs):
                    real(*args, **kwargs)
                    self.set_device("Booted")
                with mock.patch.object(ios_slim, "write_store", side_effect=and_boot):
                    error = self.slim_error(action, **values)
                self.assertEqual(error.code, errors.SIMULATOR_MUST_BE_SHUTDOWN)
                self.assertEqual((error.extra["store_written"], error.extra["simulator_state"]),
                                 (True, "Booted"))
                self.assertEqual(error.extra["state_file"],
                                 str(self.state_file()) if action == "apply" else None)
                self.assertIn("counts from the next boot", error.hint)

    def test_services_that_stay_off_after_the_record_went_have_a_way_out(self) -> None:
        for action, values in (("apply", {"preset": "stock"}), ("restore", {})):
            with self.subTest(action=action):
                self.patch_fake(slim_store_ignored=False)
                self.set_device("Shutdown")
                self.slim("apply", **SMALL)
                self.patch_fake(slim_store_ignored=True)
                self.set_device("Booted")
                self.set_launchd(disabled=HOME)
                with mock.patch.object(ios_simctl, "launchd_override", return_value=False):
                    error = self.slim_error(action, **values, reboot="true")
                self.assertEqual(error.code, errors.SLIM_NOT_PERSISTED)
                self.assertIn("all=true", error.hint)

    def assert_boot_fails(self, value: str) -> errors.AutonomError:
        with self.assertRaises(errors.AutonomError) as caught:
            simulator_slim.boot(self.target, value)
        return caught.exception

    def test_entries_of_other_software_survive_setting_services_one_by_one(self) -> None:
        foreign = {NUMBER: 7, "com.example.foreign.off": True}
        self.write_store(foreign)
        self.set_device("Booted")
        real, left = ios_simctl.boot, [True]

        def boot(*args, **kwargs):
            real(*args, **kwargs)
            if left:  # the first boot does not take the store over
                left.pop()
                self.set_launchd()
        with mock.patch.object(ios_simctl, "boot", side_effect=boot):
            result = self.slim("apply", **SMALL, reboot="true")
        self.assertEqual((result["fallback"], result["verified"]), (True, True))
        self.assertEqual(self.store(), {**foreign, **dict.fromkeys(HOME, True)})

    def test_a_failed_restore_of_everything_names_the_command_that_repeats_it(self) -> None:
        self.write_store({HOME[0]: True})
        self.set_device("Booted")
        self.set_launchd(disabled=[HOME[0]])
        with self.in_turn(ios_simctl, "boot", TIMED_OUT):
            error = self.slim_error("restore", all="true", reboot="true")
        self.assertIn(f"restore --platform ios --udid {UDID} --value all=true", error.hint)
        self.assertIsNone(error.extra["state_file"])

    def test_the_callers_timeout_reaches_the_boot(self) -> None:
        with mock.patch.object(ios_simctl, "boot", wraps=ios_simctl.boot) as boot:
            simulator_slim.boot(self.target, "stock", timeout=7)
        self.assertEqual(boot.call_args.kwargs["timeout"], 7)


class LaunchctlTests(FailureBase):
    def test_a_refusal_that_passes_is_tried_again(self) -> None:
        def result(code: int) -> subprocess.CompletedProcess:
            return subprocess.CompletedProcess([], code, "", "refused")
        for code, calls in ((124, 3), (89, 3), (143, 3), (149, 1), (1, 1)):
            with self.subTest(code=code), \
                    mock.patch.object(ios_simctl, "LAUNCHD_SETTLE_PAUSES", (0, 0)), \
                    mock.patch.object(ios_simctl, "run_simctl",
                                      return_value=result(code)) as run:
                with self.assertRaises(errors.AutonomError):
                    ios_simctl.launchd_overrides("xcrun", UDID)
                self.assertEqual(run.call_count, calls)

    def test_a_user_domain_that_cannot_be_read_is_still_used(self) -> None:
        self.set_device("Booted")
        self.set_launchd(loaded=HOME)
        for state, domain in (
                ({"simctl_fail": {f"simctl spawn {UDID} launchctl print user/foreground":
                                  [5, "Input/output error"]}}, "user/foreground"),
                ({"simctl_fail": {}, "launchd_one_domain": True}, "system")):
            with self.subTest(domain=domain):
                self.patch_fake(**state)
                self.log.unlink(missing_ok=True)
                self.slim("disable", ids=HOME[0])
                self.assertEqual(self.launchctl_calls("disable"),
                                 [["disable", f"{domain}/{HOME[0]}"]])


    def test_a_runtime_with_one_domain_gets_its_overrides_there(self) -> None:
        self.patch_fake(launchd_one_domain=True, slim_store_ignored=True)
        result = self.slim("apply", **SMALL)  # shut down: only the store is written
        self.assertEqual(result["verification"], "store_written")
        self.set_device("Booted")
        result = self.slim("apply", **SMALL, reboot="true")
        self.assertEqual((result["fallback"], result["verified"]), (True, True))
        self.assertEqual(self.launchctl_calls("disable"),
                         [["disable", f"system/{label}"] for label in HOME])


class MessageTests(FailureBase):
    def test_ids_that_say_nothing(self) -> None:
        self.set_device("Booted")
        for values, word in (({}, "missing"), ({"ids": None}, "missing"), ({"ids": ""}, "empty"),
                             ({"ids": " , "}, "empty"), ({"ids": []}, "empty"),
                             ({"ids": 5}, "not a list of names"),
                             ({"ids": ["home", 5]}, "not a list of names")):
            with self.subTest(values=values):
                error = self.slim_error("enable", **values)
                self.assertEqual(error.code, errors.INVALID_VALUE)
                self.assertIn(word, error.message)

    def test_a_shut_down_simulator_is_told_the_whole_apply_command(self) -> None:
        self.set_device("Shutdown")
        self.assertIn(f"autonom simulator slim apply --platform ios --udid {UDID}",
                      self.slim_error("disable", ids="home").hint)

    def test_suggest_checks_the_simulator_before_it_reads_the_app(self) -> None:
        from autonom_lib import ios_app_scan
        app = self.root / "Demo.app"
        app.mkdir()
        self.target = self.target.__class__(self.target.platform, "all", self.target.tool, {})
        with mock.patch.object(ios_app_scan, "scan") as scan:
            error = self.slim_error("suggest", app=str(app))
        self.assertEqual(error.code, errors.INVALID_VALUE)
        scan.assert_not_called()


if __name__ == "__main__":
    unittest.main()
