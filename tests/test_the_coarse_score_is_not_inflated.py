"""深评按本批次证据汇总，不将过去的分差外推到新岗位。"""
from datetime import date
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from export_web_data import batch_plan
from validate_evaluations import rank_summary


class BatchSummary(unittest.TestCase):
    def summary(self, pairs):
        entries = {str(i): dict(prev_score=before, rank_score=after, rank_verdict="可以考虑",
                                rank_breakdown={"技能与经验": 70})
                   for i, (before, after) in enumerate(pairs)}
        return rank_summary(entries, date.today())

    def test_requeue_preserves_the_first_score_for_later_comparison(self):
        import json
        import tempfile
        from unittest.mock import patch
        import audit_pipeline as audit
        import _cli
        with tempfile.TemporaryDirectory() as td, patch.object(audit, "ROOT", Path(td)), patch.object(_cli, "ROOT", Path(td)):
            path = Path(td) / "users/demo/job_scraper/seen_jobs.json"
            path.parent.mkdir(parents=True)
            entries = {key: dict(url="https://example.org/" + key, status="ranked", rank_score=59,
                                 rank_verdict="可以考虑") for key in ("fresh", "repeat", "deep")}
            entries["repeat"]["prev_score"] = 49
            entries["deep"]["rank_breakdown"] = {"来源": "深评"}
            path.write_text(json.dumps({"seen": entries}), encoding="utf-8")
            self.assertCountEqual(audit.requeue_no_jd_sellable("demo", apply=True), ["fresh", "repeat"])
            saved = json.loads(path.read_text(encoding="utf-8"))["seen"]
            self.assertEqual(saved["fresh"]["prev_score"], 59)
            self.assertEqual(saved["repeat"]["prev_score"], 49)
            self.assertEqual(saved["deep"], entries["deep"])

    def test_no_fixed_adjustment_in_any_score_band(self):
        for before in (49, 50, 54, 55, 59, 60):
            for delta in (-6, 0, 6):
                with self.subTest(before=before, delta=delta):
                    row, = self.summary([(before, before + delta)])["scored"]
                    self.assertEqual(row["score"], before + delta)

    def test_same_final_scores_produce_same_report(self):
        self.assertEqual(self.summary([(35, 58), (51, 60)]), self.summary([(70, 58), (65, 60)]))

    def test_output_uses_per_job_verdict(self):
        report = self.summary([(42, 55), (50, 57)])
        self.assertEqual({r["id"]: r["verdict"] for r in report["scored"]},
                         {"0": "可以考虑", "1": "可以考虑"})
        self.assertEqual(report["excluded"], [])

    def test_disappointing_results_do_not_end_selection(self):
        jobs = [dict(id=str(i), score=53, verdict="可以考虑") for i in range(20)]
        jobs.append(dict(id="last", score=80, verdict="值得投"))
        plan = batch_plan(jobs, "all")
        self.assertEqual([r["id"] for r in plan], ["last"] + [str(i) for i in range(20)])

    def test_rejected_jobs_do_not_consume_the_limit(self):
        jobs = [dict(id=str(i), score=80, verdict="跳过") for i in range(6)]
        jobs.append(dict(id="ok", score=60, verdict="值得投"))
        self.assertEqual([r["id"] for r in batch_plan(jobs, "all", top=1)], ["ok"])

    def test_summary_does_not_prescribe_a_diagnosis(self):
        text = (ROOT / "workflows/job-apply.md").read_text(encoding="utf-8")
        for line in text.splitlines():
            if re.search(r"粗筛分?(?:偏高|虚高|偏低)", line):
                self.assertRegex(line, r"别|不(?:要|能|许)|禁止|避免|并非|不能推断")
        self.assertRegex(text, r"prev_score[^。]*rank_score")
        self.assertRegex(text, r"(?:小结|汇总)[^。]*(?:构成|几个|数量)")

    def test_batch_ends_on_failure_or_user_stop_not_low_score(self):
        text = (ROOT / "workflows/job-apply.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?:结论|低分)[^。]*(?:不是停手|不应停|不要[^。]*退出)")
        self.assertRegex(text, r"用户[^。\n]{0,8}(?:喊停|叫停|中止)")


if __name__ == "__main__":
    unittest.main()
