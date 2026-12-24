# -*- coding: utf-8 -*-
"""「待核实的信息」那一节 223 份里有内容，面板上只有 42 份 —— 卡在解析这一层。

`parse_quality` 只认一种形状：

    - **标题**：正文

**而那是规格里不存在的形状。** `04-job-evaluation.md` 给这一节的模板就一行：

    - ...（这个岗是真是假，你看出了什么；正面信号也写；没有就写「无」）

一个纯文本项目符号，**没有粗体标题**。于是照规格写的那些一条都读不到。

实测活动用户 2026-08-23，223 份带这一节的深评：

    写了「无」          27   ← 本来就没内容
    解析得到            42
    **有内容却读不到   151**  ← 其中 138 份就是「没有粗体标题的纯文本」
    整节空               3

**68% 的内容卡在解析这一层。** 而这一节正是「这个岗是真是假」的落点 ——
蓄水池、匿名雇主、平台字段自相矛盾都写在这里，用户一条都看不见。

改完：**193 份 / 251 条**（余下 30 份是写了「无」或整节空，本来就不该上屏）。

## 显示层跟着改了一处

`<strong>{q.title}</strong>：{q.detail}` 遇到空标题会在行首吊一个冒号 ——
和隔壁「缺口」那条注释记的「xx —— 。」是同一族残句。`key={q.title}` 同理，
一堆空标题会撞成同一个 key。
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import export_web_data as ex  # noqa: E402

JR = (ROOT / "web" / "src" / "components"
      / "JobReadout.tsx").read_text(encoding="utf-8")
EVAL = (ROOT / "workflows" / "reference"
        / "04-job-evaluation.md").read_text(encoding="utf-8")


def parse(body: str):
    return ex.parse_quality("## 待核实的信息\n" + body + "\n\n## 下一节\n")


class APlainBulletCounts(unittest.TestCase):
    def test_it_is_read(self):
        got = parse("- 融资阶段字段写「其他」，实际轮次不明。")
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["title"], "")
        self.assertIn("融资阶段字段写", got[0]["detail"])

    def test_the_titled_shape_still_works(self):
        got = parse("- **强度信号全缺**：JD 未提任何工作制信息。")
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["title"], "强度信号全缺")
        self.assertIn("JD 未提任何工作制信息", got[0]["detail"])

    def test_bold_followed_by_a_comma_is_not_a_title(self):
        """`- **公司实名可核实**，但本轮没做核查` —— 那个粗体是句中强调。
        硬拆成「标题：正文」会把一句话腰斩。"""
        got = parse("- **公司实名可核实（甲公司）**，但本轮批量没做独立核查。")
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["title"], "")
        self.assertIn("但本轮批量没做独立核查", got[0]["detail"])

    def test_a_bare_none_is_skipped(self):
        """写「无」是照规格办事，不该在面板上占一行。"""
        for body in ("- 无", "- 无。", "- —", "- 不适用"):
            with self.subTest(body=body):
                self.assertEqual(parse(body), [])

    def test_an_empty_section_yields_nothing(self):
        self.assertEqual(parse(""), [])

    def test_mixed_shapes_all_land(self):
        got = parse("- 纯文本一条\n"
                    "- **有标题**：带正文\n"
                    "- 无\n"
                    "- **强调**，接着说")
        self.assertEqual(len(got), 3)
        self.assertEqual([g["title"] for g in got], ["", "有标题", ""])

    def test_continuation_lines_still_attach(self):
        got = parse("- 公司实名可核实，但本轮批量没做独立的公司事实核查——\n"
                    "  发开场白前建议自己查一条公司近况。")
        self.assertEqual(len(got), 1)
        self.assertIn("发开场白前建议自己查一条", got[0]["detail"])

    def test_a_blank_line_breaks_the_continuation(self):
        got = parse("- 第一条\n\n这是散文，不该被接到上一条上")
        self.assertEqual(len(got), 1)
        self.assertNotIn("这是散文", got[0]["detail"])

    def test_the_section_heading_is_still_flexible(self):
        """「信息质量」是内部词，AI 守规则会写成「待核实的信息」。"""
        for h in ("## 信息质量", "## 待核实的信息", "### 职位真伪信号",
                  "## 存疑的地方"):
            with self.subTest(h=h):
                got = ex.parse_quality(h + "\n- 一条\n\n## 下一节\n")
                self.assertEqual(len(got), 1, f"{h} 认不出来")

    def test_it_stops_at_the_next_heading(self):
        got = ex.parse_quality("## 待核实的信息\n- 一条\n\n## 建议\n- 不该算进来\n")
        self.assertEqual(len(got), 1)


class TheSpecReallySaysPlain(unittest.TestCase):
    def test_the_template_line_is_a_bare_bullet(self):
        section = re.split(r"(?m)^### ", EVAL.split("### 职位真伪信号\n", 1)[1])[0]
        line = re.sub(r"(?s)<!--.*?-->", "", section).strip()
        self.assertRegex(line, r"^- \.\.\.")
        self.assertNotIn("**", line)
        self.assertRegex(line, r"没有|未发现|无信号")
        self.assertIn("「无」", line)
        prefix = line.split("...")[0]
        self.assertEqual(parse(prefix + "无"), [])
        self.assertEqual(parse(prefix + "岗位长期未撤"), [dict(title="", detail="岗位长期未撤")])

    def test_plain_and_emphasized_notes_are_lossless_and_distinct(self):
        notes = ["匿名雇主", "平台字段冲突", "未核实公司"]
        for style in ("{}", "**{}**，待核实"):
            body = "\n".join("- " + style.format(n) for n in notes)
            self.assertEqual(parse(body), [dict(title="", detail=style.format(n).replace("**", ""))
                                           for n in notes])


class ThePanelRendersATitlelessNote(unittest.TestCase):
    def _seg(self) -> str:
        i = JR.index('<ul className="quality-list">')
        return JR[i:JR.index("</ul>", i)]

    def test_no_dangling_colon(self):
        seg = self._seg()
        self.assertIn("q.title ? (", seg, "空标题仍然会吊一个冒号")

    def test_the_titled_branch_survives(self):
        self.assertIn("<strong>{q.title}</strong>：{q.detail}", self._seg())

    def test_the_titleless_branch_shows_the_detail(self):
        """**只看 `) : (` 之后那一支。** `q.detail` 在有标题那一支里也出现，
        从三元开头切会被它满足 —— 把 else 换成 `null` 照样绿（变异实测）。"""
        seg = self._seg()
        i = seg.index(") : (")
        self.assertIn("q.detail", seg[i:], "空标题那一支什么都不显示")

    def test_the_key_no_longer_collides(self):
        seg = self._seg()
        self.assertNotIn("key={q.title}", seg, "一堆空标题会撞成同一个 key")
        self.assertIn("key={`${i}-${q.title}`}", seg)

    def test_the_footnote_survives(self):
        """「不算进分数」那句是这一栏的定性，不能被这次改动带掉。"""
        self.assertRegex(JR, r"(?:未核实|没核实)[^。]*?(?:不扣分|不减分|不降低分数)")


if __name__ == "__main__":
    unittest.main()
