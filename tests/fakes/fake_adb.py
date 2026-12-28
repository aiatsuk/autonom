#!/usr/bin/env python3
"""Deterministic stand-in for `adb`, used by Autonom tests.

Records every invocation to ``$AUTONOM_FAKE_LOG`` (one JSON array element per
line) so tests can assert **what was actually executed**, not what the CLI
reported. Canned responses are overridable through ``$AUTONOM_FAKE_STATE``,
a JSON file read fresh on every call.

State keys (all optional):

``devices``         list of ``[serial, state, "key:value ..."]`` rows
``ui_dump``         path to a uiautomator XML file to echo
``logcat``          list of raw logcat lines
``pidof``           mapping of package -> pid string
``settings``        mapping of setting name -> current value
``clock_skew``      seconds the fake device clock lags the host (default 0)
``fail``            mapping of "joined argv prefix" -> [exit_code, message]
``avd_names``       mapping of serial -> AVD name for ``emu avd name``
``boot_ids``        mapping of serial -> kernel boot_id (``null`` = unreadable);
                    a fixed default id otherwise
``run_as_refused``  text run-as prints instead of a listing (system / release app)
``ui_dump_incomplete`` number of truncated dumps to return before a complete one
``ui_dump_not_idle`` number of dumps that print uiautomator's never-idle refusal
                    (``ERROR: could not get idle state.``, exit 0) first; counted
                    before ``ui_dump_incomplete``
``call_delay_s``   seconds every adb call takes before it does anything (a loaded host)
``ui_dump_delay_s`` seconds every ``uiautomator dump`` takes before it answers
                    (an emulator dump takes about 2 s; default 0)
``battery_level``   level ``dumpsys battery`` reports (``set level`` updates it)
``battery_overridden`` true while ``dumpsys battery set``/``unplug`` overrides are live
``battery_ac``      "true"/"false" for ``AC powered`` (``set ac`` updates it)
``battery_real_level`` the level ``dumpsys battery reset`` returns to (default 100)
``signal_profile``  last ``emu gsm signal-profile`` value; ``signal_rssi`` /
                    ``signal_ber`` the last ``emu gsm signal`` pair
``settings_system`` / ``settings_secure`` the other two settings namespaces
``night_mode``      what ``cmd uimode night`` reports (``yes``/``no``)
``clipboard``       the text ``cmd clipboard set text`` stored, after the device
                    shell has parsed the line
``clipboard_unsupported`` answer "No shell command implementation." (API 36)
``packages``        mapping of installed package -> uid for ``cmd package list
                    packages -U``; absent = every queried package is installed
                    with a stable uid (``packages: {}`` = nothing installed)
``pid_uids``        mapping of pid -> uid, so ``logcat --uid`` keeps only the
                    lines logged by that uid's processes
``am_start_output`` the exact text ``am start`` prints (overrides the default
                    ``-W`` report); ``am_launch_state`` / ``am_total_time`` /
                    ``am_wait_time`` shape the default report instead
``monkey_rotation`` false to stop ``monkey`` from resetting the rotation
                    settings the way the real tool does (freeze to 0, thaw)

Push delivery (``simulator push send`` on Android; the outputs are the ones a
live API 37 google_apis emulator printed):

``shell_uid``       what ``shell id -u`` prints (default ``"2000"``; ``"0"`` = adbd
                    runs as root)
``su_uid``          what ``shell su 0 id -u`` prints (default ``"0"``, a google_apis
                    image); ``null`` = no su (a Play Store image: ``su:
                    inaccessible or not found``, exit 127). ``su 0 <command>``
                    runs the push commands below as root
``packages``        (above) also answers ``pm path <pkg>``: ``package:<apk>`` and
                    exit 0, or nothing and exit 1
``receivers``       mapping of package -> components ``cmd package query-receivers
                    --brief -a com.google.android.c2dm.intent.RECEIVE <pkg>`` lists;
                    absent = the Firebase receiver; ``[]`` = ``No receivers found``
``broadcasts``      every targeted ``am broadcast`` (``-p`` or ``-n``), as the device
                    shell parsed it: ``{via_su, as_root, action, package, component,
                    include_stopped, extras, result}``
``broadcast_results`` mapping of package -> the result its broadcast answers;
                    without it: the FCM action from a non-root shell is dropped
                    (``result=0``), a package in ``stopped_packages`` is not
                    reached without ``--include-stopped-packages`` (``0``), a
                    ``-n`` custom receiver answers ``0``, everything else ``-1``
``broadcast_output`` the exact text ``am broadcast`` prints instead
``app_posts_notifications`` true: a delivered FCM notification message (``gcm.n.e``
                    is ``1``) adds a record for the package, the way the Firebase
                    SDK posts one for an app in the background
``notifications``   the records ``dumpsys notification --noredact`` prints:
                    ``{pkg, user, id, tag, title, text, number}``; ``cmd
                    notification post`` adds one for ``com.android.shell`` (not
                    when run through su: a root-posted notification is not shown)
``notification_delay_reads`` how many ``dumpsys notification`` reads a newly added
                    record stays hidden for (it appears about 1 s late on API 29)
``notification_format`` ``api29`` prints the API 29 record line and ``posting:``
                    (default: the API 37 format and ``posting for user 0:``)
``notification_encoding`` the encoding ``dumpsys notification`` writes its text in
                    (default UTF-8); ``latin-1`` prints bytes that are not UTF-8,
                    as a title another app set can

The on-device Android helper (``scripts/autonom_lib/android_helper.py``; the
helper itself is ``tests/fakes/fake_android_helper.py``, which reads and
writes the same state):

``helper_port``     the port ``forward tcp:0 localabstract:autonom-helper``
                    prints (the fake helper's port); 1 (nothing listens) when unset
``forwards``        rows ``"<serial> tcp:<port> <remote>"`` that ``forward``
                    adds, ``forward --list`` prints and ``forward --remove
                    tcp:<port>`` removes (exit 1 for a port not listed)
``device_files``    names in ``/data/local/tmp``: a ``push`` of an
                    ``autonom-helper-*`` file there adds its name (other pushes
                    are not tracked), ``shell ls /data/local/tmp`` lists them,
                    ``shell rm -f /data/local/tmp/<name>`` removes one
``helper_procs``    mapping of pid -> ``/proc/<pid>/cmdline`` (NUL separated):
                    ``shell pidof autonom-helper`` lists the pids whose first
                    word is ``autonom-helper``, ``shell cat /proc/<pid>/cmdline``
                    prints the line (exit 1 "No such file" for any other pid),
                    ``shell kill <pid>`` removes the pid
``helper_running``  ``{"pid", "build"}`` of the helper serving the socket;
                    set by the ``app_process`` start, cleared by a ``kill`` of
                    its pid (and by the fake helper's ``quit``)
``helper_starts``   every ``app_process`` start, in order: ``{"pid", "build",
                    "classpath", "idle_ms", "socket", "nice_name"}`` plus
                    ``exited`` (``no_dex`` when the class path was never pushed,
                    ``socket_in_use`` when a helper already serves the socket)
``helper_next_pid`` the pid the next start gets (default 4242, then counting up)
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
import tempfile
import time
import zlib
from pathlib import Path

# 1x1 transparent PNG; enough for signature and size assertions.
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d494844520000000100000001080600000"
    "01f15c4890000000a49444154789c6360000002000100ffff03000006"
    "00057dd8b7c40000000049454e44ae426082"
)


# How long a reader waits out a state file that does not parse yet. Another
# fake (the emulator, or this one in a parallel call) may be replacing it; a
# file that stays corrupt past the window is still an error.
READ_PATIENCE_SECONDS = 2.0


def load_state() -> dict:
    """The fake's state; {} when there is none.

    A reader used to see the file after a writer had truncated it and before
    it was refilled, and died on JSONDecodeError (the CI flake). Writers now
    replace the file atomically, and a reader retries a torn read for up to
    `READ_PATIENCE_SECONDS` before raising.
    """
    path = os.environ.get("AUTONOM_FAKE_STATE")
    if not path:
        return {}
    deadline = time.monotonic() + READ_PATIENCE_SECONDS
    while True:
        try:
            text = Path(path).read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.01)


def record(argv: list[str]) -> None:
    path = os.environ.get("AUTONOM_FAKE_LOG")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"tool": "adb", "argv": argv}) + "\n")


def write_state(state: dict) -> None:
    """Replace the state file atomically: a temp file in the same directory,
    then `os.replace`, so no reader ever sees a half-written file."""
    path = os.environ.get("AUTONOM_FAKE_STATE")
    if not path:
        return
    target = Path(path)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp",
                                             dir=str(target.parent))
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(state, indent=2) + "\n")
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


# `threadtime`: "MM-DD HH:MM:SS.mmm  PID  TID P TAG: message"
_THREADTIME = re.compile(r"^\S+\s+\S+\s+(\d+)\s+\d+\s+[VDIWEFA]\s+(.*?)\s*:\s")
# `time`: "MM-DD HH:MM:SS.mmm P/TAG( PID): message"
_TIME = re.compile(r"^\S+\s+\S+\s+[VDIWEFA]/(.*?)\(\s*(\d+)\):")


def _line_pid_tag(line: str) -> tuple[str | None, str | None]:
    match = _THREADTIME.match(line)
    if match:
        return match.group(1), match.group(2).strip()
    match = _TIME.match(line)
    if match:
        return match.group(2), match.group(1).strip()
    return None, None


def _option(args: list[str], name: str) -> str | None:
    """`--uid 10123` or `--uid=10123`; None when absent."""
    for index, arg in enumerate(args):
        if arg == name and index + 1 < len(args):
            return args[index + 1]
        if arg.startswith(name + "="):
            return arg.split("=", 1)[1]
    return None


def _logcat_lines(args: list[str], state: dict) -> list[str]:
    """Apply the filters a real logcat applies, so a test can prove which
    ones were asked for: ``--uid`` (via ``pid_uids``), ``--pid`` and
    ``-s TAG:LEVEL ...``. Without any of them every line is printed."""
    lines = list(state.get("logcat", []))
    uid = _option(args, "--uid")
    if uid is not None:
        owners = {str(pid): str(owner) for pid, owner in (state.get("pid_uids") or {}).items()}
        lines = [line for line in lines if owners.get(_line_pid_tag(line)[0] or "") == uid]
    pid = _option(args, "--pid")
    if pid is not None:
        lines = [line for line in lines if _line_pid_tag(line)[0] == pid]
    if "-s" in args:
        tags = {spec.split(":", 1)[0] for spec in args[args.index("-s") + 1:]
                if ":" in spec and not spec.startswith("-")}
        lines = [line for line in lines if _line_pid_tag(line)[1] in tags]
    return lines


def _package_uid(package: str) -> int:
    """A stable app uid for a package the state does not list."""
    return 10000 + zlib.crc32(package.encode("utf-8")) % 9000


def _list_packages(words: list[str], state: dict) -> str:
    """`cmd package list packages [-U] [filter]` — the filter is a substring
    match on a real device, so `com.example` also lists `com.example.app`."""
    show_uid = "-U" in words
    operands = [word for word in words[3:] if not word.startswith("-")]
    needle = operands[-1] if operands else ""
    if "packages" in state:
        table = {name: int(uid) for name, uid in (state.get("packages") or {}).items()}
    else:
        table = {needle: _package_uid(needle)} if needle else {}
    rows = []
    for name, uid in sorted(table.items()):
        if needle and needle not in name:
            continue
        rows.append(f"package:{name}" + (f" uid:{uid}" if show_uid else ""))
    return "".join(row + "\n" for row in rows)


def _am_start(words: list[str], state: dict) -> str:
    """What `am start` prints. `-W` adds the launch report a real device
    gives after the activity has drawn."""
    if "am_start_output" in state:
        return state["am_start_output"]
    component = words[words.index("-n") + 1] if "-n" in words[:-1] else ""
    text = f"Starting: Intent {{ cmp={component} }}\n"
    if "-W" not in words:
        return text
    launch_state = state.get("am_launch_state", "COLD")
    if launch_state.upper().startswith("UNKNOWN"):
        text += "Warning: Activity not started, its current task has been brought to the front\n"
    return text + (
        "Status: ok\n"
        f"LaunchState: {launch_state}\n"
        f"Activity: {component}\n"
        f"TotalTime: {state.get('am_total_time', 412)}\n"
        f"WaitTime: {state.get('am_wait_time', 430)}\n"
        "Complete\n"
    )


HELPER_PROCESS = "autonom-helper"
DEVICE_TMP = "/data/local/tmp"


def _helper_running_pid(state: dict) -> str | None:
    running = state.get("helper_running") or {}
    pid = str(running.get("pid")) if running.get("pid") is not None else None
    return pid if pid and pid in (state.get("helper_procs") or {}) else None


def _app_process_start(serial: str, words: list[str], state: dict) -> int:
    """`CLASSPATH=<dex> nohup app_process /system/bin --nice-name=N <class>
    --build B --idle-ms MS --socket S >log 2>&1 &` started detached."""
    def value(flag: str) -> str | None:
        return words[words.index(flag) + 1] if flag in words[:-1] else None

    classpath = next((word.split("=", 1)[1] for word in words
                      if word.startswith("CLASSPATH=")), "")
    nice = next((word.split("=", 1)[1] for word in words
                 if word.startswith("--nice-name=")), "")
    pid = int(state.get("helper_next_pid", 4242))
    state["helper_next_pid"] = pid + 1
    start = {"pid": pid, "build": value("--build"), "classpath": classpath,
             "idle_ms": value("--idle-ms"), "socket": value("--socket"),
             "nice_name": nice, "serial": serial}
    if Path(classpath).name not in (state.get("device_files") or []):
        start["exited"] = "no_dex"  # app_process: ClassNotFoundException
    elif _helper_running_pid(state) is not None:
        start["exited"] = "socket_in_use"  # the helper's own refusal
    else:
        state.setdefault("helper_procs", {})[str(pid)] = (
            f"{nice}\0dev.autonom.helper.Main\0")
        state["helper_running"] = {"pid": pid, "build": start["build"]}
    state.setdefault("helper_starts", []).append(start)
    write_state(state)
    return 0


def _helper_command(argv: list[str], args: list[str], state: dict) -> int | None:
    """The adb calls of the helper client; None for every other command."""
    serial = argv[1] if argv[:1] == ["-s"] and len(argv) >= 2 else ""
    if args[:1] == ["forward"]:
        rows = list(state.get("forwards") or [])
        if args[1:2] == ["--list"]:
            for row in rows:
                sys.stdout.write(row + "\n")
            return 0
        if args[1:2] == ["--remove"] and len(args) > 2:
            kept = [row for row in rows if row.split()[1:2] != [args[2]]]
            if len(kept) == len(rows):
                sys.stdout.write(f"adb: error: listener '{args[2]}' not found\n")
                return 1
            state["forwards"] = kept
            write_state(state)
            return 0
        if args[1:2] == ["--remove-all"]:
            state["forwards"] = []
            write_state(state)
            return 0
        if len(args) >= 3:
            local = args[1]
            if local == "tcp:0":
                port = int(state.get("helper_port") or 1)
                local = f"tcp:{port}"
                sys.stdout.write(f"{port}\n")
            rows = [row for row in rows if row.split()[1:2] != [local]]
            rows.append(f"{serial} {local} {args[2]}")
            state["forwards"] = rows
            write_state(state)
            return 0
        return 0
    if args[:1] == ["push"] and len(args) > 2:
        destination = args[2]
        # Only the helper's own files are tracked, so other pushes (a CA
        # copy, a locale dex) leave the state file as it was.
        if destination.startswith(f"{DEVICE_TMP}/{HELPER_PROCESS}-"):
            files = list(state.get("device_files") or [])
            name = destination[len(DEVICE_TMP) + 1:]
            if name not in files:
                files.append(name)
            state["device_files"] = files
            write_state(state)
        return 0
    if args[:1] != ["shell"] or len(args) < 2:
        return None
    try:
        words = shlex.split(" ".join(args[1:]))
    except ValueError:
        return None
    if "app_process" in words and any(word.startswith("--nice-name=") for word in words):
        return _app_process_start(serial, words, state)
    procs = state.get("helper_procs") or {}
    if words[:2] == ["pidof", HELPER_PROCESS]:
        pids = [pid for pid, line in procs.items()
                if str(line).split("\0", 1)[0] == HELPER_PROCESS]
        if not pids:
            return 1  # pidof finds nothing: exit 1, no output
        sys.stdout.write(" ".join(pids) + "\n")
        return 0
    if (len(words) == 2 and words[0] == "cat"
            and re.fullmatch(r"/proc/\d+/cmdline", words[1])):
        pid = words[1].split("/")[2]
        if pid not in procs:
            sys.stdout.write(f"cat: {words[1]}: No such file or directory\n")
            return 1
        sys.stdout.write(str(procs[pid]))
        return 0
    if len(words) == 2 and words[0] == "kill" and words[1].isdigit() and words[1] in procs:
        procs.pop(words[1])
        state["helper_procs"] = procs
        if str((state.get("helper_running") or {}).get("pid")) == words[1]:
            state.pop("helper_running", None)
        write_state(state)
        return 0
    if words == ["ls", DEVICE_TMP]:
        for name in state.get("device_files") or []:
            sys.stdout.write(name + "\n")
        return 0
    if (len(words) == 3 and words[:2] == ["rm", "-f"]
            and words[2].startswith(DEVICE_TMP + "/")):
        name = words[2][len(DEVICE_TMP) + 1:]
        files = [entry for entry in (state.get("device_files") or []) if entry != name]
        if files != (state.get("device_files") or []):
            state["device_files"] = files
            write_state(state)
        return 0
    return None


SU_MISSING = "/system/bin/sh: su: inaccessible or not found"
FCM_RECEIVE = "com.google.android.c2dm.intent.RECEIVE"
FCM_RECEIVER = "com.google.firebase.iid.FirebaseInstanceIdReceiver"
SHELL_PACKAGE = "com.android.shell"


def _add_notification(state: dict, record: dict) -> None:
    record = dict(record)
    delay = int(state.get("notification_delay_reads", 0) or 0)
    if delay:
        record["hidden_reads"] = delay
    state.setdefault("notifications", []).append(record)


def _notification_lines(record: dict, style: str) -> list[str]:
    pkg, ident = record.get("pkg"), record.get("id", 0)
    tag, user = record.get("tag") or "null", record.get("user", 0)
    if style == "api29":
        lines = [f"    NotificationRecord(0x096ae589: pkg={pkg} user=UserHandle{{{user}}} "
                 f"id={ident} tag={tag} importance=3 key={user}|{pkg}|{ident}|{tag}|2000"
                 "appImportanceLocked=false: Notification(channel=shellcmd pri=0 "
                 "contentView=null vibrate=null sound=null defaults=0x0 flags=0x0 "
                 "color=0x00000000 vis=PRIVATE)",
                 "      uid=2000 userId=0", "      opPkg=com.android.shell",
                 "      extras={"]
        indent = "        "
    else:
        lines = [f"    NotificationRecord(0x0fc49bd6: pkg={pkg} user=UserHandle{{{user}}} "
                 f"id={ident} tag={tag} importance=3 key={user}|{pkg}|{ident}|{tag}|10231: "
                 "Notification(channel=probe_default shortcut=null contentView=null "
                 "vibrate=null sound=null defaults=0x0 flags=0x10 color=0x00000000 vis=PRIVATE))",
                 "          uid=10231 userId=0", "          contentIntent=PendingIntent{...}",
                 f"          number={record.get('number', 0)}", "          extras={"]
        indent = "              "
    for key in ("title", "text"):
        if record.get(key) is not None:
            lines.append(f"{indent}android.{key}=String ({record[key]})")
    lines.append(indent[:-4] + "}")
    return lines


def _push_shell(words: list[str], state: dict) -> int | None:
    """The device commands of push delivery; None for every other command."""
    as_root = str(state.get("shell_uid", "2000")) == "0"
    via_su = False
    if words[:1] == ["su"]:
        if "su_uid" in state and state["su_uid"] is None:
            sys.stdout.write(SU_MISSING + "\n")
            return 127
        if words[1:2] != ["0"]:
            return None
        via_su = True
        as_root = str(state.get("su_uid", "0")) == "0"
        words = words[2:]
        if words == ["id", "-u"]:
            sys.stdout.write(str(state.get("su_uid", "0")) + "\n")
            return 0
    elif words == ["id", "-u"]:
        sys.stdout.write(str(state.get("shell_uid", "2000")) + "\n")
        return 0
    if words[:2] == ["pm", "path"] and len(words) == 3:
        table = state.get("packages")
        if table is None or words[2] in table:
            sys.stdout.write(f"package:/data/app/~~fake==/{words[2]}-1/base.apk\n")
            return 0
        return 1
    if words[:3] == ["cmd", "package", "query-receivers"]:
        action = words[words.index("-a") + 1] if "-a" in words[:-1] else ""
        package = words[-1]
        table = state.get("receivers") or {}
        if package in table:
            found = list(table[package]) if action == FCM_RECEIVE else []
        else:
            found = [f"{package}/{FCM_RECEIVER}"] if action == FCM_RECEIVE else []
        if not found:
            sys.stdout.write("No receivers found\n")
            return 0
        sys.stdout.write(f"{len(found)} receivers found:\n")
        for index, component in enumerate(found):
            sys.stdout.write(f"  Receiver #{index}:\n    priority=0 preferredOrder=0 "
                             "match=0x108000 specificIndex=-1 isDefault=false\n"
                             f"    {component}\n")
        return 0
    if words[:2] == ["am", "broadcast"] and ("-p" in words or "-n" in words):
        options = words[2:]
        sent = {"via_su": via_su, "as_root": as_root, "action": None, "package": None,
                "component": None, "include_stopped": False, "extras": {}}
        index = 0
        while index < len(options):
            word = options[index]
            if word == "--include-stopped-packages":
                sent["include_stopped"] = True
                index += 1
            elif word in ("-a", "-p", "-n") and index + 1 < len(options):
                sent[{"-a": "action", "-p": "package", "-n": "component"}[word]] = options[index + 1]
                index += 2
            elif word == "--es" and index + 2 < len(options):
                sent["extras"][options[index + 1]] = options[index + 2]
                index += 3
            else:
                index += 1
        package = sent["package"] or (sent["component"] or "").split("/", 1)[0]
        results = state.get("broadcast_results") or {}
        if package in results:
            result = int(results[package])
        elif sent["action"] == FCM_RECEIVE and not as_root:
            result = 0  # a shell broadcast of the FCM action is silently dropped
        elif package in (state.get("stopped_packages") or []) and not sent["include_stopped"]:
            result = 0
        elif sent["component"]:
            result = 0
        else:
            result = -1
        sent["result"] = result
        state.setdefault("broadcasts", []).append(sent)
        extras = sent["extras"]
        if result == -1 and extras.get("gcm.n.e") == "1" and state.get("app_posts_notifications"):
            count = len(state.get("notifications") or []) + 254377
            _add_notification(state, {
                "pkg": package, "id": 0, "tag": f"FCM-Notification:{count}",
                "title": extras.get("gcm.notification.title", state.get("app_label", "Probe")),
                "text": extras.get("gcm.notification.body"),
                "number": extras.get("gcm.notification.notification_count", 0)})
        write_state(state)
        if "broadcast_output" in state:
            sys.stdout.write(state["broadcast_output"])
            return 0
        sys.stdout.write(f"Broadcasting: Intent {{ act={sent['action']} flg=0x400000 "
                         f"pkg={package} (has extras) }}\nBroadcast completed: result={result}\n")
        return 0
    if words[:2] == ["dumpsys", "notification"]:
        style = state.get("notification_format", "api37")
        lines = ["Current Notification Manager state:", "  Notification List:"]
        changed = False
        for item in state.get("notifications") or []:
            hidden = int(item.get("hidden_reads", 0) or 0)
            if hidden > 0:
                item["hidden_reads"] = hidden - 1
                changed = True
                continue
            lines.extend(_notification_lines(item, style))
        if changed:
            write_state(state)
        encoding = state.get("notification_encoding")
        if encoding:
            sys.stdout.flush()
            sys.stdout.buffer.write(("\n".join(lines) + "\n").encode(encoding, "replace"))
            sys.stdout.buffer.flush()
            return 0
        sys.stdout.write("\n".join(lines) + "\n")
        return 0
    if words[:3] == ["cmd", "notification", "post"]:
        options = words[3:]
        title = None
        positional: list[str] = []
        index = 0
        while index < len(options):
            if options[index] in ("-S", "-t", "-c", "-i", "-I") and index + 1 < len(options):
                if options[index] == "-t":
                    title = options[index + 1]
                index += 2
            else:
                positional.append(options[index])
                index += 1
        if len(positional) < 2:
            sys.stdout.write("Error: no tag or text\n")
            return 1
        style = state.get("notification_format", "api37")
        sys.stdout.write("posting:\n" if style == "api29" else "posting for user 0:\n")
        if not via_su and not as_root:
            _add_notification(state, {"pkg": SHELL_PACKAGE, "id": 1138 if style == "api29" else 2020,
                                      "tag": positional[0], "title": title,
                                      "text": " ".join(positional[1:])})
            write_state(state)
        return 0
    if via_su:
        return 0
    return None


def main(argv: list[str]) -> int:
    record(argv)
    state = load_state()
    time.sleep(float(state.get("call_delay_s", 0) or 0))

    for prefix, outcome in (state.get("fail") or {}).items():
        if " ".join(argv).startswith(prefix):
            code, message = outcome
            sys.stdout.write(message + "\n")
            return int(code)

    # Strip the target selector so command matching is position-independent.
    args = list(argv)
    if len(args) >= 2 and args[0] == "-s":
        args = args[2:]

    if args[:1] == ["version"]:
        sys.stdout.write(state.get("adb_version", "Android Debug Bridge version 1.0.41") + "\n")
        return 0

    # The helper client's calls (forward, push, the app_process start, pidof,
    # /proc/<pid>/cmdline, kill, ls and rm in /data/local/tmp): before every
    # generic branch below, the /proc reader and pidof included.
    handled = _helper_command(argv, args, state)
    if handled is not None:
        return handled

    if args[:1] == ["devices"]:
        rows = state.get("devices", [["emulator-5554", "device", "product:sdk_gphone64_arm64"]])
        sys.stdout.write("List of devices attached\n")
        for row in rows:
            serial, device_state = row[0], row[1]
            extra = row[2] if len(row) > 2 else ""
            sys.stdout.write(f"{serial}\t{device_state} {extra}\n".rstrip() + "\n")
        return 0

    if args[:3] == ["exec-out", "uiautomator", "dump"]:
        dump = state.get("ui_dump")
        text = Path(dump).read_text(encoding="utf-8") if dump else ""
        # `ui_dump_delay_s`: a real dump is slow (about 2 s on an emulator)
        delay = float(state.get("ui_dump_delay_s", 0) or 0)
        if delay > 0:
            time.sleep(delay)
        # `ui_dump_not_idle`: N dumps meet a screen that never goes idle (an
        # animation, a video): uiautomator prints this and exits 0, no XML
        # (seen on an emulator's Settings > About emulated device).
        not_idle = int(state.get("ui_dump_not_idle", 0) or 0)
        if not_idle > 0:
            state["ui_dump_not_idle"] = not_idle - 1
            write_state(state)
            sys.stdout.write("ERROR: could not get idle state.\n")
            return 0
        # `ui_dump_incomplete`: N dumps come back truncated (a screen
        # mid-transition) before a complete one — what a real emulator did.
        pending = int(state.get("ui_dump_incomplete", 0) or 0)
        if pending > 0:
            state["ui_dump_incomplete"] = pending - 1
            write_state(state)
            sys.stdout.write(text[: len(text) // 2])
            return 0
        sys.stdout.write(text)
        return 0

    if args[:2] == ["exec-out", "run-as"]:
        # A non-debuggable package: run-as complains on the same stream the
        # listing would use, which is exactly how the complaint became a "file".
        refused = state.get("run_as_refused")
        if refused:
            sys.stdout.write(refused + "\n")
            return 1
        sys.stdout.write("files\nshared_prefs\n")
        return 0

    if args[:2] == ["exec-out", "screencap"]:
        sys.stdout.buffer.write(PNG)
        return 0

    if args[:1] == ["logcat"]:
        for line in _logcat_lines(args, state):
            sys.stdout.write(line + "\n")
        return 0

    if args[:3] == ["shell", "dumpsys", "battery"]:
        # The battery service remembers every `set`, prints the "UPDATES
        # STOPPED" banner while an override is live, and `reset` returns it to
        # the real readings — so a pin, and what a clear restores, can be read
        # back the way a real emulator reports them.
        if args[3:4] == ["set"] and len(args) > 5:
            state["battery_overridden"] = True
            if args[4] == "level":
                state["battery_level"] = args[5]
            elif args[4] in ("ac", "usb"):
                state[f"battery_{args[4]}"] = "true" if args[5] == "1" else "false"
            write_state(state)
            return 0
        if args[3:4] == ["unplug"]:
            state.update(battery_overridden=True, battery_ac="false", battery_usb="false")
            write_state(state)
            return 0
        if args[3:4] == ["reset"]:
            state.update(battery_overridden=False,
                         battery_level=state.get("battery_real_level", "100"),
                         battery_ac="false", battery_usb="false")
            write_state(state)
            return 0
        banner = ("Current Battery Service state:\n  (UPDATES STOPPED -- use 'reset' "
                  "to restart)\n" if state.get("battery_overridden")
                  else "Current Battery Service state:\n")
        sys.stdout.write(
            f"{banner}  AC powered: {state.get('battery_ac', 'false')}\n"
            f"  USB powered: {state.get('battery_usb', 'false')}\n"
            f"  status: 4\n  level: {state.get('battery_level', '100')}\n  scale: 100\n")
        return 0

    if args[:3] == ["emu", "gsm", "signal-profile"]:
        # The console accepts 0..4 and says OK; anything else is a KO.
        if len(args) < 4 or args[3] not in ("0", "1", "2", "3", "4"):
            sys.stdout.write("KO: bad signal profile\n")
            return 1
        state["signal_profile"] = args[3]
        write_state(state)
        sys.stdout.write("OK\n")
        return 0

    if args[:3] == ["emu", "gsm", "signal"]:
        # `gsm signal <rssi> [<ber>]`: rssi 0..31 or 99, ber 0..7 or 99.
        rssi = args[3] if len(args) > 3 else ""
        ber = args[4] if len(args) > 4 else "99"
        valid_rssi = rssi.isdigit() and (int(rssi) <= 31 or int(rssi) == 99)
        valid_ber = ber.isdigit() and (int(ber) <= 7 or int(ber) == 99)
        if not (valid_rssi and valid_ber):
            sys.stdout.write("KO: bad rssi or ber\n")
            return 1
        state.update(signal_rssi=rssi, signal_ber=ber)
        write_state(state)
        sys.stdout.write("OK\n")
        return 0

    if args[:1] == ["shell"] and len(args) > 1:
        # The device shell parses the joined line exactly as `sh` would, so a
        # badly quoted argument shows up here as the wrong words.
        try:
            words = shlex.split(" ".join(args[1:]))
        except ValueError:  # unbalanced quotes: sh would refuse the line too
            words = []
        handled = _push_shell(words, state)
        if handled is not None:
            return handled
        if words[:3] == ["cmd", "clipboard", "set"]:
            if state.get("clipboard_unsupported"):
                sys.stdout.write("No shell command implementation.\n")
                return 0
            state["clipboard"] = " ".join(words[4:]) if words[3:4] == ["text"] else ""
            state["clipboard_words"] = len(words) - 4
            write_state(state)
            return 0
        if words[:3] == ["cmd", "uimode", "night"]:
            if len(words) > 3:
                state["night_mode"] = words[3]
                write_state(state)
            sys.stdout.write(f"Night mode: {state.get('night_mode', 'no')}\n")
            return 0
        if words[:3] in (["cmd", "package", "list"], ["pm", "list", "packages"]):
            if words[:1] == ["pm"]:
                words = ["cmd", "package", "list", *words[2:]]
            sys.stdout.write(_list_packages(words, state))
            return 0
        if words[:2] == ["am", "start"]:
            if state.get("ui_dump_after_launch"):
                state["ui_dump"] = state["ui_dump_after_launch"]
                write_state(state)
            sys.stdout.write(_am_start(words, state))
            return 0
        if words[:1] == ["monkey"]:
            # The real tool freezes rotation to 0 and thaws it again when it
            # finishes, which silently undoes a pinned orientation.
            if state.get("monkey_rotation", True):
                table = state.setdefault("settings_system", {})
                table["user_rotation"] = "0"
                table["accelerometer_rotation"] = "1"
                write_state(state)
            sys.stdout.write("Events injected: 1\n## Network stats: elapsed time=12ms\n")
            return 0

    if args[:3] == ["shell", "dumpsys", "location"]:
        default = (
            "    fused provider:\n"
            "      last location=Location[fused 55.751244,37.618423 hAcc=5.0 et=+1h]\n"
            "    gps provider:\n"
            "      last location=Location[gps 55.751244,37.618423 hAcc=8.0 et=+1h]\n"
            "    network provider:\n"
            "      last location=null\n"
        )
        sys.stdout.write(state.get("dumpsys_location", default))
        return 0

    if args[:2] == ["shell", "date"]:
        # `logs tail` derives its window from the DEVICE clock, so the fake has
        # to have one. `clock_skew` lets a test reproduce the drift that made a
        # real emulator's --since window come back empty.
        spec = (args[2] if len(args) > 2 else "+%s").lstrip("+").replace("_", " ")
        moment = time.time() - float(state.get("clock_skew", 0))
        sys.stdout.write(time.strftime(spec, time.localtime(moment)).replace(" ", "_")
                         if "_" in (args[2] if len(args) > 2 else "")
                         else time.strftime(spec, time.localtime(moment)))
        sys.stdout.write("\n")
        return 0

    if args[:1] == ["root"]:
        # `root_refused` reproduces a Play-store image, where adb root is blocked.
        if state.get("root_refused"):
            sys.stdout.write("adbd cannot run as root in production builds\n")
        else:
            sys.stdout.write("restarting adbd as root\n")
        return 0

    if args[:1] == ["wait-for-device"]:
        return 0

    if args[:3] == ["emu", "geo", "fix"]:
        # `geo fix <lon> <lat>` — success is silent on a real emulator. A
        # `geo_fix_fails` flag lets a test drive the unreachable-console path.
        if state.get("geo_fix_fails"):
            sys.stdout.write("KO: unable to reach the emulator console\n")
            return 1
        sys.stdout.write("OK\n")
        return 0

    if args[:3] == ["emu", "avd", "name"]:
        # The console answers with the AVD name then "OK"; a serial with no
        # mapping answers "OK" alone, which is what a hardware serial does.
        serial = argv[1] if argv[:1] == ["-s"] and len(argv) >= 2 else ""
        name = (state.get("avd_names") or {}).get(serial)
        if name:
            sys.stdout.write(name + "\n")
        sys.stdout.write("OK\n")
        return 0

    if args[:2] == ["emu", "kill"]:
        # The serial travels in the stripped-off selector; consume it from the
        # raw argv so the killed emulator disappears from later `devices` calls.
        killed = argv[1] if argv[:1] == ["-s"] and len(argv) >= 2 else None
        rows = state.get("devices", [["emulator-5554", "device", "product:sdk_gphone64_arm64"]])
        state["devices"] = [row for row in rows if killed is None or row[0] != killed]
        write_state(state)
        sys.stdout.write("OK: killing emulator, bye bye\n")
        return 0

    if args[:4] == ["shell", "cmd", "package", "resolve-activity"]:
        # `--brief` prints a priority line and then the component; a package
        # with no launcher activity prints "No activity found".
        package = args[-1]
        if package in (state.get("no_launcher") or []):
            sys.stdout.write("No activity found\n")
            return 0
        sys.stdout.write(f"priority=0 preferredOrder=0 match=0x108000\n{package}/.MainActivity\n")
        return 0

    if args[:2] == ["shell", "getprop"]:
        prop = args[2] if len(args) > 2 else ""
        default = "1" if prop in ("sys.boot_completed", "ro.kernel.qemu") else ""
        if prop == "ro.kernel.qemu":
            default = state.get("is_emulator", default)
        sys.stdout.write(str((state.get("getprop") or {}).get(prop, default)) + "\n")
        return 0

    if args[:1] == ["push"]:
        return 0

    if args[:1] == ["pull"] and len(args) > 2:
        Path(args[2]).write_bytes(state.get("pull_bytes", "FAKEDATA").encode())
        return 0

    if args[:2] == ["shell", "which"]:
        binary = args[2] if len(args) > 2 else ""
        table = state.get("which", {})
        if binary in table:
            sys.stdout.write(table[binary] + "\n")
            return 0
        return 1

    if args[:3] == ["shell", "wm", "size"]:
        sys.stdout.write(state.get("wm_size", "Physical size: 1080x1920") + "\n")
        return 0

    if args[:3] == ["shell", "dumpsys", "meminfo"]:
        default = Path(__file__).resolve().parents[1].joinpath(
            "fixtures/meminfo-1.txt").read_text(encoding="utf-8")
        sys.stdout.write(state.get("dumpsys_meminfo", default))
        return 0

    if args[:3] == ["shell", "dumpsys", "cpuinfo"]:
        default = (
            "Load: 1.2 / 1.0 / 0.9\n"
            "CPU usage from 10s to 0s ago:\n"
            "  12.5% 4321/com.example.app: 8% user + 4.5% kernel\n"
            "  3% 100/system_server: 2% user + 1% kernel\n"
        )
        sys.stdout.write(state.get("dumpsys_cpuinfo", default))
        return 0

    if args[:3] == ["shell", "dumpsys", "gfxinfo"]:
        sys.stdout.write(state.get("dumpsys_gfxinfo", ""))
        return 0

    if args[:3] == ["shell", "cat", "/proc/sys/kernel/random/boot_id"]:
        # A fresh random id per boot; tests model "another emulator on the
        # same serial" by changing it (and ``avd_names``) under the serial.
        serial = argv[1] if argv[:1] == ["-s"] and len(argv) >= 2 else ""
        boot_ids = state.get("boot_ids") or {}
        if serial in boot_ids and boot_ids[serial] is None:
            sys.stdout.write("cat: /proc/sys/kernel/random/boot_id: Permission denied\n")
            return 1
        sys.stdout.write(boot_ids.get(serial, "5f3c2a10-0000-4000-8000-000000000001") + "\n")
        return 0

    if args[:2] == ["shell", "cat"] and len(args) > 2 and args[2].startswith("/proc/"):
        default = "Threads:\t42\nVmRSS:\t8500 kB\nVmSize:\t120000 kB\n"
        sys.stdout.write(state.get("proc_status", default))
        return 0

    if args[:2] == ["shell", "pidof"]:
        package = args[-1]
        sys.stdout.write((state.get("pidof", {}).get(package, "")) + "\n")
        return 0

    if args[:3] == ["shell", "pm", "query-services"]:
        if state.get("accessibility_menu_available", True):
            sys.stdout.write("packageName=com.android.systemui.accessibility.accessibilitymenu\n"
                             "name=com.android.systemui.accessibility.accessibilitymenu."
                             "AccessibilityMenuService\n")
        return 0

    if args[:4] == ["shell", "dumpsys", "activity", "activities"]:
        app = state.get("foreground_app", "com.example.app")
        sys.stdout.write(f"topResumedActivity=ActivityRecord{{abcd u0 {app}/.MainActivity}}\n")
        return 0

    if args[:2] == ["shell", "settings"] and len(args) > 4 and args[3] in (
            "global", "system", "secure"):
        # `settings` keeps its original global table under `settings`.
        table = "settings" if args[3] == "global" else f"settings_{args[3]}"
        if args[2] == "get":
            value = state.get(table, {}).get(args[4], "null")
            sys.stdout.write(f"{value}\n")
            return 0
        if args[2] == "put" and len(args) > 5:
            value = args[5]
            # a value quoted for the device shell, as `adb shell` would unquote it
            if len(value) >= 2 and value[0] == value[-1] == "'":
                value = shlex.split(value)[0]
            state.setdefault(table, {})[args[4]] = value
            write_state(state)
            return 0
        if args[2] == "delete":
            state.setdefault(table, {}).pop(args[4], None)
            write_state(state)
            sys.stdout.write("Deleted 1 rows\n")
            return 0

    # install / shell input / shell am / shell pm all succeed silently.
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
