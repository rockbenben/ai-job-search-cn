import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import submission as sub


class SubmissionTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.enterContext(patch.object(sub, "ROOT", root))
        (root / ".active_user").write_text("test", encoding="utf8")
        self.csv = root / "users/test/job_search_tracker.csv"
        self.path = sub._cli.dashboard_dir("test", root) / "data.json"
        self.path.parent.mkdir(parents=True)
        self.jobs = []
        for i, company in enumerate(["甲公司", "甲公司", "乙公司", "匿名公司"]):
            url = f"https://www.liepin.com/job/{100+i}.shtml"
            self.jobs.append(dict(id=sub.web.stable_id(url, "产品"), url=url, title="产品",
                                  company=company, channel="猎聘", verdict="值得投",
                                  evaluationSaved=True, anonymousEmployer=i == 3, funnels=["materials"]))
        self.save()
        # Automatic submission now requires actual, identity-matched JD, not just the exported card.
        for job in self.jobs:
            self.write_detail(job)

    def write_detail(self, job, suffix=""):
        p = self.path.parent.parent / "details" / (job["id"] + ".json")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"url": job["url"], "title": job["title"],
            "description": ("负责产品规划、需求分析和用户访谈。" * 10) + suffix}), encoding="utf8")
        return p

    def save(self):
        self.path.write_text(json.dumps(dict(activeUser="test", jobs=self.jobs)), encoding="utf8")

    def call(self, *args):
        return sub.run(sub.parse_args(["--user", "test", *args]))

    def begin(self, *flags, limit=5):
        self.batch = self.call("--begin", "--site", "猎聘", "--limit", str(limit), *flags)["批次"]

    def reserve(self, i, *flags):
        return self.call("--reserve", self.jobs[i]["id"], "--batch", self.batch, *flags)["凭据"]

    def test_history_and_pending(self):
        self.begin()
        token = self.reserve(0, "--account", "abc", "--name", "李明")
        self.assertFalse(self.csv.exists())
        with self.assertRaisesRegex(SystemExit, "待核实"):
            self.reserve(2, "--account", "def")
        self.call("--sent", token)
        self.assertEqual(sub.tracker.load(self.csv)[1][0]["contact_person"], "李明")
        self.begin()
        with self.assertRaisesRegex(SystemExit, "授权范围"):
            self.reserve(1, "--account", "def")
        with self.assertRaisesRegex(SystemExit, "账号重复"):
            self.reserve(2, "--account", "abc")
        with self.assertRaisesRegex(SystemExit, "同名"):
            self.reserve(2, "--name", "李明")
        self.begin("--repeat-company")
        with self.assertRaisesRegex(SystemExit, "账号重复"):
            self.reserve(1, "--account", "abc")
        self.begin("--repeat-contact")
        with self.assertRaisesRegex(SystemExit, "授权范围"):
            self.reserve(1, "--account", "abc")
        self.reserve(2, "--account", "abc")
        self.begin("--repeat-company", "--repeat-contact")
        for i in (0, 2):
            with self.assertRaisesRegex(SystemExit, "授权范围"):
                self.reserve(i, "--account", "abc")

    def test_unknowns_and_limit(self):
        self.begin("--allow-unknown-company", limit=1)
        with self.assertRaisesRegex(SystemExit, "无法识别"):
            self.reserve(3, "--name", "张女士")
        token = self.reserve(3, "--account", "abc")
        self.call("--unsent", token)
        with self.assertRaisesRegex(SystemExit, "上限"):
            self.reserve(2, "--account", "def")
        self.begin("--allow-unknown-contact")
        with self.assertRaisesRegex(SystemExit, "授权范围"):
            self.reserve(3)
        self.reserve(0)

    def test_same_batch_and_new_batch(self):
        self.begin()
        token = self.reserve(0, "--account", "abc")
        self.call("--sent", token)
        with self.assertRaisesRegex(SystemExit, "公司重复"):
            self.reserve(1, "--account", "other")
        with self.assertRaisesRegex(SystemExit, "账号重复"):
            self.reserve(2, "--account", "abc")
        old = self.batch
        self.begin("--repeat-company", "--repeat-contact")
        with self.assertRaisesRegex(SystemExit, "授权范围"):
            self.call("--reserve", self.jobs[2]["id"], "--batch", old, "--account", "abc")

    def test_preview_and_recheck(self):
        self.begin()
        self.jobs[0]["expired"] = True
        self.jobs[1]["url"] += "?next=external"
        self.jobs[2]["verdict"] = "可以考虑"
        self.save()
        data = self.call("--preview", "--site", "猎聘")
        self.assertFalse(data["需到站内核实接收人"])
        self.assertEqual(data["跳过"][0]["原因"], "公司未公开")
        with self.assertRaisesRegex(SystemExit, "可投范围"):
            self.reserve(0, "--account", "abc")
        with self.assertRaisesRegex(SystemExit, "用户已切换"):
            self.call("--preview", "--site", "猎聘", "--user", "another")

    def test_confirm_recovers_after_tracker_saved_before_attempt_saved(self):
        self.begin()
        token = self.reserve(0, "--account", "abc", "--name", "李明")
        write = sub._cli.atomic_write

        def fail_attempt_save(path, content, *args, **kwargs):
            if Path(path).name == "submission_attempts.json":
                raise OSError("simulated interruption")
            return write(path, content, *args, **kwargs)

        with patch.object(sub._cli, "atomic_write", side_effect=fail_attempt_save):
            with self.assertRaisesRegex(OSError, "simulated interruption"):
                self.call("--sent", token)
        original = self.csv.read_bytes()
        self.assertEqual(sub.tracker.load(self.csv)[1][0]["status"], "applied")
        self.assertEqual(self.call("--sent", token), "已记录投递")
        self.assertEqual(self.csv.read_bytes(), original)
        self.assertFalse(self.call("--preview", "--site", "猎聘")["待核实"])

    def test_recovery_does_not_accept_unconfirmed_or_ambiguous_history(self):
        self.begin()
        token = self.reserve(0, "--account", "abc")
        cols = sub.tracker.HEADER
        row = {key: "" for key in cols}
        row.update(source=self.jobs[0]["url"], company=self.jobs[0]["company"], role=self.jobs[0]["title"])
        sub.tracker.save(self.csv, cols, [row])
        with self.assertRaisesRegex(SystemExit, "投递记录已创建"):
            self.call("--sent", token)
        row["status"] = "applied"
        sub.tracker.save(self.csv, cols, [row, row])
        with self.assertRaisesRegex(SystemExit, "投递记录已创建"):
            self.call("--sent", token)
        self.assertIn(token, self.call("--preview", "--site", "猎聘")["待核实"])

    def setup_ai(self, i=0):
        self.root = sub.ROOT / "users/test"
        p = self.root / "profile/candidate.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("做过产品原型与用户访谈", encoding="utf8")
        j = self.jobs[i]
        p = self.root / "job_scraper/details" / (j["id"] + ".json")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"url": j["url"], "title": j["title"], "description": "负责产品原型及需求分析，组织用户访谈并评估验证方案。制定产品规划、整理用户反馈，分析业务场景，负责原型方案设计及产品迭代，依据实际使用反馈持续改进产品体验，和相关同事一起确认方案、版本及交付范围。"}), encoding="utf8")
        j["materials"] = {"greeting": "您好，我有产品经验。"}
        self.save()

    def make_review(self, i=0, **overrides):
        ctx = self.call("--review-context", self.jobs[i]["id"], "--batch", self.batch)
        review = dict(fingerprint=ctx["fingerprint"], job_id=ctx["job_id"], verdict=ctx["verdict"],
                      gaps=[], reason="核心职责与产品原型经验一致", jd_evidence=["负责产品原型"],
                      candidate_evidence=["做过产品原型"], greeting="您好，我做过产品原型及用户访谈，希望聊聊岗位的需求分析和验证工作。",
                      greeting_evidence=["做过产品原型"], greeting_jd_evidence=["需求分析"],
                      polish_action="rewrite", greeting_reason="增加与岗位对应的真实用户访谈经历")
        review.update(overrides)
        p = self.root / "review.json"
        p.write_text(json.dumps(review, ensure_ascii=False), encoding="utf8")
        return str(p)

    def test_ai_judgement_requires_formal_promotion_and_bound_evidence(self):
        self.setup_ai()
        self.jobs[0]["verdict"] = "可以考虑"
        self.save()
        self.begin("--ai-judge")
        review = self.make_review(verdict="值得投")
        with self.assertRaisesRegex(SystemExit, "可投范围"):
            self.reserve(0, "--account", "abc", "--review-file", review)
        self.jobs[0]["verdict"] = "值得投"
        self.save()
        with self.assertRaisesRegex(SystemExit, "过期"):
            self.reserve(0, "--account", "abc", "--review-file", review)
        review = self.make_review(jd_evidence=["不存在的要求"])
        with self.assertRaisesRegex(SystemExit, "引用证据"):
            self.reserve(0, "--account", "abc", "--review-file", review)
        review = self.make_review(gaps=["职责不明确"])
        with self.assertRaisesRegex(SystemExit, "关键疑问"):
            self.reserve(0, "--account", "abc", "--review-file", review)
        review = self.make_review()
        self.reserve(0, "--account", "abc", "--review-file", review)

    def test_ai_polish_independent_and_joint_fail_closed(self):
        self.setup_ai()
        self.begin("--ai-polish")
        with self.assertRaisesRegex(SystemExit, "缺少本次"):
            self.reserve(0, "--account", "abc")
        review = self.make_review(greeting="x" * 201)
        with self.assertRaisesRegex(SystemExit, "润色招呼"):
            self.reserve(0, "--account", "abc", "--review-file", review)
        review = self.make_review(polish_action="keep")
        with self.assertRaisesRegex(SystemExit, "润色方式"):
            self.reserve(0, "--account", "abc", "--review-file", review)
        review = self.make_review(verdict="不建议", polish_action="light")
        result = self.call("--reserve", self.jobs[0]["id"], "--batch", self.batch, "--account", "abc", "--review-file", review)
        self.assertIn("招呼草稿", result)
        self.call("--unsent", result["凭据"])
        self.begin("--ai-judge", "--ai-polish")
        review = self.make_review()
        self.jobs[0]["materials"]["greeting"] = "另一个招呼草稿"
        self.save()
        with self.assertRaisesRegex(SystemExit, "过期"):
            self.reserve(0, "--account", "abc", "--review-file", review)
        review = self.make_review()
        self.jobs[0]["gates"] = [{"state": "fail"}]
        self.save()
        with self.assertRaisesRegex(SystemExit, "可投范围"):
            self.reserve(0, "--account", "abc", "--review-file", review)
        self.jobs[0]["gates"] = []
        self.save()
        review = self.make_review()
        self.reserve(0, "--account", "abc", "--review-file", review)

    def test_unresolved_hard_gate_and_same_source_conflict_block_reserve(self):
        self.begin()
        self.jobs[0]["gates"] = [{"name":"外包/驻场/派遣", "state":"unknown"}]
        self.save()
        with self.assertRaisesRegex(SystemExit, "硬性条件待核实"):
            self.reserve(0, "--account", "abc")
        self.jobs[0]["gates"] = []
        self.jobs[0]["sourceSalaryConflict"] = True
        self.save()
        with self.assertRaisesRegex(SystemExit, "可投范围"):
            self.reserve(0, "--account", "abc")
        self.jobs[0]["sourceSalaryConflict"] = False
        self.jobs[0]["dupOf"] = self.jobs[1]["id"]
        self.save()
        with self.assertRaisesRegex(SystemExit, "可投范围"):
            self.reserve(0, "--account", "abc")

    def test_ai_preview_does_not_create_authorization_or_escalate_batch(self):
        log = sub._cli.store_dir("test", sub.ROOT) / "submission_attempts.json"
        for flags in ((), ("--ai-judge",), ("--ai-polish",), ("--ai-judge", "--ai-polish")):
            preview = self.call("--preview", "--site", "猎聘", *flags)
            self.assertNotIn("批次", preview)
            self.assertFalse(log.exists())
            self.assertFalse(self.csv.exists())
        self.begin()
        result = self.call("--reserve", self.jobs[0]["id"], "--batch", self.batch,
                           "--account", "abc", "--ai-judge", "--ai-polish")
        self.assertNotIn("招呼草稿", result)
        self.assertFalse(self.csv.exists())
        self.call("--unsent", result["凭据"])
        self.assertFalse(self.csv.exists())

    def test_jd_card_conflict_blocks_preview_and_reservation(self):
        self.begin()
        self.jobs[0]["requirementConflicts"] = [{"field":"工作年限", "card":"3-5年", "body":"5年以上工作经验"}]
        self.save()
        with self.assertRaisesRegex(SystemExit, "卡片「3-5年」、正文「5年以上工作经验」待核实"):
            self.reserve(0, "--account", "abc")
        preview = self.call("--preview", "--site", "猎聘")
        self.assertIn("5年以上工作经验", next(j["原因"] for j in preview["跳过"] if j["id"] == self.jobs[0]["id"]))

    def test_fresh_jd_required_and_conflict_not_bypassed_by_old_snapshot(self):
        self.jobs[0]["experience"] = "3-5年"
        self.save()
        self.begin()
        p = self.write_detail(self.jobs[0], "要求5年以上工作经验。")
        with self.assertRaisesRegex(SystemExit, "5年以上工作经验"):
            self.reserve(0, "--account", "abc")
        p.unlink()
        with self.assertRaisesRegex(SystemExit, "缺少完整且身份一致的职位正文"):
            self.reserve(0, "--account", "abc")

    def test_link_gate_uses_fresh_source_even_if_dashboard_snapshot_is_stale(self):
        self.begin()
        job=self.jobs[0]
        seen=self.path.parent.parent/"seen_jobs.json"
        seen.write_text(json.dumps({"seen":{job["id"]:{"url":job["url"],"title":job["title"],"status":"ranked","link_review":{"status":"restricted"}}}}),encoding="utf8")
        with self.assertRaisesRegex(SystemExit,"访问受限"):
            self.reserve(0,"--account","abc")
        seen.write_text(json.dumps({"seen":{job["id"]:{"url":job["url"],"title":"另一职位","status":"ranked"}}}),encoding="utf8")
        with self.assertRaisesRegex(SystemExit,"身份不一致"):
            self.reserve(0,"--account","abc")

class LinkGate(unittest.TestCase):
    def test_uncertain_or_closed_link_never_prepares_auto_submission(self):
        for status in ("expired","restricted","unknown","readable"):
            self.assertTrue(sub.link_block_reason({"linkReview":{"status":status}}))
            self.assertTrue(sub.link_block_reason({"link_review":{"status":status}}))
        self.assertFalse(sub.link_block_reason({"linkReview":{"status":"active"}}))
        self.assertTrue(sub.link_block_reason({"linkReview":{"status":"readable","entry_status":"similar_only"}}))
