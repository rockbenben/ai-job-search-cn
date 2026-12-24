# -*- coding: utf-8 -*-
"""「投前必问」里有 74 条写着「无」，而它们各自占满了所在岗位的整节。

那一档的定义就是「先问清楚关键信息再决定投不投」（`04-job-evaluation.md`）。
面板上 170 个岗的「下一步」写着「这一档要先问清楚再决定投不投」——
展开之后，其中一批看到的是一条写着**「无」**的待问事项。

实测活动用户 2026-08-24：

    「投前必问」条目总数            363
    其中字面是「无」的              **74**（20%）
    整节只有占位、等于什么也没说的岗  **74 / 176**（42%）
    └ 其中判词是「可以考虑」的        **39**

## 写「无」比空着更糟

空着这一节整个不渲染，用户知道没有；写「无」在界面上长得和一条真问题
一模一样，他得读完才发现什么也没说。

## 两头都要修

    导出层   `parse_ask_before` 把「无 / 暂无 / 不适用 / N/A」这类占位滤掉
    审计层   「有标题、写着一条『无』」和「没有这一节」算同一件事

审计那边**不另定「什么算空」** —— 借导出那一侧的正本，否则两份迟早分叉。

## 顺带撞出一个早就存在的矛盾

审计那条把缺失率从 61/130 推到 **100/130（77%）**，当场从「留意」升成「要修」
（它带着一条 ≥50% 的升级）。而同一份文件里
`check_greeting_keeps_the_five_rules` 的「为什么判留意而不是要修」
**逐字点了这条的名**：

> 本仓库的「要修」都配一个机械修法……同族的
> `check_company_claims_have_a_source`、`check_maybe_tier_has_questions`
> 也都是这一级。

两处一直对立，只是 46% 卡在门槛下面没人撞见。这条检查**依然没有 `--apply`**
（改法是重写那份评估），所以解的是矛盾，不是把数字调回门槛以下 ——
判据是 `test_the_backlog_does_not_hide_the_trend` 写下的那句
「一个永远红的审计会被当噪音略过。报出来让人看见，不劫持构建。」
"""
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
from _live import user_or_skip  # noqa: E402
import audit_pipeline as ap  # noqa: E402
import export_web_data as ex  # noqa: E402

from tempfile import TemporaryDirectory
from unittest.mock import patch


SEC = "## 投前必问\n"


class ThePlaceholderNeverReachesThePanel(unittest.TestCase):
    def test_a_bare_none_is_dropped(self):
        self.assertEqual(ex.parse_ask_before(SEC + "- 无\n"), [])

    def test_its_common_variants_too(self):
        for w in ("无。", "没有", "暂无", "不适用", "待定", "N/A", "n/a", "—", "-"):
            with self.subTest(w=w):
                self.assertEqual(ex.parse_ask_before(SEC + f"- {w}\n"), [],
                                 f"「{w}」没被当成占位")

    def test_a_real_question_survives(self):
        got = ex.parse_ask_before(SEC + "- 这个岗现在还在招吗？\n")
        self.assertEqual(got, ["这个岗现在还在招吗？"])

    def test_a_question_without_a_mark_survives(self):
        """「研发节奏是怎样的，有没有大小周」是问题，只是没写问号。"""
        got = ex.parse_ask_before(SEC + "- 研发节奏是怎样的，有没有大小周\n")
        self.assertEqual(len(got), 1)

    def test_a_word_starting_with_none_is_not_a_placeholder(self):
        """**判据钉整条，不是「以无开头」。** 「无编制的岗要问清转编通道」
        是一条真问题，滤掉它就把这条检查变成了新的缺陷。"""
        got = ex.parse_ask_before(SEC + "- 无编制的岗要问清有没有转编通道\n")
        self.assertEqual(len(got), 1, f"把一条真问题当占位滤掉了：{got}")

    def test_the_mixed_case_keeps_the_real_ones(self):
        got = ex.parse_ask_before(SEC + "- 无\n- 薪资几薪？\n- 暂无\n")
        self.assertEqual(got, ["薪资几薪？"])


class TheAuditSeesThroughIt(unittest.TestCase):
    def test_verdict_and_content_jointly_determine_missing_questions(self):
        for verdict in ap._cli.VERDICTS:
            for body, missing in (("", True), (SEC, True), (SEC + "- 无", True),
                                  (SEC + "- 暂无", True), (SEC + "- 无\n- 何时入职？", False)):
                with self.subTest(verdict=verdict, body=body):
                    text = "## 结论：" + verdict + "\n" + body
                    self.assertIs(ap.ask_before_missing(text), missing if verdict == "可以考虑" else None)

    def test_audit_uses_the_panel_parser_once(self):
        text = "## 结论：可以考虑\n" + SEC + "- 无"
        for questions in ([], ["需核实"]):
            with patch.object(ex, "parse_ask_before", return_value=questions) as parser:
                self.assertEqual(ap.ask_before_missing(text), not questions)
                parser.assert_called_once_with(text)
        self.assertFalse(hasattr(ap, "_ASK_EMPTY"))

    def test_missing_rate_never_promotes_manual_review_to_error(self):
        with TemporaryDirectory() as tmp, patch.object(ap, "ROOT", pathlib.Path(tmp)), \
                patch.object(ap._cli, "pick_user", return_value="u"), \
                patch.object(ap, "dir_urls", return_value={}), \
                patch.object(ap._cli, "live_tail", return_value=([], "")):
            apps = pathlib.Path(tmp) / "users/u/documents/applications"
            for missing in (0, 1, 5, 6, 10):
                with self.subTest(missing=missing):
                    for i in range(11):
                        file = apps / str(i) / "evaluation.md"
                        file.parent.mkdir(parents=True, exist_ok=True)
                        verdict = "可以考虑" if i < 10 else "值得投"
                        body = "无" if i < missing or i == 10 else "何时入职？"
                        file.write_text(f"## 结论：{verdict}\n{SEC}- {body}", encoding="utf-8")
                    report = ap.check_maybe_tier_has_questions({}, {})
                    if missing:
                        (level, title, msg), = report
                        self.assertEqual(level, "warn")
                        self.assertIn("可以考虑", title + msg)
                        self.assertIn(f"{missing}/10", msg)
                        self.assertIn(f"{missing / 10:.0%}", msg)
                    else:
                        self.assertEqual(report, [])

    def test_the_audit_has_no_errors(self):
        """现算：整套审计仍然零 error（那是 `test_pipeline_audit_stays_clean`
        钉的，这里只是确认这一轮没把它推红）。"""
        import _cli
        seen, details = ap.load(user_or_skip())
        bad = [(t, m[:60]) for fn in [f for _n, f in ap.CHECKS]
               for lvl, t, m in fn(seen, details) if lvl == "error"]
        self.assertEqual(bad, [], f"有 error：{bad}")


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：那批「无」真的在库里，而且真的集中在这一档。"""

    def _evals(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        apps = (ROOT / "users" / p.read_text(encoding="utf-8").strip()
                / "documents" / "applications")
        if not apps.is_dir():
            self.skipTest("还没有深评")
        out = [f.read_text(encoding="utf-8", errors="replace")
               for f in apps.glob("*/evaluation.md")]
        if len(out) < 50:
            self.skipTest("深评太少")
        return out

    def test_the_raw_files_really_carry_the_placeholder(self):
        """**修好之后这条会 skip。** 那时把这一节的实测数更新掉，别删了它。"""
        n = sum(1 for t in self._evals()
                if re.search(r"^\s*[-*]\s*无\s*[。．.]?\s*$", t, re.M))
        if not n:
            self.skipTest("已经没有写「无」的了 —— 好事")
        self.assertGreater(n, 0)

    def test_the_panel_no_longer_shows_any(self):
        """导出那一层滤掉了 —— 盘上那份快照里一条都不该有。"""
        p = ROOT / "web" / "public" / "data.json"
        if not p.is_file():
            self.skipTest("还没导出过面板数据")
        d = json.loads(p.read_text(encoding="utf-8"))
        bad = [q for j in d["jobs"] for q in (j.get("askBefore") or [])
               if q.strip() in ("无", "无。", "暂无", "没有", "不适用")]
        self.assertEqual(bad, [], f"面板上还有 {len(bad)} 条占位")

    def test_dropping_them_really_moved_the_number(self):
        """这一滤是**真的滤掉了东西**，不是「本来就没有」。

        ## 原来钉的是一个冻在活数据上的字面数

        原文：`assertLess(n, 176)` —— 176 是写这条那天**过滤前**的实测值
        （「从 176 掉到 102，那 74 个此前是假的『有』」）。
        它把一个当天的快照当成了永久上限，而库天天在长。

        实测代价（2026-09-02 发布前）：库里现在 **221** 个岗带这一节，
        判据当场变红，印的却是「还是 221 个 —— **占位没被滤掉？**」。
        过滤器好好的，红的是那个数。**一个数冻在活数据上，冻的那一刻就开始过期。**

        ## 改成两边现算

        原始评估里还有多少条写着「无」（有 → 过滤器有活干），
        面板上还剩多少条（必须是 0）。两个数都现取，库长多大都成立。
        上下两条各自只看一边，这一条看的是**它们的差**——那才是「真的滤掉了」。
        """
        raw = sum(1 for t in self._evals()
                  if re.search(r"^\s*[-*]\s*无\s*[。．.]?\s*$", t, re.M))
        if not raw:
            self.skipTest("原始评估里已经没有写「无」的了 —— 没什么可滤的")
        p = ROOT / "web" / "public" / "data.json"
        if not p.is_file():
            self.skipTest("还没导出过面板数据")
        d = json.loads(p.read_text(encoding="utf-8"))
        left = sum(1 for j in d["jobs"] for q in (j.get("askBefore") or [])
                   if q.strip() in ("无", "无。", "暂无", "没有", "不适用"))
        self.assertEqual(
            left, 0,
            f"原始评估里有 {raw} 条占位，面板上还剩 {left} 条 —— 这一滤没生效")


if __name__ == "__main__":
    unittest.main()
