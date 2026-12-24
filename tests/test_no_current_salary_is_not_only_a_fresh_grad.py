# -*- coding: utf-8 -*-
"""谈薪那三个数里「当前」填不出来 —— 而这个洞只给应届生补了。

`/job-offer` Step 1 那张表：底线 / 期望 / 当前。「当前」是涨幅的分母，也是背调
核薪的那个数。表里原来标着「**应届生这一格是空的**」，分流也按身份判：
「写着在读 / 应届 / 在校的，上面那张表用不了」。

**判据错了：填不出这一格的远不止应届生。** 实测活动用户 2026-08-24 ——
他的资料那一行写着「**不报**：自有公司经营所得，非固定月薪」，而求职状态是
「**离职，正在找工作**」。按身份判的那条分流一条都接不住他，Step 1 会拿「不报」
当分母去算涨幅百分比。

国内这几种都不少见：自有公司 / 个体经营 / 承包、自由职业或多来源、长期空窗、
有数但不愿报。

## 补的不是同一段内容

应届那一节讲的是**校招档位制**（签字费、职级、落户，base 谈不动）。社招但没有
当前数的人面对的是另外三件事：

1. **涨幅不算** —— 没有分母就不给百分比，编一个分母等于把后面每条建议都建在假数上。
2. **锚点换成市场价，而这个市场价他手上真有。** Step 1 末尾写着「行情数字你既拿不出
   来源，对方也不会认」—— 那对**网上听来的**成立，对**他自己抓的库**不成立：
   实测同一天，库里 2638 个岗有 2607 个明写薪资，可投三档的 428 个里 423 个有。
   （报区间时要说一句「其中只有 244 个带薪数字段，其余按 12 薪保守折」——
   不说的话那个区间被低估了自己都不知道。）
3. **背调那一关反而要多说一句** —— 国内第三方背调核的是个税与社保记录，
   工资薪金以外的收入结构在那套记录里是另一类；查不到不等于查出问题，
   而**编一个月薪**才是真的红线，因为它在个税记录里对不上。
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
OFF = (ROOT / "workflows" / "job-offer.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*>\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


def seg():
    block, = [s for s in re.split(r"(?m)^#{2,3} ", OFF)
              if "自有公司" in s and "涨幅" in s and "自由职业" in s]
    return block


class TheTriggerIsTheFieldNotTheIdentity(unittest.TestCase):
    def test_salary_depends_on_a_number_not_status(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import workflow_math
        for current, expected in ((None, None), (120000, 20)):
            data = {"current": current, "offers": [{"id": "A", "pay": {"monthly": 12000}}]}
            result = workflow_math.offers(data)
            self.assertEqual(result["offers"][0]["raise_pct"], expected)
            self.assertEqual(result["assumed_12"], ["offer:A"])
        self.assertRegex(flat(seg()), r"填不出[^。]*数[^。]*不是身份")
        self.assertRegex(OFF, r"涨幅的分母[^\n]*(?:给不出|填不出)[^\n]*不是身份")

    def test_it_enumerates_the_shapes(self):
        s = flat(seg())
        for shape in ("自有公司", "自由职业", "长期空窗", "不愿报"):
            with self.subTest(shape=shape):
                self.assertIn(shape, s, f"「{shape}」这一种没列出来")

    def test_campus_uses_distinct_path(self):
        self.assertRegex(flat(seg()), r"非标准[^。]*分母[^。]*涨幅")
        self.assertIn("校招", seg())


class MissingSalaryRules(unittest.TestCase):
    def test_no_raise_without_denominator(self):
        s = flat(seg().replace("*", ""))
        self.assertRegex(s, r"涨幅[^。]*不算|不算[^。]*涨幅")
        self.assertRegex(s, r"没有分母[^。]*不给百分比")
        self.assertRegex(s, r"自己抓[^。]*方向一致[^。]*明写[^。]*薪资[^。]*日期范围[^。]*样本数[^。]*区间")
        self.assertRegex(s, r"没有[^。]*样本[^。]*不报行情")
        self.assertRegex(s, r"缺薪数[^。]*12\s*薪[^。]*保守[^。]*报区间[^。]*(?:说|披露)")

    def test_income_tax_evidence_and_user_answer(self):
        s = flat(seg().replace("*", ""))
        self.assertRegex(s, r"个税[^。]*社保记录")
        self.assertRegex(s, r"查不到[^。]*工资薪金[^。]*不等于[^。]*问题")
        self.assertRegex(s, r"说结构[^。]*不给数字[^。]*个税[^。]*对不上[^。]*红线")
        self.assertRegex(s, r"candidate\.md[^。]*照他写的答[^。]*别另起")


class TheCampusSectionIsIntact(unittest.TestCase):
    def _grad(self) -> str:
        block, = [s for s in re.split(r"(?m)^#{2,3} ", OFF) if "三方协议" in s and "签字费" in s and "档位制" in s]
        return block

    def test_it_still_reads_the_status_field(self):
        self.assertIn("求职状态", self._grad())

    def test_the_levers_survive(self):
        for lever in ("签字费", "职级", "落户"):
            with self.subTest(lever=lever):
                self.assertIn(lever, self._grad())

    def test_the_tripartite_penalty_survives(self):
        self.assertIn("三方协议的违约金", self._grad())


class TheRestOfStepOneIsIntact(unittest.TestCase):
    def test_the_three_prices_survive(self):
        for w in ("开口价", "可守价", "走人价"):
            with self.subTest(w=w):
                self.assertIn(w, OFF)

    def test_the_walk_away_line_is_still_the_users_own_number(self):
        self.assertIn("走人价以本人在 `profile` 确认的底线为准，不透露给对方", flat(OFF))

    def test_the_annual_package_unit_rule_survives(self):
        self.assertRegex(flat(OFF), r"月薪 × 薪数，别拿月薪比年包")


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """有语料时验一次：那个「手上真有的行情」确实还在。"""

    def test_the_library_still_carries_salaries(self):
        import json
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import _cli
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        f = (ROOT / "users" / p.read_text(encoding="utf-8").strip()
             / "job_scraper" / "seen_jobs.json")
        if not f.is_file():
            self.skipTest("没有职位库")
        seen = _cli.seen_of(json.loads(f.read_text(encoding="utf-8")))
        if len(seen) < 500:
            self.skipTest("语料太小")
        withsal = sum(1 for v in seen.values()
                      if (v.get("salary") or "").strip()
                      and "面议" not in (v.get("salary") or ""))
        self.assertGreater(
            withsal, len(seen) * 0.8,
            f"{withsal}/{len(seen)} 个岗写了薪资 —— 「行情你手上真有」这条要重量")


if __name__ == "__main__":
    unittest.main()
