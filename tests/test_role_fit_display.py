"""A role fit is evidence-qualified professional match, never a compensation-weighted score."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import export_web_data as web


class RoleFitDisplay(unittest.TestCase):
    def setup_entry(self, professional=72, domain=20):
        self.entry = {"rank_score": 66, "rank_breakdown": {"四维": f"专业能力{professional}×0.6+业务域{domain}×0.4"}}
        self.detail = {"description": "职位正文\n" + "负责产品规划、需求分析、用户验证和持续迭代。" * 8}

    def test_fit_independent_of_overall_score_and_industry(self):
        self.setup_entry()
        self.assertEqual(web.role_fit(self.entry, self.detail, 66),
                         {"status": "good", "evidence": "complete", "professional": 72, "domain": 20})
        self.setup_entry(26, 95)
        self.assertEqual(web.role_fit(self.entry, self.detail)["status"], "mismatch")

    def test_missing_partial_or_inconsistent_evidence_is_uncertain(self):
        self.setup_entry()
        for detail in ({}, {**self.detail, "partial": True}):
            out = web.role_fit(self.entry, detail)
            self.assertEqual(out["status"], "uncertain")
            self.assertNotIn("professional", out)
        self.assertEqual(web.role_fit(self.entry, self.detail, 67)["status"], "uncertain")
        self.entry["rank_breakdown"]["专业能力"] = 30
        self.assertEqual(web.role_fit(self.entry, self.detail)["status"], "uncertain")

    def test_verified_review_overrides_stale_professional_rating(self):
        self.setup_entry(88, 70)
        b = self.entry["rank_breakdown"]
        b.update({"职责复核": "不匹配", "复核依据": "岗位要求独立编程，无该能力"})
        out = web.role_fit(self.entry, self.detail)
        self.assertEqual(out["status"], "mismatch")
        self.assertNotIn("professional", out)
        b["职责复核"] = "待核"
        self.assertEqual(web.role_fit(self.entry, self.detail)["status"], "uncertain")

    def test_action_display_does_not_change_persisted_verdict(self):
        self.assertEqual(web.action_label("粗筛：值得投"), "建议投递")
        self.assertEqual(web.action_label("强匹配"), "优先投递")
        self.assertEqual(web.action_label("可以考虑"), "先核实")
        self.assertTrue(web.is_strong("值得投"))
        self.assertFalse(web.is_strong("可以考虑"))

    def test_duplicate_requires_same_actual_url_and_complete_description(self):
        self.setup_entry()
        a = dict(id="a", url="https://x/same", title="产品", salary="10-20k", materials={"greeting":"a"}, annual={"low": 12})
        b = dict(id="b", url="https://x/same", title="产品 20-30K", salary="20-30k", annual={"low": 24})
        c = dict(id="c", url="https://x/same", title="技术", salary="20-30k")
        d = dict(id="d", url="https://x/other", title="产品", salary="10-20k")
        e = dict(id="e", url="https://x/same", title="产品 20-30K", salary="20-30k")
        exact = {"a": self.detail, "b": self.detail, "c": {"description": "完全不同职责" * 20},
                 "d": self.detail, "e": {**self.detail, "partial": True}}
        self.assertEqual(web.merge_same_source_rows([a,b,c,d,e], exact), 1)
        self.assertEqual(a["dupOf"], "b")
        self.assertTrue(b["sourceSalaryConflict"])
        for j in (c,d,e): self.assertNotIn("dupOf", j)

    def test_same_source_merge_reparents_existing_aliases_not_chain(self):
        self.setup_entry()
        a = dict(id="a", url="https://x/same", title="原主贴", annual={"low": 12}, duplicates=[{"url":"https://x/c"}])
        b = dict(id="b", url="https://x/same", title="新主贴", annual={"low": 24})
        c = dict(id="c", url="https://x/c", title="另一刊登", dupOf="a")
        self.assertEqual(web.merge_same_source_rows([a,b,c], {"a":self.detail,"b":self.detail,"c":self.detail}), 1)
        self.assertEqual(a["dupOf"], "b")
        self.assertEqual(c["dupOf"], "b")
        self.assertEqual(len(b["duplicates"]), 2)

    def test_same_source_only_ignores_narrow_recruiter_footer(self):
        self.setup_entry()
        base = self.detail["description"]
        a = dict(id="a", url="https://x/same", title="产品")
        b = dict(id="b", url="https://x/same", title="产品 20-30K")
        c = dict(id="c", url="https://x/same", title="产品另有要求")
        docs = {"a": self.detail, "b": {"description": base+" 张三 刚刚活跃 示例公司 · HR"},
                "c": {"description": base+" 必须熟练开发后端系统"}}
        self.assertEqual(web.merge_same_source_rows([a,b,c], docs), 1)
        self.assertEqual(b["dupOf"], "a")
        self.assertNotIn("dupOf", c)
