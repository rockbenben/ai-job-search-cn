"""日期窗口来自实际搜索计划。分页、缺日期补救和计数在 CLI 的离线响应测试中验证。"""
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]

SCRAPE = (ROOT / "workflows" / "job-scrape.md").read_text(encoding="utf-8")
SKILL = (ROOT / ".agents" / "skills" / "liepin-search"
         / "SKILL.md").read_text(encoding="utf-8")
sys.path.insert(0, str(ROOT / "tools"))
from query_yield import search_plan


class SearchAgePolicy(unittest.TestCase):
    def test_every_query_uses_a_two_week_window(self):
        plan = search_plan(["后端", "架构师"], "北京", set())
        self.assertEqual([(q["query"], q["jobage"]) for q in plan], [("后端", 14), ("架构师", 14)])

    def test_workflow_uses_plan_window_and_undated_recovery(self):
        row, = search_plan(["产品"], "上海", set())
        self.assertRegex(SCRAPE, rf"--jobage\s+{row['jobage']}\s+--retry-undated\b")
        self.assertIn("recoveredNoDate", SCRAPE)

    def test_both_entry_points_distinguish_missing_from_old(self):
        for text in (SCRAPE, SKILL):
            with self.subTest(skill=text is SKILL):
                self.assertIn("droppedNoDate", text)
                self.assertIn("droppedTooOld", text)
                self.assertRegex(text, r"droppedNoDate[\s\S]{0,240}(?:别传|不传|移除|去掉)[^。]*--jobage")

    def test_pagination_is_not_a_reason_to_disable_filtering(self):
        for text in (SCRAPE, SKILL):
            with self.subTest(skill=text is SKILL):
                self.assertNotRegex(text, r"\*\*翻页[^。]*?(?:别传|去掉|不传)[^。]*。\*\*")
                self.assertRegex(text, r"翻页[^。]*droppedNoDate")
        self.assertRegex(SKILL, r"(?:上限|最多)\s*10\s*页")
        self.assertIn("pubTime", SKILL)


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """有语料时验一次：首页和深页都有可用日期。"""

    def _by_page(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        u = p.read_text(encoding="utf-8").strip()
        f = ROOT / "users" / u / "job_scraper" / "seen_jobs.json"
        if not f.is_file():
            self.skipTest("没有职位库")
        seen = json.loads(f.read_text(encoding="utf-8"))["seen"]
        first = [0, 0]
        deep = [0, 0]
        for e in seen.values():
            if not isinstance(e, dict) or e.get("portal") != "liepin-search":
                continue
            fb = e.get("found_by") or ""
            if not fb:
                continue
            m = re.search(r"\bp(\d+)\s*$", fb)
            box = deep if (m and int(m.group(1)) >= 2) else first
            box[1] += 1
            if e.get("date"):
                box[0] += 1
        if first[1] < 100 or deep[1] < 100:
            self.skipTest("某一档样本太少，说明不了")
        return first, deep

    def test_both_buckets_still_have_dates_at_all(self):
        """**不再断言「第 1 页远高于深页」** —— 那个结论 2026-08-27 被推翻了
        （理由见模块开头）。现在只验一件还成立的事：两档都还拿得到日期，
        也就是 `date` 这个字段没有整个消失。它真消失了，
        「收到 14 天内」那条指令才是需要重新论证的。
        """
        first, deep = self._by_page()
        self.assertGreater(first[0], 0, "第 1 页一个带日期的都没有了")
        self.assertGreater(deep[0], 0, "深页一个带日期的都没有了")


if __name__ == "__main__":
    unittest.main()
