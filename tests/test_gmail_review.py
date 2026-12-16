"""使用临时用户，覆盖 Gmail 查询、复核和进度保存，不访问邮箱。"""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import gmail_sync as gm
import interview
import build_dashboard


class Review(unittest.TestCase):
    def setUp(self):
        self.row = dict(company="甲乙科技有限公司", role="设计", status="applied")
        self.records = gm.plan([self.row])["records"]
        self.item = dict(index=1, version=self.records[0]["version"], id="a",
                         signal="interview", unique=True, certain=True)

    def test_normalization_keeps_distinct_names(self):
        self.assertEqual(gm.company_key("示例（中国）有限公司"), "示例")
        self.assertEqual(gm.company_key("Example Group, Inc."), "example")
        self.assertEqual(gm.company_key("中国银行"), "中国银行")
        self.assertNotEqual(gm.company_key("示例（上海）"), "示例")

    def test_scoped_plan_keeps_original_index_and_ignores_final(self):
        plan = gm.plan([dict(self.row, status="no_response"), self.row, dict(self.row, company="丁")],
                       "2026-03-02", self.row["company"], overseas=True)
        record, = plan["records"]
        self.assertEqual((record["index"], record["key"]), (2, "甲乙"))
        self.assertIn('after:2026/03/02 in:inbox ("甲乙" OR ', plan["query"])
        self.assertIn("from:lever.co", plan["query"])
        self.assertIsNone(gm.plan([self.row], company="乙")["query"])
        with self.assertRaises(ValueError):
            gm.plan([self.row], labels=['a" OR from:any'])

    def test_only_certain_unique_matches_can_be_direct(self):
        for signal, action, target in [
            ("interview", "direct", "interview"), ("assessment", "direct", "interview"),
            ("reject", "direct", "rejected"), ("offer", "confirm", "offer"),
            ("soft", "confirm", None), ("noise", "ignore", None),
            ("conflict", "conflict", None)
        ]:
            with self.subTest(signal=signal):
                rec, = gm.review([dict(self.item, signal=signal)], self.records, [])
                self.assertEqual((rec["action"], rec["target"]), (action, target))
        for change in (dict(unique=False), dict(certain="yes"), dict(unique=None)):
            self.assertEqual(gm.review([dict(self.item, **change)], self.records, [])[0]["action"], "confirm")
        with self.assertRaises(ValueError):
            gm.review([dict(self.item, signal="hired")], self.records, [])

    def test_same_employer_cannot_be_disambiguated_by_assertion(self):
        records = gm.plan([self.row, dict(self.row, company="甲乙", role="运营")])["records"]
        self.assertEqual(gm.review([self.item], records, [])[0]["action"], "confirm")
        self.assertEqual(gm.review([self.item], [], [])[0]["action"], "unmatched")

    def test_conflict_blocks_whole_row_in_both_orders(self):
        for delta in (dict(signal="reject"), dict(version="stale"), dict(signal="conflict")):
            other = dict(self.item, id="b", **delta)
            for batch in ([other, self.item], [self.item, other]):
                result = gm.review(batch, self.records, [])
                self.assertEqual([r["action"] for r in result], ["conflict"] * 2)
                self.assertTrue(all(r["target"] is None for r in result))

    def test_replays_and_conflicting_duplicates(self):
        batch = [self.item, self.item]
        self.assertEqual(len(gm.review(batch, self.records, [])), 1)
        self.assertEqual(gm.review(batch, self.records, ["a"]), [])
        with self.assertRaises(ValueError):
            gm.review([self.item, dict(self.item, signal="offer")], self.records, [])


class LocalFiles(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.base = self.root / "users/demo"
        self.base.mkdir(parents=True)
        self.path = self.base / "gmail_sync/state.json"

    def cli(self, *args, data=None):
        out = io.StringIO()
        with patch.object(gm, "ROOT", self.root), patch("sys.stdin", io.StringIO(json.dumps(data))):
            with redirect_stdout(out), redirect_stderr(io.StringIO()):
                gm.main(["--user", "demo", *args])
        return json.loads(out.getvalue() or "null")

    def test_no_tracker_mutation_and_no_advance_for_partial_runs(self):
        tracker = self.base / "job_search_tracker.csv"
        before = b"company,role,status\nExample,Sales,applied\n"
        tracker.write_bytes(before)
        record, = self.cli()["records"]
        self.assertFalse(self.path.exists())
        item = dict(id="m", index=1, signal="offer", version=record["version"])
        self.assertEqual(self.cli("--review", data=[item])[0]["action"], "confirm")
        self.cli("--commit", "--company", "Example", data=["m", "m"])
        self.assertEqual(self.cli("--filter", data=["m", "n", "n"]), ["n"])
        for args in (["--since", "2020-01-01"], ["--company", "Example"]):
            with self.assertRaises(SystemExit):
                self.cli("--commit", "--complete", *args, data=["n"])
        self.assertEqual(gm.read_state(self.path), dict(last_sync=None, processed_message_ids=["m"]))
        self.cli("--commit", "--complete", data=["n"])
        self.assertEqual(gm.read_state(self.path)["last_sync"], gm.date.today().isoformat())
        self.assertEqual(tracker.read_bytes(), before)

    def test_quiet_uses_last_archive_event_and_shared_threshold(self):
        apps = self.base / "documents/applications"
        folder = apps / "unrelated_name"
        folder.mkdir(parents=True)
        (folder / "posting.md").write_text("原始链接：https://example.org/a", encoding="utf8")
        (folder / "job-outcome.md").write_text(
            "## 记录\n- 2025-01-03 已面试\n## 其他\n2025-01-06 无关\n", encoding="utf8")
        rows = [dict(company="甲", status="applied", source="https://example.org/a", date="2024-12-01")]
        records = gm.plan(rows)["records"]
        with patch.object(gm.followups, "QUIET_DAYS", 3):
            for day, expected in [(5, False), (6, True)]:
                gm.annotate_quiet(records, rows, apps, gm.date(2025, 1, day))
                self.assertIs(records[0]["quiet"], expected)

    def test_merge_and_corruption_protection(self):
        gm.checkpoint(self.path, ["x"], "2025-01-01")
        gm.checkpoint(self.path, ["y", "x"], "2024-01-01")
        self.assertEqual(gm.read_state(self.path), dict(last_sync="2025-01-01", processed_message_ids=["x", "y"]))
        for bad in ("{}", "{", '{"processed_message_ids":[0]}'):
            self.path.write_text(bad, encoding="utf8")
            with self.assertRaises(ValueError):
                gm.checkpoint(self.path, ["z"])
            self.assertEqual(self.path.read_text(encoding="utf8"), bad)

    def test_prep_cli_keeps_prior_stages_and_refuses_overwrite(self):
        apps = self.base / "documents/applications"
        (apps / "one").mkdir(parents=True)
        def save(number, text):
            args = ["--user", "demo", "--prep", "one", "--round", number]
            with patch("sys.stdin", io.StringIO(text)):
                return interview.main(args)

        with patch.object(interview, "ROOT", self.root), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(save("1", "初面"), 0)
            self.assertEqual(save("2", "复试"), 0)
            for number in ("1", "0"):
                with self.assertRaises(SystemExit):
                    save(number, "新内容")
        self.assertEqual((apps / "one/interview_prep_1.md").read_text(encoding="utf8"), "初面")
        app, = build_dashboard.find_applications(apps)
        self.assertEqual(app["interview_preps"], ["interview_prep_1.md", "interview_prep_2.md"])

    def test_append_round_preserves_history_and_rejects_bad_inputs(self):
        folder = self.base / "documents/applications/one"
        folder.mkdir(parents=True)
        log = folder / "interview_log.md"
        old = "## 第 4 轮 · 2025-01-01 · 初面\r\n- 场景：初次\r\n".encode()
        log.write_bytes(old)
        qa = dict(q="问题", a="原话\n\n第二段", feedback="⚠ 核实")
        data = dict(stage="业务面", scene="线上", qa=[qa])
        self.assertEqual(interview.append_round(self.base, "one", data), 5)
        self.assertEqual(interview.append_round(self.base, "one", data), 6)
        saved = log.read_bytes()
        self.assertTrue(saved.startswith(old))
        self.assertEqual(build_dashboard.parse_interview_log(log)[-1]["qa"], [qa])
        for name, changes in [("..", {}), ("missing", {}), ("one", {"qa": []}),
                              ("one", {"qa": [dict(qa, a="答\n## 第 99 轮")]})]:
            with self.assertRaises(ValueError):
                interview.append_round(self.base, name, dict(data, **changes))
        self.assertEqual(log.read_bytes(), saved)
