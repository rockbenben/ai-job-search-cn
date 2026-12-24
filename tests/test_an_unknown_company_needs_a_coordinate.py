# -*- coding: utf-8 -*-
"""简历上四家公司 HR 一家都没听过，而单位那一栏只有「名字 · 城市」。

`05-cv-templates.md` 把简历结构管得很细 —— 章节顺序、期望年包分渠道写不写、
页数上限、`@` 转义、项目符号写法。**但没有一条管「单位」那一栏里写什么。**

国内 HR 首轮扫简历只有几秒，公司背景是最先被扫到的几样之一。大厂名字自带坐标；
不知名的公司，读的人看到的只是一串没有信息的字 —— 而「没有坐标」在快速筛选里
往往被当成「小、弱」。

实测活动用户 2026-08-23，`resume/main.typ` 的四段工作经历，`单位` 一栏
**四段全是「某某有限公司 · 上海」的形状** —— 名字加城市，没有别的。
而那四家没有一家是行业里叫得出名号的（其中两段还是同一家自有公司）。
每段的要点写得再实，读的人先看到的是那一行。

## 全仓扫过：这条规则不存在

`不知名` / `公司简介` / `时间连续` 在简历规则里 **0 命中**
（`公司简介` 的两处在抓取那一侧，说的是职位库的字段）。
`/job-resume` 的六项检查里也没有 —— 2.5「市场对得上吗」管的是 JD 关键词与
投后四格，不是这个。

## 没有顺手改「自有公司要不要点明」

那是**已经定过的**：活动用户的资料里对自有公司那一段已经给了披露口径，
照常写任职、不另行说明；要不要点明它是**面试口径**的事
（`07-interview-prep.md` 自我介绍那条 + 离职原因）。
这一条只管「读的人有没有坐标」，不碰披露口径。
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CV = (ROOT / "workflows" / "reference"
      / "05-cv-templates.md").read_text(encoding="utf-8")
JR = (ROOT / "workflows" / "job-resume.md").read_text(encoding="utf-8")
WS = (ROOT / "workflows" / "reference"
      / "03-writing-style.md").read_text(encoding="utf-8")


def rule():
    parent, = [s for s in re.split(r"(?m)^## ", CV) if "工作经历" in s and "教育背景" in s and "GMV" in s]
    block, = [s for s in re.split(r"(?m)^### ", parent) if "GMV" in s and "单位" in s]
    return block.replace("*", "").replace("`", "")


class TheRuleExists(unittest.TestCase):
    def test_recognition_changes_only_the_employer_cell(self):
        seg = rule()
        self.assertRegex(seg, r"行业内[^。]*认得")
        rows = [[v.strip() for v in line.strip("|").split("|")] for line in seg.splitlines() if line.startswith("|")]
        known, = [r for r in rows if r[0].startswith("认得")]
        unknown, = [r for r in rows if r[0].startswith("认不出")]
        self.assertRegex(known[1], r"只写[^。]*名字[^。]*城市")
        self.assertRegex(known[1], r"浪费|无需解释|不加")
        self.assertRegex(unknown[1], r"行业[^。]*可核[^。]*规模")
        for example in (r"年\s*GMV", r"员工\s*\d", r"服务过|客户"):
            self.assertRegex(unknown[1], example)

    def test_one_line_and_verifiable_facts_only(self):
        s = " ".join(rule().split())
        self.assertRegex(s, r"entry[^。]*单位[^。]*同一行[^。]*不另起")
        self.assertRegex(s, r"数[^。]*能核[^。]*留空")
        self.assertIn("03-writing-style.md", s)
        self.assertRegex(WS, r"不用[^。]*证据[^。]*评价词")
        self.assertRegex(s, r"一家都不认得[^。]*(?:最要紧|重点|重要)")

    def test_the_template_can_carry_it(self):
        """规则要能落地：`entry` 的 `单位` 得是个自由字符串。"""
        tpl = (ROOT / "resume" / "template.typ").read_text(encoding="utf-8")
        self.assertRegex(tpl, r"#let entry\([^)]*单位: \"\"")


class TheAuditChecksIt(unittest.TestCase):
    def test_resume_audit_uses_same_disclosure_decision(self):
        section, = [s for s in re.split(r"(?m)^#{2,3} ", JR) if "typst compile" in s and "章节顺序" in s]
        s = " ".join(section.replace("*", "").split())
        self.assertIn("05-cv-templates.md", s)
        self.assertRegex(s, r"行业内[^。]*认不认得")
        self.assertRegex(s, r"认不出[^。]*单位[^。]*行业[^。]*可核[^。]*规模[^。]*05-cv-templates")
        self.assertRegex(s, r"全是[^。]*不认得[^。]*坐标[^。]*没有[^。]*必报")
        self.assertRegex(s, r"HR[^。]*首轮[^。]*扫")
        self.assertRegex(s, r"认得的公司[^。]*不要[^。]*加")
        self.assertRegex(s, r"章节顺序[^。]*基线")
        self.assertRegex(s, r"不得[^。]*删[^。]*缺口")


class TheDisclosureDecisionIsUntouched(unittest.TestCase):
    """自有公司在简历上怎么写，是**已经定过的**。这次不碰它。"""

    def test_the_rule_does_not_mention_disclosure(self):
        for w in ("自有公司", "披露", "离职原因"):
            with self.subTest(w=w):
                self.assertNotIn(w, rule(),
                                 f"这一条扯上了「{w}」—— 那是面试口径，不归它管")

    def test_the_interview_side_still_owns_it(self):
        prep = (ROOT / "workflows" / "reference"
                / "07-interview-prep.md").read_text(encoding="utf-8")
        self.assertIn("自有公司/自由职业/非科班/空窗期", prep)


if __name__ == "__main__":
    unittest.main()
