# -*- coding: utf-8 -*-
"""自己写坏的，自己在同一轮里补掉 —— 不要报给用户。

`/job-auto` 收尾那条 `audit_pipeline.py --actionable` 会把「深评缺小节」
「「可以考虑」没写投前必问」连着文件名一起报出来。而**其中一部分正是这一轮
几分钟前刚写下的** —— 把它印成一条「你去跑 `/job-apply <链接>`」，等于自己
写坏了再让用户来收拾，而这条命令的整个卖点是「中途不用你盯着」。

## 证据：整批整批地缺，而且几乎只缺同一节

实测活动用户 2026-08-30，按深评自己写的评估日期拆开：

    （按批次拆开的分布见下面 TheBatchRunsItInsteadOfLookingAtIt
    的 docstring —— 同一张表这个文件里原来存了两份。）
    2026-08-11   79 份   全写齐
    2026-08-25    6 份   全写齐

一次跑里要么每份都写、要么每份都不写。缺的不是规则（04 早就写着
「条件已在结论里的写「同上」」），是**收工前那一眼**。

## 两道网，位置不同

1. **写盘前**（`job-apply.md` 第 6 步）：写完那一份就对一眼小节。最早、最便宜。
2. **收尾**（`job-auto.md`）：兜底。本轮出的当场补，存量照报不改。

第二道网不能替代第一道：等到收尾时材料已经落盘，用户可能已经打开过了。
"""
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
from _srcscan import code_of  # noqa: E402
APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")
AUTO = (ROOT / "workflows" / "job-auto.md").read_text(encoding="utf-8")
APPSRC = (ROOT / "web" / "src" / "App.tsx").read_text(encoding="utf-8")
EVAL04 = (ROOT / "workflows" / "reference"
          / "04-job-evaluation.md").read_text(encoding="utf-8")


#: 造样例用的换行。写成常量而不是字面量，是因为这份文件被补丁脚本改过。
LF = chr(10)


def flat(x: str) -> str:
    return " ".join(x.split())


def apply_section_rule():
    section, = [s for s in re.split(r"(?m)^###\s+", APPLY)
                if "04-job-evaluation.md" in s and "/job-auto" in s and "FAIL" in s]
    return flat(section)


class TheFirstNetIsBeforeItHitsDisk(unittest.TestCase):
    def test_checklist_has_one_source_and_runs_before_saving(self):
        rule = apply_section_rule()
        self.assertRegex(rule, r"落盘前|写前|写入前|保存前")
        self.assertRegex(rule, r"逐节|小节|各节")
        self.assertRegex(rule, r"FAIL[^。]*(?:止|结束|退出)")
        for name in ("职位真伪信号", "优势", "缺口", "评分明细"):
            with self.subTest(name=name):
                self.assertNotIn(f"「{name}」、", rule)

    def test_checked_placeholders_keep_the_heading(self):
        rule = apply_section_rule()
        self.assertRegex(rule, r"同上[^。]*无[^。]*(?:不要|不许|不得)[^。]*删")
        self.assertRegex(rule, r"没查|未经核实|未核")
        import audit_pipeline as ap
        for missing in ap.EVAL_SECTIONS:
            with self.subTest(missing=missing):
                body = "\n".join("## " + key + "\n无" for key in ap.EVAL_SECTIONS if key != missing)
                self.assertIn(missing, ap.missing_sections(body))
                self.assertEqual(ap.missing_sections(body + "\n## " + missing + "\n无"), [])


class TheSecondNetFixesItsOwnOutput(unittest.TestCase):
    def test_current_batch_repairs_are_limited_and_rechecked(self):
        current, = [p for p in re.split(r"\n\n|\n(?=- )", AUTO)
                    if "job-apply.md" in p and "开场白" in p and "深评" in p and p.startswith("- ")]
        self.assertRegex(current, r"(?:当场|立即|直接)补")
        self.assertRegex(current, r"只补[^。]*不重跑深评[^。]*不重写[^。]*开场白")
        self.assertRegex(current, r"补[^。]*(?:重跑|复查|再查|重验)")
        self.assertRegex(AUTO, r"本轮[^。]*目录[^。]*(?:今天|当天)")

    def test_historical_bulk_repair_requires_consent(self):
        historical, = [line for line in AUTO.splitlines()
                       if "收尾" in line and "--rewrite-list" in line and re.search("存量|历史稿|旧材料", line)]
        self.assertRegex(historical, r"(?:整批|批量)[^。]*(?:用户|本人)[^。]*(?:点头|授权|确认|同意)")
        self.assertRegex(historical, r"(?:不改|不补|只报|仅报)")

class TheBlockedListPointsAtTheBlockedJob(unittest.TestCase):
    """批量不回头问，问题攒到面板上 —— 那一栏给的命令要指得到那几个岗。

    原来给的是 `/job-apply --top N`，而那条**按分数取前 N**。卡住的岗不一定
    在里面：它可能是「可以考虑」那一档，也可能排在第 45。那时
    「答完这几条，再跑一次下面的命令就会把它们补上」是句假话 ——
    他敲完发现没动，然后连带不信这一整块。

    批量命令在这里天然不对：这一栏的每一行都是一个**具体的、被具体东西卡住的**

    """

    def test_it_names_the_job_not_a_batch(self):
        section, = re.findall(r"\{blocked\.length\s*>\s*0\s*&&\s*\((.*?)</div>", APPSRC, re.S)
        section = re.sub(r"\{/\*.*?\*/\}", "", section, flags=re.S)
        self.assertIn("blocked.map", section)
        self.assertRegex(section, r"<Cmd>\{\s*`/job-apply \$\{blocked\[0\]\.url\}`\s*\}</Cmd>")
        self.assertNotIn("--top", section)
        self.assertRegex(section, r"逐个|逐条|逐岗|分别|每次换")

    def test_score_limited_batches_can_miss_a_blocked_job(self):
        from export_web_data import batch_plan
        jobs = [dict(id=name, score=score, verdict="值得投")
                for name, score in (("blocked", 72), ("other", 90))]
        self.assertEqual([r["id"] for r in batch_plan(jobs, "strong")], ["other", "blocked"])
        self.assertEqual([r["id"] for r in batch_plan(jobs, "strong", top=1)], ["other"])


class TheRuleItLeansOnIsReallyIn04(unittest.TestCase):
    """指过去的那两条要真的在 —— 指一条不存在的规则比不指更坏。"""

    def test_fallbacks_apply_to_their_own_section(self):
        for title, policy in (("职位真伪信号", "没有|未发现|无信号"),
                              ("建议", "结论[^。]*条件"),
                              ("硬性条件检查", "FAIL[^。]*(?:不打分|停止评分|不评分)")):
            with self.subTest(section=title):
                body, = [s for s in re.split(r"(?m)^### ", EVAL04) if s.startswith(title)]
                body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
                self.assertRegex(body, policy)
                if title != "硬性条件检查":
                    self.assertIn("无" if title == "职位真伪信号" else "同上", body)


class TheBatchRunsItInsteadOfLookingAtIt(unittest.TestCase):
    """**「记得对一眼」在第 30 份上从来指望不上。**

    `job-apply.md` Step 6 写着写盘前逐节对一遍小节清单。规则没错，
    错在它是一句给写手看的散文提示，而这件事发生在一批 20、30 份的中间。
    实测按批次拆开（2026-08-30）：

        2026-08-17   40 份   40 份缺「建议」
        2026-08-26   10 份   10 份缺「建议」
        2026-08-27   30 份   30 份缺「建议」
        2026-08-11   79 份   全写齐
        2026-08-25    6 份   全写齐

    一次跑里要么每份都写、要么每份都不写 —— 那不是手滑，是那一眼没发生。

    ## 命令为什么在 `job-auto.md` 而不在 `job-apply.md`

    `/job-apply` 承诺不依赖 Python（README 与 SETUP 都这么写，
    `test_no_python_sneaks_in` 盯着）。第一版就把 `python tools/…` 写进了
    Step 6，当场被那条守卫拦下 —— **拦得对**。
    而实测出问题的是**批量**，批量走 `/job-auto`，它本来就依赖 Python；
    单岗跑只出一份文件，Step 6 那一眼够用。
    """

    def test_section_gate_precedes_export_and_blocks_on_failure(self):
        batch, = [s for s in re.findall(r"(?ms)^```[^\n]*\n(.*?)^```", AUTO)
                  if "--sections" in s and "check_outreach.py" in s]
        check, = re.finditer(r"(?m)^\s*python tools/audit_pipeline\.py --sections\s+", batch)
        export = re.search(r"(?m)^\s*python tools/export_web_data\.py", batch)
        self.assertIsNotNone(export)
        self.assertLess(check.start(), export.start())
        remedy = batch[check.end():export.start()].split("python tools/")[0]
        self.assertRegex(remedy, r"(?:非零|失败|未通过)[^。]*补")
        self.assertRegex(remedy, r"(?:别刷快照|重跑到零|通过后再|禁止刷新)")

    def test_each_missing_section_has_the_right_remedy(self):
        rules = " ".join(AUTO.split())
        for section, remedy in (("建议", "同上"), ("投前必问", "不能写「无」|不得填无"),
                                ("职位真伪信号", "整份重跑|重新评估")):
            with self.subTest(section=section):
                self.assertRegex(rules, section + r"[^。；]*?(?:" + remedy + ")")

    def test_the_gate_survives_midnight(self):
        """**一轮会跨过午夜，而闸门只认「今天」时会真空通过。**

        23:55 写完那一批、00:05 跑闸门 —— 集合是空的，它报「没什么可查的」、
        退出码 0，那一批的缺口直接变成存量。

        这个仓库为同一形状付过学费：`portal_budget` 的间隔判据原来
        「00:00:05 跑一次，23:59 那个动作落在窗口外，`acts` 为空，
        整个间隔判据被跳过」。

        只放宽凌晨那几个小时：拿「最近有产出的那一天」兜底会把三天前的存量
        整批报出来，而这道闸门的全部价值是「这一批」。
        """
        import datetime as _d
        import audit_pipeline as ap

        # **钉行为，不钉那三行写在谁的函数体里。**
        # 2026-08-31 那三行搬进了 `this_batch_days()`（收尾那一档也要同一个
        # 窗口，两处各写一份就是第二个住址）—— 这条当场红了，而页面行为
        # 一点没变。判据改成「这个窗口真的跨得过午夜」。
        days = ap.this_batch_days()
        self.assertIn(_d.date.today().isoformat(), days)
        want = 2 if _d.datetime.now().hour < ap._MIDNIGHT_GRACE_H else 1
        self.assertEqual(len(days), want, "宽限窗口跨不过午夜了")
        seg = code_of("tools/audit_pipeline.py", "def _sections_cli(")
        self.assertIn("this_batch_days()", seg, "闸门没走那一份")

    def test_the_grace_does_not_swallow_the_backlog(self):
        """宽限只回看一天 —— 再宽就成了存量报表。"""
        import audit_pipeline as ap
        self.assertLessEqual(ap._MIDNIGHT_GRACE_H, 12)
        seg = code_of("tools/audit_pipeline.py", "def _sections_cli(")
        self.assertNotIn("days=2", seg)

    def test_apply_still_has_no_python(self):
        """这条重复了 `test_no_python_sneaks_in`，但重复得有理由：

        它是**这一处改动**当场踩过的那一脚，钉在这里读的人才看得见因果。
        """
        self.assertNotRegex(APPLY, r"python\s+tools/")

    def test_apply_points_at_the_batch_net(self):
        """单岗那一眼要说清批量有兜底，否则读的人以为只有自己这一道。"""
        rule = apply_section_rule()
        self.assertRegex(rule, r"/job-auto[^。]*(?:每批|批量)[^。]*(?:核对|检查|校验)")
        self.assertRegex(rule, r"(?:不依赖|无需|不用)\s*Python")


class TheSectionRuleHasOneImplementation(unittest.TestCase):
    """全量审计和写盘后那条查的必须是同一件事。"""

    def test_the_full_check_calls_the_shared_judge(self):
        src = (ROOT / "tools" / "audit_pipeline.py").read_text(encoding="utf-8")
        i = src.index("def check_evaluation_sections")
        body = src[i:i + 6000]
        self.assertIn("missing_sections(t)", body,
                      "全量那条又自己判了一遍")

    def test_the_gate_fail_exemption_is_in_the_shared_judge(self):
        """硬门 FAIL 的文件本来就该短 —— 这条豁免也只能有一份。"""
        import audit_pipeline as ap
        self.assertIsNone(ap.missing_sections("| 学历 | **FAIL** | 差得远 |"))
        self.assertIsNone(ap.missing_sections("这个岗不满足硬性条件"))

    def test_it_reports_what_is_missing(self):
        import audit_pipeline as ap
        self.assertIn("建议", ap.missing_sections("## 结论") or [])
        full = LF.join("## " + k for k in ap.EVAL_SECTIONS)
        self.assertEqual(ap.missing_sections(full), [])

    def test_the_exit_code_is_non_zero_when_something_is_missing(self):
        """写完盘那一刻要的是**闸门**，不是一段读物。"""
        import audit_pipeline as ap
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            f = pathlib.Path(d) / "一个岗" / "evaluation.md"
            f.parent.mkdir()
            f.write_text("## 结论" + LF + "投", encoding="utf-8")
            self.assertEqual(ap._sections_cli([str(f.parent)]), 1)
            f.write_text(LF.join("## " + k for k in ap.EVAL_SECTIONS),
                         encoding="utf-8")
            self.assertEqual(ap._sections_cli([str(f.parent)]), 0)


if __name__ == "__main__":
    unittest.main()
