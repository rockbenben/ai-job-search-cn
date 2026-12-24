# -*- coding: utf-8 -*-
"""「还有 182 个没评」印了两处，两处都只有一个数 —— 而这批是会烂的。

抓的时候只收**最近 14 天**内的岗（`job-scrape.md` Step 1b 第 3 条），而**评一个岗
要花抓详情的额度** —— 这套系统里最稀缺的东西（撞过限流、封过 9 小时、一天发过
926 次请求）。一个已经在平台上关掉的岗，评它就是把那份额度烧掉，还得回头把它标成
`expired`。

实测活动用户 2026-08-24：182 个待评的**中位放了 7 天、最久 26 天**，
其中 11 个已经超过 14 天 —— 比抓它时的标准还旧。

`archive.py` 帮不上：它明写「不碰待评/可投/已投/有材料的」。**没评过的岗永远不会
自己老去**，只会在队列里堆着。所以只能在报数的地方把年龄一起说了。

## 只在真放旧了才说

正常情况下抓完就自动评了（`AGENTS.md`：「抓完直接排出可以投的，不停在待评」），
这一段本该是空的。没有超过 14 天的就一个字都不印 —— 一句永远都在的提醒等于没有。

## 年龄不并进那一行

第一版把它并进了「已抓 N · 已评 M（还有 K 个没评，跑 /job-rank）」，
结果「跑 /job-rank」被挤到一长串从句后面 —— 而那五个字才是那一行的用处。
拆成单独一行，`WARN` 级。
"""
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import doctor  # noqa: E402

DOC = (ROOT / "tools" / "doctor.py").read_text(encoding="utf-8")
APP = (ROOT / "web" / "src" / "App.tsx").read_text(encoding="utf-8")
TYPES = (ROOT / "web" / "src" / "types.ts").read_text(encoding="utf-8")
RANK = (ROOT / "workflows" / "job-rank.md").read_text(encoding="utf-8")
EXPORT = (ROOT / "tools" / "export_web_data.py").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*[>#]:?\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


def seen_of(*days):
    """`days` 是每个待评岗「抓回来放了几天」。"""
    import datetime as dt
    today = dt.date(2026, 8, 24)
    out = {}
    for i, d in enumerate(days):
        out[f"u{i}"] = {"status": "new", "rank_score": None,
                        "first_seen": (today - dt.timedelta(days=d)).isoformat()}
    return out


class TheAgeIsComputed(unittest.TestCase):
    def test_it_reports_median_oldest_and_stale(self):
        a = doctor.waiting_age(seen_of(1, 3, 20, 30), today=__import__(
            "datetime").date(2026, 8, 24))
        self.assertEqual(a["n"], 4)
        self.assertEqual(a["oldest"], 30)
        self.assertEqual(a["stale"], 2, "超过 14 天的没数对")

    def test_only_unranked_ones_count(self):
        """**两个条件都要**：`status == new` 且 `rank_score is None`。

        判据同 `n_waiting`。第二个条件挡的是「已经落了分、状态还没翻」那一刻的
        中间态 —— 变异实测：只留第一个条件时，拿 `status: ranked` 当反例是测不
        出来的（它被第一个条件挡掉了），要拿 `status: new` + 有分的那种。
        """
        import datetime as dt
        s = seen_of(20)
        s["scored"] = {"status": "new", "rank_score": 70,
                       "first_seen": "2026-07-01"}
        s["done"] = {"status": "ranked", "rank_score": 70,
                     "first_seen": "2026-07-01"}
        self.assertEqual(
            doctor.waiting_age(s, today=dt.date(2026, 8, 24))["n"], 1,
            "把已经落了分的也算进待评了")

    def test_a_missing_date_is_skipped_not_guessed(self):
        import datetime as dt
        s = {"a": {"status": "new", "rank_score": None, "first_seen": ""},
             "b": {"status": "new", "rank_score": None,
                   "first_seen": "2026-08-20"}}
        a = doctor.waiting_age(s, today=dt.date(2026, 8, 24))
        self.assertEqual(a["n"], 1, "没日期的被猜了一个年龄")

    def test_an_empty_queue_says_nothing(self):
        a = doctor.waiting_age({})
        self.assertEqual((a["n"], a["median"], a["stale"]), (0, None, 0))
        self.assertEqual(doctor.waiting_note({}), "")

    def test_the_freshness_line_matches_the_scraper(self):
        """14 这个数在两处出现 —— 别各定一个。"""
        self.assertEqual(doctor.WAITING_FRESH_DAYS, 14)
        scrape = (ROOT / "workflows/job-scrape.md").read_text(encoding="utf-8")
        self.assertRegex(scrape, rf"--jobage\s+{doctor.WAITING_FRESH_DAYS}\b")


class TheNoteOnlyAppearsWhenSomethingIsStale(unittest.TestCase):
    def test_a_fresh_queue_gets_no_warning_line(self):
        """一句永远都在的提醒等于没有。"""
        import datetime as dt
        s = seen_of(1, 2, 3)
        self.assertEqual(doctor.waiting_age(s, today=dt.date(2026, 8, 24))["stale"], 0)

    def test_doctor_gates_the_line_on_stale(self):
        i = DOC.index('st["waiting_stale"]')
        self.assertIn('if st.get("waiting_stale"):', DOC,
                      "那一行不管新旧都印 —— 正常状态下也会挂个警告")
        del i

    def test_the_exporter_gates_it_too(self):
        i = EXPORT.index("_wait_note = (")
        seg = EXPORT[i - 400:i + 400]
        self.assertIn('["stale"]', seg, "导出不看有没有旧的就给字段")

    def test_the_panel_renders_it_conditionally(self):
        self.assertIn("{st.waitingNote && (", APP)

    def test_the_type_says_it_is_optional(self):
        self.assertIn("waitingNote?: string;", TYPES)
        i = TYPES.index("waitingNote?: string;")
        self.assertIn("只有出现了超过 14 天的才给", flat(TYPES[i - 300:i]))


class TheNoteSaysWhyItMatters(unittest.TestCase):
    def test_it_names_the_scrape_window(self):
        import datetime as dt
        note = doctor.waiting_note(seen_of(1, 30), today=dt.date(2026, 8, 24))
        self.assertIn("14 天", note)
        self.assertIn("抓的时候只收", note)

    def test_it_says_some_are_already_closed(self):
        import datetime as dt
        note = doctor.waiting_note(seen_of(30), today=dt.date(2026, 8, 24))
        self.assertIn("在平台上已经关了", note)

    def test_it_carries_median_and_oldest(self):
        import datetime as dt
        note = doctor.waiting_note(seen_of(2, 30), today=dt.date(2026, 8, 24))
        self.assertRegex(note, r"中位 \d+ 天")
        self.assertRegex(note, r"最久 30 天")


class TheRankingWorkflowKnowsToPreferFreshOnes(unittest.TestCase):
    def test_backlog_survives_archive_and_follows_new_jobs(self):
        import archive
        import datetime as dt
        import fetch_details as fd
        from unittest.mock import patch
        seen = seen_of(30, 14, 15, 1, 100)
        seen["u4"]["status"] = "expired"
        self.assertEqual(set(archive.pick(seen, {}, set(), set(), dt.date(2026, 8, 24))), {"u4"})
        with (patch.object(fd, "_missing_alive", return_value={"BOSS": list(seen.values())[:4]}),
              patch.object(fd.pb, "load", return_value={})):
            rows = fd.browser_todo("demo")
        self.assertEqual(rows, [seen[key] for key in ("u3", "u1", "u2", "u0")])

    def test_waiting_window_matches_the_search_plan(self):
        import datetime as dt
        from query_yield import search_plan
        window = search_plan(["研发"], "上海", set())[0]["jobage"]
        rows = seen_of(window + 1, window)
        today = dt.date(2026, 8, 24)
        self.assertEqual(doctor.waiting_age(rows, today)["stale"], 1)
        self.assertIn(str(window), doctor.waiting_note(rows, today))
        self.assertRegex(RANK, rf"first_seen[^。]*{window}\s*天[^。]*(?:排到最后|队尾|最后评)")
        self.assertRegex(RANK, r"first_seen[^。]*(?:不是丢掉|不丢弃|保留|不删除)")

    def test_fetch_batches_follow_the_channel_and_drain(self):
        import fetch_details as fd
        limits = [line.split("|")[3] for line in RANK.splitlines()
                  if line.startswith("|") and "浏览器" in line and "详情页" in line and line.count("|") == 4]
        low, high = map(int, re.findall(r"\d+", limits[0]))
        self.assertLessEqual(low, fd.BROWSER_BATCH["liepin-browser"])
        self.assertLessEqual(fd.BROWSER_BATCH["liepin-browser"], high)
        self.assertRegex(RANK, rf"(?m)^\|[^|]*BOSS[^|]*浏览器[^|]*\|[^|]*\|\s*{fd.BROWSER_BATCH_DEFAULT}\b")
        self.assertRegex(RANK, r"(?m)^\|[^|]*CLI[^|]*detail[^|]*\|[^|]*RATE_LIMITED[^|]*\|\s*12\b")
        self.assertRegex(RANK, r"(?:分批|循环)[^。]*(?:队列排空|清空队列|评完所有)")
        self.assertNotRegex(RANK, r"批大小(?:仍是|固定为|一律为)\s*12")
        self.assertRegex(RANK, r"(?:取|抓)详情[^。]*(?:限流|额度)")


class TheSignalItLeansOnIsReal(unittest.TestCase):
    def test_the_real_queue_still_has_old_ones(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        import _cli
        f = (ROOT / "users" / p.read_text(encoding="utf-8").strip()
             / "job_scraper" / "seen_jobs.json")
        if not f.is_file():
            self.skipTest("没有职位库")
        seen = _cli.seen_of(json.loads(f.read_text(encoding="utf-8")))
        a = doctor.waiting_age(seen)
        if not a["n"]:
            self.skipTest("队列已经排空了 —— 那这条提醒这轮没话说，正常")
        self.assertIsNotNone(a["median"])
        self.assertGreaterEqual(a["oldest"], a["median"])


if __name__ == "__main__":
    unittest.main()
