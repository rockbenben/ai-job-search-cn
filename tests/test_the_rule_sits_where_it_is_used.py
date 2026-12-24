# -*- coding: utf-8 -*-
"""「可以考虑必写投前必问」这条规则，写在离写手 670 行远的地方。

上一轮量出：最近 30 份这一档的深评里 **22 份跳过了这一节（73%）**。
这一轮查为什么。把那 22 份的小节名列出来：

    结论：可以考虑 17 · 优势 17 · 缺口 17 · 本轮产出 17 · 评分明细 16
    硬性条件 15 · 职位真伪信号 15 · 建议 15 · 待核实的信息 15

**相邻小节一个不少。** 真伪信号在它上面、建议在它下面，两个都写了 ——
写的人是照着输出格式一节一节往下写的，唯独漏掉中间这一个。

原因不是懒，是**规则不在它该在的地方**：

    04-job-evaluation.md 第 40 行附近（引用块）  「「可以考虑」这一档必写这一节」
    04-job-evaluation.md 第 713 行（输出格式）   「没有就写「无」」  ← 写的人在这儿

写手此刻读的是输出格式那一行，而那一行看起来是**可选的**。
这就是本仓库反复记的那条：**一条规则只贴在一个写手身上，另外两个照样会犯**
（`AGENTS.md` 讲 `candidate.md` 小节名时用的是同一个判据）。

两头都补，形态照搬开场白那次（那次把违规率压住的就是「自检行 + 事后审计」）：

- **写的时候**：规则挪到输出格式那一节旁边，并把「写不出来说明它不属于这一档」
  的出路一起写上（升档 / 归「缺口」）。
- **落盘那一刻**：`job-apply.md` 写回四个字段的清单里加一条 —— 那张清单已经有
  「写之前对一眼判词天花板」，同一个位置、同一种形态。
- **事后**：`audit_pipeline` 那条（上一轮刚修好分母）继续兜底。

顺带把两个同义小节的分工写清楚（`投前必问` 是评估者的判断，
`投前先问清楚（沟通必问）` 是本文四处指令的机械落点）——
下游宽进两个都认，但模板里摆着两个没解释过的同义标题，本身就是漏写的诱因。
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL = (ROOT / "workflows" / "reference"
        / "04-job-evaluation.md").read_text(encoding="utf-8")
APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")


def _section(text, head):
    """从某个小节标题起、到下一个同级标题止的那一段。"""
    i = text.index(head)
    m = re.search(r"^#{2,4}\s", text[i + len(head):], re.M)
    return text[i:i + len(head) + (m.start() if m else 2000)]


class TheRuleIsAtTheOutputFormat(unittest.TestCase):
    """写手此刻在输出格式那一节上 —— 规则得在那儿。"""

    def _seg(self):
        return _section(EVAL, "### 投前必问")

    def test_the_tier_is_named_right_there(self):
        self.assertIn("可以考虑", self._seg(), "输出格式那一节没说哪一档必写")

    def test_it_says_it_is_mandatory_for_that_tier(self):
        self.assertRegex(self._seg(), r"必写|不许写「无」",
                         "看起来仍然是可选的")

    def test_it_gives_the_way_out(self):
        """只说「必写」会逼人硬凑三条。要给出路：升档、或归缺口。"""
        seg = self._seg()
        self.assertRegex(seg, r"升档|升「值得投」")
        self.assertIn("缺口", seg)

    def test_the_bullet_itself_carries_it(self):
        """注释会被读者跳过。那一行占位符本身也要带上这个条件。"""
        line = next(ln for ln in self._seg().splitlines()
                    if ln.startswith("- ..."))
        self.assertIn("可以考虑", line, f"占位符那行没提这一档：{line}")

    def test_the_other_tiers_are_still_optional(self):
        """别把「必写」扩到全部档位 —— 其余两档是「投，在沟通中补」。"""
        self.assertRegex(self._seg(), r"其余档次|其余两档",
                         "没说清别的档位仍然可写可不写")


class TheWriteBackChecklistCarriesIt(unittest.TestCase):
    """落盘那一刻还有一次机会 —— 那张清单已经有一条同形的。"""

    def _seg(self):
        block, = [s for s in re.split(r"(?m)^#{2,3}\s", APPLY)
                  if '"rank_verdict"' in s and '"eval_date"' in s]
        return re.sub(r"[`*]", "", block)

    def test_required_question_matches_the_evaluation_template(self):
        for seg in (self._seg(), _section(EVAL, "### 投前必问")):
            rules = re.findall(r"可以考虑[^。]*?(?:必写|须在|必须|至少一条)[^。]*", seg)
            self.assertTrue(rules)
            self.assertTrue(any(re.search(r"(?:不许|不得|禁止|不能)[^。]{0,6}无", s) for s in rules))
            for rule in rules:
                self.assertNotRegex(rule, r"(?:无需|不必写|不须|可选)")
        self.assertRegex(self._seg(), r"可以考虑[^。]*至少一条[^。]*投前必问")

    def test_the_original_check_is_untouched(self):
        self.assertRegex(self._seg(), r"(?:判词|结论)[^。]*(?:不得高于|不高于|不能超过|受限于)[^。]*技能与经验[^。]*专业能力")


class TheTwoSynonymousSectionsAreDistinguished(unittest.TestCase):
    """模板里摆着两个没解释过的同义标题，本身就是漏写的诱因。"""

    def test_both_still_exist(self):
        """**不合并。** 本文四处「放进沟通必问清单」都指着下面那一节。"""
        self.assertIn("### 投前必问", EVAL)
        self.assertIn("### 投前先问清楚（沟通必问）", EVAL)

    def test_each_says_what_the_other_is_for(self):
        for head, other in (("### 投前必问", "沟通必问"),
                            ("### 投前先问清楚（沟通必问）", "投前必问")):
            with self.subTest(head=head):
                self.assertIn(other, _section(EVAL, head),
                              f"{head} 没说和另一节怎么分")

    def test_both_question_headings_reach_the_panel(self):
        from tests.test_reference_behavior import web
        for heading in ("投前必问", "投前先问清楚（沟通必问）"):
            text = f"### {heading}\n- 实际雇主是哪家？\n### 建议\n- 查看工商资料"
            self.assertEqual(web.parse_ask_before(text), ["实际雇主是哪家？"])

    def test_the_downstream_accepts_either(self):
        """两个标题并存的前提是下游宽进。哪天收窄了，这两节就得合并。"""
        from tests.test_reference_behavior import web
        for title in ("投前必问", "必问", "要问清"):
            self.assertEqual(web.parse_ask_before(f"### {title}\n- 到岗日期？\n"), ["到岗日期？"])
        self.assertEqual(web.parse_ask_before("### 推荐理由\n- 到岗日期？\n"), [])


if __name__ == "__main__":
    unittest.main()
