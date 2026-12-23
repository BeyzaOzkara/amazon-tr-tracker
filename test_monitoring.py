import json
import os
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import Mock, patch

import monitoring as h
import tracker as t


class MonitoringTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(chdir(folder))
        self.enterContext(patch.dict(t.ITEMS, {"A": ("Book", "stock", None)}, clear=True))
        self.enterContext(patch.dict(os.environ, GITHUB_STEP_SUMMARY="summary.md"))
        self.send = self.enterContext(patch.object(t, "notify"))
        self.now = self.enterContext(patch.object(t.time, "time", return_value=0))

    def test_persisted_cooldowns_and_recovery(self):
        read = Mock(side_effect=ValueError("CAPTCHA"))
        for index, delay in enumerate([30, 60, 120, 240, 360, 360], 1):
            with self.assertRaises(SystemExit):
                t.monitor(False, read)
            row = json.loads(t.HEALTH.read_text())["A"]
            self.assertEqual(h.epoch(row["next_check"]), self.now.return_value + delay * 60)
            self.now.return_value += delay * 60 - 1
            t.monitor(False, read)
            self.assertEqual(read.call_count, index)
            self.now.return_value += 1
        self.assertEqual(self.send.call_count, 1)
        t.monitor(False, lambda _: "out")
        self.assertIn("resumed", self.send.call_args.args[0])
        row = json.loads(t.HEALTH.read_text())["A"]
        self.assertEqual(row["consecutive_failures"], 0)
        self.assertEqual(row["total_checks"], 7)
        self.assertIn("1/7 (14.3%)", Path("summary.md").read_text(encoding="utf8"))
        self.assertEqual(self.send.call_count, 2)

    def test_retry_after_formats(self):
        for header in ["7200", "Thu, 01 Jan 1970 02:00:00 GMT"]:
            row = {}
            h.record(row, 0, h.ListingError("HTTP 429", header))
            self.assertEqual(h.epoch(row["next_check"]), 7200)

    def test_legacy_and_dry(self):
        t.HEALTH.write_text('{"A":{"since":0,"sent":true}}')
        old = t.HEALTH.read_text()
        reader = Mock(return_value="out")
        t.monitor(True, reader)
        self.assertEqual(t.HEALTH.read_text(), old)
        self.send.assert_not_called()
        t.monitor(False, reader)
        self.assertEqual(reader.call_count, 1)
        self.now.return_value = 1800
        t.monitor(False, reader)
        self.assertIn("resumed", self.send.call_args.args[0])

    @patch("tracker.time.sleep")
    def test_pacing_and_grouping(self, sleep):
        t.ITEMS["B"] = ("Second", "stock", None)
        for second in (0, 1800):
            self.now.return_value = second
            with self.assertRaises(SystemExit):
                t.monitor(False, Mock(side_effect=ValueError("CAPTCHA")), spacing=3)
        self.assertEqual(sleep.call_count, 2)
        self.send.assert_called_once()
        self.assertIn("Second", self.send.call_args.args[0])
        self.assertIn("Book", self.send.call_args.args[0])

    def test_delivery_error_does_not_count_as_read_failure(self):
        self.send.side_effect = RuntimeError("Telegram down")
        with self.assertRaises(SystemExit):
            t.monitor(False, lambda _: "in")
        self.assertFalse(Path("stock-A.txt").exists())
        self.assertEqual(json.loads(t.HEALTH.read_text())["A"]["successful_checks"], 1)
