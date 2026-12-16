import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import browser_results as br


class PortalEvidence(unittest.TestCase):
    def test_scope_and_identity(self):
        for site, host in br.DOMAINS.items():
            def verify(url):
                return br.verified_search(dict(url=url, city="甲", query="乙", state="empty"), site, "乙", "甲", [])
            self.assertTrue(verify("https://" + host + "/search"))
            for bad in ("user@" + host, host + ".example.org", host + ":bad"):
                self.assertFalse(verify("https://" + bad + "/search"))
