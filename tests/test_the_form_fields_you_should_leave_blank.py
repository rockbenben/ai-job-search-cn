# -*- coding: utf-8 -*-
"""在线简历的核对表逐项走了七条，唯独没提平台**预置**的那几个个人信息格子。

`job-resume.md` 2.6 是「HR 主动搜的是在线简历」那一节，它逐项列了要看什么：
刷新时间、公开范围、求职状态、期望岗位/城市、期望薪资、简历完整度、屏蔽现任
公司、和 PDF 对不对得上。**七条里没有一条说「哪些格子别填」。**

而国内平台的在线简历表单**预置**了身份证号、婚姻/生育状况、民族、籍贯、
政治面貌这些字段 —— 摆在那儿，很多人顺手填满。而在线简历是**付费企业账号
可以批量下载**的。

## 这条不是一刀切，分三档

一刀切会错：体制内、国企、校招的网申表单常把政治面貌列为**必填**，而那一档是
形式审查，缺项直接不过（`job-apply.md` 渠道 3 那节的原话是「看证不看文采」）。
所以判据是**按这次投的是哪一类**：

- **永远别填**：身份证号 —— 录用前没有任何用途（背调、入职才要，且走 HR 正式
  渠道），纯风险，且收不回来。
- **别主动填**：婚姻 / 生育状况 —— 法律上不该拿它筛人，实际会；主动写等于替
  对方省了这一步。
- **看对方要不要**：民族 / 籍贯 / 政治面貌。

## 这是预防，不是修事故

实测活动用户 2026-08-24：他的简历与资料里这五项**一个都没有**。写这条是因为
风险落点很明确 —— 表单预置、逐项引导、下载不可逆，而核对表恰好走到那一屏。
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOC = (ROOT / "workflows" / "job-resume.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*>\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


def online():
    from tests.test_the_inbound_half_is_covered import online_section
    return online_section(DOC)


def row():
    item, = [s for s in online().splitlines()
             if s.startswith("|") and "身份证号" in s and "政治面貌" in s]
    return flat(item)


class TheRowExists(unittest.TestCase):
    def test_bulk_download_and_export_are_in_scope(self):
        self.assertRegex(row(), r"付费企业[^。]*批量下载")
        self.assertRegex(row(), r"同[^。]*导出[^。]*PDF[^。]*(?:成立|适用)")

    def test_three_distinct_field_policies(self):
        s = row()
        self.assertRegex(s, r"(?:永远别填|禁止填写|绝不填)[^。]*身份证号[^。]*。[^。]*录用之前[^。]*没有[^。]*用途")
        self.assertRegex(s, r"(?:别|不)主动填[^。]*婚姻[^。]*生育")
        self.assertRegex(s, r"主动写[^。]*对方[^。]*省[^。]*留空不违规")
        self.assertRegex(s, r"(?:看对方|按要求)[^。]*民族[^。]*籍贯[^。]*政治面貌")
        self.assertRegex(s, r"体制内[^。]*国企[^。]*校招[^。]*政治面貌[^。]*必填")
        self.assertRegex(s, r"按[^。]*类[^。]*决定[^。]*(?:别|不)一刀切")


class TheRestOfTheChecklistSurvives(unittest.TestCase):
    def test_online_table_and_read_only_policy(self):
        seg = online()
        headers = [line.split("|")[1].strip() for line in seg.splitlines() if line.startswith("|")]
        for key in ("最近刷新", "简历公开范围", "求职状态", "期望岗位", "期望城市",
                    "期望薪资", "简历完整度", "屏蔽现任公司", "在线简历和 PDF"):
            self.assertTrue(any(key in title for title in headers), key)
        self.assertRegex(seg, r"(?:不要动|禁止修改)[^。]*设置")
        self.assertRegex(seg, r"没有[^。]*工具[^。]*改")
        self.assertRegex(seg, r"(?:如实|明确)[^。]*没查")


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """有语料时验一次：这条是预防 —— 真出现了就不该再叫预防。"""

    FIELDS = ("身份证", "婚姻", "民族", "籍贯", "政治面貌")

    def _files(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        u = p.read_text(encoding="utf-8").strip()
        d = ROOT / "users" / u
        out = list((d / "resume").glob("*.typ")) if (d / "resume").is_dir() else []
        if not out:
            self.skipTest("没有简历源文件")
        return out

    def test_the_resume_source_carries_none_of_them(self):
        hit = []
        for f in self._files():
            txt = f.read_text(encoding="utf-8", errors="replace")
            hit += [(f.name, w) for w in self.FIELDS if w in txt]
        self.assertEqual(hit, [],
                         f"简历源文件里出现了这些字段：{hit} —— "
                         f"那这条就不是预防了，去 2.6 那一行按分档处理")


if __name__ == "__main__":
    unittest.main()
