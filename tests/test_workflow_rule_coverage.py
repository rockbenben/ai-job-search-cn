import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import lint_agent_docs as lint
import export_web_data as ex


class WorkflowGates(unittest.TestCase):
    def test_existing_rules_have_tools_and_tests(self):
        self.assertEqual(lint.check(ROOT), [])
        self.assertEqual(set(lint.GATES), {"expand", "html-report", "add-template", "notion-sync",
                                           "user", "refresh", "cv", "dashboard", "reset"})
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf8")
        for cmd in ("python tools/lint_agent_docs.py", "python -m unittest discover"):
            self.assertIn(cmd, ci)

    def test_only_today_can_be_undone_and_corruption_is_preserved(self):
        with tempfile.TemporaryDirectory() as d, patch.object(ex, "ROOT", Path(d).resolve()):
            path = ex.resume_refresh_file("demo")
            ex.set_resume_refreshed("demo", "BOSS", "2000-01-01")
            old = path.read_bytes()
            self.assertFalse(ex.set_resume_refreshed("demo", "BOSS", "")["ok"])
            self.assertEqual(path.read_bytes(), old)
            ex.set_resume_refreshed("demo", "BOSS")
            with patch.object(ex._cli, "atomic_write") as write:
                ex.set_resume_refreshed("demo", "BOSS")
                write.assert_not_called()
            self.assertTrue(ex.set_resume_refreshed("demo", "BOSS", "")["ok"])
            path.write_bytes(b"{")
            self.assertFalse(ex.set_resume_refreshed("demo", "BOSS")["ok"])
            self.assertEqual(path.read_bytes(), b"{")
