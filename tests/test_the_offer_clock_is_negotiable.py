# -*- coding: utf-8 -*-
"""Step 3 那张比较表要两个 offer 同时在手，而没有一步负责促成它。

`/job-offer` 的 Step 3 是「多个 offer 横向比较」，写得很细：同一把尺、
四维打分、总分差 ≤5 算持平、不可逆项单列。**可它整个建立在一个前提上** ——
两个 offer 同时摆在桌上。

在国内那个前提不是自然发生的，是答复期决定的：offer 普遍带一个几天的期限
（口头多半只给一句「你尽快定」），而另一家还在走流程。不去问期限、不去谈
延期、不去拿它催那一家，这张表多数时候根本摆不出来。

实测 2026-08-25，`job-offer.md` 全文：

    答复期   0 命中
    有效期   0 命中
    宽限     0 命中
    延期     0 命中

整份文件里唯一和时间沾边的是 Step 4 的「入职日期」和试用期法定上限 —— 那是
点头**之后**的事。

## 三件事，一件都不能省

    问出一个日期        「尽快」不是期限，要问出日期来
    那个日期可以谈      没有法律规定 offer 有几天有效期，是对方自己写的
    它是加速别家的杠杆  国内唯一有效的催法，因为它给了对方推动审批的理由

第三件要和「拿另一家的报价压薪资」分开：前者只是陈述一个事实，后者是报价
博弈，谈砸了两边都可能收手。

## 记在 `notes`，不新开一列

台账里已经有一列（`contact_person`）是「有人读、没人写」的活教训 ——
再加一列没人填的只会重演。
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
OFFER = (ROOT / "workflows" / "job-offer.md").read_text(encoding="utf-8")
OUT = (ROOT / "workflows" / "job-outcome.md").read_text(encoding="utf-8")
APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*(?:>|#:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


def sections(doc):
    return [s.replace("*", "").replace("`", "") for s in re.split(r"(?m)^## ", doc)]


class OfferDeadline(unittest.TestCase):
    def setUp(self):
        parts = sections(OFFER)
        self.parts = parts
        self.clock, = [s for s in parts if "答复" in s and "/job-outcome followup" in s]
        self.compare, = [s for s in parts if "check_terms" in s and "tied" in s]
        self.guard, = [s for s in parts if "profile_gaps" in s]
        self.math, = [s for s in parts if "target_range" in s]
        self.check, = [s for s in parts if "背调" in s.splitlines()[0] and "自查" in s.splitlines()[0]]
        self.out, = [s for s in sections(OUT) if "答复期" in s and "notes" in s]

    def test_ask_before_arithmetic_and_keep_one_policy(self):
        self.assertLess(self.parts.index(self.guard), self.parts.index(self.clock))
        self.assertLess(self.parts.index(self.clock), self.parts.index(self.math))
        for s in self.parts:
            if s != self.clock:
                remainder = s.partition("evaluation.md")[2] if s == self.compare else s
                self.assertNotRegex(remainder, "答复期|有效期|宽限|延期")
        self.assertRegex(self.clock, r"尽快[^。\n]*(?:不是|不算|不代表)[^。\n]*(?:期限|日期)")
        self.assertRegex(flat(self.clock), r"(?:三|3)个工作日[^。]*默认[^。]*再问")
        self.assertRegex(self.clock, r"下限[^。]*不(?:是|作为)[^。]*(?:规矩|规则|硬性)")
        self.assertRegex(self.clock, r"没有[^。]*法律[^。]*有效期")
        self.assertRegex(flat(self.clock), r"审批[^。]*背调[^。]*入职批次")

    def test_ask_for_real_extension_only(self):
        s = flat(self.clock)
        self.assertRegex(s, r"(?:宽限|延长|延期)到[^？]*？")
        self.assertRegex(s, r"(?:别|不|禁止)[^。]*编[^。]*offer")
        self.assertRegex(s, r"戳穿[^。]*offer[^。]*(?:没了|撤回)")
        self.assertRegex(s, r"同一个岗[^。]*猎头")
        self.assertRegex(flat(APPLY), r"猎头[^。]*撞车[^。]*减分")
        self.assertRegex(s, r"没有别家[^。]*需要时间[^。]*决定")
        self.assertRegex(s, r"不能延[^。]*期限[^。]*。别赌")

    def test_followup_accelerates_approval_without_salary_pressure(self):
        s = flat(self.clock)
        self.assertRegex(s, r"流程[^。]*往前[^。]*？")
        self.assertRegex(s, r"推动[^。]*审批")
        self.assertRegex(s, r"/job-outcome followup[^。]*哪一家[^。]*日期")
        self.assertIn("followup", OUT)
        self.assertRegex(flat(OUT), r"用户[^。]*语气[^。]*起草[^。]*跟进")
        self.assertRegex(s, r"(?:别|不要|不得)[^。]*压薪资")
        self.assertRegex(s, r"两边[^。]*收手")

    def test_urgent_and_normal_paths(self):
        rows = [s for s in self.clock.splitlines() if s.startswith("|") and "Step" in s]
        self.assertEqual(len(rows), 3)
        deadline, = [s for s in rows if "今天" in s]
        normal, = [s for s in rows if re.search("三天|3 天", s)]
        self.assertRegex(self.check, r"(?:不许|不得|不能)跳过")
        identifier = self.check.split(":")[0]
        self.assertIn(identifier, deadline)
        self.assertIn(identifier, normal)
        self.assertRegex(deadline, r"报错.*数字.*晚.*答复")
        self.assertRegex(normal, r"清单.*边谈边问.*不必等齐")

    def test_deadline_is_optional_notes_in_both_flows(self):
        from datetime import date
        for source in (self.clock, self.out):
            text = flat(source)
            self.assertRegex(text, r"offer[^。]*最晚[^。]*答复[？?]")
            self.assertRegex(text, r"写进[^。]*notes[^。]*答复期")
            stamp, = re.findall(r"答复期\s+(\d{4}-\d{2}-\d{2})", text)
            date.fromisoformat(stamp)
            self.assertRegex(text, r"不[^。]{0,6}新开一列")
        self.assertRegex(self.clock, r"/job-outcome <公司>.*job_search_tracker\.csv")
        self.assertRegex(self.out, r"同一轮[^。]*问[^。]*日期")
        self.assertRegex(self.out, r"问不出[^。]*别追[^。]*/job-offer[^。]*再问")
        self.assertRegex(flat(OUT), r"不许改[^。]*status")
        self.assertIn("job-offer.md", self.out)
        self.assertNotRegex(self.out, r"法律[^。]*有效期")
        self.assertRegex(flat(OUT), r"谈薪[^。]*报数字[^。]*之前")

    def test_the_column_list_did_not_grow(self):
        """现算：答复期沿用备注列，不另开列。"""
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import tracker
        self.assertIn("tracker.HEADER", OUT)
        self.assertIn("notes", tracker.HEADER)
        self.assertIn("outcome_reason", tracker.HEADER)
        self.assertNotIn("deadline", tracker.HEADER)
        self.assertNotIn("offer_due", tracker.HEADER)


    def test_competing_offers_are_compared_only_when_available(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import workflow_math
        self.assertRegex(self.compare, r"只有一个[^。]*先回[^。]*别[^。]*等")
        self.assertRegex(self.compare, r"争取答复时间[^。]*另一家[^。]*流程")
        self.assertRegex(self.compare, r"年包[^。]*不代表[^。]*到手")
        first = {"id": "A", "pay": 100000}
        self.assertEqual(workflow_math.offers({"offers": [first]})["pairs"], [])
        for pay in (105000, 105001):
            pair, = workflow_math.offers({"offers": [first, {"id": "B", "pay": pay}]})["pairs"]
            self.assertIs(pair["check_terms"], pay == 105000)
            self.assertIsNone(pair["tied"])


if __name__ == "__main__":
    unittest.main()
