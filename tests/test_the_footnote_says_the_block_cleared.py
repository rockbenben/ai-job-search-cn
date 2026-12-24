# -*- coding: utf-8 -*-
"""关掉的那一家，行尾只说「你关掉了这家」—— 没说当初拦它的已经解了。

`portal_budget` 的状态行长这样（实测活动用户 2026-08-23）：

    猎聘   可以抓   今天 0/2 轮 · 猎聘 可以动　← 你在总览页关掉了这家

**多数人关掉一家是因为当时撞了风控。** 拦解了平台不会通知，勾就一直关着 ——
而 `/job-auto` 的补货**只看勾选框**。它照常跑两轮、零新增、触发停手条件、
报告写「挖不动了」，**而矿根本没开**。

代价可量：那一家占语料 **85%**（2232/2638），四家里唯一还在产可投岗的也是它
（可投 8，其余三家合计 1）。

## 试过改第一列，撤回了

那一列上写的是**动词**，而读的人在那个位置问的是「这一轮会不会抓它」——
答案是不会。所以第一版把它改成了「关着（额度没问题）」。

**撤回。** `test_the_two_gates_mention_each_other` 钉着一条有理由的裁定：
平台那道门（额度/风控）和他的开关是**两道门，不许合并 —— 合并了就说不清是
哪一层挡的**。改第一列正是合并。而要的那个用户收益不碰它也拿得到：

- 注脚多说一句「当初拦它的已经解了」（只答开关那道门，不进判词列）；
- `job-scrape.md` 开抓前先看一眼（那才是这件事真正咬人的地方；2026-08-25 从 job-auto.md 归位过去）。

措辞偏好不足以推翻一条写了理由的裁定 —— 这一段留在这里，免得下一轮又试一次。
"""
import datetime as dt
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import portal_budget as PB  # noqa: E402

AUTO = (ROOT / "workflows" / "job-auto.md").read_text(encoding="utf-8")
SCRAPE = (ROOT / "workflows" / "job-scrape.md").read_text(encoding="utf-8")
NOW = dt.datetime(2026, 8, 23, 10, 0, 0)


def _line(site, data=None, off=()):
    for ln in PB.status_lines(data or {}, NOW, set(off)):
        if ln.strip().startswith(site):
            return ln
    raise AssertionError(f"没有 {site} 这一行")


class TheFootnoteSaysTheBlockHasCleared(unittest.TestCase):
    def test_release_notice_requires_a_disabled_site_and_a_cleared_hold(self):
        release = r"(?:已|现已).{0,6}(?:解除|解了|恢复|解封)"
        for site in PB.HOME:
            with self.subTest(site=site):
                data = {}
                PB.block(data, site, "验证", NOW)
                blocked = _line(site, data, {site})
                self.assertRegex(blocked.split("←")[-1], r"关闭|关掉|未勾选")
                self.assertNotRegex(blocked, release)
                PB.clear(data, site, NOW)
                normal = _line(site, data)
                self.assertNotIn("←", normal)
                self.assertNotRegex(normal, release)
                disabled = _line(site, data, {site})
                self.assertTrue(disabled.startswith(normal))
                self.assertRegex(disabled.split("←")[-1], release)
                self.assertRegex(_line(site, off={site}).split("←")[-1], release)

    def test_legacy_site_hold_also_suppresses_release(self):
        data = {"猎聘": {"blocked_until": (NOW + dt.timedelta(hours=5)).isoformat()}}
        note = _line("猎聘", data, {"猎聘"}).split("←")[-1]
        self.assertRegex(note, r"关闭|关掉|未勾选")
        self.assertNotRegex(note, r"已.{0,6}(?:解|恢复)")

    def test_every_portal_still_gets_exactly_one_line(self):
        """每个平台恰好一行平台行 —— 少一家就等于那家的状态没人报。

        2026-08-28 起平台行下面还挂**通道子行**（`    └ `开头），
        所以钉的是「平台行数 == 平台数」，不是「总行数 == 平台数」：
        `job-scrape.md` 那张渠道表是 5 条，而这份输出原来只有 4 行，
        猎聘的第二条通道被压进行尾注脚里，实测漏跑了两次。
        """
        lines = PB.status_lines({}, NOW, {"猎聘"})
        top = [ln for ln in lines if not ln.strip().startswith("└")]
        self.assertEqual(len(top), len(PB.PORTALS))
        for site in PB.PORTALS:
            with self.subTest(site=site):
                self.assertEqual(sum(1 for ln in top
                                     if ln.strip().startswith(site)), 1)

    def test_a_two_lane_portal_shows_both_lanes(self):
        """猎聘那两条通道各要有自己一行，且带上能传给 `--check` 的渠道名。"""
        lines = PB.status_lines({}, NOW)
        sub = [ln for ln in lines if ln.strip().startswith("└")]
        self.assertEqual(len(sub), 2, f"通道子行数不对：{sub}")
        self.assertTrue(any("liepin-search" in ln for ln in sub))
        self.assertTrue(any("liepin-browser" in ln for ln in sub))

    def test_the_rounds_and_why_columns_survive(self):
        """关着的那一行照样要带额度原话 —— 那一栏答的是别的问题。
        （`why` 的措辞随状态变，这里只验它没被吞掉。
        原来还验一栏「今天 N/2 轮」，2026-08-26 轮次概念删了。）"""
        ln = _line("猎聘", off={"猎聘"})
        tail = ln.split("　")[0].split(None, 2)[2].strip()
        self.assertTrue(tail, "额度那一栏被吞掉了")
        self.assertIn("额度", tail)

    def test_the_switch_never_changes_the_platform_verdict(self):
        for site in PB.HOME:
            data = {}
            for blocked in (False, True):
                with self.subTest(site=site, blocked=blocked):
                    if blocked:
                        PB.block(data, site, "验证", NOW)
                    normal = _line(site, data)
                    disabled = _line(site, data, off={site})
                    self.assertTrue(disabled.startswith(normal))
                    self.assertGreater(len(disabled), len(normal))


class TheAutoLoopLooksBeforeItDigs(unittest.TestCase):
    def _seg(self):
        sections = re.split(r"(?m)^#{1,4} ", SCRAPE)
        section, = [s for s in sections if re.search(r"portal_budget\.py\s*\|\s*grep\b", s)]
        return section

    def test_scrape_owns_the_check(self):
        self.assertRegex(self._seg(), r"python\s+tools/portal_budget\.py")
        self.assertNotRegex(AUTO, r"portal_budget\.py\s*\|\s*grep\b")
        self.assertIn("/job-scrape --no-rank", AUTO)

    def test_documented_filter_selects_only_switched_off_sites(self):
        command, = [line for line in self._seg().splitlines() if "| grep" in line]
        needle = re.search(r"grep\s+(\S+)", command)[1]
        for site in PB.HOME:
            with self.subTest(site=site):
                lines = PB.status_lines({}, NOW, {site})
                self.assertEqual([line for line in lines if needle in line], [_line(site, off={site})])
                self.assertNotIn(needle, _line(site))
                self.assertIn(needle, _line(site, off={site}).split("←")[-1])

    def test_only_complete_rounds_can_exhaust_a_scope(self):
        from auto_progress import round_progress
        ids = ["r1", "r2"]
        for sites, expected in (([], False), (["BOSS", "智联"], False), (["BOSS"], True)):
            with self.subTest(sites=sites):
                log = []
                for rid in ids:
                    log.append(dict(round_id=rid, expected=sites))
                    log.append(dict(round_id=rid, portal="BOSS", query="设计", city="北京", page=1, new=0))
                self.assertEqual(round_progress(log, {}, ids)["stop_empty"], expected)

    def test_disabled_portal_is_not_a_failed_search(self):
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp, patch.object(PB, "ROOT", Path(tmp)):
            switch = Path(tmp) / "users/demo/job_scraper/portals.json"
            switch.parent.mkdir(parents=True)
            original = '{"猎聘":false}'
            switch.write_text(original, encoding="utf-8")
            lanes = [name for ok, name, _ in PB.round_plan({}, "demo", NOW) if ok]
            self.assertIn("boss-browser", lanes)
            self.assertNotIn("liepin-search", lanes)
            self.assertNotIn("liepin-browser", lanes)
            self.assertEqual(switch.read_text(encoding="utf-8"), original)

    def test_switch_is_the_users_choice(self):
        seg = self._seg()
        self.assertRegex(seg, r"(?:别|不可|禁止|不得|不应|不能|不)[^。]*?(?:替|自动|自行)[^。]*?(?:开|勾)")
        self.assertRegex(seg, r"(?:不勾|关闭|未勾)[^。]*(?:照常跑|继续|照跑)")
        self.assertRegex(AUTO, r"portals\.json[^。]*勾选[^。]*(?:唯一|决定)")

    def test_the_query_yield_step_survives(self):
        """补货完跑 `query_yield --apply` 答的是另一件事，不许被挤掉。"""
        self.assertIn("python tools/query_yield.py --apply", AUTO)


class TheSwitchSourceIsUnchanged(unittest.TestCase):
    """这一行的判据来自 `switched_off`。它变了，上面全部落空。"""

    def test_status_uses_the_supplied_switches(self):
        from unittest.mock import patch
        with patch.object(PB, "switched_off", side_effect=AssertionError("重复读取开关")):
            self.assertNotEqual(PB.status_lines({}, NOW), PB.status_lines({}, NOW, {"BOSS"}))

    def test_the_caller_passes_it(self):
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import StringIO
        import tempfile
        with tempfile.TemporaryDirectory() as tmp, patch.object(PB, "ROOT", Path(tmp)):
            switch = Path(tmp) / "users/demo/job_scraper/portals.json"
            switch.parent.mkdir(parents=True)
            switch.write_text('{"BOSS":false}', encoding="utf-8")
            output = StringIO()
            with redirect_stdout(output), patch.object(PB, "status_lines", wraps=PB.status_lines) as status:
                self.assertEqual(PB.main(["--user", "demo"]), 0)
            status.assert_called_once()
            self.assertEqual(status.call_args.args[2], {"BOSS"})
            self.assertIn("BOSS", output.getvalue())


if __name__ == "__main__":
    unittest.main()
