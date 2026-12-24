"""在线简历只在收尾刷新，网页与手机分开安排。"""
from datetime import date, timedelta
from unittest.mock import patch
import sys
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUTO = (ROOT / "workflows" / "job-auto.md").read_text(encoding="utf-8")
RESUME = (ROOT / "workflows" / "job-resume.md").read_text(encoding="utf-8")


DISPATCH = re.compile(r"(?m)^(?![>#]).*?`/job-refresh`")


def _closing():
    sections = re.split(r"(?m)^#{1,3}\s+", AUTO)
    closing, = [s for s in sections if DISPATCH.search(s)]
    return closing


class TheClosingReportSaysIt(unittest.TestCase):
    def test_refresh_is_dispatched_once_after_the_backlog_check(self):
        dispatch, = DISPATCH.finditer(AUTO)
        check, = re.finditer(r"(?m)^python\s+tools/doctor\.py\s*$", AUTO)
        self.assertLess(check.end(), dispatch.start())
        self.assertRegex(_closing(), r"只[在有][^。]*材料")
        self.assertRegex(_closing(), r"(?:执行|跑|调用)[^。]*?/job-refresh")

    def test_refresh_does_not_authorize_other_actions(self):
        closing = _closing()
        self.assertRegex(closing, r"只[^。]*(?:刷新|时间戳)")
        self.assertRegex(closing, r"(?:内容|设置)[^。]*(?:花钱|付费)[^。]*投[^。]*不")
        self.assertRegex(closing, r"(?:活跃|HR)[^。]*(?:搜|排序|翻)")
        self.assertNotRegex(closing, r"(?m)^\s*\|")

    def setUp(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import resume_refresh
        self.refresh = resume_refresh
        self.today = date(2030, 2, 1)
        self.done = {}
        self.enterContext(patch.object(resume_refresh.ex, "resume_refreshed", return_value=self.done))

    def test_only_web_capable_sites_can_be_automated(self):
        self.assertCountEqual(self.refresh.todo("demo", self.today), ["猎聘", "智联"])
        self.assertCountEqual(self.refresh.todo_app("demo", self.today), ["BOSS", "前程无忧"])

    def test_no_second_refresh_today(self):
        self.done["猎聘"] = self.today.isoformat()
        self.assertEqual(self.refresh.todo("demo", self.today), ["智联"])

    def test_next_day_is_due_again(self):
        self.done["智联"] = self.today.isoformat()
        self.assertIn("智联", self.refresh.todo("demo", self.today + timedelta(days=1)))

    def test_when_every_site_is_done_both_queues_are_empty(self):
        for site in ("猎聘", "智联", "BOSS", "前程无忧"):
            self.done[site] = self.today.isoformat()
        self.assertEqual(self.refresh.todo("demo", self.today), [])
        self.assertEqual(self.refresh.todo_app("demo", self.today), [])

    def test_mobile_completion_is_independent(self):
        self.done["BOSS"] = self.today.isoformat()
        self.assertEqual(self.refresh.todo_app("demo", self.today), ["前程无忧"])
        self.assertCountEqual(self.refresh.todo("demo", self.today), ["猎聘", "智联"])

    def test_each_web_site_has_an_entry_and_success_check(self):
        for row in self.refresh.status("demo", self.today):
            if row["网页能刷"]:
                self.assertTrue(row["入口"].startswith("https://"))
                self.assertTrue(row["怎么算成功"])

    def test_it_does_not_copy_the_whole_checklist(self):
        """公开范围、求职状态那几项归 2.6。抄过来就会两处分叉 ——
        这个仓库里那条「一条规则贴在两个地方就等着它们各长各的」。"""
        seg = _closing()
        for item in ("简历公开范围", "简历完整度", "屏蔽现任公司"):
            with self.subTest(item=item):
                self.assertNotIn(item, seg, f"把 2.6 的「{item}」抄过来了")
        rows = re.findall(r"^\s*\|", seg, re.M)
        self.assertEqual(rows, [], "这一节自己又画了一张核对表")

    def test_profile_settings_stay_in_resume_review(self):
        self.assertRegex(_closing(), r"(?:公开范围|求职状态|期望岗位)[^。]*/job-resume")


class ThePremiseStillHolds(unittest.TestCase):
    """这一句借的是 2.6 的判据。2.6 那半没了，它就成了无源之水。"""

    def test_section_two_six_still_exists(self):
        self.assertIn("### 2.6 在线简历", RESUME)

    def test_the_refresh_row_still_says_daily(self):
        i = RESUME.index("### 2.6 在线简历")
        seg = RESUME[i:i + 3000]
        self.assertIn("最近刷新/活跃时间", seg)
        self.assertIn("每天都要做", seg,
                      "2.6 不再把刷新叫「每天都要做的事」—— auto 那一句的前提没了")

    def test_the_tool_still_refuses_to_touch_the_platform(self):
        """2.6 仍然把手缩着 —— 只是「刷新」那一行被明确摘了出去。
        缩到只剩一句「都不能改」会和 auto 收尾直接打架；
        写成「一项例外都没有」也一样 —— 两边分叉正是这条测试要挡的。"""
        i = RESUME.index("### 2.6 在线简历")
        seg = RESUME[i:i + 3000]
        self.assertIn("没有一项是这个工具能替你改的", seg)
        self.assertRegex(seg, r"除了「刷新」那一行|刷新.{0,6}例外",
                         "2.6 没把刷新摘出去 —— 和 auto 收尾自相矛盾")
        self.assertIn("/job-refresh", seg, "2.6 没指向那条单独的命令")

    def test_auto_still_reports_the_four_numbers(self):
        """原来那份总账答的是另一件事，不许被这次加的挤掉。"""
        report, = [s for s in re.split(r"(?m)^##\s+", AUTO) if DISPATCH.search(s)]
        fields = (r"评[估分了]*(?:多少|数量|数)", r"可投(?:多少|数量|数)",
                  r"出[^。]*材料|材料(?:数|份数)", r"队列[^。]*(?:剩|余|数量)", r"为什么停|停[^。]*原因")
        demands = [p for p in re.split(r"\n\s*\n", report) if not p.startswith(">")]
        self.assertTrue(any(all(re.search(f, p) for f in fields) for p in demands),
                        "收尾报告须同时说明评分数、可投数、材料数、队列余量和停止原因")


class TheOutboundOnlyBlindSpotIsRealElsewhere(unittest.TestCase):
    """零回音那句诊断只给两种可能，第三种（搜不到）不在里面 ——
    这条不要求改它（措辞归 doctor），只盯着别有人把 auto 这一句删掉之后
    整个仓库又回到「只有主动投」那一种模型。"""


    def test_at_least_one_daily_surface_names_the_inbound_path(self):
        """`/job-auto` 是他每天跑的那条。它和 2.6 之外，没有第三处说过这一路。"""
        self.assertTrue(
            any("在线简历" in (ROOT / "workflows" / f"{c}.md").read_text(encoding="utf-8")
                for c in ("job-auto", "job-resume")),
            "没有任何一条日常命令提过「HR 反过来搜你」这一路")


if __name__ == "__main__":
    unittest.main()
