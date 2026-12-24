"""Preview costs, actual request spacing, and review guidance must agree."""
import datetime
import io
import pathlib
import re
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import audit_pipeline as audit
import fetch_details as fd
import portal_budget as pb

RANK = (ROOT / "workflows" / "job-rank.md").read_text(encoding="utf-8")


class TheDryRunBillIsTheRealBill(unittest.TestCase):
    def preview(self, mode, jobs, limit):
        output = io.StringIO()
        with (mock.patch.object(fd._cli, "pick_user", return_value="preview"),
              mock.patch.object(fd, "missing_urls", return_value=jobs) as queue,
              mock.patch.object(fd, "missing_by_portal", return_value={
                  fd.CLI_PORTAL: len(jobs), "boss-browser": 8, "51job-browser": 3}),
              mock.patch.object(fd, "run") as run, redirect_stdout(output)):
            self.assertEqual(fd.main([mode, "--limit", str(limit)]), 0)
            queue.assert_called_once_with("preview", recheck=mode == "--recheck")
            run.assert_not_called()
        return output.getvalue()

    def test_the_estimate_uses_the_gate_interval(self):
        jobs = [dict(url=f"https://example.org/{i}", status="new") for i in range(137)]
        for limit in (0, 9):
            with self.subTest(limit=limit):
                result = self.preview("--missing", jobs, limit)
                count = limit or len(jobs)
                gap = pb.gap_for("fetch")
                self.assertRegex(result, rf"\b{count}\s*个")
                self.assertIn(f"{gap} 秒", result)
                minutes = re.escape(f"{count * gap / 60:.1f}")
                self.assertRegex(result, rf"(?<![\d.]){minutes}\s*分钟")
                self.assertRegex(result, r"(限流|RATE_LIMITED)[^。\n]*停")
                self.assertIn("--apply", result)
                self.assertNotRegex(result, r"(?:每天|每日|日上限)\D{0,4}\d+")

    def test_preview_distinguishes_review_from_unreachable(self):
        result = self.preview("--recheck", [dict(url="u", status="ranked")], 0)
        self.assertRegex(result, r"1\s*个[^。\n]*(?:重审|复核)")
        self.assertRegex(result, r"11\s*个[^。\n]*(?:够不着|无法|不可|不能)")
        for item in ("boss-browser 8", "51job-browser 3", "fetch_details.py --browser-list"):
            self.assertIn(item, result)


class TheWorkflowExplainsTheTool(unittest.TestCase):
    def test_the_documented_modes_preview_before_applying(self):
        block, = [part for part in re.split(r"(?m)^#{2,3}\s+", RANK)
                  if "fetch_details.py --missing" in part]
        for flag in ("--missing", "--recheck", "--urls", "--browser-list"):
            self.assertRegex(block, rf"(?m)^python tools/fetch_details\.py {flag}\b(?![^#\n]*--apply)")
        self.assertRegex(block, r"(?:不加|省略|不带|未指定)[^。\n]*--apply[^。\n]*(?:试运行|预览)")
        self.assertRegex(block, r"--missing[^。\n]*(待评|未评)")
        self.assertRegex(block, r"--recheck[^。\n]*(复核|判过|已评)")
        self.assertRegex(block, r"(?:间隔|耗时)[^。\n]*(?:限流|请求|条数|时间)")
        self.assertRegex(block, r"--recheck[^。\n]*(?:重审|复核|修完)[^。\n]*[。]?.{0,25}(?:人工|手动)(?:重审|复核)")
        self.assertRegex(block, r"浏览器[^。\n]*(?:抓取时|当次|当场)[^。\n]*(?:取|存|落库)")


class TheAuditPointsAtTheBill(unittest.TestCase):
    def test_actual_audit_recommends_preview_then_review(self):
        entry = dict(url="https://example.org/1", title="A", portal=fd.CLI_PORTAL,
                     rank_breakdown={"来源": "读过 JD 正文"})
        with (mock.patch.object(fd._cli, "pick_user", return_value="preview"),
              mock.patch.object(fd.st, "load", return_value=None)):
            (level, _, advice), = audit.check_claimed_reads_are_stored({"a": entry}, {})
            self.assertEqual(level, "warn")
            detail = dict(entry, description="正文" * 100)
            self.assertEqual(audit.check_claimed_reads_are_stored({"a": entry}, {"a": detail}), [])
        commands = re.findall(r"fetch_details\.py --recheck( --apply)?", advice)
        self.assertEqual(commands, ["", " --apply"])
        self.assertNotIn("**", advice)
        self.assertRegex(advice, r"(?:试运行|预览)")
        self.assertRegex(advice, r"间隔[^。]*分钟")
        self.assertRegex(advice, r"(?:人工|手动)(?:重审|复核)")
        self.assertIn("job-rank.md", advice)


class TheSafetyRulesAreIntact(unittest.TestCase):
    def test_large_batch_runs_until_a_real_limit_without_touching_disk(self):
        jobs = [dict(url=f"https://example.org/{i}") for i in range(137)]
        for stop in (None, 84):
            with self.subTest(stop=stop):
                budget, calls, waits = {}, [], []

                def fetch(runtime, url):
                    calls.append(url)
                    return {"error": True, "code": "RATE_LIMITED" if len(calls) == stop else "NOT_FOUND"}

                with (mock.patch.object(fd, "find_runtime", return_value=[]),
                      mock.patch.object(pb, "load_stamped") as read,
                      mock.patch.object(fd, "_commit_budget") as persist):
                    result = fd.run("preview", jobs, True, fetch=fetch,
                                    sleep=waits.append, budget=budget)
                read.assert_not_called()
                persist.assert_not_called()
                self.assertEqual(calls, [job["url"] for job in jobs[:stop]])
                self.assertEqual(waits, [pb.gap_for("fetch")] * (len(calls) - 1))
                self.assertEqual(result["stopped"], "RATE_LIMITED" if stop else None)
                state = pb.block_state(budget, fd.CLI_PORTAL, datetime.datetime.now(), lane="cli")
                self.assertEqual(state["blocked"], bool(stop))


if __name__ == "__main__":
    unittest.main()
