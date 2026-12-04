"""简历审阅只读已投岗位的描述，同链接多岗要能区分。"""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import applied_jds
import jd_store


class AppliedResumeSources(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.user = self.root / "users" / "alice"
        self.user.mkdir(parents=True)
        root_patch = patch.object(applied_jds, "ROOT", self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)

    def test_only_submitted_role_gets_its_detail_and_snapshot(self):
        url = "https://example.org/shared"
        roles = ["产品运营", "运营"]
        store = self.user / "job_scraper"
        details = store / "details"
        details.mkdir(parents=True)
        seen = {}
        for title in roles:
            key = jd_store.key_for(url, title)
            entry = {"url": url, "title": title, "company": "甲公司"}
            seen[key] = entry
            (details / f"{key}.json").write_text(json.dumps({
                **entry, "description": "岗位职责与要求" * 30, "partial": title == "运营",
            }), encoding="utf-8")
            folder = self.user / "documents" / "applications" / f"甲公司_{title}"
            folder.mkdir(parents=True)
            (folder / "posting.md").write_text(f"原始链接：{url}\n", encoding="utf-8")
        (store / "seen_jobs.json").write_text(json.dumps({"seen": seen}), encoding="utf-8")
        (self.user / "job_search_tracker.csv").write_text(
            f"company,role,status,source\n甲公司,运营,rejected,{url}\n甲公司,产品运营,,{url}\n",
            encoding="utf-8-sig")

        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(applied_jds.main(["--sources", "--user", "alice"]), 0)
        [source] = json.loads(output.getvalue())
        self.assertEqual(source["title"], "运营")
        self.assertTrue(source["partial"])
        self.assertEqual(Path(source["detail"]).stem, jd_store.key_for(url, "运营"))
        self.assertEqual(source["posting"], "documents/applications/甲公司_运营/posting.md")

    def test_manual_records_without_seen_store_and_unusable_detail(self):
        url = "https://example.org/manual"
        folder = self.user / "documents" / "applications" / "乙公司_设计"
        folder.mkdir(parents=True)
        (folder / "posting.md").write_text(f"原始链接：{url}\n", encoding="utf-8")
        details = self.user / "job_scraper" / "details"
        details.mkdir(parents=True)
        (details / f"{jd_store.key_for(url, '设计')}.json").write_text("[]", encoding="utf-8")
        (self.user / "job_search_tracker.csv").write_text(
            f"company,role,status,source\n乙公司,设计,interview,{url}\n丙公司,研发,applied,\n",
            encoding="utf-8")
        archived, missing = applied_jds.review_sources("alice")
        self.assertEqual(archived["posting"], "documents/applications/乙公司_设计/posting.md")
        self.assertIsNone(archived["detail"])
        self.assertIsNone(missing["detail"])
        self.assertIsNone(missing["posting"])
        self.assertEqual(applied_jds.review_sources("bob"), [])
