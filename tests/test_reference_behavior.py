"""用合成输入验证共享参考资料对应的生产入口。"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import _cli
import audit_pipeline as audit
import export_web_data as web
import scoring
import validate_evaluations as validation


def exclusion_errors(rule, quote, profile, posting):
    entry = {"rank_breakdown": {"硬性条件": {"候选人明确排除": "FAIL"},
             "排除依据": {"个人条件": rule, "职位原文": quote}}}
    return validation.exclusion_errors(entry, profile, {"description": posting})


def dimensions(**scores):
    return {name: scores.get(name, 70) for name in scoring.DIM_WEIGHTS}


class ReferenceBehavior(unittest.TestCase):
    def test_bad_evidence_is_not_a_valid_exclusion(self):
        for profile, jd in [("", "须驻场"), ("拒绝驻场", ""), ("拒绝加班", "须驻场")]:
            with self.subTest(profile=profile, jd=jd):
                self.assertTrue(exclusion_errors("拒绝驻场", "须驻场", profile, jd))
        self.assertFalse(exclusion_errors("拒绝驻场", "须驻场", "拒绝驻场", "须驻场"))

    def test_unscored_pay_never_changes_skill_ceiling(self):
        for salary in (None, 100):
            row = dimensions(技能与经验=55, 薪资与职级=salary, 强度与公司性质=90, 发展与风险=100)
            total = scoring.composite(row)
            self.assertGreaterEqual(total, 75)
            self.assertEqual(scoring.verdict_of(total, 55), "可以考虑")

    def test_ask_before_is_readable_outside_audit(self):
        text = "### 投前必问\n- 工作地点在哪个区？\n### 建议\n- 核对通勤"
        self.assertEqual(web.parse_ask_before(text), ["工作地点在哪个区？"])
        self.assertEqual(web.parse_ask_before(text.replace("工作地点在哪个区？", "无")), [])
