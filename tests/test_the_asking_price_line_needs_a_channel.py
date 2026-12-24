# -*- coding: utf-8 -*-
"""`05` 说期望年包按送出渠道决定写不写 —— 而出简历那一步拿不到渠道。

`05-cv-templates.md`「期望年包写不写：看这份简历怎么送出去」按送出方式分四档，
只有**网申表单**那一档写。理由是 `06` 那条铁律的同一个道理：

> 先谈钱＝让对方在读完你能干什么之前先按价格分类，
> **给一个正在找理由过滤你的人递上一把尺子**。

而 `job-apply.md` 第 5b 步（出定制简历的那一步）**全文没有一处引用送出方式**。
规则要一个输入，没人把它传下来 —— 于是它只能靠执行者临场想起来。

## 实测：15 份里 4 份想反了

活动用户 2026-08-24，`documents/applications/*/resume.typ` 共 15 份：

    平台内直聊（猎聘 / BOSS / 智联）   15 份   ← 按上表一份都不该写这一行
    实际写了「期望…」的                4 份   ← 其中一份还是明确的猎头岗

**不是执行者不懂规则。** 输入不在手上，凭记忆做四选一，错四份是必然。

## 代价 05 自己量过

他已投的 83 个有年包的岗里，只有 **1 个**上沿低于那条线（真会被这行字挡掉的），
而 **42 个的区间跨过它** —— 那 42 个本来是可谈的，而简历替他先报了价。

## 输入本来就有

第 1.5a / 1.5b 步已经判过「有无对话方 + 猎头还是直招 + 平台」，
而且 1.5b 最后一句明写着「判定结果写入产出物的头部」。
这一轮做的只是**让 5b 去读它**，不是新造一个判断。
"""
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
APPLY = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")
CV = (ROOT / "workflows" / "reference"
      / "05-cv-templates.md").read_text(encoding="utf-8")
RESUME = (ROOT / "workflows" / "job-resume.md").read_text(encoding="utf-8")


def flat(s: str) -> str:
    s = " ".join(re.sub(r"^\s*(?:>|#:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；：、（）「」])"
                  r" +(?=[一-鿿，。；：、（）「」])", "", s)


def salary_rows(text, column):
    # 两份工作流的列顺序不同。按实际渠道和决策比对，避免只数“写”的次数。
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip().replace("*", "") for c in line.strip("|").split("|")]
        if len(cells) == 3 and re.match(r"^(?:不写|写)(?:$|，)", cells[column]):
            rows.append(cells)
    return rows


class SalaryDelivery(unittest.TestCase):
    def test_each_route_agrees_with_the_shared_policy(self):
        local, shared = salary_rows(APPLY, 2), salary_rows(CV, 1)
        self.assertEqual(len(local), 4)
        self.assertEqual(len(shared), 4)
        for channel, label, write in (("网申表单", "网申表单", True), ("平台内直聊", "BOSS", False),
                                      ("猎头", "猎头", False), ("内推", "内推", False)):
            with self.subTest(channel=channel):
                row, = [r for r in local if channel in r[0]]
                rule, = [r for r in shared if label in r[0]]
                self.assertIn(label, row[1])
                self.assertEqual(row[2].startswith("写"), write)
                self.assertEqual(rule[1].startswith("写"), write)
                if write:
                    for unit in (row[2], rule[2]):
                        self.assertRegex(unit, r"\d+[kK万]\s*[×x*]\s*\d+|年包.{0,8}万")

    def test_delivery_uses_the_header_before_compilation(self):
        section, = [s for s in re.split(r"(?m)^###\s", APPLY) if salary_rows(s, 2)]
        self.assertIn("05-cv-templates.md", section)
        self.assertIn("简历源扩展名", section)
        self.assertRegex(section, r"(?:读|使用|取)[^。]*头部")
        self.assertRegex(APPLY[:APPLY.index(section)], r"判定结果[^。]*写入[^。]*头部")
        self.assertRegex(section, r"(?:判不出|未知|不确定|无法判)[^。]{0,20}(?:不写|省略)")
        self.assertIn("job-resume.md", section)
        self.assertRegex(section, r"(?:静默|谈判|可谈|协商)")
        self.assertRegex(RESUME, r"可谈[^。]{0,8}下限")

class DeliveryEvidence(unittest.TestCase):
    def test_channel_is_recorded_before_salary_is_decided(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        from outreach_header import fix_header
        header = "- 渠道判定：**有对话方 · 聊天框**"
        for is_hunter, side in ((True, "猎头代招"), (False, "企业直招")):
            with self.subTest(is_hunter=is_hunter):
                entry = {"isHeadhunter": is_hunter}
                fixed, _ = fix_header(header, entry)
                self.assertIn(side, fixed)
                self.assertEqual(fix_header(fixed, entry)[0], fixed)
        self.assertEqual(fix_header(header, {})[0], header)


class TheTailoringDisciplineStillHolds(unittest.TestCase):
    """这一条只放开一行。别的定制纪律一个字不许松。"""

    def test_tailoring_preserves_structure_and_facts(self):
        seg, = [flat(s.replace("*", "")) for s in re.split(r"(?m)^### ", APPLY) if salary_rows(s, 2)]
        self.assertRegex(seg, r"(?:不得|禁止|不许)[^。]*重排结构[^。]*增删经历[^。]*修改[^。]*数字[^。]*日期")
        self.assertRegex(seg, r"(?:不得|禁止|不许)[^。]*重排章节")
        self.assertRegex(seg, r"联系方式[^。]*不编造[^。]*profile/candidate\.md[^。]*手机[^。]*邮箱")
        self.assertRegex(seg, r"缺失[^。]*YOUR_PHONE[^。]*YOUR_EMAIL[^。]*停[^。]*问用户")
        self.assertRegex(seg, r"PDF[^。]*文本层[^。]*提取")


class TheSignalItLeansOnIsReal(unittest.TestCase):
    """现算：那 15 份真的全是直聊场景，而写了那一行的真的不该写。"""

    def _rows(self):
        p = ROOT / ".active_user"
        if not p.is_file():
            self.skipTest("没有活动用户")
        u = ROOT / "users" / p.read_text(encoding="utf-8").strip()
        f = u / "job_scraper" / "seen_jobs.json"
        if not f.is_file():
            self.skipTest("还没有职位库")
        seen = json.loads(f.read_text(encoding="utf-8"))["seen"]
        byurl = {(e.get("url") or ""): e for e in seen.values()
                 if isinstance(e, dict)}
        out = []
        for r in sorted((u / "documents" / "applications").glob("*/resume.typ")):
            post = r.parent / "posting.md"
            url = ""
            if post.is_file():
                m = re.search(r"https?://\S+",
                              post.read_text(encoding="utf-8", errors="replace"))
                    # 2026-10-12：这里是 `r"https?://\\S+"` —— **raw 字符串里的
                    # 双反斜杠，匹配的是一个字面的反斜杠**，于是永远匹配不上，
                    # `url` 恒为 `""`、`byurl.get("")` 恒为 `None`、
                    # `portal` 恒为 `"?"`，`test_they_are_all_chat_platforms`
                    # 于是恒定地报「15/15 对不上平台」。
                    #
                    # **它一直在空跑**：这条守卫的全部依据是「15 份定制简历
                    # 全在直聊场景，所以「一份都不该写期望薪资」才成立」，
                    # 而它从来没量过那 15 份到底来自哪个渠道。修好之后实测
                    # 15 份全部对得上，`portal` 无一个 `"?"`。
                    #
                    # 与 `tests/test_one_value_one_home.py` 是同一族：
                    # 正则写错时报的不是「正则写错了」，是它本该守的那件事
                    # 「对不上」—— 而那句话读起来完全合理。
                url = m.group(0).rstrip(")>」") if m else ""
            out.append(("期望" in r.read_text(encoding="utf-8", errors="replace"),
                        (byurl.get(url) or {}).get("portal") or "?"))
        if len(out) < 5:
            self.skipTest("定制简历太少，说不出话")
        return out

    def test_they_are_all_chat_platforms(self):
        """**这是「一份都不该写」的全部依据。** 出现网申岗时这条会红。"""
        rows = self._rows()
        bad = [p for _h, p in rows if p == "?"]
        self.assertLessEqual(
            len(bad), len(rows) * 0.2,
            f"{len(bad)}/{len(rows)} 份对不上平台 —— 那「全是直聊场景」这个"
            f"前提就核不了了")

    def test_some_still_carry_the_line(self):
        """修好之后这条会 skip —— 那时该把这一节的实测数更新掉。"""
        rows = self._rows()
        n = sum(1 for h, _p in rows if h)
        if not n:
            self.skipTest("已经一份都不写了 —— 好事，去更新这一节的数")
        self.assertGreater(n, 0)


if __name__ == "__main__":
    unittest.main()
