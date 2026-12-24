"""Only gaps after a representative complete day warrant a warning."""
import io
from tempfile import TemporaryDirectory
from unittest import mock
from contextlib import redirect_stdout, redirect_stderr
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import query_yield as qy  # noqa: E402

def seen_of(spec: dict) -> dict:
    """`{日期: (有来源, 没来源)}` → 一份最小的 seen。"""
    out, i = {}, 0
    for day, (ok, missing) in spec.items():
        for _ in range(ok):
            out[f"k{i}"] = {"first_seen": day, "found_by": "某词"}
            i += 1
        for _ in range(missing):
            out[f"k{i}"] = {"first_seen": day}
            i += 1
    return out


class OnlyGapsAfterAFullDayCount(unittest.TestCase):
    def test_nothing_missing_means_nothing_to_report(self):
        n, days = qy.late_misses(seen_of({"2026-08-12": (20, 0)}))
        self.assertEqual((n, days), (0, {}))

    def test_gaps_before_the_full_day_are_history(self):
        """字段还不存在时抓的，确实补不上 —— 不许报成漏记。"""
        n, days = qy.late_misses(seen_of({
            "2026-08-10": (0, 171), "2026-08-12": (20, 0)}))
        self.assertEqual((n, days), (0, {}))

    def test_a_gap_after_the_full_day_is_a_leak(self):
        n, days = qy.late_misses(seen_of({
            "2026-08-12": (20, 0), "2026-08-14": (0, 186)}))
        self.assertEqual(n, 186)
        self.assertEqual(days, {"2026-08-14": 186})

    def test_both_sides_at_once(self):
        """真实语料就是这个形状：前面一段历史，中间跑通，后面漏一天。"""
        n, days = qy.late_misses(seen_of({
            "2026-08-10": (0, 171), "2026-08-11": (388, 119),
            "2026-08-12": (274, 0), "2026-08-14": (0, 186),
            "2026-08-17": (100, 0)}))
        self.assertEqual(n, 186, "把 08-11 之前那批也算成漏记了")
        self.assertEqual(list(days), ["2026-08-14"])

    def test_a_partial_day_after_the_line_counts_only_its_gap(self):
        n, days = qy.late_misses(seen_of({
            "2026-08-12": (20, 0), "2026-08-15": (7, 3)}))
        self.assertEqual((n, days), (3, {"2026-08-15": 3}))

    def test_several_leaky_days_are_all_listed(self):
        """按日期归档 —— 一个日期比一个总数好查得多。"""
        _, days = qy.late_misses(seen_of({
            "2026-08-12": (20, 0), "2026-08-14": (0, 9),
            "2026-08-16": (0, 4)}))
        self.assertEqual(days, {"2026-08-14": 9, "2026-08-16": 4})


class ATinyDayIsNotABoundary(unittest.TestCase):
    def test_a_one_job_day_does_not_set_the_line(self):
        """只抓到 1 个的日子全中，说明不了机制在跑。"""
        n, _ = qy.late_misses(seen_of({
            "2026-08-01": (1, 0), "2026-08-10": (0, 171),
            "2026-08-12": (20, 0)}))
        self.assertEqual(n, 0, "被一个只有 1 个岗的日子当成了界碑")

    def test_the_threshold_is_a_named_constant(self):
        self.assertGreaterEqual(qy.FULL_DAY_MIN, 2)
        n = qy.FULL_DAY_MIN
        for size, expected in [(n - 1, 0), (n, 5), (n + 1, 5)]:
            seen = seen_of({"2024-01-01": (1, 50), "2024-01-02": (size, 0),
                            "2024-01-03": (1, 5)})
            self.assertEqual(qy.late_misses(seen)[0], expected)

    def test_no_full_day_at_all_reports_nothing(self):
        """一天都没满覆盖过 —— 那就没有界线，别硬报。"""
        n, days = qy.late_misses(seen_of({
            "2026-08-10": (0, 50), "2026-08-11": (5, 45)}))
        self.assertEqual((n, days), (0, {}))

    def test_entries_without_a_date_are_ignored(self):
        seen = seen_of({"2026-08-12": (20, 0)})
        seen["nodate"] = {}
        self.assertEqual(qy.late_misses(seen), (0, {}))

    def test_non_dict_entries_do_not_crash(self):
        seen = seen_of({"2026-08-12": (20, 0)})
        seen["junk"] = "字符串"
        self.assertEqual(qy.late_misses(seen)[0], 0)


class TheReportTellsTheTruth(unittest.TestCase):
    BY = {"某词": {"猎聘": [{"fit": "high"}] * 6}}

    def test_the_blanket_reassurance_is_gone(self):
        block = qy.build_block(self.BY, "2026-08-23", 702)
        self.assertNotIn("本字段是后加的", block,
                         "又无条件说了一遍「后加的，补不上」")

    def test_it_still_says_they_are_not_in_the_table(self):
        """这半句是对的，不能连着删掉。"""
        self.assertIn("它们不进上表",
                      qy.build_block(self.BY, "2026-08-23", 702))

    def test_a_leak_is_named_with_its_dates(self):
        block = qy.build_block(self.BY, "2026-08-23", 702,
                               late={"n": 186, "days": {"2026-08-14": 186}})
        self.assertRegex(block, r"186\s*个[^。]*(?:不是历史|漏记)")
        self.assertRegex(block, r"2026-08-14[^。\d]*186\s*个")

    def test_it_says_why_it_matters(self):
        block = qy.build_block(self.BY, "2026-08-23", 702,
                                    late={"n": 9, "days": {"2026-08-14": 9}})
        self.assertRegex(block, r"下一轮[^。]*抓取")

    def test_it_points_at_where_to_look(self):
        block = qy.build_block(self.BY, "2026-08-23", 702,
                               late={"n": 9, "days": {"2026-08-14": 9}})
        self.assertIn("job-scrape.md", block)

    def test_no_leak_means_no_extra_paragraph(self):
        """没有漏记时一个字都别多说 —— 否则每次都是噪音。"""
        block = qy.build_block(self.BY, "2026-08-23", 702,
                               late={"n": 0, "days": {}})
        self.assertNotIn("不是历史遗留", block)

    def test_no_missing_at_all_means_no_note(self):
        block = qy.build_block(self.BY, "2026-08-23", 0)
        self.assertNotIn("没有 `found_by`", block)

    def test_many_days_are_truncated_not_dumped(self):
        days = {f"2026-08-{d:02d}": 3 for d in range(1, 9)}
        block = qy.build_block(self.BY, "2026-08-23", 99,
                               late={"n": 24, "days": days})
        self.assertIn("…", block)
        self.assertNotIn("2026-08-08 漏", block)


class BothConsumersSayTheSameThing(unittest.TestCase):
    def test_only_late_omissions_reach_both_reports(self):
        with TemporaryDirectory() as tmp, mock.patch.object(qy, "ROOT", pathlib.Path(tmp)):
            home = pathlib.Path(tmp) / "users" / "u"
            (home / "job_scraper").mkdir(parents=True)
            (home / "profile").mkdir()
            target = home / "profile" / "search-queries.md"
            for late in (0, 17):
                target.write_text("# 用户校准\n", encoding="utf8")
                seen = seen_of({"2025-01-01": (1, 31), "2025-01-02": (qy.FULL_DAY_MIN, 0),
                                "2025-01-03": (1, late)})
                (home / "job_scraper/seen_jobs.json").write_text(json.dumps({"seen": seen}), encoding="utf8")
                out, warning = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(warning):
                    self.assertEqual(qy.main(["--user", "u", "--apply"]), 0)
                profile = target.read_text(encoding="utf8")
                self.assertIn("用户校准", profile)
                for report in (out.getvalue(), profile):
                    self.assertIn(str(31 + late), report)
                    self.assertNotRegex(report, r"全是历史|都是历史")
                    self.assertEqual(bool(re.search(r"17\s*个[^。]*漏|17\s*个不是历史", report)), bool(late))
                if late:
                    self.assertIn("2025-01-03", warning.getvalue())
                    self.assertNotIn("2025-01-01", warning.getvalue())
                else:
                    self.assertEqual(warning.getvalue(), "")


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """有语料时验一次：那条界线真的存在，界线之后真的还有缺口。"""

    def _seen(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        u = p.read_text(encoding="utf-8").strip()
        f = ROOT / "users" / u / "job_scraper" / "seen_jobs.json"
        if not f.is_file():
            self.skipTest("没有职位库")
        seen = json.loads(f.read_text(encoding="utf-8"))["seen"]
        if len(seen) < 500:
            self.skipTest("语料太小")
        return seen

    def test_the_field_is_in_use_at_all(self):
        seen = self._seen()
        have = sum(1 for v in seen.values()
                   if isinstance(v, dict) and (v.get("found_by") or "").strip())
        self.assertGreater(have, len(seen) // 2,
                           f"只有 {have}/{len(seen)} 记了来源 —— 这张表本身就不可信了")

    def test_the_leak_count_is_far_below_the_naive_one(self):
        """朴素界线报 649、正确界线报 186。差得不多就说明这次收紧没起作用。"""
        seen = self._seen()
        n, _ = qy.late_misses(seen)
        naive = sum(1 for v in seen.values()
                    if isinstance(v, dict)
                    and not (v.get("found_by") or "").strip())
        if naive == 0:
            self.skipTest("已经一个都不缺了")
        self.assertLess(n, naive,
                        "收紧后的漏记数没有比「所有没来源的」少 —— 界线没生效")


if __name__ == "__main__":
    unittest.main()
