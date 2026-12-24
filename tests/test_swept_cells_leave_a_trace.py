"""Record rejected jobs as observed supply, without counting them as waiting."""
import sys
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WF = (ROOT / "workflows" / "job-scrape.md").read_text(encoding="utf-8")


sys.path.insert(0, str(ROOT / "tools"))
import doctor
import query_yield as qy


class SweptCellsAreRecorded(unittest.TestCase):
    def test_rejects_remove_only_the_observed_cell_without_adding_backlog(self):
        q = "自动化测试"
        seen = {"reject": dict(found_by=q, portal="boss-browser",
                               status="ranked", rank_verdict="粗筛：不建议")}
        by, have, miss = qy.collect(seen)
        self.assertEqual((have, miss), (1, 0))
        self.assertEqual(doctor.n_waiting(seen), 0)
        self.assertEqual(doctor.n_waiting({"fresh": dict(status="new")}), 1)
        keep = [(q,)]
        before = set(qy.next_cells({}, keep))
        self.assertIn((q, "BOSS"), before)
        self.assertEqual(set(qy.next_cells(by, keep)), before - {(q, "BOSS")})
        by, have, miss = qy.collect({"reject": dict(seen["reject"], found_by="")})
        self.assertEqual((have, miss), (0, 1))
        self.assertEqual(set(qy.next_cells(by, keep)), before)

    def test_recording_order_and_backlog_agree_with_the_workflow(self):
        section, = [s for s in re.split(r"(?m)^### ", WF)
                    if "python tools/query_yield.py --apply" in s and "found_by" in s]
        from tests._rule_sections import require_statement
        require_statement(section, "薪资", "方向", "也要|仍需|必须|照常|仍要", "入库",
                          reject="不入库|无需入库")
        require_statement(section, "记录|入库", "预筛|评分", "先.*再|入库后|记录后",
                          reject="先预筛|先评分|预筛后入库")
        require_statement(section, "结案|不建议", "不算|不计|不是|不属于", "积压")
        self.assertRegex(section, r"(?:积压|Step 0\.5)[^。]*待评")


class EveryDriverNameLandsInAColumn(unittest.TestCase):
    """留痕了、但 portal 名对不上别名表，等于没留痕。

    这是上面那条的变种，而且更隐蔽：岗**入库了**，`found_by` 也写了，
    只是 `portal` 写成表里没有的名字 → 整批落进「其它」列 →
    「下一轮最值钱的格子」照旧把这几家推荐一遍，永远推荐下去。

    2026-08-19 实测：用 AI 工具自带的浏览器扩展抓 BOSS / 智联 / 前程共 72 个岗，
    portal 写成 `boss-browser` / `zhaopin-browser` / `51job-browser`——三个都不在
    `PORTAL_ALIAS` 里（表里只有 `-cdp` 那一代）。跑完 `query_yield --apply`，
    刚扫完的「智能体开发 × 前程无忧」等三格仍列在「还没跑过」的清单里。

    根因是**后缀会随驱动方式增生**：同一家平台先后有过 CLI、CDP 代理、浏览器扩展
    三种驱动，每换一种就多一个后缀。所以守的不是某一个名字，是「每种驱动方式的
    名字都要落进四列之一」。
    """

    def _portal_of(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import query_yield as qy
        return qy.norm, qy.PORTALS

    def test_every_known_driver_suffix_maps_to_a_real_column(self):
        portal_of, PORTALS = self._portal_of()
        for base, col in (("liepin", "猎聘"), ("51job", "前程无忧"),
                          ("boss", "BOSS"), ("zhaopin", "智联")):
            for name in (base, f"{base}-cdp", f"{base}-browser"):
                got = portal_of(name)
                self.assertIn(got, PORTALS,
                              f"portal「{name}」落进了「{got}」——不在四列里，"
                              f"这一批的产出会被当成没跑过，下轮重扫")
                self.assertEqual(got, col, f"portal「{name}」应归到「{col}」列")

    def test_an_unknown_driver_is_still_caught_by_the_column_check(self):
        """反例：编一个没登记的后缀，必须落到「其它」——说明这条检测有效。"""
        portal_of, PORTALS = self._portal_of()
        self.assertNotIn(portal_of("boss-carrierpigeon"), PORTALS)


if __name__ == "__main__":
    unittest.main()
