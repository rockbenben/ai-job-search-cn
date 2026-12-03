import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from browser_context import browser_context


class DefaultBrowser(unittest.TestCase):
    def test_chooses_registered_browser_and_default_profile_over_last_used(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder, "Microsoft/Edge/User Data/Local State")
            state.parent.mkdir(parents=True)
            state.write_text(json.dumps({"profile": {
                "last_used": "Profile 2",
                "info_cache": {"Profile 2": {"name": "其他"}, "Default": {"name": "日常"}},
            }}), encoding="utf-8")
            self.assertEqual(browser_context("MSEdgeHTM", folder),
                             {"browser": "Edge", "profileDirectory": "Default", "profileName": "日常"})
            self.assertEqual(browser_context("ChromeHTML.ABC", folder), {"browser": "Chrome"})
            state.write_text("{}", encoding="utf-8")
            self.assertEqual(browser_context("MSEdgeHTM", folder), {"browser": "Edge"})
            self.assertEqual(browser_context("", folder), {"browser": None})
