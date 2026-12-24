"""核对 Agent 读到的浏览器选择顺序和各入口的指引。"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class BrowserSelection(unittest.TestCase):

    def test_browser_priority(self):
        guide = selector(CDP.read_text(encoding="utf-8"))
        rows = re.findall(r"^[ \t]*\|\s*(\d+)\s*\|\s*([^|]+)\|(.+)$", guide, re.M)
        self.assertEqual([int(n) for n, _, _ in rows], list(range(1, 6)))
        for (_, label, _), expected in zip(rows, ("官方.*扩展", "Ego Lite", "其他.*直控", "已连接.*CDP", "CDP.*代理")):
            self.assertRegex(label, expected)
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
                    if path == CDP:
                        self.assertTrue(selector(text))
                    else:
                        self.assertTrue(points_to_selector(text))

    def test_browser_commands_send_agents_to_the_selector(self):
        for family in (".agents", ".claude", ".codebuddy", ".workbuddy"):
            for command in ("job-auto", "job-scrape", "job-apply", "job-refresh"):
                with self.subTest(family=family, command=command):
                    entry = ROOT / family / "skills" / command / "SKILL.md"
                    self.assertTrue(points_to_selector(entry.read_text(encoding="utf-8")))

    def test_entry_points_refer_to_the_shared_order(self):
        for path in ("AGENTS.md", "CLAUDE.md", "workflows/job-scrape.md", "workflows/job-add-portal.md",
                     "workflows/job-auto.md", "workflows/job-apply.md", "profile.example/search-queries.md",
                     "docs/codex.md", "docs/tool-entries.md", "SETUP.md"):
            with self.subTest(path=path):
                text = (ROOT / path).read_text(encoding="utf-8")
                self.assertTrue(points_to_selector(text))
                self.assertNotRegex(text, "两个浏览器顺位|两个顺位都|没有才装 CDP|已连接的浏览器工具优先")


CDP = ROOT / "workflows" / "reference" / "cdp-portals.md"

def tier_section(text):
    sections = re.split(r"(?m)^#{1,4}\s+", text)
    section, = [s for s in sections if re.search(r"(?m)^1\. [^\n]*API", s) and "site:" in s]
    return section


def tiers(text):
    rows = re.findall(r"(?m)^(\d+)\. (.*)$", tier_section(text))
    labels = (r"公开\s*API", r"浏览器扩展.*直控", r"(?:调试连接|CDP).*代理", r"site:.*搜索")
    return [(number, bool(re.search(pattern, value))) for (number, value), pattern in zip(rows, labels, strict=True)]


def flat(s: str) -> str:
    """压掉换行与 markdown 标记，只比句子本身（`AGENTS.md` 每行 ~40 字，
    句子都会被硬折行，按行比对等于没比对）。"""
    s = " ".join(re.sub(r"^\s*(?:>|#:?)\s?", "", s, flags=re.M).split())
    return re.sub(r"(?<=[一-鿿，。；:：、（）「」]) +(?=[一-鿿，。；:：、（）「」])", "", s)


def selector(text):
    body, = [s for s in re.split(r"(?m)^#{1,6}\s+", text)
             if all(key in s for key in ("ego-browser", "agent-browser", "Chrome DevTools", "web-access"))]
    return body


def points_to_selector(text):
    title = selector(CDP.read_text(encoding="utf-8")).splitlines()[0].strip()
    return any("cdp-portals.md" in line and title in line for line in text.splitlines())


class TheLadderStaysWhereItIsExecutable(unittest.TestCase):
    def setUp(self):
        self.agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.cdp = CDP.read_text(encoding="utf-8")

    def test_global_and_site_rules_agree_on_all_four_tiers(self):
        for text in (self.agents, self.cdp):
            self.assertEqual(tiers(text), [(str(i), True) for i in range(1, 5)])
            self.assertRegex(tier_section(text), r"猎聘[^。]*CLI")
            for site in ("BOSS", "前程无忧", "智联"):
                self.assertIn(site, tier_section(text))

    def test_wrong_order_or_numbering_is_detected(self):
        actual = tiers(self.agents)
        self.assertNotEqual(actual, tiers(re.sub(r"(?m)^2\. .*", "2. CDP 代理", self.agents)))
        self.assertNotEqual(actual, tiers(re.sub(r"(?m)^2\. ", "3. ", self.agents)))

    def test_access_restrictions_and_browser_fallbacks(self):
        seg = flat(tier_section(self.agents)).replace("*", "")
        self.assertRegex(seg, r"(?:不要|禁止|不得)[^。]*(?:破解|绕过)[^。]*反爬")
        self.assertRegex(seg, r"(?:绕过[^。]*WAF[^。]*不做|(?:禁止|不得|不要)[^。]*绕过[^。]*WAF)")
        self.assertRegex(seg, r"(?:没有|缺少|无可用)[^。]*免登录\s*API[^。]*(?:第\s*2\s*层|浏览器)")
        self.assertRegex(seg, r"/job-add-portal[^。]*(?:核实|确认|检查)[^。]*公开\s*API")
        self.assertRegex(seg, r"浏览器[^。]*(?:别|不)[^。]*(?:列为缺失|安装|装的东西)")

    def test_site_evidence_is_local_to_the_channel_reference(self):
        ref = tier_section(self.cdp)
        self.assertRegex(ref, r"正本|权威|以本节为准")
        self.assertNotRegex(ref, r"顺位[^。]*AGENTS\.md")
        for evidence in (r"BOSS[^、。]*code:37", r"前程无忧[^、。]*阿里云 WAF", r"智联[^、。]*404"):
            self.assertRegex(ref, evidence)
            self.assertNotRegex(self.agents, evidence)



if __name__ == "__main__":
    unittest.main()
