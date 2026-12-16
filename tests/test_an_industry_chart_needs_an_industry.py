"""行业按投递次数统计，缺失与歧义不影响原始记录。"""
import csv
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import tracker  # noqa: E402

DOC = (ROOT / "workflows" / "job-html-report.md").read_text(encoding="utf-8")
TRK = (ROOT / "tools" / "tracker.py").read_text(encoding="utf-8")
EX = (ROOT / "tools" / "export_web_data.py").read_text(encoding="utf-8")


def flat(s: str) -> str:
    """拉平成一行。折行留下的空格夹在汉字中间，`assertIn` 会落空。"""
    s = " ".join(s.split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


class TheFallbackExists(unittest.TestCase):
    def test_inference_preserves_input_and_unmatched_rows(self):
        import build_dashboard as bd

        rows = [{"source": "http://x/1"}, {"source": "https://x/1", "sector": "手填"}, {}]
        jobs = {"one": {"url": "https://x/1", "compIndustry": "教育"}}
        result = bd.report_groups(rows, jobs)["overall"]
        self.assertEqual([r["sector"] for r in result], ["教育", "手填", "未标注行业"])
        self.assertNotIn("sector", rows[0])
        self.assertEqual(bd.report_groups(rows, {})["overall"][1]["sector"], "手填")
        self.assertEqual(bd.report_groups([], jobs)["overall"], [])

    def test_ambiguous_links_do_not_leak_industry_or_recruiter(self):
        import build_dashboard as bd
        jobs = {k: {"url": "https://x/1", "title": k, "compIndustry": k,
                    "isHeadhunter": False} for k in ("甲", "乙")}
        rows = [{"source": "https://x/1", "role": k} for k in ("乙", "丙")]
        result = bd.report_groups(rows, jobs)
        self.assertEqual([r["sector"] for r in result["overall"]], ["乙", "未标注行业"])
        self.assertEqual([r["role"] for r in result["direct"]], ["乙"])
        self.assertIsNone(result["overall"][1]["via_headhunter"])

    def test_report_counts_applications_and_reads_groups_once(self):
        from datetime import date
        from unittest.mock import patch
        import application_report as app
        rows = [dict(company="甲", status="applied", source="https://x/1")] * 2
        jobs = {"a": dict(url="https://x/1", compIndustry="教育")}
        with patch.object(app.dashboard, "report_groups", wraps=app.dashboard.report_groups) as group:
            html, data = app.render(rows, jobs, date.today())
            group.assert_called_once()
        self.assertEqual(data["total"], 2)
        self.assertIn("教育 2", html)
        self.assertNotIn("sector", rows[0])
        html, _ = app.render(rows, {}, date.today())
        self.assertIn("未标注行业 2", html)
        self.assertIn("未标注渠道 2", html)


class ThePrecedentItCopiesIsIntact(unittest.TestCase):

    def test_channel_of_is_real(self):
        self.assertTrue(callable(getattr(tracker, "channel_of", None)))

    def test_set_status_still_refuses_to_guess(self):
        """整条改动建立在「写入方故意留空」上。它没了，前提就没了。"""
        i = TRK.index("def set_status(")
        seg = flat(TRK[i:TRK.index("\ndef ", i + 10)].replace("#", " "))
        self.assertRegex(seg, r"sector / role_type / channel 留空——\*\*不猜\*\*")

    def test_set_status_still_does_not_write_sector(self):
        i = TRK.index("def set_status(")
        body = TRK[i:TRK.index("\ndef ", i + 10)]
        self.assertNotIn('hit["sector"]', body, "写入方开始猜行业了")

    def test_the_unknown_bucket_precedent_survives(self):
        self.assertIn("归到「没说是哪道」", EX)


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """有语料时验一次：那一列真的是空的，而职位库真的补得出来。"""

    def _corpus(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        u = p.read_text(encoding="utf-8").strip()
        t = ROOT / "users" / u / "job_search_tracker.csv"
        s = ROOT / "users" / u / "job_scraper" / "seen_jobs.json"
        if not (t.is_file() and s.is_file()):
            self.skipTest("没有投递记录或没有职位库")
        rows = list(csv.DictReader(t.open(encoding="utf-8-sig")))
        seen = json.loads(s.read_text(encoding="utf-8"))["seen"]
        by = {e.get("url"): e for e in seen.values()
              if isinstance(e, dict) and e.get("url")}
        if len(rows) < 20:
            self.skipTest("投递记录太少，说明不了")
        return rows, by

    def test_the_column_really_is_empty(self):
        rows, _ = self._corpus()
        filled = sum(1 for r in rows if (r.get("sector") or "").strip())
        self.assertEqual(filled, 0,
                         f"{filled} 行有 sector —— 这条兜底的前提变了，重新量一次")

    def test_the_library_really_recovers_most_of_them(self):
        rows, by = self._corpus()
        got = sum(1 for r in rows
                  if (by.get((r.get("source") or "").strip())
                      or {}).get("compIndustry"))
        self.assertGreater(got, len(rows) // 2,
                           f"只补得出 {got}/{len(rows)} —— 兜底不划算了")

    def test_records_and_companies_really_diverge(self):
        """两个数要是从来不差，图表那半条改动就没有依据。"""
        rows, by = self._corpus()
        recs, comps = {}, {}
        for r in rows:
            k = ((by.get((r.get("source") or "").strip()) or {})
                 .get("compIndustry") or "未标注行业")
            recs[k] = recs.get(k, 0) + 1
            comps.setdefault(k, set()).add((r.get("company") or "").strip())
        self.assertNotEqual(sum(recs.values()),
                            sum(len(v) for v in comps.values()),
                            "记录数与公司数完全相同 —— 那一条改动没有依据了")


if __name__ == "__main__":
    unittest.main()
