# -*- coding: utf-8 -*-
"""收尾那份「要改的」印给人看，卡在 12 条 —— 而排队的是 `/job-auto`。

`--actionable` 收尾会印一段「其中 N 个要改已有内容，这几个一个一个跑」，
后面跟 `_REWRITE_SHOWN = 12` 条命令，再接一句：

> 另有 22 个，改完这批再跑一次自检就会列出来：
>     python tools/audit_pipeline.py --actionable

**那句话是对人说的**，而且对人是对的（`_REWRITE_SHOWN` 上面写着：再多就是
一屏命令，读的人不会一条条敲）。可 `/job-auto` 照它走，一轮只改得动 12 个，
剩下的等下一轮 —— 等于把排队这件事交回给了用户，而这条命令的全部承诺
就是「中途不用你盯着」。实测 2026-09-01：手上 34 个。

所以另开一个不截断的出口 `--rewrite-list`：一行一个链接，给机器排队用。
两份输出**同一个集合**（`_cli.LIVE_REWRITE`），不另立名单。
"""
import contextlib
import io
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import _cli  # noqa: E402
import audit_pipeline as ap  # noqa: E402

#: 比上限多一截，好让「截没截断」看得出来。
MANY = [f"https://x/{i}.html" for i in range(ap._REWRITE_SHOWN + 9)]


def _run_flag(*argv):
    """喂一批「要改」的岗，跑一次 CLI → `(退出码, 打印出来的话)`。

    `run` 换成桩：真跑一遍要读职位库，而这里要钉的是**这个出口印什么**。
    """
    def _stub(user, only="", actionable=False):
        if actionable:                       # 只有这一档才会攒到名单
            for u in MANY:
                _cli.note_live([u], rewrite=True)
        return [("warn", "某检查", "某说明")]

    keep_seen, keep_rw = set(_cli.LIVE_SEEN), dict(_cli.LIVE_REWRITE)
    _cli.LIVE_SEEN.clear()
    _cli.LIVE_REWRITE.clear()
    buf = io.StringIO()
    try:
        with mock.patch.object(ap, "run", _stub), \
                mock.patch.object(ap._cli, "pick_user", lambda *a, **k: "u"), \
                contextlib.redirect_stdout(buf):
            code = ap.main(list(argv))
    finally:
        _cli.LIVE_SEEN.clear()
        _cli.LIVE_SEEN.update(keep_seen)
        _cli.LIVE_REWRITE.clear()
        _cli.LIVE_REWRITE.update(keep_rw)
    return code, buf.getvalue()


class TheMachineReadableListIsWhole(unittest.TestCase):

    def test_it_prints_every_one(self):
        """不截断 —— 这一条就是它存在的理由。"""
        _code, out = _run_flag("--rewrite-list")
        got = [ln for ln in out.splitlines() if ln.strip()]
        self.assertEqual(len(got), len(MANY),
                         f"印了 {len(got)} 条，手上有 {len(MANY)} 条")
        self.assertEqual(got, MANY)

    def test_it_prints_links_not_prose(self):
        """给机器排队的东西里不许混人话 —— 混了就得先解析一遍。"""
        _code, out = _run_flag("--rewrite-list")
        self.assertNotIn("/job-apply", out)
        self.assertNotIn("另有", out)

    def test_it_turns_the_actionable_tier_on_by_itself(self):
        """**不进那一档，`live_tail` 一次都不会被调到，这里恒为空。**

        少了这一下，它是一条永远印零行的命令 —— 而零行读起来就是「没活」。
        """
        _code, out = _run_flag("--rewrite-list")
        self.assertTrue(out.strip(), "这个出口什么也没印 —— 那一档没打开")

    def test_the_human_facing_one_still_stops_at_twelve(self):
        """反向支点：人看的那份不许跟着放开 —— 一屏命令没人一条条敲。"""
        lines = ap.rewrite_commands(MANY)
        cmds = [l for l in lines if "/job-apply" in l]
        self.assertEqual(len(cmds), ap._REWRITE_SHOWN)
        self.assertTrue(any("另有" in l for l in lines), "截断了却不说")


class TheTwoQueuesStayInStep(unittest.TestCase):
    AUTO = (ROOT / "workflows" / "job-auto.md").read_text(encoding="utf-8")
    QUEUES = ("stale_materials.py", "audit_pipeline.py --rewrite-list")

    @staticmethod
    def phases(text):
        import re
        block, = [s for s in re.findall(r"(?ms)^```[^\n]*\n(.*?)^```", text)
                  if "--sections" in s and "--rewrite-list" in s]
        return re.split(r"(?m)^\s*python tools/audit_pipeline\.py --sections\b", block)

    def test_queues_bracket_materials(self):
        before, after = self.phases(self.AUTO)
        for phase in (before, after):
            for command in self.QUEUES:
                with self.subTest(command=command):
                    self.assertEqual(sum(line.strip().split("#")[0].strip() == "python tools/" + command
                                         for line in phase.splitlines()), 1)
        self.assertRegex(before, r"(?:逐个|逐条|全部).*?/job-apply\s+<")
        self.assertRegex(before, r"--rewrite-list[^。]*(?:不截断|全量|完整)")
        self.assertNotRegex(before, r"(?:只取|仅跑|只处理)前?\s*\d+\s*(?:条|个)")

    def test_each_nonempty_queue_has_its_own_remedy(self):
        from tests._batch_rules import queue_note, reread_stamp
        _, closing = self.phases(self.AUTO)
        for cmd in self.QUEUES:
            with self.subTest(command=cmd):
                note = queue_note(closing, cmd)
                self.assertRegex(note, r"不是\s*0|非零|非空|未清空|仍有|还有|有剩余|未出队|未完成|剩余|>\s*0")
                if cmd.endswith("--rewrite-list"):
                    self.assertRegex(note, r"(?:跑完|处理|完成).{0,12}(?:剩|余下|其余|遗漏)")
                    self.assertRegex(note, r"(?:报|列|说明).{0,15}(?:剩|未完成|余下)")
                    self.assertNotIn("重跑日期", note)
                else:
                    reread_stamp(note)
                    self.assertIn("--no-browser", note)

    def test_backlog_reporting_is_limited_to_closing(self):
        rule, = [line for line in self.AUTO.splitlines()
                 if "--rewrite-list" in line and "stale_materials.py" in line]
        self.assertRegex(rule, r"收尾[^。]*(?:不改|只报|仅报|不补)")
        self.assertRegex(rule, r"(?:自动|照常|仍需)[^。]*stale_materials")
        self.assertRegex(rule, r"已投.*不投.*下线.*不重写")


if __name__ == "__main__":
    unittest.main()
