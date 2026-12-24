"""检查浏览器渠道的注册、验收、用户反馈及实际平台元数据。"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import portal_budget as PB  # noqa: E402
import query_yield as Q  # noqa: E402

ADD = (ROOT / "workflows" / "job-add-portal.md").read_text(encoding="utf-8")
CDP = (ROOT / "workflows" / "reference"
       / "cdp-portals.md").read_text(encoding="utf-8")


def one_section(*markers):
    section, = [s for s in re.split(r"(?m)^##\s+", ADD) if all(m in s for m in markers)]
    return re.sub(r"[\s`*>]", "", section)


class BrowserRegistration(unittest.TestCase):
    def test_registration_requires_consent_and_distinct_paths(self):
        reg = one_section("portal_skill.py --browser", "enabled")
        self.assertRegex(reg, r"浏览器[^。]*登记")
        self.assertRegex(reg, r"(?:同意|授权)[^。]*搜索")
        self.assertRegex(reg, r"CLI[^。]*通过[^。]*enabled[^。]*true")
        self.assertRegex(reg, r"浏览器[^。]*(?:没有|无|不跑)CLI")
        self.assertRegex(reg, r"搜索[^。]*卡片[^。]*登录态")
        self.assertRegex(reg, r"PORTALS[^。]*漏[^。]*难查[^。]*其它[^。]*(?:没跑|未跑)[^。]*推荐")

    def test_each_registration_location_has_an_example(self):
        rows = [line.strip("> |").split("|") for line in ADD.splitlines()
                if line.lstrip("> ").startswith("|") and "`" in line]
        for key, markers in (("cdp-portals.md", ("URL", "薪资", "登录")),
                             ("_cli.py", ("PORTAL_DISPLAY", "PORTAL_HOSTS")),
                             ("query_yield.py", ("PORTALS", "PORTAL_ALIAS", "-browser", "-cdp")),
                             ("export_web_data.py", ("how", "needsLogin", "jd", "note")),
                             ("search-queries.md", ("site:",))):
            with self.subTest(file=key):
                row, = [r for r in rows if key in r[0]]
                self.assertEqual(len(row), 3)
                self.assertTrue(row[2].strip())
                for marker in markers:
                    self.assertIn(marker, "".join(row[:2]))
                if key == "export_web_data.py":
                    self.assertIn("BOSS", row[2])
                if key == "cdp-portals.md":
                    self.assertRegex(row[2], r"三家|BOSS|前程|智联")

    def test_summary_does_not_promise_a_cli_for_browser_only_sites(self):
        report = one_section("cli/src/cli.ts search", "cdp-portals.md")
        self.assertRegex(report, r"(?:层|路径|渠道)[^。]*(?:结果|实测)[^。]*启用")
        self.assertRegex(report, r"浏览器[^。]*登录[^。]*卡片[^。]*cdp-portals\.md")
        self.assertRegex(report, r"面板[^。]*(?:勾|开关|关闭)")
        self.assertRegex(report, r"(?:不|禁止)[^。]{0,10}生成技能")
        self.assertRegex(report, r"(?:只有|仅)[^。]*通过[^。]*<name[^。]*生成[^。]*验证")
        self.assertIn("cli/src/cli.tssearch", report)


class TheFourPlacesReallyAreTheFourPlaces(unittest.TestCase):
    """文档说动这四处 —— 那四处得真的存在，而且真的按平台遍历。"""

    def test_portals_is_a_list_of_display_names(self):
        self.assertIn("BOSS", Q.PORTALS)
        self.assertIn("猎聘", Q.PORTALS)

    def test_the_budget_shares_that_list(self):
        """漏登记最贵的那一处 —— 额度闸门和状态行都按它遍历。"""
        self.assertIs(PB.PORTALS, Q.PORTALS)

    def test_the_alias_table_folds_every_driver(self):
        """同一家的 CLI / cdp / browser 要归同一列，否则跑过的格子不留痕。"""
        for alias in ("boss-browser", "boss-cdp", "BOSS直聘"):
            with self.subTest(alias=alias):
                self.assertEqual(Q.PORTAL_ALIAS[alias], "BOSS")

    def test_every_alias_target_is_a_known_portal(self):
        for alias, name in Q.PORTAL_ALIAS.items():
            with self.subTest(alias=alias):
                self.assertIn(name, Q.PORTALS,
                              f"{alias} 指向的「{name}」不在 PORTALS 里")

    def test_the_panel_meta_covers_every_portal(self):
        """面板那几行漏一家，它在「招聘网站」那一块就勾不上。"""
        import export_web_data
        for name in Q.PORTALS:
            with self.subTest(portal=name):
                facts = export_web_data.PORTAL_FACTS[name]
                self.assertTrue(facts["how"] and facts["note"])
                for field in ("needsLogin", "jd"):
                    self.assertIsInstance(facts[field], bool)

    def test_registered_browser_sites_pass_the_documented_checker(self):
        import _cli
        import portal_skill
        from unittest.mock import patch
        for name in ("BOSS", "智联", "前程无忧"):
            host, = [h for h, key in _cli.PORTAL_HOSTS if key == name]
            with self.subTest(portal=name):
                self.assertRegex(CDP, rf"(?m)^\|\s*{name}[^|]*\|[^|]*https?://[^/]*{re.escape(host)}/")
                from tempfile import TemporaryDirectory
                with TemporaryDirectory() as tmp:
                    ref = Path(tmp) / "workflows/reference"
                    ref.mkdir(parents=True)
                    (ref / "cdp-portals.md").write_text(CDP, encoding="utf-8")

                    def gaps():
                        return portal_skill.browser_gaps(Path(tmp), name, "https://" + host)

                    search = ref / "search-queries.md"
                    search.write_text(f"site:{host}.invalid", encoding="utf8")
                    self.assertEqual(gaps(), ["search-queries.md"])
                    search.write_text(f"site:{host}", encoding="utf8")
                    self.assertEqual(gaps(), [])
                    with patch.object(Q, "PORTALS", [k for k in Q.PORTALS if k != name]):
                        self.assertEqual(gaps(), ["PORTALS"])


if __name__ == "__main__":
    unittest.main()
