import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import query_yield as q


class SearchPlans(unittest.TestCase):
    def test_normalization_and_disabled_sites(self):
        plan = q.search_plan([" 设计 ", "设计", "测试"], "上海", {"BOSS"})
        self.assertEqual([row["query"] for row in plan], ["设计", "测试"])
        self.assertNotIn("zhipin.com", str(plan))
        self.assertIn('site:51job.com "设计" 上海', plan[0]["fallback"])
        self.assertEqual(plan[0]["jobage"], 14)

    def test_no_placeholder_or_pseudo_query(self):
        for word in ("", "[QUERY_1]", "账号求职期望", "a\nb", 'x" --other'):
            self.assertFalse(q.is_runnable(word))
            with self.assertRaises(ValueError):
                q.search_plan([word], "上海", set())
        with self.assertRaises(ValueError):
            q.search_plan(["测试"], "[YOUR_PRIMARY_CITY]", set())
