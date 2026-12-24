"""核对 Agent 读到的浏览器选择顺序和各入口的指引。"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class BrowserSelection(unittest.TestCase):

    def test_browser_priority(self):
        guide = section(CDP.read_text(encoding="utf-8"), "### 执行时自动选择浏览器")
        rows = re.findall(r"^ +[|] (\d+) [|] ([^|]+) [|] (.+)$", guide, re.M)
        self.assertEqual([(n, name.split("（")[0]) for n, name, _ in rows], [
            ("1", "Agent 官方浏览器扩展"),
            ("2", "Ego Lite"),
            ("3", "其他直控工具"),
            ("4", "已连接的 CDP"),
            ("5", "CDP 代理"),
        ])
        for row, tool in zip(rows, ("扩展", "ego-browser", "agent-browser", "Chrome DevTools", "web-access")):
            self.assertIn(tool, " ".join(row))

    def test_ego_login_guidance(self):
        for path in (CDP, ROOT / "README.md", ROOT / "SETUP.md"):
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                self.assertRegex(text, r"首次[^。]*导入[^。]*登录状态")
                self.assertRegex(text, r"登录(?:失效|过期)[^。]*Ego Lite[^。]*手动登录")

    def test_no_guide_shortcuts_to_proxy_and_search(self):
        files = [ROOT / name for name in ("AGENTS.md", "CLAUDE.md", "SETUP.md", "README.md")]
        for folder in ("workflows", "profile.example", "docs"):
            files.extend((ROOT / folder).rglob("*.md"))
        for path in files:
            text = path.read_text(encoding="utf-8")
            if "web-access" in text and "site:" in text:
                with self.subTest(path=path):
                    self.assertIn("浏览器扩展", text)
                    self.assertIn("Ego Lite", text)
                    self.assertIn("执行时自动选择浏览器", text)

    def test_browser_commands_send_agents_to_the_selector(self):
        for family in (".agents", ".claude", ".codebuddy", ".workbuddy"):
            for command in ("job-auto", "job-scrape", "job-apply", "job-refresh"):
                with self.subTest(family=family, command=command):
                    entry = ROOT / family / "skills" / command / "SKILL.md"
                    self.assertIn("执行时自动选择浏览器", entry.read_text(encoding="utf-8"))

    def test_entry_points_refer_to_the_shared_order(self):
        for path in ("AGENTS.md", "CLAUDE.md", "workflows/job-scrape.md", "workflows/job-add-portal.md",
                     "workflows/job-auto.md", "workflows/job-apply.md", "profile.example/search-queries.md",
                     "docs/codex.md", "docs/tool-entries.md", "SETUP.md"):
            with self.subTest(path=path):
                text = (ROOT / path).read_text(encoding="utf-8")
                self.assertIn("执行时自动选择浏览器", text)
                self.assertNotRegex(text, "两个浏览器顺位|两个顺位都|没有才装 CDP|已连接的浏览器工具优先")


CDP = ROOT / "workflows" / "reference" / "cdp-portals.md"

#: 四层清单，按顺序。少一层、换一层、把第 1 层挪到浏览器之后，都在这里红。
LADDER = ("平台自己的公开 API", "浏览器扩展与直控工具",
          "CDP 调试连接", "`site:` 域名限定网络搜索")

#: 从 `AGENTS.md` 搬走的逐家实测记录。它们出现在 `AGENTS.md` 就是搬家搬漏了，
#: 出现在 `cdp-portals.md` 的「顺位的逐家实测」之外就是权威没落到位。
MEASUREMENTS = ("code:37", "阿里云 WAF", "端点已 404")


def flat(s: str) -> str:
    """压掉换行与 markdown 标记，只比句子本身（`AGENTS.md` 每行 ~40 字，
    句子都会被硬折行，按行比对等于没比对）。"""
    s = " ".join(re.sub(r"^\s*(?:>|#:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；:：、（）「」]) +(?=[一-鿿，。；:：、（）「」])", "", s)


def section(text: str, heading: str) -> str:
    """从某个标题到下一个任意级别的标题。找不到标题就直接红——不去测一个
    空字符串，那会把「节被删了」报成「句子不在里面」，读的人会去找错地方。"""
    i = text.index(heading)
    m = re.search(r"^#{1,4} ", text[i + len(heading):], flags=re.M)
    return text[i: i + len(heading) + (m.start() if m else len(text) - i)]


class TheLadderStaysWhereItIsExecutable(unittest.TestCase):
    """2026-09-29 权威移交的守门人：搬家只搬散文，不搬顺位，也不搬禁令。"""

    def test_agents_still_holds_the_four_tiers_in_order(self):
        raw = section(
            (ROOT / "AGENTS.md").read_text(encoding="utf-8"),
            "### 取数渠道的顺位（别搞反）")
        seg = flat(raw)
        at = [seg.find(t) for t in LADDER]
        self.assertNotIn(-1, at, f"四层清单缺层：{list(zip(LADDER, at))}")
        self.assertEqual(at, sorted(at), "四层清单顺序被改了")
        # 光比名字的顺序还不够：把清单编号改成「3. 公开 API」也是一次换层，
        # 而读的人信的是编号。所以编号本身也要按 1-2-3-4 排。
        markers = re.findall(r"(?m)^(\d+)\. \*\*", raw)
        self.assertEqual(markers, ["1", "2", "3", "4"],
                         f"四层清单的编号不是 1-4 顺排：{markers}")

    def test_the_prohibition_stayed_behind(self):
        """禁令搬走 = 谁都能为了「凑第 1 层」去破反爬。这条不跟着搬家。"""
        seg = flat(section(
            (ROOT / "AGENTS.md").read_text(encoding="utf-8"),
            "### 取数渠道的顺位（别搞反）"))
        for rule in ("不要为了凑第 1 层去破解反爬",
                     "这三家没有可用的免登录 API",
                     "绕过 WAF 或反爬挑战不做",
                     "平台给了什么",
                     "「浏览器能力」不是这个仓库要你装的东西"):
            self.assertIn(rule, seg, f"常驻的那条规则不见了：{rule}")

    def test_the_measurements_left_agents_and_landed_in_cdp_portals(self):
        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        for tok in MEASUREMENTS:
            self.assertNotIn(
                tok, agents,
                f"`AGENTS.md` 里还留着逐家实测（{tok}）——常驻文件又被实测散文占满了")
        seg = section(CDP.read_text(encoding="utf-8"), "### 顺位的逐家实测")
        for tok in MEASUREMENTS:
            self.assertIn(
                tok, seg,
                f"「顺位的逐家实测」这一节里没有 {tok}：搬家搬漏了，"
                "而 `AGENTS.md` 那份已经删掉——这条实测记录现在哪都没有")

    def test_cdp_portals_states_it_is_the_authority(self):
        """两处反向引用（原第 57、152 行）改成「本文件是权威」，别再指着别人。"""
        text = CDP.read_text(encoding="utf-8")
        seg = section(text, "### 顺位的逐家实测")
        self.assertIn("这里就是正本", seg, "新落点没声明自己是权威")
        self.assertIn("顺位的逐家实测", text)
        for stale in ("顺位见 `AGENTS.md`", "（`AGENTS.md`「取数渠道的顺位」）"):
            self.assertNotIn(stale, text, f"还留着旧的反向引用：{stale}")



if __name__ == "__main__":
    unittest.main()
