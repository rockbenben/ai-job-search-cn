import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import template_registry as registry


class Templates(unittest.TestCase):
    def test_path_and_metadata(self):
        for bad in ("..", "default", "../cv", "C:/bad", "ab\ncd"):
            with self.assertRaises(ValueError):
                registry.location(ROOT, "cv", bad)
        with self.assertRaises(ValueError):
            registry.manifest("cv", "demo", [])
        for kwargs in (dict(engine="sh"), dict(pages=True), dict(fonts=""), dict(rules="a\nb")):
            with self.assertRaises(ValueError):
                registry.manifest("cv", "demo", dict({"fonts": "系统", "rules": "黑白"}, **kwargs))

    def test_validate_engine_source_and_page_ceiling(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            folder = registry.location(root, "cv", "demo")
            folder.mkdir(parents=True)
            doc = registry.manifest("cv", "demo", dict(fonts="系统", rules="黑白"))
            (folder / "TEMPLATE.md").write_text(doc, encoding="utf8")
            with self.assertRaises(ValueError):
                registry.validate(root, "cv", "demo")
            (folder / "template.typ").write_text("sample")
            with patch.object(registry.shutil, "which", return_value=None):
                with self.assertRaises(ValueError):
                    registry.validate(root, "cv", "demo")
            with patch.object(registry.shutil, "which", return_value="typst"), \
                    patch.object(registry.verify_pdf, "count_pages", side_effect=[1, 2, 3]):
                for _ in range(2):
                    self.assertEqual(registry.validate(root, "cv", "demo", "sample.pdf")["pages"], 2)
                with self.assertRaises(ValueError):
                    registry.validate(root, "cv", "demo", "sample.pdf")
