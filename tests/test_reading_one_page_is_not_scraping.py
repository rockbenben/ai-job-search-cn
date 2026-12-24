# -*- coding: utf-8 -*-
"""同一个文件里，一条说「勾着就抓」，一条说「每次都要问」。

`job-auto.md` 开头（2026-08-19 第二次裁定）：

> 现在**勾选框是唯一开关**；要临时不碰账号用 `--no-browser`。

而同一个文件「永远归人」那张表里留着一行：

> | **用登录态浏览器抓取** | 同「撞风控」——用的是他的账号 |

裁定改了开关的归属，这一行没跟着改。**一个流程里两条相反的规则，执行者只能挑一条。**

## 挑错那一次的代价

实测 2026-08-24：`/job-apply --top 20` 选出一个 BOSS 的岗、JD 取不到。
执行者照「永远归人」那一行停下来问用户要不要开浏览器 —— 而 `job-apply.md`
在同一件事上写得毫不含糊：

> **「JD 抓不到」不是需要用户输入的地方——是你还没用浏览器。**
> 跳过这一层直接记阻塞，等于把工作流已经给你的能力原样退还给用户。

用户当场纠正：**「除了猎聘 cli，其他都应该通过浏览器的，你不该问」**。

## 现在的边界

    归机器   用浏览器读一页（取 JD、确认岗位还在不在）—— 单页访问，密度远低于抓取
    归机器   勾着的那几家的抓取 —— 勾选框就是那个点头，密度由额度闸门管
    归人     取消勾选 / 把某一家勾回来 —— 那是「要不要用我的账号」这个决定本身

判据是**「点过的头不要再问第二遍」**，不是「碰不碰账号」。后者会把每一次页面
访问都变成一道闸门，而取数顺位里浏览器本来就是第 2 层 —— 除了猎聘有免登录接口，
其余三家只有这一条路。
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
AUTO = (ROOT / "workflows" / "job-auto.md").read_text(encoding="utf-8")
SCRAPE = (ROOT / "workflows" / "job-scrape.md").read_text(encoding="utf-8")
APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")
AGENTS = (ROOT / "AGENTS.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*(?:>|#:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


def responsibility_table(marker):
    tables = re.findall(r"(?m)(?:^\|.*\|[ \t]*\n)+", AUTO)
    table, = [t for t in tables if marker in t and "勾" in t]
    return table


def machine_table():
    return responsibility_table("writeback --apply")


def human_table():
    return responsibility_table("验证码")


class TheTwoTablesDoNotContradict(unittest.TestCase):
    def test_browser_scraping_is_no_longer_always_the_humans(self):
        self.assertNotRegex(human_table(), r"\|[^|\n]*浏览器[^|\n]*(?:抓取|采集)")

    def test_reading_one_page_is_on_the_machine_side(self):
        self.assertRegex(machine_table(), r"浏览器[^|\n]*(?:一页|单页)[^|\n]*JD[^|\n]*(?:还在|在招|有效)")

    def test_scraping_the_ticked_ones_is_on_the_machine_side(self):
        self.assertRegex(machine_table(), r"勾[^|\n]*(?:抓取|采集).*?(?:不要再问|无需再问|免确认)")

    def test_the_humans_half_is_the_checkbox_decision(self):
        self.assertRegex(human_table(), r"(?:取消勾选|关闭)[^|\n]*(?:勾回|开启|恢复).*?(?:不再归他|自动执行)")

    def test_site_switch_applies_to_both_workflows(self):
        self.assertRegex(AUTO, r"portals\.json[^。]*勾选[^。]*(?:唯一开关|决定)")
        self.assertRegex(SCRAPE, r"勾[^。]*抓[^。]*取消勾选[^。]*跳过")
        self.assertIn("--no-browser", SCRAPE)

    def test_no_row_says_browser_use_needs_asking(self):
        """兜底：归人那张表里不许再出现「用浏览器」这类执行动作。

        判据是**动作 vs 决定**：表里该放的是「决定」（勾不勾、等多久、投不投），
        放进「怎么执行」就会把每一次页面访问都变成一道闸门。
        """
        for row in human_table().splitlines():
            if not row.startswith("| **"):
                continue
            with self.subTest(row=row[:40]):
                self.assertNotRegex(
                    row, r"\*\*[^*]*用[^*]*浏览器[^*]*抓取\*\*",
                    "归人表里又出现了一个执行动作")


class TheApplySideAlreadySaidIt(unittest.TestCase):
    """`job-apply.md` 在同一件事上一直是对的 —— 冲突的是 `job-auto.md` 那一行。"""

    def test_browser_fallback_precedes_the_block_decision(self):
        section, = [s for s in re.split(r"(?m)^#### ", APPLY)
                    if "cdp-portals.md" in s and "blocked" in s]
        before, after = flat(section.replace("*", "")).split("cdp-portals.md", 1)
        self.assertRegex(before, r"(?:不|无需|禁止)[^。]*(?:问|提问)")
        self.assertRegex(before, r"公开接口[^。]*(?:取不到|失败|不可用)[^。]*浏览器")
        self.assertRegex(after, r"权限[^。]*(?:授权|请用户)")
        self.assertNotRegex(before, r"公开接口[^。]*(?:直接|立即)(?:记|标).*阻塞")
        self.assertRegex(after, r"完整\s*JD[^|]*\|[^|]*存[^|]*评估")
        self.assertRegex(after, r"已下线[^|]*\|[^|]*expired[^|]*不评估")
        self.assertRegex(after, r"聚合页[^|]*\|[^|]*待核")
        self.assertRegex(after, r"(?:只有|仅当)[^。]*阻塞[^。]*未登录[^。]*反爬[^。]*验证码[^。]*手动")
        self.assertIn('"blocked"', after)


class BrowserPlan(unittest.TestCase):
    def setUp(self):
        import datetime as dt
        import sys
        import tempfile
        from unittest.mock import patch
        sys.path.insert(0, str(ROOT / "tools"))
        import portal_budget as pb
        self.pb = pb
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = pathlib.Path(tmp.name)
        self.enterContext(patch.object(pb, "ROOT", root))
        self.switch = root / "users" / "demo" / "job_scraper" / "portals.json"
        self.switch.parent.mkdir(parents=True)
        self.now = dt.datetime(2030, 1, 1)
        self.data = {}

    def plan(self):
        return {name: ok for ok, name, _ in self.pb.round_plan(self.data, "demo", self.now)}

    def test_default_includes_browser_and_public_api(self):
        self.assertTrue(self.plan()["liepin-search"])
        self.assertTrue(self.plan()["liepin-browser"])

    def test_disable_removes_both_lanes_only_for_that_site(self):
        self.switch.write_text('{"猎聘":false}', encoding="utf-8")
        plan = self.plan()
        self.assertNotIn("liepin-browser", plan)
        self.assertNotIn("liepin-search", plan)
        self.assertTrue(plan["boss-browser"])

    def test_enabled_choice_survives_multiple_rounds(self):
        self.switch.write_text('{"猎聘":true}', encoding="utf-8")
        for _ in range(2):
            self.assertTrue(self.plan()["liepin-browser"])

    def test_reenabling_does_not_clear_a_challenge(self):
        self.pb.block(self.data, "liepin-browser", "验证", self.now)
        self.switch.write_text('{"猎聘":false}', encoding="utf-8")
        self.assertNotIn("liepin-browser", self.plan())
        self.switch.write_text('{"猎聘":true}', encoding="utf-8")
        self.assertFalse(self.plan()["liepin-browser"])
        self.assertTrue(self.plan()["liepin-search"])
class TheOrderOfChannelsBacksItUp(unittest.TestCase):
    """「除了猎聘，其余只有浏览器这条路」不是我们的说法，是取数顺位写着的。"""

    def test_browser_fallback_matches_the_site_policy(self):
        from tests._workflow_rules import rule, sections
        ladder, = [s for s in sections(rule(AGENTS, "capabilities"), 3) if "job-add-portal" in s]
        tiers = re.findall(r"(?m)^(\d+)\.\s*(.+)", ladder)
        self.assertEqual([n for n, _ in tiers], ["1", "2", "3", "4"])
        self.assertRegex(tiers[0][1], r"公开\s*API")
        self.assertRegex(tiers[1][1], r"浏览器.*直控")
        self.assertRegex(ladder, r"BOSS[^。]*前程无忧[^。]*智联[^。]*(?:无|没有)[^。]*免登录\s*API")
        self.assertRegex(machine_table(), r"猎聘[^。]*免登录[^。]*(?:其余三家|其他平台)[^。]*(?:这条路|浏览器)")


if __name__ == "__main__":
    unittest.main()
