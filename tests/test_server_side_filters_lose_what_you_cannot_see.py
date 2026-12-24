"""搜索计划保留候选机会，服务端请求的实际字段由 CLI 离线测试验证。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import _cli  # noqa: E402

SCRAPE = (ROOT / "workflows" / "job-scrape.md").read_text(encoding="utf-8")
SKILL = (ROOT / ".agents" / "skills" / "liepin-search"
         / "SKILL.md").read_text(encoding="utf-8")
CLI_TS = (ROOT / ".agents" / "skills" / "liepin-search" / "cli" / "src"
          / "cli.ts").read_text(encoding="utf-8")

#: 服务端筛选码 —— 这五个不许传进求职流程。
FILTERS = ("--edu", "--years", "--salary", "--industry", "--comp-scale")


class DefaultSearchFilters(unittest.TestCase):
    def test_filter_flags_stay_out_of_automatic_queries(self):
        from query_yield import search_plan
        plans = search_plan(["后端", "数据"], "上海", set())
        self.assertEqual(len(plans), 2)
        for item in plans:
            self.assertEqual(item["city"], "上海")
            self.assertEqual(item["jobage"], 14)
            self.assertEqual(set(item), {"query", "city", "jobage", "sites", "fallback"})

    def test_disabled_platforms_stay_out_of_fallbacks(self):
        from query_yield import search_plan
        enabled, = search_plan(["数据"], "上海", set())
        self.assertIn("猎聘", enabled["sites"])
        self.assertTrue(any("liepin.com" in q for q in enabled["fallback"]))
        row, = search_plan(["数据"], "上海", {"猎聘"})
        self.assertNotIn("猎聘", row["sites"])
        self.assertFalse(any("liepin.com" in q for q in row["fallback"]))

    def test_no_restrictive_flags_in_workflow_commands(self):
        for flag in FILTERS:
            with self.subTest(flag=flag):
                self.assertIn(flag, SCRAPE)
                self.assertIn(flag, SKILL)
                self.assertNotRegex(SCRAPE, rf"(?m)^\s*(?:node|bun)\s+[^\n]*{flag}\b")
        self.assertIn("job-scrape.md", SKILL)
        self.assertRegex(SCRAPE, r"(?:原生|服务端)筛选参数[^。]*(?:不传|禁用)")
        self.assertRegex(SKILL, r"(?:求职|自动)[^。]*(?:不要传|不传|禁用)")
        self.assertIn("--location", SCRAPE)

    def test_missing_fields_do_not_disqualify_a_job(self):
        import prescreen
        for salary in (None, "", "面议"):
            with self.subTest(salary=salary):
                self.assertIsNone(prescreen.rule_annual({"salary": salary}, 42))
        for level in (None, "", "不限", "本科"):
            with self.subTest(level=level):
                self.assertIsNone(prescreen.rule_edu({"eduLevel": level}, "本科"))

    def test_higher_card_degree_parks_the_job_without_closing_it(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import prescreen
        with TemporaryDirectory() as td, patch.object(prescreen, "ROOT", pathlib.Path(td)):
            root = pathlib.Path(td)
            (root / ".active_user").write_text("demo", encoding="utf-8")
            store = root / "users/demo/job_scraper/seen_jobs.json"
            store.parent.mkdir(parents=True)
            entries = {k: {"title": "后端", "status": "new", "eduLevel": level,
                           "url": "https://example.org/" + k}
                       for k, level in (("high", "硕士"), ("empty", ""))}
            store.write_text(json.dumps({"seen": entries}), encoding="utf-8")
            prescreen.main(["--edu-floor", "本科", "--apply"])
            saved = json.loads(store.read_text(encoding="utf-8"))["seen"]
            self.assertEqual(saved["high"]["status"], "new")
            self.assertTrue(saved["high"]["deprioritized"])
            self.assertFalse(saved["empty"].get("deprioritized"))
            self.assertNotIn("rank_verdict", saved["high"])
class TheFiltersReallyExist(unittest.TestCase):
    """规则禁的是真存在的东西 —— 参数改名了这条要跟着改。"""

    def test_the_cli_still_takes_them(self):
        for f in FILTERS:
            with self.subTest(f=f):
                self.assertIn(f, CLI_TS, f"CLI 里没有 {f} 了，规则该跟着改")

    def test_location_and_jobage_still_exist(self):
        for f in ("--location", "--jobage"):
            with self.subTest(f=f):
                self.assertIn(f, CLI_TS)


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """有语料时把那张表重算一遍。数变了要重量，不是改注释。"""

    #: 可投的那三档。**切片 `_cli.VERDICTS`，不要在这儿再抄一份** ——
    #: 抄一份就多一个会跟正本分叉的地方，`test_shared_vocab_single_source` 拦这个。
    SELL = _cli.VERDICTS[:3]

    def _seen(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        u = p.read_text(encoding="utf-8").strip()
        f = ROOT / "users" / u / "job_scraper" / "seen_jobs.json"
        if not f.is_file():
            self.skipTest("没有职位库")
        seen = _cli.seen_of(json.loads(f.read_text(encoding="utf-8")))
        if len(seen) < 500:
            self.skipTest("语料太小，比例说明不了问题")
        return seen

    def _sellable(self, v) -> bool:
        return any(s in (v.get("rank_verdict") or "") for s in self.SELL)

    def test_a_degree_filter_would_still_kill_real_candidates(self):
        seen = self._seen()
        hi = [v for v in seen.values() if (v.get("eduLevel") or "") in ("硕士", "博士")]
        if not hi:
            self.skipTest("这份库里没有要求硕士/博士的岗")
        good = sum(1 for v in hi if self._sellable(v))
        self.assertGreater(
            good, 0,
            f"要求硕士/博士的 {len(hi)} 个岗里一个能投的都没有了 —— "
            f"「传 --edu 会杀掉 8%」不再成立，重新量一次再决定要不要放开")

    def test_an_empty_field_is_not_an_unsuitable_job(self):
        """服务端过滤会把「字段没填」一并排掉 —— 这条守着那批的价值。"""
        seen = self._seen()
        for field in ("compIndustry", "compScale"):
            with self.subTest(field=field):
                blank = [v for v in seen.values() if not (v.get(field) or "").strip()]
                if not blank:
                    self.skipTest(f"{field} 没有空值")
                good = sum(1 for v in blank if self._sellable(v))
                self.assertGreater(
                    good, 0,
                    f"{field} 为空的 {len(blank)} 个岗里没有一个能投 —— "
                    f"那「空值不等于不合适」这句要重说")

    def test_the_sellable_ones_span_many_industries(self):
        """锁行业最像常识 —— 这条把「常识」按住。"""
        seen = self._seen()
        inds = {(v.get("compIndustry") or "").strip()
                for v in seen.values() if self._sellable(v)}
        inds.discard("")
        if not inds:
            self.skipTest("还没有可投的岗")
        self.assertGreater(
            len(inds), 10,
            f"可投的岗只落在 {len(inds)} 个行业里 —— 锁行业的代价没那么大了，"
            f"那条规则要重新论证")


class TheOlderScrapeRulesSurvive(unittest.TestCase):

    def test_the_dropped_no_date_rule_is_intact(self):
        self.assertIn("droppedNoDate", SCRAPE)

    def test_the_twenty_per_call_rule_is_intact(self):
        self.assertRegex(SCRAPE, r"(?:调用|每次)[^。]*\b20\s*条")

    def test_the_format_json_rule_is_intact(self):
        self.assertRegex(SCRAPE, r"--format\s+json\b")



if __name__ == "__main__":
    unittest.main()
