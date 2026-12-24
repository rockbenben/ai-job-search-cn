# -*- coding: utf-8 -*-
"""`[credential]` 是四个缺口标签之一 —— 而学习计划对它和其它三类做一样的事。

`/job-upskill` Step 4 给每个缺口打标：`[domain]`（领域）、`[soft]`（软技能）、
`[tooling]`（工具/流程）、**`[credential]`（资格证书）**。分类是有的。

而 Step 6「做学习计划」对**每个**缺口都走同一套四步：搜「培训 课程」找资源、
挑 2-3 个、给一条「你已经会 X，入门那几节跳过」的路线、估「约 20 小时」。
对资格证这四条全不成立：

- 搜「培训 课程」搜不到**报名简章**，而报名条件才是第一道门；
- 「跳过入门」对固定考纲不适用；
- **最要命的是估法本身**：资格证的瓶颈不是学多久，是**考试窗口** ——
  一年考一到两次、报名截止在考试前一两个月、考完出成绩再等几个月。
  学得再快也不改那个日期。

全仓扫过（2026-08-23）：`报名条件` / `考试时间` / `报考` / `考试窗口` /
`通过率` / `出成绩` **一次都没出现**。

## 评估那一侧早就要这个数

`04-job-evaluation.md` 对「候选人正在考、或有等效资格」判 FLAG，
并要求写清「差距与**取得周期**」。**取得周期怎么算，没有任何一处说过** ——
这一支补的就是它，两边说的是同一个东西。

## 也管「算不出来就别列进计划」

`job-upskill.md` Step 4.5 已经立过判据：不是学习问题就不要答成学习任务。
最早拿证日期超出这一轮求职周期时，那批岗**现在就是关着的**，
该做的是选岗 —— 硬凑一条「先学起来」是让他为一道够不着的门做无用功。
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UP = (ROOT / "workflows" / "job-upskill.md").read_text(encoding="utf-8")
EVAL = (ROOT / "workflows" / "reference"
        / "04-job-evaluation.md").read_text(encoding="utf-8")


from tests._rule_sections import plain, raw_section, section


def branch():
    return raw_section(UP, "报名条件", "考试", "领证", "有效期", depth=3)


def fact_rows(text):
    rows = [[plain(cell) for cell in row.strip().strip("|").split("|")]
            for row in text.splitlines() if row.strip().startswith("|")]
    return rows[2:]


class CredentialPlan(unittest.TestCase):
    def test_calendar_limit_is_an_exception_to_skill_hour_estimates(self):
        plan = raw_section(UP, "小时", "考试窗口|考期", "报名条件", depth=2)
        self.assertIn(branch(), plan)
        before = plain(plan.split(branch(), 1)[0])
        self.assertRegex(before, r"上手.{0,20}小时")
        self.assertRegex(before, r"资源.{0,40}链接")
        text = plain(branch())
        self.assertRegex(text, r"考纲.{0,8}不适用|不能.{0,10}跳过.{0,6}考纲")
        self.assertRegex(text, r"报名简章|官方公告")
        self.assertRegex(text, r"公开.{0,16}课程")
        self.assertRegex(text, r"最早.{0,12}(?:月|日期).{0,12}不.{0,8}小时")
        self.assertRegex(text, r"日期.{0,14}优先级")

    def test_eligibility_precedes_scheduling_and_each_fact_has_a_consequence(self):
        rows = fact_rows(branch())
        self.assertEqual(len(rows), 4)
        self.assertRegex(rows[0][0], "报名条件|报考资格")
        for row in rows:
            self.assertEqual(len(row), 3)
            self.assertTrue(all(row))
        for patterns in (("考试", "报名截止"), ("成绩", "领证"), ("有效期", "滚动")):
            self.assertEqual(sum(all(p in row[0] for p in patterns) for row in rows[1:]), 1)

    def test_out_of_reach_credentials_change_the_search_not_the_study_plan(self):
        text = plain(branch())
        self.assertRegex(text, r"超出.{0,12}求职周期.{0,24}(?:移出|排除|移除)学习计划")
        self.assertRegex(text, r"要这个证.{0,16}(?:关着|不可投|不符合)")
        self.assertRegex(text, r"选岗.{0,8}不.{0,4}学习")
        rule = raw_section(UP, "gap_split.py", "--applied", "选岗问题")
        self.assertLess(UP.index(rule), UP.index(branch()))
        self.assertIn("/job-setup --section search", rule)
        # A numbered citation, when present, must point to the actual decision.
        for number in re.findall(r"Step\s+(\d+(?:\.\d+)?)", text):
            title = UP[:UP.index(rule)].strip().splitlines()[-1]
            self.assertRegex(title, rf"Step\s+{re.escape(number)}(?![\d.])")

    def test_assessment_uses_the_same_time_to_qualification(self):
        guide = section(EVAL, "取得周期", "等效资格", "准入")
        self.assertRegex(guide, r"缺证.{0,10}(考|补)")
        self.assertRegex(guide, r"准入条件.{0,12}淘汰")
        text = plain(branch())
        for block in (guide, text):
            self.assertRegex(block, r"正在考.{0,10}等效资格.{0,12}FLAG.{0,14}差距.{0,6}取得周期")
        self.assertIn("04-job-evaluation.md", text)
        self.assertRegex(text, r"别各估|共用|同一|一致")

    def test_tag_and_heat_map_share_the_credential_type(self):
        self.assertRegex(plain(UP), r"\[credential\].{0,6}资格证书")
        heat = raw_section(UP, r"\| 类型 \|", r"\| 资格证书 \|", depth=2)
        header = next(line for line in heat.splitlines() if line.startswith("|"))
        column = [plain(c) for c in header.strip("|").split("|")].index("类型")
        self.assertIn("资格证书", [row[column] for row in fact_rows(heat)])
        self.assertRegex(plain(UP), r"资格证.{0,8}(?:单起|单独|独立).{0,10}组")

    def test_no_industry_preset_sneaks_in(self):
        """这一支绝不能点名任何一个具体证书 —— 那等于假定用户是哪一行的。"""
        for cert in ("PMP", "注会", "法考", "教资", "一建", "软考", "CPA"):
            with self.subTest(cert=cert):
                self.assertNotIn(cert, branch())


if __name__ == "__main__":
    unittest.main()
