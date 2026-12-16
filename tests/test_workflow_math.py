"""只使用合成输入。两个工作流中的 JSON 示例也须能直接执行。"""
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import workflow_math as calc


def dims(*scores):
    return dict(zip(calc.DIMENSIONS, scores))


class SkillDemand(unittest.TestCase):
    def test_merge_sources_and_keep_unscored_evidence(self):
        result = calc.skills({"jobs": [
            {"id": "1", "skills": ["A", "A", "B"], "score": 64},
            {"id": "1", "skills": ["A"], "advanced": ["A"]},
            {"id": "2", "skills": ["B", "A"], "score": 50},
            {"id": "3", "skills": ["B"], "score": None},
            {"id": "4", "skills": [], "score": 99},
        ]})
        self.assertEqual((result["total"], result["unscored"]), (4, 1))
        b, a = result["skills"]
        self.assertEqual((b["skill"], b["points"], b["count"]), ("B", 1.3, 3))
        self.assertEqual((a["count"], a["advanced_count"], a["advanced"]), (2, 1, ["1"]))

    def test_bad_evidence_does_not_get_counted(self):
        job = {"id": "same", "skills": ["A"], "score": 62}
        for change in ({"score": 61}, {"score": True}, {"score": 101}, {"id": ""},
                       {"advanced": ["X"]}, {"skills": "A"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                calc.skills({"jobs": [job, {**job, **change}]})


class OfferMath(unittest.TestCase):
    def test_annual_and_personal_range(self):
        result = calc.offers({
            "current": {"monthly": 10000}, "floor": 150000, "expected": [165000, 210000],
            "offers": [{"id": "A", "pay": {"monthly": 12000, "months": 13},
                        "probation": {"monthly": 10000, "months": 6, "paid_pct": 80}}]})
        self.assertEqual(result["assumed_12"], ["current"])
        self.assertEqual(result["target_range"], [165000, 187500])
        self.assertEqual(result["opening"], 210000)
        row = result["offers"][0]
        self.assertEqual((row["annual"], row["raise_pct"], row["probation_loss"]), (156000, 30, 12000))
        self.assertFalse(row["below_floor"])

    def test_pairwise_inclusive_boundaries_and_disclosure(self):
        result = calc.offers({"floor": 105000, "offers": [
            {"id": "A", "pay": 105000, "dims": dims(80, 80, 80, 80)},
            {"id": "B", "pay": 100000, "dims": dims(75, 75, 75, 75)},
            {"id": "C", "pay": 105000.01, "dims": dims(81, 81, 81, 81)}]})
        self.assertEqual(len(result["pairs"]), 3)
        first, _, last = result["pairs"]
        self.assertTrue(first["check_terms"] and first["tied"])
        self.assertFalse(last["check_terms"])
        self.assertFalse(last["tied"])
        self.assertFalse(result["offers"][0]["below_floor"])
        self.assertTrue(result["offers"][1]["below_floor"])
        self.assertIsNone(result["offers"][1]["raise_pct"])

    def test_default_and_personal_weights(self):
        data = {"offers": [{"id": "A", "pay": 200000, "dims": dims(100, 0, 0, 0)},
                           {"id": "B", "pay": None}]}
        default = calc.offers(data)
        self.assertEqual(default["offers"][0]["score"], 30)
        self.assertIsNone(default["pairs"][0]["tied"])
        self.assertIsNone(default["pairs"][0]["check_terms"])
        custom = calc.offers(dict(data, weights=dims(70, 10, 10, 10)))
        self.assertEqual(custom["offers"][0]["score"], 70)
        self.assertEqual(calc.offers(data), default)

    def test_invalid_pay_and_dimensions(self):
        job = {"id": "A", "pay": 200000}
        for args in ({"offers": []}, {"weights": dims(25, 30, 40, 35)}, {"current": 0},
                     {"expected": [2, 1]}, {"offers": [job, job]},
                     {"offers": [dict(job, dims=dims(100, 80))]},
                     {"offers": [dict(job, pay={"monthly": 10000, "months": 0})]}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                calc.offers({"offers": [job], **args})


class WorkflowExamples(unittest.TestCase):
    def test_reject_bad_json_without_partial_results(self):
        for bad in ("not json", "[]", '{"offers":[{"id":"A","pay":0}]}'):
            proc = subprocess.run([sys.executable, "-B", "tools/workflow_math.py", "offers"],
                                  input=bad, encoding="utf-8", cwd=ROOT, capture_output=True)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout, "")
            self.assertNotIn("Traceback", proc.stderr)

    def test_examples_are_executable(self):
        for name, mode in (("offer", "offers"), ("upskill", "skills")):
            doc = (ROOT / "workflows" / f"job-{name}.md").read_text(encoding="utf-8")
            self.assertIn(f"python tools/workflow_math.py {mode}", doc)
            sample = re.search(r"```json\n(.*?)\n```", doc, re.S).group(1)
            proc = subprocess.run([sys.executable, "-B", "-X", "utf8", "tools/workflow_math.py", mode],
                                  input=sample, encoding="utf-8", cwd=ROOT, capture_output=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(json.loads(proc.stdout)[mode])
