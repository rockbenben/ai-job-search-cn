# -*- coding: utf-8 -*-
"""查登录态只能靠「跳不跳」，不能靠导航栏上写没写「登录/注册」。

## 事故

2026-10-12 一轮 `/job-auto`，账号全程登着，执行者连着判错三次：

    BOSS 直聘  导航栏显示「登录/注册」   → 判未登录 ❌  实际已登录
    智联招聘  导航栏显示「登录/注册」   → 判未登录 ❌  实际已登录
    前程无忧  导航栏显示「创建简历」     → 判未登录 ❌  实际已登录

代价是实打实的：用户被要求去登一个**已经登过**的账号，而真正的问题
（搜索结果页不出数据）从头到尾没人说。

## 为什么「顶上写没写登录」不成立

1. **同一格服务两种状态。** 未登录时是「登录/注册」，登进去之后往往还是
   同一个位置换成另一个词 —— 于是两边都能读成「没登」。
2. **页面没渲染出账号信息时最容易误判。** 实测里智联首页的视口只有
   650px 宽，账号那格被挤出屏幕外，于是判成未登录。
3. **它会反过来骗人。** 用户登完之后那一格未必立刻变（页面没重渲染），
   于是又判一次未登录 —— 用户第二次被要求登录同一���账号。

## 唯一不骗的判据

**开一个「不登录就跳走」的页面，看 URL 落没落到登录域名上。**
逐站的验证页面写在 `cdp-portals.md`「开跑前先查登录态」那张表里。

还有一条同样重要：**登录态对了，页面也未必给数据。**
2026-10-12 四家全登着，猎聘与 BOSS 的搜索结果页仍然只出空壳。
**「页面不出数据」不是「没登录」**，两者混着报，真正的原因就永远找不到。
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOC = ROOT / "workflows" / "reference" / "cdp-portals.md"

DOC_TXT = DOC.read_text(encoding="utf-8")


def _section():
    import re
    section, = [block for block in re.split(r"(?m)^## ", DOC_TXT)
                if "/web/user/?intent=0" in block and "c.liepin.com/resume/edit" in block]
    return section


class TheLoginCheckRedirectsInsteadOfReadingTheNav(unittest.TestCase):
    def test_site_specific_logged_out_and_logged_in_signals(self):
        cases = (
            ("前程无忧", "we.51job.com/pc/my/myjob", r"login\.51job\.com.*表单", "我的求职"),
            ("智联招聘", "www.zhaopin.com/recommend", r"passport\.zhaopin\.com", r"/jobs/\?pageMode=recommend"),
            ("BOSS 直聘", "/web/user/?intent=0", r"URL\s*不(?:动|变|会变).*标题.*登录", "标题"),
            ("猎聘", "c.liepin.com/resume/edit", r"URL\s*不(?:动|变|会变).*登录", "昵称|姓名"),
        )
        for site, probe, out, logged_in in cases:
            with self.subTest(site=site):
                row, = [s for s in _section().splitlines() if s.startswith("|") and probe in s]
                platform, link, negative, positive = map(str.strip, row.strip("|").split("|"))
                self.assertEqual(platform, site)
                self.assertIn(probe, link)
                self.assertIn("https://", link)
                self.assertRegex(negative, out)
                self.assertRegex(positive, logged_in)

    def test_account_marker_required_and_navigation_alone_is_insufficient(self):
        self.assertRegex(_section(), r"账号专属|账号特有|本人专属")
        self.assertRegex(_section(), r"(?:不要|不能|不得|不凭)[^。]*(?:页面顶|导航栏)")
        self.assertRegex(_section(), r"跳转|跳不跳|看 URL|跳走")

    def test_no_rows_need_an_explicit_empty_state(self):
        from tests import test_reference_behavior
        import browser_results as br
        for state in ("", "loading", "login", "results", "empty"):
            result = dict(query="设计", city="甲", state=state, url="https://www.zhipin.com/search")
            self.assertEqual(br.verified_search(result, "BOSS", "设计", "甲", []), state == "empty")


class TheOldCriterionIsGoneFromTheDoc(unittest.TestCase):
    def test_it_no_longer_teaches_the_nav_test(self):
        """正本里不许留着「页面顶部是不是『登录/注册』」当判据。"""
        body = "\n".join(ln for ln in _section().splitlines()
            if not ln.strip().startswith(">"))
        self.assertNotIn("页面顶部是不是", body,
                         "正文仍在教用导航栏那一格判登录态")


if __name__ == "__main__":
    unittest.main()
