# -*- coding: utf-8 -*-
"""面板劝用户做的事，工具里必须有对应的材料。

2026-08-22 实测撞上：面板在**两个地方**把内推说成回报最高的动作
（投后统计「与其再投一个，不如找个能说上话的人」、短名单表头「那批才有人可找」），
而整个 `workflows/` 里「内推」只作为投递记录的一个渠道取值出现过 ——
`06-outreach-templates.md` 一个字都没有。**劝人做一件没有材料的事，等于没劝。**

这与「指过去是死胡同」是同一族：`/job-outcome followup` 曾经吐 53 行公司名
然后结束、`/job-scrape` 的正文指向一个不存在的文件。区别只是这次断在
「建议 → 话术」这一层。

这里不去做通用的建议扫描（那要判断哪句话算「建议」，误报会淹掉真问题），
只钉住已经出过事的这一条，以及它的触发有没有真的接上流水线。
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TPL = (ROOT / "workflows" / "reference"
       / "06-outreach-templates.md").read_text(encoding="utf-8")
APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")
PANEL = "\n".join(
    p.read_text(encoding="utf-8")
    for p in (ROOT / "web" / "src").rglob("*.tsx"))


class ReferralAdviceHasMaterial(unittest.TestCase):
    def test_the_panel_does_recommend_it(self):
        """判据的前提：面板确实在劝内推。哪天不劝了，下面几条也就不必成立。"""
        self.assertIn("内推", PANEL, "面板不再提内推了——这个文件可以整个删掉")

    def test_there_is_a_channel_teaching_it(self):
        self.assertRegex(TPL, r"(?m)^## .*内推请托.*具名")

    def test_the_china_specific_mechanics_are_stated(self):
        """光有「写短一点」没用。国内内推的机制决定了这段话怎么写，缺一条就写错。

        - 一个岗通常只能被一个人推 → 所以要先问「还没人推过吧」
        - 推荐人有奖金 → 那是他愿意帮的正当理由，分寸要交代
        - 有有效期 → 所以别说「以后帮我留意」
        """
        section, = [s for s in re.split(r"(?m)^## ", TPL)
                    if "内推请托" in s.splitlines()[0] and "内推系统" in s and "有效期" in s]
        self.assertRegex(section, r"还没人推过|未通过其他渠道|重复推荐")
        self.assertIn("内推奖金", section)
        self.assertRegex(section, r"不求[^\n]*背书")
        self.assertRegex(section, r"内推系统[^\n]*简历|简历[^\n]*内推系统")

    def test_named_direct_hire_only_before_drafting(self):
        stages = re.split(r"(?m)^### ", APPLY)
        trigger, = [s for s in stages if re.search(r"(?m)^\|[^\n]*isHeadhunter[^\n]*内推请托", s)]
        draft, = [s for s in stages if "内推请托" in s.splitlines()[0] and "outreach.md" in s]
        self.assertLess(stages.index(trigger), stages.index(draft))
        rows = [[c.strip() for c in line.strip("|").replace("`", "").replace("*", "").split("|")]
                for line in trigger.splitlines() if line.startswith("|")]
        for flag, company, answer in (("true", "任意", "否"), ("false", "隐去|匿名|未公开", "否"),
                                      ("false", "真名|具名|实名", "是")):
            row, = [r for r in rows if r[0] == flag and re.search(company, r[1])]
            self.assertTrue(row[2].startswith(answer), row)

    def test_the_output_skeleton_has_a_home_for_it(self):
        self.assertRegex(TPL, r"(?ms)^# <公司>.*<岗位>.*?^## 内推请托.*?(?:触发|按需)")


if __name__ == "__main__":
    unittest.main()
