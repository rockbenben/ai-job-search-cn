# -*- coding: utf-8 -*-
"""「开场铺垫」按整串匹配，而真实写法把岗位名插在中间 —— 漏掉 36 处。

`06-outreach-templates.md` 渠道 1 那张表规定得很死：

> | 1 | **「您好，」+ 最硬的匹配点** | 保留简短的求职意向 |

并且专门量过代价：铺垫「一句平均吃掉 15 字，信息量为零」，而上限是 200 字 ——
**它占的正是会话列表里唯一看得见的那一行**。

检查器有，词表是整串：`看到这个`、`看到贵司`、`我想应聘`……
而执行者真写出来的是：

    您好，看到 AI 产品专家这个岗。给 AI 能力定路线图……
    你好，看到某某 Agent 方向的产品岗。JD 里……
    您好，这个岗方向上很对：营销这条链路我做了十年……

**岗位名一插进「看到」和「这个岗」中间，整串就永远对不上。**
实测活动用户 2026-08-24：236 份开场白里 69 份开头是铺垫，整串只认出 33 处。

这是本仓库反复栽的同一课 —— `fetch_details.needs_recheck` 那条注释的原话是
「按语义片段判，不能按整串」；判词天花板那次是「读过」vs「读了」一字之差漏 613 条。

## 反过来还修了一处误报

整串是**全文搜**的，而这一类的定义是「开头那句」。实测 3 份被误判 ——
它们开头讲的是候选人的本事，「想聊一下」出现在正文靠后的位置，那儿是正常的
收尾邀约，不是铺垫。

## 判据

问候之后的第一小句在说什么：说**看到了这个岗 / 想投这个岗**，那是对方已经
知道的事（他写的 JD、你在给他发消息）；说**候选人干过什么**，那才是这
200 字该用的地方。
"""
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import _cli  # noqa: E402

TPL = (ROOT / "workflows" / "reference"
       / "06-outreach-templates.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*>\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


class AJobTitleInTheMiddleDoesNotHideIt(unittest.TestCase):
    PADDED = (
        "您好，看到 AI 产品专家这个岗。给 AI 能力定路线图。",
        "你好，看到某某 Agent 方向的产品岗。JD 里写着……",
        "您好，看到这个岗。我做过多智能体数据管线。",
        "您好，注意到贵司在招 AI 产品经理这个职位。我做过……",
        "您好，这个岗方向上很对：营销这条链路我做了十年。",
        "您好，看到智能体平台资深产品经理这个岗位。",
        "您好，想聊一下这个机会。",
    )

    def test_each_one_is_caught(self):
        for t in self.PADDED:
            with self.subTest(t=t[:20]):
                self.assertTrue(_cli.opening_padding(t), f"漏了：{t[:24]}")

    def test_it_reports_the_actual_wording(self):
        """面板要把它引出来给用户看 —— 返回类别不够，得返回那句话。"""
        got = _cli.opening_padding("您好，看到 AI 产品专家这个岗。给 AI 定路线。")
        self.assertTrue(got.startswith("看到"))
        self.assertIn("这个岗", got)

    def test_it_goes_through_the_shared_judge(self):
        hits = _cli.greeting_hits("您好，看到 AI 产品专家这个岗。我做过 X。")
        self.assertIn("开场铺垫", [c for c, _ in hits])

    def test_both_salutations_are_stripped_first(self):
        """规则写的是「您好，」，而实测 24 份写成「你好，」—— 两种都要能剥掉，
        否则用了另一种的那批连检查都进不去。"""
        for head in ("您好，", "你好，", "您好, "):
            with self.subTest(head=head):
                self.assertTrue(_cli.opening_padding(head + "看到这个岗。"))


class TheOpeningIsWhereItCounts(unittest.TestCase):
    """整串是全文搜的，而这一类按定义只发生在开头。"""

    CLEAN = (
        "您好，Agent 架构、任务规划、工具调用是我天天在做的：……"
        "有合适的机会想聊一下。",
        "您好，RAG、Agent、工具调用这几块我是自己搭过来的。",
        "您好，我做的是把大模型能力变成能交付出去的东西。",
    )

    def test_a_late_invitation_is_not_padding(self):
        for t in self.CLEAN:
            with self.subTest(t=t[:20]):
                self.assertFalse(_cli.opening_padding(t), f"误报：{t[:24]}")

    def test_the_shared_judge_does_not_flag_them_either(self):
        for t in self.CLEAN:
            with self.subTest(t=t[:20]):
                self.assertNotIn("开场铺垫",
                                 [c for c, _ in _cli.greeting_hits(t)])

    def test_the_whole_text_path_skips_this_category(self):
        for phrase in _cli.GREETING_BANS["开场铺垫"]:
            text = "您好，我过去负责商品管理。" + phrase
            self.assertNotIn("开场铺垫", dict(_cli.greeting_hits(text)))


class TheOtherCategoriesAreUntouched(unittest.TestCase):
    """只改了一类，另外四类仍然是全文短语匹配。"""

    def test_they_still_fire_anywhere_in_the_text(self):
        for cat, phrase in (("先谈钱", "薪资期望"),
                            ("抢答到岗时间", "随时到岗"),
                            ("给短处加引子", "坦白说"),
                            ("套话开头", "久仰")):
            with self.subTest(cat=cat):
                t = f"您好，我做过多智能体的数据管线。{phrase}这件事……"
                self.assertIn(cat, [c for c, _ in _cli.greeting_hits(t)])

    def test_the_ban_table_still_has_all_five(self):
        """字典形状不许动 —— `export_web_data` 再导出它，另一条测试按它展开。"""
        self.assertEqual(len(_cli.GREETING_BANS), 5)
        self.assertIn("开场铺垫", _cli.GREETING_BANS)

    def test_the_style_bans_still_come_through(self):
        self.assertTrue(_cli.greeting_hits("您好，我做过赋能抓手对齐颗粒度。"))

    def test_the_pay_number_check_survives(self):
        hits = _cli.greeting_hits("您好，我做过 X。期望 40k 左右。")
        self.assertIn("先谈钱", [c for c, _ in hits])


class TheRuleItEnforcesIsStillWritten(unittest.TestCase):
    def test_only_redundant_openings_are_trimmed(self):
        from trim_opening import trim
        for role in ("产品经理", "设备维修", "课程设计师"):
            with self.subTest(role=role):
                body = "我负责过两次门店系统上线，给店长培训过库存管理。方便交流吗？"
                text = f"您好，看到{role}这个岗位。" + body
                self.assertTrue(_cli.greeting_problems(text))
                trimmed, _ = trim(text)
                self.assertEqual(trimmed, "您好，" + body)
                self.assertEqual(_cli.greeting_problems(trimmed), [])
                self.assertEqual(trim(trimmed)[0], "")
                intent = f"您好，我想应聘{role}。" + body
                self.assertFalse(_cli.opening_padding(intent))

    def test_template_keeps_salutation_intent_and_substance(self):
        self.assertIn("打招呼开场白", TPL)
        row, = [r for r in TPL.splitlines() if r.startswith("|") and "开场铺垫" in r]
        self.assertRegex(row, r"(?:删|去掉)[^。]*铺垫[^。]*(?:保留|留下)[^。]*求职意向")
        self.assertRegex(flat(TPL), r"您好，[^。]*(?:要留|保留)")


if __name__ == "__main__":
    unittest.main()
