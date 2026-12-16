import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import lint_reference_docs as lint


class ReferenceCoverage(unittest.TestCase):
    def test_all_reference_checks_run_in_ci(self):
        self.assertEqual(len(lint.RULES), 7)
        self.assertEqual(lint.check(ROOT), [])
        for name in ("test_reference_assertions.py", "test_reference_behavior.py"):
            self.assertTrue((ROOT / "tests" / name).is_file())
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf8")
        for cmd in ("python tools/lint_reference_docs.py", "python -m unittest discover"):
            self.assertIn(cmd, ci)
