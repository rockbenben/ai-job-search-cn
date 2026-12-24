# -*- coding: utf-8 -*-
"""核对每批执行的审计范围、执行顺序和补存路径。"""
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
from _live import user_or_skip  # noqa: E402
import audit_pipeline as ap  # noqa: E402
from tests._batch_rules import per_batch, checklist

RANK = (ROOT / "workflows" / "job-rank.md").read_text(encoding="utf-8")
AUTO = (ROOT / "workflows" / "job-auto.md").read_text(encoding="utf-8")


def audit_terms():
    return checklist(RANK)[-1].removeprefix("python tools/audit_pipeline.py --only ")


class TheFilterWorks(unittest.TestCase):
    def test_every_term_matches_a_real_check(self):
        """写错一个字就跑 0 条 —— 而 0 条检查全过，看起来和真的全过一样。"""
        names = [n for n, _ in ap.CHECKS]
        for term in audit_terms().split(","):
            with self.subTest(term=term):
                self.assertTrue([n for n in names if term in n],
                                f"没有名字含「{term}」的检查")

    def test_it_runs_fewer_than_everything(self):
        """筛出来的得是**一小撮**，否则「每批跑」就成了每批跑全量。"""
        from unittest.mock import Mock, patch
        probes = {fn: Mock(return_value=[]) for _, fn in ap.CHECKS}
        checks = [(name, probes[fn]) for name, fn in ap.CHECKS]
        with (patch.object(ap, "CHECKS", checks), patch.object(ap, "_USER", []),
              patch.object(ap, "load", return_value=({}, {}))):
            ap.run("fixture", only=audit_terms())
        ran = {fn for fn, probe in probes.items() if probe.called}
        self.assertLess(len(ran), len(ap.CHECKS) // 4)
        for fn in (ap.check_claimed_reads_are_stored, ap.check_jd_read_but_not_stored):
            probes[fn].assert_called_once_with({}, {})

    def test_an_unknown_term_says_so_instead_of_passing(self):
        """名字不存在时要报错并列出全部名字，不能静默返回「全过」。"""
        user_or_skip()   # 没有真实数据可读时 skip（见 tests/_live.py）
        r = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "audit_pipeline.py"),
             "--only", "这个名字不存在"],
            capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("这个名字不存在", r.stdout)
        for name, _ in ap.CHECKS:
            self.assertIn(name, r.stdout)


class TheListLivesInExactlyOnePlace(unittest.TestCase):
    def test_the_rank_step_owns_the_list(self):
        commands = checklist(RANK)
        self.assertRegex(commands[-1], r"^python tools/audit_pipeline\.py --only \S+$")
        tools = [c.split()[1].split("/")[-1] for c in commands]
        self.assertEqual(list(dict.fromkeys(tools)), [
            "writeback.py", "jd_store.py", "prescreen.py", "score.py", "audit_pipeline.py"])
        for cmd in ("writeback.py --apply", "jd_store.py --merge --apply", "score.py --apply"):
            self.assertIn("python tools/" + cmd, commands)

    def test_audit_closes_the_batch_and_missing_body_can_be_saved_immediately(self):
        import re
        commands = checklist(RANK)
        self.assertEqual(commands[-2], "python tools/score.py --deep --apply")
        follow_up = re.split(r"(?m)^#{1,6}\s+", RANK.split(commands[-1], 1)[1])[0]
        self.assertRegex(follow_up, r"(?:每批|当批|本批)[\s\S]*JD[\s\S]*jd_store\.py --save <职位链接> --apply")
        self.assertRegex(follow_up, r"(?:丢失|不在手里|重新打开|重开页面|跨批.*失效)")

    def test_the_auto_run_does_not_re_list_them(self):
        import re
        section = per_batch(AUTO)
        self.assertIsNotNone(re.search(r"\baudit_pipeline(?:\.py)?\b", section))
        for tool in ("audit_pipeline", "score", "prescreen", "writeback", "jd_store"):
            self.assertNotRegex(section, rf"(?:python\s+tools/{tool}\.py\b|{tool}(?:\.py)?[^。\n]*? --apply\b)")

    def test_numbered_references_are_optional_but_must_resolve(self):
        from tests._batch_rules import validate_batch_links
        validate_batch_links(AUTO, RANK)
        import re
        next_number = 1 + max(map(int, re.findall(r"(?m)^## Step (\d+)", RANK)))
        rank = f"## Step {next_number}：改名\n" + "\n".join(("```", *checklist(RANK), "```"))
        for ref in ("", f"Step {next_number}"):
            validate_batch_links(f"逐批执行 job-rank.md {ref} 的 score.py", rank)
        with self.assertRaises(ValueError):
            validate_batch_links(f"逐批执行 job-rank.md Step {next_number + 1} 的 score.py", rank)

    def test_frequency_and_reference_must_agree_locally(self):
        clause = "逐批执行 job-rank.md 的 score.py 复算"
        self.assertIn("score.py", per_batch("### 新标题\n" + clause))
        for broken in ("无需" + clause, clause.replace("逐批", "收尾时"),
                       clause.replace(" 的 ", "\n### 无关节\n"), clause + "\n## 重复\n" + clause):
            with self.assertRaises(ValueError):
                per_batch(broken)


if __name__ == "__main__":
    unittest.main()
