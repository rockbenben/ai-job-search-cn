# -*- coding: utf-8 -*-
"""时间只决定何时探测，不直接解封。"""
import datetime as dt
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import portal_budget as PB  # noqa: E402

SCRAPE = (ROOT / "workflows" / "job-scrape.md").read_text(encoding="utf-8")

def _blocked_cli(hours=8):
    now = dt.datetime(2025, 1, 1, 10, 0)
    since = (now - dt.timedelta(hours=24 - hours)).isoformat(timespec="minutes")
    until = (now + dt.timedelta(hours=hours)).isoformat(timespec="minutes")
    data = {"猎聘": {"actions": [], "blocks": {"cli": {"until": until, "since": since,
                                     "why": "CLI 撞 RATE_LIMITED"}}}}
    return data, now


class TheRefusalSaysWhatToDo(unittest.TestCase):
    def test_it_says_the_clock_will_not_fix_it(self):
        data, now = _blocked_cli()
        ok, msg = PB.check(data, "liepin-search", now)
        self.assertFalse(ok)
        self.assertRegex(msg, "到期[^。]*自动[^。]*(?:检测|复查|检查)")
        for h in (25, 24 * 30):
            with self.subTest(hours=h):
                self.assertFalse(
                    PB.check(data, "liepin-search", now + dt.timedelta(hours=h))[0],
                    f"{h} 小时后它自己解开了 —— 那正是被裁掉的那件事")

    def test_it_names_the_real_action(self):
        data, now = _blocked_cli()
        _ok, msg = PB.check(data, "liepin-search", now)
        self.assertIn("python tools/liepin_health.py", msg)
        self.assertNotIn("--clear liepin-search", msg)

    def test_it_still_points_at_the_browser_lane(self):
        """**CLI 封着时浏览器是该走的那条**，refusal 里必须带上它。"""
        data, now = _blocked_cli()
        _ok, msg = PB.check(data, "liepin-search", now)
        self.assertIn("浏览器", msg)
        self.assertRegex(msg, r"(?:走|继续|改用)浏览器[^。]*(?:放慢|降速|减速)")
        self.assertNotRegex(msg, r"浏览器(?:也|需|应)?(?:停止|暂停|禁用)")

    def test_it_says_how_long_it_has_been_held(self):
        for hours in (1, 8, 19):
            data, now = _blocked_cli(hours)
            _, msg = PB.check(data, "liepin-search", now)
            self.assertRegex(msg, rf"已[^。]{{0,8}}(?<!\d){24 - hours}\s*小时")
            self.assertNotRegex(msg, "还剩|倒计时|剩余")


class BrowserRemainsAvailable(unittest.TestCase):
    def test_cli_cooldown_does_not_cap_browser_rounds(self):
        data, now = _blocked_cli()
        self.assertGreater(PB.SLOW_GAP_FACTOR, 1)
        delay = dt.timedelta(seconds=PB.gap_for("navigate") * PB.SLOW_GAP_FACTOR)
        for _ in range(25):
            ok, msg = PB.check(data, "liepin-browser", now)
            self.assertTrue(ok, msg)
            PB.note(data, "liepin-browser", 1, now, "navigate")
            now += delay


class TheWorkflowSaysItToo(unittest.TestCase):
    def test_scrape_requires_both_checks(self):
        self.assertRegex(SCRAPE, r"搜索(?:和|与|、)详情(?:均|都|全部)[^。]{0,6}自动恢复")
        import liepin_health as lh
        from contextlib import nullcontext
        from unittest.mock import patch

        url = "https://www.liepin.com/job/123.shtml"
        good = {"results": [{"url": url}]}
        for search, detail, healthy in (
            ({}, {}, False),
            ({"results": [{"url": "https://invalid.example/"}]}, {}, False),
            (good, {"description": ""}, False),
            (good, {"description": "安全验证" * 5}, False),
            (good, {"description": "负责产品规划与研发项目的交付实施"}, True),
        ):
            with self.subTest(search=search, detail=detail):
                data = {lh.SITE: {"actions": [], "checking": "token"}}
                with (patch.object(lh, "_request", side_effect=[search, detail]) as request,
                      patch.object(lh.time, "sleep"),
                      patch.object(lh, "file_lock", return_value=nullcontext()),
                      patch.object(PB, "load_stamped", return_value=(data, None)),
                      patch.object(PB, "save")):
                    result = lh._test("nobody", "token", PB.block_log(data, lh.CHANNEL), nullcontext())
                self.assertEqual(result[0], healthy)
                self.assertEqual(request.call_count, 2 if search == good else 1)
                if search == good:
                    self.assertEqual(request.call_args.args, ("detail", url))

    def test_report_prescribes_a_slow_browser_fallback_not_waiting(self):
        import re
        seg, = [s for s in re.split(r"(?m)^#{2,4}\s+", SCRAPE)
                if "liepin_health.py" in s and "--probe" in s and "自动恢复" in s]
        self.assertRegex(seg, r"(?:别|不要|禁止|不得)[^。]*冷却[^。]*下一步")
        self.assertRegex(seg, r"浏览器[^。]*(?:走|继续|使用)[^。]*(?:放慢|降速|减速)")


if __name__ == "__main__":
    unittest.main()
