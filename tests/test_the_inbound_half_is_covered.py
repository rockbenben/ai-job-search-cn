# -*- coding: utf-8 -*-
"""求职有两个方向，工具原来只有一个。

`/job-resume` 的开头自己列了一张表：流程里四处碰简历，没有一处审它的内容。
补上 `/job-resume` 之后，那四处加这一处审的**仍然全是同一份 PDF** ——
而那份 PDF 只有在你投出去之后才有人看。

国内主流平台上 HR 有很大一部分工作是反过来的：**在简历库里搜，主动联系人**。
那条路的入口是**在线简历**，和 `resume/main.typ` 是两个东西。一个投了 85 个、
一个回音都没有的人，问题可能是他在搜索结果里压根不出现 —— 而只审 `.typ`
永远查不出来（2026-08-22 通读时发现：全仓 `在线简历` 只作为「要和 PDF 保持
一致的另一份文本」出现过，从没当成一条渠道）。

这里钉住那一整条路还在，以及它的两条降级路径都还在 —— 后者更容易掉：
这一节里没有一项是工具能改的，全在平台的登录态后面，很容易被写成一段
「建议你去检查一下」的空话。
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESUME = (ROOT / "workflows" / "job-resume.md").read_text(encoding="utf-8")


def online_section(doc):
    section, = [s for s in re.split(r"(?m)^#{2,3} ", doc)
                if "在线简历" in s and "公开范围" in s and "/job-refresh" in s]
    return section.replace("*", "")


class TheInboundHalfIsCovered(unittest.TestCase):
    def test_online_audit_belongs_to_the_six_checks(self):
        audit, = [s for s in re.split(r"(?m)^## ", RESUME) if "公开范围" in s and "/job-refresh" in s]
        self.assertEqual(len(re.findall(r"(?m)^### ", audit)), 6)
        self.assertRegex(audit.splitlines()[0], r"(?:六|6)\s*项检查")
        self.assertIn("在线简历", online_section(audit))

    def test_locator_never_reads_other_sections(self):
        block = "### 平台核对\n在线简历 公开范围 /job-refresh\n"
        self.assertNotIn("必须改", online_section(block + "## 报告\n必须改"))
        with self.assertRaises(ValueError):
            online_section(block.replace("公开范围", "") + "### 后续\n公开范围")

    def test_it_says_which_direction_it_covers(self):
        """要说清这一节管的是**反方向**，否则读者以为又在说那份 PDF。"""
        self.assertRegex(self._section(), r"简历库里搜|主动搜|搜简历")

    def test_the_settings_that_make_you_invisible_are_named(self):
        """具体是哪几项。少一项，用户就在那一项上一直看不见自己。"""
        for item, why in (
                ("公开范围", "设成仅投递可见就永远搜不到，投多少都补不回来"),
                ("求职状态", "国内很多 HR 直接按这一项筛"),
                ("刷新", "搜索结果基本按最近活跃排"),
                ("屏蔽现任公司", "在职的人不开这个，现公司能搜到你")):
            with self.subTest(item=item):
                self.assertIn(item, self._section(), f"漏了「{item}」：{why}")

    @staticmethod
    def _section():
        return online_section(RESUME)

    def test_both_degradation_paths_are_written(self):
        seg = self._section()
        self.assertRegex(seg, r"有浏览器[^。]*只读[^。]*实际取值")
        self.assertRegex(seg, r"(?:没有|缺少|无)浏览器[^。]*表[^。]*(?:自己|自行)")
        self.assertRegex(seg, r"不(?:要|得)?动[^。]*设置")
        self.assertNotRegex(seg, r"(?:直接|自动|代为)修改设置")

    def test_it_does_not_pretend_to_have_checked(self):
        """查不了的要如实说没查。「没查」和「查过没有」是两件事。"""
        seg = self._section()
        self.assertIn("没查", seg, "没接上「没查的」那一节的规矩")

    def test_the_findings_have_somewhere_to_go(self):
        """光列清单不够 —— 命中的问题要按代价进报告，否则读完就散了。"""
        seg = self._section()
        self.assertRegex(seg, r"必须改", "命中的问题没有归口到报告里")


if __name__ == "__main__":
    unittest.main()
