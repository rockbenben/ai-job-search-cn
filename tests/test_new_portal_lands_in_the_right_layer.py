"""新平台的 CLI、浏览器与搜索路径必须和全局访问政策一致。"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADD = (ROOT / "workflows" / "job-add-portal.md").read_text(encoding="utf-8")
AG = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
RM = (ROOT / "README.md").read_text(encoding="utf-8")


def clean(s):
    return re.sub(r"[\s`*>]", "", s)


def policy_rows(text):
    return [clean(line).strip("|").split("|") for line in text.splitlines()
            if line.lstrip("> ").startswith("|")]


def routing_section(text):
    section, = [s for s in re.split(r"(?m)^##\s+", text)
                if "AGENTS.md" in s and "CLI" in s and "WAF" in s and "site:" in s]
    return section


def forbids_bypass(text, target):
    text = clean(text)
    if re.search(r"(?:可(?:以)?|允许|尝试|应当|务必)(?:破解|绕过|跳过)", text):
        return False
    return bool(re.search(
        rf"(?:禁止|不得|不许|不要|绝不|严禁|不为)[^。；]{{0,18}}(?:破解|绕过|跳过)[^。；]{{0,16}}{target}"
        rf"|(?:破解|绕过|跳过)[^。；]{{0,16}}{target}[^。；]{{0,8}}(?:不做|禁止|不可)", text))


def rejects_login(text):
    return bool(re.search(r"(?<!免)登录[^。；]{0,12}(?<!不)(?:直接拒绝|拒绝接入|不接入|放弃该平台|不能接入)", clean(text)))


class PortalRouting(unittest.TestCase):
    def test_table_maps_each_access_condition_to_one_path(self):
        seg = routing_section(ADD)
        self.assertRegex(clean(seg), r"(?:脚手架|生成|创建)[^。]{0,22}(?:第1层|免登录)[^。]{0,12}CLI")
        rows = policy_rows(seg)
        for key, tier, route in (("免登录", 1, "CLI"), ("(?<!免)登录", 2, "浏览器扩展"),
                                 ("WAF|反爬", 2, "挑战|反爬"), ("其余|都不成|其他|不可用", 4, "site:")):
            with self.subTest(key=key):
                row, = [r for r in rows if re.search(key, r[0])]
                self.assertEqual(len(row), 3)
                self.assertRegex(row[1], rf"^(?:第)?{tier}(?!\d)")
                self.assertRegex("".join(row[1:]), route)
                if tier == 2 and "WAF" in row[0]:
                    self.assertTrue(forbids_bypass(row[2], "(?:挑战|反爬)"))

    def test_login_falls_back_to_browser_and_never_rejects_site(self):
        seg = routing_section(ADD)
        login, = [clean(s) for s in re.split(r"(?m)^\s*[-+]\s+", seg)
                  if "cdp-portals.md" in s and "登录" in s and "浏览器" in s and "CLI" in s]
        self.assertRegex(login, r"登录[^。]*浏览器|浏览器[^。]*登录")
        self.assertRegex(login, r"不(?:安装|装|生成|用|建)CLI|仅(?:用|走)浏览器")
        for site in ("BOSS", "智联", "前程"):
            self.assertIn(site, login)
        self.assertFalse(rejects_login(ADD))
        for rejection in ("需要登录的平台**直接拒绝**", "要登录就拒绝接入"):
            self.assertTrue(rejects_login(ADD + "\n" + rejection))

    def test_challenge_policy_is_local_in_summary_details_and_canonical_guide(self):
        details, = [s for s in re.split(r"(?m)^\s*[-+]\s+", routing_section(ADD))
                    if "WAF" in s and not policy_rows(s) and "反爬" in s]
        summary, = [s for s in re.split(r"(?m)^##\s+", ADD)
                    if "停用" in s and "反爬" in s and "登录" in s]
        policy, = [s for s in re.split(r"(?m)^#{2,3}\s+", AG)
                   if "/job-add-portal" in s and "site:" in s]
        for seg in (details, summary, policy):
            with self.subTest(section=seg[:25]):
                self.assertTrue(forbids_bypass(seg, "(?:反爬|挑战)"))
                self.assertRegex(clean(seg), r"(?:第2层|浏览器)")
        self.assertTrue(forbids_bypass(policy, "WAF"))
        self.assertRegex(clean(details), r"(?:反爬|WAF)[^。]{0,50}(?:第2层|浏览器)")
        self.assertRegex(clean(summary), r"登录[^。]*(?:第2层|浏览器)")

    def test_rephrasing_is_safe_but_permissions_are_not(self):
        for target in ("WAF", "反爬"):
            self.assertTrue(forbids_bypass(f"禁止绕过{target}", target))
            self.assertFalse(forbids_bypass(f"禁止绕过{target}。可以绕过{target}", target))
            self.assertFalse(forbids_bypass(f"禁止发送资料。绕过{target}", target))

    def test_readme_extends_sites_with_or_without_public_api(self):
        row, = [r for r in policy_rows(RM) if "/job-add-portal" in "".join(r) and "浏览器" in r[-1]]
        self.assertNotRegex("".join(row), r"(?:仅|必须|若|只有)[^；。]{0,10}公开(?:接口|API)[^；。]*/job-add-portal")
        self.assertRegex(row[-1], r"公开(?:接口|API)[^；。]*CLI")
        self.assertRegex(row[-1], r"登录[^；。]*反爬[^；。]*浏览器")
        self.assertFalse(rejects_login(row[-1]))


if __name__ == "__main__":
    unittest.main()
