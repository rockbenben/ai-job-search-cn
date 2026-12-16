"""区分观察时间不足、无分母和实际零回复。"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import export_web_data as X  # noqa: E402

RPT = (ROOT / "workflows" / "job-html-report.md").read_text(encoding="utf-8")


class TheReportKnowsTheRule(unittest.TestCase):
    def test_majority_waiting_and_no_replies(self):
        from datetime import date
        import application_report as app
        waiting = dict(status="applied", date=date.today().isoformat())
        silent = dict(status="no_response")
        for rows, expected in (([], None), ([waiting, waiting, silent], None),
                               ([waiting, silent], 0), ([silent], 0)):
            data = app.summary(rows)
            self.assertEqual(data["reply"], expected)
            self.assertEqual(data["pass"], expected)
            self.assertEqual("回复率 0%" in app.rates(data), expected == 0)
        self.assertGreater(app.summary([waiting, waiting, dict(status="interview")])["reply"], 0)


class ThePanelStillHasIt(unittest.TestCase):
    """判据的前提。总览页那条没了，上面几条就成了单方面的规矩。"""

    def test_the_panel_rule_exists(self):
        src = (ROOT / "tools" / "export_web_data.py").read_text(encoding="utf-8")
        self.assertIn("too_early", src)
        self.assertRegex(src, r'buckets\["还在等"\] > total \* TOO_EARLY_SHARE',
                         "总览页的判据从「多数」变回「有就算」了")

    def test_the_share_is_a_majority(self):
        self.assertGreaterEqual(X.TOO_EARLY_SHARE, 0.5)


if __name__ == "__main__":
    unittest.main()
