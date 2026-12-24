# -*- coding: utf-8 -*-
"""04 的「蓄水池嫌疑」自己给自己下过一道封条，而没有任何东西回来揭。

那一行原来写着：

> ⚠️ **这条要等 `date` 真的会更新之后才算得出来** —— `job-scrape.md` Step 4
> 刚加上「查重命中时更新 `date`」那条规则，在那之前抓的岗，`date` 从首次抓到
> 起就冻着（实测 259 个有日期的岗，`date` 一律早于 `first_seen`）。
> **算不出来就写「无」。**

**封条当时是对的。** 问题是它没有解封条件 —— 没有任何东西会告诉你规则什么时候
真的生效了。实测 2026-08-24：

    2637 个岗，259 个同时有这两个日期（10%，`date` 只有猎聘给）
        223 个   date 早于 first_seen   首次抓到之后再没被顶上去
         34 个   同一天
          2 个   date 晚于 first_seen   ← 就是这条要抓的形状，都晚 2 天

也就是说 `job-scrape.md` Step 4 那条规则**已经生效**，而 04 还在让执行者一律
写「无」。一整行真伪信号永久躺平。

## 这不是「实测数过期」那一类，它更隐蔽

`test_measured_numbers_carry_their_date` 卡的是「有没有带日期」——那一行连
日期都没带，可它躲得过去（它落在存量基线里）。而就算带了日期也不够：
**带日期的过期数仍然是过期数**，只是过期得可追溯。

真正能兜住的只有**拿真库现算**。所以这一轮加的是审计里的一条检查，
两个方向都报：

    一个都算不出来 → 说清封条还成立，别让人以为规则在跑
    算得出来了     → 说清它解冻了，并给出现在的分布

## 为什么判「留意」不判「要修」

数据没脏。脏的是文档里那个数，而它过期与否只有现算才知道 ——
这正是 `audit_pipeline` 存在的理由（它开头就写着「这些是规则漏洞，不是数据脏
——单元测试用构造数据测不出来」）。
"""
import datetime as dt
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
from _live import user_or_skip  # noqa: E402
import audit_pipeline as ap  # noqa: E402

EVAL = (ROOT / "workflows" / "reference"
        / "04-job-evaluation.md").read_text(encoding="utf-8")
SCRAPE = (ROOT / "workflows" / "job-scrape.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*(?:>|#:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


def row() -> str:
    entry, = [s for s in EVAL.splitlines() if s.startswith("|") and "蓄水池" in s and "first_seen" in s]
    return entry


class TheSealIsGone(unittest.TestCase):
    def test_only_observed_date_pairs_are_evidence(self):
        r = flat(row()).replace("*", "").replace("`", "")
        self.assertRegex(r, r"date[^。]*晚于[^。]*first_seen")
        self.assertRegex(r, r"date[^。]*猎聘")
        self.assertRegex(r, r"(?:两|双).*日期[^。]*齐[^。]*判[^。]*无")
        self.assertRegex(r, r"(?:不要|禁止|不得)[^。]*(?:编|猜|推测)")
        self.assertRegex(r, r"晚.*天数.*越.*嫌疑越重")
        self.assertNotRegex(r, r"算不出来|一律早于|不能计算")

    def test_duplicate_refresh_preserves_first_seen_and_decisions(self):
        section, = [s for s in re.split(r"(?m)^### ", SCRAPE)
                    if "first_seen" in s and "04-job-evaluation.md" in s and "用户决定" in s]
        self.assertRegex(section, r"同一链接和标题[^。]*更新[^。]*date[^。]*保留[^。]*first_seen[^。]*评分[^。]*用户决定")
        self.assertIn("04-job-evaluation.md", section)
        self.assertIn("job-scrape.md", row())


class TheAuditRecomputesIt(unittest.TestCase):
    """**光改文档不够** —— 那个数下次照样会过期，而没人会注意到。"""

    def test_the_check_is_registered(self):
        self.assertIn(ap.check_pool_signal_is_computable,
                      [fn for _, fn in ap.CHECKS])

    def test_it_reports_on_the_real_library(self):
        got = ap.check_pool_signal_is_computable(*ap.load(
            user_or_skip()))
        if not got:
            self.skipTest("样本太小")
        self.assertEqual(len(got), 1, "两个方向应该只报一条")

    def test_threshold_and_signal_change_on_the_same_jobs(self):
        jobs = {i: dict(date="2030-01-01", first_seen="2030-01-02") for i in range(29)}
        jobs[29] = dict(date="invalid", first_seen="2030-01-02")
        self.assertEqual(ap.check_pool_signal_is_computable(jobs, {}), [])
        jobs[29]["date"] = "2030-01-02"
        frozen, = ap.check_pool_signal_is_computable(jobs, {})
        self.assertEqual(frozen[0], "warn")
        self.assertIn("job-scrape.md", frozen[2])
        self.assertRegex(frozen[2], "没有.*晚于|未观测|没有依据")
        jobs[0]["date"] = "2030-01-09"
        active, = ap.check_pool_signal_is_computable(jobs, {})
        self.assertEqual(active[0], "warn")
        self.assertNotEqual(frozen[1], active[1])
        self.assertIn("职位真伪信号", active[2])
        self.assertRegex(active[2], r"1 个 .*晚于.*7 天.*1 个同一天")


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：那两个日期真的都在，而且封条真的该揭了。"""

    def _pairs(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        f = (ROOT / "users" / p.read_text(encoding="utf-8").strip()
             / "job_scraper" / "seen_jobs.json")
        if not f.is_file():
            self.skipTest("还没有职位库")
        seen = json.loads(f.read_text(encoding="utf-8"))["seen"]

        def d(x):
            try:
                return dt.date.fromisoformat(str(x)[:10])
            except (TypeError, ValueError):
                return None
        out = [(d(e.get("date")), d(e.get("first_seen")))
               for e in seen.values() if isinstance(e, dict)]
        out = [(a, b) for a, b in out if a and b]
        if len(out) < 30:
            self.skipTest("样本太小")
        return out

    def test_the_rule_really_fired_at_least_once(self):
        """**这是揭封条的全部依据。** 一个都没有就该把那句话改回去。"""
        n = sum(1 for a, b in self._pairs() if a > b)
        self.assertGreater(
            n, 0, "没有一个 `date` 晚于 `first_seen` —— 封条其实没揭，"
                  "去把 04 那一行改回「算不出来就写「无」」")

    def test_coverage_and_refresh_counts_match_the_library(self):
        pairs = self._pairs()
        report, = ap.check_pool_signal_is_computable(*ap.load(user_or_skip()))
        later = [(a - b).days for a, b in pairs if a > b]
        self.assertRegex(report[2], rf"\b{len(pairs)} 个同时")
        self.assertRegex(report[2], rf"\b{len(later)} 个 .date. 晚于")
        self.assertIn(f"{max(later)} 天", report[2])


if __name__ == "__main__":
    unittest.main()
