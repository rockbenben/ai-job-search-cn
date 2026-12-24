# -*- coding: utf-8 -*-
"""审计报了 14 份深评判错，给的修法是 `/job-rank --all` —— 那条命令改不到深评。

`check_years_gate_vs_platform_field` 的第三档（「年限门挡掉的其实是领域经验」）
读的是 `documents/applications/*/evaluation.md`：那个 FAIL 写在深评文件里。
而 `/job-rank --all` 只重写职位库的 `rank_*`，**深评文件一个字不动**
（写它的是 `/job-apply`；`job-rank.md` 自己划的边界就是「`/job-rank` 从不写
投递目录」）。

实测活动用户 2026-08-25，那 14 份：

    evaluated=True                 14/14   ← requeue 按设计一律不碰
    status=skipped                  1/14   ← `--all` 明写不覆盖 skipped
    面板硬性条件表仍写 `fail`      14/14   ← 那张表就是从 evaluation.md 出的

也就是说：照那条建议跑一遍，用户点开岗位看到的「工作年限 · 不满足」原封不动。

## 同一份文件里早就有正确的说法

`check_unknown_months_is_not_a_death_sentence` 的判词写着
「修：对这几个岗逐个跑 /job-apply <职位链接> 重评（/job-rank --all 只改粗筛，
改不到深评）」，它的 docstring 也写着同一句。**一个流程两条相反的规则** ——
这一条把分叉的那半接了回去。

## 顺带补上的两处

- 「年限门挡掉了他年限够的岗」原来报完 11 个就收尾，**一条命令都没给**。
  而它是两批：6 个粗筛判的（`--requeue-unfounded --apply` 一条搞定）、
  5 个深评判的（只能逐个 `/job-apply`）。混成一条写，就有一半人改不动。
- `--requeue-unfounded` 只说「会放回 6 个」，故意没动的那批**一个字没提**。
  现在报出来，而且取的是**并集不是和**：两档实测 5 与 14，交集 4 个 ——
  相加会报 19，真数是 15。
"""
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import audit_pipeline as ap  # noqa: E402
import _cli  # noqa: E402

def _live():
    """现算：活动用户那份真库跑出来的三档年限判词。"""
    p = ROOT / ".active_user"
    if not p.is_file():
        raise unittest.SkipTest("没有活动用户")
    user = _cli.pick_user("", root=ROOT)
    seen, details = ap.load(user)
    ap._USER[:] = [user]
    return user, seen, details


class AuditRepairRoutes(unittest.TestCase):
    """Use the CLI and real files so a hint cannot claim a repair the tool never makes."""

    def setUp(self):
        import tempfile
        from unittest.mock import patch
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = pathlib.Path(tmp.name)
        for module in (_cli, ap):
            self.enterContext(patch.object(module, "ROOT", root))
        self.enterContext(patch.object(ap, "_USER", ["demo"]))
        self.enterContext(patch.object(ap, "_REQUEUE_SKIPPED", []))
        self.user = root / "users/demo"
        self.path = self.user / "job_scraper/seen_jobs.json"
        self.path.parent.mkdir(parents=True)
        profile = self.user / "profile/candidate.md"
        profile.parent.mkdir()
        profile.write_text("工作年限：总共 12 年，其中相关工作 3 年", encoding="utf-8")
        self.assertEqual(ap._candidate_years(), (12, 3))

    def entry(self, key, years="3-5年", deep=False):
        return dict(url="https://example.org/" + key, title=key, workYears=years,
                    evaluated=deep, status="skipped", rank_verdict="硬门 FAIL (工作年限)")

    def evaluation(self, row, requirement, state="FAIL"):
        path = self.user / "documents/applications" / row["title"] / "evaluation.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"职位链接：{row['url']}\n| 工作年限 | {state} | {requirement} |\n",
                        encoding="utf-8")
        return path

    def cli(self, rows, *flags):
        import io
        from contextlib import redirect_stdout
        self.path.write_text(json.dumps({"seen": rows}), encoding="utf-8")
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(ap.main(["--user", "demo", "--requeue-unfounded", *flags]), 0)
        return output.getvalue(), json.loads(self.path.read_text(encoding="utf-8"))["seen"]

    def test_platform_and_domain_errors_have_different_repairs(self):
        row = self.entry("item", "经验不限", True)
        self.evaluation(row, "5 年以上市场营销经验")
        card, domain = ap.check_years_gate_vs_platform_field({"item": row}, {})
        self.assertIn("/job-rank --all", card[2])
        self.assertNotIn("/job-apply", card[2])
        self.assertIn("/job-apply <职位链接>", domain[2])
        self.assertIn("深评", domain[2])
        self.assertNotIn("/job-rank", domain[2])
        for text, state in (("5 年以上工作经验", "FAIL"), ("13 年以上市场营销经验", "FAIL"),
                            ("5 年以上市场营销经验", "FLAG")):
            with self.subTest(text=text, state=state):
                self.evaluation(row, text, state)
                self.assertEqual(ap.check_years_gate_vs_platform_field({"item": row}, {}), [card])

    def test_one_year_tolerance_and_conditional_deep_repair(self):
        for evaluated in (True, False):
            row = self.entry("item", "4年以上", evaluated)
            report, = ap.check_years_gate_vs_platform_field({"item": row}, {})
            self.assertIn("--requeue-unfounded --apply", report[2])
            self.assertEqual("/job-apply <职位链接>" in report[2], evaluated)
            if evaluated:
                self.assertRegex(report[2], "粗筛.*1.*深评.*(?:不碰|跳过|不改)")
            row["workYears"] = "5年以上"
            self.assertEqual(ap.check_years_gate_vs_platform_field({"item": row}, {}), [])

    def test_duplicate_findings_are_counted_once_and_preserved_on_apply(self):
        rows = {k: self.entry(k, years, True)
                for k, years in (("both", "3-5年"), ("card", "经验不限"), ("domain", "10年以上"))}
        files = [self.evaluation(rows[k], "5 年以上市场营销经验") for k in ("both", "domain")]
        original = [p.read_bytes() for p in files]
        rows["coarse"] = self.entry("coarse")
        for flags in ([], ["--apply"]):
            output, saved = self.cli(rows, *flags)
            self.assertEqual(ap._REQUEUE_SKIPPED, [3])
            self.assertRegex(output, r"3\s*个[^\n]*(?:不动|没动|保留|跳过)")
            self.assertIn("/job-apply <职位链接>", output)
            self.assertRegex(output, r"/job-rank --all.*(?:不了|不碰|不能)")
            self.assertIn("evaluation.md", output)
            self.assertNotIn("**", output)
            for k in ("both", "card", "domain"):
                self.assertEqual(saved[k], rows[k])
            self.assertEqual([p.read_bytes() for p in files], original)
            self.assertEqual(saved["coarse"]["status"], "new" if flags else "skipped")

    def test_unfounded_gate_never_requeues_a_deep_evaluation(self):
        rows = {k: self.entry(k, "", k == "deep") for k in ("deep", "coarse")}
        self.assertEqual({k for k, _ in ap._unfounded_gate_fails(rows, {})}, set(rows))
        output, saved = self.cli(rows, "--apply")
        self.assertEqual(saved["deep"], rows["deep"])
        self.assertEqual(saved["coarse"]["status"], "new")
        self.assertNotIn("/job-apply", output)
        self.assertNotRegex(output, r"另有\s*0")

    def test_deterministic_salary_repairs_use_the_deep_score_command(self):
        from unittest.mock import patch
        row = self.entry("salary", deep=True)
        row["salary"] = "25-30k"
        self.evaluation(row, "5 年工作经验")
        with patch.object(ap, "_annual_floor", return_value=40):
            message, = ap.check_unknown_months_is_not_a_death_sentence({"salary": row}, {})
            self.assertIn("score.py --deep --apply", message[2])
            self.assertNotIn("/job-rank --all", message[2])
            row["salaryMonths"] = 12
            self.assertEqual(ap.check_unknown_months_is_not_a_death_sentence({"salary": row}, {}), [])

    def test_rank_is_not_a_submission_or_tracking_command(self):
        from tests._workflow_rules import rule
        guidance = rule((ROOT / "AGENTS.md").read_text(encoding="utf-8"), "guidance")
        self.assertRegex(guidance, r"完整.{0,8}命令")
        rank = (ROOT / "workflows/job-rank.md").read_text(encoding="utf-8")
        self.assertRegex(rank, r"(?:不要动|不写|禁止修改)[^。]*job_search_tracker\.csv")
        self.assertRegex(rank, r"/job-rank[^。\n]{0,12}不(?:从|会|执行|允许)?投|/job-rank[^。\n]*从不投")


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：那 14 份真的全是深评，而且 `--all` 真的够不着它们。"""

    def _smuggled(self):
        user, seen, _d = _live()
        yrs = ap._candidate_years()
        if not yrs:
            self.skipTest("读不出候选人年限")
        sm = ap._years_gate_smuggling_domain(max(yrs))
        if len(sm) < 3:
            self.skipTest(f"只有 {len(sm)} 份 —— 这一档已经修得差不多了")
        apps = ROOT / "users" / user / "documents" / "applications"
        urls = []
        for d, _q in sm:
            t = (apps / d / "evaluation.md").read_text(encoding="utf-8",
                                                       errors="replace")
            m = re.search(r"https?://\S+", t)
            if m:
                urls.append(m.group(0).rstrip("）)」，。"))
        return seen, urls

    def test_they_are_all_deep_evaluated(self):
        """有一个不是深评，requeue 就该放回它 —— 那时这一条要重看。"""
        seen, urls = self._smuggled()
        byurl = {e.get("url"): e for e in seen.values()
                 if isinstance(e, dict) and e.get("url")}
        n = sum(1 for u in urls if (byurl.get(u) or {}).get("evaluated"))
        self.assertEqual(n, len(urls),
                         f"{len(urls) - n} 个不是深评 —— requeue 本该放回它们")

    def test_the_panel_still_shows_the_fail_row(self):
        """那一行来自 evaluation.md —— 它在，就说明 `--all` 改不到。"""
        _seen, urls = self._smuggled()
        p = ROOT / "web" / "public" / "data.json"
        if not p.is_file():
            self.skipTest("还没导出过面板数据")
        byurl = {j.get("url"): j for j in json.loads(
            p.read_text(encoding="utf-8"))["jobs"]}
        n = sum(1 for u in urls
                for g in (byurl.get(u) or {}).get("gates") or []
                if "工作年限" in str(g.get("name") or "")
                and str(g.get("state")) == "fail")
        self.assertGreater(n, 0, "面板上一行都没有了 —— 这一档可能已经修完")

    def test_the_two_tiers_really_overlap(self):
        """**并集那条判据的支点。** 不重叠时相加也对，这一条就没意义了。"""
        seen, urls = self._smuggled()
        yrs = ap._candidate_years()
        floor = min(yrs) + 1
        lib = {e.get("url") for e in seen.values()
               if isinstance(e, dict) and e.get("evaluated")
               and "工作年限" in str(e.get("rank_verdict") or "")
               and ((ap._min_years(e.get("workYears")) == 0)
                    or ((ap._min_years(e.get("workYears")) or 99) <= floor))}
        both = lib & set(urls)
        if not both:
            self.skipTest("两档现在不重叠了 —— 并集与和相等")
        self.assertLess(len(lib | set(urls)), len(lib) + len(urls))

    def test_the_counter_matches_that_union(self):
        seen, urls = self._smuggled()
        user = _cli.pick_user("", root=ROOT)
        ap.requeue_unfounded_gate_fails(user)          # dry-run，不落盘
        n = ap._REQUEUE_SKIPPED[0] if ap._REQUEUE_SKIPPED else 0
        self.assertGreaterEqual(n, len(urls),
                                f"计数器 {n} 比领域经验那一档的 {len(urls)} 还小 —— "
                                f"并集没并上")

    def test_requeue_never_touches_them(self):
        """现算：dry-run 放回的那批里，一个深评都不该有。"""
        seen, _urls = self._smuggled()
        user = _cli.pick_user("", root=ROOT)
        hit = ap.requeue_unfounded_gate_fails(user)
        bad = [k for k in hit if (seen.get(k) or {}).get("evaluated")]
        self.assertEqual(bad, [], f"{len(bad)} 个深评被放回了")


if __name__ == "__main__":
    unittest.main()
