"""投递前首条消息的生成示例、检查与清理应一致。"""
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import _cli
import check_outreach
import trim_opening


class PreSubmissionGreeting(unittest.TestCase):
    def test_role_examples_are_ready_for_chat(self):
        doc = (ROOT / "workflows/reference/06-outreach-templates.md").read_text(encoding="utf8")
        examples = doc.split("下列示例仅示范语气")[1].split("### 对方先开口")[0]
        messages = [line.split("「")[1].split("」")[0] for line in examples.splitlines()
                    if line.startswith("- ")]
        self.assertEqual(len(messages), 3)
        for msg in messages:
            self.assertEqual(_cli.greeting_problems(msg), [])
            self.assertEqual(trim_opening.trim(msg)[0], "")
            self.assertEqual(trim_opening.drop_when_available(msg)[0], "")

    def test_resume_status_is_channel_specific(self):
        for tail in ("简历附上", "已投递", "我已经发了简历", "请您查收", "简历已发送", "已发简历", "简历在附件",
                     "欢迎看看我的简历", "详细经历都在简历里，方便的话您看一下"):
            msg = "您好，我做过商家后台。" + tail + "。"
            self.assertTrue(check_outreach.problems_in("## 打招呼开场白\n" + msg), tail)
            self.assertFalse(check_outreach.problems_in("## 邮件\n" + msg), tail)

    def test_invitation_needs_a_reason(self):
        self.assertTrue(_cli.greeting_problems("您好，我想应聘产品经理，方便聊聊吗？"))
        self.assertFalse(_cli.greeting_problems("您好，看到贵司在招产品经理，我做过商品批量导入。方便聊聊吗？"))
        self.assertTrue(_cli.greeting_problems("您好，我没有医疗行业经验。"))

    def test_cleanup_preserves_salutation_and_mixed_sentences(self):
        body = "我想应聘电商产品经理。之前我负责商家后台，把商品上架从逐条填写改成了批量导入。希望有机会交流。"
        self.assertEqual(trim_opening.drop_when_available("您好，我随时到岗。" + body)[0],
                         "您好，" + body)
        mixed = "您好，我做过支付系统，随时到岗。" + body
        self.assertFalse(trim_opening.drop_when_available(mixed)[0])

    def test_target_is_an_advisory_limit(self):
        out = io.StringIO()
        with patch("sys.stdin", io.StringIO("您好，我做过" + "商品管理" * 23)), redirect_stdout(out):
            self.assertEqual(check_outreach.main(["--stdin"]), 0)
        self.assertIn("50–90", out.getvalue())
        self.assertTrue(_cli.greeting_problems("您好，" + "商" * 201))
