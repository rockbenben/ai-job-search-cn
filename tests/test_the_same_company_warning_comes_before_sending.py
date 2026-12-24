# -*- coding: utf-8 -*-
"""「这家你投了几个岗」这条提醒，只在**投完之后**才说。

`followups.py` 把道理写全了，而且写得很好：

> 催进度是**按人**发的：同一家公司投了 5 个岗，发 5 条各问各的，
> 对面看到的是同一个人在同一个 ATS 里刷屏。
>
> 国内投递里同一家既被猎头报备、自己又直投过，用人方那边会撞成重复候选人，
> 谁来推、推荐费算谁的都要掰扯，处理不好两条都卡住。

**但它长在 `/job-outcome followup` 里** —— 那是投出去之后、等了十天才跑的东西。
避撞单的意义恰恰在于**别让它发生**。

实测活动用户 2026-08-23：备好没投的 75 个里有 **7 个**落在已投过的公司 ——
最重的那家发完会是 **6 个**、第二重的 **4 个**。而同一块面板正在劝他
「手上那 62 份备好的别等」。照做就是往一家公司里再塞一个。

## 公司身份必须走 `cluster_key`

裸比公司名会把脱敏串当成一家：猎聘给猎头岗打的「某知名公司」库里出现 158 次，
那是 158 家不同的用人方。裸比的结果是详情里印一句
「这家你已经投过 4 个岗」，而那四个岗是四家公司。
`followups.cluster_key` 就是为这件事写的，直接用它，不另写一份。

## 为什么放详情、不放列表

实测有 92 个岗带着这个数。列表上挂 92 枚标记是噪音；
详情是他真正在决定投不投的地方。

## 这份文件守哪一半

守的是**这条提醒存不存在、算在什么时候、公司怎么归并**。

那句话本身的措辞（「短期内」到底多短、日期印不印出来、窗口外该说什么）
2026-08-24 单独拆出去了 —— 见
`tests/test_the_same_company_warning_has_no_clock.py`。拆的原因：那一版的
计数器**没有任何时间维度**，却印着一句带时间状语的话，而这份文件里没有
一条断言能看出这件事。两份文件守同一个字段的两件事，别互相抄。
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import followups as fu  # noqa: E402

JR = (ROOT / "web" / "src" / "components"
      / "JobReadout.tsx").read_text(encoding="utf-8")
TYPES = (ROOT / "web" / "src" / "types.ts").read_text(encoding="utf-8")
FU = (ROOT / "tools" / "followups.py").read_text(encoding="utf-8")


class TheCountIsComputedBeforeSending(unittest.TestCase):
    def test_only_unsent_jobs_of_an_identifiable_company_get_its_latest_warning(self):
        import datetime as dt
        import json
        import tempfile
        from unittest.mock import patch
        import export_web_data as ex
        import tracker
        from tests.test_dup_grouping import _mk, entry

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "dashboard"
            entries = {}
            ages = {}
            for i, (company, age) in enumerate([
                ("甲科技", 4), ("甲科技", ex.SAME_COMPANY_DAYS + 1), ("甲科技", None),
                ("乙科技", ex.SAME_COMPANY_DAYS + 1), ("乙科技", None),
                ("某知名公司", 1), ("某知名公司", None), ("丙科技", None),
            ]):
                url = f"https://www.liepin.com/job/{1100000000+i}.shtml"
                entries[url] = dict(entry(url, f"岗位{i}", 81), company=company)
                if age is not None:
                    ages[url] = age
            _mk(root, entries, {})
            ledger = root / "users" / "张三" / "job_search_tracker.csv"
            today = dt.date.today()
            for url, age in ages.items():
                date = (today - dt.timedelta(days=age)).isoformat()
                tracker.set_status(ledger, None, entries[url], "applied", date)
            with (patch.object(ex, "ROOT", root), patch.object(ex, "OUT_DIR", out),
                  patch.object(ex, "PDF_DIR", out / "pdf"),
                  patch.object(ex, "cluster_key", wraps=fu.cluster_key) as cluster,
                  patch.object(ex, "_days_since", wraps=ex._days_since) as parse):
                self.assertEqual(ex.main(show_next_step=False), 0)
                self.assertCountEqual([c.args[0] for c in cluster.call_args_list],
                                      [e["company"] for e in entries.values()])
                for age in set(ages.values()):
                    parse.assert_any_call((today - dt.timedelta(days=age)).isoformat(), today)
            jobs = json.loads((out / "data.json").read_text(encoding="utf-8"))["jobs"]
            self.assertEqual({j["url"] for j in jobs if j.get("applied")}, set(ages))
            self.assertEqual({j["title"] for j in jobs}, {e["title"] for e in entries.values()})
            self.assertEqual({j["title"]: j["sameCompanyWarn"] for j in jobs if "sameCompanyWarn" in j},
                             {"岗位2": ex.same_company_note(2, 4),
                              "岗位4": ex.same_company_note(1, ex.SAME_COMPANY_DAYS + 1)})


class TheReadoutSaysItWhereHeDecides(unittest.TestCase):
    """句子 2026-08-24 搬去 Python 拼了（`same_company_note`），这里只剩
    「渲不渲染、渲在哪」。措辞本身归 `..._has_no_clock.py`。"""

    def _seg(self) -> str:
        jsx = re.sub(r"\{/\*.*?\*/\}", "", JR, flags=re.S)
        block, = re.findall(r"\{job\.sameCompanyWarn\s*&&\s*\(.*?\)\}", jsx, re.S)
        return block

    def test_the_line_exists(self):
        self.assertIn("{job.sameCompanyWarn}", JR)

    def test_it_is_rendered_as_a_warning(self):
        self.assertIn('className="readout-facts warn"', self._seg())

    def test_the_two_costs_are_still_said_somewhere(self):
        """广撒网和撞单不是一回事。句子换了个地方拼，两条都不许丢。"""
        import export_web_data as _ex
        got = _ex.same_company_note(5, 3)
        self.assertIn("在刷屏", got)
        self.assertIn("撞成重复候选人", got)

    def test_it_says_what_to_actually_do(self):
        """「有风险」不是行动。要说清投之前该做哪一件事。"""
        import export_web_data as _ex
        self.assertIn("先确认他没把你报备到同一家",
                      _ex.same_company_note(5, 3))

    def test_it_hides_at_zero(self):
        self.assertIn("{job.sameCompanyWarn && (", self._seg())

    def test_only_the_job_readout_renders_the_warning(self):
        components = ROOT / "web" / "src"
        consumers = {p.name for p in components.rglob("*.tsx")
                     if re.search(r"\.sameCompanyWarn\b", p.read_text(encoding="utf-8"))}
        self.assertEqual(consumers, {"JobReadout.tsx"})
        self.assertIn("{job.sameCompanyWarn}", self._seg())

    def test_the_type_declares_it(self):
        self.assertIn("sameCompanyWarn?: string;", TYPES)


class TheHelperItLeansOnStillBehaves(unittest.TestCase):
    """整条改动建立在 `cluster_key` 上。它变了，上面全部要重看。"""

    def test_a_real_company_clusters(self):
        self.assertEqual(fu.cluster_key("甲科技"), "甲科技")

    def test_an_anonymised_string_does_not(self):
        for s in ("某知名公司", "某上海互联网公司"):
            with self.subTest(s=s):
                self.assertEqual(fu.cluster_key(s), "",
                                 f"「{s}」被当成了一家公司")

    def test_empty_does_not(self):
        self.assertEqual(fu.cluster_key("  "), "")

    def test_cluster_keys_trim_whitespace_without_joining_distinct_employers(self):
        self.assertEqual(fu.cluster_key("  甲科技 "), fu.cluster_key("甲科技"))
        self.assertNotEqual(fu.cluster_key("甲科技"), fu.cluster_key("甲科技服务"))
        self.assertFalse(fu.cluster_key(" 某知名公司 "))


class TheAfterTheFactWarningIsUntouched(unittest.TestCase):
    """投前这条是**补**的，不是替。投完之后那条一个字都不能少。"""

    def test_followups_still_groups_by_company(self):
        self.assertRegex(" ".join(FU.split()),
                         r"这家你\{where\}投了 \{size\[k\]\} 个岗")

    def test_followups_still_warns_about_cross_channel(self):
        self.assertIn("用人方那边可能撞成重复候选人", FU)

    def test_followups_still_keeps_the_channel_in_the_key(self):
        """猎聘和 BOSS 是两个 app，一条消息发不到两边。"""
        self.assertIn('return (c, ch, 0) if c else ("", "", i + 1)', FU)


if __name__ == "__main__":
    unittest.main()
