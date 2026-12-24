"""自动衔接抓取、评分和材料准备。站内投递有独立授权。"""
import sys
import io
from contextlib import redirect_stderr

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WF = ROOT / "workflows"
sys.path.insert(0, str(ROOT / "tools"))
import auto_progress as auto
import submission
import _cli
from export_web_data import batch_plan


def wf(name: str) -> str:
    return (WF / f"{name}.md").read_text(encoding="utf-8")


def verdict_tables(text):
    tables = re.findall(r"(?m)(?:^\|.*\|[ \t]*\n)+", text)
    routes = []
    for table in tables:
        if not all(key in table for key in ("强匹配", "可以考虑", "不建议")):
            continue
        rows = {}
        for line in table.splitlines()[2:]:
            verdict, action = line.strip("|").split("|", 1)
            for name in verdict.strip(" *").split("/"):
                rows[name.strip()] = action.replace("*", "")
        routes.append(rows)
    return routes


class ApplyDoesNotReAskWhatTheUserAlreadyAnswered(unittest.TestCase):
    def test_single_and_batch_agree_on_who_gets_materials(self):
        batch, single = verdict_tables(wf("job-apply"))
        for name in _cli.VERDICTS[:4]:
            with self.subTest(name=name):
                self.assertRegex(single[name], "不问|无需确认|无需询问")
                for action in (single[name], batch[name]):
                    if name == "不建议":
                        self.assertIn("evaluation.md", action)
                        self.assertRegex(action, "停在|不出材料|仅评估")
                    else:
                        self.assertRegex(action, r"^(?:\s*)(?:直接|继续|往下|出|起草)")
                        self.assertRegex(action, "起草|出开场白")
                        self.assertNotRegex(action, "是否.*起草|还要出材料吗|等待用户确认")
                if name == "可以考虑":
                    self.assertIn("投前必问", single[name])
                    self.assertIn("投前必问", batch[name])
        for name in ("跳过", "硬性条件没过"):
            self.assertEqual(batch[name], batch["不建议"])


class ResumeTailoringIsItsOwnCommand(unittest.TestCase):
    def test_batch_outputs_exclude_resume_email_and_form(self):
        text = wf("job-apply")
        self.assertRegex(text, r"批量[^。\n]*深评[^。\n]*开场白[^\n]*不出简历[^\n]*不出邮件[^\n]*不出网申")
        self.assertNotRegex(text, r"批量[^。\n]*深评[^。\n]*开场白\s*[+、]\s*定制简历")

    def test_apply_skips_the_step_owned_by_cv(self):
        text = wf("job-apply")
        self.assertRegex(text, r"/job-apply[^。\n]*第\s*4\s*步[^。]*第\s*6\s*步")
        self.assertRegex(text, r"(?m)^## 第\s*5\s*步.*?/job-cv.*?/job-apply.*?不执行")
        cv = wf("job-cv")
        for body in (cv, text):
            self.assertIn("resume/main.pdf", body)
        self.assertRegex(cv, r"默认[^。]*主简历")
        self.assertRegex(cv, r"/job-apply[^。]*不自动生成定制简历")
        self.assertRegex(cv, r"第\s*5\s*步")

    def test_the_cv_command_is_in_the_index(self):
        t = (ROOT / "workflows" / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("`/job-cv <公司>`", t)

    def test_light_tailoring_has_the_one_page_constraint(self):
        """溢页教训钉在 5b（唯一权威的定制纪律）里：优势段写长，1 页版式必炸。"""
        self.assertRegex(wf("job-apply"), r"个人优势[^。\n]*(?:不得长于|不超过|不能长于|≤)[^。\n]*原[版文][^。\n]*行")

    def test_the_onboarding_docs_do_not_promise_tailored_resumes(self):
        """`SETUP.md` / `README.md` 也不许说 `/job-apply` 出定制简历。

        上面几条盯的是 `job-apply.md` / `job-cv.md` / `job-auto.md` / `AGENTS.md`
        —— **新用户真正照着做的那两份反而没人管**。
        2026-08-21 通读时抓到 `SETUP.md` 第 445 行还写着
        「起草三渠道投递话术……**与定制中文简历**」，停在 2026-08-12 裁定之前。

        判据只看 `/job-apply` 的流程说明那一段，不管别处提「定制简历」
        （两份文档都要能正常介绍 `/job-cv`）。
        """
        setup = (ROOT / "SETUP.md").read_text(encoding="utf-8")
        from tests._rule_sections import section
        seg = section(setup, "/job-apply", "主简历", "/job-cv", "网申自评", "公共邮箱", depth=2)
        self.assertNotIn(
            "与定制中文简历", seg,
            "SETUP 的 /job-apply 流程里还说它出定制简历 —— "
            "2026-08-12 已裁定：apply 发主简历，定制归 /job-cv")
        self.assertRegex(
            seg, r"主简历.{0,12}不.{0,4}定制.{0,22}/job-cv",
            "SETUP 的 /job-apply 流程没说清简历不定制")

    def test_auto_does_not_promise_resumes(self):
        t = wf("job-auto")
        self.assertRegex(t, r"定制简历[^。\n]*(?:不进|不含在|不纳入|不属于)批量[^。\n]*/job-cv")
        self.assertNotRegex(t, r"批量(?:自动)?(?:生成|包含|输出)[^。\n]*定制简历|三样一次备齐")


class ConsiderTierHasAOneShotCommand(unittest.TestCase):
    """「可以考虑」档要不要出材料是真选择——但答案该一条命令给完，不是逐岗问 N 遍。"""

    def test_the_command_exists_in_the_workflow(self):
        t = wf("job-apply")
        self.assertIn("`/job-apply 可以考虑`", t)
        self.assertRegex(t, r"可以考虑[^。\n]*全部[^。\n]*(?:不再|无需|不必)逐岗(?:询)?问")
        jobs = [dict(id=v, verdict=v) for v in _cli.VERDICTS]
        self.assertEqual([r["id"] for r in batch_plan(jobs, "maybe")], ["可以考虑"])

    def test_the_command_is_in_the_index(self):
        """工作流索引是面板帮助的正文——命令不进索引，用户就不知道能这么敲。
        （索引表正本现在在 workflows/INDEX.md，2026-09-29 起。）"""
        t = (ROOT / "workflows" / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("`/job-apply 可以考虑`", t)

    def test_batch_default_has_no_silent_cap(self):
        jobs = [dict(id=str(n), score=n, verdict="值得投") for n in range(101)]
        for mode in ("strong", "all"):
            with self.subTest(mode=mode):
                self.assertEqual(len(batch_plan(jobs, mode)), len(jobs))
                self.assertEqual([r["id"] for r in batch_plan(jobs, mode, top=2)], ["100", "99"])
        t = wf("job-apply")
        self.assertRegex(t, r"(?:缺省|默认|不给 N)[^。\n]*不限量")
        self.assertNotRegex(t, r"(?:缺省|默认)\s*(?:取|上限|限量)?\s*\d+\s*(?:个岗|条|$)|`N` 缺省 \d+")
        self.assertRegex(t, r"(?:开跑|开始|执行)前[^。\n]*(?:报数|报告数量|告知数量)")

    def test_one_command_covers_everything_worth_preparing(self):
        """「除了不投的都准备好」必须是一条命令，不是「先 auto 再 可以考虑」两条。

        用户 2026-08-12 原话：「有没有一个命令，可以让除了 不投的都用apply来准备命令」。
        在此之前 `/job-auto` 停在「值得投」、「可以考虑」要另敲一次——
        要备齐得敲两条，还得先知道判词分几档。
        """
        t = wf("job-apply")
        self.assertIn("`/job-apply 全部`", t, "job-apply 里没有「全部」这个入口")
        self.assertIn("除了不投的", t, "没写出用户会用的说法")
        jobs = [dict(id=v, verdict=v) for v in _cli.VERDICTS]
        self.assertEqual([r["id"] for r in batch_plan(jobs, "all")], list(_cli.VERDICTS[:3]))
        self.assertTrue(any(all(v in line for v in _cli.VERDICTS[:3])
                            and re.search("只保留|仅选|只选|仅保留", line)
                            for line in t.splitlines()))
        idx = (ROOT / "workflows" / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("`/job-apply 全部`", idx,
                      "命令不进工作流索引，面板帮助里就看不到，用户不知道能这么敲")

    def test_already_evaluated_ones_are_not_locked_out(self):
        jobs = [dict(id="new", verdict="可以考虑")]
        for field in ("evaluated", "evaluationSaved"):
            for mode in ("maybe", "all"):
                with self.subTest(field=field, mode=mode):
                    saved = dict(jobs[0], id="saved", **{field: True})
                    plan = batch_plan([*jobs, saved], mode)
                    self.assertEqual([(r["id"], r["action"]) for r in plan],
                                     [("new", "evaluate"), ("saved", "outreach")])
        self.assertRegex(wf("job-apply"), r"outreach[^。\n]*evaluation\.md[^。\n]*开场白")


class AutoWrapUpSettlesTheBooks(unittest.TestCase):
    """auto 收尾必须补账再刷面板。实测漏过：出完 20 份深评没跑 writeback，
    面板排序读的还是粗筛旧账，靠导出脚本的警告才发现。"""

    def test_writeback_is_in_the_wrap_up(self):
        t = wf("job-auto")
        self.assertIn("tools/writeback.py --apply", t)
        self.assertRegex(t, r"(?s)(?:无条件|必跑|始终)[^\n]*\n\s*python tools/writeback\.py --apply"
                            r".*?tools/archive\.py --apply.*?export_web_data\.py")


class SetupDoesNotTeachTheRedundantStep(unittest.TestCase):
    """`/job-setup` 的收尾不许教「搜完再跑 /job-rank」—— 那一步早就自动了。

    `/job-scrape` 的 Step 5.5 写着「报完覆盖情况就接着跑 `/job-rank --auto`，
    默认开着，`--no-rank` 才关」。所以让用户搜完再敲一次 rank 是**空转**。

    AGENTS.md 已经为这件事立过规矩：「接缝焊死之后，教程里那一步也要跟着删 ——
    多教一步的代价不是多敲一次，是让人以为不敲就会漏东西。」
    README 当时改了，**而新用户真正读到的那句话在 `/job-setup` 的收尾里**，
    它一直留着（2026-08-21 通读时发现）。

    判据只管**收尾那一段**：全文别处提 `/job-rank` 是正常的
    （能力分工、`--section` 说明都会提）。
    """

    def test_the_closing_summary_does_not_chain_rank_after_scrape(self):
        t = wf("job-setup")
        from tests._rule_sections import setup_handoff
        seg = t[t.index(setup_handoff(t)):]
        self.assertNotRegex(seg, r"/job-rank\b")
        for bad in ("搜完跑 `/job-rank`", "搜完再跑 `/job-rank`",
                    "然后跑 `/job-rank`", "接着跑 `/job-rank`"):
            self.assertNotIn(
                bad, seg,
                f"收尾里写着「{bad}」—— 而 /job-scrape 抓完自动接 rank，"
                "多教这一步会让人以为不敲就会漏东西")

    def test_no_shipped_doc_chains_rank_after_scrape(self):
        """全仓任何一份 shipped markdown 都不许把 scrape → rank 画成箭头链。

        判据只抓**箭头链**（`/job-scrape` → `/job-rank`），不抓并列枚举 ——
        「主线那一行的命令：`/job-setup`、`/job-scrape`、`/job-rank`、…」是清单，
        「中间三段也可以单独敲」是实话，都合法。箭头才是在教顺序。

        2026-08-21 实测：改完 README 与 `/job-setup` 的收尾之后，
        **`SETUP.md:53` 还留着一条**（「只装 ①，跑 `/job-setup` → `/job-scrape`
        → `/job-rank`」）。**同一条规则的第三个落点** —— 前两处改了，
        没人回头扫一遍其余的。
        """
        import re
        import subprocess

        out = subprocess.run(["git", "ls-files", "*.md"], cwd=ROOT,
                             capture_output=True, text=True, encoding="utf-8")
        if out.returncode != 0:
            self.skipTest("跑不了 git ls-files")
        pat = re.compile(r"job-scrape[^\n]{0,20}(?:→|->)[^\n]{0,12}/?job-rank")
        bad = []
        for f in out.stdout.split():
            for n, ln in enumerate(
                    (ROOT / f).read_text(encoding="utf-8").splitlines(), 1):
                # 讲这条规则本身的行放过（AGENTS.md 引用了反例）
                if "别把这条脊梁" in ln or "一度写" in ln or "空转" in ln:
                    continue
                if pat.search(ln):
                    bad.append(f"{f}:{n}")
        self.assertEqual(
            bad, [],
            "这些地方把 scrape → rank 画成了箭头链，而 /job-scrape 抓完自动接 rank —— "
            "多教一步会让人以为不敲就会漏东西：" + " · ".join(bad))

    def test_scrape_really_does_auto_rank(self):
        """控制用例：那一步确实是自动的，否则本判据拦的是不存在的规则。"""
        self.assertRegex(wf("job-scrape"), r"(?:接着跑|自动执行|自动运行|自动接)[^。\n]*/job-rank --auto")


class BatchDoesNotSpendOnDeadPostings(unittest.TestCase):
    def test_expired_is_excluded_in_every_mode(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        from export_web_data import BATCH_MODES, batch_plan
        for mode in BATCH_MODES:
            job = dict(id="one", verdict="可以考虑" if mode == "maybe" else "值得投", restale="翻档")
            with self.subTest(mode=mode):
                self.assertTrue(batch_plan([job], mode))
                self.assertFalse(batch_plan([dict(job, expired=True)], mode))


class GmailSyncAppliesCertainEvidenceAndStagesTheRest(unittest.TestCase):
    def test_direct_requires_a_unique_certain_match_and_never_accepts_offers(self):
        import itertools
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import gmail_sync
        for signal, unique, certain, ambiguous in itertools.product(
                ("interview", "reject", "offer"), (False, True), (False, True), (False, True)):
            with self.subTest(signal=signal, unique=unique, certain=certain, ambiguous=ambiguous):
                msg = dict(id="abc123", signal=signal, index=1, version="v1",
                           unique=unique, certain=certain)
                record = dict(index=1, version="v1", status="applied", ambiguous=ambiguous)
                row, = gmail_sync.review([msg], [record], [])
                direct = signal != "offer" and unique and certain and not ambiguous
                self.assertEqual(row["action"], "direct" if direct else "confirm")
                self.assertEqual(gmail_sync.review([msg], [record], [msg["id"]]), [])
                stale, = gmail_sync.review([dict(msg, version="old")], [record], [])
                self.assertEqual((stale["action"], stale["target"]), ("conflict", None))

    def test_approval_rule_is_scoped_to_uncertain_changes(self):
        from tests._rule_sections import section
        text = wf("job-gmail-sync")
        tiers = section(text, "direct", "confirm", "conflict", "offer", "匹配")
        self.assertRegex(tiers, r"直接写回[^。]*匹配.{0,5}唯一[^。]*信号.{0,5}(?:确凿|明确)")
        self.assertRegex(tiers, r"offer.{0,10}(?:永远|一律|必须|只).{0,12}确认")
        self.assertRegex(tiers, r"confirm.{0,12}(?:批准|确认)")
        rules = section(text, "hired", "offer declined", "邮件 ID", "获批|批准")
        self.assertRegex(rules, r"确认.{0,12}(?:获批|批准)前.{0,8}不.{0,4}写")
        self.assertNotRegex(rules, r"(?:批准|确认)[^。]{0,16}前[^。]{0,12}(?:什么都|所有|一律|全部).{0,5}不.{0,4}写")

    def test_it_refreshes_the_panel_after_writing(self):
        t = wf("job-gmail-sync")
        self.assertIn("export_web_data.py", t, "写回后不刷新面板，同步像没生效")


class EveryStateWriterRefreshesThePanel(unittest.TestCase):
    """写了 seen_jobs / 台账却不刷新 data.json，面板就在撒谎——展示的是写之前的状态。

    **名单从 README 那句承诺里现取，不写死。** 这里原来钉着四个名字，而
    `README.md`（和 `SETUP.md`）那一行承诺的是**七个**——
    `/job-rank`、`/job-outcome`、`/job-gmail-sync`、`/job-user`、`/job-cv`、
    `/job-reset`、`/job-scrape --no-rank`。差的那三个当时恰好都做对了，所以没人
    发现；可它们**没有被任何检查盯着**：哪天谁把 `job-user.md` 的收尾重导删了，
    README 照旧承诺，测试照旧全绿，而下一个切用户的人会看到上一个人的投递记录。

    `job-auto` 不在那句承诺里，但它确实也写状态，所以另外补上。
    """

    #: README 里承诺「收尾刷新面板数据」的那几条 —— 判据跟着承诺走
    PROMISE = "收尾刷新面板数据"
    EXTRA = ["job-auto"]

    @classmethod
    def _promised(cls, doc: str = "README.md") -> list:
        text = (ROOT / doc).read_text(encoding="utf-8")
        # README 用段落，SETUP 用用途表；两者只取刷新说明对应的命令。
        marker = re.compile(r"收尾刷新面板数据|完成后刷新总览数据")
        line = next((ln for ln in text.splitlines() if marker.search(ln)), "")
        if line.lstrip().startswith("|"):
            head = line.split("|")[1]
        else:
            head = marker.split(line)[0]
        seg = head.rsplit("以及", 1)[-1]
        return sorted(set(re.findall(r"/(job-[a-z-]+)", seg)))

    def test_the_promise_is_still_there(self):
        """控制用例：承诺那句话没了，下面那条就成了空跑。"""
        got = self._promised()
        self.assertGreaterEqual(
            len(got), 5,
            f"README 里「{self.PROMISE}」那句话没找到或形状变了（只解析出 {got}）——"
            "判据失去依据，回去看那一行")

    def test_setup_promises_the_same_list(self):
        """`SETUP.md` 抄了同一句承诺。**两份必须一致**，否则读哪一份取决于运气。

        判据只认 `README.md` 那一份（上面那条测试就是照它跑的）。SETUP 那份如果
        少一个命令名，读 SETUP 的人以为切用户不重导；多一个，测试不会去查它。
        两种都是「文档说了、没人管」。
        """
        a, b = self._promised("README.md"), self._promised("SETUP.md")
        self.assertEqual(
            a, b,
            "README 与 SETUP 承诺的收尾刷新命令对不上：\n"
            f"  README: {a}\n  SETUP:  {b}")

    def test_each_writer_ends_with_an_export(self):
        for name in self._promised() + self.EXTRA:
            with self.subTest(cmd=name):
                self.assertIn("export_web_data", wf(name),
                              f"{name} 写完状态不刷新面板，而 README 承诺了它会")

    def test_user_switch_reexports(self):
        """切换用户不重导，面板端出的是**上一个人**的投递记录——命名空间隔离的仓库里，
        这不是数据过时，是把别人的求职数据给了错的人。"""
        t = wf("job-user")
        self.assertIn("export_web_data.py", t, "切换用户后没有重导面板数据")
        self.assertIn("上一个人", t, "没写清为什么必须重导——下次会被当成可省略的收尾")


class WorkflowHandoff(unittest.TestCase):
    def test_automatic_route_and_separate_submission(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"/job-scrape[^\n]*/job-rank[^\n]*/job-apply")
        self.assertRegex(text, r"/job-auto\s+--submit\s+\S+\s+--limit\s+\S+")
        self.assertRegex(text, r"验证码[^。\n]*(?:本人|亲手|用户)")
        self.assertRegex(text, r"默认[^。\n]*(?:自己|手动|本人|用户|要人)[^。\n]*(?:发|投)")

    def test_submission_requires_a_specific_batch(self):
        valid = ["--begin", "--site", "猎聘", "--user", "demo", "--limit", "2"]
        for args in ([], valid[:3] + valid[5:], valid[:1] + valid[3:], valid[:-2],
                     valid[:-1] + ["0"], valid[:-1] + ["-1"], valid + ["--preview"]):
            with self.subTest(args=args):
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                    submission.parse_args(args)
                self.assertEqual(exc.exception.code, 2)
        self.assertEqual(submission.parse_args(valid).limit, 2)
        self.assertFalse(submission.parse_args(["--preview", "--site", "猎聘"]).begin)

    def test_the_panel_no_longer_teaches_the_manual_handoff(self):
        """scrape 已自动接评分，面板的下一步还教「抓完接着 /job-rank 打分」，
        等于把焊死的接缝重新说成断的。"""
        src = (ROOT / "tools" / "build_dashboard.py").read_text(encoding="utf-8")
        self.assertNotIn("抓完接着 /job-rank 打分", src)
        self.assertIn("抓完会自动评分", src)

    def test_scrape_title_says_what_it_now_does(self):
        """标题是 `/` 菜单里的第一行说明。行为改成「抓完自动评」而标题还写
        「和抓过的自动去重」，用户会以为抓完还得自己评。"""
        h1 = wf("job-scrape").splitlines()[0]
        self.assertIn("自动评分", h1, f"标题没跟上新行为：{h1}")



class MaterialsFollowScoresWithoutAGate(unittest.TestCase):
    def test_rank_hands_off_to_apply_and_allows_opt_out(self):
        rank = wf("job-rank")
        self.assertRegex(rank, r"(?s)(?:自动|直接)[^。]*出材料[^。]*/job-apply")
        self.assertIn("--no-apply", rank)
        self.assertRegex(wf("job-auto"), r"/job-rank\s+--auto\s+--no-apply")

    def test_default_plan_prepares_all_eligible_jobs_without_a_selection(self):
        jobs = [dict(id="A", verdict="值得投"), dict(id="B", verdict="强匹配"),
                dict(id="C", verdict="值得投", applied=True), dict(id="D", verdict="跳过")]
        state = auto.progress(jobs)
        search = auto.round_progress([], {}, [])
        self.assertEqual(auto.next_step(state, search, no_scrape=True)["action"], "review_materials")
        plan = auto.next_step(state, search, no_scrape=True, materials=True)
        self.assertEqual(plan["action"], "prepare")
        self.assertEqual(plan["batch"], ["A", "B"])

    def test_rank_only_skips_preparation(self):
        state = auto.progress([dict(id="A", verdict="值得投")])
        plan = auto.next_step(state, auto.round_progress([], {}, []), no_scrape=True, rank_only=True)
        self.assertEqual((plan["action"], plan["batch"]), ("finish", []))

if __name__ == "__main__":
    unittest.main()


class WritersRefreshThePanel(unittest.TestCase):
    """会写盘的命令，收尾都要刷新面板。

    2026-08-13 全面检查命令逻辑时扫出两个漏的：

      `/job-scrape --no-rank` —— 默认那条路靠**转手给 `/job-rank`** 间接刷新，
          而加上 `--no-rank` 转手就没了，刷新跟着一起没。
          **搭在别人身上的收尾，别人不在时就不存在。**
      `/job-reset` —— 清完盘不清屏，总览页还显示着刚被清掉的岗。

    不刷的后果不是「数字旧一点」：用户看到的是跑之前的状态，
    会以为命令没生效，然后再跑一遍。
    """

    #: 只改个人资料、不动职位库的可以不刷。
    #:
    #: 后两条是 2026-09-02 换成推导之后露出来的**假阳性**，逐条核过才放行 ——
    #: 判据不是「看着像」，是**面板到底读不读它写的那个东西**。
    NO_PANEL = {"job-html-report": "只读投递记录，写独立的离线报告",
                "job-setup": "只写 profile/，不产生任何上面板的东西",
                "job-expand": "只往 profile/ 里补经历",
                "job-notion-sync": "它写的是 Notion，不是仓库。正文「永远只有一个"
                                   "方向」那条明写「绝不回流到 seen_jobs.json、"
                                   "投递记录或任何仓库文件……读仓库状态、写目标端」",
                "job-offer": "只往投递记录那一行的 `notes` 里写一句答复期，"
                             "而 `notes` 这一列导出器不读（`export_web_data` 与 "
                             "`build_dashboard` 里都查不到它）—— 面板上没有一处会变"}

    def test_every_writer_refreshes(self):
        bad = []
        for n in self._writers():
            if n in self.NO_PANEL:
                continue
            body = "\n".join(
                l for l in (ROOT / "workflows" / f"{n}.md")
                .read_text(encoding="utf-8").splitlines()
                if not l.lstrip().startswith(">"))
            if "export_web_data" not in body:
                bad.append(f"{n}：写了面板读的数据却不刷面板")
        self.assertEqual(bad, [], "\n  ".join(bad))

    #: 面板直接读的那几份盘上数据。
    PANEL_DATA = ("seen_jobs.json", "job_search_tracker.csv", "job-outcome.md",
                  "resume_refresh.json", "documents/applications")

    def _writers(self) -> list:
        """**从正文推导，不写死名单。**

        判据：非引用正文里有**同一行**既点名面板数据、又带写动作。
        行级是必须的 —— 文件级会把只读它们的命令一起框进来
        （`job-notion-sync` 明写「那两个仓库文件对它来说是只读的」、
        `job-setup` 读归档做校准），实测各误报一次。
        """
        verb = re.compile(r"(写回|写入|写进|更新|追加|落盘|记一笔|覆盖|删掉|清空)")
        # 第二半：**调用了会写面板数据的工具**也算。
        # 只按文件名匹配会漏掉一整类 —— `/job-refresh` 从不点
        # `resume_refresh.json` 的名，它敲的是 `resume_refresh.py --done`。
        # 变异当场照出来：撤掉它的刷新那一步，上面那条**照样绿**。
        # 工具那半也推导，不手写：源码里既碰面板数据、又有落盘动作的就算。
        writers_tool = set()
        for t in sorted((ROOT / "tools").glob("*.py")):
            src = t.read_text(encoding="utf-8", errors="replace")
            if (any(p in src for p in self.PANEL_DATA + ("set_resume_refreshed",))
                    and re.search(r"(write_text|atomic_write|set_status|"
                                  r"set_resume_refreshed\()", src)):
                writers_tool.add(t.stem)
        out = []
        for wf in sorted((ROOT / "workflows").glob("job-*.md")):
            body = [l for l in wf.read_text(encoding="utf-8").splitlines()
                    if not l.lstrip().startswith(">")]
            joined = "\n".join(body)
            by_line = any(any(p in l for p in self.PANEL_DATA) and verb.search(l)
                          for l in body)
            by_tool = any(f"tools/{t}.py" in joined for t in writers_tool)
            if by_line or by_tool:
                out.append(wf.stem)
        return out

    def test_the_writer_scan_sees_something(self):
        """控制用例：推导得出几条，否则上面那条对着空气跑。"""
        got = self._writers()
        self.assertGreaterEqual(len(got), 5, f"只推导出 {got} —— 判据八成失效了")

    def test_exemptions_are_justified(self):
        for n, why in self.NO_PANEL.items():
            with self.subTest(cmd=n):
                self.assertGreater(len(why), 8)
                self.assertTrue((ROOT / "workflows" / f"{n}.md").is_file())


class EveryJdReaderRestatesTheTrustBoundary(unittest.TestCase):
    """读 JD 的命令，都要自己写清「JD 是不可信数据」。

    `AGENTS.md` 有全局安全铁律，但**光靠全局一条不够**：这些流程文件是被
    单独读取执行的（入口壳只说「读取并严格执行 workflows/这条的工作流」），
    一条只写在总纲里的规则，执行到具体命令时不一定在上下文里。

    2026-08-13 全面检查命令逻辑时扫出三条漏了：`/job-rank`（**一轮读上百份 JD、
    批量跑、人不在场看**）、`/job-upskill`、`/job-offer`（offer 邮件同属外部输入）。
    而 `/job-apply`、`/job-scrape`、`/job-auto` 都写了——同一条规则，覆盖一半。
    """

    #: 会把外部文本读进来的命令。
    #:
    #: ⚠️ **手工名单会烂。** 2026-08-21 实测：`job-outcome` 与 `job-setup` 都读归档里的
    #: `posting.md`，却从没被加进这张表——而它们的用法恰恰是后果最重的两种
    #: （一条拿它写**发给雇主**的跟进话术，一条拿它写**用户的永久档案**）。
    #: 上面那句「加新的读 JD/邮件的命令就往这里加」是一道**人工步骤**，它被漏掉了。
    #:
    #: 所以下面多了一条 `test_the_list_covers_every_posting_reader`：
    #: **凡是提到 `posting.md` 的工作流都必须在这张表里**——名单还是手工的
    #: （有些命令读的是邮件不是 JD，推导不出来），但**漏加会当场红**。
    JD_READERS = ["job-scrape", "job-rank", "job-apply", "job-cv", "job-auto",
                  "job-upskill", "job-resume", "job-interview", "job-offer",
                  "job-outcome", "job-setup",
                  # `/job-expand` 不读 `posting.md`，所以下面那条推导抓不到它 ——
                  # 但它**抓用户主页、抓外部链接、上网搜**，再把结果写进
                  # `profile/candidate.md`。按那条推导自己写的原则
                  # 「规则跟着**内容**走，不跟着**时机**走」，它该在名单里。
                  # 2026-08-21 通读时它是唯一一条读外部内容却没写边界的命令。
                  "job-expand",
                  # `/job-notion-sync` Step 5.2 **用网页抓取能力取那个职位链接**，
                  # 把摘要写进 Notion 页面 —— 读的正是同一份不可信内容。
                  # 下面按 `posting.md` 的推导抓不到它：它读的是**活链接**，
                  # 归档那份不经它手。2026-09-01 通读时发现，此前整条漏掉。
                  # 它还是唯一一条**既读 JD、又能往外部服务写入**的命令。
                  "job-notion-sync"]

    def test_each_one_says_it(self):
        import re as _re
        bad = []
        for n in self.JD_READERS:
            f = ROOT / "workflows" / f"{n}.md"
            if not f.is_file():
                bad.append(f"{n}：工作流文件不存在"); continue
            if not _re.search(r"不可信|绝不执行 JD|JD 里嵌入的指令|信任边界",
                              f.read_text(encoding="utf-8")):
                bad.append(f"{n}：没写「JD 是不可信数据」")
        self.assertEqual(bad, [],
                         "这些命令会读外部文本却没复述信任边界：\n  " + "\n  ".join(bad))

    def test_the_list_covers_every_posting_reader(self):
        """归档里的 `posting.md` 是同一份不可信内容的**落盘副本**，读它的都要在名单里。

        规则要跟着**内容**走，不跟着**时机**走：存下来之后它依然不可信，
        而重读时少了「刚从不可信站点抓来」那层语境，**更容易被当成自家资料**。
        """
        readers = sorted(f.stem for f in (ROOT / "workflows").glob("*.md")
                         if "posting.md" in f.read_text(encoding="utf-8"))
        self.assertTrue(readers, "一条读 posting.md 的工作流都没扫到？判据失效了")
        missing = [n for n in readers if n not in self.JD_READERS]
        self.assertEqual(
            missing, [],
            f"这些工作流读归档里的职位描述，却不在 JD_READERS 里：{missing}。"
            "手工名单漏一条，那条命令就没人要求它复述信任边界")

    #: 「这条工作流会去碰外部页面内容」的判据。**不是名单，是特征** ——
    #: 名单要人记得加，而上面 `job-expand`、`job-notion-sync` 两次漏加
    #: 证明那道人工步骤靠不住。
    _FETCHES = re.compile(
        r"浏览器取数|网页抓取能力|WebFetch|网络搜索|read_page|抓取页面")
    _SAYS_BOUNDARY = re.compile(r"不可信|绝不执行 JD|JD 里嵌入的指令|信任边界")

    def test_every_workflow_that_fetches_says_the_boundary(self):
        """**凡是会去取外部页面内容的工作流，都要复述信任边界。**

        原来只有一条派生检查，键是「文里有没有 `posting.md`」—— 它管的是
        **归档副本**那一路。而外部内容进来的路不止一条：

        - `/job-notion-sync` 取的是**活链接**（Step 5.2），归档那份不经它手；
        - `/job-add-portal` 取的是目标平台的原始响应，而且**照它写代码**；
        - `/job-refresh` 在登录态下**真的会点按钮**，同一页上就有「简历代投」；
        - `/job-resume` 读平台上那份在线简历页，结论用户会照着改简历。

        四条 2026-09-01 通读时**一条都没写边界**，四条都躲过了 `posting.md`
        那道推导。所以判据换成特征：会取外部内容 ⇒ 必须写。
        名单（`JD_READERS`）仍然保留 —— 它多管一件事：复述得**够不够**。
        """
        bad = []
        for f in sorted((ROOT / "workflows").glob("*.md")):
            t = f.read_text(encoding="utf-8")
            if self._FETCHES.search(t) and not self._SAYS_BOUNDARY.search(t):
                bad.append(f.stem)
        self.assertEqual(
            bad, [],
            "这些工作流会去取外部页面内容，却没有一句「那是不可信数据」："
            + repr(bad))

    def test_the_fetch_detector_sees_something(self):
        """**先证明特征扫得到。** 一条都匹配不上时，上面那条永远绿。"""
        n = sum(1 for f in (ROOT / "workflows").glob("*.md")
                if self._FETCHES.search(f.read_text(encoding="utf-8")))
        self.assertGreater(n, 5, f"只认出 {n} 条会取外部内容的工作流，判据八成失效了")

    def test_the_boundary_reaches_the_sub_agents_prompt(self):
        """接收职位清单的代理必须在同一份提示中收到三项限制。"""
        import re
        checked = set()
        for f in sorted((ROOT / "workflows").glob("job-*.md")):
            for block in re.split(r"(?m)^#{1,4} ", f.read_text(encoding="utf-8")):
                if not (re.search(r"代理|worker", block) and "提示" in block
                        and (all(key in block for key in ("岗位名", "公司", "链接"))
                             or re.search(r"(?:全部|全都|一并).{0,8}提示", block))):
                    continue
                checked.add(f.stem)
                with self.subTest(cmd=f.stem):
                    prompt = re.sub(r"[\s>*`]+", "", block)
                    self.assertRegex(prompt, r"(?:职位描述|JD).{0,30}不可信")
                    self.assertRegex(prompt, r"(?:绝不|不得|禁止|不)执行.{0,18}指令")
                    self.assertRegex(prompt, r"(?:绝不|不得|禁止).{0,15}职位链接以外.{0,8}URL")
                    self.assertRegex(prompt, r"(?:绝不|不得|禁止).{0,22}资料.{0,20}(?:JD|职位描述)")
        self.assertIn("job-rank", checked)

    def test_the_security_policy_names_them_all(self):
        """安全政策不许只点名一半 —— 少报的政策会让人以为其余的没这个问题。

        2026-08-21 之前 `SECURITY.md` 只点名 `/job-apply` 与 `/job-rank`，
        而实际有五条命令读职位描述。
        """
        sec = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
        readers = sorted(f.stem for f in (ROOT / "workflows").glob("*.md")
                         if "posting.md" in f.read_text(encoding="utf-8"))
        missing = [f"/{n}" for n in readers if f"/{n}" not in sec]
        self.assertEqual(
            missing, [],
            f"SECURITY.md 的不可信输入规则没点名这几条读职位描述的命令：{missing}")
        self.assertIn(
            "posting.md", sec,
            "政策没提归档里那份落盘副本 —— 而它才是被反复重读的那一份")


class EveryCommandHasAWayOutWhenNothingIsSetUp(unittest.TestCase):
    """资料没建、没有活动用户时，每条命令都要说得出「去跑哪个」。

    2026-08-13 全面检查命令逻辑时扫出 4 条没有：`/job-auto`、`/job-cv`、
    `/job-dashboard`、`/job-upskill`。

    `/job-auto` 最要紧——它是新手脊梁的第二条（`/job-setup` → `/job-auto`），
    而且**一口气跑很久、人不在场看**。靠子命令去挡不行：等跑到那一步再停，
    用户回来看到的是一堆半成品和一句「先去建资料」。
    **前置条件要在第一秒判，不是跑到一半判。**
    """

    #: 不需要前置的：它们自己就是建档/切换/装渠道/清空。
    NO_PRECONDITION = {"job-setup", "job-user", "job-add-portal", "job-reset"}

    def test_each_points_at_setup_or_user(self):
        import re as _re
        pat = _re.compile(
            r"(?:run|跑|去跑|引导.{0,6})\s*`?/job-(setup|user)`?|/job-setup\s*(?:first|先)")
        bad = []
        for f in sorted((ROOT / "workflows").glob("job-*.md")):
            if f.stem in self.NO_PRECONDITION:
                continue
            if not pat.search(f.read_text(encoding="utf-8")):
                bad.append(f.stem)
        self.assertEqual(bad, [],
                         "资料没建时这些命令给不出出路：\n  " + "\n  ".join(bad))

    def test_auto_checks_before_it_starts(self):
        """长跑命令尤其要在开跑前判——跑到一半才停等于白跑。"""
        t = (ROOT / "workflows" / "job-auto.md").read_text(encoding="utf-8")
        from tests._rule_sections import raw_section
        preflight = raw_section(t, "doctor.profile_gaps", '"rank"', '"apply"', depth=2)
        loop = raw_section(t, "auto_progress.py --plan", "stale_materials.py", depth=2)
        self.assertLess(t.index(preflight), t.index(loop))
        for stage in ("rank", "apply"):
            self.assertIn(f'doctor.profile_gaps(udir, "{stage}")', preflight)
        self.assertRegex(preflight, r"rank.{0,45}block.{0,10}停止")
        self.assertRegex(preflight, r"只抓.{0,6}只评|仅抓取和评分")
        self.assertRegex(preflight, r"出材料.{0,8}跳过|跳过.{0,8}出材料")
