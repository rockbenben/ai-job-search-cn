# -*- coding: utf-8 -*-
"""「明确排除」那一节把「什么时候 FAIL」写到了极细，却从没要求写清**是哪一条**。

那一节该有的都有：证据标准、套话误伤、「对方不会明写」怎么办、静默 PASS 等于
替他撤销排除项。唯独没有一句要求记下命中的是哪条排除。

审计一直在报这件事，理由也给得很硬：

> 295/396 个只写了「明确排除」，没说是哪一条。
> **这一档是七道门里唯一他能改的**，不知道每条排除挡掉多少个，
> 就没法决定放宽哪一条。

**检查在，规则不在。** 这个仓库反过来的情形见过很多次（规则写了没人验），
这一次是倒过来的：验的人知道该验什么，写的人从没被告知。

## 为什么单这一道门要求写清楚

学历、年限、户口、应届身份都不是他今天能动的；排除项是他自己下的结论，
随时可以放宽一条。但要决定放宽哪一条，他得先知道每条各挡掉了多少个岗 ——
实测 396 个死在这道门上的岗里 295 个答不了这个问题。

**他手里最大的一个调节旋钮，是唯一看不见刻度的那个。**

## 顺带定了一条兜底

写不出是哪一条 → 那就不该判 FAIL。说不清命中了哪条排除，本身就说明证据不够 ——
这与同一节既有的「证据标准照旧：JD 正文能确认命中才 FAIL」是同一条道理。
"""
import re
import sys
import pathlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
from _live import user_or_skip  # noqa: E402
import audit_pipeline as A  # noqa: E402

EVAL = (ROOT / "workflows" / "reference"
        / "04-job-evaluation.md").read_text(encoding="utf-8")
AUDIT = (ROOT / "tools" / "audit_pipeline.py").read_text(encoding="utf-8")


def section() -> str:
    from tests._batch_rules import section as locate
    return locate(EVAL, "tools/audit_pipeline.py", "候选人明确排除", "模板话", "沟通必问")


class TheRuleExists(unittest.TestCase):
    def test_it_requires_naming_the_exclusion(self):
        seg = " ".join(section().split())
        self.assertRegex(seg, r"依据[^。]*资料[^。]*排除[^。]*原话")
        self.assertRegex(seg, r"候选人明确排除（跨城搬迁）")
        self.assertRegex(seg, r"写不出[^。]*不判 FAIL")

    def test_nested_reasons_reach_statistics(self):
        from tests.test_reference_behavior import _cli
        rules = ["异地搬迁", "长期出差"]
        reasons = [_cli.exclusion_reason(f"硬门 FAIL (候选人明确排除（{r}）)") for r in rules]
        tally, missing, other = _cli.exclusion_tally(rules, reasons + ["", "夜班"])
        self.assertEqual(dict(tally), dict.fromkeys(rules, 1))
        self.assertEqual((missing, other), (1, 1))


class TheCheckerItPairsWithIsIntact(unittest.TestCase):
    """规则是补给检查的 —— 检查没了，规则就没有兑现的地方。"""

    def test_unnamed_exclusion_warns_and_reports_latest_batch(self):
        from unittest.mock import patch
        days = ["2030-03-01"] * 30 + ["2030-03-02"] * 30
        entries = {str(i): {"rank_verdict": "硬门 FAIL (候选人明确排除)", "rank_date": day}
                   for i, day in enumerate(days)}
        with patch.object(A, "_exclusion_profile", return_value=""):
            row, = A.check_an_exclusion_fail_must_name_the_rule(entries, {})
        self.assertEqual(row[0], "warn")
        self.assertRegex(row[2], r"(?:修改|改的|调整)[^。]*放宽")
        self.assertIn("04-job-evaluation.md", row[2])
        self.assertIn(A.batch_note([(d, True) for d in days]), row[2])
        self.assertIn(days[-1], row[2])
        self.assertNotIn(days[0], row[2])

    def test_only_one_place_reports_that_number(self):
        """**同一个数字只许有一处讲规则。**

        2026-08-25 之前它挂在三处：`check_exclusions_trace_to_the_profile`
        的副报告、「哪一条排除最贵」的口径声明、以及这条。三处的说法已经分叉
        （一处说「没法决定放宽哪一条」，规格说「那就不该判 FAIL」）。
        现在只有这一条讲规则与处置；「最贵」那条保留一句纯口径声明。
        """
        self.assertNotIn("「他自己划的排除」多半没说是哪一条", AUDIT,
                         "那个副报告又回来了")
        # **数的是真跑出来的消息，不是源码里的字串。**
        # 数源码会把说明、引用、以及记录这次合并的注释一起算进去 ——
        # 而那几处本来就该写。要防的是**给用户看的消息里讲了两遍**。
        import _cli as _c
        seen, det = A.load(user_or_skip())
        said = [t for _lvl, t, m in
                [x for name, fn in A.CHECKS for x in (fn(seen, det) or [])]
                if "不该判 FAIL" in m]
        self.assertLessEqual(len(said), 1,
                             f"不止一条消息在讲这条规则：{said}")

    def test_unreadable_profile_and_unfounded_exclusion_differ(self):
        from unittest.mock import patch
        seen = {"a": {"rank_verdict": "硬门 FAIL (候选人明确排除（频繁出差）)"}}
        with patch.object(A, "_exclusion_anchors", return_value=set()):
            row, = A.check_exclusions_trace_to_the_profile(seen, {})
            self.assertEqual(row[0], "warn")
            self.assertRegex(row[2], "没查|无法核对")
        with patch.object(A, "_exclusion_anchors", return_value={"异地搬迁"}):
            row, = A.check_exclusions_trace_to_the_profile(seen, {})
            self.assertEqual(row[0], "error")
            self.assertIn("--requeue-unfounded --apply", row[2])


class TheSurroundingRulesAreIntact(unittest.TestCase):
    """新规则插在这一节开头 —— 底下那几条判据一条都不能被挤掉。"""

    def test_unnamed_reason_is_counted_separately(self):
        from tests.test_reference_behavior import _cli
        self.assertEqual(_cli.exclusion_tally(["跨城"], ["", ""])[1], 2)

    def test_the_evidence_standard_survives(self):
        seg = " ".join(section().split())
        self.assertRegex(seg, r"JD 正文[^。]*确认[^。]*才 FAIL")
        self.assertRegex(seg, r"一票否决[^。]*确凿证据")
        self.assertRegex(seg, r"模板话[^。]*英语六级以上[^。]*FLAG[^。]*必问[^。]*不 FAIL")
        self.assertRegex(seg, r"确认不了[^。]*FLAG[^。]*必问[^。]*不[^。]*PASS")
        self.assertRegex(seg, r"候选人[^。]*执行[^。]*不[^。]*复核")
        table, = [b for b in re.findall(r"(?m)(?:^\|.*\|\n)+", EVAL)
                  if "学历与院校" in b and "employmentType" in b]
        self.assertRegex(table, r"\|[^|\n]*候选人[^|\n]*排除[^|\n]*\|[^|\n]*candidate\.md")


if __name__ == "__main__":
    unittest.main()
