"""`simulator slim`: switch background services of one iOS Simulator off and on.

This module carries out the actions; what they decide comes from `ios_slim.py`.
There are two ways to change a simulator:

- `apply` and `restore` write launchd's override store while the simulator is
  shut down. One boot then takes over any number of changes. A booted simulator
  is only rebooted when the caller says so. When it is as asked already, `apply`
  only brings the store in line for the next boot.
- `enable` and `disable` use `launchctl` inside the booted simulator, one service
  after the other, without a reboot.

What an action promises:

- Every setting, id and boolean is checked before anything is changed.
- `apply` leaves the simulator as the profile says, also one that an earlier
  version slimmed: what that version switched off and the catalog no longer lists
  goes back to what it was before.
- Every service that Autonom switches is on record. `enable` and `disable` write
  the state file before they ask launchd for anything, so that `restore` can undo
  what was carried out, whatever ends the command. `apply` and `restore` write the
  store first and put it back when the state file cannot be written. Only a kill
  in the instant between these two files leaves a store without its record;
  `restore` with `all=true` works then too.
- Only one of these commands at a time changes a simulator.
- "Done" is said only after the overrides were read back from the running
  launchd. When a runtime ignores the store, the overrides are set one by one and
  the simulator boots once more; when that does not help either, the command
  fails and says what is left where.
- Once the store was written, a later failure names it and the ways out, because
  the next boot will act on it.
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import time
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Mapping

from . import errors, ios_simctl, ios_slim, simulator
from .platform import IOS, Target

CAPABILITY = "simulator.slim"
BOOT_TIMEOUT = 120
# Seconds to wait for "Shutdown" in the device list. `simctl shutdown` returns when the
# simulator is off, but the list may say "Shutting Down" for a moment longer.
SHUTDOWN_WAIT = 20
LOCK_WAIT = 30  # seconds to wait for another command that changes the same simulator
NAMED_IN_HINT = 8  # services a hint names before it only counts the others

Values = Mapping[str, Any]
Reply = dict[str, Any]


def run(target: Target | None, action: str, values: Values) -> Reply:
    """One action of `simulator slim`. ``target`` may be None for `presets` and
    for `suggest` with an app on disk."""
    if action == "presets":
        return {"control": "slim", "action": action, **ios_slim.catalog_reply()}
    if action not in _ACTIONS:
        raise errors.AutonomError(
            errors.INVALID_SIMULATOR_ACTION, f"simulator slim has no action '{action}'",
            "Actions: presets, " + ", ".join(_ACTIONS) + ".")
    carry_out, keys = _ACTIONS[action]
    unknown = sorted(str(key) for key in values if key not in keys)
    if unknown:
        raise ios_slim.profile_error(
            unknown[0], unknown[0], f"simulator slim {action} takes no value {{}}",
            "Values: " + ", ".join(keys) + "." if keys else f"{action} takes no values.")
    if target is not None and target.platform != IOS:
        raise refuse_android(target)
    if target is None and action != "suggest":
        raise _no_target()
    with _timeouts_reported():
        return {"control": "slim", "action": action, **carry_out(target, values)}


def refuse_android(target: Target | None = None) -> errors.AutonomError:
    """The refusal of slimming for anything but an iOS Simulator (returned, not
    raised)."""
    named = f" ({target.target_id})" if target is not None else ""
    return errors.AutonomError(
        errors.UNSUPPORTED_CAPABILITY,
        f"slimming switches services of an iOS Simulator; this target is not one{named}",
        "Pass --platform ios --udid <UDID>; 'autonom devices' lists the simulators.",
        capability=CAPABILITY)


def _no_target(udid: str | None = None) -> errors.AutonomError:
    return errors.AutonomError(
        errors.NO_TARGET,
        f"there is no simulator {udid}" if udid else "this needs a simulator",
        "Pass --platform ios --udid <UDID>; 'autonom devices' lists the simulators.",
        **({"target_id": udid} if udid else {}))


@contextmanager
def _timeouts_reported() -> Iterator[None]:
    """A simctl call that runs out of time, as an error like any other."""
    try:
        yield
    except subprocess.TimeoutExpired as exc:
        command = exc.cmd if isinstance(exc.cmd, str) else " ".join(
            os.path.basename(str(part)) for part in exc.cmd[:3])
        raise errors.AutonomError(
            errors.BACKEND_FAILED, f"'{command}' timed out after {exc.timeout:.0f} s",
            "The Mac may be busy, or CoreSimulator may hang. Wait a moment and retry; "
            "'autonom doctor' checks the Xcode toolchain.") from exc


# --- the simulator and its files ---------------------------------------------------


class _Simulator:
    """The simulator one command works on, with the state it had when the
    command last looked."""

    def __init__(self, target: Target) -> None:
        self.target = target
        self.tool = target.tool
        self.udid = ios_slim.require_udid(target.target_id)
        found = ios_simctl.find_simulator(self.tool, self.udid)
        if found is None:
            raise _no_target(self.udid)
        self.state = found.state
        self.runtime = ios_simctl.device_runtime_identifier(self.tool, self.udid)
        self.persistent = ios_slim.persistent_supported(self.runtime)

    @property
    def booted(self) -> bool:
        return self.state == "Booted"

    def look(self) -> str | None:
        """The state in the device list now; None when it cannot be read."""
        try:
            found = ios_simctl.find_simulator(self.tool, self.udid)
        except (errors.AutonomError, subprocess.TimeoutExpired):
            return None
        return found.state if found else None

    def command(self, words: str, *settings: str) -> str:
        """A complete command line for this simulator, to be shown in a hint."""
        return " ".join((f"autonom {words} --platform ios --udid {self.udid}",
                         *(f"--value {setting}" for setting in settings)))

    def disabled(self) -> frozenset[str]:
        """Every label the running launchd has disabled."""
        return ios_slim.parse_print_disabled(ios_simctl.launchd_overrides(self.tool, self.udid))

    def disabled_as_found(self) -> tuple[frozenset[str], Reply]:
        """The disabled labels, from launchd when it runs and else from the store,
        with the fields that say so."""
        if self.booted:
            return self.disabled(), {"source": "launchctl", "verified": True,
                                     "verification": "read_back"}
        return (ios_slim.disabled_in(ios_slim.read_store(self.udid)),
                {"source": "store", "verified": True, "verification": "store_read"})

    def require_settled(self) -> None:
        """Refuse a simulator that is on its way up or down."""
        if self.state not in ("Booted", "Shutdown"):
            raise errors.AutonomError(
                errors.SIMULATOR_MUST_BE_SHUTDOWN,
                f"simulator {self.udid} is {self.state}; nothing was changed",
                "Wait until it is Booted or Shutdown ('autonom devices'), then retry.",
                target_id=self.udid, state=self.state)

    def require_booted(self, action: str) -> None:
        if not self.booted:
            raise errors.AutonomError(
                errors.UNSUPPORTED_CAPABILITY,
                f"{action} works inside a booted simulator; {self.udid} is {self.state}",
                f"Boot it with '{self.command('devices boot')}'. To change a simulator that "
                f"is shut down, use '{self.command('simulator slim apply')}'.",
                capability=CAPABILITY, target_id=self.udid, state=self.state)

    def require_persistent(self) -> None:
        if not self.persistent:
            runtime = ios_simctl.runtime_display_name(self.runtime or "unknown")
            raise errors.AutonomError(
                errors.SLIM_UNSUPPORTED_RUNTIME,
                f"Autonom slims simulators from iOS 18.5 on, and this one runs {runtime}; "
                "nothing was written",
                "Use a runtime from iOS 18.5 on. On this one, 'autonom simulator slim disable "
                "--value ids=<ids>' stops services until the next reboot.",
                target_id=self.udid, runtime=self.runtime)

    def shut_down(self, *, still: str) -> None:
        """Shut down, and believe the device list and not what simctl says. When the
        simulator does not get there, boot it again and raise; ``still`` says in the
        error what is true then."""
        with suppress(subprocess.TimeoutExpired):  # it may have worked all the same
            ios_simctl.shutdown(self.tool, self.udid)
        deadline = time.monotonic() + SHUTDOWN_WAIT
        found = self.look()
        while found in (None, "Shutting Down") and time.monotonic() < deadline:
            time.sleep(0.5)
            found = self.look()
        self.state = found or "Unknown"
        if self.state == "Shutdown":
            return
        failure = errors.AutonomError(
            errors.SIMULATOR_MUST_BE_SHUTDOWN,
            f"simulator {self.udid} is {self.state} after a shutdown; {still}",
            f"Shut it down with '{self.command('devices shutdown')}', then retry.",
            target_id=self.udid, state=self.state)
        if not self.booted:
            self.boot_again_quietly()
            failure.extra["simulator_state"] = self.look()
        raise failure

    def boot(self, timeout: float = BOOT_TIMEOUT) -> None:
        ios_simctl.boot(self.tool, self.udid, timeout=timeout)
        self.state = "Booted"

    def restart_log_stream(self) -> Reply:
        """Give the session its log stream back, which a shutdown ends. Never raises."""
        return simulator.restart_session_log_stream(self.target, cause="reboot")

    def boot_again_quietly(self) -> None:
        """Undo a shutdown of ours before an error is reported, if possible."""
        try:
            self.boot()
        except (errors.AutonomError, subprocess.TimeoutExpired):
            pass


@dataclass(frozen=True)
class _Store:
    """The override store as a command found it."""

    entries: dict[str, Any]
    existed: bool


def _read_store(udid: str) -> _Store:
    existed = ios_slim.store_path(udid).exists()
    return _Store(ios_slim.read_store(udid), existed)


def _usable_state(device: _Simulator) -> dict[str, Any] | None:
    """The state file's content, None when there is no file. A file that cannot
    be used stops the command: writing over it would lose what it records."""
    saved = ios_slim.saved_state(device.udid)
    if saved.problem:
        raise errors.AutonomError(
            errors.BACKEND_FAILED,
            f"the record of what Autonom changed on this simulator cannot be used: "
            f"{saved.path}: {saved.problem}",
            "Switch every service of the catalog on and start again with "
            f"'{device.command('simulator slim restore', 'all=true')}' (add --value "
            "reboot=true while it is booted), or repair the file.",
            target_id=device.udid, state_file=str(saved.path))
    return saved.state


@contextmanager
def _alone(target: Target) -> Iterator[None]:
    """One command at a time: two would each put back or record what the other one
    has just written. The system drops the lock when the process ends. Taken after
    the settings were checked, so that a wrong one is refused without a wait."""
    import fcntl  # noqa: PLC0415 - POSIX only, like the other locks

    udid = ios_slim.require_udid(target.target_id)
    path = ios_slim.state_path(udid).with_suffix(".lock")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = path.open("a")
    except OSError as exc:
        raise errors.AutonomError(
            errors.BACKEND_FAILED,
            f"{path} cannot be written: {exc.strerror or exc}; nothing was changed",
            "Check the free space and the permissions of that folder, then retry.",
            target_id=udid) from exc
    with handle:
        deadline = time.monotonic() + LOCK_WAIT
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise errors.AutonomError(
                        errors.BACKEND_FAILED,
                        f"another command is changing the services of simulator {udid}; "
                        "nothing was changed",
                        "Wait until it has finished, then retry.", target_id=udid) from None
                time.sleep(0.2)
        yield


def _put_back(udid: str, store: _Store) -> bool:
    """Give the store its earlier content back; whether that worked."""
    try:
        if store.existed:
            ios_slim.write_store(udid, store.entries)
        else:
            ios_slim.store_path(udid).unlink(missing_ok=True)
    except (errors.AutonomError, OSError):
        return False
    return True


def _save(udid: str, state: dict[str, Any] | None, store: _Store | None = None,
          entries: dict[str, Any] | None = None) -> None:
    """Write the store when ``entries`` differ from what the command found, then
    write the state file, or remove it when ``state`` is None.

    When the state file fails, the store goes back to what it was, so that no
    change is left without a record. The same goes for an interrupt, unless it came
    when the state file was finished already.
    """
    touched = store is not None and entries is not None and bool(
        ios_slim.changed_labels(store.entries, entries))
    try:
        if touched:
            ios_slim.write_store(udid, entries)
        if state is None:
            ios_slim.delete_state(udid)
        else:
            ios_slim.write_state(udid, state)
    except OSError as exc:
        error = errors.AutonomError(
            errors.BACKEND_FAILED,
            f"the state file {ios_slim.state_path(udid)} cannot be "
            f"{'removed' if state is None else 'written'}: {exc.strerror or exc}",
            "Check the free space and the permissions of that folder, then retry.",
            target_id=udid, state_file=str(ios_slim.state_path(udid)))
        if store is not None:
            path = ios_slim.store_path(udid)
            reverted = not touched or _put_back(udid, store)
            error.extra.update(store=str(path), store_reverted=reverted)
            error.hint += " The list of disabled services " + (
                f"could NOT be put back: {path} already holds the new entries." if not reverted
                else f"({path}) was put back." if touched else f"({path}) was not changed.")
        raise error from exc
    except errors.AutonomError:  # the store could not be written and is as it was
        raise
    except BaseException:
        if touched and not ios_slim.state_is(udid, state):
            _put_back(udid, store)
        raise


# --- booting with a new store ------------------------------------------------------


@dataclass(frozen=True)
class _Written:
    """What a command left on disk, and what a boot should make of it."""

    entries: dict[str, Any]         # the whole store
    changed: list[str]              # labels whose entry this command changed
    expected: frozenset[str]        # labels that should be off after the boot
    scope: frozenset[str]           # labels that are compared then
    state: dict[str, Any] | None    # content of the state file, None for no file
    undoes: bool = False            # the command was a `restore`
    skipped: list[str] = field(default_factory=list)  # what the restore left alone


def _write_shut_down(device: _Simulator, prepare: Callable[[], _Written], *,
                     timeout: float = BOOT_TIMEOUT) -> tuple[_Written, Reply]:
    """Run ``prepare``, which writes the store, on a simulator that is shut down,
    and leave the simulator as it was: a booted one is shut down first, and
    booted and read back afterwards."""
    if not device.booted:
        written = prepare()
        _require_still_down(device, written)
        return written, {"rebooted": False, "verified": False,
                         "verification": "store_written" if written.changed
                         else "store_matches"}
    try:
        device.shut_down(still="nothing was written")
        try:
            written = prepare()
        except BaseException as exc:
            device.boot_again_quietly()
            if isinstance(exc, errors.AutonomError):
                _add_reboot(exc, device)
            raise
        _off, confirmed = _boot_and_confirm(device, written, timeout=timeout)
    except BaseException:
        if device.booted:
            device.restart_log_stream()
        raise
    result: Reply = {"rebooted": True, **confirmed}
    simulator._merge(result, device.restart_log_stream())  # noqa: SLF001 - shared helper
    return written, result


def _require_still_down(device: _Simulator, written: _Written) -> None:
    """launchd reads the store when the simulator boots. When something else booted
    it while the command was at work, it may run with the earlier services."""
    state = device.look() if written.changed else None
    if state in (None, "Shutdown"):
        return
    raise errors.AutonomError(
        errors.SIMULATOR_MUST_BE_SHUTDOWN,
        f"something else booted simulator {device.udid} while its list of disabled services "
        "was being written, so it may run with the earlier ones",
        f"The list is written and counts from the next boot: "
        f"'{device.command('devices shutdown')}', then '{device.command('devices boot')}'.",
        target_id=device.udid, state=state, store_written=True,
        store=str(ios_slim.store_path(device.udid)),
        state_file=_state_file(device, written.state), simulator_state=state)


def _add_reboot(error: errors.AutonomError, device: _Simulator) -> None:
    """Extend an error that came between our shutdown and the boot after it."""
    error.extra.update(rebooted=device.booted, simulator_state=device.look())
    note = ("The simulator had been shut down for this and was booted again; its apps are closed."
            if device.booted else
            "The simulator had been shut down for this and did not boot again: "
            f"'{device.command('devices boot')}'.")
    error.hint = f"{error.hint} {note}" if error.hint else note


def _boot_and_confirm(device: _Simulator, written: _Written, *,
                      timeout: float) -> tuple[frozenset[str], Reply]:
    """Boot and read the overrides back: (disabled labels, reply fields). Any
    error says that the store was written, and how to go on."""
    try:
        with _timeouts_reported():
            device.boot(timeout)
            off = device.disabled()
            drift = ios_slim.compare(off, written.expected, written.scope)
            if drift["ok"]:
                return off, {"fallback": False, "verified": True, "verification": "read_back"}
            # This launchd did not read the store. It does keep what launchctl sets.
            wrong = sorted(drift["missing"] + drift["extra"])
            services = ios_simctl.launchd_services(device.tool, device.udid)
            for label in wrong:
                ios_simctl.launchd_override(device.tool, device.udid, label,
                                            disabled=label in drift["missing"],
                                            domain=_domain(label, services, None))
            device.shut_down(still="its services were changed one by one, and only a reboot "
                                   "shows whether that lasts")
            # launchd wrote its own list then, without the entries of other software
            current = ios_slim.read_store(device.udid)
            whole = {**written.entries, **current}
            if ios_slim.changed_labels(current, whole):
                ios_slim.write_store(device.udid, whole)
            device.boot(timeout)
            off = device.disabled()
            drift = ios_slim.compare(off, written.expected, written.scope)
            if not drift["ok"]:
                raise _not_persisted(device, written, drift)
            return off, {"fallback": True, "fallback_labels": wrong, "verified": True,
                         "verification": "read_back"}
    except errors.AutonomError as exc:
        _add_ways_out(exc, device, written)
        raise


def _not_persisted(device: _Simulator, written: _Written, drift: Reply) -> errors.AutonomError:
    if written.state is not None:
        try:
            ios_slim.write_state(device.udid, {**written.state,
                                               "status": ios_slim.STATUS_NOT_PERSISTED})
        except OSError:
            pass  # the record itself is there; only the note that it did not take is not
    labels = sorted(drift["missing"] + drift["extra"])
    return errors.AutonomError(
        errors.SLIM_NOT_PERSISTED,
        f"{len(labels)} services of simulator {device.udid} are not as asked after two boots: "
        + _some(labels),
        "This runtime does not keep the list of disabled services.",
        labels=labels, missing=drift["missing"], extra=drift["extra"])


def _add_ways_out(error: errors.AutonomError, device: _Simulator, written: _Written) -> None:
    """Extend an error that came after `_write_profile` or the like."""
    recorded = written.state is not None
    boot, check = device.command("devices boot"), device.command("simulator slim verify")
    error.extra.update(
        target_id=device.udid,
        store_written=bool(written.changed),
        store=str(ios_slim.store_path(device.udid)),
        state_file=str(ios_slim.state_path(device.udid)) if recorded else None,
        simulator_state=device.look())
    advice = [error.hint] if error.hint else []
    if error.code != errors.SLIM_NOT_PERSISTED:
        advice.append(("The list of disabled services is already written and the next boot uses "
                       "it" if written.changed else
                       "The list of disabled services was as asked before, so nothing was written")
                      + f": '{boot}', then '{check}'.")
    booted = "(add --value reboot=true while the simulator is booted)."
    if recorded:
        advice.append(f"'{device.command('simulator slim restore')}' undoes what Autonom "
                      f"changed {booted}")
    elif written.undoes or error.code == errors.SLIM_NOT_PERSISTED:
        # there is no record any more, so only this can repeat it
        advice.append(f"'{device.command('simulator slim restore', 'all=true')}' switches on "
                      f"every service of the catalog that is off {booted}")
    error.hint = " ".join(advice)


def _some(labels: list[str]) -> str:
    """A few labels by name, the rest as a number."""
    text = ", ".join(labels[:NAMED_IN_HINT])
    rest = len(labels) - NAMED_IN_HINT
    return f"{text} and {rest} more" if rest > 0 else text


# --- show, verify ------------------------------------------------------------------


def _show(target: Target, _values: Values) -> Reply:
    device = _Simulator(target)
    off, how = device.disabled_as_found()
    saved = ios_slim.saved_state(device.udid)
    expected = ios_slim.expected_disabled(saved.state) if saved.state else None
    return {
        **ios_slim.summarize(off, expected),
        "simulator_state": device.state,
        "runtime": device.runtime,
        "persistent": device.persistent,
        "core_keep": {label: label not in off for label in ios_slim.CORE_KEEP},
        "state_file": _describe_state(saved),
        **how,
    }


def _describe_state(saved: ios_slim.SavedState) -> Reply:
    described: Reply = {"exists": saved.exists, "path": str(saved.path)}
    if saved.problem:
        described.update(readable=False, problem=saved.problem)
    elif saved.state:
        state = saved.state
        described.update(
            readable=True, status=state["status"], profile=state["profile"],
            disabled=len(state["disabled"]), changed=len(state["previous"]),
            live=state["live"], applied_at=state["applied_at"])
        outside = ios_slim.recorded_outside_catalog(state)
        if outside:
            described["outside_catalog"] = sorted(outside)
    return described


def _verify(target: Target, values: Values) -> Reply:
    by_settings = ios_slim.has_settings(values)
    profile = ios_slim.profile_from_values(values) if by_settings else None
    device = _Simulator(target)
    scope = ios_slim.CATALOG_LABELS
    result: Reply = {}
    if profile is not None:
        expected = ios_slim.resolve(profile)
        result["compared_with"] = "settings"
    else:
        state = _usable_state(device)
        if state is None:
            expected = frozenset()
            result.update(compared_with="stock",
                          note="Autonom has no record of changing this simulator and no "
                               "settings were given, so it was compared with stock")
        else:
            expected = ios_slim.expected_disabled(state)
            scope |= ios_slim.recorded_outside_catalog(state)
            profile = state["profile"]
            result.update(compared_with="state_file", status=state["status"])
            if ios_slim.names_another_catalog(state):
                result["note"] = (
                    "an earlier version of Autonom slimmed this simulator, with other services in "
                    f"its catalog. Run '{device.command('simulator slim apply')}' once with your "
                    "settings (add --value reboot=true while it is booted)")
    off, how = device.disabled_as_found()
    return {**ios_slim.compare(off, expected, scope), "expected_disabled": len(expected),
            "profile": profile, "simulator_state": device.state, **result, **how}


# --- apply -------------------------------------------------------------------------


def _plan(device: _Simulator, desired: frozenset[str]) -> tuple[ios_slim.Plan, frozenset[str]]:
    """What it takes to bring the simulator to ``desired``, and what is off in it
    now. A damaged store or state file is refused here, before any shutdown."""
    state = _usable_state(device)
    entries = ios_slim.read_store(device.udid)
    off = device.disabled() if device.booted else ios_slim.disabled_in(entries)
    return ios_slim.planned_apply(entries, desired, off, state), off


def _write_profile(device: _Simulator, profile: Reply, desired: frozenset[str],
                   off: frozenset[str]) -> _Written:
    """Bring store and state file to a profile. ``off`` is from `_plan`; the files
    are read again, because launchd may have written since."""
    state = _usable_state(device)
    store = _read_store(device.udid)
    plan = ios_slim.planned_apply(store.entries, desired, off, state)
    recorded = ios_slim.record_apply(device.udid, state, profile, store.entries, plan.entries)
    _save(device.udid, recorded, store, plan.entries)
    return _Written(plan.entries, ios_slim.changed_labels(store.entries, plan.entries),
                    plan.expected, plan.scope, recorded)


def _apply(target: Target, values: Values) -> Reply:
    profile = ios_slim.profile_from_values(values)
    reboot = _flag(values, "reboot")
    details = _flag(values, "details")
    with _alone(target):
        return _bring_to(target, profile, reboot=reboot, details=details)


def _bring_to(target: Target, profile: Reply, *, reboot: bool, details: bool) -> Reply:
    desired = ios_slim.resolve(profile)
    device = _Simulator(target)
    if desired:
        device.require_persistent()
    device.require_settled()

    plan, off = _plan(device, desired)
    result: Reply = {
        "profile": profile, "desired_disabled": len(desired), "persistent": device.persistent,
        "changed": len(plan.switch_off) + len(plan.switch_on),
        "disabled_now": len(plan.switch_off), "enabled_now": len(plan.switch_on),
    }
    if details:
        result.update(disabled_labels=plan.switch_off, enabled_labels=plan.switch_on)
    warnings = _pair_warnings(device, plan.expected)
    if warnings:
        result["warnings"] = warnings

    if device.booted and not result["changed"]:
        # The running launchd is as asked. The store may say something else, and the
        # next boot would follow it. Bringing it in line needs no reboot.
        written = _write_profile(device, profile, desired, off)
        return {**result, "store_updated": len(written.changed),
                "state_file": _state_file(device, written.state), "rebooted": False,
                "verified": True, "verification": "read_back"}
    if device.booted and not reboot:
        raise _reboot_needed(device, "simulator slim apply")

    written, outcome = _write_shut_down(
        device, lambda: _write_profile(device, profile, desired, off))
    result.update(store=str(ios_slim.store_path(device.udid)),
                  state_file=_state_file(device, written.state))
    simulator._merge(result, outcome)  # noqa: SLF001 - shared helper, adds up the warnings
    return result


def _pair_warnings(device: _Simulator, off: Iterable[str],
                   touched: Iterable[str] | None = None) -> list[Reply]:
    """A warning for each service that goes wrong because the one it needs is in
    ``off``. With ``touched``, only for pairs that contain one of these labels."""
    pairs = ios_slim.split_pairs(off)
    if touched is not None:
        named = frozenset(touched)
        pairs = [pair for pair in pairs if named.intersection((pair["label"], pair["needs"]))]
    return [{
        "code": "slim_pair_split",
        "error": f"{pair['label']} is on and {pair['needs']}, which it needs, is off: "
                 + pair["effect"],
        "hint": "Switch both on or both off. In a booted simulator: "
                f"'{device.command('simulator slim enable', 'ids=' + pair['needs'])}'. "
                "In a profile, use need, enable and disable, whose ids hold both.",
        "service": pair["needs"]} for pair in pairs]


def _state_file(device: _Simulator, state: Reply | None) -> str | None:
    return str(ios_slim.state_path(device.udid)) if state is not None else None


def _reboot_needed(device: _Simulator, action: str) -> errors.AutonomError:
    return errors.AutonomError(
        errors.SIMULATOR_MUST_BE_SHUTDOWN,
        f"simulator {device.udid} is booted, and launchd reads the list of disabled services "
        "only at boot; nothing was changed",
        f"Add --value reboot=true to let 'autonom {action}' reboot it (running apps are "
        f"closed), or shut it down first with '{device.command('devices shutdown')}'.",
        target_id=device.udid, state=device.state)


def _flag(values: Values, key: str) -> bool:
    return simulator._bool(dict(values), key, False)  # noqa: SLF001 - the controls' one parser


# --- restore -----------------------------------------------------------------------


def _restore(target: Target, values: Values) -> Reply:
    reboot = _flag(values, "reboot")
    everything = _flag(values, "all")
    details = _flag(values, "details")
    with _alone(target):
        return _undo(target, reboot=reboot, everything=everything, details=details)


def _undo(target: Target, *, reboot: bool, everything: bool, details: bool) -> Reply:
    device = _Simulator(target)
    device.require_settled()
    saved = ios_slim.saved_state(device.udid)
    state = saved.state if everything else _usable_state(device)
    if state is None and not everything:
        return {"state_file_found": False, "skipped_changed": [], "changed": 0, "restored": 0,
                "rebooted": False, "verified": True, "verification": "nothing_to_restore",
                "note": "Autonom has no record of changing this simulator. --value all=true "
                        "switches on every service of the catalog that is off, whoever switched "
                        "it off."}

    off = device.disabled() if device.booted else frozenset()

    def write(*, really: bool = True) -> _Written:
        store = _read_store(device.udid)
        undo = ios_slim.restored_entries(store.entries, state, off if everything else None)
        if really:
            _save(device.udid, None, store, undo.entries)
        return _Written(undo.entries, ios_slim.changed_labels(store.entries, undo.entries),
                        ios_slim.disabled_in(undo.entries) & undo.labels, undo.labels,
                        None, undoes=True, skipped=undo.skipped)

    planned = write(really=False)
    if not planned.changed and (not device.booted or ios_slim.compare(
            off, planned.expected, planned.scope)["ok"]):
        written = write()  # only the state file is left to remove
        outcome: Reply = {"rebooted": False, "verified": device.booted,
                          "verification": "read_back" if device.booted else "store_matches"}
    elif device.booted and not reboot:
        raise _reboot_needed(device, "simulator slim restore")
    else:
        written, outcome = _write_shut_down(device, write)
    result: Reply = {
        "state_file_found": saved.exists, "skipped_changed": written.skipped,
        "changed": len(written.changed), "restored": len(written.changed),
        "store": str(ios_slim.store_path(device.udid)),
    }
    if details:
        result["restored_labels"] = written.changed
    return {**result, **outcome}


# --- enable, disable: a running simulator ------------------------------------------


def _ids(values: Values) -> list[str]:
    raw = values.get("ids")
    items = raw.split(",") if isinstance(raw, str) else raw
    if isinstance(items, (list, tuple)) and all(isinstance(item, str) for item in items):
        ids = [item.strip() for item in items if item.strip()]
        if ids:
            return ids
        problem = "ids is empty"
    else:
        problem = "ids is missing" if raw is None else "ids is not a list of names"
    raise errors.AutonomError(
        errors.INVALID_VALUE, f"{problem}, so there is nothing to switch",
        "Pass --value ids=<id>,<id>; 'autonom simulator slim presets' lists the ids.")


def _domain(label: str, services: ios_simctl.LaunchdServices,
            job: ios_simctl.LaunchdJob | None) -> str:
    """Where launchd keeps this service: where it is loaded, else where its job
    file belongs. watchOS has no domain for the user and keeps all in one."""
    if label in services.domains:
        return services.domains[label]
    if not services.user_domain:
        return ios_simctl.LAUNCHD_SYSTEM
    return job.domain if job else ios_simctl.LAUNCHD_USER


class _LiveChange:
    """What one `enable` or `disable` does to a running simulator, and its record.

    launchd writes the store itself on every override, from its own memory. That
    drops foreign entries it does not understand, so they are taken from what the
    store held before.
    """

    def __init__(self, device: _Simulator, *, on: bool) -> None:
        self.device = device
        self.on = on
        self.verb = "enable" if on else "disable"
        self.state = _usable_state(device)
        self.store = _read_store(device.udid)
        self.recorded: dict[str, Any] | None = self.state  # the state file as it is now
        self._tried: set[str] = set()
        self._accepted: set[str] = set()

    @contextmanager
    def of(self, labels: Iterable[str]) -> Iterator[None]:
        """Surround the change of ``labels`` and its `finish`. The record is written
        first. When something ends the change early, an interrupt included, the
        record is brought up to date as far as possible, and an error says what was
        switched until then."""
        asked = ios_slim.merged_entries(self.store.entries, **{self.verb: labels})
        try:
            if ios_slim.changed_labels(self.store.entries, asked):
                try:
                    self._record(ios_slim.record_ahead(self.device.udid, self.state,
                                                       self.store.entries, asked))
                except errors.AutonomError as exc:
                    exc.hint = f"{exc.hint} No service was switched."
                    raise
            with _timeouts_reported():
                yield
        except BaseException as exc:
            switched = self._switched_so_far()
            with suppress(errors.AutonomError):
                if self._tried:
                    self.finish(switched, switched)
                else:
                    self._record(self.state)
            if not self.on:  # launchctl also accepts a service that was off already
                switched -= ios_slim.disabled_in(self.store.entries)
            if switched and isinstance(exc, errors.AutonomError):
                self._explain(exc, sorted(switched))
            raise

    def _record(self, state: dict[str, Any] | None) -> None:
        _save(self.device.udid, state)
        self.recorded = state

    def override(self, label: str, domain: str) -> bool:
        """Set or lift the override of one label; whether launchd accepted it."""
        self._tried.add(label)
        accepted = ios_simctl.launchd_override(self.device.tool, self.device.udid, label,
                                               disabled=not self.on, domain=domain)
        if accepted:
            self._accepted.add(label)
        return accepted

    def finish(self, switched: frozenset[str], now: frozenset[str]) -> int:
        """Bring store and state file in line. ``switched``: the labels whose
        override changed; ``now``: those that are as the caller asked, including
        the ones that were before. Any other label that was tried stays recorded as
        pending, because launchd may still carry its call out. Returns how many
        entries changed."""
        udid, before = self.device.udid, self.store.entries
        live = {"enabled" if self.on else "disabled": now}
        entries = ios_slim.merged_entries({**before, **ios_slim.read_store(udid)},
                                          **{self.verb: switched})
        state = ios_slim.record_live(udid, self.state, before, entries, **live)
        open_calls = self._tried - now
        # launchd may have carried out one of them since the caller looked
        state = ios_slim.record(udid, state, before, entries, open_calls)
        state = ios_slim.record_ahead(udid, state, entries, ios_slim.merged_entries(
            entries, **{self.verb: open_calls}))
        self._keep(entries)
        if self.state is not None or self.recorded is not None or state["previous"]:
            self._record(state if self.state is not None or state["previous"] else None)
        self._keep(entries)  # launchd may have begun to write after launchctl had returned
        return len(switched.intersection(ios_slim.changed_labels(before, entries)))

    def _keep(self, entries: dict[str, Any]) -> None:
        if ios_slim.changed_labels(ios_slim.read_store(self.device.udid), entries):
            ios_slim.write_store(self.device.udid, entries)

    def _switched_so_far(self) -> frozenset[str]:
        """The labels launchd has switched: those it confirmed, and those whose call
        got no answer but which it has written to the store since."""
        try:
            entries = ios_slim.read_store(self.device.udid)
        except errors.AutonomError:
            return frozenset(self._accepted)
        off = ios_slim.disabled_in(entries)
        return frozenset(self._accepted | {
            label for label in self._tried.intersection(
                ios_slim.changed_labels(self.store.entries, entries))
            if (label not in off) is self.on})

    def _explain(self, error: errors.AutonomError, switched: list[str]) -> None:
        word = "enabled" if self.on else "disabled"
        # a service that is back at its earlier entry is not in the record any more
        undoable = self.recorded is not None and any(
            label in self.recorded["previous"] for label in switched)
        error.extra.update({"live_changed": True, f"live_{word}": switched,
                            "live_recorded": True})
        undo = (" They are recorded: "
                f"'{self.device.command('simulator slim restore', 'reboot=true')}' undoes this."
                if undoable else "")
        error.hint = (f"{error.hint} The running services were already changed and stay so: "
                      f"{word} {_some(switched)}.{undo}")


def _enable(target: Target, values: Values) -> Reply:
    chosen = ios_slim.resolve_ids(_ids(values))
    with _alone(target):
        return _switch_on(target, chosen)


def _switch_on(target: Target, chosen: ios_slim.NamedServices) -> Reply:
    device = _Simulator(target)
    device.require_booted("enable")
    change = _LiveChange(device, on=True)

    off = device.disabled()
    services = ios_simctl.launchd_services(device.tool, device.udid)
    already = sorted(label for label in chosen.labels
                     if label in services.domains and label not in off)
    waiting = sorted(chosen.labels.difference(already))
    jobs = ios_simctl.launchd_jobs(device.tool, device.udid) if waiting else {}
    started, on_demand, failed = [], [], []
    was_off = chosen.labels & (off | ios_slim.disabled_in(change.store.entries))
    with change.of(was_off):
        for label in waiting:
            job = jobs.get(label)
            domain = _domain(label, services, job)
            if label in off:
                change.override(label, domain)
            if job is None:
                on_demand.append(label)
            elif ios_simctl.launchd_load(device.tool, device.udid, replace(job, domain=domain)):
                started.append(label)
            else:
                failed.append(label)
        if failed:
            loaded = ios_simctl.launchd_services(device.tool, device.udid).domains
            started = sorted(started + [label for label in failed if label in loaded])
            failed = [label for label in failed if label not in loaded]

        off_after = device.disabled()
        still_off = chosen.labels & off_after
        on_now = chosen.labels - still_off
        updated = change.finish(on_now & was_off, on_now)
    # launchd does not load a service that is still disabled; that is said elsewhere
    failed = [label for label in failed if label not in still_off]
    locked = sorted(off_after.intersection(chosen.protected))
    result: Reply = {
        "labels": len(chosen.labels), "started": started, "not_started": failed,
        "already_running": already,
        "on_demand": [label for label in on_demand if label not in still_off],
        "still_disabled": sorted(still_off.union(locked)), "store_updated": updated,
        "rebooted": False,
    }
    warnings: list[Reply] = []
    if failed:
        warnings.append({
            "code": "slim_not_started",
            "error": f"launchd did not load {_some(failed)}",
            "hint": "They are no longer disabled, so the next boot starts them: "
                    f"'{device.command('devices shutdown')}', then "
                    f"'{device.command('devices boot')}'."})
    warnings += _protected_warnings(device, locked, "enable")
    warnings += _pair_warnings(device, off_after, chosen.labels)
    if warnings:
        result["warnings"] = warnings
    return simulator._checked(  # noqa: SLF001 - shared helper
        result, not result["still_disabled"])


def _protected_warnings(device: _Simulator, locked: list[str], action: str) -> list[Reply]:
    """A simulator that an earlier version slimmed may have services off that the
    present catalog never switches off."""
    if not locked:
        return []
    return [{
        "code": "slim_protected_off",
        "error": f"{_some(locked)} should always stay on and is off here; {action} does not "
                 "switch it",
        "hint": f"'{device.command('simulator slim apply', 'reboot=true')}' with your "
                "settings puts back what an earlier version of Autonom switched off. "
                f"'{device.command('simulator slim restore', 'all=true', 'reboot=true')}' "
                "switches on every service of the catalog that is off."}]


def _disable(target: Target, values: Values) -> Reply:
    chosen = ios_slim.resolve_ids(_ids(values))
    force = _flag(values, "force")
    if not force:
        for label in chosen.named:
            if label in ios_slim.CORE_KEEP:
                raise errors.AutonomError(
                    errors.INVALID_VALUE,
                    f"{label} is a core service ({ios_slim.CORE_KEEP[label]}); nothing was "
                    "changed",
                    "Add --value force=true to switch it off all the same.", label=label)
    kept = {} if force else {label: reason for label, reason in ios_slim.CORE_KEEP.items()
                             if label in chosen.labels}
    with _alone(target):
        return _switch_off(target, chosen, kept)


def _switch_off(target: Target, chosen: ios_slim.NamedServices, kept: dict[str, str]) -> Reply:
    """``kept``: the core services among the chosen ones that stay on, with the
    reasons."""
    wanted = sorted(chosen.labels.difference(kept))
    device = _Simulator(target)
    device.require_booted("disable")
    change = _LiveChange(device, on=False)

    services = ios_simctl.launchd_services(device.tool, device.udid)
    # usually such a service just is not loaded; when a list could not be read,
    # its job file still says where to look
    unlisted = any(label not in services.domains for label in wanted)
    jobs = ios_simctl.launchd_jobs(device.tool, device.udid) if unlisted else {}
    ended: dict[str, bool] = {}  # services we tried to stop, and whether that worked

    def stop(label: str) -> None:
        ended[label] = ios_simctl.launchd_stop(
            device.tool, device.udid, label,
            domain=_domain(label, services, jobs.get(label)))

    with change.of(wanted):
        for label in wanted:
            # a service that could not be disabled is left running: it would be back
            # after the next boot anyway
            if change.override(label, _domain(label, services, jobs.get(label))):
                stop(label)
        off = device.disabled()
        stopped = [label for label in wanted if label in off]
        for label in stopped:
            if label not in ended:  # the override took hold although its call failed
                stop(label)
        updated = change.finish(frozenset(stopped), frozenset(stopped))
    kept = {label: reason for label, reason in kept.items() if label not in off}
    result: Reply = {
        "labels": len(wanted), "stopped": stopped,
        "still_enabled": sorted({*wanted, *kept, *chosen.protected}.difference(off)),
        "kept_core": kept,
        "still_running": [label for label in stopped if not ended[label]],
        "store_updated": updated, "persistent": device.persistent, "rebooted": False,
    }
    warnings = (_protected_warnings(device, sorted(off.intersection(chosen.protected)), "disable")
                + _pair_warnings(device, off, chosen.labels))
    if kept:
        warnings.insert(0, {
            "code": "slim_core_kept",
            "error": "kept on: " + ", ".join(f"{label} ({reason})"
                                             for label, reason in kept.items()),
            "hint": "Name the label itself with --value force=true to switch it off."})
    if warnings:
        result["warnings"] = warnings
    return simulator._checked(result, len(stopped) == len(wanted))  # noqa: SLF001 - shared helper


# --- suggest -----------------------------------------------------------------------


def app_is_path(values: Values) -> bool:
    """Whether ``app`` names a bundle on disk and not a bundle id. The ending
    `.app` says nothing: `com.example.app` is a common bundle id."""
    app = values.get("app")
    if not isinstance(app, str) or not app.strip():
        return False
    return "/" in app or app.startswith("~") or os.path.exists(app)


def _expanded(text: str) -> Path:
    try:
        return Path(text).expanduser()
    except RuntimeError:  # `~name` of a user this Mac does not have
        return Path(text)


def _app_bundle(target: Target | None, values: Values) -> Path:
    """The `.app` folder that ``app`` stands for."""
    app = values.get("app")
    if not isinstance(app, str) or not app.strip():
        raise errors.AutonomError(
            errors.INVALID_VALUE, "suggest needs app: a built .app bundle or a bundle id",
            "Pass --value app=<path to the .app>, or --value app=<bundle id> with --udid.")
    if app_is_path(values):
        path = _expanded(app)
        if not path.exists():
            raise errors.AutonomError(
                errors.INSTALL_PATH_NOT_FOUND, f"there is no app bundle at {path}",
                "Pass the .app folder of a simulator build (DerivedData or build/ios).",
                path=str(path))
    else:
        path = _installed_bundle(target, app.strip())
    if path.suffix != ".app" or not path.is_dir():
        raise errors.AutonomError(
            errors.INVALID_VALUE, f"{path} is not an .app bundle",
            "Pass the .app folder itself, not an archive or the folder around it.",
            path=str(path))
    return path


def _installed_bundle(target: Target | None, bundle_id: str) -> Path:
    if target is None:
        raise errors.AutonomError(
            errors.NO_TARGET, f"{bundle_id} is looked up on a simulator, and none was named",
            "Pass --platform ios --udid <UDID>, or the path of the .app bundle.")
    udid = ios_slim.require_udid(target.target_id)
    path = ios_simctl.app_container(target.tool, udid, bundle_id, "app")
    if path is None:
        _Simulator(target).require_booted("looking up an installed app")
        raise errors.AutonomError(
            errors.APP_NOT_INSTALLED, f"{bundle_id} is not installed on {udid}",
            "Install it, check the bundle id, or pass the path of the .app bundle.",
            app_id=bundle_id, target_id=udid)
    return path


def _output_file(values: Values, overwrite: bool) -> Path | None:
    if "write" not in values:
        return None
    text = values["write"]
    if not isinstance(text, str) or not text.strip():
        raise errors.AutonomError(errors.INVALID_VALUE, "write must be the path of a file",
                                  "Pass --value write=<path>.json, or leave write out.")
    path = _expanded(text)
    if path.is_dir():
        raise errors.AutonomError(errors.INVALID_VALUE, f"{path} is a folder",
                                  "Name the file as well, for example slim-profile.json.",
                                  path=str(path))
    if path.exists() and not overwrite:
        raise errors.AutonomError(errors.INVALID_VALUE, f"{path} exists already",
                                  "Add --value overwrite=true to replace it.", path=str(path))
    return path


def _suggest(target: Target | None, values: Values) -> Reply:
    from . import ios_app_scan  # noqa: PLC0415 - only this action reads an app

    preset = ios_slim.validate_profile({"preset": values.get("preset", "minimal")})["preset"]
    out = _output_file(values, _flag(values, "overwrite"))
    udid = ios_slim.require_udid(target.target_id) if target is not None else "<UDID>"
    app = _app_bundle(target, values)
    facts, described, limitations = ios_app_scan.scan(app)
    title = described.get("bundle_id") or app.stem
    body = ios_slim.suggestion(
        facts, preset=preset, name=f"{title} ({preset})",
        description=f"Made by 'autonom simulator slim suggest' from the build of {title}. "
                    "It shows what the app links and declares, not everything it does: have "
                    "a person review it.")
    if out is not None:
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            text = json.dumps(body["profile"], ensure_ascii=False, indent=2) + "\n"
            ios_slim.replace_file(out, text.encode("utf-8"), 0o644)
        except OSError as exc:
            raise errors.AutonomError(
                errors.OUTPUT_NOT_WRITABLE, f"cannot write {out}: {exc.strerror or exc}",
                "Choose a path in a folder you can write to.", path=str(out)) from exc
        settings = [f"profile={out}"]
    else:
        settings = [f"preset={preset}"]
        if body["need"]:
            settings.append("need=" + ",".join(body["need"]))
    command = [f"autonom simulator slim apply --platform ios --udid {udid}",
               *(f"--value {shlex.quote(setting)}" for setting in settings)]
    return {"app": described, **body, "limitations": limitations,
            "written": str(out) if out is not None else None, "next": " ".join(command),
            "verified": True, "verification": "bundle_read"}


# --- `devices boot --slim`, `session start --slim` ---------------------------------


def flag_values(value: Any) -> dict[str, str]:
    """What the argument of `--slim` means: exactly a preset id, else the path of
    a profile."""
    if not isinstance(value, str) or not value.strip():
        raise ios_slim.profile_error(
            "slim", value, "--slim needs a preset or the path of a profile, got {}",
            "Presets: " + ", ".join(ios_slim.PRESETS) + ".")
    return {"preset": value} if value in ios_slim.PRESETS else {"profile": value}


def boot(target: Target, value: str, *, timeout: float = BOOT_TIMEOUT) -> tuple[bool, Reply]:
    """Boot a simulator with a preset or profile: (whether this call booted it,
    the `slim` block of the reply). A booted one is accepted only when it matches
    already; it is never rebooted here."""
    if target.platform != IOS:
        raise refuse_android(target)
    given = flag_values(value)
    profile = ios_slim.profile_from_values(given)
    desired = ios_slim.resolve(profile)
    block: Reply = {"preset": profile["preset"], "profile": given.get("profile")}
    with _timeouts_reported(), _alone(target):
        device = _Simulator(target)
        device.require_settled()
        was_booted = device.booted
        if desired and not was_booted:
            device.require_persistent()
        plan, off = _plan(device, desired)
        changed = len(plan.switch_off) + len(plan.switch_on)
        if was_booted:
            if changed:
                if desired:  # a shutdown would not help on such a runtime
                    device.require_persistent()
                raise errors.AutonomError(
                    errors.SIMULATOR_MUST_BE_SHUTDOWN,
                    f"simulator {device.udid} is booted with other services: "
                    f"{len(plan.switch_off)} would go off and {len(plan.switch_on)} on; "
                    "nothing was changed",
                    f"Shut it down with '{device.command('devices shutdown')}' and retry, or "
                    "reboot it with 'autonom simulator slim apply --value reboot=true' and "
                    "the same settings.",
                    target_id=device.udid, to_disable=len(plan.switch_off),
                    to_enable=len(plan.switch_on))
            note = "the simulator is booted and matches already; nothing changed"
            if (device.persistent or not desired) and ios_slim.changed_labels(
                    ios_slim.read_store(device.udid), plan.entries):
                _write_profile(device, profile, desired, off)
                note = ("the simulator is booted and matches already; only its list of disabled "
                        "services for the next boot was brought in line")
            confirmed: Reply = {"verified": True, "verification": "read_back", "note": note}
        else:
            written = _write_profile(device, profile, desired, off)
            off, confirmed = _boot_and_confirm(device, written, timeout=timeout)
            confirmed.pop("fallback_labels", None)
    summary = ios_slim.summarize(off, desired)
    block.update(state=summary["state"], disabled=summary["disabled"], changed=changed,
                 **confirmed)
    warnings = _pair_warnings(device, plan.expected)
    if warnings:
        block["warnings"] = warnings
    return not was_booted, block


_SETTINGS = (*ios_slim.SETTINGS, "profile")
_ACTIONS: dict[str, tuple[Callable[[Any, Values], Reply], tuple[str, ...]]] = {
    "show": (_show, ()),
    "suggest": (_suggest, ("app", "preset", "write", "overwrite")),
    "apply": (_apply, (*_SETTINGS, "reboot", "details")),
    "verify": (_verify, _SETTINGS),
    "enable": (_enable, ("ids",)),
    "disable": (_disable, ("ids", "force")),
    "restore": (_restore, ("reboot", "all", "details")),
}
