# -*- coding: utf-8 -*-
"""预筛用较低的年包下限。验证命令帮助、资料来源、写回证据和淘汰集合的单调性。"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import prescreen  # noqa: E402

AUTO = (ROOT / "workflows" / "job-auto.md").read_text(encoding="utf-8")

class TheSourcingRuleSaysTakeTheLenientOne(unittest.TestCase):
    def test_documented_floor_matches_cli(self):
        import contextlib
        import io
        import re
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as exit_code:
            prescreen.main(["--help"])
        self.assertEqual(exit_code.exception.code, 0)
        option, = re.findall(r"(?ms)^ +--annual-floor\s+(.*?)(?=^ +--off-track)", out.getvalue())
        row, = [s for s in AUTO.splitlines() if re.match(r"^\|\s*`?--annual-floor\b", s)]
        self.assertIn("candidate.md", row)
        self.assertRegex(row, r"缺|补资料|补填")
        for text in (row, "".join(option.split())):
            self.assertRegex(text, r"最宽|最低|传低|较低|取低")
            self.assertNotRegex(text, r"(?:取|用|传)(?:常规|较高|可接受底线)")
        self.assertRegex(option, r"判不了方向|无法判断|方向不明")
        self.assertRegex(option, r"唯一.*结案|不可逆")

    def test_applied_floor_is_auditable_and_reproducible(self):
        import contextlib
        import io
        import json
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as td, patch.object(prescreen, "ROOT", Path(td)):
            root = Path(td)
            (root / ".active_user").write_text("demo", encoding="utf-8")
            store = root / "users/demo/job_scraper/seen_jobs.json"
            store.parent.mkdir(parents=True)
            jobs = {key: dict(title="后端", status="new", salary=pay, salaryMonths=16,
                              url="https://example.org/" + key)
                    for key, pay in (("low", "10-12k"), ("mid", "25-28k"), ("unknown", ""))}
            store.write_text(json.dumps({"seen": jobs}), encoding="utf-8")
            for floor in (42, 42, 45):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(prescreen.main(["--annual-floor", str(floor), "--apply"]), 0)
                saved = json.loads(store.read_text(encoding="utf-8"))["seen"]
                self.assertEqual(saved["low"]["rank_breakdown"]["本轮规则"]["年包底线万"], 42)
                self.assertEqual(saved["unknown"]["status"], "new")
                if floor == 42:
                    self.assertEqual(saved["mid"]["status"], "new")
                else:
                    self.assertEqual(saved["mid"]["rank_breakdown"]["本轮规则"]["年包底线万"], 45)


class ALowerFloorNeverClosesMoreJobs(unittest.TestCase):
    """单调性：底线只要不升，结案集合只会缩不会涨。

    「取最宽的那个数是安全的」这句话，全部的份量都压在这条性质上。
    """

    JOBS = [
        {"title": "AI产品经理", "salary": "25-28k", "salaryMonths": 16},   # 44.8 万
        {"title": "AI产品经理", "salary": "15-30k", "salaryMonths": 14},   # 42.0 万
        {"title": "AI产品经理", "salary": "40-70k", "salaryMonths": 16},   # 上沿远超
        {"title": "AI产品经理", "salary": "10-12k", "salaryMonths": 12},   # 远低
        {"title": "AI产品经理", "salary": ""},                             # 判不了
        {"title": "AI产品经理", "salary": "30-35k"},                       # 未标薪数
    ]

    def _closed(self, floor: float) -> set:
        return {i for i, e in enumerate(self.JOBS)
                if prescreen.rule_annual(e, floor) is not None}

    def test_lowering_the_floor_only_shrinks_the_closed_set(self):
        floors = [60.0, 50.0, 45.0, 42.0, 30.0]
        sets = [self._closed(f) for f in floors]
        for (hf, hi), (lf, lo) in zip(zip(floors, sets), zip(floors[1:], sets[1:])):
            self.assertTrue(lo <= hi,
                            f"底线从 {hf} 降到 {lf}，结案的岗反而多了："
                            f"{sorted(lo - hi)} —— 比较符写反了")

    def test_the_two_floors_in_play_differ_by_exactly_the_jobs_in_between(self):
        """42 与 45 之间那一档，正是弹性条款要保护的那批。"""
        extra = self._closed(45.0) - self._closed(42.0)
        self.assertEqual(sorted(extra), [0, 1],
                         "44.8 万和 42.0 万这两个岗，应当只在用常规底线时才被结案")

    def test_an_unreadable_salary_is_never_closed(self):
        """读不出年包 → 不结案。淘汰要保守，这条与「取最宽」是同一个方向。"""
        for floor in (30.0, 45.0, 60.0, 200.0):
            with self.subTest(floor=floor):
                self.assertIsNone(prescreen.rule_annual({"title": "X", "salary": ""}, floor))


if __name__ == "__main__":
    unittest.main()
