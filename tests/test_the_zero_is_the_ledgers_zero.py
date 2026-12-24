# -*- coding: utf-8 -*-
"""「一个回音都没有」是**投递记录**的零，不是平台的零。

投递记录只有两个入口喂：他自己在总览页点，和 `/job-gmail-sync` 回写。
而**国内的回音基本不走邮箱** —— `job-gmail-sync.md` 开头就写着「在国内，
面试邀请多数不走邮件」，那张渠道表里 BOSS 是「完全看不见」、猎聘企业直招
「多半看不见」，末尾写着「这条命令不是回音的总入口」。

也就是说：**这个工具一条回音渠道都读不到。** 那个零永远只是台账的零。

实测活动用户 2026-08-25：88 条投递里 `channel` 全空、联系人一个没填、
备注提到邮件/邮箱的 **0 条**；过静默线的 76 个里 71 个是在会话里打的招呼。

## 这条测试是一次撤销的守卫

2026-08-25 这里一度接过一支「先跑 `/job-gmail-sync` 再决定催谁」。判据引的是
那张表里「猎头代招 → 看得见」那一行，**跳过了同一份文档开头那句相反的结论**。
对国内用户那是一条走不通的路，摆在页面最显眼的位置 —— 比它要修的问题更坏。
用户当场纠正：「job-gmail-sync 在中文里基本不用的」。

所以这里钉两件事：**口径要说出来**，而**动作不许再指向那条命令**。
"""
from __future__ import annotations

import importlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
bd = importlib.import_module("build_dashboard")

SYNC = (ROOT / "workflows" / "job-gmail-sync.md").read_text(encoding="utf-8")


def counts(**kw) -> dict:
    base = {
        "applied": 88, "ranked": 2200, "decided": 76, "replied": 0,
        "direct_decided": 33, "direct_replied": 0, "chat_decided": 70,
        "viewed_direct": 0, "unviewed_direct": 0,
        "interviewing": 0, "offers": 0, "waiting": 0,
        "applied_months": [8], "stage": "离职", "ready": 55,
        "expired_unsent": 0, "ready_old": 0, "off_supply": None,
    }
    base.update(kw)
    return base


def step(**kw):
    return bd.next_step(counts(**kw), True, [], n_unranked=0, n_sellable=9)






class TheDocumentAlreadySaidSo(unittest.TestCase):
    def test_channel_limits_and_manual_reconciliation(self):
        import re
        first = re.search(r"(?m)^\|", SYNC)
        self.assertIsNotNone(first)
        head = SYNC[:first.start()]
        self.assertRegex(head, r"(?:面试|邀约)[^。]*(?:多数不|大多不|主要不|通常不)[^。]*(?:邮件|邮箱)")
        for channel, reach in (("BOSS", "看不见|不可见|无法读取"),
                               ("企业直招", "看不见|不可见|无法读取"),
                               ("猎头代招", "看得见|可见|可读取")):
            row, = [s for s in SYNC.splitlines() if s.startswith("|") and channel in s]
            self.assertRegex(row.split("|")[-2], reach)
        self.assertRegex(SYNC, r"Gmail[^。]*(?:不是|不覆盖|不能)[^。]*(?:总入口|全部|所有)")
        self.assertRegex(SYNC, r"channel[^。]*站内信[^。]*/job-outcome")


class NoLeftoverMachinery(unittest.TestCase):
    """撤销要撤干净：那套标记与状态文件的判据不该还留在代码里。"""

    def test_no_inbox_flags_remain(self):
        for f in ("build_dashboard.py", "doctor.py", "export_web_data.py"):
            src = (ROOT / "tools" / f).read_text(encoding="utf-8")
            for name in ("inbox_never_read", "inbox_unreadable", "inbox_path"):
                with self.subTest(f=f, name=name):
                    self.assertNotIn(name, src)

    def test_the_workflow_no_longer_asks_for_a_marker(self):
        self.assertNotIn("unavailable", SYNC)
        self.assertNotIn("inbox_path", SYNC)


if __name__ == "__main__":
    unittest.main()
