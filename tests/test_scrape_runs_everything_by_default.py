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

    def test_pruning_uses_both_measured_sources(self):
        profile = (ROOT / "profile.example/search-queries.md").read_text(encoding="utf8")
        heading, = re.findall(r"(?m)^### (.*低效.*)$", profile)
        section, = [s for s in re.split(r"(?m)^#{2,3} ", WF)
                    if "QUERY-YIELD" in s and "`broad`" in s and heading in s]
        self.assertRegex(section, r"QUERY-YIELD[^。\n]*(?:新增|产出)[^。\n]*(?:0|零)")
        self.assertRegex(section, r"search-queries\.md[^。\n]*" + re.escape(heading))

    def test_broad_now_means_ignore_the_pruning(self):
        self.assertRegex(WF, r"`broad`[^。\n]*挖空[^。\n]*低效[^。\n]*(?:重跑|重抓|重新)")
        idx = (ROOT / "workflows/INDEX.md").read_text(encoding="utf8")
        self.assertRegex(idx, r"/job-scrape broad`[^·|\n]*(?:没产出|无产出|零产出)[^·|\n]*重")


if __name__ == "__main__":
    unittest.main()
