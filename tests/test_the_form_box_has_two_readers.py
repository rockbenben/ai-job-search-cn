# -*- coding: utf-8 -*-
"""渠道 3 的四段结构假设了读它的人是用人方，而路由把资格审查也送进来了。

`job-apply.md` 1.5a 把**三种东西**一起判成「无对话方」并路由到渠道 3：

    网申表单 / 校招官网 / 考编·事业单位报名系统

而这个框有**两种读者**：用人部门 / HR（判断你能不能干），和**资格审查人员**
（拿你填的字段逐条对招聘公告上的资格条件，对不上就出局）。

**别按渠道名字分。** 第一版就是按名字分的，当场被自己的守卫逮到：
「校招网申」两边都有 —— 大厂民企的校招看能力，国企银行事业单位的校招先过
资格审查。判据只能是**入口形态**：给的是一份带公告编号与报名起止时间的招聘公告，
还是一个 JD 页面。

而渠道 3 的第 3 段写着：

> **缺口与应对** —— 如实说明一个缺口，以及你打算怎么补。
> 这一段不是减分项：网申自评里主动谈缺口的人极少，反而显得可信。

**那句话在互联网/民企网申里成立，在形式审查那一关正好说反** ——
一条不符就是一条不符，写出来只是递一个划掉你的理由。

## 这正是这个仓库反复点名的那个问题

> *这条规则里藏了一个关于用户是谁的假设吗？*

`04` 的强度维为同一件事写过一整段（写死一份行业黑话词表，换个行业整维静默失效），
这一条是它在话术侧的同族。

## 判不出来时倒向哪一边

**倒向「不写缺口」。** 代价不对称：对企业网申少写一段缺口只是少一点加分，
对资格审查多写一段缺口是直接给对方一条依据。
（同 `job-apply.md` 5b 期望年包那条、`job-resume.md` 2.6 期望薪资那条，
这个仓库对不对称的代价一贯这么判。）
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
TPL = (ROOT / "workflows" / "reference"
       / "06-outreach-templates.md").read_text(encoding="utf-8")
APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")
EVAL = (ROOT / "workflows" / "reference"
        / "04-job-evaluation.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*(?:>|#:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


def parts(text=TPL):
    sections = re.split(r"(?m)^## ", text)[1:]
    channel, = [s for s in sections if "网申" in s.splitlines()[0] and "求职动机" in s]
    cover, = [s for s in sections if "正式求职信" in s.splitlines()[0]]
    if sections.index(channel) >= sections.index(cover):
        raise ValueError("申请表分流必须在求职信之前")
    intro, *sub = re.split(r"(?m)^### ", channel)
    fork, = [s for s in sub if "资格审查" in s and "用人" in s]
    return flat(intro.replace("*", "")), fork.replace("*", "")


def seg():
    return flat(parts()[1])


def formal_review():
    section, = [s for s in re.split(r"(?m)^#### ", EVAL) if "形式审查" in s and "统招" in s]
    return flat(section)


class TheForkExists(unittest.TestCase):
    def test_form_routes_share_the_same_channel(self):
        row, = [s for s in APPLY.splitlines() if s.startswith("|") and "网申表单" in s and "校招官网" in s]
        self.assertIn("无对话方", row)
        self.assertIn("job-apply.md", seg())
        for path in ("网申", "校招官网", "考编", "事业单位", "报名系统"):
            self.assertIn(path, row)
            self.assertIn(path, seg())

    def test_each_readers_criteria_and_gap_policy_are_local(self):
        intro = flat(parts()[1].split("|")[0])
        self.assertRegex(intro, r"(?:用人部门|HR)[^。]*能不能干")
        self.assertRegex(intro, r"资格审查[^。]*公告[^。]*资格条件")
        rows = [[c.strip() for c in l.strip("|").split("|")]
                for l in parts()[1].splitlines() if l.startswith("|")]
        for key, employer, reviewer in (
            ("读", r"(?:HR|用人).*能不能干", r"审查.*公告条件"),
            ("缺口", r"照写|保留", r"(?:不写|省略).*(?:划掉|出局|淘汰)"),
            ("理解", r"自己的话|复述", r"逐条.*资格条件.*原词"),
            ("语气", r"能力匹配", r"稳定性.*动机.*长期"),
        ):
            _, left, right = [r for r in rows if key in r[0]][0]
            self.assertRegex(left, employer)
            self.assertRegex(right, reviewer)
            self.assertNotRegex(left, r"不写|省略")

    def test_uncertain_entry_requires_confirmation(self):
        s = seg()
        self.assertRegex(s, r"公告编号[^。]*报名[^。]*资格条件[^。]*(?:后一类|资格审查)")
        self.assertRegex(s, r"JD[^。]*(?:前一类|用人)")
        self.assertRegex(s, r"(?:判不出|不能判|不确定)[^。]*问用户[^。]*(?:别|不)[^。]*默认")
        self.assertRegex(s, r"少写[^。]*缺口[^。]*加分[^。]*多写[^。]*缺口[^。]*(?:依据|出局)")
        for text in (s, flat(EVAL)):
            self.assertRegex(text, r"规则[^。]*用户[^。]*假设")

    def test_reader_section_cannot_move_to_cover_letter(self):
        channel = "## 网申自评 / 求职动机\n"
        cover = "## 正式求职信\n"
        rule = "### 读者\n资格审查或用人部门\n"
        self.assertIn("资格审查", parts(channel + rule + cover)[1])
        with self.assertRaises(ValueError):
            parts(channel + cover + rule)


class TheOriginalFourSectionsSurvive(unittest.TestCase):
    def _base(self):
        return parts()[0]

    def test_the_four_sections_are_intact(self):
        s = self._base()
        for k in ("对岗位的理解", "匹配点", "缺口与应对", "为什么是这家"):
            with self.subTest(k=k):
                self.assertIn(k, s)

    def test_the_default_still_says_write_the_gap(self):
        """默认那一支必须仍然是「照写」—— 否则分流就成了单向禁令。"""
        self.assertRegex(self._base(), r"缺口与应对.*如实.*缺口.*(?:可信|加分|不是减分)")

    def test_the_plain_text_rule_survives(self):
        """网申框多半不认 markdown —— 这条比分流更早，别被挤掉。"""
        self.assertRegex(self._base(), r"输出[^。]*必须[^。]*纯文本")


class TheSiblingJudgementsAgree(unittest.TestCase):
    def test_resume_salary_handling_agrees(self):
        self.assertRegex(flat(APPLY), r"(?:判不出|无法判定|不确定)[^。]{0,6}不写")
        t = (ROOT / "workflows" / "job-resume.md").read_text(encoding="utf-8")
        self.assertRegex(flat(t), r"按可谈[^。]*下限[^。]*不按[^。]*理想")

    def test_formal_review_categories_match(self):
        self.assertIn("04-job-evaluation.md", seg())
        for s in (formal_review(), seg()):
            self.assertEqual(set(re.findall("国企|事业单位|考编|校招网申", s)), {"国企", "事业单位", "考编", "校招网申"})
        self.assertRegex(seg(), r"(?:别|不)[^。]*渠道[^。]*入口")
        self.assertRegex(seg(), r"校招网申[^。]*民企[^。]*能力匹配[^。]*国企[^。]*资格审查")


if __name__ == "__main__":
    unittest.main()
