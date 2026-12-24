# -*- coding: utf-8 -*-
"""13 个岗死在一条资料里没有的规则上，而那条规则是执行者自己写的。

依据逐字写着：

    「你的资料写明**外企一律排除**」
    「你的资料写明「**外企、海外团队、全球化协作岗一律排除**」」

而 `candidate.md` 全文搜（实测活动用户 2026-08-24）：

    外企        0 次
    外资        0 次
    跨国        0 次
    海外团队    0 次
    全球化协作  0 次

资料里真正写的是**相反的一半**：

    **排除**：要求英语面试、英语口语沟通、日常英文会议、或明确写
             「流利商务英文 / 纯英文办公」的岗位——按硬门处理。
    **不排除**：JD 用英文写、要读英文资料、要写英文文档或邮件、
               与海外同事**书面**协作。

## 这已经是第二次

那一节旁边就记着上一次：「这条原来只写『无法口语沟通』，执行时却被当成
『凡沾英语一律排除』——**边界写清楚才拦得住误杀**。」

边界写清楚了，还是又犯了一次。**所以这次把它升成一条明写的禁令**，
而不是又一句告诫。

## 代价不是「少几个岗」

硬门 FAIL 是**永久出局**，不是分数低。那 13 个里最刺眼的两个，依据自己都写了
「可惜」：一个 IT 副总监岗，JD 特意说明「该职位并非深度技术工程岗位，而是聚焦于
AI 产品负责人职责」；一个 AI Manager 岗，内容是「智能体搭建 + AI 营销方案设计」。
**执行者看出了它对口，然后用一条不存在的规则把它关掉了。**

## 为什么这一轮没有配一个自动检查

试过四版检测器（二字片段对锚点、豁免子句、只取「## 明确排除」那一节、
字面主语比对），**每一版的控制组都是 0** —— 也就是说没有一版能证明它不误报。
按这个仓库自己的规矩（审计那条「它会一直喊狼来了，然后被人整条关掉」），
零误报证不出来的检查不该上。所以这一轮只落规则与实测，检测器等更硬的判据。
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
EVAL = (ROOT / "workflows" / "reference"
        / "04-job-evaluation.md").read_text(encoding="utf-8")
RANK = (ROOT / "workflows" / "job-rank.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*(?:>|#:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


from tests._rule_sections import batch_prompt, section


class ExclusionPolicy(unittest.TestCase):
    def test_unsupported_exclusions_cannot_eliminate_jobs(self):
        guide = section(EVAL, "candidate.md", "FLAG", "FAIL", "转述")
        self.assertRegex(guide, r"(?:必须|只能).{0,20}candidate.md.{0,10}(?:找到|找得到|核实)")
        self.assertRegex(guide, r"出局|淘汰|移出|不再出现")
        self.assertRegex(guide, r"(?:拿不准|不确定|无把握).{0,10}不.{0,5}FAIL")
        self.assertRegex(guide, r"打分.{0,6}FLAG|FLAG.{0,6}评分")
        self.assertRegex(guide, r"原(?:话|文).{0,10}不.{0,8}转述")
        prompt = batch_prompt(RANK)
        self.assertRegex(prompt, r"明确排除.{0,28}原(?:样|文|话).{0,12}(?:别|不可|禁止|不得|不)转述")
        self.assertRegex(prompt, r"(?:不要|不得|禁止|不让).{0,12}代理.{0,12}读.{0,8}资料")


class ExclusionEvidence(unittest.TestCase):
    def test_only_quoted_personal_rule_and_job_text_are_accepted(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import validate_evaluations as ve
        rule = "不接受全英文口语沟通"
        jd = "须全英文口语沟通"
        for condition, quote, valid in [(rule, jd, True), (rule, "用英文写", False),
                                         ("外企", jd, False), ("外资", jd, False),
                                         ("跨国", jd, False), ("", jd, False)]:
            with self.subTest(condition=condition, quote=quote):
                row = {"rank_breakdown": {"硬性条件": {"候选人明确排除": "FAIL"},
                       "排除依据": {"个人条件": condition, "职位原文": quote}}}
                problems = ve.exclusion_errors(row, rule, {"description": jd})
                self.assertEqual(not problems, valid)


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：那几个词在他资料里真的一次都没出现。"""

    def _profile(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        f = (ROOT / "users" / p.read_text(encoding="utf-8").strip()
             / "profile" / "candidate.md")
        if not f.is_file():
            self.skipTest("这位用户还没有资料")
        return f.read_text(encoding="utf-8")

    def test_the_invented_terms_are_absent(self):
        t = self._profile()
        for w in ("外企", "外资", "跨国"):
            with self.subTest(w=w):
                self.assertNotIn(w, t, f"资料里现在有「{w}」了 —— "
                                       f"那这一节引的实测数就过时了，去更新")

    def test_the_real_rule_is_present(self):
        """真规则要在 —— 它不在的话，这一节对比的另一半就没了。"""
        t = self._profile()
        self.assertIn("口语", t)
        self.assertRegex(t, r"不排除\*\*：JD 用英文写|只要求读写的\*\*不排除")

    def test_the_library_still_carries_the_mis_kills(self):
        """名单还在库里就该看得见 —— 修掉之后这条会 skip，那时才算清了。"""
        import json
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        f = (ROOT / "users" / p.read_text(encoding="utf-8").strip()
             / "job_scraper" / "seen_jobs.json")
        if not f.is_file():
            self.skipTest("还没有职位库")
        seen = json.loads(f.read_text(encoding="utf-8"))["seen"]
        bad = [e for e in seen.values()
               if isinstance(e, dict) and "FAIL" in str(e.get("rank_verdict") or "")
               and re.search(r"资料写明.{0,12}外企|外企.{0,8}一律排除",
                             str((e.get("rank_breakdown") or {}).get("依据") or ""))]
        if not bad:
            self.skipTest("那批已经清掉了 —— 好事；这一节的实测数该跟着更新")
        self.assertGreater(len(bad), 0)


if __name__ == "__main__":
    unittest.main()
