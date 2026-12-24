# -*- coding: utf-8 -*-
"""附件改名这条规矩，跟「有没有文件要交出去」走，不跟渠道走。

`resume.pdf` 是落盘用的名字。HR 一天下几十个附件，收件箱里躺着一堆同名文件；
不少网申系统还直接拿文件名做展示。国内的写法是 `<姓名>-<岗位>-简历.pdf`。

**规则原来只挂在渠道 2（邮件）底下** —— 而实测活动用户 2026-08-22：

    236 份产出里提到改名的        8 份（3%）
    归档里 17 份 PDF，叫 resume.pdf 的  15 份

他 85 个投递**全是平台投递，一封邮件都没有** —— 规则在，只是长在了一条他从不走
的渠道上。而网申表单要传附件、聊天框里也能发文件，对面看到的就是那个名字。

判据改成「这一次有没有文件要交出去」。**没有就删掉那一行** —— 留一条用不上的
提醒，下次真用得上时他也不会看了。
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TPL = (ROOT / "workflows" / "reference"
       / "06-outreach-templates.md").read_text(encoding="utf-8")


def _general() -> str:
    from tests._rule_sections import raw_section
    return raw_section(TPL, r"resume\.pdf", "网申", "聊天", "## 自检", depth=2)


class TheRuleIsChannelAgnostic(unittest.TestCase):
    def test_it_lives_in_the_general_requirements(self):
        """挂在某一个渠道底下，就只有走那条渠道的人看得到。"""
        self.assertRegex(_general(), r"文件.{0,12}(?:离开|外发|交出|发送).{0,12}改.{0,2}名")
        self.assertLess(TPL.index(_general()), TPL.index("### 主动联系"))

    def test_the_trigger_is_the_file_not_the_channel(self):
        seg = _general()
        for w in ("网申", "聊天"):
            with self.subTest(w=w):
                self.assertIn(w, seg, f"没把「{w}」这种传文件的场景算进来")

    def test_it_still_forbids_putting_it_in_the_message(self):
        """这句是给用户的操作备注 —— 写进话术小节就会被整段粘给对方。"""
        self.assertRegex(_general(), r"(?:只|仅).{0,8}`## 自检`")
        self.assertRegex(_general(), r"源文件|原路径")

    def test_the_measurement_is_recorded(self):
        """确认改名规范写明了自检要求。"""
        self.assertIn("自检", _general())


class TheSelfCheckLineAdaptsToTheCase(unittest.TestCase):
    def test_the_line_no_longer_says_email_only(self):
        from tests._rule_sections import outreach_check
        rule = outreach_check(TPL)
        self.assertRegex(rule, r"(?:有|需).{0,4}文件.{0,40}改名")
        for channel in ("邮件", "网申", "聊天"):
            self.assertIn(channel, rule)
        self.assertNotRegex(rule, r"(?:仅|只在|发)邮件前.{0,6}改名")
        self.assertRegex(rule, r"resume\.pdf.*<姓名>-<岗位>-简历\.pdf")

    def test_it_says_to_drop_the_line_when_unused(self):
        from tests._rule_sections import outreach_check
        self.assertRegex(outreach_check(TPL), r"(?:没有|无|不交).{0,5}文件.{0,12}(?:删|省略|去掉)")

    def test_the_target_name_shape_is_unchanged(self):
        """`<姓名>-<岗位>-简历.pdf` 是国内的写法，别在改判据时顺手改掉它。"""
        self.assertIn("<姓名>-<岗位>-简历.pdf", TPL)


if __name__ == "__main__":
    unittest.main()
