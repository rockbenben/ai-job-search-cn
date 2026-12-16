import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import scoring
import validate_evaluations as ve


class EvaluationRules(unittest.TestCase):
    def test_profile_weights(self):
        template = (ROOT / "profile.example/candidate.md").read_text(encoding="utf8")
        self.assertEqual(scoring.profile_weights(template), (None, ""))
        header = "## 评分权重\n"
        rows = [f"- **{k}：** {n}" for k, n in zip(scoring.DIM_WEIGHTS, [40, 30, 15, 15])]
        custom = header + "\n".join(rows)
        weights, note = scoring.profile_weights(custom)
        self.assertIn("40/30/15/15", note)
        dims = dict.fromkeys(scoring.DIM_WEIGHTS, 0)
        dims["技能与经验"] = 100
        self.assertEqual(scoring.composite(dims, weights=weights), 40)
        for bad in (custom.replace("40", "39"), custom + "\n" + rows[0], header):
            weights, note = scoring.profile_weights(bad)
            self.assertIsNone(weights)
            self.assertIn("默认", note)

    def test_weights(self):
        dims = dict.fromkeys(scoring.DIM_WEIGHTS, 70)
        dims["薪资与职级"] = None
        salary_only = dict.fromkeys(dims, 0)
        salary_only["薪资与职级"] = 100
        with self.assertRaisesRegex(ValueError, "正权重"):
            scoring.composite(dims, weights=salary_only)

        self.assertEqual(scoring.composite(dims, weights=dict.fromkeys(dims, 25)), 70)
        for value in (True, -1, float("nan"), 0):
            with self.subTest(value=value), self.assertRaises(ValueError):
                scoring.composite(dims, weights=dict.fromkeys(dims, value))

    def test_gate_conflicts(self):
        def check(name, value):
            return ve.rank_errors(dict(status="ranked", rank_score=75,
                                       rank_breakdown={"硬性条件": {name: value}}))
        for value in ("FLAG", "未知", "PASS", "不适用"):
            self.assertEqual(check("工作年限", value), [])
        for name, value in (("任意条件", "FAIL"), ("工作年限", "FAIL"),
                            ("工作年限", "差不多"), ("通勤时长", "FAIL")):
            self.assertTrue(check(name, value))
