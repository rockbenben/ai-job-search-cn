"""审计需区分脚本可补和浏览器才能取回的职位描述。"""
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import _cli  # noqa: E402
import audit_pipeline as ap  # noqa: E402
import fetch_details as fd  # noqa: E402


class TheReachableCountIsNamed(unittest.TestCase):
    def test_recheck_queue_and_audit_use_the_same_channel(self):
        import json
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import jd_store as store
        self.assertEqual(fd.CLI_PORTAL, "liepin-search")
        with TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            user = "preview"
            p = root / "users" / user / "job_scraper" / "seen_jobs.json"
            p.parent.mkdir(parents=True)
            seen = {str(i): dict(url=f"https://example.org/{i}", portal=portal,
                                 title=f"岗位{i}", status="ranked", rank_breakdown={"来源": "读过 JD 正文"})
                    for i, portal in enumerate((fd.CLI_PORTAL, fd.CLI_PORTAL, "browser"))}
            with (patch.object(fd, "ROOT", root), patch.object(store, "ROOT", root),
                  patch.object(_cli, "pick_user", return_value=user)):
                for channel, expected in ((fd.CLI_PORTAL, 2), ("browser", 1)):
                    with self.subTest(channel=channel), patch.object(fd, "CLI_PORTAL", channel):
                        p.write_text(json.dumps({"seen": seen}), encoding="utf-8")
                        queue = fd.missing_urls(user, recheck=True)
                        self.assertEqual(len(queue), expected)
                        self.assertEqual({e["portal"] for e in queue}, {channel})
                        (level, _, message), = ap.check_claimed_reads_are_stored(seen, {})
                        self.assertEqual(level, "warn")
                        self.assertIn(f"其中 {expected} 个", message)
                        self.assertIn(f"另有 {len(seen)-expected} 个", message)
                        other = "browser" if channel != "browser" else "liepin-search"
                        self.assertIn(f"{other} {len(seen)-expected}", message)
                        self.assertIn("/job-scrape", message)
                        self.assertIn("浏览器", message)
                        self.assertNotIn("**", message)
                        self.assertLess(message.index("fetch_details.py --recheck`"),
                                        message.index("fetch_details.py --recheck --apply"))
                        self.assertRegex(message, r"(?:试运行|预览)[^。]*确认")
                reachable = {"0": seen["0"]}
                (_, _, message), = ap.check_claimed_reads_are_stored(reachable, {})
                self.assertIn("其中 1 个", message)
                self.assertNotIn("另有", message)
                with patch.object(fd, "judged_without_stored_body", return_value=False):
                    (level, _, message), = ap.check_claimed_reads_are_stored(seen, {})
                    self.assertEqual(level, "error")
                    self.assertRegex(message, r"复核队列[^。]*(?:认不出|遗漏|未覆盖)")
                self.assertEqual(ap.check_claimed_reads_are_stored({}, {}), [])


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：那 256 个真的跨渠道，而且够不着的那批真的不小。"""

    def _got(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        user = _cli.pick_user("", root=ROOT)
        seen, details = ap.load(user)
        ap._USER[:] = [user]
        self.details = details
        return seen, ap.check_claimed_reads_are_stored(seen, details)

    def _reported_count(self, message):
        match = re.search(r"其中 (\d+) 个 ", message)
        self.assertIsNotNone(match, message)
        return int(match.group(1))

    def test_it_fires_today(self):
        _seen, got = self._got()
        if not got:
            self.skipTest("都补齐了 —— 好事")
        self.assertIn("结论自称读过 JD", got[0][1])

    def test_the_out_of_reach_group_is_not_empty(self):
        """**支点。** 全在猎聘时这一条没有由头（那时 tail 也该是空的）。

        ## 2026-10-12：下限从「> 5」降到「> 0」

        原来那 5 不是一条质量线，是**「这个检查不是空转」**的下限。
        而这条尾巴是被真活干掉的：2026-10-12 这一轮补抓把 313 个岗的正文
        补到了 309 个，`fetch_details` 能够着的都补上了，够不着的从
        「一批」缩到 **1 个（51job-browser 1）—— 浏览器渠道的 JD 只能在
        抓取当次落库，下次跑 `/job-scrape` 顺手就有了**。

        语料变了就该重新量，而不是把语料变回那个数。这里守的还是原来那件事
        （这一栏不能是空的、这一句不能是空转），只是把「不小」换成「不空」——
        要是哪天它真的归零，`test_it_fires_today` 会先跳过，那时这条也该跟着退。
        """
        _seen, got = self._got()
        if not got:
            self.skipTest("都补齐了")
        if "另有" not in got[0][2]:
            self.skipTest("这一批全在猎聘 —— 那一句本来就该不出现")
        m = re.search(r"另有 (\d+) 个这个工具够不着", got[0][2])
        self.assertTrue(m)
        self.assertGreater(int(m.group(1)), 0)

    def test_the_two_numbers_add_up(self):
        """现算对账：够得着 + 够不着 = 总数。对不上就是判据分了叉。"""
        _seen, got = self._got()
        if not got:
            self.skipTest("都补齐了")
        msg = got[0][2]
        tot = int(re.search(r"^(\d+) 个岗的判词", msg).group(1))
        reach = self._reported_count(msg)
        m = re.search(r"另有 (\d+) 个这个工具够不着", msg)
        rest = int(m.group(1)) if m else 0
        self.assertEqual(reach + rest, tot, f"{reach} + {rest} ≠ {tot}")

    def test_a_hand_count_agrees(self):
        """逐个对照详情库，即使所有缺失记录都来自同一渠道也能验证。"""
        seen, got = self._got()
        saved = {_cli.norm_url(j.get("url")) for j in self.details.values()
                 if ap.jd_store.has_body(j)}
        expected = sum(1 for job in seen.values()
                       if job.get("portal") == fd.CLI_PORTAL
                       and "读过 JD" in str((job.get("rank_breakdown") or {}).get("来源") or "")
                       and _cli.norm_url(job.get("url")) not in saved)
        self.assertEqual(self._reported_count(got[0][2]) if got else 0, expected)


if __name__ == "__main__":
    unittest.main()
