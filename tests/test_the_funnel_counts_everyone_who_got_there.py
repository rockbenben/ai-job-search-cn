"""报表与总览共用面试阶段定义。"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

REPORT = (ROOT / "workflows" / "job-html-report.md").read_text(encoding="utf-8")
EXPORT = (ROOT / "tools" / "export_web_data.py").read_text(encoding="utf-8")

import application_report as app


class FunnelTotals(unittest.TestCase):
    def test_states_are_exclusive_and_funnel_is_cumulative(self):
        for status, expected in (("applied", [1, 0, 0, 0]), ("interview", [1, 1, 0, 0]),
                                 ("offer", [1, 1, 1, 0]), ("hired", [1, 1, 1, 1]),
                                 ("interview_only", [1, 0, 0, 0])):
            with self.subTest(status=status):
                data = app.summary([dict(status=status)])
                self.assertEqual(list(data["funnel"].values()), expected)
                self.assertEqual(sum(data["states"].values()), 1)

    def test_every_status_uses_panel_interview_membership(self):
        for status in app.STATES:
            with self.subTest(status=status):
                value = app.summary([dict(status=status)])["funnel"]["面试中"]
                self.assertEqual(value, int(status in app.dashboard._INTERVIEW_STATUSES))


class TheAuthorityStillSaysCumulative(unittest.TestCase):
    """引用的那句话得真在正本里——引对了名字、引错了内容一样会分叉。"""

    def test_funnels_of_is_still_the_cumulative_one(self):
        i = EXPORT.index("def funnels_of(")
        doc = EXPORT[i:i + 1400]
        self.assertIn("累计口径", doc,
                      "funnels_of 改成互斥了？那报表那一节要跟着改")
        self.assertIn("INTERVIEW_STATUSES", EXPORT[i:i + 2600],
                      "面试那一格的成员判据换了地方，报表那张表要跟着核")


if __name__ == "__main__":
    unittest.main()
