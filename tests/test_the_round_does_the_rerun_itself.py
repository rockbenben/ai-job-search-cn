# -*- coding: utf-8 -*-
"""一轮 auto 跑完，不许再交给用户一条它自己就能跑的命令。

## 这一条守的是什么

`/job-auto` 的卖点是「中途不用你盯着」。收尾里 `stale_materials.py` 报的那批
（材料翻了档、或当时就没读全职位描述）是**手上有活没做完** —— 和「可投但还没
出材料」是同一件事的两半。而 2026-08-30 之前，收尾在末尾印一句
「要重跑就跑 `/job-apply --stale`」。

那句话本身合规（`AGENTS.md`「每一处引导都要写出该敲的命令」）。
错的是**位置**：一轮跑完之后交给用户的，是**又一条要敲的命令**，
内容还是这一轮本来就有能力做完的事。

判据是 2026-08-12 撤掉「挑哪几个」那道点头闸门时给的理由，
在这里一字不改地成立：**出材料花的是 AI 的工时，不是他的。**

## 它不管什么

真正归人的三件事照旧（`job-auto.md`「什么归机器，什么永远归人」）：
投出去那一下、验证码、资料里没有的事实。这条守卫只盯**机器能做完却推给人**
的那一类。
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
AUTO = (ROOT / "workflows" / "job-auto.md").read_text(encoding="utf-8")


def _loop_block():
    block, = [s for s in re.findall(r"(?ms)^```[^\n]*\n(.*?)^```", AUTO)
              if "--sections" in s and "--rewrite-list" in s]
    return block


def _closing_block():
    _, closing = re.split(r"(?m)^\s*python tools/audit_pipeline\.py --actionable\b", _loop_block())
    return closing


def _preparation():
    before, _ = re.split(r"(?m)^\s*python tools/audit_pipeline\.py --sections\b", _loop_block())
    return before


class TheRerunHappensInTheRound(unittest.TestCase):

    def test_the_queue_is_taken_before_making_materials(self):
        """出材料那一步自己先拿名单 —— 不是等收尾才报。"""
        make = _preparation()
        self.assertIn("stale_materials.py", make,
                      "出材料那一步没去拿「该重跑」的名单")
        self.assertIn("/job-apply --stale", make,
                      "拿了名单却没说拿它干什么")

    def test_the_closing_run_is_a_check_not_a_todo(self):
        """收尾那次的定位要写清是复查 —— 否则读的人会以为还有活没干。"""
        from tests._batch_rules import queue_note
        closing = _closing_block()
        before, _ = closing.split("stale_materials.py", 1)
        self.assertRegex(before + queue_note(closing, "stale_materials.py"),
                         r"复查|验收|复核|核对|再次检查")

    def test_it_does_not_hand_the_command_back_to_the_user(self):
        """全文不许再出现「要重跑，跑 /job-apply --stale」这类交回去的说法。

        判据看的是**祈使**：把命令连着「要…就…」写给用户。
        文档里解释这条命令做什么、或者说「单独看一个仍然可以」，都不算。

        ⚠️ **引用块（`>` 开头）不算。** 这个仓库记规则的办法就是把旧写法原样
        引出来再说它错在哪 —— 第一版这条守卫当场把我自己那句
        「原来这条只在收尾里报，末尾印一句『要重跑就跑 …』」报成了违规。
        同一条豁免在 `test_docs_accuracy` 里已经有：
        「散文里提、引号里引不算，讲规则总得能引用它」。
        """
        bad = [ln.strip() for ln in AUTO.splitlines()
               if "--stale" in ln and not ln.lstrip().startswith(">")
               and re.search(r"要重跑|你自己再跑|请跑", ln)]
        self.assertEqual(bad, [], "又把它交回给用户了：\n  " + "\n  ".join(bad))

    def test_no_browser_still_does_what_it_can(self):
        """`--no-browser` 不该让整批停摆 —— JD 已入库的那几个照样重判。

        `stale_materials.py` 每行都带 `jdReady`，split 是现成的
        （它自己印的那句「N 个 JD 已入库、直接重判，M 个要先抓」）。
        一面旗子挡住的是「要先抓」的那几个，不是整条队列。
        """
        make = _preparation()
        self.assertIn("--no-browser", make, "没说这面旗子在这一步怎么算")
        self.assertTrue(re.search(r"已入库", make),
                        "没说清挡住的只是「要先抓」的那几个")


class TheQueueMustBeAbleToDrain(unittest.TestCase):
    def check_rerun(self, note):
        from tests._batch_rules import reread_stamp
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import stale_materials as sm
        self.assertRegex(note, r"--no-browser.{0,28}(?:未能|未抓|待抓|需抓|缺|无法|没跑)")
        self.assertRegex(note, r"--no-browser.{0,45}(?:下轮|下次|下一轮|后续|暂缓)")
        self.assertRegex(note, r"已重跑|已重评|跑过了|完成重跑|重跑后")
        self.assertRegex(note, r"(?:补|填|写|记).{0,30}(?:评估|evaluation\.md)|(?:评估|evaluation\.md).{0,18}(?:补|填|写|记)")
        self.assertRegex(note, r"重复|再跑|再次重跑|反复|重新入队|每一轮")
        self.assertNotRegex(note, r"(?:未重跑|未抓取|没跑).{0,5}(?:也|照样|直接)补")
        self.assertNotRegex(note, r"(?:不必|不需|不要|禁止).{0,8}(?:补|填|写|记)")
        self.assertTrue(sm._REREAD.search(reread_stamp(note)))

    def test_only_completed_reruns_get_a_parseable_stamp(self):
        from tests._batch_rules import queue_note
        self.check_rerun(queue_note(_closing_block(), "stale_materials.py"))

    def test_rewording_cannot_hide_a_missing_route_or_a_bad_stamp(self):
        note = ("--no-browser 未抓取的留到下轮。已重评的在 evaluation.md "
                "记录重跑日期: YYYY-MM-DD，防止重新入队。")
        self.check_rerun(note)
        for term in ("--no-browser", "下轮", "已重评", "evaluation.md", "YYYY-MM-DD", "重新入队"):
            with self.subTest(removed=term), self.assertRaises(AssertionError):
                self.check_rerun(note.replace(term, ""))


class TheToolStillOnlyReports(unittest.TestCase):
    """判据仍然只有一份：`stale_materials.py` 只报不改，做事的是 `/job-apply`。"""

    def test_the_tool_does_not_write_evaluations(self):
        src = (ROOT / "tools" / "stale_materials.py").read_text(encoding="utf-8")
        self.assertNotIn("write_text", src,
                         "它开始写盘了 —— 重判要读 JD 再判，那是命令的活")


if __name__ == "__main__":
    unittest.main()
