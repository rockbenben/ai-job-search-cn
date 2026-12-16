import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import tempfile
import lint_reference_docs as lint


class ReferenceLint(unittest.TestCase):
    def test_broken_bindings_and_links_fail(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for path in ("workflows/reference", "tools", "tests"):
                (root / path).mkdir(parents=True)
            for stem, (target, suite) in lint.RULES.items():
                module, func = target.split(".")
                doc = root / "workflows/reference" / (stem + ".md")
                doc.write_text(f"# Example\n## Check\ntools/{module}.py\n", encoding="utf8")
                tool = root / "tools" / (module + ".py")
                tool.write_text(f"def {func}(): pass\n")
                test = root / "tests" / ("test_" + suite + ".py")
                test.write_text("def test_example(): pass\n")
            self.assertEqual(lint.check(root), [])
            for path, invalid in ((doc, "# Example\n## Missing\ntools/missing.py"),
                                  (tool, "def wrong(): pass"), (test, "# no tests"),
                                  (doc, "# Title only")):
                before = path.read_bytes()
                path.write_text(invalid, encoding="utf8")
                self.assertTrue(lint.check(root))
                path.write_bytes(before)
            self.assertEqual(lint.check(root), [])
