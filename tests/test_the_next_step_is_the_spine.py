# -*- coding: utf-8 -*-
"""零起点的「下一步」给的是脊梁那条命令，不是它的分解。

## 判据

`AGENTS.md`「一次跑到头：只有三条命令」：

    /job-setup → /job-auto →（你自己发）→ /job-outcome

检查流程图里的命令顺序，避免把已经自动执行的步骤重新列为手动操作。

而 2026-08-30 之前，自检与面板在「资料好了、一个岗都还没抓」时印的是
`/job-scrape`。它抓完确实会自动评分，但**不出材料** —— 敲完手上是一排
没材料的岗，还得再敲一条才走得到能发的那一步。

## 「补货」那条由用户裁定点名

2026-08-29（`AGENTS.md`「跟进归用户，工具不催」）：

> **终端与面板的「下一步」都不提投递与回音**，状态照常按流水线判：
> 有材料没发 → 先发；没有 → `/job-auto` 接着抓。

而那一支原来写的是「投出去了，在等回复。下一步：跑 `/job-scrape` 补充名单」
—— **前半句正是裁定不许提的，后半句给的命令也不是裁定点名的那条**。
同一个文件上面那支已经写对了（「名单见底了再去 `/job-auto` 补货」）：
两支相邻，答案不同。

## 部分态不在此列

「有岗没评」→ `/job-rank`、「评了没材料」→ `/job-apply` 照旧。
那是**恢复**，不是新用户的路 —— 脊梁管的是零起点那一步。
"""
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import build_dashboard as bd  # noqa: E402

AGENTS = (ROOT / "AGENTS.md").read_text(encoding="utf-8")

class TheDoctrineIsStillWrittenDown(unittest.TestCase):
    """判据没了，下面几条就只是三个人的口味之争。"""

    def test_the_spine_is_three_commands(self):
        from tests._workflow_rules import daily_diagram, manual_delivery
        diagram = daily_diagram(AGENTS)
        self.assertEqual(re.findall(r"/job-[a-z-]+", diagram),
                         ["/job-setup", "/job-auto", "/job-outcome"])
        self.assertTrue(manual_delivery(diagram))

    def test_the_restock_ruling_names_the_command(self):
        from tests._workflow_rules import rule
        guidance = rule(AGENTS, "routing")
        self.assertRegex(guidance, r"(?:没有|缺少|无材料)[^。\n]*/job-auto")
        self.assertEqual(TheRestockNudgeIsAlsoSpineDeep._restock()[1], "/job-auto")


class TheDocsSayTheSameThing(unittest.TestCase):
    """分轮入口要与工作流的前置条件一致，第二轮起使用自动流程。"""

    README = (ROOT / "README.md").read_text(encoding="utf-8")

    def _staged(self) -> str:
        quick = self.README.split("## 快速开始", 1)[1].split("\n## ", 1)[0]
        paragraphs = [p for p in quick.split("\n\n")
                      if "/job-setup" in p and "第一轮" in p and "第二轮" in p]
        self.assertEqual(len(paragraphs), 1, "快速开始应有一段分轮填写与执行说明")
        return paragraphs[0]

    def test_the_staged_sentence_names_the_spine(self):
        self.assertIn("/job-auto", self._staged(), "分档那句没提脊梁那条命令")

    def test_the_first_round_uses_scrape_without_ranking(self):
        seg = self._staged()
        first = seg.split("第一轮", 1)[1].split("第二轮", 1)[0]
        self.assertIn("/job-scrape --no-rank", first)
        self.assertNotIn("/job-auto", first)
        for stage in ("第二轮", "第三轮"):
            sentence = seg.split(stage, 1)[1].split("。", 1)[0]
            self.assertIn("/job-auto", sentence)
        for cmd in ("/job-rank", "/job-apply"):
            self.assertNotIn(cmd, seg, "评分与出材料已由自动流程衔接")

    def test_the_setup_closing_names_the_spine_too(self):
        text = (ROOT / "workflows" / "job-setup.md").read_text(encoding="utf-8")
        closing, = re.findall(r"(?ms)^## Step 4\b(.*?)(?=^## |\Z)", text)
        commands = re.findall(r"(?m)^>\s*(/job-[a-z-]+)\s*$", closing)
        self.assertEqual(commands, ["/job-auto"])

    def test_the_round_stops_are_left_alone(self):
        text = (ROOT / "workflows" / "job-setup.md").read_text(encoding="utf-8")
        rounds = re.split(r"(?m)^#### 第[一二三四]轮", text)[1:]
        self.assertEqual(len(rounds), 4)
        for body, cmd in zip(rounds, ("/job-scrape", "/job-rank", "/job-apply 全部")):
            self.assertRegex(body, r"(?m)^>[^。\n]*" + re.escape(cmd) + r"(?![-a-z])")

    def test_the_stages_are_still_there(self):
        """收窄不能把「分档填资料」这个真意思一起删掉。"""
        seg = self._staged()
        for w in ("搜岗", "排序打分", "出投递材料"):
            with self.subTest(w=w):
                self.assertIn(w, seg)


class ZeroStateGivesTheSpine(unittest.TestCase):

    @staticmethod
    def _counts(**kw):
        base = {"scraped": 0, "ranked": 0, "materials": 0, "applied": 0,
                "interviewing": 0}
        base.update(kw)
        return base

    def test_the_panel_says_job_auto(self):
        got = bd.next_step(self._counts(), True)
        self.assertEqual(got[1], "/job-auto",
                         f"零起点指的还是分解那条：{got}")

    def test_the_doctor_says_job_auto(self):
        import doctor
        for node in (True, False):
            for count, expected in ((0, "/job-auto"), (1, "/job-rank")):
                state = dict(in_repo=True, user="demo", **self._counts(scraped=count))
                output = "\n".join(doctor.next_step({"node": node}, state))
                self.assertEqual(re.findall(r"/job-[a-z-]+", output), [expected])

    def test_partial_states_still_name_their_own_command(self):
        """恢复态不受这条影响 —— 收窄错了会把两件事一起弄坏。"""
        self.assertEqual(
            bd.next_step(self._counts(scraped=5), True)[1], "/job-rank")


class TheRestockNudgeIsAlsoSpineDeep(unittest.TestCase):
    """「名单见底 → 去补货」那条**面板独有**的提前提醒，给的也得是 `/job-auto`。

    ## 为什么单列一条

    终端自检没有这个分支——它顺着流水线走到底就落到 `/job-auto`。面板有，
    因为 `build_dashboard.SHORTLIST_FLOOR` 那一支的立论是**补货有前置时间，
    晚说不如早说**（见那个常量的 docstring）。分支本身是对的，2026-10-14
    之前错的是它给的命令：`/job-scrape`。

    ## 错在哪

    `/job-scrape` 抓完自动评分，但**不出材料**——敲完他手上是一排没材料的岗，
    还得再敲一条才走得到能发的那一步。这正是本文件开头记的那次修复：
    零起点那一支原来印 `/job-scrape`，2026-08-30 改成 `/job-auto`，
    理由逐字相同。**同一个仓库里对同一件事有两种答案，而窄的那一支
    （面板）没人记得一起改。**

    `test_both_next_steps_agree.py` 顶上把这个形状记成「已经栽过两次」。
    """

    @staticmethod
    def _restock(n_unranked=0):
        counts = {"scraped": 300, "ranked": 120, "materials": 0, "applied": 0,
                  "interviewing": 0, "offers": 0, "replied": 0, "decided": 0,
                  "applied_months": [], "direct_decided": 0, "direct_replied": 0}
        return bd.next_step(counts, True, n_sellable=2, n_unranked=n_unranked)

    def test_it_names_the_command_that_also_makes_materials(self):
        text, cmd = self._restock()
        self.assertEqual(cmd, "/job-auto",
                         f"补货那条又停在半路：{text}")

    def test_it_does_not_send_him_back_to_scrape_alone(self):
        _text, cmd = self._restock()
        self.assertNotIn("/job-scrape", cmd)

    def test_the_unranked_backlog_still_goes_to_rank_first(self):
        """**反向支点：收窄别把这一支也吃了。**

        有「抓到但没评」的积压时，补货的第一步是**把库存评完**，不是再去抓 ——
        否则 `/job-scrape` → `/job-scrape` 死循环（新抓的没评分，`n_sellable`
        永远是 0）。见 `build_dashboard.next_step` 里那段注释。
        """
        text, cmd = self._restock(n_unranked=200)
        self.assertEqual(cmd, "/job-rank", f"有待评积压时不该先去抓：{text}")

    def test_the_sentence_matches_the_number_it_prints(self):
        """**那句话里不许再出现「在跑」。**

        `n_sellable` 含「可以考虑」，而那一档按 `04` 的定义是「先问清楚再决定」——
        是一个待办不是一个动作。叫它「在跑的岗」会把「4 个可以考虑」说成
        「4 个能投的」，而他实际一个都还没决定投不投。
        """
        text, _cmd = self._restock()
        self.assertNotIn("在跑", text, f"那句话和它印出来的数对不上：{text}")


class TheNextStepDoesNotReadTheSilence(unittest.TestCase):
    """2026-08-29 裁定：下一步不提投递与回音。

    国内回音基本走平台站内信，这个工具一条都读不到 —— 据一个读不全的数
    去解读用户的处境，本来就不成立。
    """

    #: 「解读回音」的说法。**「把它们发出去」不在此列** —— 那是裁定认可的动作
    #: （有材料没发 → 先发），禁的是拿沉默去推断状态。
    READS_SILENCE = ("在等回复", "还没有回音", "没有回音", "没人回", "等回音")

    def test_the_terminal_next_step_does_not_interpret_silence(self):
        import doctor
        for applied in (0, 1, 50):
            state = dict(in_repo=True, user="demo", scraped=15, ranked=12, materials=8,
                         applied=applied, ready=0, waiting=0)
            output = "\n".join(doctor.next_step({"node": True}, state))
            with self.subTest(applied=applied):
                self.assertFalse([word for word in self.READS_SILENCE if word in output])
                self.assertNotIn("followup", output)
                expected = "/job-outcome" if applied == 0 else "/job-auto"
                self.assertEqual(re.findall(r"/job-[a-z-]+", output), [expected])


if __name__ == "__main__":
    unittest.main()
