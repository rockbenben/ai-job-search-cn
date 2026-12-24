"""Missing query logs and missing job provenance are independent signals."""
import io
from contextlib import redirect_stdout, redirect_stderr
from tempfile import TemporaryDirectory
from unittest import mock
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import query_yield as qy  # noqa: E402

def doc_of(spec: dict) -> dict:
    """`{日期: (新岗数, query_log 条数)}` → 一份最小的职位库。"""
    seen, log, i = {}, [], 0
    for day, (jobs, logs) in spec.items():
        for _ in range(jobs):
            seen[f"k{i}"] = {"first_seen": day, "found_by": "某词"}
            i += 1
        for j in range(logs):
            log.append({"query": f"词{j}", "portal": "liepin-search",
                        "date": day, "rows": 3, "new": 1})
    return {"seen": seen, "query_log": log}


class ADayWithJobsButNoLogIsFlagged(unittest.TestCase):
    def test_a_clean_day_says_nothing(self):
        self.assertEqual(qy.unlogged_rounds(doc_of({"2026-08-12": (20, 5)})), {})

    def test_a_day_with_jobs_and_no_log_is_named(self):
        got = qy.unlogged_rounds(doc_of({"2026-08-12": (20, 5),
                                         "2026-08-14": (186, 0)}))
        self.assertEqual(got, {"2026-08-14": 186})

    def test_it_catches_the_day_found_by_misses(self):
        """08-13 那天 `found_by` 全有、`query_log` 全无 —— 只查前者看不见。"""
        doc = doc_of({"2026-08-12": (20, 5), "2026-08-13": (56, 0)})
        self.assertEqual(qy.unlogged_rounds(doc), {"2026-08-13": 56})
        self.assertEqual(qy.late_misses(doc["seen"])[0], 0,
                         "这一天 found_by 是齐的 —— 两个检查各管各的")

    def test_several_days_are_all_listed(self):
        got = qy.unlogged_rounds(doc_of({"2026-08-12": (20, 5),
                                         "2026-08-13": (56, 0),
                                         "2026-08-14": (186, 0)}))
        self.assertEqual(got, {"2026-08-13": 56, "2026-08-14": 186})

    def test_days_before_the_first_log_are_history(self):
        """`query_log` 这个机制上线之前抓的，补不上，不许报。"""
        got = qy.unlogged_rounds(doc_of({"2026-07-30": (150, 0),
                                         "2026-08-11": (507, 34)}))
        self.assertEqual(got, {})

    def test_a_tiny_day_is_not_worth_reporting(self):
        """抓到三五个的一次补漏，没留记录说明不了什么。"""
        got = qy.unlogged_rounds(doc_of({"2026-08-12": (20, 5),
                                         "2026-08-15": (3, 0)}))
        self.assertEqual(got, {})

    def test_no_log_at_all_means_no_boundary(self):
        self.assertEqual(qy.unlogged_rounds(doc_of({"2026-08-12": (20, 0)})), {})

    def test_the_archived_jobs_still_count(self):
        """归档会把某天的岗数拉到门槛以下，那天的漏记就消失了。"""
        doc = doc_of({"2026-08-12": (20, 5), "2026-08-14": (2, 0)})
        merged = dict(doc["seen"])
        for i in range(200):
            merged[f"cold{i}"] = {"first_seen": "2026-08-14",
                                  "found_by": "某词"}
        self.assertEqual(qy.unlogged_rounds(doc), {},
                         "只看热库时本来就该是空的")
        self.assertEqual(qy.unlogged_rounds(doc, merged), {"2026-08-14": 202})

    def test_junk_entries_do_not_crash(self):
        doc = doc_of({"2026-08-12": (20, 5), "2026-08-14": (20, 0)})
        doc["seen"]["junk"] = "字符串"
        self.assertEqual(qy.unlogged_rounds(doc), {"2026-08-14": 20})


class TheWarningIsLoudAndActionable(unittest.TestCase):
    def test_each_kind_of_gap_warns_before_the_table_without_stopping(self):
        with TemporaryDirectory() as tmp, mock.patch.object(qy, "ROOT", pathlib.Path(tmp)):
            store = pathlib.Path(tmp) / "users/u/job_scraper/seen_jobs.json"
            store.parent.mkdir(parents=True)
            for missing in (False, True):
                for unlogged in (False, True):
                    doc = doc_of({"2025-01-01": (20, 1), "2025-01-02": (20, int(not unlogged))})
                    if missing:
                        for job in doc["seen"].values():
                            if job["first_seen"] == "2025-01-02":
                                job.pop("found_by")
                    store.write_text(json.dumps(doc), encoding="utf8")
                    out, err = io.StringIO(), io.StringIO()
                    with redirect_stdout(out), redirect_stderr(err):
                        self.assertEqual(qy.main(["--user", "u"]), 0)
                    self.assertEqual(store.read_text(encoding="utf8"), json.dumps(doc))
                    self.assertNotIn("workflows/job-scrape.md", out.getvalue())
                    warning = err.getvalue()
                    self.assertEqual(bool(warning), missing or unlogged)
                    if warning:
                        self.assertIn("workflows/job-scrape.md", warning)
                        self.assertIn("2025-01-02", warning)
                        self.assertEqual(bool(re.search("没记|来源缺失", warning)), missing)
                        self.assertEqual(bool(re.search("没留查询|缺查询", warning)), unlogged)
                        if unlogged:
                            self.assertRegex(warning, r"下一轮[^。]*推荐|重复搜索")
                        merged = io.StringIO()
                        with redirect_stdout(merged), redirect_stderr(merged):
                            self.assertEqual(qy.main(["--user", "u"]), 0)
                        self.assertTrue(merged.getvalue().startswith(warning))

    def test_zero_results_also_remove_a_cell_from_next_round(self):
        q = "自动化测试"
        doc = dict(query_log=[dict(query=q, portal="boss-browser", rows=0, new=0)])
        self.assertIn((q, "BOSS"), qy.next_cells({}, [(q,)]))
        self.assertNotIn((q, "BOSS"), qy.next_cells({}, [(q,)], qy.ran(doc)))


class TheRuleItEnforcesIsStillWritten(unittest.TestCase):
    DOC = (ROOT / "workflows/job-scrape.md").read_text(encoding="utf8")

    def test_both_fields_have_local_instructions(self):
        from tests._rule_sections import require_statement
        sections = re.split(r"(?m)^#{1,6}[ \t]+", self.DOC)
        source, = [s for s in sections if s and "found_by" in s.splitlines()[0]]
        log, = [s for s in sections if s and "query_log" in s.splitlines()[0]]
        require_statement(source, "查询词|搜索词", "实际|真实|原样", reject="不写实际|不用实际")
        require_statement(log, r"ingest\.py", "query_log", "成功", "写|登记|记录",
                          reject=r"不(?:用|必|再)?写|(?:无需|不必|不用|不再|不予|不)(?:记|保存)")
        require_statement(log, "零产出|零结果|无岗位|无结果", "确认|成功", "记|保存|写入",
                          reject=r"(?:零产出|零结果|无岗位)[^。]*不记")
        require_statement(log, "避免|防止|不再", "推荐|重复")
        require_statement(log, "登记|注册", "查询前|先登记.*再.*查询|查询之前",
                          reject=r"查询后(?:再)?登记|(?:无需|不必|不用|不再|不)(?:登记|注册)")
        self.assertIn("--start-round", log)

    def test_only_confirmed_empty_searches_retire_a_cell(self):
        import ingest
        from tests.test_a_channel_that_sat_out_the_round_gets_reported import Fake
        q = "自动化测试"
        with (Fake([]) as fake, mock.patch.object(ingest, "ROOT", fake.root),
              redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):
            store = fake.root / "users/u/job_scraper/seen_jobs.json"
            args = ["--user", "u", "--apply"]
            self.assertEqual(ingest.main(args + ["--start-round", "--expected", "BOSS"]), 0)
            header, = json.loads(store.read_text(encoding="utf8"))["query_log"]
            attempt = args + ["--round-id", header["round_id"], "--portal", "boss-browser",
                              "--query", q, "--city", "上海", "--page", "1"]
            empty = fake.root / "empty.json"
            evidence = dict(state="empty", city="上海", query=q, url="https://www.zhipin.com/web/geek/job")
            empty.write_text(json.dumps(dict(jobs=[], meta=dict(browserSearch=evidence))), encoding="utf8")
            unverified = fake.root / "unverified.json"
            unverified.write_text("[]", encoding="utf8")
            for options, outcome in [(["--outcome", "load_failed"], "load_failed"),
                                     (["--input", str(unverified), "--confirmed-empty"], "search_unconfirmed"),
                                     (["--input", str(empty), "--confirmed-empty"], "ok")]:
                self.assertEqual(ingest.main(attempt + options), 0)
                doc = json.loads(store.read_text(encoding="utf8"))
                self.assertEqual(doc["seen"], {})
                last = doc["query_log"][-1]
                self.assertEqual((last["query"], last["round_id"]), (q, header["round_id"]))
                self.assertEqual(last.get("outcome", "ok"), outcome)
                retired = outcome == "ok"
                if retired:
                    self.assertEqual((last["rows"], last["new"]), (0, 0))
                self.assertEqual((q, "BOSS") in qy.ran(doc), retired)
                cells = qy.next_cells({}, [(q,)], qy.ran(doc))
                self.assertEqual((q, "BOSS") not in cells, retired)

    def test_the_tool_still_runs_every_round(self):
        """报在收尾那一步 —— 接线断了，这两个检查就永远不会被人看到。"""
        self.assertIn("python tools/query_yield.py --apply", self.DOC)
        auto = (ROOT / "workflows" / "job-auto.md").read_text(encoding="utf-8")
        self.assertIn("python tools/query_yield.py --apply", auto)


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """有语料时验一次：这两个检查在真实库上确实各抓到东西。"""

    def _doc(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        u = p.read_text(encoding="utf-8").strip()
        f = ROOT / "users" / u / "job_scraper" / "seen_jobs.json"
        if not f.is_file():
            self.skipTest("没有职位库")
        d = json.loads(f.read_text(encoding="utf-8"))
        if len(d.get("seen") or {}) < 500 or not d.get("query_log"):
            self.skipTest("语料太小或还没有查询记录")
        return d

    def test_the_mechanism_is_in_use_at_all(self):
        """`query_log` 一条都没有的话，这个检查没有界线可用。"""
        self.assertTrue(self._doc().get("query_log"))

    def test_the_two_checks_do_not_report_the_same_set(self):
        """报的是同一批的话，其中一个就是多余的。"""
        d = self._doc()
        late = set(qy.late_misses(d["seen"])[1])
        gaps = set(qy.unlogged_rounds(d))
        if not late or not gaps:
            self.skipTest("这份库里有一侧是干净的")
        self.assertNotEqual(late, gaps,
                            "两个检查报出完全相同的日子 —— 合成一个就行了")


if __name__ == "__main__":
    unittest.main()
