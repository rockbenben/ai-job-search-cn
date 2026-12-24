"""Store a JD from stdin without a separate JSON file, using the original library key."""
import io
import json
import re
from contextlib import redirect_stdout
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import jd_store as st  # noqa: E402

RANK = (ROOT / "workflows" / "job-rank.md").read_text(encoding="utf-8")
URL = "https://www.liepin.com/job/1234567.shtml"
BODY = "岗位职责：负责智能体产品的需求梳理、方案设计与上线维护。" * 6


class _Bench:
    """一个只有一条职位记录的临时用户。"""

    def __enter__(self):
        self.tmp = TemporaryDirectory()
        root = Path(self.tmp.name)
        d = root / "users" / "u" / "job_scraper"
        d.mkdir(parents=True)
        (d / "seen_jobs.json").write_text(json.dumps({
            "jd1": {"url": URL, "title": "AI产品经理", "company": "蓝湾智投科技",
                    "salary": "40-70k", "salaryMonths": 16, "location": "上海"},
        }, ensure_ascii=False), encoding="utf-8")
        self.patch = mock.patch.object(st, "ROOT", root)
        self.patch.start()
        return self

    def __exit__(self, *a):
        self.patch.stop()
        self.tmp.cleanup()

    def stored(self):
        return st.load("u", URL, "AI产品经理")


class OneCommandStoresIt(unittest.TestCase):
    def test_login_truncation_is_replaced_after_signin_and_never_downgrades_it(self):
        with _Bench() as b:
            st.save_from_text("u", URL, BODY + "登录查看完整内容", apply=True)
            self.assertTrue(st.is_partial(b.stored()))
            st.save_from_text("u", URL, BODY, apply=True)
            self.assertFalse(st.is_partial(b.stored()))
            result = st.save_from_text("u", URL, BODY, apply=True, partial=True)
            self.assertTrue(result["retained"])
            self.assertFalse(st.is_partial(b.stored()))

    def test_the_body_lands_and_can_be_read_back(self):
        with _Bench() as b:
            self.assertIsNone(b.stored(), "临时库本该是空的")
            r = st.save_from_text("u", URL, BODY, apply=True)
            got = b.stored()
            self.assertIsNotNone(got, "存了却读不回来 —— 键算错了")
            self.assertTrue(st.has_body(got))
            self.assertEqual(got["description"], BODY.strip())
            self.assertEqual(r["chars"], len(BODY.strip()))

    def test_a_dry_run_writes_nothing(self):
        with _Bench() as b:
            st.save_from_text("u", URL, BODY, apply=False)
            self.assertIsNone(b.stored(), "没加 --apply 却写盘了")

    def test_a_link_that_only_normalises_the_same_still_lands(self):
        """**这条是键的另一半。** 用户手上那个链接常常和库里存的不是同一个字符串
        —— 最常见的就是 `http` 对 `https`。键要拿**库里那条**的链接算，拿传进来的
        算就会存到一个谁也找不到的地方，而且照样写盘、照样不报错。

        （查询串不在此列：`norm_url` 有意保留它，`?from=wx` 归一化后并不等价，
        那种链接会走「库里没有这条」那一支停下来。）"""
        with _Bench() as b:
            st.save_from_text("u", "http://www.liepin.com/job/1234567.shtml",
                              BODY, apply=True)
            self.assertIsNotNone(b.stored(),
                                 "换个写法的同一个链接，存进去就读不回来了")

    def test_it_carries_the_fields_the_store_already_has(self):
        """带上已有的结构化字段，`--merge` 那一跳才不会白跑一趟。"""
        with _Bench():
            r = st.save_from_text("u", URL, BODY, apply=True)
            for f in ("salary", "salaryMonths", "location", "company", "title"):
                self.assertIn(f, r["fields"], f"「{f}」没带过去")


class TheTwoSilentFailuresAreRefused(unittest.TestCase):
    def test_an_unknown_link_stops_and_says_what_to_type(self):
        with _Bench() as b:
            with self.assertRaises(SystemExit) as cm:
                st.save_from_text("u", "https://example.com/nope", BODY, apply=True)
            msg = str(cm.exception)
            self.assertRegex(msg, "没有|不存在|找不到|未找到")
            self.assertIsNone(b.stored())
            self.assertIn("/job-scrape", msg, "没给该敲的那条命令")

    def test_the_caller_cannot_pass_a_title(self):
        """标题是键的一半。让调用方给，就是给「存了读不回来」开了口子。"""
        import inspect
        params = list(inspect.signature(st.save_from_text).parameters)
        self.assertNotIn("title", params, f"签名收了标题：{params}")

    def test_too_short_a_body_is_refused(self):
        with _Bench() as b:
            with self.assertRaises(SystemExit) as cm:
                st.save_from_text("u", URL, "就一句话", apply=True)
            self.assertIn(str(st._cli.JD_MIN_BODY), str(cm.exception))
            self.assertIsNone(b.stored(), "拒了却还是写了盘")

    def test_the_threshold_is_the_shared_one(self):
        """判据与 `--import-from` 同源，不许在这里另写一个数。"""
        minimum = st._cli.JD_MIN_BODY
        with _Bench() as b, mock.patch.object(st, "has_body", wraps=st.has_body) as shared:
            with self.assertRaises(SystemExit):
                st.save_from_text("u", URL, "字" * (minimum - 1), apply=True)
            self.assertTrue(shared.called)
            self.assertIsNone(b.stored())
            shared.reset_mock()
            st.save_from_text("u", URL, "字" * minimum, apply=True)
            self.assertTrue(shared.called)
            self.assertEqual(len(b.stored()["description"]), minimum)


class TheWorkflowNamesTheCommand(unittest.TestCase):
    def test_both_save_sites_select_stdin_for_browser_text(self):
        sections = re.split(r"(?m)^#{2,3} +", RANK)
        capture, = [s for s in sections if "fetch_details.py --missing" in s]
        batch, = [s for s in sections if "--import-from" in s and "deferred" in s]
        save = r"python tools/jd_store\.py --save <[^>]+> --apply"
        self.assertRegex(capture, rf"(?:当场|立即|马上)[^。]*(?:存|写入)[\s\S]*?{save}\s*<<")
        self.assertRegex(batch, rf"--import-from [^。\n]*--apply[^。]*浏览器[^。]*{save}[^。]*(?:标准输入|stdin)")

    def test_single_command_from_workflow_round_trips_without_json(self):
        args, = re.findall(r"(?m)^python tools/jd_store\.py (--save <[^>]+> --apply) <<", RANK)
        flags = re.sub(r"<[^>]+>", URL, args).split()
        with _Bench() as b, redirect_stdout(io.StringIO()), mock.patch("sys.stdin", io.StringIO(BODY)):
            self.assertEqual(st.main(["--user", "u", *flags]), 0)
            self.assertEqual(b.stored()["description"], BODY)
            self.assertEqual(b.stored()["title"], "AI产品经理")


if __name__ == "__main__":
    unittest.main()
