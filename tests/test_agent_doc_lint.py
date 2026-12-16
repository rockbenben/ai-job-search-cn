import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import lint_agent_docs as lint


class DocumentChecks(unittest.TestCase):
    def test_invalid_reference_duplicate_and_fence(self):
        check = lambda s: lint.check_text(ROOT, Path("sample.md"), s)
        self.assertEqual(check("python tools/serve.py"), [])
        self.assertTrue(check("python tools/no_such_tool.py"))
        self.assertTrue(check("workflows/job-missing.md"))
        self.assertTrue(check("重复" * 51 + "\n" + "重复" * 51))
        self.assertTrue(check("~~~bash\ntext"))

    def test_tool_link_is_required(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "workflows").mkdir()
            for name, (module, _) in lint.GATES.items():
                (root / "workflows" / f"job-{name}.md").write_text(f"python tools/{module}.py")
            self.assertEqual(lint.check_wiring(root), [])
            (root / "workflows/job-reset.md").write_text("missing")
            self.assertEqual(len(lint.check_wiring(root)), 1)

    def test_missing_implementation_or_tests_fail(self):
        with tempfile.TemporaryDirectory() as d:
            errors = lint.check(Path(d))
            for expected in ("test_application_report.py", "reset_plan.py", "job-expand.md"):
                self.assertTrue(any(expected in error for error in errors))
