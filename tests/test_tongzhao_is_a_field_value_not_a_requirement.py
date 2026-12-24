# -*- coding: utf-8 -*-
"""32% 的库带着「统招本科」这个字段值，而 04 说「仅限统招全日制」算硬门。

实测 2026-08-24 一个真实职位库（2637 个岗）：

    本科        908  (34%)
    统招本科    864  (32%)   ← 全部来自同一家平台，另外几家一个都没有
    硕士        245  ( 9%)
    学历不限    225  ( 8%)

864 家用人方不会不约而同地在 JD 里加同一句限定。**那是那家平台筛选项的一个
取值**，不是这 864 家各自提的要求。而 04 那张硬门表写着「『仅限统招全日制』算」
—— 照字段判，一次杀掉三分之一的库。

## 粗筛层早就判对了，只是那条规则执行者读不到

`tools/prescreen.py` 的注释写着：

> 「统招本科」与「本科」同级：候选人是不是「统招」往往有歧义
> （境外院校、专升本、非全日制都算不清），那属于判断，不属于机械匹配，
> 这里只标注、不否掉。

**但那是 Python 注释。** 做深评的执行者读的是 `04-job-evaluation.md`，
那儿此前只有相反的那半句。一个流程两条相反的规则，而只有一条他读得到 ——
这个仓库点过名的那一类。

## 第二件事：境外学历算不算「统招」

`04` 此前**全文 0 次**提到境外学历，而它对一整类候选人（海归）是决定性的：

    字面上不算   「统招」是国内普通高考招生体系的属性
    实际意图     写「统招全日制」的 JD 要排除的是非全日制那一类
                 （自考 / 成考 / 函授 / 网络教育 / 在职研究生）
    例外         国企 / 事业单位 / 考编 / 校招网申按字段做形式审查，对不上真过不了

所以判 FLAG 不判 FAIL，那几类形式审查的除外 —— 而且要写明是形式审查卡的，
不是学历不够。两种说法对他下一步该做什么完全不同。

## 为什么不另起一节

`04` 已经有「⚠️ 判据只认 JD 正文，不认列表页字段」。那条讲的是**字段与正文冲突**
时听谁的；这两条讲的是它没覆盖的两件事，所以挂在它底下，不再开一个平级标题。
"""
import collections
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
EVAL = (ROOT / "workflows" / "reference"
        / "04-job-evaluation.md").read_text(encoding="utf-8")
PRE = (ROOT / "tools" / "prescreen.py").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*(?:>|#:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


class TheFieldValueIsNotARequirement(unittest.TestCase):
    def test_field_is_not_an_exclusive_requirement(self):
        from tests._batch_rules import section
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import prescreen as ps
        rule = flat(section(EVAL, "eduLevel", "统招本科", "函授"))
        self.assertRegex(rule, r"eduLevel[^。]*统招本科[^。]*按「?本科")
        self.assertRegex(rule, r"正文[^。]*(?:原样|原话|引用)[^。]*仅限统招全日制")
        self.assertRegex(rule, r"(?:引不出|没有|缺少)[^。]*原话[^。]*不[^。]*门")
        for example in ("自考", "成考", "函授", "网络教育"):
            self.assertIn(example, rule)
        self.assertRegex(rule, r"优先[^。]*不[^。]*门")
        self.assertEqual(ps.edu_rank("统招本科"), ps.edu_rank("本科"))
        for degree in ("统招本科", "本科"):
            self.assertIsNone(ps.rule_edu({"eduLevel": degree}, "本科"))
            self.assertTrue(ps.rule_edu({"eduLevel": degree}, "大专"))

    def test_the_overseas_branch_distinguishes_formal_checks(self):
        from tests._batch_rules import section
        rule = flat(section(EVAL, "境外学历", "学历认证", "形式审查"))
        self.assertRegex(rule, r"层次等同[^。]*不[^。]*统招")
        self.assertRegex(rule, r"排除[^。]*非全日制")
        self.assertRegex(rule, r"判 FLAG[^。]*不判 FAIL")
        self.assertRegex(rule, r"profile[^。]*学历认证[^。]*确认")
        for sector in ("国企", "事业单位", "考编", "校招网申"):
            self.assertIn(sector, rule)
        self.assertRegex(rule, r"判 FAIL[^。]*形式审查[^。]*不[^。]*学历")

    def test_education_row_points_to_both_exceptions(self):
        row, = [line.replace("*", "") for line in EVAL.splitlines()
                if "eduLevel" in line and re.match(r"^\|\s*\**学历与院校\**\s*\|", line)]
        for case in ("境外学历", "统招本科"):
            self.assertIn(case, row)
        self.assertRegex(row, r"本科及以上[^。]*不算硬卡")
        self.assertRegex(row, r"专业不符[^。]*不算")


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：那个取值真的占三分之一，真的只有一家平台给。"""

    def _seen(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        f = (ROOT / "users" / p.read_text(encoding="utf-8").strip()
             / "job_scraper" / "seen_jobs.json")
        if not f.is_file():
            self.skipTest("还没有职位库")
        seen = json.loads(f.read_text(encoding="utf-8"))["seen"]
        if len(seen) < 500:
            self.skipTest("库太小，说不出话")
        return [e for e in seen.values() if isinstance(e, dict)]

    def test_the_value_is_a_large_share(self):
        rows = self._seen()
        n = sum(1 for e in rows if (e.get("eduLevel") or "") == "统招本科")
        self.assertGreater(
            n, len(rows) * 0.1,
            f"「统招本科」只剩 {n}/{len(rows)} —— 这一节引的 32% 过时了，去更新")

    def test_it_comes_from_exactly_one_portal(self):
        """**这是「它是平台取值不是要求」全部的证据。** 多家都给就要重看。

        ⚠️ **按平台数，不按 `portal` 字段的字面值数。** 一个平台可以有多条通道
        （猎聘就是 `liepin-search` + `liepin-browser`），同一家的两条通道给出
        同一个取值**恰恰是它属于平台字段的证据**，而原来那句 `Counter(portal)`
        会把它读成「两家平台都在给」，反过来推翻这一节。
        2026-08-25 撞上：猎聘浏览器通道第一次进常规轮次，这条当场红了，
        而证据本身一点没变（`liepin-search` 765 + `liepin-browser` 13，全是猎聘）。
        """
        rows = self._seen()
        sys.path.insert(0, str(ROOT / "tools"))
        from portal_budget import site_of
        c = collections.Counter(site_of(e.get("portal") or "?") for e in rows
                                if (e.get("eduLevel") or "") == "统招本科")
        self.assertEqual(
            len(c), 1,
            f"这个取值现在有多家平台在给：{c.most_common()} —— "
            f"那它可能真是要求，这一节的判据要重看")

    def test_the_deep_evals_did_not_mass_kill_on_it(self):
        """**现在没杀，是运气不是规则。** 哪天真开始杀，这条会红。"""
        rows = [e for e in self._seen()
                if (e.get("eduLevel") or "") == "统招本科"]
        killed = sum(1 for e in rows
                     if "FAIL" in str(e.get("rank_verdict") or "")
                     and "统招" in json.dumps(e.get("rank_breakdown") or {},
                                            ensure_ascii=False))
        self.assertLess(
            killed, len(rows) * 0.05,
            f"{killed}/{len(rows)} 个岗因为「统招」被判死 —— "
            f"04 这一节没被执行，去看 /job-rank 的提示里带没带它")


if __name__ == "__main__":
    unittest.main()
