"""Memory and CPU of one whole booted iOS Simulator, seen from the Mac.

`metrics snapshot` measures the app under test. This measures everything that
runs for it: a simulator is an ordinary process tree on the host, with its own
`launchd_sim` at the root and a few hundred services below. That sum is what
slimming changes, so the reply also says how slim the simulator is.

Three host tools are asked once each, in this order: `pgrep` finds the
`launchd_sim` whose command line names this simulator, `ps` gives parents, names
and CPU, `top` gives the physical footprint. Footprint is used and not resident
size, because the processes of a simulator share many pages and resident size
counts those once per process.

A number is only reported when it was measured. A process without a footprint is
named in `limitations`, a sample without any is an error, and a simulator that is
not booted is refused before a tool runs.
"""
from __future__ import annotations

import re
import subprocess
from typing import Any, Callable, Sequence

from .. import errors, ios_simctl, ios_slim
from ..platform import ANDROID, Target

SEMANTICS = "ios_simulator_tree_footprint_v1"
ROOT_MARKER = "{udid}/data/var/run/launchd_bootstrap"
ROOT_COMMAND = "launchd_sim"
TOP_PROCESSES = 5
HOST_TIMEOUT = 60
LIMITATIONS = [
    "Footprint is the host's phys_footprint of each simulator process (top's MEM "
    "column), not guest jetsam accounting",
    "One sample; a simulator keeps settling for minutes after boot",
    "Simulator.app and CoreSimulatorService are shared by all simulators and are "
    "not counted",
]
_MEMORY = re.compile(r"^(\d+(?:\.\d+)?)([BKMGT]?)[+-]?$")
_UNITS = {"": 1, "B": 1, "K": 1 << 10, "M": 1 << 20, "G": 1 << 30, "T": 1 << 40}

Runner = Callable[[Sequence[str]], "subprocess.CompletedProcess[str]"]


def run_host(argv: Sequence[str]) -> "subprocess.CompletedProcess[str]":
    try:
        return subprocess.run(list(argv), text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, check=False, timeout=HOST_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise errors.AutonomError(
            errors.TOOL_MISSING, f"host '{argv[0]}' unavailable: {exc}",
            f"'{argv[0]}' ships with macOS; check PATH.", tool=argv[0]) from exc


def parse_memory(value: str) -> int | None:
    """`top`'s MEM column in bytes: `1234K`, `56M+`, `1.5G-`, `0B` (binary
    suffixes; a trailing + or - marks growth since the last sample)."""
    match = _MEMORY.match(value.strip().upper())
    if not match:
        return None
    return int(float(match.group(1)) * _UNITS[match.group(2)])


def parse_ps(text: str) -> dict[int, tuple[int, float, str]]:
    """`ps -axo pid,ppid,%cpu,comm` -> pid: (ppid, cpu percent, command)."""
    table: dict[int, tuple[int, float, str]] = {}
    for line in text.splitlines():
        parts = line.split(None, 3)
        if len(parts) < 4 or not parts[0].isdigit() or not parts[1].isdigit():
            continue
        try:
            cpu = float(parts[2].replace(",", "."))
        except ValueError:
            cpu = 0.0
        table[int(parts[0])] = (int(parts[1]), cpu, parts[3].strip())
    return table


def parse_top(text: str) -> dict[int, int]:
    """`top -l 1 -stats pid,mem` -> pid: footprint bytes."""
    memory: dict[int, int] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 2 or not parts[0].isdigit():
            continue
        value = parse_memory(parts[1])
        if value is not None:
            memory[int(parts[0])] = value
    return memory


def tree_pids(root: int, table: dict[int, tuple[int, float, str]]) -> list[int]:
    """``root`` and all its descendants in the `ps` table, sorted. A cycle, which
    a table taken while processes come and go can show, ends the walk."""
    children: dict[int, list[int]] = {}
    for pid, (parent, _cpu, _command) in table.items():
        children.setdefault(parent, []).append(pid)
    found = {root}
    waiting = [root]
    while waiting:
        for pid in children.get(waiting.pop(), ()):
            if pid not in found:
                found.add(pid)
                waiting.append(pid)
    return sorted(found)


def root_candidates(udid: str, runner: Runner) -> list[int]:
    """Every process whose command line names this device's bootstrap path.
    The simulator's `launchd_sim` is one of them; a tool that was passed the
    same path (an editor, a `tail`) can be another."""
    completed = runner(["pgrep", "-f", ROOT_MARKER.format(udid=udid)])
    return [int(line.strip()) for line in (completed.stdout or "").splitlines()
            if line.strip().isdigit()]


def pick_root(candidates: Sequence[int], table: dict[int, tuple[int, float, str]],
              ) -> tuple[int | None, str | None]:
    """(root pid, limitation): the candidate whose command is `launchd_sim`.
    With none, the first candidate and a note that it is a guess."""
    for pid in candidates:
        if pid in table and table[pid][2].rsplit("/", 1)[-1] == ROOT_COMMAND:
            return pid, None
    if not candidates:
        return None, None
    return candidates[0], (
        f"no process naming this simulator's bootstrap path is {ROOT_COMMAND}; the "
        f"first match (pid {candidates[0]}) was taken as the root, so the numbers "
        "may describe another process tree")


def find_root(udid: str, runner: Runner,
              table: dict[int, tuple[int, float, str]] | None = None) -> int | None:
    """The simulator's launchd_sim: the process whose command line names this
    device's bootstrap path and, when the `ps` table is given, whose command
    is `launchd_sim`."""
    return pick_root(root_candidates(udid, runner), table or {})[0]


def slim_block(udid: str) -> dict[str, Any]:
    """The slim state from the override store; `unknown` when it cannot be
    read. Best effort: it never fails the measurement."""
    try:
        summary = ios_slim.summarize(ios_slim.disabled_in(ios_slim.read_store(udid)))
        return {"state": summary["state"], "disabled": summary["disabled"],
                "total": summary["total"], "source": "store"}
    except Exception:  # noqa: BLE001 - a side note must not break the metric
        return {"state": "unknown", "disabled": None, "source": "store"}


def _not_booted(udid: str, state: str | None, reason: str) -> errors.AutonomError:
    return errors.AutonomError(
        errors.UNSUPPORTED_CAPABILITY,
        f"simulator {udid} is {state or 'unknown'}; {reason}",
        hint="Boot it first ('autonom devices boot --udid <UDID>'), then retry.",
        capability="metrics.simulator", target_id=udid, state=state)


def take(target: Target, *, runner: Runner = run_host) -> dict[str, Any]:
    """One sample of the whole simulator. Android and a simulator that is not
    booted are `unsupported_capability`."""
    if target.platform == ANDROID:
        raise errors.AutonomError(
            errors.UNSUPPORTED_CAPABILITY,
            "metrics simulator measures an iOS Simulator; this target is an Android device",
            "Use 'autonom metrics snapshot' for an app on Android.",
            capability="metrics.simulator")
    udid = ios_slim.require_udid(target.target_id)
    simulator = ios_simctl.find_simulator(target.tool, udid)
    if simulator is None:
        raise errors.AutonomError(
            errors.NO_TARGET, f"there is no simulator {udid}",
            "'autonom devices' lists the simulators.", target_id=udid)
    if simulator.state != "Booted":
        raise _not_booted(udid, simulator.state, "it has no processes to measure")

    candidates = root_candidates(udid, runner)
    if not candidates:
        raise _not_booted(udid, simulator.state, f"no {ROOT_COMMAND} runs for it")
    table = parse_ps(runner(["ps", "-axo", "pid,ppid,%cpu,comm"]).stdout or "")
    root, guess = pick_root(candidates, table)
    if root is None or root not in table:
        raise _not_booted(udid, simulator.state, f"its {ROOT_COMMAND} has just ended")

    pids = tree_pids(root, table)
    memory = parse_top(runner(["top", "-l", "1", "-stats", "pid,mem"]).stdout or "")
    measured = {pid: memory[pid] for pid in pids if pid in memory}
    if not measured:
        raise errors.AutonomError(
            errors.BACKEND_FAILED,
            f"'top' gave no footprint for any of the {len(pids)} processes of simulator {udid}",
            "Retry; if it stays so, check that 'top -l 1 -stats pid,mem' works in a terminal.",
            target_id=udid, processes=len(pids))

    limitations = list(LIMITATIONS)
    if len(measured) < len(pids):
        limitations.append(f"{len(pids) - len(measured)} of {len(pids)} processes had no "
                           "footprint in the sample and are missing from the sum")
    if guess:
        limitations.append(guess)
    largest = sorted(measured, key=lambda pid: (-measured[pid], pid))[:TOP_PROCESSES]
    return {
        "ok": True,
        "metric_semantics": SEMANTICS,
        "source": "host_pgrep+ps+top",
        "root_pid": root,
        "processes": len(pids),
        "footprint_bytes": sum(measured.values()),
        "cpu_percent": round(sum(table[pid][1] for pid in pids), 1),
        "top": [{"name": table[pid][2].rsplit("/", 1)[-1], "pid": pid, "bytes": measured[pid]}
                for pid in largest],
        "slim": slim_block(udid),
        "limitations": limitations,
    }
