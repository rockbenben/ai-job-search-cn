"""自动模式的停手条件必须是「跑不下去」，不能是「结果不理想」。

## 为什么单独钉这一条

`/job-apply` 的批量规则里有一句用血换来的话：「**「结论不理想」不是停手条件。**
用户说 `--top 20` 就跑满 20 个……它把**产出**误当成了**失败**」。当时那条第三停手
条件（「深评连续 5 个没过闸门就停」）已经被删掉。

`/job-auto` 把 rank 与 apply 串起来自动跑，**同一个诱惑会以三种新形态回来**：

| 会被写成 | 为什么是错的 |
|---|---|
| 「这批一个能投的都没有，停」 | 那批岗已经落了分、出了待评堆，正是要的东西 |
| 「已经找到不少好岗了，停」 | 剩下的岗不会因为前面有好岗就不值得评 |
| 「跑太久了，停」 | 用户要的就是不用盯着；要控规模该调 `--target` |

自动模式没有人在旁边看，早停是**静默**的——队列没排空，而报告说「跑完了」。
所以停手条件写成机制、并在这里逐条钉住。
"""

import re
from tests._batch_rules import per_batch, section
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUTO = ROOT / "workflows" / "job-auto.md"
RANK = ROOT / "workflows" / "job-rank.md"

sys.path.insert(0, str(ROOT / "tools"))
import _entries  # noqa: E402  两族目录名的正本在派生器里，这里不另抄一份


class TheAutoWorkflowIsWired(unittest.TestCase):

    def test_it_exists_and_has_an_entry_in_both_families(self):
        self.assertTrue(AUTO.is_file(), "workflows/job-auto.md 不见了")
        # 入口是两族各一份壳（`.claude/skills/` 给 Claude Code，`.agents/skills/` 给
        # 其余各家）。原来这条查的是 `.claude/commands/job-auto.md` 那个 stub ——
        # 只有 Claude Code 读得到它，其余各家缺壳照样绿，正是「入口」二字骗人的地方。
        for fam in _entries.SHELL_FAMILIES:
            self.assertTrue((ROOT / fam / "skills" / "job-auto" / "SKILL.md").is_file(),
                            f"{fam}/skills 里没有 job-auto 的壳 —— 用户敲 /job-auto 会敲空")

    def test_it_is_listed_in_the_index(self):
        """索引是权威来源，也是面板那份帮助的正文（索引表正本在 workflows/INDEX.md）。"""
        t = (ROOT / "workflows" / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("workflows/job-auto.md", t,
                      "/job-auto 没进工作流索引 —— 面板上查无此人")

    def test_it_chains_the_two_real_workflows(self):
        t = AUTO.read_text(encoding="utf-8")
        for cmd in ("/job-rank", "/job-apply"):
            self.assertIn(cmd, t, f"{cmd} 没被串进来，那这条命令没有存在意义")


def stop_action(pattern):
    block = section(AUTO.read_text(encoding="utf-8"), "portal_budget.py --block", "--target", "complete", "ranked")
    rows = re.findall(r"(?m)^\|([^|\n]+)\|([^|\n]+)\|[ \t]*$", block)
    action, = [action for condition, action in rows if re.search(pattern, condition)]
    return action


class StopConditionsAreAboutBeingBlockedNotDisappointed(unittest.TestCase):
    def test_every_real_stop_condition_is_written_down(self):
        self.assertIn("portal_budget.py --block", stop_action("风控|限流"))
        self.assertRegex(stop_action(r"同一操作.*连续\s*(?:2|两)\s*次.*同.*错误"), r"暂缓|暂停")
        self.assertRegex(stop_action("队列.*空.*(?:不允许|禁用|不再)抓"), "收尾|材料")
        self.assertRegex(stop_action("用户.*停"), "随时|立即|马上")
        self.assertRegex(stop_action("验证码|滑块"), r"用户.{0,8}(?:验证|通过)")

    def test_the_three_temptations_are_named_and_refused(self):
        t = AUTO.read_text(encoding="utf-8")
        for reason in ("没有可投|能投.*没有|零可投", "不少好岗|好岗多|已有足够", "久|耗时|时长"):
            self.assertRegex(t, rf"(?:{reason})[^。\n]*(?:不|禁止)[^。\n]*(?:弃评|停评|停止评分)")

    def test_there_is_a_runaway_backstop(self):
        from auto_progress import next_step, progress, round_progress, MAX_ROUNDS
        self.assertEqual(MAX_ROUNDS, 20)
        note = stop_action(rf"(?:跑满|达到|上限)\s*{MAX_ROUNDS}\s*轮")
        self.assertRegex(note, "兜底|防.*跑飞|保护")
        self.assertRegex(note, "最后.*评分.*材料")
        search = round_progress([], {}, [])
        for n in (MAX_ROUNDS - 1, MAX_ROUNDS, MAX_ROUNDS + 1):
            search["rounds"] = list(range(n))
            decision = next_step(progress([]), search)
            self.assertEqual(decision["reason"], None if n < MAX_ROUNDS else "round_limit")
            self.assertEqual(decision["action"], "scrape" if n < MAX_ROUNDS else "review_materials")


class AutoNeverActsOnTheUsersBehalf(unittest.TestCase):
    """自动模式最危险的地方不是跑得久，是**替用户做了不该它做的事**。"""

    def test_it_never_submits(self):
        t = AUTO.read_text(encoding="utf-8")
        rule = section(t, "job_search_tracker.csv", "JD", "邮件")
        for action in ("投递", "发邮件", "填表单"):
            self.assertRegex(rule, rf"普通[^。]*(?:不|禁止){action}")
        self.assertRegex(rule, r"(?:成功回执|成功凭证)[^。]*写入")

    def test_scraping_defaults_follow_the_channel_not_the_word(self):
        t = AUTO.read_text(encoding="utf-8")
        self.assertRegex(t, r"--no-browser[^\n]*(?:登录|账号)")
        self.assertRegex(t, r"portals\.json[^。]*(?:唯一开关|勾选.*决定)")
        self.assertIn("portal_budget.py --round", t)
        self.assertNotRegex(t, r"勾选[^。\n]*(?:与|还需|且|同时)[^。\n]*--browser-scrape")

    def test_the_word_list_is_written_back_every_scrape(self):
        """自动循环会把「用挖空的词反复抓」放大成十几轮无效请求。"""
        t = AUTO.read_text(encoding="utf-8")
        self.assertIn("query_yield.py --apply", t,
                      "补货后没写回词表，下一轮还会用同一批挖空的词")

    def test_only_two_completed_rounds_can_stop_a_scope(self):
        from auto_progress import next_step, progress, round_progress
        log = []
        for rid in ("one", "two"):
            log.extend([dict(round_id=rid, expected=["猎聘"]),
                        dict(round_id=rid, portal="liepin-search", query="产品", city="上海", new=0)])
        for ids, action in [(["one"], "scrape"), (["one", "two"], "change_scope")]:
            search = round_progress(log, {}, ids)
            self.assertEqual(next_step(progress([]), search)["action"], action)
        self.assertRegex(stop_action("翻页.*零可投"), r"(?:抓回|已抓|已取)[^。]*(?:评完|评分)[^。]*材料")

    def test_untrusted_posting_rule_is_restated(self):
        """自动模式下人不在场，信任边界只会更重要，不能靠「别处写过了」。"""
        t = AUTO.read_text(encoding="utf-8")
        rule = section(t, "job_search_tracker.csv", "JD", "邮件")
        self.assertRegex(rule, "(?:职位描述|JD)[^。]*不可信")
        self.assertRegex(rule, "(?:不|禁止)执行[^。]*指令")
        self.assertRegex(rule, "(?:不|禁止)访问[^。]*URL")


class RankAutoIsDocumented(unittest.TestCase):

    def test_rank_has_the_auto_flag(self):
        t = RANK.read_text(encoding="utf-8")
        self.assertIn("--auto", t, "/job-rank 没有 --auto，队列还是排不空")

    def test_batch_size_follows_the_channel(self):
        t = RANK.read_text(encoding="utf-8").replace("*", "")
        self.assertRegex(t, r"\| 猎聘.*CLI.*RATE_LIMITED.*\|\s*12[^\d]")
        self.assertRegex(t, r"\| 猎聘.*浏览器.*\|.*20[-~至]30")
        self.assertRegex(t, r"\| BOSS.*浏览器.*\|.*15.*低频")


class OneNumberForOneConcept(unittest.TestCase):
    """「手上要有几个能投的岗」只能有一个数。

    实测撞过：`build_dashboard.SHORTLIST_FLOOR = 5`（面板催补货）、
    `App.tsx MATERIALS_FLOOR = 5`（材料缺口提示）、`/job-auto --target` 默认 **10**。
    前两个一致、第三个是拍的——用户看面板说「够了」、看 auto 报告说「还差 5 个」。
    """

    def test_auto_target_defers_to_the_single_definition(self):
        t = AUTO.read_text(encoding="utf-8")
        self.assertIn("SHORTLIST_FLOOR", t,
                      "--target 没提到唯一定义，又会被拍一个数出来")
        # 边界匹配，别用子串：`assertNotIn("默认 10")` 会被「默认 100」命中
        # ——2026-08-13 正文里引用用户原话「auto 是不是直接默认 100」时当场误报。
        # 拿数字做子串检查，早晚撞上一个更长的数字。
        self.assertIsNone(re.search(r"默认\s*10(?!\d)", t), "还留着写死的默认 10")

    def _usage_block(self) -> list:
        t = AUTO.read_text(encoding="utf-8")
        return [line for line in t.splitlines() if line.strip().startswith("/job-auto")]

    def test_the_bare_command_does_not_name_a_number(self):
        """用法块里裸 `/job-auto` 那行不许出现「N 个」—— 那就是在给它一个默认目标。

        ## 判据为什么从「措辞」改成「形状」

        上一条只认死一个词：`默认 10`。2026-08-21 像执行者一样通读时，
        同一个数换个说法就绕过去了，而且**一次绕过两处**：

        - 用法块：`# 目标：凑齐 10 个材料就绪的岗` —— 和 6 行之下的
          「不给就是不设目标」当场自相矛盾；
        - 示例输出：`[N] 可投的岗位已达 10 个，转出材料` —— 把 2026-08-13
          撤掉的那个默认**原样演了一遍**，照着做的执行者会真攒到 10 就停。

        **一个数漂移时不会带着原来的措辞一起漂。** 所以判据改认形状：
        裸命令（整行不带任何 `--`）的注释里出现 `N 个`，就是在写一个收工数。
        带 `--target 20` 的那行不管 —— 它本来就该有数。
        """
        bare = [l for l in self._usage_block()
                if l.strip().startswith("/job-auto") and "--" not in l]
        self.assertTrue(bare, "用法块里找不到裸 `/job-auto` 那一行了")
        for l in bare:
            with self.subTest(line=l.strip()):
                self.assertIsNone(
                    re.search(r"\d+\s*个", l),
                    "裸 `/job-auto` 的注释里写了个收工数，而 `--target` 那条说的是"
                    "「不给就是不设目标」。两处打架时用户信的是用法块 —— 它在最上面："
                    + l.strip())

    def test_the_sample_run_does_not_demo_a_default_target(self):
        """示例输出同样不许演「达到 N 个就转材料」—— 示例比散文更容易被照抄。"""
        t = AUTO.read_text(encoding="utf-8")
        self.assertIsNone(
            re.search(r"可投的岗位已达\s*\d+\s*个", t),
            "示例把撤掉的默认目标又演了一遍；没给 --target 时收尾的是停手条件")

    def test_the_shape_check_can_fire(self):
        """变异内建：换个说法的默认目标也要被认出来，正确写法不许误报。"""
        for bad in ("/job-auto   # 目标：凑齐 10 个材料就绪的岗",
                    "/job-auto   # 攒够 5 个就收工",
                    "/job-auto   # 默认 10 个"):
            with self.subTest(bad=bad):
                self.assertIsNotNone(re.search(r"\d+\s*个", bad),
                                     "这种写法没被认出来：" + bad)
        for ok in ("/job-auto   # 不设目标：跑到挖不动为止",
                   "/job-auto --target 20         # 要 20 个"):
            with self.subTest(ok=ok):
                bare = ok.strip().startswith("/job-auto") and "--" not in ok
                self.assertFalse(bare and re.search(r"\d+\s*个", ok),
                                 "正确写法被误报：" + ok)

    def test_dashboard_and_doctor_share_the_restock_threshold(self):
        import build_dashboard
        import doctor
        limit = build_dashboard.SHORTLIST_FLOOR
        self.assertEqual(doctor.SHORTLIST_FLOOR, limit)
        for n in (limit - 1, limit, limit + 1):
            lines = doctor._restock_lines({"n_sellable": n, "ranked": 10, "n_unranked": 2})
            self.assertEqual(bool(lines), n < limit)
            if lines:
                self.assertIn("/job-rank", lines[0])


class ScrapingReportsTheImbalanceButNeverGatesOnIt(unittest.TestCase):
    def test_backlog_does_not_disable_browser_sites(self):
        import datetime
        import json
        import tempfile
        from unittest.mock import patch
        import doctor
        import portal_budget as pb
        with tempfile.TemporaryDirectory() as td, patch.object(pb, "ROOT", Path(td)):
            path = Path(td) / "users/demo/job_scraper/seen_jobs.json"
            path.parent.mkdir(parents=True)
            for count in (0, 10, 11, 500):
                with self.subTest(waiting=count):
                    seen = {str(i): {"status": "new"} for i in range(count)}
                    seen["ready"] = {"status": "ranked", "rank_score": 85, "rank_verdict": "强匹配"}
                    path.write_text(json.dumps({"seen": seen}), encoding="utf-8")
                    self.assertEqual(doctor.n_waiting(seen), count)
                    plan = pb.round_plan({}, "demo", datetime.datetime(2030, 1, 1))
                    enabled = {name for ok, name, _ in plan if ok}
                    self.assertLessEqual({"boss-browser", "zhaopin-browser", "51job-browser"}, enabled)

    def test_imbalance_requires_reporting_without_stopping(self):
        text = (ROOT / "workflows/job-scrape.md").read_text(encoding="utf-8")
        active = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(">"))
        policy, = [s for s in re.split(r"(?m)^###\s+", active)
                   if re.search(r"可投[^。\n]*[×*]\s*10\b", s)]
        self.assertRegex(policy, r"抓[^。]*(?:不设门槛|不限|不拦|不停止)")
        self.assertRegex(policy, r"每组[^。]*待评[^。]*报告")
        self.assertRegex(policy, r"(?:加了|新增).*待评.*队列.*(?:跟不上|失衡|积压)")
        self.assertNotRegex(active, r"先别抓|(?:待评|队列)[^。\n|]*\|[^\n|]*(?:停抓|不抓|暂停抓取)")


class AutoFinishesTheJob(unittest.TestCase):

    def test_it_refreshes_the_panel_at_the_end(self):
        """跑完不刷新，用户打开面板看到的是跑之前的状态，会以为什么都没发生。"""
        t = AUTO.read_text(encoding="utf-8")
        self.assertIn("export_web_data.py", t, "收尾没刷新面板")

    def test_per_batch_bookkeeping_is_not_a_one_off(self):
        rule = per_batch(AUTO.read_text(encoding="utf-8"))
        self.assertRegex(rule, r"writeback[^。]*jd_store --merge[^。]*prescreen[^。]*score\.py")
        self.assertRegex(rule, r"(?:下[一轮批]|后续)[^。]*排序[^。]*(?:旧|过期|不准)")

    def test_thresholds_come_from_the_profile_not_from_asking(self):
        rule = per_batch(AUTO.read_text(encoding="utf-8"))
        self.assertRegex(rule, r"预筛[^。]*阈值[^。]*资料[^。]*(?:不|无需|避免)[^。]*问")
        for flag in ("--annual-floor", "--edu-floor", "--off-track", "--protect"):
            self.assertIn(flag, rule)


    def test_prescreen_can_keep_an_offer_below_the_scoring_floor(self):
        import prescreen
        import scoring
        job = {"salary": "30-35K", "salaryMonths": 12}
        self.assertFalse(prescreen.rule_annual(job, 42))
        self.assertTrue(prescreen.rule_annual(job, 45))
        self.assertEqual(scoring.pay_dim(job, 45, (55, 70)), scoring.PAY_LOW)
        self.assertEqual(scoring.pay_dim(job, 42, (55, 70)), scoring.PAY_OK)
        rule = per_batch(AUTO.read_text(encoding="utf8"))
        self.assertRegex(rule, r"--annual-floor[^。]*(?:最宽|弹性|较低)")
        self.assertRegex(rule, r"评分[^。]*(?:常规|正常|普通).*底线")


class TheHumanBoundaryIsWrittenDown(unittest.TestCase):
    """「哪些环节归人」必须是一张明确的表，不能靠临场判断。"""

    def test_responsibility_depends_on_knowledge_or_consequences(self):
        text = AUTO.read_text(encoding="utf-8")
        self.assertRegex(text, r"(?:输入|事实)[^。]*用户[^。]*(?:知道|掌握)[^。]*后果[^。]*用户[^。]*承担")

    def test_every_human_only_step_is_listed(self):
        tables = re.findall(r"(?m)(?:^\|.*\|[ \t]*\n)+", AUTO.read_text(encoding="utf-8"))
        human, = [t for t in tables if "验证码" in t and "candidate.md" in t]
        actions = [r.split("|")[1] for r in human.splitlines()[2:]]
        for action in ("投递|投出去|发送", "待问|事实", "验证码", "预筛.*复核"):
            with self.subTest(action=action):
                self.assertTrue(any(re.search(action, cell) for cell in actions))
        self.assertRegex(human, "风控|限流")

    def test_salary_threshold_needs_a_real_answer(self):
        import tempfile
        import salary_profile
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            profile = root / "users" / "demo" / "profile"
            profile.mkdir(parents=True)
            candidate = profile / "candidate.md"
            self.assertIsNone(salary_profile.annual_floor("demo", root))
            candidate.write_text("期望区间：年包 50 万", encoding="utf-8")
            self.assertIsNone(salary_profile.annual_floor("demo", root))
            candidate.write_text("可接受底线：年包 42 万", encoding="utf-8")
            self.assertEqual(salary_profile.annual_floor("demo", root), 42)


class ScrapeDeliversScoredJobsNotABacklog(unittest.TestCase):
    def test_scrape_chains_into_rank_by_default(self):
        t = (ROOT / "workflows" / "job-scrape.md").read_text(encoding="utf-8")
        rule = section(t, "/job-rank --auto", "--no-rank", "job-rank.md", "批大小")
        self.assertRegex(rule, r"(?:接着跑|自动调用|继续执行|直接运行)\s*/job-rank --auto")
        self.assertNotRegex(t, r"(?:建议|suggest)[^。\n]*/job-rank")
        self.assertRegex(rule, r"(?:默认|自动)[^。]*--no-rank[^。]*(?:关|跳过|不评)")
        self.assertRegex(rule, r"待评[^。]*(?:半成品|交付不了|未完成|不可用)")
        self.assertRegex(rule, r"不(?:按|看|依赖)[^。]*新增[^。]*评分")
        self.assertRegex(rule, r"停手条件[^。]*批大小[^。]*通道[^。]*(?:照|由|遵循)[^。]*job-rank\.md")


class TheTargetCheckComesBeforeTheRefill(unittest.TestCase):
    """候选足够时先备料，达标后不再补货。"""

    def _loop_block(self) -> list:
        t = (ROOT / "workflows" / "job-auto.md").read_text(encoding="utf-8")
        section, = [s for s in re.split(r"(?m)^## ", t)
                    if "/job-rank --auto --no-apply" in s and "/job-scrape --no-rank" in s]
        return section.splitlines()

    def test_target_is_checked_before_the_refill_branch(self):
        from auto_progress import next_step, progress, round_progress
        search = round_progress([], {}, [])
        jobs = [dict(id="a", verdict="值得投")]
        self.assertEqual(next_step(progress(jobs, 2), search)["action"], "scrape")
        self.assertEqual(next_step(progress(jobs, 1), search)["action"], "review_materials")
        self.assertEqual(next_step(progress(jobs, 1), search, rank_only=True)["action"], "finish")

    def test_auto_owns_both_handoffs_and_checks_the_final_round(self):
        lines = "\n".join(self._loop_block())
        self.assertIn("/job-scrape --no-rank", lines)
        self.assertIn("/job-rank --auto --no-apply", lines)
        self.assertRegex(lines, r"(?:完成|评完)[^。\n]*评分[^。\n]*(?:跳出|退出|结束)循环")
        rank = RANK.read_text(encoding="utf-8")
        self.assertRegex(rank, r"--no-apply[^。\n]*写回[^。\n]*刷新[^。\n]*报告[^。\n]*(?:完成|继续|照常)")

    def test_the_stop_table_still_lists_target(self):
        action = stop_action("--target")
        self.assertRegex(action, r"材料[^。]*complete")
        self.assertRegex(action, r"评分[^。]*ranked")


class StoppingDoesNotSkipTheMaterials(unittest.TestCase):
    def test_materials_are_unconditional(self):
        from auto_progress import next_step, progress, round_progress
        search = round_progress([], {}, [])
        state = progress([dict(id="pending", verdict="值得投")])
        for score_only, expected in [(False, "review_materials"), (True, "finish")]:
            decision = next_step(state, search, no_scrape=True, rank_only=score_only)
            self.assertEqual(decision["action"], expected)
        decision = next_step(state, search, no_scrape=True, materials=True)
        self.assertEqual((decision["action"], decision["batch"]), ("prepare", ["pending"]))
        t = AUTO.read_text(encoding="utf-8")
        loop, = [b for b in re.findall(r"(?ms)^```[^\n]*\n(.*?)^```", t)
                 if "--sections" in b and "--rewrite-list" in b]
        before = loop.split("python tools/stale_materials.py")[0]
        self.assertRegex(before, r"--rank-only[^。\n]*资料")
        self.assertRegex(before, r"(?:不管|无论|每条|所有)[^。\n]*退出[^。\n]*材料")
        self.assertNotRegex(t, r"(?m)^(?!>).*整个自动模式就停")

    def test_the_budget_stops_say_materials_still_run(self):
        for stop in ("验证码", "限流|风控", "连续.*错误"):
            action = stop_action(stop)
            self.assertRegex(action, r"(?:照常|继续|仍然|仍需)[^。]*材料")
            self.assertNotRegex(action, r"(?:跳过|不出|停做|不再准备)[^。]*材料")


if __name__ == "__main__":
    unittest.main()
