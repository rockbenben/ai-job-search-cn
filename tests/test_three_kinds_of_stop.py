# -*- coding: utf-8 -*-
"""退出码 1 有三种含义，只有一种该跳过。

2026-08-26 一天之内为这件事栽了三次，三次同一个形状：**工具报了一个不存在的
「停」，而流程教的是见 1 就收尾**，于是整条通着的渠道闲置一天。

1. **记账把自己劝退了。** `--note` 记完之后才问闸门，拿刚写下的那条动作跟
   自己比间隔，gap 恒等于 0.x 秒 —— 四家全中，每记一次账就回一次
   「记下了，但到线了」并返回退出码 1。
2. **额度是我们自己拍的。** 每轮 10 次、每天 2 轮、每天 60 次请求，
   没有一个来自平台。当天猎聘和 BOSS 都是被「今天已经跑满 2 轮」停掉的，
   而两条通道都是好的。**这四个数 2026-08-26 已经全删了**（本人裁定：额度该由
   平台判，我们只管两次动作之间的间隔），现在的闸门是 `GAP_S` 的 8/4/3 秒 +
   撞了才冷却 24 小时 —— 上面那几个数只是这次事故的现场，不是现行约束。
3. **名字给错了当成整家没戏。** 敲的是 `--round liepin`，而 `liepin` 在这套
   命名里指 CLI 那条通道（`CLI_CHANNELS`），不是整家。

第 3 条最值得记：文档里**早就写着**「渠道名要给准」，照样栽了。一条只在出错
之后才想得起来的规则等于没有规则 —— 所以它现在和另外两种停摆在同一张表里。

这个文件钉两件事：**三种停在消息上真的分得开**（不然那张表没法执行），
以及**那张表还在正本里**。
"""
import re
import datetime as dt
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import portal_budget as pb  # noqa: E402

NOW = dt.datetime(2026, 8, 26, 12, 0, 0)
SCRAPE = (ROOT / "workflows" / "job-scrape.md").read_text(encoding="utf-8")


class TheThreeShapesAreDistinguishable(unittest.TestCase):
    """判据只有两个词：**「太密」= 等，「停着」= 真封**。分不开这张表就没法执行。"""

    def test_a_gap_refusal_says_dense_and_never_says_blocked(self):
        for site in pb.PORTALS:
            with self.subTest(site=site):
                data = {}
                pb.note(data, site, 1, NOW, "navigate")
                ok, why = pb.check(data, site, NOW + dt.timedelta(seconds=1))
                self.assertFalse(ok)
                self.assertIn("太密", why)
                self.assertNotIn("停着", why,
                                 "等一下的消息里出现了「停着」——执行者会当成真封")

    def test_a_real_block_says_blocked_and_never_says_dense(self):
        data = {}
        pb.block(data, "BOSS", "要短信验证", NOW)
        ok, why = pb.check(data, "BOSS", NOW)
        self.assertFalse(ok)
        self.assertIn("停着", why)
        self.assertNotIn("太密", why)

    def test_asking_the_wrong_lane_does_not_condemn_the_site(self):
        """**第 3 次那一栽。** 问 CLI 得到「停着」，而浏览器那条一直通着。"""
        data = {}
        pb.block(data, "liepin-search", "CLI 撞 RATE_LIMITED", NOW)
        self.assertFalse(pb.check(data, "liepin-search", NOW)[0])
        self.assertTrue(pb.check(data, "liepin-browser", NOW)[0],
                        "浏览器那条被 CLI 的封控连坐了")
        self.assertTrue(pb.check(data, "猎聘", NOW)[0],
                        "问整家却答成了 CLI 那条 —— 那正是把通着的渠道判死")

    def test_the_alias_that_caused_it_still_means_the_cli_lane(self):
        """`liepin` 指的是 CLI 那条，不是整家 —— 这不是 bug，是命名。

        判据钉住它，是因为**表里第二行就是照它写的**：哪天它改成落到整家，
        那一行的举例（「你要开浏览器，它说的是 CLI」）就无声地过期了。
        """
        self.assertIn("liepin", pb.CLI_CHANNELS)
        self.assertEqual(pb.lane_of("liepin"), "cli")
        self.assertEqual(pb.site_of("liepin"), "猎聘")

    def test_bookkeeping_never_produces_a_stop(self):
        """第 1 次那一栽的反面：记一笔账不许自己变成一次「停」。"""
        for site in pb.PORTALS:
            with self.subTest(site=site):
                data = {}
                pb.note(data, site, 1, NOW, "navigate")
                self.assertTrue(pb.check(data, site, NOW, after_acting=True)[0])


class TheRuleIsInTheSourceOfTruth(unittest.TestCase):
    def test_each_refusal_maps_to_the_correct_action(self):
        rows = [line.split("|")[1:-1] for line in SCRAPE.splitlines() if line.startswith("|")]
        for signal, response in [(r"太密", r"--wait\s+navigate\s+--portal"),
                                 (r"CLI.*停着.*浏览器", r"liepin-browser"),
                                 (r"浏览器.*停着", r"只跳过.*通道.*报告")]:
            with self.subTest(signal=signal):
                action, = [row[-1] for row in rows if len(row) == 3 and re.search(signal, row[0])]
                self.assertRegex(action, response)
        self.assertRegex(SCRAPE, r"停着[^\n]*(?:看|核实|确认)[^\n]*--check <平台名>[^\n]*--check <渠道名>")

    def test_job_auto_points_here_instead_of_repeating(self):
        auto = (ROOT / "workflows" / "job-auto.md").read_text(encoding="utf-8")
        self.assertRegex(auto, r"等待[^。]*渠道[^。]*job-scrape\.md[^。]*Step 0\.46")
        self.assertNotRegex(auto, r"(?m)^\|[^|]*太密.*--wait")

    def test_browser_hold_does_not_change_the_cli_and_two_holds_stop_both(self):
        data = {}
        pb.block(data, "liepin-browser", "需要验证", NOW)
        self.assertTrue(pb.check(data, "liepin-search", NOW)[0])
        self.assertEqual(pb.effective_lane(data, "猎聘", NOW), "cli")
        pb.block(data, "liepin-search", "限流", NOW)
        for channel in ("liepin-search", "liepin-browser", "猎聘"):
            with self.subTest(channel=channel):
                self.assertFalse(pb.check(data, channel, NOW)[0])


class AWaitIsNotANextStep(unittest.TestCase):
    """`AGENTS.md`：倒计时不能当「下一步」。"""

    def test_the_rule_is_written_down(self):
        a = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertRegex(a, r"等[^。\n]*(?:不是|不能|不算)[^。\n]*下一步")
        self.assertRegex(a, r"等[^。\n]*(?:能做|可做|可执行)[^。\n]*(?:等完|结束|之后)[^。\n]*(?:敲|命令|运行)")

    def test_the_gate_obeys_it(self):
        """真拿闸门验一遍：拒绝语里不许只有倒计时。"""
        data = {}
        pb.block(data, "liepin-search", "CLI 撞 RATE_LIMITED", NOW)
        _ok, why = pb.check(data, "liepin-search", NOW + dt.timedelta(hours=5))
        self.assertNotIn("还剩", why, "倒计时又被当成下一步了")
        self.assertIn("python tools/liepin_health.py", why, "没给立即检测命令")
        self.assertIn("浏览器", why, "没说等的时候能做什么")


if __name__ == "__main__":
    unittest.main()
