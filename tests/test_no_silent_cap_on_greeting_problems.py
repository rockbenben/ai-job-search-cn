# -*- coding: utf-8 -*-
"""开场白的问题列表截到 3 条就收尾，不说还有没有。

面板在「复制开场白」旁边印 `greeting_problems` 的结果：

    发之前删掉：「是几薪」是先谈钱；「随时到岗」是抢答到岗时间；「目前离职」是抢答到岗时间。

用户把列出来的三条删完，以为这段干净了 —— **而第四条还在里面**。
实测活动用户 2026-08-23，37 份踩线的开场白里有 1 份命中 4 条：

    是几薪 / 随时到岗 / 目前离职 / 期望 45-60k     ← 五类里踩了四类

一份只有 1-2 条是常态（37 份里 35 份），所以上限本身留着。要修的是**沉默**：
这个仓库对截断有成文的做法 —— 审计每条都写「另有 N 份硬门 FAIL 的没算」，
`query_yield` 的停用清单只印前 10 个但先报总数。只有这里例外。

## 为什么这条值得单独有守卫

它**不会红**：删掉那句提示，测试全绿、面板照常显示三条、审计的总数
（按文件数）也一点不变 —— 只有第四条问题悄悄不见了。
同族的还有 `test_test_anchors_are_unambiguous`、`code_of` 那个空串坑。
"""
import sys
import unittest
from pathlib import Path

NL = chr(10)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import _cli  # noqa: E402
from _srcscan import strip_comments  # noqa: E402


def _greeting(*words):
    """拼一段必然命中给定禁语的开场白。"""
    return "您好，" + "。".join(words) + "。我做过多智能体的数据管线。"


def _all_bans():
    """**跳过「开场铺垫」。** 这份夹具靠「一个短语 = 一处命中」凑条数，
    而那一类 2026-08-24 起按**开头**判（`_cli.opening_padding`）：
    拼进句子中段的那几个不再各算一处，凑不够 `GREETING_SHOW + 2`，
    整组截断测试就失去了它要测的前提。其余四类仍然是全文短语匹配，用它们。"""
    return [(cat, w) for cat, ws in _cli.GREETING_BANS.items()
            if cat != "开场铺垫" for w in ws]


class TheCapAnnouncesItself(unittest.TestCase):
    def test_more_than_the_cap_says_how_many_more(self):
        words = [w for _c, w in _all_bans()[:_cli.GREETING_SHOW + 2]]
        got = _cli.greeting_problems(_greeting(*words))
        self.assertTrue(any("还有" in x for x in got),
                        f"截断了却没说还有几条：{got}")
        self.assertIn(f"还有 2 条", " ".join(got))

    def test_exactly_the_cap_says_nothing_extra(self):
        """不多不少时不该吊一句「还有 0 条」。"""
        words = [w for _c, w in _all_bans()[:_cli.GREETING_SHOW]]
        got = _cli.greeting_problems(_greeting(*words))
        self.assertEqual(len(got), _cli.GREETING_SHOW)
        self.assertFalse(any("还有" in x for x in got), got)

    def test_under_the_cap_says_nothing_extra(self):
        got = _cli.greeting_problems(_greeting(_all_bans()[0][1]))
        self.assertEqual(len(got), 1)
        self.assertNotIn("还有", got[0])

    def test_the_listed_ones_come_first(self):
        """那句话是补充说明，不能挤掉一条真问题。"""
        words = [w for _c, w in _all_bans()[:_cli.GREETING_SHOW + 1]]
        got = _cli.greeting_problems(_greeting(*words))
        named = [x for x in got if x.startswith("「")]
        self.assertEqual(len(named), _cli.GREETING_SHOW,
                         "「还有 N 条」占掉了一条本该列出来的")

    def test_a_clean_greeting_stays_empty(self):
        clean = "您好，多智能体的数据管线和多轮自检我自己搭过，产品也从 0 跑到有人用。"
        self.assertEqual(_cli.greeting_problems(clean), [])

    def test_the_length_check_still_runs_past_the_cap(self):
        """字数是另一类问题，不受这个上限管 —— 原有行为，别一起改掉。"""
        words = [w for _c, w in _all_bans()[:_cli.GREETING_SHOW + 1]]
        long = _greeting(*words) + "啊" * _cli.GREETING_MAX
        got = _cli.greeting_problems(long)
        self.assertTrue(any("超了" in x for x in got), got)
        self.assertTrue(any("还有" in x for x in got), got)


class TheCapItselfIsNamedAndReasoned(unittest.TestCase):
    def test_it_is_a_constant_not_a_literal(self):
        """`[:3]` 写死在函数里时，改它要动代码、也没人说得清 3 是怎么来的。

        **钉的是性质，不是位置。** 这条原来把窗口切在 `greeting_problems`
        的函数体上，而 2026-08-31 截断那几行被抽进了 `_as_problems`
        （第二个消费方 `style_problems` 来了，措辞与截断不能有两份）——
        用意一个字没变，守卫却当场红。同一课这一轮撞过好几次：
        判据钉实现位置，收重复时它会把收拢本身判成违规。
        """
        self.assertIsInstance(_cli.GREETING_SHOW, int)
        code = strip_comments((ROOT / "tools" / "_cli.py").read_text(encoding="utf-8"))
        # 截断用的是具名常量，而且只有一处在做这件事。
        self.assertEqual(code.count("[:GREETING_SHOW]"), 1,
                         "截断不止一处，或者没用那个常量")
        self.assertNotIn("hits[:3]", code, "上限又写死回字面量了")
        # 开场白那条仍然经过它 —— 抽走之后总得还连着。
        i = code.index("def greeting_problems(")
        seg = code[i:code.index("\ndef ", i + 10)]
        self.assertIn("_as_problems(", seg,
                      "开场白不再走那个共用的截断了")

    def test_limit_changes_display_but_never_changes_detection(self):
        from unittest.mock import patch
        text = _greeting("赋能", "抓手", "闭环", "颗粒度", "薪资期望", "期望 45-60k")
        for detect, display in ((_cli.greeting_hits, _cli.greeting_problems),
                                (_cli.style_hits, _cli.style_problems)):
            hits = detect(text)
            self.assertGreaterEqual(len(hits), 3)
            for limit in (1, 2, len(hits), len(hits) + 1):
                with self.subTest(display=display.__name__, limit=limit), \
                        patch.object(_cli, "GREETING_SHOW", limit):
                    rows = display(text)
                    self.assertEqual(detect(text), hits)
                    self.assertEqual(len(rows), min(limit, len(hits)) + int(len(hits) > limit))
                    for row, (category, word) in zip(rows[:limit], hits):
                        self.assertIn(category, row)
                        self.assertIn(word, row)
                    if len(hits) > limit:
                        self.assertIn(f"{len(hits) - limit} 条", rows[-1])


class TheJudgeItselfIsUnchanged(unittest.TestCase):
    """这次只动「怎么报」，不动「判什么」—— 判据两处共用，动它会连累审计。"""

    def test_the_word_list_is_still_the_single_source(self):
        import export_web_data as E
        self.assertIs(E.GREETING_BANS, _cli.GREETING_BANS)
        self.assertIs(E.greeting_problems, _cli.greeting_problems)

    def test_hits_are_not_truncated(self):
        """上限只管**显示**。审计按 `greeting_hits` 分档统计，
        它要是也被截，全库那份报告就会少算。"""
        words = [w for _c, w in _all_bans()[:_cli.GREETING_SHOW + 2]]
        self.assertGreater(len(_cli.greeting_hits(_greeting(*words))),
                           _cli.GREETING_SHOW)

    def test_the_audit_counts_files_not_listed_items(self):
        import audit_pipeline as ap
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        with TemporaryDirectory() as tmp, patch.object(ap, "ROOT", Path(tmp)), \
                patch.object(_cli, "pick_user", return_value="u"), patch.object(ap, "dir_urls", return_value={}), \
                patch.object(ap, "sendable_state", return_value=lambda url: "已经投出去了"), \
                patch.object(_cli, "GREETING_SHOW", 1), patch.object(_cli, "greeting_hits", wraps=_cli.greeting_hits) as hits:
            apps = Path(tmp) / "users/u/documents/applications"
            for i, body in enumerate(("薪资期望。随时到岗。", "随时到岗。", "我做过系统维护。")):
                path = apps / str(i) / "outreach.md"
                path.parent.mkdir(parents=True)
                path.write_text("## 打招呼开场白\n" + body, encoding="utf8")
            (_, _, report), = ap.check_greeting_keeps_the_five_rules({}, {})
            self.assertEqual(hits.call_count, 3)
            self.assertRegex(report, r"2\s*份开场白")
            self.assertRegex(report, r"抢答到岗时间\s*2")
            self.assertRegex(report, r"先谈钱\s*1")


if __name__ == "__main__":
    unittest.main()
