"""`logs tail` and `crash show` say when they cut their output."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from autonom_lib import ios_simctl, logs  # noqa: E402
from autonom_lib.platform import Target  # noqa: E402

IOS_TARGET = Target("ios", "UDID-X", "/fake/xcrun", {"udid": "UDID-X"})


def load_cli():
    spec = importlib.util.spec_from_file_location("autonom_cli_truncation", ROOT / "scripts/autonom.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def run_command(func, **fields) -> tuple[int, dict]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = func(types.SimpleNamespace(**fields))
    return code, json.loads(out.getvalue())


class AndroidTailTests(unittest.TestCase):
    def tail(self, count: int, **kwargs) -> dict:
        lines = [f"line {i}" for i in range(count)]
        with mock.patch.object(logs, "_dump", return_value=lines):
            return logs.tail_logcat_detailed("adb", "emulator-5554", since_seconds=None, **kwargs)

    def test_a_cut_reports_what_matched_and_that_it_cut(self) -> None:
        detail = self.tail(5, max_lines=3)
        self.assertEqual([entry["line"] for entry in detail["entries"]],
                         ["line 2", "line 3", "line 4"])
        self.assertEqual((detail["total_matched"], detail["truncated"]), (5, True))

    def test_exactly_max_lines_is_not_a_cut(self) -> None:
        detail = self.tail(3, max_lines=3)
        self.assertEqual((detail["total_matched"], detail["truncated"]), (3, False))

    def test_the_total_counts_after_the_grep(self) -> None:
        detail = self.tail(10, max_lines=2, grep=r"line [0-4]$")
        self.assertEqual((len(detail["entries"]), detail["total_matched"], detail["truncated"]),
                         (2, 5, True))

    def test_no_limit_never_truncates(self) -> None:
        detail = self.tail(5, max_lines=0)
        self.assertEqual((len(detail["entries"]), detail["total_matched"], detail["truncated"]),
                         (5, 5, False))


class ReadTailCountedTests(unittest.TestCase):
    def test_it_counts_the_lines_the_window_dropped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "stream.ndjson"
            path.write_text("".join(f"{i}\n" for i in range(10)), encoding="utf-8")
            lines, seen = logs._read_tail_counted(path, 4, lambda line: int(line) % 2 == 0)
            self.assertEqual((lines, seen), (["2", "4", "6", "8"], 5))
            self.assertEqual(logs._read_tail(path, 4), ["6", "7", "8", "9"])
            self.assertEqual(logs._read_tail_counted(path.with_name("none"), 4), ([], 0))

    def test_no_limit_keeps_every_line(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "stream.ndjson"
            path.write_text("".join(f"{i}\n" for i in range(10)), encoding="utf-8")
            for limit in (0, -1):
                with self.subTest(max_lines=limit):
                    self.assertEqual(logs._read_tail_counted(path, limit),
                                     ([str(i) for i in range(10)], 10))


class IosTailTests(unittest.TestCase):
    def tail(self, count: int, **kwargs) -> dict:
        stdout = "\n".join(f"line {i}" for i in range(count))
        completed = types.SimpleNamespace(returncode=0, stdout=stdout, stderr="")
        with mock.patch.object(ios_simctl, "run_simctl", return_value=completed), \
                mock.patch.object(logs, "app_identity", return_value=(None, None, set())), \
                mock.patch.object(ios_simctl, "is_log_noise", return_value=False):
            return logs.tail_ios_detailed(IOS_TARGET, **kwargs)

    def test_log_show_reports_a_cut(self) -> None:
        detail = self.tail(7, max_lines=5)
        self.assertEqual((len(detail["entries"]), detail["total_matched"], detail["truncated"]),
                         (5, 7, True))

    def test_log_show_within_the_limit_is_not_a_cut(self) -> None:
        detail = self.tail(5, max_lines=5)
        self.assertEqual((detail["total_matched"], detail["truncated"]), (5, False))


class IosStreamFileTailTests(unittest.TestCase):
    def tail(self, count: int, **kwargs) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            stream = Path(tmp) / "stream.ndjson"
            stream.write_text("".join(f"line {i}\n" for i in range(count)), encoding="utf-8")
            with mock.patch.object(logs, "_stream_record", return_value=None), \
                    mock.patch.object(logs, "app_identity", return_value=(None, None, set())), \
                    mock.patch.object(ios_simctl, "is_log_noise", return_value=False), \
                    mock.patch.object(ios_simctl, "run_simctl",
                                      side_effect=AssertionError("log show must not run")):
                return logs.tail_ios_detailed(IOS_TARGET, stream_path=stream, **kwargs)

    def test_no_limit_reads_the_whole_file_and_is_not_a_cut(self) -> None:
        detail = self.tail(7, max_lines=0)
        self.assertEqual([entry["line"] for entry in detail["entries"]],
                         [f"line {i}" for i in range(7)])
        self.assertEqual((detail["total_matched"], detail["truncated"]), (7, False))

    def test_a_limit_still_cuts_and_says_so(self) -> None:
        detail = self.tail(7, max_lines=1)
        self.assertEqual([entry["line"] for entry in detail["entries"]], ["line 6"])
        self.assertEqual((detail["total_matched"], detail["truncated"]), (4, True))

    def tail_records(self, ages: list, **kwargs) -> dict:
        """A stream file of ndjson records written `ages` seconds ago (None:
        a line with no time), read through the real tail."""
        now = datetime.now().astimezone()
        rows = []
        for index, age in enumerate(ages):
            if age is None:
                rows.append(f"continued {index}")
                continue
            stamp = (now - timedelta(seconds=age)).strftime("%Y-%m-%d %H:%M:%S.%f%z")
            rows.append(json.dumps({"timestamp": stamp, "eventMessage": f"m{index}"}))
        with tempfile.TemporaryDirectory() as tmp:
            stream = Path(tmp) / "stream.ndjson"
            stream.write_text("\n".join(rows) + "\n", encoding="utf-8")
            with mock.patch.object(logs, "_stream_record", return_value=None), \
                    mock.patch.object(logs, "app_identity", return_value=(None, None, set())), \
                    mock.patch.object(ios_simctl, "is_log_noise", return_value=False), \
                    mock.patch.object(ios_simctl, "run_simctl",
                                      side_effect=AssertionError("log show must not run")):
                return logs.tail_ios_detailed(IOS_TARGET, stream_path=stream, **kwargs)

    def messages(self, detail: dict) -> list:
        return [entry["line"].rsplit(" ", 1)[-1] for entry in detail["entries"]]

    def test_no_limit_is_bounded_by_since(self) -> None:
        # an hour-old session log: only the last minute comes back
        detail = self.tail_records([3600, 1800, 600, 40, 20, 5], max_lines=0, since_seconds=60)
        self.assertEqual(self.messages(detail), ["m3", "m4", "m5"])
        self.assertEqual((detail["total_matched"], detail["truncated"]), (3, False))

    def test_no_limit_uses_the_default_window_without_since(self) -> None:
        for since in (None, 0):
            with self.subTest(since=since):
                detail = self.tail_records([600, 45, 10], max_lines=0, since_seconds=since)
                self.assertEqual(self.messages(detail), ["m2"])

    def test_no_limit_with_nothing_recent_is_empty_and_not_a_cut(self) -> None:
        detail = self.tail_records([900, 600], max_lines=0, since_seconds=30)
        self.assertEqual((detail["entries"], detail["total_matched"], detail["truncated"]),
                         ([], 0, False))

    def test_a_line_without_a_time_goes_with_the_line_before_it(self) -> None:
        detail = self.tail_records([600, None, 10, None], max_lines=0, since_seconds=60)
        self.assertEqual(self.messages(detail), ["m2", "3"])

    def test_since_does_not_narrow_a_read_with_a_limit(self) -> None:
        # as before: a positive limit takes the last lines whatever their age
        detail = self.tail_records([3600, 1800, 600], max_lines=2, since_seconds=30)
        self.assertEqual(self.messages(detail), ["m1", "m2"])
        self.assertEqual((detail["total_matched"], detail["truncated"]), (3, True))

    def test_an_unreadable_time_is_not_an_error(self) -> None:
        self.assertIsNone(logs._stream_line_epoch('{"timestamp": "yesterday"}'))
        self.assertIsNone(logs._stream_line_epoch("plain line"))
        self.assertIsNotNone(
            logs._stream_line_epoch('{"timestamp":"2026-09-26 20:01:19.492171+0200"}'))


class CommandPayloadTests(unittest.TestCase):
    def tail_payload(self, detail: dict) -> dict:
        cli = load_cli()
        args = dict(package=None, since=30, max_lines=2, grep=None, session_id=None)
        with mock.patch.object(cli, "_target", return_value=IOS_TARGET), \
                mock.patch.object(cli.session_mod, "load_current", return_value=None), \
                mock.patch.object(cli.logs_mod, "tail_detailed", return_value=detail):
            code, payload = run_command(cli.cmd_logs_tail, **args)
        self.assertEqual(code, 0)
        return payload

    def test_logs_tail_carries_the_cut_markers(self) -> None:
        payload = self.tail_payload({"entries": [{"line": "a"}, {"line": "b"}], "warnings": [],
                                     "total_matched": 9, "truncated": True})
        self.assertEqual((payload["count"], payload["total_matched"], payload["truncated"]),
                         (2, 9, True))
        self.assertEqual([entry["line"] for entry in payload["lines"]], ["a", "b"])

    def test_a_detail_without_the_markers_reads_as_uncut(self) -> None:
        payload = self.tail_payload({"entries": [{"line": "a"}], "warnings": []})
        self.assertEqual((payload["count"], payload["total_matched"], payload["truncated"]),
                         (1, 1, False))

    def crash_payload(self, text: str, current=None) -> dict:
        cli = load_cli()
        with mock.patch.object(cli, "_target", return_value=IOS_TARGET), \
                mock.patch.object(cli.device_state, "crash_show", return_value=text), \
                mock.patch.object(cli.session_mod, "load_current", return_value=current):
            code, payload = run_command(cli.cmd_crash_show, name="Runner.ips", session_id=None)
        self.assertEqual(code, 0)
        return payload

    def test_a_long_report_is_cut_at_100_lines_and_says_so(self) -> None:
        payload = self.crash_payload("\n".join(f"frame {i}" for i in range(150)) + "\n")
        self.assertEqual(payload["preview"].splitlines(),
                         [f"frame {i}" for i in range(100)])
        self.assertEqual((payload["preview_truncated"], payload["lines_total"]), (True, 150))

    def test_a_short_report_is_whole(self) -> None:
        for count in (3, 100):
            with self.subTest(lines=count):
                payload = self.crash_payload("\n".join(f"frame {i}" for i in range(count)))
                self.assertEqual((payload["preview_truncated"], payload["lines_total"]),
                                 (False, count))
                self.assertEqual(len(payload["preview"].splitlines()), count)

    def test_an_empty_report_is_not_a_cut(self) -> None:
        payload = self.crash_payload("")
        self.assertEqual((payload["preview"], payload["preview_truncated"],
                          payload["lines_total"]), ("", False, 0))


if __name__ == "__main__":
    unittest.main()
