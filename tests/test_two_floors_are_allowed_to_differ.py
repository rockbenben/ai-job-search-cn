# -*- coding: utf-8 -*-
"""同一份资料中，常规底线用于评分，弹性下限只用于保护预筛中的候选岗位。"""
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import audit_pipeline as ap  # noqa: E402

AUTO = (ROOT / "workflows" / "job-auto.md").read_text(encoding="utf-8")

#: 一份两个数都写了的资料 —— 现实里最常见的形状。
#: **数字是编的**（`test_no_maintainer_data_in_repo` 盯着：真实取值 + 归属词
#: 出现在同一行，就算把它当成某个人的数在引用）。这条测试验的是「读哪一行」，
#: 与具体取多少无关，随便两个数都行 —— 只要够分得开。
PROFILE = """## 薪资

- **目标区间：** 50k × 16薪
- **可接受底线：** 40k × 16薪（年包 **77 万**）
- **薪资弹性**：方向极对的岗可以降到 **63 万**谈；一般岗位按底线执行。
"""
#: 上面那份里两个数各是多少 —— 断言引它，别在下面重写字面量。
REGULAR, FLEXIBLE = 77.0, 63.0


class TheScoringSideReadsTheRegularFloor(unittest.TestCase):
    def _floor(self, text: str):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            d = root / "users" / "u" / "profile"
            d.mkdir(parents=True)
            (d / "candidate.md").write_text(text, encoding="utf-8")
            with mock.patch.object(ap, "ROOT", root), \
                 mock.patch.object(ap, "_USER", ["u"]):
                return ap._annual_floor()

    def test_it_takes_the_regular_one_not_the_flexible_one(self):
        got = self._floor(PROFILE)
        self.assertNotEqual(got, FLEXIBLE,
                            "打分那一侧读成了弹性下限 —— 该挂「先问几薪」的会漏挂")
        self.assertEqual(got, REGULAR)

    def test_the_flexibility_line_alone_is_not_enough(self):
        """只有弹性那句、没有「可接受底线」时如实说没查，不要拿弹性数顶上。"""
        only_flex = ("## 薪资\n\n- **薪资弹性**：方向极对的岗可以降到 "
                     f"**{FLEXIBLE:.0f} 万**谈。\n")
        self.assertIsNone(self._floor(only_flex))

    def test_no_profile_reads_nothing(self):
        self.assertIsNone(self._floor("## 薪资\n\n- 面议\n"))


    def test_same_job_survives_preselection_but_not_the_regular_threshold(self):
        import prescreen
        job = {"salary": "40-45k", "salaryMonths": 16}
        self.assertIsNone(prescreen.rule_annual(job, FLEXIBLE))
        self.assertIsNotNone(prescreen.rule_annual(job, self._floor(PROFILE)))

    def test_changing_flexibility_never_changes_scoring(self):
        for flexible in (30, 64, 76):
            with self.subTest(flexible=flexible):
                self.assertEqual(self._floor(PROFILE.replace("63 万", f"{flexible} 万")), REGULAR)

    def test_workflow_distinguishes_both_decisions(self):
        import prescreen
        row, = [ln for ln in AUTO.splitlines() if ln.startswith("|") and "--annual-floor" in ln]
        self.assertRegex(row, r"弹性.*(?:下限|底线)")
        self.assertRegex(row, r"最宽|最低|较低")
        self.assertRegex(AUTO, r"(?:评分|打分)[^。]*常规底线")
        self.assertTrue(callable(ap._annual_floor))
        self.assertTrue(callable(prescreen.rule_annual))


if __name__ == "__main__":
    unittest.main()
