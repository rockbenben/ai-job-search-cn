# -*- coding: utf-8 -*-
"""竞业限制那条规则，在批量评分这条路上执行不了 —— 指针悬空了两层。

`04-job-evaluation.md` 的规则本身很稳（**不做成硬门**是对的，理由在下面）：

> 候选人资料里**明确记录了**真实的竞业限制（写明了限制公司或范围，不是「无」、
> 不是带 `← 假设值` 标记的默认值）→ 目标公司命中限制范围时，
> 写进输出格式里「有哪些信息没核实上」那一节（不计分），让用户自己判断。

而 `/job-rank` Step 2 分发给子代理时，硬门那份枚举里 7 道门**每一道都给了判据**
（连「候选人自己划的『明确排除』」这种带取值的都在），只有竞业给的是一句
**「处理见 `04-job-evaluation.md` 那一节」**。两层都够不着：

1. **代理读不到那份文件。** 紧挨着的下一句就是「东西全部写进提示里」
   「**不要**让代理再去读一遍资料文件」—— Step 1 把框架和资料
   **只读一次**然后蒸馏进提示，代理手上只有提示。
2. **就算读到了，也没地方写。** 那条规则要求写进「有哪些信息没核实上」那一节 ——
   那是 `/job-apply` 的输出格式才有的。`/job-rank` 落盘只有
   `rank_score` / `rank_verdict` / `rank_date` / `rank_breakdown`。

更根本的一点：那条规则要拿**用户的竞业范围**去比对目标公司，而那个**取值**
根本不在提示的枚举里 —— 代理没有可比的东西，规则从来没生效过。

## 为什么不顺手把它升成硬门

框架自己给了判据（第 4 节末）：

> 只有当一个条件既是二值的、又有确凿证据时，才配当一票否决。连续量和假设值都不配。

真值竞业两条都占 —— 但**框架仍然故意不把它做成一票否决**，那是个有理由的决定：
国内竞业补偿未付即可能失效、范围解释常有争议、前东家多数并不追究。
该由本人判断，不由工具替他判掉。**这次不动那个决定**，只让中间那条分支能跑。

## 落点为什么选 `依据`

它是 `/job-rank` 输出里**真实存在**、且会到用户眼前的字段：
`export_web_data` 过一道 `plain()` 变成 `skillWhy`，进短名单行的悬浮提示。
实测 2026-08-23：2456 个岗**全部**有 `依据`。
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RANK = (ROOT / "workflows" / "job-rank.md").read_text(encoding="utf-8")
EVAL = (ROOT / "workflows" / "reference"
        / "04-job-evaluation.md").read_text(encoding="utf-8")
APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")


def prompt_spec(text=RANK):
    # The ranking worker cannot follow links. Inspect the inline decision and its payload.
    chunks = re.split(r"(?m)^- ", text)
    section, = [s for s in chunks if "竞业" in s and "rank_breakdown.依据" in s]
    return " ".join(section.replace("*", "").split())


class TheRuleHasSomewhereToRun(unittest.TestCase):
    def test_both_branches_are_inline(self):
        prompt = prompt_spec()
        self.assertRegex(prompt, r"无[^。]*假设值[^。]*(?:不要放|不写|省略|不传)")
        self.assertRegex(prompt, r"(?:真实|明确|确认)[^。]*范围[^。]*原样[^。]*提示")
        self.assertRegex(prompt, r"命中[^。]*rank_breakdown\.依据[^。]*开头[^。]*⚠[^。]*竞业[^。]*范围原文")
        with self.assertRaises(ValueError):
            prompt_spec(RANK.replace("rank_breakdown.依据", "见评估框架"))

    def test_the_landing_field_is_really_in_the_output_spec(self):
        self.assertRegex(RANK, r'"rank_breakdown"\s*:\s*\{[\s\S]{0,700}?"依据"\s*:')
        from tests.test_hard_gate_enumeration_is_complete import gate_table_rows, rank_json_keys
        for gates in (gate_table_rows(), rank_json_keys()):
            self.assertTrue(gates)
            self.assertNotIn("竞业", str(gates))

    def test_no_veto_or_score_change(self):
        prompt = prompt_spec()
        for rule in (r"不(?:扣分|计分)", r"不(?:改|影响)判词", r"不(?:算硬门 FAIL|一票否决)",
                     r"补偿[^。]*(?:失效|争议)", r"(?:本人|用户)[^。]*判断"):
            self.assertRegex(prompt, rule)

    def test_offer_reviews_the_actual_scope(self):
        self.assertIn("/job-offer", prompt_spec())
        offer = (ROOT / "workflows" / "job-offer.md").read_text(encoding="utf-8")
        self.assertRegex(offer, r"竞业限制[^。\n]*签[^。\n]*范围[^。\n]*(?:新东家|公司|雇主)")


class TheFrameworkAdmitsItsSectionIsApplyOnly(unittest.TestCase):
    """规则的正本要说清那一节只有一条路上有，否则两边还会各写各的。"""

    def _rule(self) -> str:
        section, = [s for s in re.split(r"(?m)^#{2,3} ", EVAL)
                    if "竞业" in s and "rank_breakdown.依据" in s]
        return " ".join(section.replace("*", "").split())

    def test_scoring_and_application_destinations_are_distinct(self):
        rule = self._rule()
        self.assertRegex(rule, r"有哪些信息没核实上[^。]*不计分")
        self.assertRegex(rule, r"/job-apply[^。]*输出")
        self.assertRegex(rule, r"/job-rank[^。]*(?:没有|不含)")
        self.assertIn("rank_breakdown.依据", rule)

    def test_only_real_restrictions_generate_an_advisory(self):
        rule = self._rule()
        self.assertRegex(rule, r"不进硬门[^。]*不参与一票否决")
        self.assertRegex(rule, r"无[^。]*假设值[^。]*(?:不要提|省略|忽略)")
        self.assertRegex(rule, r"真实[^。]*命中[^。]*用户[^。]*判断")

    def test_it_is_still_not_a_gate(self):
        """本轮没有动这个决定 —— 动了的话上面几条的理由全要重写。"""
        self.assertIn("竞业限制", str(_not_gates()))

    def test_the_veto_criterion_it_leans_on_still_exists(self):
        """这句话在引用块里跨了两行，中间既有 `> ` 也有折行 —— 拉平会变成
        `…确凿证据 > 时，才配…`，再用单空格拼又变成 `…确凿证据 时，…`。
        中文本来就不带空格，**整句去掉空白和 `**` 再比**最省事。"""
        flat = "".join(EVAL.split()).replace(">", "").replace("*", "")
        self.assertRegex(flat, r"只有[^。]*二值[^。]*确凿证据[^。]*一票否决")


def _not_gates():
    from tests.test_hard_gate_enumeration_is_complete import NOT_GATES
    return NOT_GATES


class TheOtherConsumerIsUnaffected(unittest.TestCase):
    """`/job-apply` 自己读框架与资料，规则在那儿本来就能落地 —— 别顺手改坏它。"""

    def test_apply_reads_the_framework_itself(self):
        self.assertIn("workflows/reference/04-job-evaluation.md", APPLY)

    def test_apply_reads_the_profile_itself(self):
        self.assertIn("profile/candidate.md", APPLY)

    def test_apply_and_rank_use_their_own_output_fields(self):
        field = "有哪些信息没核实上"
        self.assertRegex(APPLY, rf"evaluation\.md[^。]*{field}")
        self.assertRegex(EVAL, rf"(?m)^### {field}.*不计分")
        self.assertIn("rank_breakdown.依据", prompt_spec())


class TheSetupReallyCollectsIt(unittest.TestCase):
    """整条链的起点：`/job-setup` 真的会问这个值。不问，两支都是空转。"""

    def test_confirmed_scope_and_shareholdings_are_separate_questions(self):
        setup = (ROOT / "workflows/job-setup.md").read_text(encoding="utf-8")
        questions = re.split(r"(?m)^\**问[：:]", setup)
        clause, = [s for s in questions if "[YOUR_NON_COMPETE]" in s]
        self.assertIn("竞业限制", clause)
        self.assertRegex(clause, r"跳过[^。]*无[^。]*不要[^。]*假设值")
        self.assertRegex(clause.replace("*", ""), r"竞业[^。]*不是硬门")
        self.assertNotIn("对外持股", clause)
        self.assertTrue(any("对外持股" in s.splitlines()[0] for s in questions if s))


class TheGraduateSectionDoesNotWaveAwayWhatStillApplies(unittest.TestCase):
    """「对外任职 / 持股 / 在营公司」这一条，应届生**同样要问**。

    Step 2 那张背调自查表有五条，而「应届生查的是另外几样」那一节原来写着
    「**上面那五条对他们一条都不适用**」，理由只列了四个
    （没有当前薪资、没有前雇主、没有离职证明、没有离职原因）——
    **五条，四个理由**。漏掉的正是第五条。

    而第五条是**后来补进那张表的**（表里那段说明写着「这一条原来整个不在
    这张表里」）：**计数从四改成了五，这句断言和应届生那张清单都没跟。**

    它对应届生不但成立，还更容易踩：在校创业、被家里人挂成法人或股东、
    代持 —— 工商关联与对外投资是背调报告的标准栏目，企查查一查就有，
    而它是**现在时**，没有「离职证明」可以对。学生身份不豁免这一栏。

    枚举改一处漏一处 —— 同 `documents/` 那六个子目录的三次学费
    （`/job-setup` 只建一个、`/job-reset` 只删五个、预览只报五个）。
    """

    OFFER = (ROOT / "workflows" / "job-offer.md").read_text(encoding="utf-8")

    def _graduate_section(self) -> str:
        from tests._rule_sections import raw_section
        return raw_section(self.OFFER, "学信网", "实习证明", "在校", depth=3)

    def _body(self) -> str:
        """只看正文，不看讲经过的引用块 —— 我为这次修补写的说明里就点了
        「一条都不适用」这句原话，算进去的话断言会被自己的说明喂饱。"""
        return "\n".join(l for l in self._graduate_section().splitlines()
                         if not l.lstrip().startswith(">"))

    def test_the_main_list_still_has_the_equity_item(self):
        """控制用例：那一条还在主表里，否则下面两条在为一条不存在的规则把关。"""
        from tests._rule_sections import raw_section
        main = raw_section(self.OFFER, "离职证明", "个税", "申报", depth=3)
        self.assertLess(self.OFFER.index(main), self.OFFER.index(self._graduate_section()))
        self.assertIn("对外任职", main, "主表里那条「对外任职 / 持股」不见了")

    def test_it_does_not_claim_all_of_them_are_moot(self):
        self.assertNotIn(
            "一条都不适用", self._body(),
            "又宣称主表那几条对应届生「一条都不适用」—— "
            "「对外任职 / 持股 / 在营公司」照样成立，而且在校创业过的最容易踩")

    def test_the_graduate_checklist_covers_it(self):
        b = self._body()
        self.assertRegex(
            b, r"对外任职|持股|在营公司",
            "应届生那张清单里没有「对外任职 / 持股」这一条 —— "
            "被上面那句「不适用」挡掉之后，它在两处都查不到")


if __name__ == "__main__":
    unittest.main()
