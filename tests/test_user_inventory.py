import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import user_inventory as ui


class UserFiles(unittest.TestCase):
    def test_active_user_and_hidden_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            for name in ("alpha", "beta"):
                (root / "users" / name).mkdir(parents=True)
            (root / ".active_user").write_text("alpha")
            (root / "users/alpha/.hidden").write_bytes(b"abc")
            data = ui.preview(root, "alpha")
            self.assertTrue(data["active"])
            self.assertEqual(data["files"], {".hidden": 3})
            self.assertEqual(data["remaining"], ["beta"])
            self.assertFalse(ui.preview(root, "beta")["active"])
            for name in ("..", "alpha/../beta", "alpha.", "beta "):
                with self.assertRaises(ValueError):
                    ui.preview(root, name)

    def test_redirect_is_never_followed(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d).resolve()
            path = base / "redirect"
            path.mkdir()
            with patch.object(Path, "is_symlink", lambda p: p == path):
                with self.assertRaises(ValueError):
                    ui.snapshot(base)
