# -*- coding: utf-8 -*-
"""`--jobage` 把没有日期的卡片一起丢掉了，而且**一声不吭**。

猎聘接口的 `pubTime` 参数是哑的（传「一天内」照样返回两年前的职位），所以 CLI
在客户端按更新时间过滤。那一行是：

    return cards.filter((c) => c.date !== null && c.date >= cutoffISO)

**`c.date !== null` 这一半从来没人提过。** 而 `refreshTime` 不是每张卡都有：
实测活动用户 2026-08-23，职位库里 2232 个猎聘岗**只有 259 个带日期（12%）**。

丢掉没日期的本身是保守的选择（无从验证新鲜度），错的是**不报数**。
CLI 的 `meta` 里连解析失败都报（`skipped`，注释还写着「非 0 就是信号」），
唯独 `--jobage` 丢了多少没有出口。

## 两种被丢掉的，指向相反的动作

| | 意思 | 该做什么 |
|---|---|---|
| `droppedTooOld` | 有日期、早于截止日 | 过滤器在干活。这个词确实挖到底了 |
| `droppedNoDate` | **压根没日期** | 丢掉的可能全是新岗 —— 这一轮别传 `--jobage` |

只报一个总数会把这两件事混成一件。

## 不报的代价在下游

`query_yield` 按实测产出剪掉「挖空的词」。一个词的结果**全因缺日期被丢光**，
它会被当成挖空剪掉 —— 而那是误判，那个词可能正好命中一批没标日期的新岗。

这是这个仓库反复立的同一条规矩：**不许沉默的截断，数给出来、停不停由人定**
（`greeting_problems` 的「还有 N 条同类的」、`query_yield` 的「数给你，
停不停你定」、审计的「没查的」那一节都是它）。
"""
import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / ".agents" / "skills" / "liepin-search" / "cli"
SEARCH = (CLI / "src" / "commands" / "search.ts").read_text(encoding="utf-8")
SKILL = (ROOT / ".agents" / "skills" / "liepin-search"
         / "SKILL.md").read_text(encoding="utf-8")
SCRAPE = (ROOT / "workflows" / "job-scrape.md").read_text(encoding="utf-8")


class TheFilterCountsWhatItDrops(unittest.TestCase):
    def test_it_returns_the_two_counts(self):
        self.assertIn("export interface AgeFilterResult", SEARCH)
        for f in ("tooOld: number", "noDate: number"):
            with self.subTest(f=f):
                self.assertIn(f, SEARCH)

    def test_it_no_longer_returns_a_bare_array(self):
        i = SEARCH.index("export function filterByAge(")
        sig = SEARCH[i:SEARCH.index("{", SEARCH.index("): ", i))]
        self.assertIn("AgeFilterResult", sig,
                      "还是直接返回数组 —— 丢了多少没有出口")

    def test_the_two_are_counted_separately(self):
        i = SEARCH.index("export function filterByAge(")
        body = SEARCH[i:SEARCH.index("\n}", i)]
        self.assertIn("noDate++", body)
        self.assertIn("tooOld++", body)

    def test_no_filtering_when_the_flag_is_off(self):
        """不传 `--jobage` 时一个都不该丢，两个计数也该是 0。"""
        i = SEARCH.index("export function filterByAge(")
        body = SEARCH[i:SEARCH.index("\n}", i)]
        self.assertIn("return { cards, tooOld: 0, noDate: 0 }", body)

    @staticmethod
    def _age_results(exe):
        script = """
            import {filterByAge} from './src/commands/search.ts'
            const cards = [{id:'a', date:null}, {id:'b', date:'2001-01-01'}]
            const now = Date.UTC(2030, 0, 1)
            console.log(JSON.stringify([false,true].map(retry => filterByAge(cards,14,now,retry))))
        """
        r = subprocess.run([exe, "-"], input=script, cwd=CLI, capture_output=True, encoding="utf-8",
                           check=True, timeout=30)
        return json.loads(r.stdout)


class TheCountsReachTheCaller(unittest.TestCase):
    def test_meta_carries_both(self):
        i = SEARCH.index("meta: {")
        seg = SEARCH[i:SEARCH.index("results: cards", i)]
        self.assertIn("droppedTooOld: aged.tooOld", seg)
        self.assertIn("droppedNoDate: aged.noDate", seg)

    def test_the_existing_meta_fields_survive(self):
        i = SEARCH.index("meta: {")
        seg = SEARCH[i:SEARCH.index("results: cards", i)]
        for f in ("count: cards.length", "totalPage", "hasNext",
                  "skipped: parsed.skipped"):
            with self.subTest(f=f):
                self.assertIn(f, seg)

    def test_the_limit_still_applies_after_the_age_filter(self):
        """顺序不能反 —— 先截断再按年龄过滤会让 `--limit` 名不副实。"""
        i = SEARCH.index("const aged = filterByAge(")
        seg = SEARCH[i:i + 300]
        self.assertLess(seg.index("let cards = aged.cards"),
                        seg.index("cards.slice(0, opts.limit)"))


class TheBehaviourIsRight(unittest.TestCase):
    """光看源码不够 —— 真跑一遍 TS 侧那份守卫。"""

    def test_the_bun_suite_covers_it(self):
        f = CLI / "tests" / "age-filter-reports-what-it-drops.test.ts"
        self.assertTrue(f.is_file(), "TS 侧没有对应的守卫")
        src = f.read_text(encoding="utf-8")
        for w in ("noDate", "tooOld", "recoveredNoDate"):
            with self.subTest(w=w):
                self.assertIn(w, src)

    def test_the_old_timezone_test_was_updated(self):
        """返回类型变了，那份既有测试要跟着改 —— 否则它测的是旧契约。"""
        src = (CLI / "tests" / "timezone.test.ts").read_text(encoding="utf-8")
        self.assertIn("result.cards.length", src)
        self.assertNotIn("expect(result.length)", src)

    def test_it_actually_runs(self):
        """**这一条是真跑。** 上面几条只读源码，读不出「它跑不跑得对」。
        没有 bun 就跳过 —— 本仓库不把 bun 做成必需（见
        `test_docs_do_not_make_bun_mandatory`）。"""
        import shutil
        # **要用 `which` 解析出的完整路径。** Windows 上 bun 装成 `bun.CMD`，
        # 直接给 `"bun"` 时 `shutil.which` 找得到、`subprocess` 起不来
        # （WinError 2）—— 实测就是这么红的。
        exe = shutil.which("bun")
        if not exe:
            self.skipTest("没有 bun")
        r = subprocess.run(
            [exe, "test", "tests/age-filter-reports-what-it-drops.test.ts",
             "tests/timezone.test.ts"],
            shell=False if not exe.lower().endswith((".cmd", ".bat")) else True,
            cwd=CLI, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=300)
        self.assertEqual(r.returncode, 0, (r.stdout or "") + (r.stderr or ""))
        self.assertRegex((r.stdout or "") + (r.stderr or ""), r"0 fail")
        strict, retry = TheFilterCountsWhatItDrops._age_results(exe)
        self.assertEqual((strict["cards"], strict["noDate"], strict["tooOld"]), ([], 1, 1))
        self.assertEqual([card["id"] for card in retry["cards"]], ["a"])
        self.assertEqual((retry["tooOld"], retry["recoveredNoDate"]), (1, 1))


class TheDocsSayIt(unittest.TestCase):
    def test_the_skill_explains_both_counts(self):
        self.assertRegex(SKILL, r"droppedTooOld[^。\n]*(?:太旧|超期|过期)")
        self.assertRegex(SKILL, r"droppedNoDate[^。\n]*(?:没日期|缺日期|无日期)[^。\n]*(?:丢|过滤)")
        self.assertRegex(SKILL, r"droppedNoDate[^。]*(?:别传|移除|不传)[^。]*--jobage")

    def test_scrape_preserves_undated_results(self):
        sections = re.split(r"(?m)^\d+\. ", SCRAPE)
        seg, = [s for s in sections if "droppedNoDate" in s and "--retry-undated" in s]
        self.assertIn("droppedTooOld", seg)
        self.assertRegex(seg, r"(?:检查|查看|关注|核对)[^。]*droppedNoDate")
        self.assertRegex(seg, r"缺日期[^。]*(?:别传|跳过|不传)[^。]*--jobage[^。]*(?:再跑|重试)")
        self.assertRegex(seg, r"--jobage\s+14\s+--retry-undated")
        self.assertIn("recoveredNoDate", seg)
        self.assertRegex(seg, r"(?:不知道|未知|不明)[^。]*(?:不要|不能|不得)[^。]*0")

    def test_pruning_needs_evidence_of_poor_yield(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import query_yield as qy
        rows = [dict(fit="low") for _ in range(qy.DEAD_MIN_N)]
        def dead(entries):
            return [q for q, *_ in qy.dead_ends({"设计": {"猎聘": entries}})]
        self.assertEqual(dead([]), [])
        self.assertEqual(dead(rows[:-1]), [])
        self.assertEqual(dead(rows), ["设计"])
        self.assertEqual(dead(rows + [dict(rank_verdict="强匹配")]), [])


if __name__ == "__main__":
    unittest.main()
