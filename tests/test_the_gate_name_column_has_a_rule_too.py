# -*- coding: utf-8 -*-
"""硬门表的**判定格**那一列有规矩管着，**门名**那一列一条都没有。

`04-job-evaluation.md` 早就为判定格写了一整节：

> ### 判定格只许用这几种写法 —— 自造的词面板认不出

同一张表的门名那一列，规则一条也没有。而它同样是被机器读的：
`_cli.gate_of()` 认不出的门名返回空串，这一行就对**所有按门名做的检查**
同时隐形 —— 漏判统计（`gatesNotJudged`）、面板的「哪道门挡得最多」
（`gate_fail_tally`）、审计的逐门核对。

实测 2026-08-23：**19 个岗**判了硬门却用了七道之外的名字 ——
技术栈 7、地点 4、英语 4、语言 2、行业经验 1、专业 1。

## 规则原来只长在报错文案里

判据本来是有的，但它**只**写在 `audit_pipeline.py` 那句 warn 的 f-string 里：

> 地点、英语这类若资料里写了，应写成「候选人明确排除（跨城搬迁）」；
> 技术栈、行业经验本来就是要打分的维度，不该当门用。

而写评估的人读的是 `04`。**规则长在检查者身上、不长在写的人读的地方** ——
于是他照自己的理解起名，审计再逐条抓，来回一整轮。

## 地点那一处是自相矛盾，不只是缺规则

第 4.1 节的标题就是「**地点 —— 是 Pass/Fail 的门**」，正文还写着「当门合理」。
照着读，写一行叫「地点」的门是**框架自己教的**。而硬门表里没有这道门、
`_cli.GATES` 也不认。缺的是那一句映射：**4.1 说的是怎么判，不是行叫什么名。**

没有把它升成第八道门：「七道」这个数散在 24 个文件里，而
`候选人明确排除（跨城搬迁）` 本来就是它的正确归属 —— 活动用户的资料里
原话就是「好岗位可以为通勤让步。**跨城市搬迁才是硬门**」，它确实是他自己划的。
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import _cli  # noqa: E402

EVAL = (ROOT / "workflows" / "reference"
        / "04-job-evaluation.md").read_text(encoding="utf-8")
AUDIT = (ROOT / "tools" / "audit_pipeline.py").read_text(encoding="utf-8")


def rule() -> str:
    from tests._batch_rules import section
    body = section(EVAL, "门名", "二值", "行业经验", "技术栈", "证照")
    table, = [t for t in re.findall(r"(?m)(?:^\|.*\|\n)+", body)
              if "学历与院校" in t and "执业资格" in t]
    if len(table.splitlines()[2:]) != len(_cli.GATES):
        raise ValueError("gate count disagrees with the canonical list")
    return re.sub(r"\s+", "", body.split(table)[0].replace(">", ""))


class TheGateNameColumnIsGoverned(unittest.TestCase):
    def test_the_rule_exists_in_the_framework(self):
        self.assertRegex(rule(), r"门名[^。]*(?:只许|限定|限于)[^。]*(?:七|7)")

    def test_unknown_gate_cannot_be_submitted(self):
        from tests.test_reference_behavior import _cli, validation
        for field in ("行业背景", "技术栈", "通勤距离"):
            self.assertFalse(_cli.gate_of(field))
            row = {"status": "ranked", "rank_score": 65, "rank_breakdown":{"硬性条件":{field:"PASS"}}}
            self.assertTrue(validation.rank_errors(row))

    def test_parentheses_distinguish_the_reason(self):
        from tests.test_reference_behavior import _cli
        for left, right in ("()", "（）"):
            verdict = f"硬门 FAIL (候选人明确排除{left}跨城{right})"
            self.assertEqual(_cli.exclusion_reason(verdict), "跨城")

    def test_it_leans_on_the_veto_criterion(self):
        """「技术栈不该当门」不是口味问题，它违反本文档自己的判据。"""
        self.assertRegex(rule(), r"二值[^。]*确凿证据[^。]*一票否决")

    def test_it_keeps_the_certificate_exception(self):
        self.assertRegex(rule(), r"必须持有[^。]*无X不予考虑[^。]*执业资格/证照/职称")

    def test_each_gate_round_trips(self):
        from tests.test_reference_behavior import _cli
        self.assertEqual(len(_cli.GATES), 7)
        for gate in _cli.GATES:
            self.assertEqual(_cli.gate_of(gate), gate)

    def test_gate_outcomes_have_display_mappings(self):
        for code, label in (("PASS", "满足"), ("FAIL", "不满足"), ("FLAG", "要留意"), ("不适用", "不适用")):
            self.assertRegex(EVAL, rf"\|[^|\n]*{code}[^|\n]*\|\s*{label}\s*\|")
        self.assertRegex(rule(), r"(?:不足|未知)[^。]*留行")
        self.assertRegex(EVAL, r"(?:判不了|无法判定)[^。]*未知")


class TheLocationSectionNoLongerContradicts(unittest.TestCase):
    def _s41(self):
        from tests._batch_rules import section
        return section(EVAL, "跨城市搬迁", "远程", "频繁出差", "外派")

    def test_relocation_uses_the_user_exclusion_gate(self):
        from tests.test_reference_behavior import _cli
        self.assertFalse(_cli.gate_of("地点"))
        self.assertEqual(_cli.gate_of("候选人明确排除（跨城搬迁）"), "候选人明确排除")

    def test_the_three_outcomes_survive(self):
        """搬迁 FAIL / 远程 PASS / 出差外派 FLAG —— 判定本身一条都不能少。"""
        seg = self._s41()
        for case, outcome in (("跨城市搬迁", "FAIL"), ("远程.*混合办公", "PASS"), ("频繁出差.*外派", "FLAG")):
            self.assertRegex(seg, rf"{case}[^\n]*{outcome}")
        self.assertRegex(seg, r"二值[^。]*门")
        self.assertRegex(seg, r"地点不作硬门[^。]*不得判 FAIL")


class TheSevenAreStillSeven(unittest.TestCase):
    """本轮**没有**新增第八道门。真加了的话上面几条的理由全要重写。"""

    def test_cli_still_knows_exactly_seven(self):
        self.assertEqual(len(_cli.GATES), 7, f"门数变了：{list(_cli.GATES)}")

    def test_location_is_not_one_of_them(self):
        self.assertEqual(_cli.gate_of("地点"), "",
                         "「地点」成了正规门名 —— 那 24 处「七道」要一起改")

    def test_the_exclusion_gate_absorbs_it(self):
        """归位的前提：带括号的写法真的能被认出来。"""
        self.assertEqual(_cli.gate_of("候选人明确排除（跨城搬迁）"),
                         "候选人明确排除")

    def test_every_canonical_name_resolves_to_itself(self):
        for name in _cli.GATES:
            with self.subTest(gate=name):
                self.assertEqual(_cli.gate_of(name), name)


class TheAuditPointsAtTheFrameworkNow(unittest.TestCase):
    """规则搬了家，检查者要指过去，不能两边各留一份自己长。"""

    def test_unknown_gate_names_are_reported_with_the_correct_reference(self):
        from tests.test_reference_behavior import audit
        for field, valid in [("学历与院校", True), ("行业背景", False)]:
            item = {"rank_breakdown": {"硬性条件": {field: "PASS"}}}
            rows = audit.check_gate_is_one_of_the_seven({"a": item}, {})
            if valid:
                self.assertEqual(rows, [])
            else:
                row, = rows
                self.assertEqual(row[0], "warn")
                for term in (field, "04-job-evaluation.md", "/job-rank --all", "门名"):
                    self.assertIn(term, row[2])


if __name__ == "__main__":
    unittest.main()
