# -*- coding: utf-8 -*-
"""同一条规则被三个数支撑，其中一个的分子分母来自两次不同的观测。

「明确排除这道门有多少个没写理由」这件事，全仓记了三处：

    export_web_data.py:869   实测 2026-08-22：…候选人明确排除 295…      ← 带日期，是记录
    04-job-evaluation.md     实测 2026-08-23：396 个里 295 个只写了      ← 带日期，是记录
    job-rank.md              历史曾记载 295/405 未写理由                 ← **没日期**

第三处的两个数**不来自同一次观测**：295 是 08-22 那份门名分布里的数，
405 是另一次数出来的分母。拼在一起看着像一次实测，其实回去核不了 ——
而这正是 `test_measured_numbers_carry_their_date` 那条棘轮存在的理由
（「分辨它们花掉了一整轮，而分辨的依据只有一个：那个数带没带日期」）。

2026-08-24 现算：**325/426**，两个数都涨了。

## 修法不是把数改新，是让别处引不到数

`followups.QUIET_DAYS` 的注释早就写下了这条：

> 教训不是「再喊一次唯一」，是**让别处引不到数**。

而上一轮刚好给这件事建了一处每次现算的地方 —— `audit_pipeline` 的
「哪一条排除最贵」。它不只给总数，还按资料里的排除条目分组给出**每条各挡掉多少**，
那正是「每条 FAIL 都要留理由」这条规则要换来的东西。

所以两处都改成指过去：`job-rank.md` 那条删掉写死的数、给出命令；
`04` 那两个数是带日期的记录，留着，但补一句「那是那天的记录，不是现状」。
"""
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
from _live import user_or_skip  # noqa: E402
import audit_pipeline as ap  # noqa: E402

RANK = (ROOT / "workflows" / "job-rank.md").read_text(encoding="utf-8")
EVAL = (ROOT / "workflows" / "reference"
        / "04-job-evaluation.md").read_text(encoding="utf-8")


from tests._rule_sections import section


class LiveExclusionRules(unittest.TestCase):
    def test_exclusion_totals_are_computed_per_user_rule(self):
        rule = section(RANK, "profile/candidate.md", "明确排除", "python tools/audit_pipeline.py", "理由", "排除条目|按条目|逐项")
        self.assertNotRegex(rule, r"\d+\s*/\s*\d+")
        self.assertRegex(rule, r"(?:每条|每一条|逐条).{0,14}(?:理由|原因)")
        self.assertRegex(rule, r"(?:分组|按条目|逐项).{0,20}(?:多少|数量|个岗)")
        self.assertRegex(rule, r"他能改|本人.{0,6}改|用户.{0,6}(?:决定|调整)")
        self.assertRegex(rule, r"现算|实时|当前|重算")
        name, = [n for n, fn in ap.CHECKS if fn is ap.check_which_exclusion_costs_the_most]
        self.assertIn(name.split("：")[-1], rule)
        guide = section(EVAL, "tools/audit_pipeline.py", "明确排除", "依据格")
        self.assertRegex(guide, r"依据.{0,20}(?:原话|原文)")
        self.assertRegex(guide, r"(?:写不出|缺少|无法).{0,12}不判\s*FAIL")

    def test_counts_follow_the_current_sample(self):
        from tests.test_reference_behavior import _cli
        for n in (0, 1, 4):
            counts, blank, orphan = _cli.exclusion_tally(["跨城搬迁"], ["跨城搬迁"] * n)
            self.assertEqual((counts["跨城搬迁"], blank, orphan), (n, 0, 0))


class TheLiveCheckReallyGivesBoth(unittest.TestCase):
    """两处都指过去了 —— 它得真的给得出那两个数。"""

    def _msg(self):
        import _cli
        seen, details = ap.load(user_or_skip())
        got = ap.check_which_exclusion_costs_the_most(seen, details)
        if not got:
            self.skipTest("样本不够")
        return got[0][2]

    def test_it_gives_the_total(self):
        self.assertRegex(self._msg(), r"\d+ 个岗死在「你自己划的排除」这道门上")

    def test_it_gives_the_unlabelled_count(self):
        """**「有没有未标注的」自己算，别看消息里有没有那句话。**

        「消息里没提到就跳过」等于把「已经全写清了」和「那半句被删了」
        当成同一件事，删掉整段照样绿（变异实测，这个洞在别的守卫里也栽过一次）。
        """
        import _cli
        seen, _d = ap.load(user_or_skip())
        candidate = ap._exclusion_profile()
        blank = sum(
            1 for e in seen.values()
            if "FAIL" in str(e.get("rank_verdict") or "")
            and ap._gate_of_verdict(e.get("rank_verdict")) == "候选人明确排除"
            and not ap._exclusion_reason(e, candidate, ap.jd_store.detail_for(_d, e)))
        m = self._msg()
        if not blank:
            self.assertNotIn("个岗只写了「明确排除」", m)
            return
        self.assertIn(str(blank), m, "没报出有多少个没写是哪一条")
        self.assertRegex(m, r"另有 \d+ 个岗只写了「明确排除」")

    def test_it_gives_the_per_entry_breakdown(self):
        """这是它比一个总数多给的东西，也是两处指过来的理由。"""
        self.assertRegex(self._msg(), r"挡掉 \d+ 个")


class TheRatchetStillHolds(unittest.TestCase):
    """不带日期的实测数只许降。这一轮清掉一个，别让它反弹。"""

    def test_the_guard_still_exists(self):
        f = ROOT / "tests" / "test_measured_numbers_carry_their_date.py"
        self.assertTrue(f.is_file(), "那条棘轮没了，这一轮的收益守不住")


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：那两个旧数真的都对不上现在。"""

    def _live(self):
        import _cli
        seen, _d = ap.load(user_or_skip())
        fails = [e for e in seen.values()
                 if "FAIL" in str(e.get("rank_verdict") or "")
                 and ap._gate_of_verdict(e.get("rank_verdict")) == "候选人明确排除"]
        if len(fails) < 50:
            self.skipTest("样本太小")
        candidate = ap._exclusion_profile()
        blank = sum(1 for e in fails if not ap._exclusion_reason(
            e, candidate, ap.jd_store.detail_for(_d, e)))
        return len(fails), blank

    def test_totals_track_appended_and_unlabelled_rows(self):
        from tests.test_reference_behavior import _cli
        for n in (1, 25, 400):
            reasons = ["跨城搬迁"] * n + ["夜班", "", "陌生条款"]
            counts, blank, orphan = _cli.exclusion_tally(["跨城搬迁", "夜班"], reasons)
            self.assertEqual((counts["跨城搬迁"], counts["夜班"], blank, orphan), (n, 1, 1, 1))

    def test_the_live_pair_is_self_consistent(self):
        """**这是新数比旧数强的地方**：两半来自同一次读取，回得去核。"""
        tot, blank = self._live()
        self.assertLessEqual(blank, tot)
        self.assertGreater(blank, 0)


if __name__ == "__main__":
    unittest.main()
