"""检验报告中的招聘方分组及小样本提示。"""
import csv
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import _cli  # noqa: E402


class ItChangesHowTheRatesAreRead(unittest.TestCase):
    """**这才是它存在的理由。** 只多画一张图等于什么也没修。"""

    def test_direct_and_overall_are_separate(self):
        import build_dashboard as bd
        jobs = {"d": {"url": "https://x/1", "isHeadhunter": False},
                "a": {"url": "https://x/2", "isHeadhunter": True}}
        rows = [{"source": "https://x/1"}] * (bd.NO_REPLY_ALARM - 1)
        rows.extend([{"source": "https://x/2"}, {}])
        result = bd.report_groups(rows, jobs)
        self.assertEqual(len(result["overall"]), len(rows))
        self.assertEqual(len(result["direct"]), bd.NO_REPLY_ALARM - 1)
        self.assertFalse(result["show_direct_rates"])
        rows.append({"source": "https://x/1"})
        self.assertTrue(bd.report_groups(rows, jobs)["show_direct_rates"])

    def test_direct_rate_does_not_count_unknowns(self):
        import application_report as app
        from datetime import date
        jobs = {"d": {"url": "https://x/d", "isHeadhunter": False}}
        rows = [dict(source="https://x/d", status="no_response")] * app.dashboard.NO_REPLY_ALARM
        html, data = app.render(rows + [dict(status="interview")], jobs, date.today())
        self.assertGreater(data["reply"], 0)
        self.assertIn("直招　回复率 0%", html)

    def test_the_threshold_it_cites_exists(self):
        import build_dashboard as bd
        self.assertEqual(bd.NO_REPLY_ALARM, 20)


class ReportCharts(unittest.TestCase):
    def test_chart_order_and_buckets(self):
        from datetime import date
        import application_report as app
        jobs = {"d": {"url": "https://x/d", "isHeadhunter": False},
                "a": {"url": "https://x/a", "isHeadhunter": True}}
        rows = [dict(source="https://x/" + k, status="applied") for k in "dau"]
        html, _ = app.render(rows, jobs, date.today())
        self.assertEqual(re.findall(r"<h3>(.*?)</h3>", html),
                         ["状态分布", "按行业", "按渠道", "谁在招", "投递漏斗", "按时间"])
        for name in ("猎头代招", "企业直招", "判不出"):
            self.assertIn(name + " 1", html)
        self.assertIn("直招只有 1 个", html)
        self.assertIn("未标注行业 3", html)

class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：他这批投递真的一半是猎头，而直招那组真的够下结论。"""

    def _split(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        u = ROOT / "users" / p.read_text(encoding="utf-8").strip()
        f, t = u / "job_scraper" / "seen_jobs.json", u / "job_search_tracker.csv"
        if not (f.is_file() and t.is_file()):
            self.skipTest("还没有职位库或投递记录")
        seen = json.loads(f.read_text(encoding="utf-8"))["seen"]
        byurl = {(e.get("url") or ""): e for e in seen.values()
                 if isinstance(e, dict)}
        rows = list(csv.DictReader(t.open(encoding="utf-8-sig")))
        if len(rows) < 20:
            self.skipTest("投递太少")
        import collections
        c = collections.Counter()
        for r in rows:
            e = byurl.get((r.get("source") or "").strip()) or {}
            v = _cli.via_headhunter(e) if e else None
            c[True if v is True else (False if v is False else None)] += 1
        return c, len(rows)

    def test_the_agency_share_is_large_enough_to_change_the_reading(self):
        """**这是整条的支点。** 猎头占比很小的时候，整体率就够用了。"""
        c, n = self._split()
        self.assertGreater(
            c[True], n * 0.2,
            f"猎头代招只占 {c[True]}/{n} —— 整体率不再被它带偏，"
            f"这一节的论点要重看")

    def test_the_direct_group_is_big_enough_to_conclude_on(self):
        """够不着 20 时，那一节要求写「还不够下结论」而不是印一个率。"""
        c, _n = self._split()
        import build_dashboard as bd
        if c[False] < bd.NO_REPLY_ALARM:
            self.skipTest(f"直招只有 {c[False]} 个 —— 那一节的小样本分支该生效")
        self.assertGreaterEqual(c[False], bd.NO_REPLY_ALARM)

    def test_the_unknown_bucket_is_not_empty(self):
        """有「判不出」的，那一档才不是纸上规则。一个都没有时跳过。"""
        c, _n = self._split()
        if not c[None]:
            self.skipTest("全都判得出 —— 好事")
        self.assertGreater(c[None], 0)


if __name__ == "__main__":
    unittest.main()
