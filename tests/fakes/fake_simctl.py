#!/usr/bin/env python3
"""Deterministic stand-in for `xcrun` (simctl subset), used by Autonom tests.

Invoked exactly as the real driver is: ``<this> simctl <subcommand> …``.
Records every invocation to ``$AUTONOM_FAKE_LOG`` and reads canned state from
``$AUTONOM_FAKE_STATE``.

State keys used by the simulator controls (all optional):

``shutdown_ignored`` ``shutdown`` exits 0 but leaves the device state unchanged
``ui``               ``{"appearance": ..., "content_size": ...}`` that ``simctl ui``
                     reports and updates
``pasteboard``       what ``pbcopy`` stored and ``pbpaste`` prints
``status_bar``       the live overrides (flag name -> value) ``status_bar override``
                     stores, ``list`` prints and ``clear`` drops
``status_bar_ignored`` ``override``/``clear`` exit 0 and change nothing
``status_bar_names`` ``list`` prints enumeration names instead of raw values
``notify``           Darwin notification states ``notifyutil -s`` stores and
                     ``notifyutil -g`` prints
``notify_ignored``   ``notifyutil -s`` exits 0 and stores nothing
``app_info``         ``{bundle: {"CFBundleExecutable": ..., ...}}`` that ``appinfo``
                     prints; any other bundle is an error, as for an app that is
                     not installed
``app_bundle``       the path ``get_app_container <udid> <bundle> app`` prints
                     (default ``(null)``: no bundle a test did not create)
``privacy_help``     the text ``help privacy`` prints (default: Xcode 27.0's)
``simctl_hang``      ``{argv prefix: seconds}``: sleep that long first (a wedged
                     simctl, for timeout paths)
``pushes``           every ``push <udid> <bundle> <file>``: ``{udid, bundle, payload,
                     text}``, the file's JSON and exact text (the file is temporary)

launchd overrides (``simulator slim``), per device under ``launchd[<udid>]``:

``launchd``          ``{udid: {"disabled": {label: bool}, "loaded": [label],
                     "system": [label]}}``: what ``launchctl print-disabled`` prints and
                     ``disable`` / ``enable`` / ``bootstrap`` change. ``system`` names the
                     loaded services of the ``system`` domain; every other one is in the
                     user's, as in iOS 27.3. A boot loads ``disabled`` from
                     the store file ``$AUTONOM_SIMDEVICE_TMP_ROOT/
                     com.apple.CoreSimulator.SimDevice.<udid>/disabled.plist`` (never
                     from the real ``/private/var/tmp``: without the variable nothing
                     is read)
``slim_store_ignored`` a boot does not read the store file (overrides set with
                     ``launchctl disable`` still survive the reboot)
``slim_store_unwritten`` ``disable``/``enable`` leave the store file alone. Normally they
                     write it, as launchd does: all its overrides, without the numbers
                     and dictionaries that something else may have put there
``slim_overrides_lost`` a boot forgets every override (a runtime that keeps none)
``launchctl_ignored`` ``disable``/``enable`` exit 0 and change nothing
``launchd_bootout_gone`` labels whose ``bootout`` exits 3 (not loaded)
``print_disabled_style`` ``legacy`` prints ``=> true``/``=> false``
``runtime_root``     the ``runtimeRoot`` ``list runtimes -j`` reports for every runtime
``simctl_runtimes``  the whole ``list runtimes -j`` payload instead

A single label's failure is ``simctl_fail`` with the full argv prefix, e.g.
``{"simctl spawn <udid> launchctl disable user/foreground/com.apple.x": [1, "boom"]}``.

launchctl's domains, as seen on iOS 27.3: ``user/foreground`` (also ``user/<uid>``) and
``system`` share one list of overrides. A user service answers in ``system`` too, with a
warning. A system service is not found in the user's domain (3, 113) and its job file is
refused there (134). A job that is loaded already answers 37, a disabled one 119, a
missing file 2.
"""
from __future__ import annotations

import json
import os
import plistlib
import sys
import time
from pathlib import Path

PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d494844520000000100000001080600000"
    "01f15c4890000000a49444154789c6360000002000100ffff03000006"
    "00057dd8b7c40000000049454e44ae426082"
)

DEFAULT_DEVICES = {
    "devices": {
        "com.apple.CoreSimulator.SimRuntime.iOS-26-0": [
            {
                "udid": "AAAAAAAA-1111-2222-3333-BBBBBBBBBBBB",
                "name": "iPhone 17 Pro",
                "deviceTypeIdentifier": "com.apple.CoreSimulator.SimDeviceType.iPhone-17-Pro",
                "state": "Shutdown",
                "isAvailable": True,
            }
        ]
    }
}


# `xcrun simctl help privacy`, Xcode 27.0 (it prints to stderr and exits 0).
PRIVACY_HELP = """Grant, revoke, or reset privacy and permissions
Usage: simctl privacy <device> <action> <service> [<bundle identifier>]

\taction
\t     The action to take:
\t         grant - Grant access without prompting. Requires bundle identifier.
\t         revoke - Revoke access, denying all use of the service. Requires bundle identifier.
\t         reset - Reset access, prompting on next use. Bundle identifier optional.
\t     Some permission changes will terminate the application if running.
\tservice
\t     The service:
\t         all - Apply the action to all services.
\t         calendar - Allow access to calendar.
\t         contacts-limited - Allow access to basic contact info.
\t         contacts - Allow access to full contact details.
\t         location - Allow access to location services when app is in use.
\t         location-always - Allow access to location services at all times.
\t         photos-add - Allow adding photos to the photo library.
\t         photos - Allow full access to the photo library.
\t         media-library - Allow access to the media library.
\t         microphone - Allow access to audio input.
\t         motion - Allow access to motion and fitness data.
\t         reminders - Allow access to reminders.
\t         siri - Allow use of the app with Siri.
\tbundle identifier
\t     The bundle identifier of the target application.

Examples:
\treset all permissions: privacy <device> reset all
\tgrant test host photo permissions: privacy <device> grant photos com.example.app.test-host
"""

# The raw values Xcode 27.0's `status_bar override` parser assigns, which is
# what `status_bar list` prints back.
STATUS_BAR_ENUMS = {
    "dataNetwork": {"hide": 0, "wifi": 1, "3g": 6, "4g": 7, "lte": 8, "lte-a": 9,
                    "lte+": 10, "5g": 11, "5g+": 12, "5g-uwb": 13, "5g-uc": 14},
    "wifiMode": {"searching": 1, "failed": 2, "active": 3},
    "cellularMode": {"notSupported": 0, "searching": 1, "failed": 2, "active": 3},
    "batteryState": {"discharging": 0, "charging": 1, "charged": 2},
}


def status_bar_listing(overrides: dict, names: bool) -> str:
    """`status_bar list` as simctl prints it: a header, then one line per
    group that has an override (a group's other fields take simctl's
    defaults)."""
    def shown(key: str, default: str) -> str:
        value = overrides.get(key, default)
        if key in STATUS_BAR_ENUMS and not names:
            return str(STATUS_BAR_ENUMS[key].get(value, value))
        return str(value)

    lines = ["Current Status Bar Overrides:", "============================="]
    if "time" in overrides:
        lines.append(f"Time: {overrides['time']}")
    if "dataNetwork" in overrides:
        lines.append(f"DataNetworkType: {shown('dataNetwork', 'hide')}")
    if "wifiMode" in overrides or "wifiBars" in overrides:
        lines.append(f"WiFi Mode: {shown('wifiMode', 'active')}, "
                     f"WiFi Bars: {shown('wifiBars', '3')}")
    if {"cellularMode", "cellularBars", "operatorName"} & set(overrides):
        lines.append(f"Cell Mode: {shown('cellularMode', 'active')}, "
                     f"Cell Bars: {shown('cellularBars', '4')}")
        if "operatorName" in overrides:
            lines.append(f"Operator Name: {overrides['operatorName']}")
    if "batteryState" in overrides or "batteryLevel" in overrides:
        lines.append(f"Battery State: {shown('batteryState', 'charged')}, "
                     f"Battery Level: {shown('batteryLevel', '100')}, Not Charging: 0")
    return "\n".join(lines) + "\n"


def openstep(fields: dict) -> str:
    """`simctl appinfo`'s OpenStep-style dictionary."""
    body = []
    for key, value in sorted(fields.items()):
        text = str(value)
        if not text.replace("_", "").isalnum():
            text = '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
        body.append(f"    {key} = {text};")
    return "{\n" + "\n".join(body) + "\n}\n"


def launchd_of(state: dict, udid: str) -> dict:
    launchd = state.setdefault("launchd", {}).setdefault(udid, {})
    launchd.setdefault("disabled", {})
    launchd.setdefault("loaded", [])
    launchd.setdefault("system", [])
    return launchd


def store_file(udid: str) -> Path | None:
    root = os.environ.get("AUTONOM_SIMDEVICE_TMP_ROOT")
    return Path(root) / f"com.apple.CoreSimulator.SimDevice.{udid}" / "disabled.plist" \
        if root else None


def write_store(state: dict, udid: str) -> None:
    """launchd's own copy of its overrides, written on every change."""
    store = store_file(udid)
    if store is None or state.get("slim_store_ignored") or state.get("slim_store_unwritten"):
        return
    kept = {}
    if store.exists():
        try:
            kept = {label: value for label, value in plistlib.loads(store.read_bytes()).items()
                    if isinstance(value, str)}
        except Exception:  # noqa: BLE001 - launchd replaces a file it cannot read
            pass
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_bytes(plistlib.dumps({**kept, **launchd_of(state, udid)["disabled"]}))


def boot_launchd(state: dict, udid: str) -> None:
    """What launchd_sim does when a simulator boots: read the override store."""
    launchd = launchd_of(state, udid)
    launchd["loaded"] = []
    if state.get("slim_overrides_lost"):
        launchd["disabled"] = {}
        return
    store = store_file(udid)
    if state.get("slim_store_ignored") or store is None:
        return
    try:
        entries = plistlib.loads(store.read_bytes())
    except Exception:  # noqa: BLE001 - a missing or damaged file is a boot without overrides
        entries = {}
    launchd["disabled"] = {label: value for label, value in entries.items()
                           if isinstance(value, bool)}


def device_state(state: dict, udid: str) -> str:
    devices = state.get("simctl_devices", DEFAULT_DEVICES)
    for entries in devices["devices"].values():
        for entry in entries:
            if entry["udid"] == udid:
                return entry.get("state", "Shutdown")
    return "Unknown"


USER_DOMAINS = ("user/foreground", f"user/{os.getuid()}")


def split_service(target: str) -> tuple[str, str] | None:
    """(`system` or `user`, label) of a service target, None for a bad one."""
    for domain in USER_DOMAINS:
        if target.startswith(domain + "/"):
            return "user", target[len(domain) + 1:]
    head, slash, label = target.partition("/")
    return ("system", label) if head == "system" and slash and label else None


def print_domain(launchd: dict, domain: str, state: dict) -> None:
    in_system = set(launchd["system"])
    labels = [label for label in launchd["loaded"] if (label in in_system) == (domain == "system")]
    if domain == "user":
        labels += [f"UIKitApplication:{bundle}[5a06][rb-legacy]"
                   for bundle in state.get("running", [])]
    sys.stdout.write(f"{domain} = {{\n\ttype = {domain}\n\n\tservices = {{\n")
    for label in labels:
        sys.stdout.write(f"\t\t       0      - \t{label}\n")
    sys.stdout.write("\t}\n\n\tdisabled services = {\n")
    for label, value in sorted(launchd["disabled"].items()):
        sys.stdout.write(f'\t\t"{label}" => {"disabled" if value else "enabled"}\n')
    sys.stdout.write("\t}\n}\n")


def bootstrap(state: dict, launchd: dict, target: str, path: str) -> int:
    domain = "user" if target in USER_DOMAINS else target
    if domain not in ("system", "user"):
        sys.stderr.write("Unrecognized target specifier.\n")
        return 64
    if not Path(path).exists():
        sys.stderr.write(f"{path}: No such file or directory\n"
                         "Bootstrap failed: 2: No such file or directory\n")
        return 2
    label, system = Path(path).name.removesuffix(".plist"), False
    try:
        job = plistlib.loads(Path(path).read_bytes())
        label = job.get("Label") or label
        system = job.get("LimitLoadToSessionType") == "System"
    except Exception:  # noqa: BLE001 - tests write job files that are only named
        pass
    if system and domain == "user":
        sys.stderr.write("Bootstrap failed: 134: Service cannot load in requested session\n")
        return 134
    if launchd["disabled"].get(label):
        sys.stderr.write("Bootstrap failed: 119: Service is disabled\n")
        return 119
    if label in launchd["loaded"]:
        sys.stderr.write("Bootstrap failed: 37: Operation already in progress\n")
        return 37
    launchd["loaded"].append(label)
    if system:
        launchd["system"].append(label)
    write_state(state)
    return 0


def launchctl(state: dict, udid: str, args: list[str]) -> int | None:
    """`simctl spawn <udid> launchctl <args>` for the override verbs and `print`;
    None for anything else (`list` is answered by the caller)."""
    verb = args[0] if args else ""
    if verb not in ("print", "print-disabled", "disable", "enable", "bootout", "bootstrap"):
        return None
    if device_state(state, udid) != "Booted":
        sys.stderr.write("Unable to lookup in current state: "
                         f"{device_state(state, udid)}\n")
        return 149
    launchd = launchd_of(state, udid)
    disabled = launchd["disabled"]
    if verb == "print-disabled":
        if not disabled and state.get("print_disabled_style") != "legacy":
            sys.stdout.write("\tdisabled services = (no disabled services)\n")
            return 0
        legacy = state.get("print_disabled_style") == "legacy"
        words = {True: "true" if legacy else "disabled",
                 False: "false" if legacy else "enabled"}
        sys.stdout.write("\tdisabled services = {\n")
        for label in sorted(disabled):
            sys.stdout.write(f'\t\t"{label}" => {words[bool(disabled[label])]}\n')
        sys.stdout.write("\t}\n")
        return 0
    if verb == "bootstrap":
        return bootstrap(state, launchd, args[1], args[2])
    if state.get("launchd_one_domain") and args[1].startswith("user"):
        sys.stderr.write("Unrecognized target specifier.\n")
        return 64
    if verb == "print" and (args[1] == "system" or args[1] in USER_DOMAINS):
        print_domain(launchd, "system" if args[1] == "system" else "user", state)
        return 0
    service = split_service(args[1])
    if service is None:
        sys.stderr.write("Unrecognized target specifier.\n")
        return 64
    domain, label = service
    if verb in ("disable", "enable"):
        if not state.get("launchctl_ignored"):
            disabled[label] = verb == "disable"
            write_store(state, udid)
            write_state(state)
        return 0
    in_system = label in launchd["system"]
    found = label in launchd["loaded"] and not (in_system and domain == "user")
    if verb == "print":
        if not found:
            sys.stderr.write(f'Bad request.\nCould not find service "{label}" in domain\n')
            return 113
        sys.stdout.write(f"{'system' if in_system else 'user/0'}/{label} = {{\n}}\n")
        return 0
    if label in state.get("launchd_bootout_gone", []) or not found:
        sys.stderr.write("Boot-out failed: 3: No such process\n")
        return 3
    if domain == "system" and not in_system:
        sys.stderr.write(f"Warning: Please switch to user/foreground/{label} service "
                         "identifier (rdar://78126471)\n")
    launchd["loaded"].remove(label)
    if in_system:
        launchd["system"].remove(label)
    write_state(state)
    return 0


def load_state() -> dict:
    path = os.environ.get("AUTONOM_FAKE_STATE")
    if not path or not Path(path).exists():
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_state(state: dict) -> None:
    path = os.environ.get("AUTONOM_FAKE_STATE")
    if path:
        Path(path).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def record(argv: list[str]) -> None:
    path = os.environ.get("AUTONOM_FAKE_LOG")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"tool": "simctl", "argv": argv}) + "\n")


def main(argv: list[str]) -> int:
    record(argv)
    state = load_state()

    for prefix, seconds in (state.get("simctl_hang") or {}).items():
        if " ".join(argv).startswith(prefix):
            time.sleep(float(seconds))

    for prefix, outcome in (state.get("simctl_fail") or {}).items():
        if " ".join(argv).startswith(prefix):
            code, message = outcome
            sys.stderr.write(message + "\n")
            return int(code)

    if argv[:1] == ["xctrace"]:
        # Off unless a test opts in — doctor/presets probes must stay honest
        # about hosts without Xcode.
        if not state.get("xctrace"):
            sys.stderr.write("xcrun: error: unable to find utility \"xctrace\"\n")
            return 1
        if argv[1:2] == ["version"]:
            sys.stdout.write("xctrace version 16.0\n")
            return 0
        if argv[1:2] == ["record"]:
            if state.get("xctrace_fail"):
                sys.stderr.write(state.get("xctrace_fail") + "\n")
                return 1
            output = argv[argv.index("--output") + 1]
            Path(output).mkdir(parents=True, exist_ok=True)
            (Path(output) / "info.plist").write_text("fake trace\n")
            return 0
        return 0

    if argv[:1] != ["simctl"]:
        sys.stderr.write(f"fake xcrun: unsupported driver {argv[:1]}\n")
        return 1
    args = argv[1:]

    if args[:2] == ["list", "devices"]:
        sys.stdout.write(json.dumps(state.get("simctl_devices", DEFAULT_DEVICES)))
        return 0

    if args[:1] == ["push"] and len(args) >= 4:
        # `push <udid> <bundle> <file>`: the file is temporary, so what it held
        # is kept under `pushes` (parsed JSON, or the text when it is not JSON)
        try:
            text = Path(args[3]).read_text(encoding="utf-8")
        except OSError as exc:
            sys.stderr.write(f"An error was encountered processing the command: {exc}\n")
            return 1
        try:
            content = json.loads(text)
        except ValueError:
            content = text
        if os.environ.get("AUTONOM_FAKE_STATE"):
            state.setdefault("pushes", []).append(
                {"udid": args[1], "bundle": args[2], "payload": content, "text": text})
            write_state(state)
        return 0

    if args[:1] == ["bootstatus"]:
        devices = state.setdefault("simctl_devices", json.loads(json.dumps(DEFAULT_DEVICES)))
        for entries in devices["devices"].values():
            for entry in entries:
                if entry["udid"] == args[1]:
                    if entry.get("state") != "Booted":
                        boot_launchd(state, args[1])
                    entry["state"] = "Booted"
        write_state(state)
        return 0

    if args[:2] == ["list", "runtimes"]:
        devices = state.get("simctl_devices", DEFAULT_DEVICES)
        root = state.get("runtime_root", "/nonexistent/RuntimeRoot")
        sys.stdout.write(json.dumps(state.get("simctl_runtimes", {"runtimes": [
            {"identifier": identifier, "runtimeRoot": root, "isAvailable": True}
            for identifier in devices["devices"]]})))
        return 0

    if args[:1] == ["spawn"] and args[2:3] == ["launchctl"]:
        code = launchctl(state, args[1], args[3:])
        if code is not None:
            return code

    if args[:1] == ["shutdown"]:
        # Mirror the real state machine so a shutdown-write-boot sequence can
        # be proven by the device list rather than assumed from exit codes.
        # `shutdown_ignored` reproduces a shutdown that returned 0 and left
        # the device Booted.
        if state.get("shutdown_ignored"):
            return 0
        devices = state.setdefault("simctl_devices", json.loads(json.dumps(DEFAULT_DEVICES)))
        for entries in devices["devices"].values():
            for entry in entries:
                if args[1:2] == ["all"] or entry["udid"] == args[1]:
                    entry["state"] = "Shutdown"
        write_state(state)
        return 0

    if args[:1] == ["ui"] and len(args) >= 3:
        # `ui <udid> appearance|content_size [value]`: set, or print the current.
        ui = state.setdefault("ui", {})
        defaults = {"appearance": "light", "content_size": "large"}
        if len(args) > 3:
            ui[args[2]] = args[3]
            write_state(state)
            return 0
        sys.stdout.write(str(ui.get(args[2], defaults.get(args[2], ""))) + "\n")
        return 0

    if args[:2] == ["help", "privacy"]:
        sys.stderr.write(state.get("privacy_help", PRIVACY_HELP))
        return 0

    if args[:1] == ["appinfo"] and len(args) >= 3:
        info = (state.get("app_info") or {}).get(args[2])
        if not info:
            sys.stderr.write("An error was encountered processing the command "
                             "(domain=IXErrorDomain, code=2):\nNo such app\n")
            return 1
        sys.stdout.write(openstep({"CFBundleIdentifier": args[2], **info}))
        return 0

    if args[:1] == ["status_bar"] and len(args) >= 3:
        overrides = state.setdefault("status_bar", {})
        if args[2] == "list":
            sys.stdout.write(status_bar_listing(overrides, bool(state.get("status_bar_names"))))
            return 0
        if args[2] == "clear":
            if not state.get("status_bar_ignored"):
                overrides.clear()
                write_state(state)
            return 0
        if args[2] == "override":
            flags = args[3:]
            if not flags:
                sys.stderr.write("No arguments were specified, nothing to do.\n")
                return 1
            if not state.get("status_bar_ignored"):
                for flag, value in zip(flags[::2], flags[1::2]):
                    overrides[flag.lstrip("-")] = value
                write_state(state)
            return 0
        sys.stderr.write(f"Unknown argument '{args[2]}'\n")
        return 1

    if args[:1] == ["spawn"] and args[2:3] == ["notifyutil"]:
        # `notifyutil -s <name> <state> -p <name> -g <name>`, in order.
        notify = state.setdefault("notify", {})
        rest = args[3:]
        index = 0
        while index < len(rest):
            option = rest[index]
            if option == "-s" and index + 2 < len(rest):
                if not state.get("notify_ignored"):
                    notify[rest[index + 1]] = int(rest[index + 2])
                    write_state(state)
                index += 3
            elif option == "-g" and index + 1 < len(rest):
                sys.stdout.write(f"{rest[index + 1]} {notify.get(rest[index + 1], 0)}\n")
                index += 2
            elif option == "-p" and index + 1 < len(rest):
                index += 2
            else:
                index += 1
        return 0

    if args[:1] == ["pbcopy"]:
        state["pasteboard"] = sys.stdin.read()
        write_state(state)
        return 0

    if args[:1] == ["pbpaste"]:
        sys.stdout.write(state.get("pasteboard", ""))
        return 0

    if args[:1] == ["listapps"]:
        installed = state.get("installed", ["com.example.app"])
        sys.stdout.write("{" + " ".join(f'"{app}" = {{}};' for app in installed) + "}")
        return 0

    if args[:1] == ["install"]:
        installed = state.setdefault("installed", [])
        bundle = state.get("install_bundle_id", "com.example.app")
        if bundle not in installed:
            installed.append(bundle)
        write_state(state)
        return 0

    if args[:1] == ["uninstall"]:
        installed = state.setdefault("installed", [])
        if args[2] in installed:
            installed.remove(args[2])
        write_state(state)
        return 0

    if args[:1] == ["launch"]:
        sys.stdout.write(f"{args[2]}: 4242\n")
        return 0

    if args[:1] == ["terminate"]:
        return 0 if args[2] in state.get("running", ["com.example.app"]) else 1

    if args[:2] == ["io", args[1]] and len(args) >= 3 and args[2] == "screenshot":
        Path(args[3]).write_bytes(PNG)
        return 0

    if args[:1] == ["get_app_container"]:
        if args[3:4] == ["app"]:
            # No bundle on disk unless a test provides one: never a path on
            # the host that a test did not create.
            sys.stdout.write(state.get("app_bundle", "(null)") + "\n")
            return 0
        sys.stdout.write(state.get("container", "/tmp/fake-container") + "\n")
        return 0

    if args[:1] == ["spawn"] and "launchctl" in args:
        # `launchctl list` inside the sim: UIKit apps carry their bundle id.
        # Default pid 1 exists on every host, so `ps -p` measurements work.
        pid = state.get("launchctl_pid", "1")
        bundles = state.get("running", ["com.example.app"])
        sys.stdout.write("PID\tStatus\tLabel\n")
        for bundle in bundles:
            sys.stdout.write(f"{pid}\t0\tUIKitApplication:{bundle}[0xd5f][77]\n")
        for label in ((state.get("launchd") or {}).get(args[1]) or {}).get("loaded", []):
            sys.stdout.write(f"-\t0\t{label}\n")
        return 0

    if args[:1] == ["spawn"] and "log" in args:
        for line in state.get("ios_log", []):
            sys.stdout.write(line + "\n")
        return 0

    # openurl / privacy / location / addmedia / shutdown succeed silently.
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
