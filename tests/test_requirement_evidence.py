import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import requirement_evidence as evidence
import validate_evaluations as validation


class RequirementEvidence(unittest.TestCase):
    def test_intersecting_range_is_not_agreement(self):
        self.assertEqual(evidence.conflicts({"workYears":"3-5年"}, "岗位要求：5年以上工作经验。"),
                         [{"field":"工作年限", "card":"3-5年", "body":"5年以上工作经验"}])
        self.assertEqual(evidence.conflicts({"workYears":"3-5年"}, "工作经验：3年以上。"), [])
        self.assertEqual(evidence.conflicts({"workYears":"3-5年"}, "工作经验：5年以上。"),
                         [{"field":"工作年限", "card":"3-5年", "body":"工作经验：5年以上"}])

    def test_optional_and_subordinate_clauses_are_not_hard_conflicts(self):
        for jd in ("5年以上行业经验者优先。", "5年以上工作经验，优先。", "其中5年以上行业经验。",
                   "加分项：\n5年以上行业经验。", "服务产品生命周期5年以上。"):
            self.assertEqual(evidence.conflicts({"workYears":"3-5年"}, jd), [], jd)
        self.assertEqual(evidence.conflicts({"workYears":"3-5年"}, "任职要求：3年以上工作经验。\n加分项：\n5年以上行业经验。"), [])

    def test_numbered_headings_reset_optional_section(self):
        jd = "二、加分项：\n5年以上行业经验。\n3. 任职要求：\n硕士及以上学历。"
        self.assertEqual(evidence.conflicts({"workYears": "3-5年", "eduLevel": "本科"}, jd),
                         [{"field": "学历", "card": "本科", "body": "硕士及以上"}])

    def test_degree_conflict_records_exact_body(self):
        self.assertEqual(evidence.conflicts({"eduLevel":"本科"}, "任职要求：硕士及以上学历。"),
                         [{"field":"学历", "card":"本科", "body":"硕士及以上"}])
        self.assertEqual(evidence.conflicts({"eduLevel":"本科"}, "本科及以上，硕士优先。"), [])

    def test_new_rank_keeps_score_but_holds_action(self):
        card = {"status":"new","url":"https://example.test/job","title":"AI产品经理","workYears":"3-5年","salary":"100-150k"}
        record = dict(card, status="ranked", rank_date="2026-12-24", rank_score=85, rank_verdict="粗筛：强匹配", rank_breakdown={
            "来源":"粗筛", "技能与经验":90,"专业能力":90,"业务领域":90,"强度与公司性质":85,"发展与风险":85})
        detail = {"description":"岗位要求：5年以上工作经验。" + "负责产品规划与需求分析。"*10}
        job = validation.prepare_rank(card,record,45,(72,96),detail=detail)
        self.assertGreaterEqual(job["rank_score"],75)
        self.assertEqual(job["rank_verdict"],"粗筛：可以考虑")
        self.assertIn("5年以上工作经验",job["rank_breakdown"]["复核依据"])
        self.assertFalse(validation.rank_errors(job,detail))
        job["rank_verdict"]="粗筛：强匹配"
        self.assertTrue(any("要求不一致" in e for e in validation.rank_errors(job,detail)))
