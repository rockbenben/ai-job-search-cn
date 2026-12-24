# -*- coding: utf-8 -*-
"""「自己再扫一眼 JD 正文」—— 2581 份正文，扫哪几个没人说。

`dupOf` 的键是「公司字符串 + JD 正文前 300 字」。**带公司是对的**：同一份 JD
模板真的会被不同雇主原样复用，只按正文归并会把两个真岗合成一个、在页面上
整条抹掉一个（`export_web_data` 那段注释记了实测撞上的那次）。这条裁定不动。

代价是「同一个岗被两家猎头各自脱敏成不同公司名」认不出来，而 `job-apply.md`
对这批的交代是「选岗时**自己再扫一眼 JD 正文**……同一个岗别打两次招呼：
两边猎头撞车对候选人是减分的」。规则对，**可它没说扫哪几个**。

实测活动用户 2026-08-25：

    JD 正文前 300 字一字不差的组      66 组 / 156 个岗
    └ 公司名相同（已归并 dupOf）       22 组
    └ **公司名不同（故意没并）**       44 组 / 100 个岗
       └ 两条以上都还活着的            12 组 / 27 个岗
       └ **已经出过整套材料的**         11 个岗

而算这件事的数据导出器**刚算完就扔了**（正文前缀哈希就在同一个循环里）。

当天面板上「可以投」的前六里，「智能体软件需求专家」并排挂着两条
（某大型整车制造公司 96-144 万 / 某上海整车制造上市公司 63-91 万），
两条都是「值得投」，其中一条材料就绪等着发。

## 只标不并

判不了：可能是一个岗两家猎头在代招（只该投一个），也可能是两家公司套了
同一份模板（两个都该投）——两种的下一步正好相反。所以摆出来给人看，
不归并、不隐藏、不替他决定。判不出来时按「两个都跑」办：多花一次工时，
好过少投一个真岗。
"""
import hashlib
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
from _live import user_or_skip  # noqa: E402
import _cli  # noqa: E402
import _srcscan  # noqa: E402
from jsx import element_color  # noqa: E402

APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")
TYPES = (ROOT / "web" / "src" / "types.ts").read_text(encoding="utf-8")
READOUT = (ROOT / "web" / "src" / "components"
           / "JobReadout.tsx").read_text(encoding="utf-8")
CSS = (ROOT / "web" / "src" / "theme" / "cockpit.css").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*(?:>|#:?|//:?|\*)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


class ItComputesTheGroup(unittest.TestCase):
    def test_same_body_different_companies_are_cross_linked_not_merged(self):
        import io
        from contextlib import redirect_stdout
        from tests.test_dup_grouping import entry, _export, DESC, ex
        entries = {}
        details = {}
        for i, company in enumerate(("甲科技", "乙科技", "甲科技", "丙科技", "丁科技")):
            url = f"https://example.org/{i}"
            row = dict(entry(url, "职位" if i < 3 else f"职位{i}", 90-i, f"20-{30+i}k·14薪"), company=company)
            entries[url] = row
            if i != 4:
                details[ex.stable_id(url, row["title"])] = DESC if i != 3 else "其他职责" * 70
        with redirect_stdout(io.StringIO()) as output:
            jobs = _export(entries, details)
        self.assertEqual(len(jobs), len(entries))
        merged, = [j for j in jobs if j.get("dupOf")]
        self.assertEqual(merged["company"], "甲科技")
        visible = [j for j in jobs if not j.get("dupOf")]
        self.assertEqual(len(visible), 4)
        by_company = {j["company"]: j for j in visible}
        for a, b in (("甲科技", "乙科技"), ("乙科技", "甲科技")):
            peer = by_company[b]
            self.assertEqual(by_company[a]["sameJd"], [{k: peer[k] for k in ("url", "company", "salary", "score")}])
        for job in (merged, by_company["丙科技"], by_company["丁科技"]):
            self.assertNotIn("sameJd", job)
        self.assertRegex(output.getvalue(), r"JD[^。\n]*公司名不同[^。\n]*2 个岗[^。\n]*投之前")

    def test_separate_contracts_for_cross_links_and_merged_postings(self):
        link, = [line for line in TYPES.splitlines() if "sameJd?:" in line]
        for field in ("url", "company", "salary", "score"):
            self.assertIn(f"{field}:", link)
        self.assertIn("duplicates?:", TYPES)


class ThePanelShowsIt(unittest.TestCase):
    def test_the_readout_renders_it(self):
        """钉整个开花括号 —— 只判条件本身，前面加个 `false &&` 照样绿
        （变异实测过）。"""
        self.assertIn("{job.sameJd && job.sameJd.length > 0 && (", READOUT)

    def test_it_states_both_readings_and_the_action(self):
        i = READOUT.index("job.sameJd && job.sameJd.length > 0")
        seg = flat(READOUT[i:i + 1200])
        self.assertRegex(seg, r"公司写的却不是同一家")
        self.assertRegex(seg, r"真是同一个就只投一个，两边都投会撞单")

    def test_it_links_out_so_he_can_compare(self):
        """只说「另有 N 个」他没法核 —— 得点得开。"""
        i = READOUT.index("job.sameJd && job.sameJd.length > 0")
        seg = READOUT[i:i + 1200]
        self.assertIn("href={d.url}", seg)
        self.assertIn("d.company", seg)

    def test_it_is_marked_as_something_to_watch(self):
        """这句话拿到的是琥珀（「要留意」），不是安抚色也不是判定色。

        原来锚的是「条件表达式之后 400 个字符里有没有 `var(--caution)`」。
        2026-09-30 把这条静态颜色从 inline style 收进 `.act-note.is-warn`，
        窗口里再也没有那个字串——**而颜色一个字没变**，证人却红了。
        窗口和「颜色写在哪」都不能当锚，所以改问：包着这句话的元素最终是什么色。
        内联与 class 两条路都由 `jsx.element_color` 认（一份实现，两处共用）。
        """
        i = READOUT.index("job.sameJd && job.sameJd.length > 0")
        seg = _srcscan.strip_comments(READOUT[i:])   # 注释里也写着这句话，先剥
        color = element_color(seg, "公司写的却不是同一家", CSS)
        self.assertEqual(color, "var(--caution)",
                         "「另有 N 家同 JD」是要留意，不是安抚（灰）也不是不满足（红）")

    def test_the_merged_one_still_renders(self):
        """这一条是加的，`duplicates` 那条一个字不许动。"""
        self.assertIn("job.duplicates && job.duplicates.length > 0", READOUT)
        self.assertIn("这个岗在别处也挂着，价不一样：", READOUT)

    def test_no_markdown_leaks_into_the_node(self):
        """这句字进的是纯文本节点（AGENTS.md 末尾那条）。"""
        i = READOUT.index("这个岗的职位描述和另外")
        self.assertNotIn("**", READOUT[i:i + 400])


class TheWorkflowPointsAtTheList(unittest.TestCase):
    def test_review_uses_snapshot_and_preserves_unresolved_jobs(self):
        block, = [b for b in re.split(r"(?m)^#{1,4} ", APPLY) if "`sameJd`" in b]
        text = flat(block).replace("**", "")
        for condition in (
            r"job_scraper/dashboard/data\.json",
            r"同一个岗[^。]*猎头[^。]*不同公司名[^。]*dupOf",
            r"面板[^。]*(?:职位描述|JD)[^。]*(?:一字不差|相同|一样)",
            r"跨公司[^。]*(?:只标不并|不合并|不归并)",
            r"同一个岗[^。]*只(?:跑|投|处理)一个[^。]*年包",
            r"(?:两家|不同)公司[^。]*模板[^。]*两个都",
            r"(?:判不出|无法确认|不确定)[^。]*两个都",
        ):
            with self.subTest(condition=condition):
                self.assertRegex(text, condition)
        self.assertNotRegex(text, r"(?:选岗时|逐岗)自己再扫一眼 JD")
        self.assertIn("job.sameJd.length", READOUT)

    def test_the_mirror_directory_convention_survives(self):
        self.assertIn("同岗重复挂牌.md", APPLY)


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：拿真库重做一遍这个分组，再和导出的那份对账。"""

    def _data(self):
        p = ROOT / "web" / "public" / "data.json"
        if not p.is_file():
            self.skipTest("还没导出过面板数据")
        return json.loads(p.read_text(encoding="utf-8"))

    def _regroup(self):
        """照导出器同一套口径重算：正文前 300 字、<80 字不参与。"""
        d = self._data()
        user = user_or_skip()
        det = ROOT / "users" / user / "job_scraper" / "details"
        if not det.is_dir():
            self.skipTest("还没抓过 JD 正文")
        by = {}
        for j in d["jobs"]:
            f = det / f"{j['id']}.json"
            if not f.is_file():
                continue
            try:
                desc = json.loads(f.read_text(encoding="utf-8")).get("description") or ""
            except json.JSONDecodeError:
                continue
            norm = re.sub(r"\s+", "", desc)[:300]
            if len(norm) < 80:
                continue
            by.setdefault(hashlib.sha1(norm.encode("utf-8")).hexdigest(), []).append(j)
        groups = {k: v for k, v in by.items() if len(v) > 1}
        if len(groups) < 5:
            self.skipTest("同文的组太少，说不出话来")
        return d, groups

    def test_the_deliberately_unmerged_set_is_not_empty(self):
        """**这是整条的支点。** 一个都没有时，这一节没有存在的理由。"""
        _d, groups = self._regroup()
        cross = [v for v in groups.values()
                 if len({(x.get("company") or "").strip() for x in v}) > 1]
        self.assertGreater(len(cross), 5,
                           f"只有 {len(cross)} 组同文不同名 —— 这一节的论点要重看")

    def test_dup_of_really_does_not_catch_them(self):
        """归并的和这一批是两批人 —— 交集大了说明其中一条口径写错了。"""
        _d, groups = self._regroup()
        cross = [v for v in groups.values()
                 if len({(x.get("company") or "").strip() for x in v}) > 1]
        merged = sum(1 for v in cross for x in v if x.get("dupOf"))
        total = sum(len(v) for v in cross)
        self.assertLess(merged, total * 0.5,
                        f"{merged}/{total} 已经被 dupOf 并掉了 —— 那两套口径开始重叠")

    def test_the_export_flagged_them(self):
        d, groups = self._regroup()
        flagged = {j["id"] for j in d["jobs"] if j.get("sameJd")}
        self.assertTrue(flagged, "导出的那份里一个都没标")
        want = {x["id"] for v in groups.values()
                for x in v if not x.get("dupOf")
                if len({(y.get("company") or "").strip()
                        for y in v if not y.get("dupOf")}) > 1}
        missing = want - flagged
        self.assertEqual(missing, set(), f"{len(missing)} 个该标没标")

    def test_nothing_got_hidden(self):
        """**只标不并。** 被标出来的岗一个都不许带上 `dupOf`。"""
        d = self._data()
        bad = [j["id"] for j in d["jobs"] if j.get("sameJd") and j.get("dupOf")]
        self.assertEqual(bad, [], f"{len(bad)} 个既被标又被并了")

    def test_it_never_points_at_the_same_company(self):
        d = self._data()
        bad = []
        for j in d["jobs"]:
            me = (j.get("company") or "").strip()
            for x in j.get("sameJd") or []:
                self.assertNotEqual(x["url"], j.get("url"))
                if (x.get("company") or "").strip() == me:
                    bad.append(j["id"])
        self.assertEqual(bad, [], f"{len(bad)} 个指向了同名公司 —— 那是 duplicates 的活")

    def test_some_of_them_already_cost_real_work(self):
        """已经各自出过材料的那批，是这一条真正防的东西。归零了就 skip。"""
        d = self._data()
        n = sum(1 for j in d["jobs"] if j.get("sameJd") and j.get("materials"))
        if not n:
            self.skipTest("没有同文的岗出过材料 —— 好事")
        self.assertGreater(n, 0)


if __name__ == "__main__":
    unittest.main()
