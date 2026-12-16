import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import notion_sync as ns


class NotionPlan(unittest.TestCase):
    def setUp(self):
        self.job = dict(company="Example", title="开发", rank_score=60, status="ranked",
                        rank_verdict="粗筛：值得投", url="https://example.org/a", fit="high")
        self.row = dict(company="EXAMPLE", role="开发", status="interview",
                        notes="私密备注", cv_file=r"C:\private\cv.pdf", contact_person="私人联系人")

    def test_threshold_and_tracker_priority(self):
        entries = {"a": self.job}
        self.assertIsNone(ns.plan(entries, [])[0]["Channel"])
        self.assertEqual(ns.plan(entries, [], 61), [])
        self.assertEqual(ns.plan(entries, [])[0]["Verdict"], "值得投")
        data, = ns.plan(entries, [self.row, self.row], 61)
        self.assertEqual((data["Status"], data["Key"], data["CV file"]), ("约面了", "a", "cv.pdf"))
        for hidden in ("private", "私密备注", "私人联系人"):
            self.assertNotIn(hidden, str(data))
        self.assertEqual(ns.plan({}, [self.row])[0]["Key"], "example_开发")

    def test_only_allowed_properties_are_updated(self):
        data, = ns.plan({"a": self.job}, [])
        self.assertTrue(ns.operation(data, 0)["body"])
        update = ns.operation(data, 1)
        self.assertEqual(set(update["properties"]), set(ns.UPDATE))
        self.assertFalse(update["body"])
        self.assertTrue(ns.operation(data, 1, True)["body"])
        with self.assertRaises(ValueError):
            ns.operation(data, 2)
        with self.assertRaises(ValueError):
            ns.plan({"a": self.job, "b": self.job}, [self.row])

    def test_no_score_filter_does_not_include_unranked(self):
        jobs = {"a": dict(self.job, status="new"), "b": dict(self.job, rank_score=20)}
        self.assertEqual([r["Key"] for r in ns.plan(jobs, [], None)], ["b"])
        self.assertEqual(ns.plan({}, []), [])
        with self.assertRaises(ValueError):
            ns.plan({}, [dict(self.row, status="invalid")])
