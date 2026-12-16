import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import check_outreach as co


class WritingRules(unittest.TestCase):
    def test_external_text_only(self):
        for heading, _ in co.SECTIONS:
            with self.subTest(heading=heading):
                self.assertTrue(co.problems_in(f"## {heading}\n我是[YOUR_NAME]，想了解设计岗位。"))
        self.assertFalse(co.problems_in("## 邮件\n我参与过界面设计。\n## 自检\n[YOUR_NAME]"))
