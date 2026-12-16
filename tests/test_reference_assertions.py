"""文档改写应保持检查有效，历史文案不能成为接口。"""
import unittest
from tests.test_reference_behavior import web
import lint_reference_docs as lint


class ReferenceAssertions(unittest.TestCase):

    def test_analysis_follows_module_level_document_aliases(self):
        source = ('path = root / "06-outreach-templates.md"\n'
                  'guide = path.read_text()\n'
                  'self.assertIn("实测有 12 份", guide[:500])')
        self.assertEqual(lint.prose_assertions(source), [3])

    def test_history_and_stable_fields(self):
        prefix = 'EVAL = Path("04-job-evaluation.md").read_text()\n'
        for expr in ('self.assertIn("实测有 17 份", EVAL)',
                     'self.assertRegex(EVAL, "2024-01-02")',
                     'self.assertEqual(EVAL.strip(), "第一版要求")'):
            self.assertEqual(lint.prose_assertions(prefix + expr), [2])
        for expr in ('self.assertIn("### 评分明细", EVAL)',
                     'self.assertIn("2024-01-02", actual)',
                     'self.assertIn("tools/scoring.py", EVAL)'):
            self.assertFalse(lint.prose_assertions(prefix + expr))

    def test_context_does_not_change_question_extraction(self):
        for intro in ("历史统计已过期", "给求职者的建议", ""):
            for ending in ("", "### 建议\n- 先确认地址"):
                text = f"{intro}\n### 投前必问\n- 是否有夜班？\n{ending}"
                self.assertEqual(web.parse_ask_before(text), ["是否有夜班？"])
