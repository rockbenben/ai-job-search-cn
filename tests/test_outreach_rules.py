import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import check_outreach as co


class ChannelRules(unittest.TestCase):
    def test_duplicate_section_cannot_hide_a_second_message(self):
        for heading, _ in co.SECTIONS:
            text = f"## {heading}\n你好，想了解岗位。\n"
            self.assertFalse(co.problems_in(text))
            self.assertTrue(co.problems_in(text * 2))
        self.assertTrue(co.problems_in("## 打招呼开场白\n" + "字" * 201))
