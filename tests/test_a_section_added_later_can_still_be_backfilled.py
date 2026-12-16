"""存量材料只补缺失小节，审计与批量选岗应采用相同的适用范围。"""

import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
from _live import user_or_skip  # noqa: E402
import _cli  # noqa: E402
import audit_pipeline as ap  # noqa: E402
from auto_progress import batch_plan
from build_dashboard import parse_outreach

APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")
TPL = (ROOT / "workflows" / "reference"
       / "06-outreach-templates.md").read_text(encoding="utf-8")
AUDIT = (ROOT / "tools" / "audit_pipeline.py").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*(?:>|#:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


class BackfillPlan(unittest.TestCase):
    def setUp(self):
        self.job = dict(id="one", company="示例", viaHeadhunter=False,
                        verdict="粗筛：可以考虑", evaluated=True, materials={"greeting": "已有"})

    def sections(self, **fields):
        plan = batch_plan([dict(self.job, **fields)], "maybe")
        if not plan:
            return []
        self.assertEqual(plan[0]["action"], "supplement")
        return plan[0]["sections"]

    def test_only_missing_sections_are_returned(self):
        self.assertEqual(self.sections(), ["内推请托", "投前必问", "建议"])
        self.assertEqual(self.sections(hasReferral=True, advice="同上"), ["投前必问"])
        self.assertEqual(self.sections(hasReferral=True, askBefore=["出差？"], advice="同上"), [])
        self.assertEqual(batch_plan([self.job], "strong"), [])
        self.assertEqual(batch_plan([dict(self.job, verdict="值得投")], "all")[0]["sections"],
                         ["内推请托", "建议"])
        self.assertIn("没查过不能补「无」", APPLY)
        self.assertIn("信息够了升「值得投」", APPLY)
        self.assertIn("只补 `sections`", APPLY)
        self.assertIn("另按节报告补写数", APPLY)

    def test_referral_only_for_named_direct_hires(self):
        for fields in (dict(company=""), dict(anonymousEmployer=True),
                       dict(viaHeadhunter=None), dict(viaHeadhunter=True)):
            with self.subTest(fields=fields):
                self.assertNotIn("内推请托", self.sections(**fields))

    def test_referral_needs_a_nonempty_section(self):
        heading = "## 内推请托（场景触发）\n"
        self.assertFalse(parse_outreach(heading + "## 邮件\n内推请托")["hasReferral"])
        self.assertTrue(parse_outreach(heading + "你好")["hasReferral"])

    def test_existing_evaluation_is_reused(self):
        for mode in ("maybe", "all"):
            entry = dict(self.job, materials=None)
            self.assertEqual(batch_plan([entry], mode)[0]["action"], "outreach")
            entry.update(evaluated=False, evaluationSaved=True)
            self.assertEqual(batch_plan([entry], mode)[0]["action"], "outreach")
            entry.update(evaluationSaved=False)
            self.assertEqual(batch_plan([entry], mode)[0]["action"], "evaluate")

    def test_that_claim_is_in_the_template(self):
        self.assertRegex(flat(TPL), r"渠道 5 的对面是\*\*一个在职员工\*\*")
        self.assertIn("### 1.6c 要不要内推请托", APPLY)
        i = APPLY.index("### 1.6c 要不要内推请托")
        self.assertRegex(flat(APPLY[i:i + 900]), r"只对具名直招成立")


class TheAuditCountsTheBacklog(unittest.TestCase):
    def _body(self) -> str:
        """这个函数**到下一个 def 为止**，不是到 `CHECKS = [` 为止。

        切到 `CHECKS` 的话，下一个人在它后面加一条检查，这一段就把别人的函数
        也圈进来了 —— 实测就这么发生：隔天加了一条，「终端里不许有 markdown」
        当场被别人的 docstring 判红。
        """
        i = AUDIT.index("def check_referral_note_is_missing")
        nxt = AUDIT.find("\n\n\ndef ", i)
        end = AUDIT.index("\nCHECKS = [", i)
        return AUDIT[i:min(nxt, end) if nxt > 0 else end]

    def _msg(self) -> str:
        """**渲染出来的那句话**，不是源码。

        f-string 是一段段拼起来的，一个短语常被拆在两个片段里 ——
        拿源码去比会撞在接缝上（写这条时当场撞了两次）。
        """
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        seen, details = ap.load(user_or_skip())
        got = ap.check_referral_note_is_missing(seen, details)
        if not got:
            self.skipTest("这条检查现在不触发 —— 已经补齐了")
        return got[0][2]

    def test_the_check_is_registered(self):
        self.assertIn(ap.check_referral_note_is_missing,
                      [fn for _n, fn in ap.CHECKS])

    def test_it_borrows_the_same_judge(self):
        """具名直招的判法只许有一份 —— 这里读的是同两个字段。"""
        b = self._body()
        self.assertIn("_cli.via_headhunter(e) is not False", b)
        self.assertIn('comp.startswith("某")', b)

    def test_it_matches_by_url_not_by_directory_name(self):
        """目录名是 `<公司>_<岗位>` 且清洗过，拿它去比对不上（本仓库栽过）。

        **两边都要过 `norm_url`。** 只有一边过，`http://` 与 `https://` 就对不上
        —— 而那条链路断掉时这条检查是**静默**的：它一个都匹配不上，于是什么都不报，
        读起来和「已经补齐了」一模一样（变异实测：整条检查哑掉，实测断言只是 skip）。
        """
        b = self._body()
        # 读的是话术里那行 `职位链接：<url>`。判据认**具名解析器**，不认字面量 ——
        # 那条正则 2026-08-27 从 5 份内联合并成了一个 `LINK_LINE`
        # （5 份里已经漂出两种写法，差在冒号前认不认空格）。
        # 认字面量的话，收口成常量这种**正确的**改动会把这条测试弄红。
        self.assertIn("LINK_LINE.search(", b, "没读话术里那行职位链接")
        self.assertEqual(b.count("_cli.norm_url"), 2,
                         "两边（库里那份、话术里那份）都要过归一")

    def test_it_says_the_number_is_legacy(self):
        """规则刚上线，拿存量去说规则灵不灵是错的（同「投前必问」那条）。"""
        b = self._msg()
        self.assertIn("这个数说的是存量", b)
        self.assertIn("说明不了规则灵不灵，跑一批新的才有得比", b)

    def test_it_reports_how_small_the_new_sample_is(self):
        """「之后出的都有」在 n=1 时是句漂亮的空话 —— 要把 n 说出来。"""
        self.assertRegex(flat(self._body()), r"比它晚的 \{have\} 份有 —— 样本这么小")

    def test_it_names_the_backfill_command(self):
        b = self._msg()
        self.assertIn("/job-apply 全部", b)
        self.assertIn("有材料的岗现在会只补这一节", b)

    def test_that_command_really_does_that_now(self):
        """指一条够不着的路是这个仓库刚付过学费的那一类。"""
        self.assertIn("materialPlans", APPLY)
        self.assertIn("`/job-apply 全部`", APPLY)

    def test_it_does_not_nudge_him_to_find_people(self):
        """渠道 5 明写着别把这一节当默认动作催用户。"""
        self.assertRegex(flat(self._body()),
                         r"补的是稿子，不是催你去找人")

    def test_that_ruling_still_stands(self):
        self.assertRegex(flat(APPLY), r"\*\*别把这一节当成默认动作催用户。\*\*")

    def test_it_is_a_warning_not_an_error(self):
        b = self._body()
        self.assertIn('return [("warn", "具名直招的材料里没有内推请托"', b)
        self.assertNotIn('"error"', b)

    def test_it_says_why_it_is_only_a_warning(self):
        b = flat(self._body())
        self.assertRegex(b, r"补不补是\s*用户的判断")

    def test_no_markdown_reaches_the_terminal(self):
        """这句话直接进终端 —— `**` 会连着星号一起显示。

        **窗口要收到那条 `return` 本身，不能切到 `_body()` 的末尾。**
        `_body()` 按「下一个 `def`」收边（它的说明里记着为什么），
        可**模块级常量不是 `def`**：2026-08-25 在这个函数后面加了三个
        `_JD_RATE_*` 常量，它们的 `#:` 注释里有 `**`，这一条当场判红 ——
        而那是代码注释，不是给用户看的字。同一课的第二种漏法。
        """
        b = self._body()
        i = b.index('return [("warn"')
        j = b.index(')]', i) + 2
        self.assertNotIn("**", b[i:j])

    def test_that_window_really_ends_at_the_return(self):
        """对照用例：切出来的那截不含它后面的模块级常量。"""
        b = self._body()
        i = b.index('return [("warn"')
        j = b.index(')]', i) + 2
        self.assertTrue(b[i:j].rstrip().endswith(')]'))
        self.assertNotIn("_JD_RATE", b[i:j])


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：那批真的缺，而且缺的那批真的都比规则早。"""

    def _run(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        user = user_or_skip()
        seen, details = ap.load(user)
        return ap.check_referral_note_is_missing(seen, details)

    def test_it_fires_today(self):
        """**修完之后这条会 skip。** 那时把上面的实测数更新掉，别删了它。"""
        got = self._run()
        if not got:
            self.skipTest("已经补齐了 —— 好事")
        self.assertEqual(got[0][0], "warn")

    def test_it_names_the_two_numbers(self):
        got = self._run()
        if not got:
            self.skipTest("已经补齐了")
        self.assertRegex(got[0][2], r"\d+/\d+ 份")

    def test_the_missing_ones_predate_the_rule(self):
        """现算：确认提取出的最新一份日期格式有效。"""
        got = self._run()
        if not got:
            self.skipTest("已经补齐了")
        m = re.search(r"最新一份 (20\d\d-\d\d-\d\d)", got[0][2])
        if not m:
            self.skipTest("那批读不出日期")
        self.assertRegex(m.group(1), r"^\d{4}-\d{2}-\d{2}$")

    def test_the_matcher_really_matches(self):
        """**「正确地沉默」和「坏掉了」要分得开。**

        这条检查一个都匹配不上时什么也不报 —— 和「已经补齐了」长得一样，
        上面几条实测断言只会 skip。所以这里在测试这边**独立数一遍**，
        跟它报出来的那个总数对账：对不上就是匹配器断了。
        """
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        user = user_or_skip()
        seen, details = ap.load(user)
        named = {
            _cli.norm_url(e["url"]) for e in seen.values()
            if isinstance(e, dict) and e.get("url")
            and _cli.via_headhunter(e) is False
            and str(e.get("company") or "").strip()
            and not str(e.get("company")).startswith("某")
            and "未公开" not in str(e.get("company"))
        }
        apps = ROOT / "users" / user / "documents" / "applications"
        if not apps.is_dir():
            self.skipTest("还没有材料")
        mine = 0
        for f in apps.glob("*/outreach.md"):
            m = re.search(r"职位链接\s*[：:]\s*(\S+)",
                          f.read_text(encoding="utf-8", errors="replace"))
            if m and _cli.norm_url(m.group(1)) in named:
                mine += 1
        if mine < 5:
            self.skipTest(f"具名直招的材料只有 {mine} 份 —— 对不出账")
        got = ap.check_referral_note_is_missing(seen, details)
        if not got:
            self.fail(f"独立数出 {mine} 份具名直招的材料，而这条检查一份都没报 —— "
                      f"要么全补齐了（那 miss 该为 0、检查本来就不该有话说），"
                      f"要么匹配器断了。两者读起来一样，所以这里判失败。")
        n = int(re.search(r"\d+/(\d+) 份", got[0][2]).group(1))
        self.assertEqual(n, mine, "报出来的总数和独立数的对不上 —— 匹配器变了")

    def test_the_whole_audit_still_has_no_errors(self):
        user = user_or_skip()
        seen, details = ap.load(user)
        ap._USER[:] = [user]
        bad = [(k, m[:50]) for _n, fn in ap.CHECKS
               for lvl, k, m in fn(seen, details) if lvl == "error"]
        self.assertEqual(bad, [], f"有 error：{bad}")


class TheTableDoesNotRestateTheRule(unittest.TestCase):
    """补写表里那一格只说「见 04」，不复述判据。

    ## 实测出来的分叉

    04 的「建议」那一节写的是「**没东西可写时**写「同上」」；
    而补写表那一格曾写成「**条件已在结论里的**写「同上」」——
    后者只是前者的一种情形（条件已经说过了，所以没东西可补），
    读起来却像另一条规则。

    差别不是措辞。2026-08-30 照窄的那条量：还能发、且只缺「建议」的 44 份里，
    **只有 7 份**的结论真带着条件（「但钱这一关先过不了」这种），
    其余 37 份的结论是分析散文。**同一批文件，按 04 是「补得了」，
    按那一格是「补不了」。**

    ## 顺带钉住「为什么没有机械修法」

    「没东西可写」是个**判断**：工具看得出这一节缺了，看不出「还有没有东西
    可写」。硬补一句「同上」，在那 37 份上就是指向一个不存在的条件 ——
    和「事后补一个『无』等于谎报查过一次」同类，只是轻一点。
    这条理由不写下来，下一个人扫见「44 份只缺建议」就会去写那个脚本。
    """

    APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")

    def _cell(self) -> str:
        for ln in self.APPLY.splitlines():
            if ln.strip().startswith("| 建议（"):
                return ln
        raise AssertionError("补写表里没有「建议」那一行了")

    def test_the_cell_points_at_the_spec(self):
        self.assertIn("04", self._cell(), "那一格没指向判据的正本")

    def test_the_cell_does_not_narrow_it(self):
        self.assertNotIn("条件已在结论里", self._cell(),
                         "又把 04 的规矩复述窄了 —— 按它量，44 份里只有 7 份补得了")

    def test_judgment_stays_with_the_reader(self):
        self.assertIn("「没东西可写」要读结论后判断", self.APPLY)


if __name__ == "__main__":
    unittest.main()
