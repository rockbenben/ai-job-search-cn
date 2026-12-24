# -*- coding: utf-8 -*-
"""重跑搜索词那一节读了两列，而决定该换词的是第三个问题。

`/job-setup --section search` 的重跑块已经很像样：先跑 `query_yield`，
把「其中高匹配」（分够不够高）和「其中主场」（行业经验对不对得上）分开看，
还专门写了「只看一列会推荐反方向的词」。

**但两列都答不出「这个词抓来的岗在不在他赛道上」。** 那是 `gap_split` 的
「两样都差」那一格，2026-08-23 起它的结论行会直接点名跑偏最多的几个词。

反例就在同一批数据里：

    词           高匹配   主场            跑偏
    开发者工具      2      5（最高）       9/18（50%）
    企业AI应用     11（最高） 2            14/29（48%）
    AI工具         0      0            16/18（89%）

「主场」最高的那个词，抓回来的东西**一半不在他赛道上** —— 因为「主场 5」说的是
「有 5 个行业也对口」，没说另外 13 个是什么。剩下那些可能是「选岗问题」
（专业够、行业不对，还值得改投递面），也可能是「两样都差」（换个词才对）。
**两种该做的事完全相反，而前两列分不出来。**

对这个用户这一列尤其要紧：607 份语料里 374 个（62%）落在「两样都差」。
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import gap_split as G  # noqa: E402
import query_yield as Q  # noqa: E402

SETUP = (ROOT / "workflows" / "job-setup.md").read_text(encoding="utf-8")


from tests._rule_sections import raw_section, plain


def _rerun():
    return raw_section(SETUP, "--section search", "query_yield.py", "gap_split.py")


def direction_table(block):
    rows = [[plain(c) for c in line.strip(" >|").split("|")]
            for line in block.splitlines() if "|" in line and ("query_yield" in line or "gap_split" in line)]
    rules = (("query_yield", "高匹配", "分|评分", "短名单|岗位不足|可投"),
             ("query_yield", "主场", "行业|领域", "回音|回复|行业对不上"),
             ("gap_split", "跑偏|偏离", "赛道|方向|偏离", "两样都差|双低|均低"))
    return len(rows) == len(rules) and all(
        sum(len(row) == 3 and tool in row[0] and bool(re.search(metric, row[0]))
            and bool(re.search(question, row[1])) and bool(re.search(trigger, row[2]))
            for row in rows) == 1 for tool, metric, question, trigger in rules)


class SearchDiagnostics(unittest.TestCase):
    def test_every_decision_uses_the_correct_metric(self):
        block = _rerun()
        self.assertTrue(direction_table(block))
        self.assertFalse(direction_table(block.replace("gap_split", "query_yield")))
        self.assertFalse(direction_table(block.replace("其中主场", "其中高匹配")))
        for tool in ("gap_split", "query_yield"):
            self.assertIn(f"python tools/{tool}.py", block)
        self.assertRegex(plain(block), r"专业.{0,8}行业.{0,10}(?:调|换).{0,4}方向")
        self.assertRegex(plain(block), r"(?:两样都差|双低|均低).{0,6}(?:换|改)词")
        self.assertRegex(plain(block), r"主场.{0,12}(?:仍|也|可能).{0,8}跑偏")
        self.assertIn("sweetSpot.industries", block)
        self.assertRegex(plain(block), r"(?:别|不|禁止).{0,8}行业名.{0,5}查询词")

    def test_query_report_labels_the_actual_counts(self):
        report, _ = Q.render({"甲词": {next(iter(Q.PORTALS)): [{"rank_verdict": "值得投", "fit": "low"}]}})
        header, _, row = report.splitlines()[:3]
        self.assertEqual([s.strip() for s in header.strip("|").split("|")][-2:], ["其中高匹配", "其中主场"])
        self.assertEqual([s.strip() for s in row.strip("|").split("|")][-3:], ["1", "1", "0"])

    def test_a_word_can_be_home_heavy_and_off_heavy_at_once(self):
        """机理测试：主场高不代表跑偏少 —— 两者数的是不同的格。
        「主场」= 专业够 + 行业对口；「跑偏」= 两样都差。
        同一个词可以两头都占，那正是 `开发者工具` 的形状。"""
        def e(skill, dom):
            return {"status": "ranked", "title": "岗", "company": "某公司",
                    "found_by": "甲词",
                    "rank_breakdown": {"四维": f"专业能力{skill}×0.6+业务域{dom}×0.4"}}
        seen = {}
        for i in range(6):                       # 主场：两样都对
            seen[f"h{i}"] = e(90, 80)
        for i in range(14):                      # 两样都差
            seen[f"o{i}"] = e(50, 30)
        box = G.split(seen)
        self.assertEqual(len(box[G.HOME]), 6, "主场那格数错了")
        got = dict((w, off) for w, _n, off in G.off_direction_words(box))
        self.assertEqual(got["甲词"], 14,
                         "有主场就不算跑偏了 —— 两个格被合成了一个")

    def test_the_command_the_block_prints_actually_exists(self):
        """文档让敲的命令必须真能跑 —— 指一条跑不了的命令等于没写。"""
        cmd = re.search(r"python (tools/\w+\.py)", _rerun())
        self.assertTrue((ROOT / "tools" / "gap_split.py").is_file())
        self.assertTrue(cmd and (ROOT / cmd.group(1)).is_file())


if __name__ == "__main__":
    unittest.main()
