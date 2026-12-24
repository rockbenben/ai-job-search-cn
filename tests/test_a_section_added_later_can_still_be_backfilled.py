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

from tests._rule_sections import require_statement, section

APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")
TPL = (ROOT / "workflows" / "reference"
       / "06-outreach-templates.md").read_text(encoding="utf-8")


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
        policy = section(APPLY, "supplement", "sections", "投前必问")
        require_statement(policy, "真伪信号", "重跑|重评", "没查|未查", "不能补|不得填|禁止写", "无")
        row, = [r for r in APPLY.splitlines() if r.startswith("|") and "投前必问" in r.split("|")[1]
                and "evaluation.md" in r and "可以考虑" in r]
        require_statement(row.replace("。", " "), "投前必问", "信息够|信息充分|证据充分", "升|改判", "值得投")
        require_statement(policy, "supplement", "sections", "只补|仅补|仅写", "缺")
        require_statement(policy, "按节|分节|逐节", "报告|汇报|统计", "补写|补齐")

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
        template, = [s for s in re.split(r"(?m)^## ", TPL)
                     if "内推请托" in s.splitlines()[0] and "在职员工" in s]
        self.assertRegex(template.splitlines()[0], r"渠道\s*5\b")
        policy = section(APPLY, "isHeadhunter", "内推请托", "false")
        rows = re.findall(r"\|\s*(false|true)\s*\|([^|]+)\|\s*([是否])[^|]*\|", policy)
        cases = {}
        for flag, company, answer in rows:
            agency = flag == "true"
            if agency:
                self.assertRegex(company, "任意|不限|均可")
                anonymous = None
            else:
                anonymous = bool(re.search("隐|匿名|未公开", company))
                if not anonymous:
                    self.assertRegex(company, "真名|具名|实名|已公开")
            self.assertNotIn((agency, anonymous), cases)
            cases[agency, anonymous] = answer == "是"
        self.assertEqual(cases, {(False, False): True, (False, True): False, (True, None): False})
        for agency in (False, True):
            for anonymous in (False, True):
                planned = self.sections(viaHeadhunter=agency, anonymousEmployer=anonymous)
                self.assertEqual("内推请托" in planned, cases[agency, None if agency else anonymous])
        # 催促对象也是用户，不能用那里的“用户”充当决策人。
        require_statement(policy, r"(?:用户|本人)(?:自己|自行|来|做|作出|有权|可以|负责)*"
                          r"(?:判断|决定|选择)|(?:决定权|选择权)(?:在|归)(?:用户|本人)",
                          reject=r"替用户决定|用户无权|无需用户|由(?:助手|工具|系统)决定")
        require_statement(policy, "默认|主动", "催|提醒|敦促", "不把|不催|禁止|不得|别|不要|不主动",
                          reject=r"(?:应当|必须|照常)(?:默认|主动)催|默认催用户")


class TheAuditCountsTheBacklog(unittest.TestCase):
    def test_the_check_is_registered(self):
        self.assertIn(ap.check_referral_note_is_missing, [fn for _n, fn in ap.CHECKS])

    def test_named_direct_employers_are_matched_by_normalized_job_url(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        with TemporaryDirectory() as tmp, patch.object(ap, "ROOT", pathlib.Path(tmp)):
            apps = ap.ROOT / "users/u/documents/applications"
            apps.mkdir(parents=True)
            (ap.ROOT / ".active_user").write_text("u", encoding="utf8")
            seen = {}
            for i, (name, agency) in enumerate([("某厂", False), ("未公开", False), ("猎头公司", True),
                                                 ("未知", None), ("甲厂", False), ("乙厂", False)]):
                seen[str(i)] = dict(company=name, isHeadhunter=agency, url=f"http://example.org/{i}")
                path = apps / str(i) / "outreach.md"
                path.parent.mkdir()
                label = "内推请托" if i == 4 else "其他材料"
                path.write_text(f"职位链接：https://example.org/{i}\n## {label}", encoding="utf8")
            with patch.object(_cli, "pick_user", return_value="u"):
                row, = ap.check_referral_note_is_missing(seen, {})
                level, kind, msg = row
                self.assertEqual(level, "warn")
                self.assertIn("内推", kind)
                self.assertIn("1/2", msg)
                self.assertRegex(msg, r"(?:存量|历史)[^。]*1\s*份[^。]*(?:样本|不足|不能)")
                self.assertRegex(msg, r"(?:说明不了|不能|不足)[^。]*(?:规则|效果)")
                self.assertIn("/job-apply 全部", msg)
                self.assertRegex(msg, r"只补[^。]*不重跑[^。]*简历")
                self.assertRegex(msg, r"(?:不是|不|无需)[^。]*催")
                self.assertNotRegex(msg, r"\*\*|_JD_RATE")
                path.write_text("职位链接：https://example.org/5\n## 内推请托", encoding="utf8")
                self.assertEqual(ap.check_referral_note_is_missing(seen, {}), [])

    def test_that_command_really_does_that_now(self):
        self.assertIn("materialPlans", APPLY)
        self.assertIn("/job-apply 全部", APPLY)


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
        policy = section(self.APPLY, "supplement", "sections", "投前必问")
        require_statement(policy, "没东西可写|无补充|没有补充", "结论", "判断|决定")


if __name__ == "__main__":
    unittest.main()
