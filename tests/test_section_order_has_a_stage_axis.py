# -*- coding: utf-8 -*-
"""章节顺序要按**行业**调，也要按**他在职业的哪一段**调。

`05-cv-templates.md` 的基线顺序把「教育背景」放在第 6 位 —— 对有若干年经验的人
是对的，**对应届生是反的**：校招里学校与专业是第一道筛，而这批人的「工作经历」
通常只有一段实习、「项目经历」是课程作业。把最强的信号压在第 6 行，
等于让 HR 先读两段最弱的。

原来那一节写着「基线顺序本身不是普适的」，然后列了两处调整 ——
**两处都在行业轴上**（项目经历的叫法、执业资格前置）。阶段这一轴整个没有。

> 而同一份文件的「页数」那一节**已经点到应届生**（「一段实习 + 课程项目……
> 压不满 2 页就写 1 页」）—— 知道有这类用户，却只在长度上照顾了，顺序上没有。
> **一条规则只写在一个维度上，另一个维度照样会错。**
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CV = (ROOT / "workflows" / "reference"
      / "05-cv-templates.md").read_text(encoding="utf-8")


def _order_section():
    block, = [s for s in re.split(r"(?m)^#{2,3} ", CV)
              if "应届生" in s and "执业资格" in s and "工作经历" in s]
    return block.replace("*", "")


class TheStageAxisExists(unittest.TestCase):
    def test_campus_education_precedes_experience_and_is_expanded(self):
        seg = _order_section()
        self.assertRegex(seg, r"应届生[^。]*教育背景[^。]*工作经历[^。]*之前")
        self.assertRegex(seg, r"行业[^。]*(?:阶段|职业的哪一段)")
        self.assertRegex(seg, r"教育背景[^。]*(?:GPA|专业课)")

    def test_number_of_adjustments_matches_examples(self):
        seg = _order_section()
        cases = re.findall(r"(?m)^- (.+)", seg)
        for label in ("项目经历", "执业资格", "应届生"):
            self.assertTrue(any(label in item for item in cases))
        self.assertEqual(len(cases), 3)
        total, = re.findall(r"(?<![前第])([一二两三四五六七八九十\d]+)处", seg.partition("- ")[0])
        self.assertIn(total, ("三", str(len(cases))))


class TheBaselineIsStillTheBaseline(unittest.TestCase):
    def test_default_order_and_individual_adjustments(self):
        rows = re.findall(r"(?m)^\d+\.\s*(基本信息|求职意向|个人优势|工作经历|项目经历|教育背景|技能与证书)", CV)
        self.assertEqual(rows, ["基本信息", "求职意向", "个人优势", "工作经历", "项目经历", "教育背景", "技能与证书"])
        self.assertRegex(CV, r"(?m)^6\.\s*教育背景")
        self.assertRegex(_order_section(), r"(?:不许|不得|禁止)[^。]*每个岗[^。]*重排")
        self.assertRegex(CV, r"(?:不提供|不设|禁止)[^。]*行业清单")


if __name__ == "__main__":
    unittest.main()
