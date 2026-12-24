# -*- coding: utf-8 -*-
"""`/job-gmail-sync` 检出信号打架就不写盘，把人推给 `/job-outcome` —— 那边没这回事。

它的冲突规则写得很稳：

> 判出来的信号与这次投递当前的「是否已结案」相矛盾时（比如某家的投递记录刚写过
> 接近 `rejected` 的状态，却又来了一封「进入下一轮」；或者这一轮刚提议了 offer，
> 又来了拒信）——**不要提议覆盖它**。在 Step 6 里记成一条冲突，
> **留给用户手动跑 `/job-outcome` 定夺**。

报告里还专门有一节：「信号打架，要你自己判断（没提改动，用 `/job-outcome` 记）」。

**而这三个词当时在 `job-outcome.md` 里一次都没出现**（实测 2026-08-20，打架 0 次、冲突 0 次、矛盾 0 次；下面那几条断言补上之后才有）。用户带着两份互相
矛盾的证据过去，那边 Step 2 只会问一句「发生了什么」—— 交接落到地上就散了。

这是上一轮那个形状的第二例（A 说「这事去用 B」，B 不知道）：
`job-reset` 指着 `/job-user` 清 `upskill/`，而 `/job-user` 不列它。

## 为什么不能默认「后一封为准」

国内拒信多是**群发模板**：同一天群发，隔几天某个岗位重启、或另一个部门单独捞人
——两封都真，不是覆盖关系。反过来 offer 被撤回也真实存在。
所以按**证据**分三种，而不是按新旧；看不出来的那一种**不判**，
只把两封都追加进记录 —— 半年后回头看，「为什么这家先拒后邀」本身就是要查的东西。
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = (ROOT / "workflows" / "job-outcome.md").read_text(encoding="utf-8")
GMAIL = (ROOT / "workflows" / "job-gmail-sync.md").read_text(encoding="utf-8")


class ConflictingEvidence(unittest.TestCase):
    def test_gmail_holds_conflicts_and_clears_proposed_targets(self):
        import sys
        from unittest.mock import patch
        with patch.object(sys, "path", [str(ROOT / "tools"), *sys.path]):
            import gmail_sync
        record = dict(index=1, status="applied", version="v", ambiguous=False)
        for signals, expected in ((["interview"], ["direct"]), (["offer"], ["confirm"]),
                                  (["conflict"], ["conflict"]), (["reject", "interview"], ["conflict"] * 2),
                                  (["offer", "reject"], ["conflict"] * 2)):
            with self.subTest(signals=signals):
                messages = [dict(id=s, index=1, version="v", signal=s, unique=True, certain=True)
                            for s in signals]
                result = gmail_sync.review(messages, [record], [])
                self.assertEqual([r["action"] for r in result], expected)
                self.assertTrue(all(r["target"] is None for r in result if r["action"] == "conflict"))
        for status in ("rejected", "offer"):
            item, = gmail_sync.review(messages[:1] if status == "rejected" else messages[1:],
                                      [dict(record, status=status)], [])
            self.assertEqual((item["action"], item["target"]), ("conflict", None))
        self.assertEqual(record["status"], "applied")

    def test_workflows_agree_on_manual_handoff(self):
        gm = GMAIL.replace("*", "").replace("`", "")
        self.assertRegex(gm, r"(?:冲突|矛盾)[^。]*(?:不要|不|不得)[^。]*覆盖")
        self.assertRegex(gm, r"confirm[^。]*用户[^。]*批准[^。]*conflict[^。]*/job-outcome")
        self.assertRegex(gm, r"(?m)^### [^\n]*(?:打架|冲突)[^\n]*/job-outcome")
        seg, = [s for s in re.split(r"(?m)^## ", OUT) if "/job-gmail-sync" in s and "群发模板" in s]
        text = re.sub(r"[\s`*>]", "", seg)
        self.assertRegex(text, r"/job-gmail-sync[^。]*(?:打架|冲突|矛盾)")
        self.assertRegex(text, r"(?:两份|两封)[^。]*矛盾[^。]*证据")
        self.assertRegex(text, r"按证据[^。]*不按新旧")
        rows = [r.replace("*", "") for r in seg.splitlines() if r.startswith("> |")][2:]
        self.assertEqual(len(rows), 3)
        self.assertRegex(rows[0], r"同一.*推翻.*后.*状态.*新")
        self.assertRegex(rows[1], r"不同.*投递.*别改.*认.*新起")
        self.assertRegex(rows[2], r"(?:看不出|含糊).*不判.*状态.*不动.*追加")
        self.assertRegex(text, r"(?:三种|全部)[^。]*记录[^。]*追加[^。]*日期、发件人、标题")
        self.assertRegex(text, r"(?:幂等|不重复)[^。]*不[^。]*改写历史")
        self.assertRegex(text, r"(?:别|不能|不许)替[^。]*判[^。]*。[^。]*群发模板")
        self.assertRegex(text, r"问他[^？]*同一[^？]*两个岗")
        self.assertLess(seg.index(rows[0][:5]), seg.index("面试邀请"))

    def test_normal_paths_remain_available(self):
        text = re.sub(r"[\s`*]", "", OUT)
        self.assertRegex(text, r"问用户[^。]*归类[^。]*面试邀请[^。]*offer")
        self.assertRegex(text, r"/job-offer<公司>[^。]*报数字之前")
        self.assertRegex(text, r"追加新信息[^。]*不[^。]*重复[^。]*不[^。]*改写历史")
        self.assertRegex(text, r"猎头[^。]*邮箱")
        self.assertIn("followups.py--all", text)


if __name__ == "__main__":
    unittest.main()
