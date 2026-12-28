"""`autonom doctor` — one answer to "what can this machine actually do?"

Reports each backing tool, what capability it unlocks, and the exact command to
fix it when missing. Always exits 0 unless `--strict`, because a diagnostic that
fails is useless in a shell pipeline.

Two idb install traps are detected explicitly, since neither error message
points at its own cause:

- `fb-idb` calls `asyncio.get_event_loop()`, which became a hard error in
  Python 3.14 — the client dies with a traceback before doing any work.
- Homebrew refuses to load formulae from an untrusted tap.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from . import adb as adb_mod
from . import errors, ios_idb, ios_simctl, session as session_mod

PYTHON_314_HINT = (
    "fb-idb does not work on Python 3.14 or newer (asyncio.get_event_loop() raises). "
    "Reinstall it under an older interpreter: brew install python@3.12 && "
    'pipx reinstall fb-idb --python "$(brew --prefix python@3.12)/bin/python3.12"'
)
# The commands that fix a missing tool, exactly as doctor prints them inside its
# hints and checks. `fix_command` hands them to the Canvas Setup checklist,
# which only shows and copies them: neither doctor nor the Canvas runs one.
BREW_TRUST_FIX = (
    "brew tap facebook/fb && "
    "brew trust --formula facebook/fb/idb-companion && brew install idb-companion"
)
BREW_TRUST_HINT = f"Homebrew refuses untrusted taps: {BREW_TRUST_FIX}"
# The idb client under a Python it works on; scripts/bootstrap.sh prints the
# same command.
IDB_CLIENT_FIX = (
    "brew install python@3.12 pipx && "
    'pipx install --python "$(brew --prefix python@3.12)/bin/python3.12" fb-idb'
)
XCODE_SELECT_FIX = "sudo xcode-select -s /Applications/Xcode.app/Contents/Developer"
SCRCPY_FIX_MACOS = "brew install scrcpy"
SCRCPY_FIX_LINUX = "sudo apt-get install scrcpy"
# Doctor prints these inside errors.tool_missing("mitmdump").hint.
MITMPROXY_FIX_MACOS = "brew install mitmproxy"
MITMPROXY_FIX_OTHER = "pipx install mitmproxy"

# Environment overrides the resolvers honour. A host-wide override is the
# classic invisible trap: a stale AUTONOM_ADB makes every probe report adb as
# missing while `which adb` in the same shell finds it, and nothing in the old
# report said why. Doctor now names every active override, and warns when a
# binary override points at nothing.
BINARY_OVERRIDES = (
    "AUTONOM_ADB", "AUTONOM_SIMCTL", "AUTONOM_IDB", "AUTONOM_EMULATOR", "AUTONOM_MITMDUMP",
    "AUTONOM_AXE", "AUTONOM_IDB_COMPANION_BIN",
)
OVERRIDE_VARS = BINARY_OVERRIDES + (
    "AUTONOM_IDB_COMPANION", "AUTONOM_HOME", "AUTONOM_CORESIMULATOR_DEVICES",
    "AUTONOM_IOS_HID", "AUTONOM_IOS_LOG_MAX_MB", "AUTONOM_IDB_STATE_FILE",
    "AUTONOM_SCRCPY_SERVER", "SCRCPY_SERVER_PATH",
)

# Mobile Canvas speaks exactly this scrcpy protocol (SCRCPY_PROTOCOL_VERSION
# in scrcpy-lib.mjs); a server of any other version is reported, never used.
# scrcpy is optional: without it `canvas serve --transport auto` falls back to
# screenrecord or screencap, so it never gates `--strict`.
SCRCPY_PROTOCOL_VERSION = "4.1"
SCRCPY_CAPABILITY = "canvas.scrcpy"
# The order the Canvas resolves a server in once no flag names one.
SCRCPY_SERVER_VARS = ("AUTONOM_SCRCPY_SERVER", "SCRCPY_SERVER_PATH")
SCRCPY_INSTALL_HINT = (
    f"Install scrcpy {SCRCPY_PROTOCOL_VERSION} for the Mobile Canvas scrcpy transport: "
    f"{SCRCPY_FIX_MACOS} (macOS) or {SCRCPY_FIX_LINUX} (Linux); or point "
    f"AUTONOM_SCRCPY_SERVER at a scrcpy-server-v{SCRCPY_PROTOCOL_VERSION} file. "
    "Autonom never downloads it."
)
# The same patterns as parseScrcpyVersion in scrcpy-lib.mjs, so doctor and the
# Canvas read one file name or one `scrcpy --version` line the same way: the
# whole token is kept, so a pre-release such as 4.1-rc1 never passes as 4.1.
SCRCPY_VERSION_TOKEN = r"\d+(?:\.\d+)+(?:-[0-9A-Za-z.]+)?"
_SERVER_FILE_VERSION = re.compile(rf"scrcpy-server-v({SCRCPY_VERSION_TOKEN})(?:\.jar)?")
_CLI_VERSION = re.compile(rf"^\s*scrcpy\s+v?({SCRCPY_VERSION_TOKEN})(?=\s|$)", re.M)


def fix_command(tool: str, *, macos: bool) -> str | None:
    """The command doctor prints to fix `tool` (adb, xcrun_simctl, idb_companion,
    scrcpy_server or mitmdump) on macOS or elsewhere; the install hint when doctor
    has no single command for it; None for a tool doctor does not check."""
    if tool == "adb":
        return errors.tool_missing("adb").hint
    if tool == "xcrun_simctl":
        return XCODE_SELECT_FIX
    if tool == "idb_companion":
        return BREW_TRUST_FIX
    if tool == "scrcpy_server":
        return SCRCPY_FIX_MACOS if macos else SCRCPY_FIX_LINUX
    if tool == "mitmdump":
        return MITMPROXY_FIX_MACOS if macos else MITMPROXY_FIX_OTHER
    return None


def _overrides() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    active: dict[str, Any] = {}
    warnings: list[dict[str, Any]] = []
    for name in OVERRIDE_VARS:
        value = os.environ.get(name)
        if not value:
            continue
        entry: dict[str, Any] = {"value": value}
        if name in BINARY_OVERRIDES:
            exists = Path(value).expanduser().is_file() or shutil.which(value) is not None
            entry["exists"] = exists
            if not exists:
                warnings.append({
                    "code": "override_path_missing",
                    "variable": name,
                    "error": f"{name}={value} points at no executable",
                    "hint": f"unset {name} (or the matching flag) or point it at an "
                            "existing binary; the tool it overrides reads as missing "
                            "until then.",
                })
        active[name] = entry
    return active, warnings


def _probe_binary(name: str, resolver, version_fn) -> dict[str, Any]:
    entry: dict[str, Any] = {"state": "missing", "path": None, "version": None}
    try:
        path = resolver()
    except errors.AutonomError as exc:
        entry["error"] = exc.message
        entry["install_hint"] = exc.hint
        return entry
    entry["path"] = path
    try:
        entry["version"] = version_fn(path)
        entry["state"] = "ok" if entry["version"] else "error"
    except Exception as exc:  # noqa: BLE001 - a probe must never take doctor down
        entry["state"] = "error"
        entry["error"] = str(exc)
    return entry


def _adb_version(path: str) -> str | None:
    completed = subprocess.run(
        [path, "version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, check=False, timeout=20,
    )
    if completed.returncode != 0:
        return None
    return (completed.stdout or "").strip().splitlines()[0] if completed.stdout else None


def _xcrun_version(path: str) -> str | None:
    completed = subprocess.run(
        [path, "simctl", "help"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        check=False, timeout=30,
    )
    if completed.returncode != 0:
        return None
    # DEVELOPER_DIR first, then `xcode-select -p` — the same resolution the
    # SimulatorKit check uses, so the two sections cannot disagree.
    return ios_simctl.developer_dir() or "simctl available"


def _mitmdump_version(path: str) -> str | None:
    completed = subprocess.run(
        [path, "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, check=False, timeout=30,
    )
    if completed.returncode != 0:
        return None
    for line in (completed.stdout or "").splitlines():
        if line.lower().startswith("mitmproxy"):
            return line.strip()
    return (completed.stdout or "").strip().splitlines()[0] if completed.stdout else None


def _idb_entry(explicit: str | None = None) -> dict[str, Any]:
    entry: dict[str, Any] = {"state": "missing", "path": None, "version": None}
    try:
        path = ios_idb.find_idb(explicit)
    except errors.AutonomError as exc:
        entry["error"] = exc.message
        entry["install_hint"] = f"{BREW_TRUST_HINT}; then: {IDB_CLIENT_FIX}"
        return entry
    entry["path"] = path

    endpoint = ios_idb.companion_endpoint()
    try:
        completed = subprocess.run(
            [path, *(["--companion", endpoint] if endpoint else []),
             *ios_idb.LIST_SIMULATORS, "--json"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, check=False, timeout=40,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        entry["state"] = "error"
        entry["error"] = f"idb list-targets did not answer: {exc}"
        entry["install_hint"] = "Check 'idb list-targets' by hand; ensure idb_companion is installed."
        return entry
    output = completed.stdout or ""
    if completed.returncode == 0:
        entry["state"] = "ok"
        entry["version"] = f"client ok ({len([x for x in output.splitlines() if x.strip()])} target(s))"
        return entry

    entry["state"] = "error"
    entry["error"] = output.strip()[-400:] or f"idb list-targets exited {completed.returncode}"
    if "get_event_loop" in output or "no current event loop" in output.lower():
        entry["install_hint"] = PYTHON_314_HINT
    else:
        entry["install_hint"] = "Check 'idb list-targets' by hand; ensure idb_companion is installed."
    return entry


def _companion_entry() -> dict[str, Any]:
    path = shutil.which("idb_companion")
    if not path:
        return {
            "state": "missing", "path": None, "version": None,
            "install_hint": BREW_TRUST_HINT,
        }
    # Only the parsed fields are kept: the companion can print its whole
    # environment, tokens included, and none of that belongs in a report.
    info = ios_idb.companion_info(path) or {}
    summary = " ".join(part for part in (
        info.get("version"),
        f"built {info['build_date']}" if info.get("build_date") else None,
    ) if part) or None
    return {"state": "ok", "path": path, "version": summary,
            "build_date": info.get("build_date"), "_info": info or None}


def _axe_version(path: str) -> str | None:
    try:
        completed = subprocess.run(
            [path, "--version"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL, text=True, check=False, timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    lines = (completed.stdout or "").strip().splitlines()
    return lines[0].strip()[:64] if completed.returncode == 0 and lines else None


def _scrcpy_cli_version(path: str) -> str | None:
    try:
        completed = subprocess.run(
            [path, "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, text=True, check=False, timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = _CLI_VERSION.search(completed.stdout or "")
    return match.group(1) if completed.returncode == 0 and match else None


def scrcpy_server_version(path: str | Path) -> str | None:
    """The version a `scrcpy-server-vX.Y[.jar]` file name states, or None."""
    match = _SERVER_FILE_VERSION.fullmatch(Path(path).name)
    return match.group(1) if match else None


def scrcpy_source() -> tuple[str, Path, str | None] | None:
    """(source, server file, scrcpy binary) as the Canvas resolves them once no
    flag names a server, or None when nothing could provide one.

    Order: AUTONOM_SCRCPY_SERVER, SCRCPY_SERVER_PATH, then the server an
    installed `scrcpy` ships beside itself (`<prefix>/bin/scrcpy` ->
    `<prefix>/share/scrcpy/scrcpy-server`, through the symlink Homebrew puts
    on PATH).
    """
    binary = shutil.which("scrcpy")
    variable = next((name for name in SCRCPY_SERVER_VARS if os.environ.get(name)), None)
    if variable:
        return variable, Path(os.environ[variable]).expanduser(), binary
    if binary:
        server = Path(os.path.realpath(binary)).parent.parent / "share/scrcpy/scrcpy-server"
        return "scrcpy", server, binary
    return None


def _scrcpy_entry() -> dict[str, Any]:
    """Where the Canvas would find scrcpy-server, and whether it can use it."""
    found = scrcpy_source()
    entry: dict[str, Any] = {
        "state": "missing", "optional": True, "capability": SCRCPY_CAPABILITY,
        "ready": False, "path": found[2] if found else None, "server_path": None,
        "version": None, "required_version": SCRCPY_PROTOCOL_VERSION, "source": None,
        "install_hint": SCRCPY_INSTALL_HINT,
    }
    if found is None:
        return entry
    source, server, binary = found
    entry["source"] = source
    entry["server_path"] = str(server)
    if not server.is_file():
        entry["state"] = "error"
        entry["error"] = f"no scrcpy-server file at {server} (from {source})"
        return entry
    # Only the server an installed scrcpy ships takes that scrcpy's version:
    # a file named by a variable may come from any release.
    version = (_scrcpy_cli_version(binary) if source == "scrcpy"
               else scrcpy_server_version(server))
    entry["version"] = version
    if version is None:
        entry["state"] = "error"
        entry["error"] = (f"'{binary} --version' did not name a version" if source == "scrcpy"
                          else f"cannot tell which scrcpy version {server} is")
        entry["install_hint"] = (
            f"Name the file scrcpy-server-v{SCRCPY_PROTOCOL_VERSION}, or pass "
            f"'canvas serve --scrcpy-server PATH --scrcpy-version {SCRCPY_PROTOCOL_VERSION}'.")
    elif version != SCRCPY_PROTOCOL_VERSION:
        entry["state"] = "error"
        entry["error"] = (f"scrcpy-server {version} found; Mobile Canvas speaks "
                          f"{SCRCPY_PROTOCOL_VERSION} only and falls back without it")
    else:
        entry["state"] = "ok"
        entry["ready"] = True
        entry["install_hint"] = None
    return entry


NODE_MIN_MAJOR = 22  # what ios-device-daemon.mjs needs
NODE_INSTALL_HINT = (
    f"Install Node {NODE_MIN_MAJOR} or newer: brew install node (macOS), or see "
    "https://nodejs.org; or point AUTONOM_NODE at a node binary.")


def _node_entry() -> dict[str, Any]:
    """The Node the CLI would start the iOS device daemon with."""
    from . import ios_daemon  # noqa: PLC0415 - kept off quick verbs' import path

    explicit = os.environ.get(ios_daemon.NODE_ENV)
    path = ios_daemon.find_node()
    entry: dict[str, Any] = {
        "state": "missing", "optional": True, "capability": "ios.device_daemon",
        "ready": False, "path": path, "version": None,
        "required_version": f">={NODE_MIN_MAJOR}",
        "source": ios_daemon.NODE_ENV if explicit else ("PATH" if path else None),
        "install_hint": NODE_INSTALL_HINT,
    }
    if not path:
        entry["error"] = (f"{ios_daemon.NODE_ENV}={explicit} points at no file" if explicit
                          else "node is not on PATH")
        return entry
    try:
        completed = subprocess.run(
            [path, "--version"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL, text=True, check=False, timeout=10)
        found = re.match(r"v?(\d+)(\.\d+)*", (completed.stdout or "").strip())
    except (OSError, subprocess.TimeoutExpired):
        found = None
    if found is None or completed.returncode != 0:
        entry.update(state="error", error=f"'{path} --version' did not name a version")
        return entry
    entry["version"] = found.group(0).lstrip("v")
    if int(found.group(1)) < NODE_MIN_MAJOR:
        entry.update(state="error", error=f"node {entry['version']} at {path} is older than "
                                          f"{NODE_MIN_MAJOR}")
        return entry
    entry.update(state="ok", ready=True, install_hint=None)
    return entry


def node_check(tools: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The Node entry, and a warning when this host drives iOS without the
    device daemon: every read and tap then works, only slower, and nothing
    but a reply's `transport_reason` would say so."""
    from . import ios_daemon  # noqa: PLC0415 - kept off quick verbs' import path

    entry = _node_entry()
    drives_ios = all(tools[name]["state"] == "ok" for name in ("simctl", "idb"))
    if entry["ready"] or not drives_ios or ios_daemon.disabled():
        return entry, []
    return entry, [{
        "code": "ios_daemon_node_unavailable",
        "error": f"the iOS device daemon cannot start: {entry['error']}; iOS reads and "
                 "inputs work, but each starts its own idb process and takes about "
                 "twice as long",
        "hint": entry["install_hint"],
    }]


def _ios_state(tools: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any],
                                               list[dict[str, Any]], list[dict[str, Any]]]:
    """The Xcode / SimulatorKit / companion / AXe picture, and what it means
    for HID input. Returns (ios section, capabilities, checks, warnings).

    Measured on Xcode 27: SimulatorKit lives only in Contents/SharedFrameworks,
    and a companion built before the fix fails every tap with "SimulatorKit is
    required for HID interactions" while describe-all still works — so tree and
    HID readiness are reported separately.
    """
    from . import ui_ios

    xcode = ios_simctl.xcode_info()
    companion = tools["idb_companion"].pop("_info", None)
    verdict = ios_idb.hid_assess(xcode, companion)
    axe_path = ui_ios.find_axe()
    axe_exists = bool(axe_path) and (Path(axe_path).expanduser().is_file()
                                     or shutil.which(axe_path) is not None)
    axe = {"state": "ok" if axe_exists else "missing", "path": axe_path if axe_exists else None,
           "version": _axe_version(axe_path) if axe_exists else None,
           "install_hint": None if axe_exists else "brew install cameroncooke/axe/axe"}
    warnings: list[dict[str, Any]] = []
    try:
        mode = ui_ios.hid_mode()
    except errors.AutonomError as exc:
        mode = "auto"
        warnings.append({"code": "invalid_ios_hid_mode", "variable": ui_ios.HID_ENV,
                         "error": exc.message, "hint": exc.hint})

    tree_ready = tools["idb"]["state"] == "ok" and tools["idb_companion"]["state"] == "ok"
    idb_hid = tree_ready and verdict["ready"]
    axe_ready = axe_exists and tools["simctl"]["state"] == "ok"
    if mode == "idb":
        backend = "idb" if idb_hid else None
    elif mode == "axe":
        backend = "axe" if axe_ready else None
    else:
        backend = "idb" if idb_hid else ("axe" if axe_ready else None)
    ui_ready = tree_ready and backend is not None
    degraded = None
    if tree_ready and backend == "axe":
        degraded = f"tree through idb; tap/swipe/type/key through AXe ({axe_path})"
    elif tree_ready and backend is None:
        degraded = ("tree works; tap/swipe/type/key fail: "
                    + (verdict["reason"] or "no HID backend is available"))

    capabilities = {
        "ios_tree": {"ready": tree_ready, "needs": "idb + idb_companion"},
        "ios_hid": {
            "ready": idb_hid,
            "needs": "idb_companion that loads SimulatorKit (>= 1.6.2 on Xcode 27), or AXe",
            "backend": backend,
            "axe_ready": axe_ready,
            "degraded": None if idb_hid else (verdict["reason"] or None),
        },
        "ios_ui": {"ready": ui_ready, "needs": "idb + idb_companion", "degraded": degraded},
    }

    if not verdict["ready"]:
        hint = f"{ios_idb.HID_UPGRADE_FIX}."
        if axe_exists:
            hint += f" Until then HID verbs route through AXe ({axe_path})."
        else:
            hint += " Or install AXe (brew install cameroncooke/axe/axe) to route HID through it."
        built = (companion or {}).get("version") or (
            f"built {(companion or {}).get('build_date')}")
        warnings.append({
            "code": "idb_companion_predates_xcode27",
            "error": f"idb_companion ({built}) loads SimulatorKit from "
                     f"{xcode.get('developer_dir')}/Library/PrivateFrameworks, which does "
                     f"not exist on Xcode {xcode.get('xcode_version') or '27+'}"
                     + (f"; SimulatorKit is at {xcode['simulatorkit_path']}"
                        if xcode.get("simulatorkit_path") else ""),
            "hint": hint,
            "fix": ios_idb.HID_UPGRADE_FIX,
        })

    # Fixes are printed for the reader to run; doctor never runs them.
    checks = [
        {"name": "xcode_developer_dir", "ok": bool(xcode.get("developer_dir")), "required": True,
         "detail": xcode.get("developer_dir"),
         "fix": None if xcode.get("developer_dir")
         else XCODE_SELECT_FIX},
        {"name": "simulatorkit", "ok": bool(xcode.get("simulatorkit_path")), "required": True,
         "detail": xcode.get("simulatorkit_path"),
         "fix": None if xcode.get("simulatorkit_path")
         else "Install Xcode (SimulatorKit ships with it) and select it with xcode-select"},
        {"name": "idb_companion_hid", "ok": bool(idb_hid), "required": not axe_ready,
         "detail": verdict["reason"],
         "fix": None if idb_hid else (ios_idb.HID_UPGRADE_FIX if not verdict["ready"]
                                      else BREW_TRUST_HINT)},
        {"name": "axe", "ok": axe_exists, "required": False, "detail": axe_path,
         "fix": None if axe_exists else "brew install cameroncooke/axe/axe"},
    ]

    ios = {
        "developer_dir": xcode.get("developer_dir"),
        "xcode_version": xcode.get("xcode_version"),
        "xcode_build": xcode.get("xcode_build"),
        "simulatorkit_path": xcode.get("simulatorkit_path"),
        "simulatorkit_legacy_present": xcode.get("simulatorkit_legacy"),
        "simulatorkit_shared_present": xcode.get("simulatorkit_shared"),
        "idb_companion": {
            "path": tools["idb_companion"].get("path"),
            "version": (companion or {}).get("version"),
            "build_date": (companion or {}).get("build_date"),
            "predates_xcode27_fix": verdict["companion_predates_fix"],
        },
        "axe": axe,
        "hid_mode": mode,
        "hid_backend": backend,
    }
    return ios, capabilities, checks, warnings


def _booted_simulators(simctl: dict[str, Any]) -> list[dict[str, Any]]:
    if not simctl.get("path"):
        return []
    from . import ios_slim  # noqa: PLC0415 - doctor's quick paths do not need it

    return [ios_slim.doctor_row(udid)
            for udid in ios_simctl.booted_udids(str(simctl["path"]))]


def collect(args: Any = None) -> dict[str, Any]:
    explicit = lambda name: getattr(args, name, None) if args else None  # noqa: E731

    tools = {
        "adb": _probe_binary("adb", lambda: adb_mod.find_adb(explicit("adb")), _adb_version),
        "simctl": _probe_binary(
            "simctl", lambda: ios_simctl.find_simctl(explicit("simctl")), _xcrun_version
        ),
        "idb": _idb_entry(explicit("idb")),
        "idb_companion": _companion_entry(),
        "mitmdump": _probe_binary(
            "mitmdump", lambda: _find_mitmdump(explicit("mitmdump")), _mitmdump_version
        ),
    }

    capabilities = {
        "android": {
            "ready": tools["adb"]["state"] == "ok",
            "needs": "adb",
        },
        "ios_session": {
            "ready": tools["simctl"]["state"] == "ok",
            "needs": "xcrun (Xcode)",
        },
        "network": {
            "ready": tools["mitmdump"]["state"] == "ok",
            "needs": "mitmdump (mitmproxy)",
        },
    }
    ios_state, ios_caps, checks, ios_warnings = _ios_state(tools)
    capabilities.update(ios_caps)
    # Which booted simulators are slimmed (`simulator slim`): the device list
    # and each one's override store file. Information only: not part of
    # health or `--strict`.
    ios_state["booted_simulators"] = _booted_simulators(tools["simctl"])
    # The on-device Android helper: the JDK and SDK tools found and whether
    # their build is cached; never a build, never a device call. Not in
    # `tools`, so it never gates `--strict`.
    from . import android_helper  # noqa: PLC0415 - kept off quick verbs' import path

    helper_cap, helper_warnings = android_helper.doctor_capability(
        tools["adb"]["path"] if tools["adb"]["state"] == "ok" else None)
    capabilities["android_helper"] = helper_cap

    # Optional profilers never gate `--strict` (is_healthy reads `tools` only):
    # a missing xctrace narrows what metrics can do, it does not break the host.
    from .metrics import presets as presets_mod

    metrics_caps = {
        "android_meminfo": tools["adb"]["state"] == "ok",
        "ios_host_ps": shutil.which("ps") is not None,
        "ios_xctrace": presets_mod.xctrace_available(tools["simctl"].get("path")),
        "flutter_frame_summary": True,
    }

    record = session_mod.load_current()
    session_summary = None
    if record:
        session_summary = {
            "session_id": record.get("session_id"),
            "platform": record.get("platform"),
            "target_id": record.get("target_id"),
            "app_id": record.get("app_id"),
            "artifacts_dir": record.get("artifacts_dir"),
        }

    network_state, orphans, warnings = _runtime_state(record)
    warnings.extend(ios_warnings)
    warnings.extend(helper_warnings)
    node, node_warnings = node_check(tools)
    warnings.extend(node_warnings)

    overrides, override_warnings = _overrides()
    warnings.extend(override_warnings)

    # The mock registry outlives every session, so doctor is the one place
    # guaranteed to reveal a rule left enabled days ago.
    from .network import mocks as mocks_mod

    mocks_state = mocks_mod.summary()
    if mocks_state["active"]:
        warnings.append({
            "code": "persistent_mocks_active",
            "error": f"{mocks_state['active']} mock rule(s) are enabled in the "
                     f"persistent registry and will fake responses whenever a "
                     f"proxy runs",
            "hint": "Review with 'autonom network mock list', switch off with "
                    "'autonom network mock disable --all'.",
        })

    return {
        "ok": True,
        "tools": tools,
        # Kept out of `tools`: is_healthy and `--strict` read every tool there.
        "optional_tools": {"scrcpy": _scrcpy_entry(), "node": node},
        "capabilities": capabilities,
        "ios": ios_state,
        "checks": checks,
        "metrics": metrics_caps,
        "session": session_summary,
        "network": network_state,
        "mocks": mocks_state,
        "overrides": overrides,
        "orphans": orphans,
        "warnings": warnings,
    }


def _find_mitmdump(explicit: str | None) -> str:
    candidate = explicit or os.environ.get("AUTONOM_MITMDUMP")
    if candidate:
        return candidate
    path = shutil.which("mitmdump")
    if not path:
        raise errors.tool_missing("mitmdump")
    return path


def _runtime_state(record: dict[str, Any] | None) -> tuple[dict[str, Any], list, list]:
    orphans: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    network = {"running": False, "proxy_port": None, "attached": False}

    # Machine-wide sweep first: it decides whether a proxy is *owned* (its
    # session directory and proxy.json are intact) or orphaned. The block
    # below used to call the newest proxy an orphan merely because no session
    # was current, while `processes` listed the same pid as live and owned —
    # one process, two contradictory answers in one report.
    from . import processes as processes_mod

    machine = processes_mod.scan()
    owned_pids = {entry.get("pid") for entry in machine["live"]}

    proxy_file = _latest_proxy_file(record)
    if proxy_file and proxy_file.exists():
        try:
            proxy = json.loads(proxy_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            proxy = {}
        pid = proxy.get("pid")
        alive = session_mod.pid_alive(pid)
        network = {"running": alive, "proxy_port": proxy.get("port"),
                   "attached": bool((record or {}).get("network", {}).get("attached"))}
        if alive and not record and pid not in owned_pids:
            orphans.append({"kind": "proxy", "pid": pid, "port": proxy.get("port"),
                            "hint": "autonom network stop"})

    if record:
        background = record.get("background") or {}
        for kind, key in (("log_stream", "log_stream_pid"), ("recorder", "recorder_pid")):
            pid = background.get(key)
            if pid and not session_mod.pid_alive(pid):
                warnings.append({"code": "stale_background_pid", "kind": kind, "pid": pid,
                                 "hint": "The session records a pid that is no longer running."})

    # The block above can only see what the current working directory knows
    # about, which is exactly how a proxy started elsewhere held a port for
    # hours while doctor reported a clean machine; the sweep fills the rest in.
    seen = {item.get("pid") for item in orphans}
    for entry in machine["orphans"]:
        if entry.get("pid") in seen:
            continue
        orphans.append({**entry, "hint": "autonom cleanup"})

    # A live proxy in someone else's directory is not an orphan — `network stop`
    # can still reach it from there — but it is invisible from here, holds a
    # port, and may be intercepting traffic nobody is watching. Name it.
    current_session = (record or {}).get("session_id")
    foreign = [entry for entry in machine["live"]
               if entry.get("session_id") != current_session or not record]
    if foreign:
        warnings.append({
            "code": "foreign_proxy_running",
            "error": f"{len(foreign)} Autonom proxy/proxies belong to another session: "
                     + ", ".join(f"pid {item['pid']}"
                                 + (f" ({item['artifacts_dir']})" if item.get("artifacts_dir")
                                    else "")
                                 for item in foreign[:5]),
            "hint": "Run 'autonom network stop' from that session's directory, or "
                    "'autonom cleanup --all' to stop every Autonom process.",
        })

    if machine["stale_entries"]:
        warnings.append({
            "code": "stale_process_entries",
            "error": f"{len(machine['stale_entries'])} process registry entr(ies) "
                     f"point at pids that are gone",
            "hint": "Run 'autonom cleanup' to reap them.",
        })

    # A group whose recorded leader is gone is never an orphan (cleanup does
    # not signal it: the group id may have been reused), so it would appear
    # nowhere in this report. Name each one with its own inspection hint.
    for remnant in machine.get("group_remnants") or []:
        warnings.append({
            "code": "group_remnant_left_running",
            "error": f"process group {remnant.get('pid')} recorded for "
                     f"{remnant.get('kind') or 'a process'} lost its leader and still "
                     f"has members {remnant.get('members') or []}; it was left running "
                     "and may not be Autonom's",
            "hint": remnant.get("hint") or "Inspect it with 'ps -Ao pid,pgid,command'.",
            "group_remnant": remnant,
        })

    dangling = _dangling_attachment(record, network)
    if dangling:
        warnings.append(dangling)

    warnings.extend(_foreign_attachments(record, machine["live"]))

    return network, orphans, warnings


def _foreign_attachments(record: dict[str, Any] | None,
                         live: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Emulators whose global proxy points at an Autonom proxy nobody here owns.

    Found on a real machine: a session from three days earlier had attached
    the emulator to its proxy and never detached; the proxy was still alive,
    so `device_may_be_left_attached` (which needs a *dead* proxy) stayed
    silent while every request from the emulator was routed through a
    capture nobody was reading. This looks at every running emulator, not
    just the session's target, because the attachment outlives the session.
    """
    if not live:
        return []
    try:
        adb_path = adb_mod.find_adb()
        devices = adb_mod.list_devices(adb_path)
    except errors.AutonomError:
        return []
    except (subprocess.TimeoutExpired, OSError) as exc:
        return [_probe_timeout(None, "adb devices", exc)]
    ports_by_pid = {entry.get("pid"): entry for entry in live if entry.get("port")}
    current_port = ((record or {}).get("network") or {}).get("proxy_port")
    found: list[dict[str, Any]] = []
    for device in devices:
        if device.state != "device" or not device.serial.startswith("emulator-"):
            continue
        try:
            completed = adb_mod.run_adb(
                adb_path, ["shell", "settings", "get", "global", "http_proxy"],
                serial=device.serial, timeout=10, check=False,
            )
        except errors.AutonomError:
            continue
        except (subprocess.TimeoutExpired, OSError) as exc:
            # A hung emulator used to take the whole report down with a
            # traceback; the proxy check for that one device is skipped instead.
            found.append(_probe_timeout(device.serial, "settings get global http_proxy", exc))
            continue
        value = (completed.stdout if isinstance(completed.stdout, str) else "").strip()
        if not value or value in ("null", ":0"):
            continue
        host, _, port_text = value.rpartition(":")
        if host != "10.0.2.2" or not port_text.isdigit():
            continue
        port = int(port_text)
        if current_port and port == int(current_port):
            continue
        owner = next((entry for entry in ports_by_pid.values() if entry.get("port") == port), None)
        if owner is None:
            continue
        found.append({
            "code": "device_attached_to_foreign_proxy",
            "target_id": device.serial,
            "device_proxy": value,
            "pid": owner.get("pid"),
            "session_id": owner.get("session_id"),
            "error": f"{device.serial} routes all traffic through Autonom proxy pid "
                     f"{owner.get('pid')} (session {owner.get('session_id')}), which "
                     "this session does not own",
            "hint": "Run 'autonom network detach' from that session's context, or "
                    "'adb shell settings put global http_proxy :0' to clear it by hand.",
        })
    return found


def _probe_timeout(target_id: str | None, probe: str, exc: BaseException) -> dict[str, Any]:
    subject = target_id or "adb"
    timed_out = isinstance(exc, subprocess.TimeoutExpired)
    return {
        "code": "probe_timed_out" if timed_out else "probe_failed",
        "target_id": target_id,
        "probe": probe,
        "error": f"{subject} did not answer '{probe}'"
                 + (f" within {exc.timeout:g}s" if timed_out and exc.timeout else f": {exc}"),
        "hint": "The device may be busy or hung; its proxy attachment was not checked. "
                "Retry 'autonom doctor', or inspect it with 'adb -s <serial> shell'.",
    }


def _latest_proxy_file(record: dict[str, Any] | None) -> Path | None:
    if record:
        return Path(record["artifacts_dir"]) / "network" / "proxy.json"
    root = session_mod.sessions_home()
    if not root.is_dir():
        return None
    candidates = sorted(root.glob("*/network/proxy.json"), key=lambda p: p.stat().st_mtime,
                        reverse=True)
    return candidates[0] if candidates else None


def _dangling_attachment(record: dict[str, Any] | None, network: dict[str, Any]) -> dict[str, Any] | None:
    """A device left pointing at a dead proxy has no working network."""
    source = record
    if source is None:
        root = session_mod.sessions_home()
        if not root.is_dir():
            return None
        sessions = sorted(root.glob("*/session.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not sessions:
            return None
        try:
            source = json.loads(sessions[0].read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
    attached = (source.get("network") or {}).get("attached")
    if attached and not network.get("running"):
        return {
            "code": "device_may_be_left_attached",
            "platform": source.get("platform"),
            "target_id": source.get("target_id"),
            "hint": "Run 'autonom network detach' to restore the device's previous proxy setting.",
        }
    return None


def is_healthy(report: dict[str, Any]) -> bool:
    return all(entry["state"] == "ok" for entry in report["tools"].values())
