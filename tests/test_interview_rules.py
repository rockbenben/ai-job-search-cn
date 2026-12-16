import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import interview


class InterviewRules(unittest.TestCase):
    def test_stage_and_optional_star(self):
        qa = dict(q="问题", a="原话", feedback="再具体些")
        data = dict(stage="业务面", scene="面试", qa=[qa])
        self.assertEqual(interview.render_round(data)[0], "业务面")
        for stage in ("第2关", "第二轮", "第 2 轮"):
            with self.assertRaises(ValueError):
                interview.render_round(dict(data, stage=stage))
        qa["star"] = dict(S="背景", T="任务", A="行动", R="结果")
        self.assertIn("结果", str(interview.render_round(data)))
        qa["star"]["R"] = " "
        with self.assertRaises(ValueError):
            interview.render_round(data)
