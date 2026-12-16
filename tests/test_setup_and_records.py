"""只使用临时用户的建档与投递查询回归测试。"""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import followups
import setup_user
import tracker


class SetupAndRecords(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.pointer = self.root / ".active_user"
        self.pointer.write_text("before", encoding="utf-8")
        self.base = self.root / "users" / "示例"
        self.csv = self.base / "job_search_tracker.csv"
        for folder in ("profile.example", "resume"):
            (self.root / folder).mkdir()
        for file in (ROOT / "profile.example").glob("*.md"):
            (self.root / "profile.example" / file.name).write_bytes(b"placeholder")
        (self.root / "resume/template.typ").write_bytes(b"template")
        for module in (setup_user, followups):
            mocked = patch.object(module, "ROOT", self.root)
            mocked.start()
            self.addCleanup(mocked.stop)

    def test_create_once(self):
        self.assertEqual(setup_user.main(["--new", "示例"]), 0)
        self.assertEqual(self.pointer.read_text(encoding="utf-8").strip(), "示例")
        self.assertEqual({p.name for p in (self.base / "documents").iterdir()},
                         {"cv", "linkedin", "diplomas", "references", "postings", "applications"})
        for folder in ("job_scraper", "reports"):
            self.assertTrue((self.base / folder).is_dir())
        self.assertEqual((self.base / "resume/main.typ").read_bytes(), b"template")
        for file in (self.root / "profile.example").iterdir():
            self.assertEqual((self.base / "profile" / file.name).read_bytes(), b"placeholder")
        candidate = self.base / "profile/candidate.md"
        candidate.write_bytes(b"keep")
        self.pointer.write_bytes(b"other")
        with self.assertRaises(ValueError):
            setup_user.create_user(self.root, "示例")
        self.assertEqual(candidate.read_bytes(), b"keep")
        self.assertEqual(self.pointer.read_bytes(), b"other")

    def test_invalid_or_incomplete_never_switches(self):
        for name in ("", "x.", ".x", " x", "CON", "../x", "x\\y", "x:y"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                setup_user.create_user(self.root, name)
        (self.root / "resume/template.typ").unlink()
        with self.assertRaises(FileNotFoundError):
            setup_user.create_user(self.root, "示例")
        self.assertFalse(self.base.exists())
        self.assertEqual(self.pointer.read_bytes(), b"before")

    def test_inventory(self):
        setup_user.create_user(self.root, "示例")
        docs = self.base / "documents"
        (docs / "cv/a.pdf").write_bytes(b"secret")
        (docs / "cv/sub").mkdir()
        (docs / "cv/sub/b.pdf").touch()
        (docs / "extra").touch()
        with redirect_stdout(io.StringIO()) as out:
            setup_user.main(["--inventory"])
        self.assertEqual(json.loads(out.getvalue()), {
            "cv": {"count": 2, "files": ["cv/a.pdf", "cv/sub/b.pdf"]},
            ".": {"count": 1, "files": ["extra"]}})
        self.assertEqual((docs / "cv/a.pdf").read_bytes(), b"secret")

    def test_archive_threshold_and_unknowns(self):
        setup_user.create_user(self.root, "示例")
        base = self.base / "documents/applications"
        for i, status in enumerate(("withdrawn", "no_response", "in_progress", "?", "hired")):
            directory = base / str(i)
            directory.mkdir()
            (directory / "job-outcome.md").write_text(
                f"# 示例\n**状态：** {status}\n## 记录\n**状态：** rejected", encoding="utf-8")
            self.assertEqual(followups.archive_summary(base)["suggest_setup"], i == 4)
        with redirect_stdout(io.StringIO()) as out:
            followups.main(["--archives"])
        self.assertEqual(json.loads(out.getvalue()), {
            "closed": ["0", "1", "4"], "unknown": ["3"], "suggest_setup": True})

    def test_records(self):
        self.base.mkdir(parents=True)
        self.csv.write_text(
            "company,role,status,date,notes\n"
            "ACME,dev,no_response,2025-01-01,\n"
            "Acme,Dev,applied,2025-01-02,followed up 2025-01-03 2025年1月5日 2025-02-31 2026-03-01\n"
            "Acme,HR,applied,?,\n"
            "Acme,Dev,withdrawn,2025-01-03,\n", encoding="utf-8")
        before = self.csv.read_bytes()
        args = ["--records", "--user", "示例", "--today", "2025-01-10"]
        with redirect_stdout(io.StringIO()) as out:
            followups.main(args)
        rows = json.loads(out.getvalue())
        self.assertEqual([r["index"] for r in rows], [2, 3])
        self.assertEqual(rows[0]["quiet_days"], 5)
        self.assertEqual(rows[0]["n_followups"], 1)
        self.assertEqual(rows[0]["version"], tracker.row_version(tracker.load(self.csv)[1][1]))
        self.assertNotIn("due", rows[0])
        self.assertIsNone(rows[1]["quiet_days"])
        with redirect_stdout(io.StringIO()) as out:
            followups.main(args + ["--company", "acme", "--role", "dev"])
        self.assertEqual([r["index"] for r in json.loads(out.getvalue())], [1, 2, 4])
        self.assertEqual(self.csv.read_bytes(), before)

    def test_confirmed_row_only_and_no_stale_retry(self):
        self.base.mkdir(parents=True)
        self.csv.write_text(
            "company,role,status,contact_person,extra\n"
            "A,R,applied,,1\nA,R,interview,已有,2\n", encoding="utf-8-sig")
        first, second = followups.records(self.csv, date.today())
        args = dict(day="2025-01-02", detail="面试结束", contact="新称呼", status="no_response")
        updated = tracker.record_outcome(self.csv, 2, second["version"], **args)
        cols, rows = tracker.load(self.csv)
        self.assertEqual(cols, ["company", "role", "status", "contact_person", "extra", "notes"])
        self.assertEqual(first["version"], tracker.row_version(rows[0]))
        self.assertEqual(rows[1]["contact_person"], "已有")
        self.assertEqual(rows[1]["status"], "no response")
        self.assertEqual(rows[1]["notes"], "2025-01-02 面试结束")
        before = self.csv.read_bytes()
        self.assertTrue(before.startswith(bytes.fromhex("efbbbf")))
        self.assertEqual(tracker.record_outcome(self.csv, 2, updated, **args), updated)
        for i in [0, 1, 2, 3]:
            with self.assertRaises(tracker._cli.StaleWrite):
                tracker.record_outcome(self.csv, i, second["version"], **args)
        with self.assertRaises(ValueError):
            tracker.record_outcome(self.csv, 2, updated, day=args["day"], detail="x", status="bad")
        self.assertEqual(self.csv.read_bytes(), before)
        tracker.record_outcome(self.csv, 1, first["version"], day=args["day"],
                               detail="补记", contact="顾问")
        row = tracker.load(self.csv)[1][0]
        self.assertEqual(row["status"], "applied")
        self.assertEqual(row["contact_person"], "顾问")

    def test_closure_is_a_reason_not_a_tracker_status(self):
        self.base.mkdir(parents=True)
        self.csv.write_bytes(b"company,role,status\nA,B,applied\n")
        version = followups.records(self.csv, date.today())[0]["version"]
        args = dict(day="2025-01-03", detail="岗位已关闭", reason="closed")
        with self.assertRaises(ValueError):
            tracker.record_outcome(self.csv, 1, version, status="interview", **args)
        tracker.record_outcome(self.csv, 1, version, status="rejected", **args)
        row = tracker.load(self.csv)[1][0]
        self.assertEqual(row["outcome_reason"], "closed")
        self.assertFalse(followups.assess(row, date.today(), 1)["due"])
        self.assertEqual(followups.records(self.csv, date.today()), [])

    def test_missing_and_broken_are_distinct(self):
        self.base.mkdir(parents=True)
        self.assertEqual(followups.records(self.csv, date.today()), [])
        self.assertFalse(self.csv.exists())
        self.csv.write_bytes(b"company,company\nx,y")
        with self.assertRaises(tracker.Unreadable):
            followups.records(self.csv, date.today())
        for options in (["--role", "x"], ["--all"], ["--company", ""]):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                followups.main(["--records", *options])
