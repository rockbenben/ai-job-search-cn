"""硬门的证据规则：一票否决是最贵的判断，证据标准必须最高。

## 为什么单独钉这一组

这些规则是用 8 个错判换来的：一轮粗筛判了 26 个「硬门 FAIL」，复核 JD 原文后
31% 是错的——专业不符被当成硬门、「中英文沟通能力」模板话被判成英语 FAIL、
列表页字段说「硕士」而 JD 正文写「本科及以上」。被否掉的岗连分都不打、直接出局，
错误完全静默。

规则都写进了 `04-job-evaluation.md`，但那几节没有测试盯着——文档规则的宿命是
在某次「精简」里被删掉。评分那侧的教训（判词天花板、薪资平台化）已有
`test_verdict_cap.py`；这里补硬门这一侧。
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRAMEWORK = ROOT / "workflows" / "reference" / "04-job-evaluation.md"


def text() -> str:
    return FRAMEWORK.read_text(encoding="utf-8")


class JudgmentAllocationIsStated(unittest.TestCase):
    """确定的交给规则，拿不准的交给判断——这是用户定的工具姿态。"""

    def test_the_three_tiers_exist(self):
        t = text()
        from tests._batch_rules import section
        rule = section(t, "确凿", "拿不准", "未知", "问用户")
        self.assertRegex(rule, r"证据确凿[^。]*判 FAIL")
        self.assertRegex(rule, r"拿不准[^。]*不许 FAIL")
        self.assertRegex(rule, r"没记录[^。]*未知[^。]*问用户[^。]*不[^。]*没有")
        self.assertRegex(rule, r"仍拿不准[^。]*FLAG")

    def test_failure_requires_card_or_detail_evidence(self):
        from tests.test_reference_behavior import audit
        for gate, field, value in (("工作年限", "workYears", "5年"), ("学历与院校", "eduLevel", "本科")):
            job = {"rank_verdict": f"硬门 FAIL ({gate})", "title": "设计", "url": "https://example.org/a"}
            self.assertTrue(audit._unfounded_gate_fails({"a": job}, {}))
            self.assertFalse(audit._unfounded_gate_fails({"a": dict(job, **{field: value})}, {}))


class MajorMismatchIsNotAGate(unittest.TestCase):
    def test_generic_major_lists_are_not_disqualifying(self):
        from tests._batch_rules import section
        rule = section(text(), "相关专业", "院校层次", "风险")
        self.assertRegex(rule, "相关专业[^。]*不在其中")
        self.assertRegex(rule, "相关专业[^。]*(?:模板|套话|通用)")


class LanguageGateNeedsExplicitWording(unittest.TestCase):
    def test_explicit_and_soft_requirements_have_distinct_verdicts(self):
        for phrase, result in (("可作为工作语言", "FAIL"), ("英语良好", "FLAG"), ("中英文沟通能力", "FLAG")):
            self.assertRegex(text().replace("*", ""), rf"{phrase}[^|\n]*\|\s*{result}")


class JdTextBeatsListingFields(unittest.TestCase):
    def test_prescreen_judgments_must_be_checked_or_marked(self):
        from tests._batch_rules import section
        rule = section(text(), "eduLevel", "预筛", "rank_breakdown.来源")
        self.assertRegex(rule, r"以正文为准[^。]*字段[^。]*预筛")
        self.assertRegex(rule, r"抓到 JD[^。]*复核")
        self.assertRegex(rule, r"未经 JD 正文复核|未(?:经)?复核[^。]*正文")


if __name__ == "__main__":
    unittest.main()
