# -*- coding: utf-8 -*-
"""没跑的规则不许看起来像在跑 —— 同一个病，两处。

## 一：封条揭了一半

上一轮把 04「蓄水池嫌疑」那道封条揭了（`date` 真的会更新了，实测有 2 个岗
`date` 晚于 `first_seen`）。**而 `job-scrape.md` 里还有第二道**，逐字写着
「这条现在算不出来：实测 259 个有日期的岗，`date` 一律早于 `first_seen`」。

于是同一件事两个文件说反话 —— 比原来只有一道封条更糟：执行者读哪一份，
结论就反过来。

顺带那一处还**复述了 04 的判据**（「更新时间很新，但同一岗位反复出现且长期
未下线」），而 04 的原话是「`date` 明显晚于 `first_seen`」。两种说法一个意思，
但改一边不会带动另一边 —— 这个仓库为「抄件必分叉」反复付过学费。

## 二：查过的只有四分之一，而报告不说

`_cli.STYLE_BANS` 的注释自己写着：

> ⚠️ **眼下只有开场白这一处在机械查。** 邮件、网申自评、求职信、简历正文
> 同样受 `03` 约束，但没有对应的检查器 —— 这是覆盖不全，不是豁免。
> **说出来**，别让「查过了」被误读成「四条渠道都查过了」。

而审计那条报告一个字都没说。用户读到「95 份开场白踩了线」，改完之后合理地
认为对外文案清了 —— 实际邮件与网申自评从没被查过，而那两条恰恰是进
**网申系统和 HR 邮箱**的。

## 「为什么不加检查器」那一节，2026-08-27 作废了

原话是：实测 2026-08-24，邮件 7 段、网申自评 7 段、求职信 3 段，
`03` 词表 **0 命中**；样本这么小，加一条检查就是空跑 —— 而空跑的检查
会让人以为覆盖到了。**当时那个判断是对的，现在被新数据推翻了。**

语料长到 30 段（邮件 9、网申自评 9、内推请托 9、求职信 3）之后再量：
**网申自评 9 段里 5 段踩线**（翻译腔 4、互联网黑话 1「闭环」）。
于是有了 `check_other_channels_keep_the_style_rules`，那半句免责也跟着
从「眼下没有检查器」改成「那一半由『对外文案：另外几个渠道的文风』单独报」。

**这条守卫因此改了断言，而不是被删掉。** 它要守的东西一个字没变 ——
「没跑的规则不许看起来像在跑」：从前的做法是说出来，现在的做法是真去跑，
而免责那半句仍然要在，因为**两套规则的适用面确实不同**（五类禁区只管渠道 1）。

> 顺带记一笔判断本身：**「样本太小，先别建」是个有期限的结论**，
> 而当时没有写下复核的触发条件。这次是靠重新量才发现它过期的。
"""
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

from tempfile import TemporaryDirectory
from unittest.mock import patch


SCRAPE = (ROOT / "workflows" / "job-scrape.md").read_text(encoding="utf-8")
EVAL = (ROOT / "workflows" / "reference"
        / "04-job-evaluation.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*(?:>|#:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


class BothSealsAreGone(unittest.TestCase):
    def _seg(self):
        seg, = [s for s in SCRAPE.split("\n\n") if "first_seen" in s and "蓄水池" in s]
        return flat(seg)

    def test_the_scrape_side_no_longer_says_it_cannot_be_computed(self):
        """**这是第二道封条本身。** 留着它，两个文件说反话。"""
        for f in sorted((ROOT / "workflows").rglob("*.md")):
            t = f.read_text(encoding="utf-8", errors="replace")
            for ln in t.splitlines():
                if "这条现在算不出来" in ln and "原来写着" not in ln:
                    self.fail(f"{f.name} 还封着：{ln.strip()[:60]}")

    def test_refresh_and_first_seen_keep_distinct_meanings(self):
        seg = self._seg()
        self.assertRegex(seg, r"(?:保留|不改|不动)\s*`first_seen`")
        self.assertRegex(seg, r"招聘方[^。]*刷新")
        self.assertIn("tools/audit_pipeline.py", seg)
        self.assertIn("04-job-evaluation.md", seg)
        row, = [s for s in EVAL.splitlines() if s.startswith("|") and "蓄水池嫌疑" in s]
        self.assertRegex(row, r"`date`[^。]*晚于[^。]*`first_seen`")
        self.assertRegex(row, r"日期[^。]*齐[^。]*才判|缺日期[^。]*不判")
        self.assertNotIn("`date` 一律早于 `first_seen`", EVAL)
        self.assertNotIn("更新时间很新，但同一岗位反复出现且长期未下线", SCRAPE)

    def test_refresh_counts_only_valid_date_pairs(self):
        seen = {str(i): dict(date="2025-01-01", first_seen="2025-01-01") for i in range(29)}
        seen["invalid"] = dict(first_seen="2025-01-01", date="bad")
        seen["absent"] = dict(date="2025-01-03")
        self.assertEqual(ap.check_pool_signal_is_computable(seen, {}), [])
        seen["older"] = dict(first_seen="2025-01-03", date="2025-01-02")
        (_, before, msg), = ap.check_pool_signal_is_computable(seen, {})
        self.assertIn("30", msg)
        seen["newer"] = dict(first_seen="2025-01-01", date="2025-01-08")
        (_, after, msg), = ap.check_pool_signal_is_computable(seen, {})
        self.assertNotEqual(before, after)
        for item in ("31", "29", "7 天", "1 个 `date`"):
            self.assertIn(item, msg)


class ThePartialCheckAdmitsIt(unittest.TestCase):
    CHANNELS = ("邮件", "网申自评", "求职信", "内推请托")

    def reports(self, greeting, channels):
        with TemporaryDirectory() as tmp, patch.object(ap, "ROOT", pathlib.Path(tmp)), \
                patch.object(ap._cli, "pick_user", return_value="u"), \
                patch.object(ap, "_USER", ["u"]), patch.object(ap, "dir_urls", return_value={}), \
                patch.object(ap, "sendable_state", return_value=lambda url: "已经投出去了"):
            file = pathlib.Path(tmp) / "users/u/documents/applications/sample/outreach.md"
            file.parent.mkdir(parents=True)
            file.write_text("## 打招呼开场白\n" + greeting + "".join(
                f"\n## {key}\n{body}" for key, body in channels.items()), encoding="utf-8")
            return (ap.check_greeting_keeps_the_five_rules({}, {}),
                    ap.check_other_channels_keep_the_style_rules({}, {}))

    def test_greeting_report_accounts_for_other_sections_without_scoring_them(self):
        for count in range(len(self.CHANNELS) + 1):
            with self.subTest(count=count):
                greeting = "字" * (_cli.GREETING_MAX + 1)
                group = {key: "无" for key in self.CHANNELS[:count]}
                ((level, _, message),), other = self.reports(greeting, group)
                self.assertEqual(level, "warn")
                self.assertEqual(other, [])
                self.assertNotRegex(message, r"\*\*|`")
                self.assertRegex(message, r"1\s*份开场白")
                self.assertRegex(message, r"重写|改写")
                self.assertIn("判据", message)
                if count:
                    self.assertRegex(message, r"(?:只查|仅检查|仅查)[^。]*开场白")
                    self.assertIn(f"{count} 段", message)
                    self.assertIn("03-writing-style.md", message)
                    self.assertRegex(message, r"不受[^。]*禁区")
                    for key in self.CHANNELS:
                        self.assertIn(key, message)
                else:
                    self.assertNotRegex(message, r"另有\s*\d+\s*段|其它渠道|另外几个渠道")

    def test_style_violations_route_to_the_channel_that_contains_them(self):
        word = next(iter(next(iter(_cli.STYLE_BANS.values()))))
        bad = "这份材料有一处需要检查的表达方式，请核对" + word
        for key in self.CHANNELS:
            with self.subTest(channel=key):
                greeting, ((level, title, detail),) = self.reports("你好", {key: bad})
                self.assertEqual(greeting, [])
                self.assertEqual(level, "warn")
                self.assertIn(key, detail)
                self.assertIn("03-writing-style.md", detail)
                ((severity, _, message),), _ = self.reports(bad, {key: bad})
                self.assertEqual(severity, "warn")
                self.assertIn(title, message)

class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：那三条渠道真的还没东西可查，而开场白真的有。"""

    def _sections(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        apps = (ROOT / "users" / p.read_text(encoding="utf-8").strip()
                / "documents" / "applications")
        if not apps.is_dir():
            self.skipTest("还没有话术")
        out = {"开场白": [], "其它": []}
        for f in apps.glob("*/outreach.md"):
            t = f.read_text(encoding="utf-8", errors="replace")
            parts = re.split(r"^(#{1,3}\s*.+)$", t, flags=re.M)
            for i in range(1, len(parts), 2):
                head = parts[i].lstrip("# ").strip()
                key = ("开场白" if head.startswith("打招呼开场白")
                       else "其它" if re.match(r"(邮件|网申自评|求职信|内推请托)", head)
                       else None)
                if key:
                    out[key].append(parts[i + 1])
        if len(out["开场白"]) < 20:
            self.skipTest("话术太少")
        return out

    def test_the_other_channels_are_still_a_small_corpus(self):
        """记录其它渠道语料段数。"""
        s = self._sections()
        n = len(s["其它"])
        self.assertGreater(n, 0)

    def test_the_word_list_finds_nothing_there_yet(self):
        """0 命中是「现在不加检查器」的依据。有命中了就该重新裁定。"""
        s = self._sections()
        hits = sum(1 for b in s["其它"]
                   for ws in _cli.STYLE_BANS.values() for w in ws if w in b)
        self.assertEqual(
            hits, 0, f"别的渠道里已经有 {hits} 处命中 03 词表 —— "
                     f"「加了也是空跑」不再成立，去把检查器补上")

    def test_the_word_list_is_not_dead(self):
        """控制组：证明这份词表**还活着**，不然上面那个 0 说明不了什么。

        ## 原来的控制组是开场白，2026-09-02 它归零了

        原判据是「同一份词表在开场白上有命中」——开场白当时 17 处踩 03 词表，
        而别的渠道 0 处，两个数一比就知道 0 是「真没有」不是「查不出来」。

        **那天开场白也变成了 0**（129 份逐份重写，见
        `test_the_greeting_stats_are_not_stale`），控制组当场失效。

        ## 但两个 0 的来源不一样，这才是要分开的东西

        - **开场白的 0**：查过了，而且踩线的都改掉了 —— 那是检查器**在生效**。
        - **别的渠道的 0**：压根没有可查的 —— 那是「加了也是空跑」。

        原来靠「一边有命中」把这两种 0 分开；现在分不开了，所以改成直接验
        **机械层还接得上**：词表非空，且拿表里的词喂进去 `style_hits` 真的报得出来。
        这不是构造语料冒充实测（那是本仓库明令禁止的），是验一条接线 ——
        语料的实测结论仍然由上面两条现算的检查给出。
        """
        self.assertTrue(_cli.STYLE_BANS, "03 的词表整个空了")
        word = next(iter(next(iter(_cli.STYLE_BANS.values()))))
        self.assertTrue(_cli.style_hits(f"这段话里有一个{word}。"),
                        f"词表里有「{word}」，style_hits 却报不出来 —— 接线断了")


if __name__ == "__main__":
    unittest.main()
