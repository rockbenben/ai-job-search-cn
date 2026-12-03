import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import auto_progress
from build_dashboard import outreach_fields, parse_evaluation, resolve_score
from export_web_data import evaluation_saved
import jd_store
import score
import scoring
import validate_evaluations as validation
from validate_evaluations import exclusion_errors


class LogicOptimizationTests(unittest.TestCase):
    def test_unknown_pay_redistributes_weights_and_keeps_adjustment(self):
        dims = {"技能与经验": 60, "薪资与职级": None,
                "强度与公司性质": 50, "发展与风险": 70}
        self.assertEqual(scoring.composite(dims, {"专业减分": -5}), 56)

    def test_note_uses_months_from_salary_string(self):
        note = scoring.pay_note({"salary": "35-40k·15薪", "salaryMonths": 12}, 45, (72, 96))
        self.assertIn("15薪", note)
        self.assertNotIn("没写几薪", note)
        self.assertIn("52.5-60", note)

    def test_invalid_months_are_explained_as_assumed(self):
        note = scoring.pay_note({"salary": "35-40k·25薪", "salaryMonths": 25}, 45, (72, 96))
        self.assertIn("按 12 薪", note)
        self.assertNotIn("×25薪", note)

    def test_deep_document_can_clear_and_restore_pay(self):
        text = "| 薪资与职级 | 55 | 旧说明 |\n综合得分：59/100\n## 结论：可以考虑\n"
        cleared = score.patch_evaluation(text, (55, 59, "可以考虑"),
                                         (None, 61, "可以考虑", "薪资未知"))
        self.assertIn("信息缺失（不计入）", cleared)
        restored = score.patch_evaluation(cleared, (None, 61, "可以考虑"),
                                          (55, 59, "可以考虑", "已确认薪资"))
        self.assertIn("| 55 |", restored)

    def test_same_url_preserves_each_job_and_refuses_ambiguous_fallback(self):
        details = jd_store.DetailIndex()
        a = {"url": "https://example.com/a", "title": "产品经理", "description": "甲"}
        b = dict(a, title="工程师", description="乙")
        details.add(a)
        details.add(b)
        self.assertEqual(len(details), 2)
        self.assertIsNone(details.get(a["url"]))
        self.assertIs(jd_store.detail_for(details, a), a)
        self.assertIs(jd_store.detail_for(details, b), b)

    def test_legacy_unique_link_can_be_resolved(self):
        details = jd_store.DetailIndex()
        details.add({"url": "https://example.com/a", "description": "旧正文"})
        self.assertEqual(jd_store.detail_for(details, {"url": "https://example.com/a", "title": "产品经理"})["description"], "旧正文")

    def test_target_is_complete_only_after_materials_are_saved(self):
        job = {"id": "a", "verdict": "值得投", "evaluated": True, "evaluationSaved": True,
               "materials": {"greeting": "您好"}}
        pending = dict(job, id="b", materials={})
        result = auto_progress.progress([job, pending, dict(job, id="c", dupOf="a")], 2)
        self.assertTrue(result["stop_search"])
        self.assertFalse(result["complete"])
        self.assertEqual(result["remaining"], 1)
        self.assertEqual(result["pending"], ["b"])
        self.assertTrue(auto_progress.progress([job, dict(pending, materials={"greeting": "您好"})], 2)["complete"])

    def test_target_respects_applied_and_preferences(self):
        jobs = [{"id": "a", "verdict": "值得投", "applied": True},
                {"id": "b", "verdict": "值得投", "prefTags": ["agency"]}]
        self.assertEqual(auto_progress.progress(jobs, 2, {"agency": False})["eligible"], 0)

    def test_draft_evaluation_cannot_borrow_the_preliminary_rating(self):
        preliminary = {"rank_score": 82, "rank_verdict": "粗筛：值得投"}
        for draft in ("# 深评草稿", "综合得分：82/100", "## 结论：值得投",
                      "综合得分：182/100\n## 结论：值得投"):
            with self.subTest(draft=draft):
                app = {"evaluation": parse_evaluation(draft)}
                self.assertFalse(evaluation_saved(app))
        app = {"evaluation": parse_evaluation("# 深评草稿")}
        self.assertEqual(resolve_score(preliminary, app)[:2], (82, "粗筛：值得投"))
        app["evaluation"] = parse_evaluation("综合得分：78/100\n## 结论：值得投")
        self.assertTrue(evaluation_saved(app))

    def test_materials_match_the_application_route(self):
        base = {"id": "a", "verdict": "值得投", "evaluationSaved": True}
        cases = [
            ("", "BOSS 直聘", "emailBody", "greeting"),
            ("- 渠道判定：**有对话方 · 站内信**", "猎聘", "wangshen", "greeting"),
            ("- 投递路径：公共邮箱（无对话方）", "BOSS 直聘", "wangshen", "emailBody"),
            ("- 投递路径：校招报名系统（无对话方）", "", "emailBody", "wangshen"),
        ]
        for head, portal, wrong, right in cases:
            with self.subTest(head=head, portal=portal):
                job = dict(base, channel=portal, materials={wrong: "旧话术"})
                if head:
                    job["outreachFields"] = outreach_fields(head, portal)
                self.assertEqual(auto_progress.progress([job])["pending"], ["a"])
                self.assertFalse(auto_progress.progress([job], 1)["complete"])
                job["materials"][right] = "本次投递话术"
                self.assertTrue(auto_progress.progress([job], 1)["complete"])

    def test_auto_picks_up_partial_materials_and_reopens_search_after_a_failed_job(self):
        strong = {"verdict": "值得投", "evaluated": True, "evaluationSaved": True}
        ready = dict(strong, id="ready", materials={"wangshen": "已备好网申自评"})
        stale = dict(ready, id="stale", restale="评估过时")
        resume_only = dict(strong, id="resume", materials={"resumePdf": "resume.pdf"})
        no_evaluation = dict(ready, id="missing", evaluationSaved=False)
        jobs = [ready, stale, resume_only, no_evaluation]
        result = auto_progress.progress(jobs, 4)
        self.assertEqual(result["ready"], 1)
        self.assertEqual(result["pending"], ["stale", "resume", "missing"])
        self.assertTrue(result["stop_search"])
        result = auto_progress.progress(jobs, 4, deferred={"stale"})
        self.assertFalse(result["stop_search"])
        self.assertFalse(result["complete"])
        self.assertEqual(result["pending"], ["resume", "missing"])
        self.assertEqual(result["deferred"], ["stale"])
        self.assertEqual(result["ranked"], 4)
        self.assertEqual(auto_progress.progress(jobs)["pending"], ["stale", "resume", "missing"])

    def test_search_does_not_count_an_incomplete_round_as_empty(self):
        def event(round_id, **fields):
            return dict(fields, round_id=round_id, city="北京")

        log = []
        for round_id in ("a", "b"):
            log.extend([
                event(round_id, expected=["猎聘", "BOSS"]),
                event(round_id, portal="liepin-search", query="产品", outcome="ok", new=0),
                event(round_id, portal="boss-browser", query="产品", outcome="ok", new=0),
            ])
        log.extend([
            event("b", portal="liepin-search", query="运营", page=2, outcome="rate_limited"),
            event("b", portal="liepin-search", query="运营", page=3, outcome="ok", new=0),
        ])
        report = auto_progress.round_progress(log, {}, ["a", "b"])
        self.assertFalse(report["stop_empty"])
        self.assertEqual(report["rounds"][-1]["incomplete"], ["猎聘"])
        log.append(event("b", portal="liepin-browser", query="运营", page=2, outcome="ok", new=0))
        self.assertFalse(auto_progress.round_progress(log, {}, ["a", "b"])["stop_empty"])
        log.append(event("a", portal="liepin-search", query="运营", page=1, outcome="ok", new=0))
        self.assertTrue(auto_progress.round_progress(log, {}, ["a", "b"])["stop_empty"])
        self.assertFalse(auto_progress.round_progress(log, {}, ["a", "a"])["stop_empty"])

    def test_paged_stop_only_counts_the_rounds_own_rated_jobs(self):
        log = [{"round_id": round_id, **fields} for round_id in ("a", "b") for fields in (
            {"expected": ["猎聘"]}, {"portal": "liepin-search", "query": "运营", "city": "北京", "outcome": "ok", "new": 1})]
        seen = {"x": {"scrape_round_id": "a", "status": "ranked", "rank_verdict": "不建议"},
                "y": {"scrape_round_id": "b", "status": "new"},
                "older": {"status": "ranked", "rank_verdict": "值得投"}}
        self.assertFalse(auto_progress.round_progress(log, seen, ["a", "b"])["stop_paging"])
        seen["y"].update(status="ranked", rank_verdict="粗筛：值得投")
        self.assertFalse(auto_progress.round_progress(log, seen, ["a", "b"])["stop_paging"])
        seen["y"]["rank_verdict"] = "不建议"
        self.assertTrue(auto_progress.round_progress(log, seen, ["a", "b"])["stop_paging"])
        del seen["y"]
        report = auto_progress.round_progress(log, seen, ["a", "b"])
        self.assertFalse(report["stop_paging"])
        self.assertEqual(report["rounds"][-1]["unrated"], 1)

    def test_rounds_require_known_matching_cities_and_queries(self):
        log = [{"round_id": rid, **fields} for rid in ("a", "b") for fields in (
            {"expected": ["猎聘"]}, {"portal": "liepin-search", "query": "开发", "city": "上海", "new": 0})]
        for query, city, expected in (("开发", "上海", True), ("开发", "深圳", False),
                                      ("产品", "上海", False), ("开发", "", False)):
            with self.subTest(query=query, city=city):
                log[-1].update(query=query, city=city)
                self.assertEqual(auto_progress.round_progress(log, {}, ["a", "b"])["stop_empty"], expected)
        del log[1]["city"], log[-1]["city"]
        self.assertFalse(auto_progress.round_progress(log, {}, ["a", "b"])["stop_empty"])

    def test_preliminary_score_only_defers_to_an_existing_evaluation(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(score, "ROOT", Path(tmp)):
            user = Path(tmp) / "users/u"
            store = user / "job_scraper/seen_jobs.json"
            store.parent.mkdir(parents=True)
            job = {"url": "https://example.com/test", "company": "测试公司", "title": "开发",
                   "rank_score": 40, "rank_verdict": "粗筛：不建议", "salary": "30-40k",
                   "rank_breakdown": {"来源": "粗筛", "技能与经验": 85, "强度与公司性质": 70, "发展与风险": 70}}
            store.write_text(json.dumps({"seen": {"id": job}}), encoding="utf-8")
            folder = user / "documents/applications/test"
            folder.mkdir(parents=True)
            (folder / "posting.md").write_text(job["url"], encoding="utf-8")
            with patch.object(score, "_bounds", return_value=(20, (30, 40))):
                changes, _ = score.plan("u")
                self.assertEqual([r["key"] for r in changes], ["id"])
                (folder / "evaluation.md").write_text("# 评估", encoding="utf-8")
                changes, skipped = score.plan("u")
                self.assertFalse(changes)
                self.assertEqual(skipped["有深评文件"], 1)

    def test_exclusion_requires_both_real_sources(self):
        entry = {"title": "产品经理", "rank_verdict": "硬门 FAIL (候选人明确排除)",
                 "rank_breakdown": {"排除依据": {"个人条件": "不接受外包", "职位原文": "劳务外包"}}}
        self.assertEqual(exclusion_errors(entry, "本人不接受外包", {"description": "这是劳务外包岗位"}), [])
        self.assertTrue(exclusion_errors(entry, "接受外包", {"description": "正式招聘"}))

    def test_rank_batch_normalizes_and_keeps_current_listing_fields(self):
        stored = {"url": "https://example.com/a", "title": "产品经理", "status": "new",
                  "salary": "35-40k·15薪", "deprioritized": {"依据": "待评"}}
        submitted = dict(stored, status="ranked", salary="99-100k", rank_score=90,
                         rank_date="2026-11-25", rank_verdict="粗筛：强匹配",
                         rank_breakdown={"来源": "粗筛（读过 JD 正文）", "技能与经验": 60,
                                         "强度与公司性质": 62, "发展与风险": 79})
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base = root / "users/u"
            path = base / "job_scraper/seen_jobs.json"
            path.parent.mkdir(parents=True)
            profile = base / "profile"
            profile.mkdir()
            (profile / "candidate.md").write_text("测试资料", encoding="utf-8")
            source = root / "batch.json"
            source.write_text(json.dumps({"a": submitted}), encoding="utf-8")
            args = ["--user", "u", "--input", str(source), "--keys", "a", "--apply"]
            with (patch.object(validation, "ROOT", root),
                  patch.object(jd_store, "ROOT", root),
                  patch.object(validation.salary_profile, "annual_floor", return_value=45),
                  patch.object(validation.salary_profile, "annual_expect", return_value=(72, 96))):
                path.write_text(json.dumps({"seen": {"a": dict(stored, eduLevel="硕士")}}), encoding="utf-8")
                before = path.read_bytes()
                self.assertEqual(validation.main(args), 1)
                self.assertEqual(path.read_bytes(), before)
                path.write_text(json.dumps({"seen": {"a": stored}}), encoding="utf-8")
                before = path.read_bytes()
                for detail in (None, {"description": "详情暂不可见"}, {"description": 80}):
                    with self.subTest(detail=detail):
                        if detail is not None:
                            jd_store.save("u", dict(detail, url=stored["url"], title=stored["title"]))
                        self.assertEqual(validation.main(args), 1)
                        self.assertEqual(path.read_bytes(), before)
                jd_store.save("u", {"url": stored["url"], "title": stored["title"],
                                    "description": "负责产品需求调研与版本规划。" * 8})
                self.assertEqual(validation.main(args), 0)
            result = json.loads(path.read_text(encoding="utf-8"))["seen"]["a"]
        self.assertEqual(result["salary"], stored["salary"])
        self.assertNotIn("deprioritized", result)
        self.assertEqual(result["rank_breakdown"]["强度与公司性质"], 50)
        self.assertEqual(result["rank_breakdown"]["发展与风险"], 70)
        self.assertEqual(result["rank_score"], 59)
        self.assertEqual(result["rank_verdict"], "粗筛：可以考虑")

    def test_missing_body_does_not_block_a_card_based_rejection(self):
        entry = {"status": "ranked", "rank_verdict": "粗筛：不建议", "rank_score": 30,
                 "rank_breakdown": {"来源": "粗筛（未抓 JD）", "强度与公司性质": 30, "发展与风险": 30}}
        self.assertEqual(validation.rank_errors(entry, {}), [])


if __name__ == "__main__":
    unittest.main()
