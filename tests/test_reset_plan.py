import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import reset_plan as rp


class ResetPlan(unittest.TestCase):
    def test_scopes_and_keep_list(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d).resolve()
            keep = ["reports/a", "documents/README.md", "profile/hr-answers.md", "resume/main.typ",
                    "documents/other/x", "job_search_tracker.csv"]
            docs = ["documents/" + k + "/nested/test" for k in
                    ("cv", "linkedin", "diplomas", "references", "postings", "applications")]
            profiles = ["profile/" + k + ".md" for k in
                        ("behavioral", "candidate", "interview-star", "search-queries")]
            for rel in keep + docs + profiles:
                (base / rel).parent.mkdir(parents=True, exist_ok=True)
                (base / rel).touch()
            for scope in ("profile", "documents", "all"):
                data = rp.plan(base, scope)
                self.assertEqual(sorted(data["remove"]), [] if scope == "profile" else sorted(docs))
                self.assertEqual(data["replace"], [] if scope == "documents" else profiles)
                self.assertTrue(set(keep) <= set(data["keep"]))
                self.assertEqual(len(data["keep"] + data["remove"] + data["replace"]), 16)
            (base / docs[0]).write_text("changed")
            self.assertNotEqual(data["version"], rp.plan(base, "all")["version"])
            with self.assertRaises(ValueError):
                rp.plan(base, "")
