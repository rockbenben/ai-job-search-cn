"""相关行业或高薪不能把无法承担主要职责的岗位抬成可投档。"""
import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import scoring
import audit_pipeline as audit
import writeback


class RoleFitCeiling(unittest.TestCase):
    def test_professional_evidence_is_a_separate_action_ceiling(self):
        for professional, expected in ((20, "不建议"), (39, "不建议"), (40, "可以考虑"),
                                       (59, "可以考虑"), (60, "值得投"), (79, "值得投"),
                                       (80, "强匹配")):
            with self.subTest(professional=professional):
                self.assertEqual(scoring.verdict_of(95, 90, professional=professional), expected)
                self.assertEqual(writeback.cap_for(90, professional=professional), expected)
        self.assertEqual(scoring.verdict_of(58, 82, professional=90), "可以考虑")
        self.assertEqual(scoring.verdict_of(80, 55, professional=90), "可以考虑")
        self.assertEqual(scoring.verdict_of(80, 85), "强匹配")

    def test_legacy_numeric_score_retained_but_not_the_action(self):
        breakdown = {"四维": "专业能力20×0.6+业务域80×0.4", "技能与经验": 44,
                     "强度与公司性质": 50, "发展与风险": 70}
        dims, score, verdict = scoring.calculated_score({"salary": "100-150k"}, breakdown,
                                                        45, (72,96), coarse=True)
        self.assertEqual(dims["技能与经验"], 44)
        self.assertGreater(score, 45)
        self.assertEqual(verdict, "不建议")
        self.assertTrue(audit.check_verdict_matches_its_score({"fixture": {
            "title": "编码工程师", "rank_score": score, "rank_verdict": "粗筛：可以考虑",
            "rank_breakdown": breakdown}}, {}))

    def test_missing_or_conflicting_professional_score_is_not_guessed(self):
        self.assertIsNone(scoring.professional_of({"技能与经验": 70}))
        self.assertIsNone(scoring.professional_of({"专业能力": 90, "业务领域": 70,
                                                    "四维": "专业能力20×0.6+业务域80×0.4"}))
        self.assertEqual(scoring.professional_of({"专业能力": 60, "业务领域": 70}), 60)
        self.assertEqual(scoring.professional_of({"四维": "专业能力35 · 行业经验65"}), 35)

    def test_explicit_evidence_review_is_not_promoted_by_later_arithmetic(self):
        breakdown = {"四维": "专业能力90×0.6+业务域90×0.4", "技能与经验": 90,
                     "强度与公司性质": 85, "发展与风险": 85,
                     "复核行动上限": "可以考虑", "复核依据": "是否承担独立工程评测未知"}
        _, score, verdict = scoring.calculated_score({"salary": "100-150k"}, breakdown, 45, (72,96), coarse=True)
        self.assertGreaterEqual(score, 75)
        self.assertEqual(verdict, "可以考虑")
        self.assertIsNone(scoring.review_ceiling_of({"复核行动上限": "不建议"}))
        breakdown["复核行动上限"] = "不建议"
        self.assertEqual(scoring.calculated_score({"salary": "100-150k"}, breakdown, 45, (72,96), coarse=True)[2], "不建议")

    def test_optional_industry_does_not_double_penalize_transferable_duties(self):
        self.assertEqual(scoring.verdict_of(66, 59, professional=72), "可以考虑")
        self.assertEqual(scoring.verdict_of(66, 59, professional=72, industry_optional=True), "值得投")
        self.assertEqual(scoring.verdict_of(66, 59, professional=35, industry_optional=True), "不建议")
        self.assertEqual(scoring.verdict_of(66, 59, professional=72, industry_optional=True, review_ceiling="可以考虑"), "可以考虑")
        self.assertEqual(scoring.verdict_of(66, 59, industry_optional=True), "可以考虑")
        self.assertEqual(writeback.cap_for(59, professional=72, industry_optional=True), "值得投")
        self.assertFalse(scoring.industry_optional_of({"行业非必需证据": ""}))
        from validate_evaluations import rank_errors
        quote = "教育科技经验是加分项"
        entry = {"status": "ranked", "rank_score": 66, "rank_verdict": "值得投",
                 "rank_breakdown": {"行业非必需证据": quote}}
        detail = {"description": "负责工作流产品设计。" * 12 + quote}
        self.assertFalse(rank_errors(entry, detail))
        self.assertTrue(rank_errors(entry, {"description": "负责工作流产品设计。" * 12}))
        self.assertTrue(rank_errors(entry, {**detail, "partial": True}))
