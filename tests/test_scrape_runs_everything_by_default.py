"""Run every priority class by default, with measured pruning and a broad override."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WF = (ROOT / "workflows" / "job-scrape.md").read_text(encoding="utf-8")


sys.path.insert(0, str(ROOT / "tools"))
import query_yield as qy


class DefaultIsFullCoverage(unittest.TestCase):
    def test_default_runs_every_category(self):
        words = [f"测试方向{i}" for i in range(6)]
        plan = qy.search_plan(words, "上海", disabled=set())
        self.assertEqual([row["query"] for row in plan], words)
        self.assertRegex(WF, r"默认[^。\n]*(?:全部|所有)[^。\n]*(?:优先级|分类)")
        self.assertRegex(WF, r"(保留|包含|包括)兜底")

    def test_the_old_truncation_is_gone(self):
        for line in WF.splitlines():
            if not line.lstrip().startswith(">"):
                self.assertNotRegex(line, r"top\s*\d+\s*priority|前\s*[\d三]+\s*个优先级分类")

    def test_zero_results_do_not_schedule_the_same_platform_again(self):
        first, empty, fresh = qy.PORTALS[:3]
        word = "产品经理"
        by = {word: {first: [{"rank_verdict": "值得投"}]}}
        plan = qy.next_cells(by, [(word,)], {(word + " p2", empty)})
        self.assertNotIn((word, first), plan)
        self.assertNotIn((word, empty), plan)
        self.assertIn((word, fresh), plan)
        self.assertIn((word, empty), qy.next_cells(by, [(word,)]))

    def test_low_yield_requires_enough_evidence_and_no_good_match(self):
        word = "测试工程师"
        bad = {"rank_verdict": "跳过", "rank_score": 90}
        rows = [bad] * (qy.DEAD_MIN_N - 1)
        by = {word: {qy.PORTALS[0]: rows}}
        self.assertEqual(qy.dead_ends(by), [])
        page = [bad]
        by[word + " p2"] = {qy.PORTALS[1]: page}
        self.assertEqual([r[:2] for r in qy.dead_ends(by)], [(word, qy.DEAD_MIN_N)])
        page[0] = {"rank_verdict": "值得投", "rank_score": 85}
        self.assertEqual(qy.dead_ends(by), [])

    def check_pruning(self, text):
        from tests._rule_sections import section
        rule = section(text, "QUERY-YIELD", r"search-queries\.md", r"\bbroad\b", depth=3)
        normal, override = rule.split("broad", 1)
        self.assertRegex(normal, r"跳过|不跑|剪掉|排除")
        self.assertRegex(normal, r"平台|渠道")
        zero = r"(?:新增|产出|新增量)(?:为|是|等于|=|：)?\s*(?:0|零)|(?:无|零|没有)(?:新增|产出)|挖空"
        self.assertRegex(normal, zero)
        self.assertRegex(normal, r"低效|低产")
        self.assertNotRegex(normal, r"(?:跳过|排除).{0,12}(?:高产|高效|达标)|(?:不|禁止|无需)跳过")
        self.assertNotRegex(normal, r"(?:新增|产出).{0,5}(?:大于|高于|超过|>)\s*0")
        if re.search(r"(?:两类|二者|两项)", override):
            self.assertRegex(normal, r"(?:低效|低产).{0,18}(?:跳过|排除)|(?:跳过|排除)[^。]{0,100}(?:低效|低产)")
        override = override.split("。", 1)[0]
        if not re.search(r"两类|二者|两项|全部|所有", override):
            self.assertRegex(override, zero)
            self.assertRegex(override, r"低效|低产")
        self.assertRegex(override, r"重跑|重抓|重新|也跑|全跑|取消剪枝")
        self.assertNotRegex(override, r"仍跳过|不重跑|不重抓|只重跑")

    def test_pruning_uses_both_measured_sources(self):
        profile = (ROOT / "profile.example/search-queries.md").read_text(encoding="utf8")
        self.assertRegex(profile, r"(?m)^### .*低效")
        self.check_pruning(WF)

    def test_broad_now_means_ignore_the_pruning(self):
        idx = (ROOT / "workflows/INDEX.md").read_text(encoding="utf8")
        self.assertRegex(idx, r"/job-scrape broad`[^·|\n]*(?:没产出|无产出|零产出|无新增)[^·|\n]*重")
        example = "QUERY-YIELD 按平台统计。无新增的跳过，search-queries.md 的低效词也跳过。broad 两类都重跑。"
        self.check_pruning(example)
        for term in ("无新增", "低效", "两类", "重跑"):
            with self.subTest(term=term), self.assertRaises(AssertionError):
                self.check_pruning(example.replace(term, ""))


if __name__ == "__main__":
    unittest.main()
