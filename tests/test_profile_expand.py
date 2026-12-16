import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from datetime import date
import profile_expand as pe


class Expansion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.cv = self.base / "profile/candidate.md"
        self.cv.parent.mkdir()
        self.cv.write_text("## 技能\n### 工具\n## 作品与项目的分层\n", encoding="utf8")
        self.entry = dict(group="工具", text="制图", confirmed=True, source="旧简历")
        self.day = date(2026, 1, 1)

    def test_rank_guard_no_sources_and_profile_link(self):
        with patch.object(pe.doctor, "profile_gaps", return_value={"block": ["工作经历"]}) as gaps:
            with self.assertRaises(ValueError):
                pe.inspect_sources(self.base)
            gaps.assert_called_once_with(self.base, "rank")
        self.assertEqual(pe.inspect_sources(self.base), {"sources": [], "has_links": False})
        self.cv.write_text("https://example.org", encoding="utf8")
        self.assertTrue(pe.inspect_sources(self.base)["has_links"])

    def test_inventory_deduplicates_content_and_excludes_postings(self):
        for kind in ("cv", "linkedin", "postings", "applications"):
            folder = self.base / "documents" / kind
            folder.mkdir(parents=True)
            (folder / "test.txt").write_text("abc")
        self.assertEqual(pe.sources(self.base), [["cv/test.txt", "linkedin/test.txt"]])

    def test_review_is_read_only_and_requires_confirmation(self):
        before = self.cv.read_bytes()
        item, = pe.prepare(self.base, [self.entry], self.day)
        self.assertEqual(item["section"], "工具")
        self.assertIn("2026-01-01 /job-expand · 旧简历", item["content"])
        for change in (dict(confirmed=1), dict(source=" "), dict(text="x\n## 技能"), dict(group="未知")):
            with self.assertRaises((ValueError, KeyError)):
                pe.prepare(self.base, [dict(self.entry, **change)], self.day)
        self.assertEqual(self.cv.read_bytes(), before)

    def test_disclosure_required_and_skip_uninitialized_behavior(self):
        project = dict(self.entry, group="项目", track="产品", start="2024", claim="验证")
        for item in (dict(project, disclosure="未定"), dict(self.entry, group="协作与行为", section="概述")):
            with self.assertRaises(ValueError):
                pe.prepare(self.base, [item], self.day)
        row, = pe.prepare(self.base, [dict(project, disclosure="只能脱敏")], self.day)
        self.assertTrue(row["content"].endswith("只能脱敏 |"))
        self.assertEqual(row["section"], "作品与项目的分层")
