# -*- coding: utf-8 -*-
"""面板和自检都说「问题多半在简历或投递方式上」—— 那是两个假设焊在一起。

零回音时，两处给的下一步都是「先催一遍，再回头审一遍简历」：

    面板（`build_dashboard._why_silent`）  「…这批才是信号。先催一遍…再回头审一遍简历。」
    自检（`doctor.next_step`）             「企业直招那批也全没回音，问题多半在简历或投递方式上。」

**「简历」和「投递方式」是两个完全不同的病，治法也完全不同** —— 而工具没有
任何一处去分辨是哪一个，直接开了「审简历」这一味药。

## 平台白给这个答案

国内主流平台在「投递记录 / 我的投递」里逐条标着这份简历有没有被打开
（猎聘、智联写「已查看 / 未查看」，BOSS 看那条会话对面点没点开）。它一眼就能分：

    大多已查看、还是没回  →  HR 打开了没往下走  →  这才轮到审简历
    大多未查看            →  简历根本没被打开    →  改简历没用，要换的是投什么岗、什么时候投

实测 2026-08-23：全仓 `已查看` / `未查看` / `简历状态` 这几个词**一次都没出现过**。
而活动用户 85 笔投递 0 回音、76 笔过了静默线，面板正照着未分辨的诊断让他去审简历。

## 为什么落在 Step 2b，而不是面板上

面板那句的顺序本来就是「**先催一遍**…再回头审简历」，而「催」就是
`/job-outcome followup` —— 检查放在那儿，天然排在审简历之前，
面板一个字都不用改。

而且这条**只对企业直招那一组成立**：猎头那组的「已查看」是顾问看了、
不是用人方看了。Step 2b 本来就已经按组分好（「猎头那批，催之前先看一眼邮箱」，
末句还写着「直招那一组不受影响」）—— 这条正是它的姊妹条，挂在同一个位置。
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_dashboard as bd  # noqa: E402

OUT = (ROOT / "workflows" / "job-outcome.md").read_text(encoding="utf-8")
from tests.test_outcome_followup import followup_section


class ReadReceiptAdvice(unittest.TestCase):
    def setUp(self):
        section = followup_section(OUT)
        agency, direct = re.split(r"(?m)^直招[^\n]*投递记录", section, maxsplit=1)
        self.assertIn("/job-gmail-sync", agency)
        self.assertRegex(agency, r"直招[^。]*(?:不受影响|不依赖|照常)")
        self.block = direct.split("followups.QUIET_DAYS")[0]

    def test_sites_and_opened_vs_unopened_actions(self):
        self.assertRegex(self.block, r"投递记录[^。]*我的投递[^。]*猎聘[^。]*智联[^。]*已查看[^。]*未查看[^。]*BOSS[^。]*会话")
        rows = [line for line in self.block.splitlines() if line.startswith("|") and "查看" in line]
        self.assertEqual(len(rows), 2)
        viewed, = [row for row in rows if "已查看" in row]
        unopened, = [row for row in rows if "未查看" in row]
        self.assertRegex(viewed, r"已查看.*(?:没回|未回).*/job-resume")
        self.assertNotIn("/job-resume", unopened)
        self.assertRegex(unopened, r"(?:改简历没用|不改简历|无需改简历).*岗.*(?:何时|时候|时间).*蓄水池")
        self.assertIn("04-job-evaluation.md", unopened)
        framework = (ROOT / "workflows/reference/04-job-evaluation.md").read_text(encoding="utf8")
        self.assertRegex(framework, r"蓄水池嫌疑[^\n]*first_seen")

    def test_agency_views_are_not_employer_views_and_unknown_is_not_unread(self):
        self.assertRegex(self.block, r"(?:只|仅)[^。]*直招[^。]*(?:意义|适用)")
        self.assertRegex(self.block, r"猎头[^。]*顾问[^。]*不[^。]*用人方")
        self.assertRegex(self.block, r"(?:未查|没标)[^。]*(?:未知|≠)")
        self.assertRegex(self.block, r"不显示[^。]*(?:照常|继续)[^。]*(?:别|不)[^。]*审简历[^。]*下一步")


if __name__ == "__main__":
    unittest.main()
