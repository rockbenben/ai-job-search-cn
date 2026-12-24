# -*- coding: utf-8 -*-
"""「走了会失去什么」这一节只算了年终奖，而它常常不是最大的一笔。

`job-offer.md` 那条年终奖写得很好，范式也立对了：

> 先算清楚**你要放弃多少**，再拿这个数去谈**签字费**（入职时一次性补）——
> 这是国内谈薪里最容易谈下来的一项，因为对方清楚你在放弃什么。

而同一套逻辑还管着三样东西，此前**一处都没提过**（全仓搜 2026-08-24，
`workflows/` + `tools/` + `profile.example/`）：

    未归属          0 命中
    年假            0 命中
    服务期违约金     0 命中
    薪资倒挂        0 命中

（`归属` / `行权` 各有几处命中，但逐个看过：`成本归属`、`它该归属的那个渠道`、
`没有执行权限`——**都是别的意思**。）

## 三样，三种处理 —— 混成一类就会有两样被办错

    未归属的股票/期权    离职即作废   → 和年终奖同一招：算出来，去谈签字费
    未休年假            依法应折现   → 不是「失去」，是**别忘了要**
    培训服务期违约金     真要掏钱     → 谈不了签字费（那是你欠对方的），
                                       但必须先算进去，它可能直接翻转结论

## 为什么这一条要紧

国内互联网普遍四年归属。干了一两年就跳的人，未归属那部分常常**比年终奖大得多**，
而它在「你还没提离职」之前才有谈判价值 —— 提了之后对面知道你已经没有退路。

## 不写死任何数额

各家的归属表、年假条款、违约金算法差别很大，而这三样都是白纸黑字写死的。
所以这一条只给**去哪儿看**和**怎么用**，数额一律回他手上那份协议原文 ——
判据形状与同一份文件里中留服、社保断缴那两条一致。
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
OFFER = (ROOT / "workflows" / "job-offer.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*(?:>|#:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


def items():
    section, = [s for s in re.split(r"(?m)^## ", OFFER) if "未休年假" in s and "离职证明" in s]
    return re.split(r"(?m)^- \[ \] ", section)


def seg():
    item, = [s for s in items() if "未休年假" in s]
    return flat(item.split("> 法条")[0])


class TheItemExists(unittest.TestCase):
    def test_two_adjacent_items_estimate_loss_before_negotiating(self):
        rows = items()
        bonus, = [i for i, s in enumerate(rows) if "发放时间" in s and "年终奖" in s]
        self.assertIn("未休年假", rows[bonus + 1])
        for row in rows[bonus:bonus + 2]:
            self.assertRegex(flat(row.replace("*", "")), r"先算[^。]*放弃[^。]*再[^。]*签字费")


class TheThreeAreTreatedDifferently(unittest.TestCase):
    def _rows(self):
        section, = [s for s in items() if "未休年假" in s]
        rows = [r.strip() for r in section.splitlines() if r.strip().startswith("|")]
        self.assertTrue(all(len(r.split("|")) == 5 for r in rows))
        return rows[2:]

    def test_there_are_exactly_three(self):
        self.assertEqual(len(self._rows()), 3)

    def test_the_equity_one_goes_to_the_signing_bonus(self):
        r = next(r for r in self._rows() if "期权" in r)
        self.assertIn("作废", r)
        self.assertIn("签字费", r)

    def test_the_annual_leave_one_is_not_a_loss(self):
        """依法应折现 —— 把它写成「会失去」，他就不会去要了。"""
        r = next(r for r in self._rows() if "年假" in r)
        self.assertIn("折现", r)
        self.assertIn("写进离职交接", r)

    def test_the_penalty_one_cannot_be_negotiated_away(self):
        """它是你欠对方的 —— 拿去谈签字费是把两笔账搞混。"""
        r = next(r for r in self._rows() if "违约金" in r)
        self.assertRegex(flat(r), r"(?:不|禁止).{0,8}(?:谈|抵).{0,6}签字费")
        self.assertRegex(flat(r), r"(?:必须|应|须)先.{0,6}(?:算|计入)")

    def test_the_penalty_one_can_flip_the_decision(self):
        r = next(r for r in self._rows() if "违约金" in r)
        self.assertRegex(flat(r), r"(?:改变|影响).{0,12}offer.{0,8}(?:值|取舍|决策)")

    def test_equity_estimate_uses_actual_terms(self):
        self.assertRegex(next(r for r in self._rows() if "期权" in r), r"归属表.{0,10}估值.{0,12}签字费")


class TheTimingIsSpelledOut(unittest.TestCase):
    def test_it_says_calculate_before_negotiating(self):
        self.assertRegex(seg(), r"先.{0,4}算.{0,12}(?:后|再)谈")

    def test_it_says_when_the_leverage_disappears(self):
        self.assertRegex(seg(), r"离职前.{0,12}损失.{0,8}结算.{0,8}实际支出")

    def test_the_ordering_rule_it_leans_on_survives(self):
        """「先拿纸再提离职」是这一节最贵的一条，这一条建立在它上面。"""
        self.assertRegex(flat(OFFER), r"书面 offer.{0,8}(?:到手|收到|落实).{0,5}背调.{0,6}过.{0,6}再.{0,4}离职")


class ItRefusesToHardcodeAnyNumber(unittest.TestCase):
    """各家条款差别很大，而这三样都是白纸黑字写死的 —— 抄一个数进来只会错。"""

    def test_it_points_at_his_own_paperwork(self):
        s = seg()
        self.assertRegex(s, r"(?:本人|你|自己).{0,8}协议原文.{0,5}为准")
        self.assertRegex(s, r"(?:别|不|禁止).{0,10}转述.{0,6}本文")

    def test_it_names_which_documents(self):
        """只说「看协议」他不知道翻哪一份。"""
        s = seg()
        for w in ("授予协议", "员工手册", "培训协议"):
            with self.subTest(w=w):
                self.assertIn(w, s)

    def test_it_states_no_vesting_schedule_as_fact(self):
        """「四年归属」是行业常见做法，不是他那份协议的条款。"""
        s = seg()
        self.assertRegex(s, r"离职.{0,6}未归属.{0,10}(?:是否|会不会)作废")
        self.assertNotRegex(s, r"你的期权(会|将|按)")

    def test_it_follows_the_sibling_pattern(self):
        """同一份文件里中留服、社保断缴两条是同一个形状 —— 三处要一致。"""
        from tests._rule_sections import credential_source
        credential_source(OFFER)
        self.assertRegex(flat(OFFER), r"以工作城市社保局当期口径\s*为准，别照抄任何转述")

    def test_the_legal_caveat_line_still_follows_it(self):
        """这一条写在那句「法条以当地实际执行为准」上面，被它罩着。"""
        self.assertLess(OFFER.index("未休年假"), OFFER.index("> 法条"))


class TheNeighboursSurvive(unittest.TestCase):
    def test_the_bonus_item_is_intact(self):
        s = flat(OFFER)
        self.assertRegex(s, r"发放时间.{0,12}是否.{0,10}发放.{0,6}在职")
        self.assertRegex(s, r"已.{0,3}离职.{0,15}(?:没有|无)年终奖")

    def test_the_base_salary_item_is_intact(self):
        self.assertRegex(flat(OFFER), r"\*\*基本工资占薪资总额的多少。\*\*")

    def test_the_social_insurance_item_is_intact(self):
        self.assertRegex(flat(OFFER), r"离职日.{0,6}入职日.{0,12}(?:空|断).{0,6}自然月")


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：这三样此前真的一处都没被提过。"""

    def test_they_were_absent_before(self):
        hits = []
        for base in ("workflows", "tools", "profile.example"):
            d = ROOT / base
            if not d.is_dir():
                continue
            for f in sorted(d.rglob("*")):
                if f.suffix not in (".md", ".py") or "__pycache__" in str(f):
                    continue
                if f.name == "job-offer.md":
                    continue
                t = f.read_text(encoding="utf-8", errors="replace")
                if "未归属" in t or "服务期违约金" in t:
                    hits.append(f.name)
        self.assertEqual(hits, [], f"这几处也讲了，判据可能已经分叉：{hits}")

    def test_the_word_annual_leave_only_appears_here(self):
        """「年假」哪天在别处也出现，两处说的要是同一件事。"""
        hits = []
        for f in sorted((ROOT / "workflows").rglob("*.md")):
            if f.name == "job-offer.md":
                continue
            if "年假" in f.read_text(encoding="utf-8", errors="replace"):
                hits.append(f.name)
        self.assertEqual(hits, [], f"这几处也讲了年假：{hits}")


if __name__ == "__main__":
    unittest.main()
