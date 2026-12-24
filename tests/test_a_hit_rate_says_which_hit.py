"""区分高匹配率和可投比例，按页汇总时保留全部样本。"""
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import _cli  # noqa: E402

class TheClaimSaysWhichRate(unittest.TestCase):
    def test_all_bands_and_prefixes_use_the_same_two_cutoffs(self):
        import query_yield as qy
        from export_web_data import is_sellable
        for i, band in enumerate(_cli.VERDICTS):
            for prefix in ("", "粗筛："):
                with self.subTest(band=band, prefix=prefix):
                    v = prefix + band
                    self.assertEqual(qy.is_high({"rank_verdict": v, "fit": "low" if i < 2 else "high"}), i < 2)
                    self.assertEqual(is_sellable(v), i < 3)

    def test_deep_pages_still_contribute_to_the_weighted_rate(self):
        import query_yield as qy
        from export_web_data import is_sellable
        strong, worth, maybe, reject = _cli.VERDICTS[:4]
        def page(*bands):
            return [{"rank_verdict": v} for v in bands]
        first = page(strong, worth, reject)
        deep = page(maybe, reject, reject, reject)
        extra = page(worth, reject)
        by = {"测试": {"猎聘": first}, "测试 p5": {"猎聘": deep}, "测试 p7": {"猎聘": extra}}
        self.assertEqual(qy.stats(deep), (4, 0))
        self.assertEqual(sum(is_sellable(r["rank_verdict"]) for r in deep), 1)
        self.assertEqual(qy.stats(qy.merge_pages(by)["测试"]["猎聘"]), (9, 3))
        self.assertAlmostEqual(qy.hit_rate(by), 3 / 9)
        self.assertEqual(qy.hit_rate({}), 0)

    def test_the_function_still_prefers_the_verdict(self):
        import query_yield as qy
        self.assertTrue(qy.is_high({"rank_verdict": "值得投", "fit": "low"}))
        self.assertFalse(qy.is_high({"rank_verdict": "可以考虑", "fit": "high"}))
        self.assertTrue(qy.is_high({"fit": "high"}))
        self.assertFalse(qy.is_high({"rank_verdict": "硬门 FAIL (学历)",
                                     "fit": "high"}))

    def test_the_top_two_are_the_first_two_bands(self):
        """「顶两档」不是这里另立的说法 —— 它就是判词表的前两个。"""
        self.assertEqual(_cli.VERDICTS[:2], ("强匹配", "值得投"))


class TheTwoRatesReallyDiffer(unittest.TestCase):
    """现算：两个口径在真实语料上确实不是一回事，深页确实更差但不是零。"""

    def _by_depth(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        u = p.read_text(encoding="utf-8").strip()
        f = ROOT / "users" / u / "job_scraper" / "seen_jobs.json"
        d = ROOT / "web" / "public" / "data.json"
        if not (f.is_file() and d.is_file()):
            self.skipTest("没有语料或没导出过")
        seen = json.loads(f.read_text(encoding="utf-8"))["seen"]
        by = {j.get("url"): j for j in
              json.loads(d.read_text(encoding="utf-8"))["jobs"] if j.get("url")}
        good = set(_cli.VERDICTS[:3]) | {f"粗筛：{v}" for v in _cli.VERDICTS[:3]}
        top = set(_cli.VERDICTS[:2]) | {f"粗筛：{v}" for v in _cli.VERDICTS[:2]}
        out = {"shallow": [0, 0, 0], "deep": [0, 0, 0]}   # [顶两档, 可投, 已评]
        for e in seen.values():
            if not isinstance(e, dict):
                continue
            fb = e.get("found_by") or ""
            if not fb:
                continue
            m = re.search(r"\bp(\d+)\s*$", fb)
            box = out["deep"] if (m and int(m.group(1)) >= 5) else out["shallow"]
            v = (by.get(e.get("url")) or {}).get("verdict") or ""
            if not v:
                continue
            box[2] += 1
            if v in good:
                box[1] += 1
            if v in top:
                box[0] += 1
        if out["shallow"][2] < 200 or out["deep"][2] < 100:
            self.skipTest("某一档样本太少，说明不了")
        return out

    def test_the_top_two_rate_is_much_lower_than_the_sellable_rate(self):
        """两个口径要是差不多，那句「说清是哪一个」就没有意义了。"""
        d = self._by_depth()["deep"]
        self.assertLess(d[0] / d[2], d[1] / d[2] / 2,
                        f"深页顶两档 {d[0]}/{d[2]}、可投 {d[1]}/{d[2]} —— "
                        f"两个口径已经差不多了，重新量一次")

    def test_deep_pages_are_worse_on_the_top_two(self):
        o = self._by_depth()
        self.assertLess(o["deep"][0] / o["deep"][2],
                        o["shallow"][0] / o["shallow"][2],
                        "深页顶两档不比浅页差了 —— 「噪音层」这个说法要重估")

    def test_deep_pages_are_not_zero_on_sellable(self):
        """这半条才是这次要防的：把 11% 读成 0，就会把深页整个划掉。"""
        d = self._by_depth()["deep"]
        self.assertGreater(d[1] / d[2], 0.03,
                           f"深页可投 {d[1]}/{d[2]} —— 真的接近零了，"
                           f"那注释里那句「不是零」要改")

    def test_shallow_still_beats_deep_overall(self):
        o = self._by_depth()
        self.assertGreater(o["shallow"][1] / o["shallow"][2],
                           o["deep"][1] / o["deep"][2],
                           "深页可投率反超浅页 —— 「先跑第 1 页」那条建议要重估")


if __name__ == "__main__":
    unittest.main()
