"""可投却没有材料的审计必须与手动批量名单一致。"""
import json
import tempfile
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import audit_pipeline as ap  # noqa: E402

SRC = (ROOT / "tools" / "audit_pipeline.py").read_text(encoding="utf-8")


def _seg() -> str:
    i = SRC.index("def check_sellable_without_materials(")
    return SRC[i:SRC.index("\ndef ", i + 10)]


class ItReportsTheRealThing(unittest.TestCase):
    def _run(self, jobs):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            snap = Path(tmp) / "data.json"
            snap.write_text(json.dumps({"activeUser": "test", "jobs": jobs}), encoding="utf-8")
            with (patch.object(ap._cli, "dashboard_dir", return_value=snap.parent),
                  patch.object(ap._cli, "pick_user", return_value="test")):
                return ap.check_sellable_without_materials({}, None)

    def test_audit_and_batch_exclude_the_same_jobs(self):
        from export_web_data import batch_plan
        good = dict(id="key", verdict="粗筛：值得投", score=73, company="样例")
        for field in ("dupOf", "evaluated", "evaluationSaved", "materials", "applied",
                      "skipped", "expired", "unrelated"):
            with self.subTest(field=field):
                jobs = [dict(good, **{field: True})]
                result = bool(self._run(jobs))
                self.assertEqual(result, bool(batch_plan(jobs, "strong")))
                self.assertEqual(result, field == "unrelated")

    def test_it_fires_on_a_sellable_job_with_no_materials(self):
        got = self._run([{"company": "蓝湾智投科技", "title": "AI产品经理",
                          "verdict": "粗筛：值得投", "score": 60}])
        self.assertTrue(got, "可投档、没材料，却一个字都没报")
        self.assertIn("可投档却没材料", got[0][1])
        self.assertIn("/job-apply", got[0][2], "没给该敲的那条命令")

    def test_a_duplicate_posting_is_not_reported(self):
        """**这就是第一版误报的那个形状。** 重复挂牌的材料在主贴那边。"""
        got = self._run([{"company": "蓝湾智投科技", "title": "AI产品经理",
                          "verdict": "粗筛：值得投", "score": 74,
                          "dupOf": "jd0000"}])
        self.assertEqual(got, [], "把重复挂牌当成了漏网的")

    def test_the_other_five_exclusions_hold(self):
        for k in ("evaluated", "materials", "applied", "skipped", "expired"):
            with self.subTest(excluded=k):
                got = self._run([{"company": "蓝湾智投科技", "title": "AI产品经理",
                                  "verdict": "粗筛：值得投", "score": 60, k: True}])
                self.assertEqual(got, [], f"「{k}」这一条没排掉")

    def test_the_weaker_bands_are_not_reported(self):
        """「可以考虑」按框架是「先问清楚再决定」，它没有材料是**正常**的 ——
        要连它一起备料是显式动作（`/job-apply 可以考虑`）。"""
        for v in ("粗筛：可以考虑", "不建议", "跳过", "不满足硬性条件（英语）"):
            with self.subTest(verdict=v):
                got = self._run([{"company": "蓝湾智投科技", "title": "AI产品经理",
                                  "verdict": v, "score": 55}])
                self.assertEqual(got, [], f"「{v}」这一档不该被催出材料")


class ItSelectsFromTheSnapshotNotTheStore(unittest.TestCase):
    def test_it_reads_the_snapshot(self):
        seg = _seg()
        self.assertIn("data.json", seg, "没读快照 —— 那就拿不到 dupOf")
        self.assertIn("dupOf", seg)

    def test_it_does_not_re_filter_the_store(self):
        """`seen` 那个入参在这条检查里应当**不被使用** —— 一用就是又筛一遍。"""
        seg = _seg()
        body = seg.split('"""', 2)[-1]
        self.assertNotIn("seen.values()", body,
                         "又从 seen_jobs.json 自己筛了一遍 —— job-apply 第 0 步明令禁止")

    def test_the_predicates_come_from_one_place(self):
        """判词那两个谓词走正本，不在这儿另写一份档位表。"""
        seg = _seg()
        self.assertIn("material_candidates", seg)
        self.assertIn("needs_initial_evaluation", seg)


class ItIsRegistered(unittest.TestCase):
    def test_the_check_is_in_the_list(self):
        """挂进清单才会跑。清单是 `(标题, 函数)` 的元组表，
        所以判据是「函数名出现在 def 之外的地方」，不是找某个变量名。"""
        uses = [ln for ln in SRC.splitlines()
                if "check_sellable_without_materials" in ln
                and not ln.lstrip().startswith("def ")]
        self.assertTrue(uses, "写了检查却没挂进自检清单 —— 那它永远不会跑")
        self.assertTrue(any("(" in ln and "," in ln for ln in uses),
                        f"没看到它被登记成一行清单项：{uses}")


if __name__ == "__main__":
    unittest.main()
