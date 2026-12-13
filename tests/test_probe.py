"""
Automated tests for probe.py and probe_report.py (the timing experiment tools).
Test IDs PB-01 to PB-09 match TESTING.md. No internet or API key needed.

Run from the project folder (Windows):   py -m unittest -v
"""
import csv
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import probe  # noqa: E402
import probe_report  # noqa: E402


def utc(h, m, s=0, day=7):
    return datetime(2026, 12, day, h, m, s, tzinfo=timezone.utc)


class TestSlotAndDelay(unittest.TestCase):
    def test_pb01_delay_and_ist_slot_for_a_scheduled_run(self):
        slot, delay = probe.slot_info("47 4 * * *", utc(4, 52))
        self.assertEqual(slot, "10:17")   # 04:47 UTC = 10:17 IST
        self.assertEqual(delay, 5.0)

    def test_pb02_delay_across_midnight_and_early_start(self):
        # slot 20:47 UTC, job actually started 00:10 UTC the next day = 3 h 23 min late
        slot, delay = probe.slot_info("47 20 * * *", utc(0, 10, day=8))
        self.assertEqual((slot, delay), ("02:17", 203.0))
        # started 57 minutes before its slot: negative delay, not a huge positive one
        _, early = probe.slot_info("47 0 * * *", utc(23, 50))
        self.assertEqual(early, -57.0)

    def test_pb03_manual_run_has_no_slot(self):
        self.assertEqual(probe.slot_info("", utc(10, 0)), ("manual", ""))

    def test_pb04_error_messages_become_short_codes(self):
        cases = {
            "Gemini request failed: HTTP 503: busy": "503",
            "Gemini request failed: HTTP 429: quota": "429",
            "Gemini request failed: HTTP 500: oops": "500",
            "network error (TimeoutError('The read operation timed out'))": "timeout",
            "network error (ConnectionResetError('reset'))": "network",
            "Gemini request failed: HTTP 404: model not found": "client_error",
            "something unexpected": "error",
        }
        for message, code in cases.items():
            self.assertEqual(probe.classify(message), code, message)


class TestProbeRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = Path(self.tmp.name) / "probe-log.csv"
        for p in (mock.patch.object(probe, "LOG", self.log),
                  mock.patch.object(probe.time, "sleep", lambda s: None)):
            p.start()
            self.addCleanup(p.stop)

    def test_pb05_probe_model_reports_ok_and_failures_without_crashing(self):
        with mock.patch.object(probe.digest, "gemini_json", return_value={"items": [{"id": 0}]}):
            self.assertEqual(probe.probe_model("m", "p", "k")[0], "ok")
        with mock.patch.object(probe.digest, "gemini_json", return_value={}):
            self.assertEqual(probe.probe_model("m", "p", "k")[0], "bad_response")
        with mock.patch.object(probe.digest, "gemini_json",
                               side_effect=RuntimeError("Gemini request failed: HTTP 503: busy")):
            self.assertEqual(probe.probe_model("m", "p", "k")[0], "503")
        with mock.patch.object(probe.digest, "gemini_json", side_effect=RuntimeError(
                "Gemini request failed: network error (TimeoutError('The read operation timed out'))")):
            self.assertEqual(probe.probe_model("m", "p", "k")[0], "timeout")

    def test_pb06_csv_header_written_once_and_rows_appended(self):
        row = {f: "x" for f in probe.FIELDS}
        probe.append_rows([row])
        probe.append_rows([row, row])
        lines = self.log.read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(lines), 4)  # 1 header + 3 rows
        self.assertEqual(lines[0].split(",")[0], "utc_time")

    def _run_main(self, config_text, calls):
        workdir = Path(self.tmp.name)
        (workdir / "config.yaml").write_text(config_text, encoding="utf-8")
        old = os.getcwd()
        os.chdir(workdir)
        self.addCleanup(os.chdir, old)

        def fake(prompt, model, key, retries=5):
            calls.append((model, retries))
            return {"items": [{"id": 0}]}
        env = {"GEMINI_API_KEY": "k", "SCHEDULE_CRON": "17 0 * * *", "EVENT_NAME": "schedule"}
        with mock.patch.dict(os.environ, env), mock.patch.object(probe.digest, "gemini_json", fake):
            probe.main()

    def test_pb07_only_main_model_probed_unless_switched_on_and_never_retries(self):
        base = ('model: "main-m"\nfallback_models: ["backup-1", "backup-2"]\n'
                'reader_profile: "A QA tester"\n')
        calls = []
        self._run_main(base, calls)
        self.assertEqual(calls, [("main-m", 1)])  # one request, no retries
        calls.clear()
        self._run_main(base + "probe_all_models: true\n", calls)
        self.assertEqual([m for m, _ in calls], ["main-m", "backup-1", "backup-2"])
        rows = list(csv.DictReader(self.log.open(encoding="utf-8")))
        self.assertEqual(rows[0]["event"], "schedule")
        self.assertEqual(rows[0]["ist_slot"], "05:47")

    def test_pb08_probe_stops_with_clear_message_without_api_key(self):
        env = {k: v for k, v in os.environ.items() if k != "GEMINI_API_KEY"}
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(SystemExit) as ctx:
                probe.main()
        self.assertIn("GEMINI_API_KEY", str(ctx.exception))


class TestReport(unittest.TestCase):
    @staticmethod
    def row(started, slot, event, delay, result, latency="5.0", model="m1"):
        return {"utc_time": started, "ist_slot": slot, "event": event, "github_delay_min": delay,
                "model": model, "result": result, "latency_s": latency, "detail": ""}

    def test_pb09_report_counts_success_delay_and_ignores_manual_runs(self):
        rows = [
            self.row("2026-12-08T00:22:00Z", "05:47", "schedule", "5.0", "ok", "8.0"),
            self.row("2026-12-09T00:32:00Z", "05:47", "schedule", "15.0", "503"),
            self.row("2026-12-08T04:19:00Z", "09:47", "schedule", "2.0", "ok", "6.0"),
            self.row("2026-12-09T05:00:00Z", "manual", "workflow_dispatch", "", "ok"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "log.csv"
            with path.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=probe.FIELDS)
                writer.writeheader()
                writer.writerows(rows)
            scheduled = probe_report.load(path)
        self.assertEqual(len(scheduled), 3)  # the manual run is excluded
        text = probe_report.report(scheduled)
        self.assertIn("05:47     2     10.0", text)  # average of 5.0 and 15.0 minutes
        self.assertIn("50%", text)                   # 1 of 2 succeeded in the 05:47 slot
        self.assertIn("503 x1", text)
        self.assertIn("BY WEEKDAY", text)
        self.assertNotIn("manual", text)
        self.assertIn("No scheduled runs", probe_report.report([]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
