"""JD 读过就得存下来，而且落库率要摆在面板上。

2026-08-19 实测的落库率：猎聘 66.3%、BOSS 0.8%、智联 1.4%、**前程无忧 0%**。
而同一批岗的判词里写着「粗筛（读过 JD 正文）」——**JD 读过，然后在会话里扔了。**
猎聘之所以高，是因为它走 CLI，`fetch_details.py` + `jd_store.py` 把落盘做进了流程；
浏览器三家没有对应物，谁也没回头补过。

这件事躺了一个月没人发现，因为**没有任何地方显示这个数**。所以这一组盯两件：

1. 规则写进了 `cdp-portals.md`（抓 JD 的同一轮就落库）；
2. 落库率真的一路走到面板上——写盘 → 导出 → 类型 → 组件，四环缺一环它就是装饰。
"""

from __future__ import annotations

import sys
import json
import re
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import export_web_data as ex  # noqa: E402
from jsx import DESKBAR  # noqa: E402


class TheRuleIsWrittenDown(unittest.TestCase):
    def test_browser_channels_are_told_to_persist_in_the_same_round(self):
        doc = (ROOT / "workflows" / "reference" / "cdp-portals.md").read_text(encoding="utf-8")
        self.assertRegex(doc, r"(?:同一次|当次|本次)访问[^。]*(?:保存|落库)")
        self.assertRegex(doc, r"jd_store\.py --save [^。]*--apply")

    def test_listing_alone_never_counts_as_a_saved_body(self):
        import jd_store
        for portal in ("猎聘", "前程无忧", "智联招聘", "BOSS直聘"):
            row = {"portal": portal, "title": "设计", "company": "示例"}
            self.assertFalse(jd_store.has_body(row))
            self.assertTrue(jd_store.has_body(dict(row, description="岗位职责" * 25)))


class TheNumberReachesTheScreen(unittest.TestCase):
    """写盘 → 导出 → 类型 → 组件。缺一环这个数就到不了用户眼前。"""

    def test_export_computes_it(self):
        rows = ex.portal_rows("__不存在的用户__", {}, [], [])
        self.assertTrue(rows, "portal_rows 一个渠道都没给")
        for r in rows:
            self.assertIn("withJd", r, f"{r['name']} 少了 withJd 字段")
            self.assertIsInstance(r["withJd"], int)

    def test_it_counts_only_real_bodies(self):
        """几十个字的占位不算「存过 JD」——与 `jd_store.has_body` 同一条线。"""
        import jd_store
        self.assertFalse(jd_store.has_body({"description": "岗位职责：详见附件"}))
        self.assertTrue(jd_store.has_body({"description": "职" * 80}))

    def test_the_type_declares_it(self):
        t = (ROOT / "web" / "src" / "types.ts").read_text(encoding="utf-8")
        self.assertIn("withJd", t, "Portal 类型里没有 withJd，前端拿不到")

    def test_the_component_shows_it(self):
        c = (ROOT / "web" / "src" / "components" / "Portals.tsx").read_text(encoding="utf-8")
        self.assertIn("withJd", c, "组件没读这个字段——导出算了个没人看的数")
        self.assertIn("职位描述存了", c, "面板上没有给用户看的那句话")

    def test_low_coverage_is_visually_loud(self):
        """低了要变色。常态没有颜色，否则四家全是黄的，警示就不再是警示。"""
        c = (ROOT / "web" / "src" / "components" / "Portals.tsx").read_text(encoding="utf-8")
        self.assertIn("is-thin", c, "低落库率没有任何视觉提示")
        css = (ROOT / "web" / "src" / "theme" / "cockpit.css").read_text(encoding="utf-8")
        self.assertIn(".portal-jd.is-thin", css, "警示色没有对应样式，class 加了也不变色")
        self.assertIn("--caution", css.split(".portal-jd.is-thin")[1][:80],
                      "is-thin 没用警示色")




class BlockedPortalsShoutOnTheDashboard(unittest.TestCase):
    """撞了风控要在面板上**显眼**地说，不能只躺在 portal_budget.json 里。

    被拦的那一刻起这家一个岗也抓不到，而多数情况**只有用户本人能解**（去手机上
    过一条短信）。他看到的现象只会是「怎么最近都没新岗了」——工具停手是对的，
    不告诉他是错的。2026-08-19 猎聘和 BOSS 同一天双双被拦，正是这个场景。
    """

    def test_export_carries_the_block_state(self):
        rows = ex.portal_rows("__不存在的用户__", {}, [], [])
        for r in rows:
            for f in ("blocked", "blockedWhy", "blockedHeldHours"):
                self.assertIn(f, r, f"{r['name']} 少了 {f}")
            self.assertFalse(r["blocked"], "没有额度文件时不该报被封——"
                                           "误报会让用户去过一次根本不需要的短信验证")

    def test_a_real_block_shows_up(self):
        import datetime as dt
        import portal_budget as pb
        data = {}
        pb.block(data, "猎聘", "账号行为异常，要短信验证", dt.datetime.now())
        st = ex._block_state(data, "猎聘")
        self.assertTrue(st["blocked"])
        self.assertIn("短信", st["blockedWhy"], "原因要原样传给用户，别吞成「出错了」")
        self.assertGreater(st["blockedHeldHours"], 0,
                           "不说已经停了多久，用户没法判断换 IP 值不值得现在做")

    def test_the_verification_page_has_a_link(self):
        """「本人完成验证」得给出**能点开的那一页**。

        2026-12-14 用户反馈：总览页只说「需要你在原标签页完成验证」，点进那一块
        只有一行字加一条命令 —— 他得自己去翻哪个标签页弹了验证。地址本来就在
        封控记录里（`--block --where` 存的就是撞上时那个页面），只是没传到面板上。
        """
        data = {"前程无忧": {"page_holds": {"detail": {
            "why": "滑动验证", "where": "https://jobs.51job.com/all/174450998.html"}}}}
        hold = ex._block_state(data, "前程无忧")["pageHolds"][0]
        self.assertEqual(hold["label"], "职位详情")
        self.assertEqual(hold["stage"], "detail")
        self.assertEqual(hold["channel"], "51job-browser")
        self.assertEqual(hold["why"], "滑动验证")
        self.assertEqual(hold["url"], "https://jobs.51job.com/all/174450998.html",
                         "没把撞上时那个页面传给面板，用户不知道去哪儿验")
        self.assertIn("--clear 51job-browser --stage detail", hold["command"],
                      "给了入口却没给验完怎么恢复")
        c = (ROOT / "web" / "src" / "components" / "Portals.tsx").read_text(encoding="utf-8")
        self.assertIn("hold.url", c, "面板没把它渲染成链接")
        self.assertIn("打开要验证的那一页", c, "链接没有可读的文字")
        self.assertIn("portal-hold-alarm", c, "分步暂停需要顶栏集中列出，多项时才能一眼看清")
        self.assertIn("item.site", c, "分步暂停必须注明是哪家网站需要验证")
        self.assertIn("item.hold.label", c, "分步暂停必须注明是哪一步需要验证")
        self.assertIn("postUnblock(hold.channel, hold.stage)", c, "面板没接上一键解除分步暂停")

    def test_a_non_http_where_is_not_made_clickable(self):
        """只放行格式合法的 http(s)：这个串会变成 `<a href>`，来源是调用方传进来的值。"""
        for bad in ("javascript:alert(1)", "https://", "https://jobs.51job.com/a b", "data:text/html,x"):
            with self.subTest(bad=bad):
                data = {"前程无忧": {"page_holds": {"detail": {
                    "why": "滑动验证", "where": bad}}}}
                hold = ex._block_state(data, "前程无忧")["pageHolds"][0]
                self.assertNotIn("url", hold, f"非法地址 {bad!r} 被渲染成了可点的链接")
        # 前后空白和大写 scheme 应被规整并放行；整站封控的 url 也走同一校验
        data = {"前程无忧": {"page_holds": {"detail": {
            "why": "滑动验证", "where": "  HTTPS://jobs.51job.com/all/174450998.html  "}}}}
        hold = ex._block_state(data, "前程无忧")["pageHolds"][0]
        self.assertEqual(hold["url"], "HTTPS://jobs.51job.com/all/174450998.html")
        import datetime as dt
        import portal_budget as pb
        blocked = {}
        pb.block(blocked, "51job-browser", "测试", dt.datetime.now(), where="javascript:alert(1)")
        st = ex._block_state(blocked, "前程无忧")
        self.assertEqual(st["blockedUrl"], "")
        self.assertEqual(st["blockedLanes"][0]["url"], "")

    def test_clearing_a_stage_hold_reconciles_page_results_and_rehold_preserves_where(self):
        import datetime as dt
        import tempfile
        import portal_budget as pb
        from unittest.mock import patch

        budget = {}
        t0 = dt.datetime(2026, 12, 14, 18, 0)
        pb.set_page_hold(budget, "51job-browser", "detail", "滑动验证", t0,
                         "https://jobs.51job.com/all/174450998.html")
        pb.clear_page_hold(budget, "51job-browser", "detail", t0 + dt.timedelta(minutes=5))
        qlog = [
            {"round_id": "r1", "date": "2026-12-14", "expected": ["前程无忧"]},
            {"round_id": "r1", "portal": "51job-browser", "stage": "detail", "outcome": "captcha"},
        ]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "users" / "u" / "job_scraper").mkdir(parents=True)
            with (patch.object(ex, "ROOT", root),
                  patch.object(ex, "_portal_budget", return_value=budget),
                  patch.object(ex, "_stored_details", return_value=[])):
                rows = ex.portal_rows("u", {}, [], qlog)
        row = next(r for r in rows if r["name"] == "前程无忧")
        self.assertEqual(row["pageResults"]["detail"], "已处理验证",
                         "验证已解除后 pageResults 仍显示需验证，顶部提示消不掉")

        pb.set_page_hold(budget, "51job-browser", "detail", "又弹验证", t0 + dt.timedelta(minutes=10))
        self.assertEqual(pb.page_hold_cleared_at(budget, "51job-browser", "detail"), "")
        pb.set_page_hold(budget, "51job-browser", "detail", "首次带链接", t0 + dt.timedelta(minutes=11),
                         "https://jobs.51job.com/all/174450998.html")
        pb.set_page_hold(budget, "51job-browser", "detail", "再次触发未传链接", t0 + dt.timedelta(minutes=12))
        info = pb.page_hold_info(budget, "51job-browser", "detail")
        self.assertEqual(info["url"], "https://jobs.51job.com/all/174450998.html",
                         "重新触发同一步暂停时若未传地址，应保留上次的验证页地址")

    def test_the_type_and_component_render_it(self):
        t = (ROOT / "web" / "src" / "types.ts").read_text(encoding="utf-8")
        for f in ("blocked", "blockedWhy", "blockedHeldHours"):
            self.assertIn(f, t, f"Portal 类型里没有 {f}")
        c = (ROOT / "web" / "src" / "components" / "Portals.tsx").read_text(encoding="utf-8")
        self.assertIn("portal-alarm", c, "没有告警条——被封只在行内加小字等于没说")
        self.assertIn("只有你本人能过", c, "没告诉用户这件事要他自己动手")
        self.assertIn("--clear", c, "没告诉用户验完怎么恢复，他只能干等 24 小时")

    def test_the_alarm_is_styled_loud(self):
        css = (ROOT / "web" / "src" / "theme" / "cockpit.css").read_text(encoding="utf-8")
        self.assertIn(".portal-alarm", css, "告警条没有样式，会渲染成一段普通文字")
        self.assertIn("--lock", css.split(".portal-alarm")[1][:400],
                      "告警条没用红色——不显眼的告警不叫告警")


class EveryNumberOnScreenCarriesItsDenominator(unittest.TestCase):
    """屏幕上的裸数字会**继承读者刚看到的那个分母**。

    实测（2026-08-21）「什么在挡你」那一节：

        你的主场    评过的 687 个岗里，107 个…
        什么在挡你  英语要求 33          ← 出自另一个总体
                    学历/专业 221        ← 同上
                    行业经验太集中 319/687

    前两条数的是「硬性条件没过」的那批，第三条数的是「有四维拆解」的那批 ——
    **两批几乎不重叠**（过不了硬门的岗通常没有拆解）。而它们并排显示，
    紧挨着的句子刚说完 687。读者会把 33 读成 687 里的，而那 33 个
    一个都不在里面。

    这和同一天在 `/job-upskill --applied` 报表里犯的是同一个错：
    **把另一个语料的数搬进当前语境**。
    """

    def test_blockers_all_carry_one(self):
        import export_web_data as ex
        src = (ROOT / "tools" / "export_web_data.py").read_text(encoding="utf-8")
        seg = src[src.index("blockers = []"):src.index("# ---- 简历")
                  if "# ---- 简历" in src else src.index("blockers = []") + 2500]
        n_of = seg.count('"of"')
        n_append = seg.count("blockers.append")
        self.assertEqual(n_of, n_append,
                         f"{n_append} 条阻碍里只有 {n_of} 条带分母 —— "
                         "裸数字会被读成上一句里那个总数")

    def test_the_component_renders_it(self):
        c = (ROOT / "web" / "src" / "components" / "ResumeRead.tsx").read_text(
            encoding="utf-8")
        self.assertIn("b.of", c, "组件没渲染分母，给了也白给")


class ReadJdAtTheRightMoment(unittest.TestCase):
    """卡片 → 预筛 → 只给活下来的读 JD，全在同一次访问里。

    三条都是拿实测换来的，缺一条就退回原样：
    - 先筛后读：前程无忧 194 个里 121 个（62%）光凭薪资就判掉了，给它们读 JD 是白扔额度；
    - 同一次访问：回头补要重开页面（一次新的风控暴露），而且**列表会变**——
      当天 BOSS 过一次 `_security_check` 后搜索结果重排，4 个岗的卡片直接不在页上了。
    """

    def _doc(self):
        return (ROOT / "workflows" / "reference" / "cdp-portals.md").read_text(encoding="utf-8")

    def test_prescreen_runs_before_reading_jd(self):
        d = self._doc()
        self.assertRegex(d, r"卡片[^。\n]*预筛[^。\n]*(?:活下来|通过|保留)[^。\n]*(?:读|取)")
        commands = re.findall(r"(?m)^\s*python tools/([a-z_]+\.py)[^\n]*--apply", d)
        self.assertLess(commands.index("prescreen.py"), commands.index("jd_store.py"))

    def test_return_visit_costs_are_not_hidden(self):
        self.assertRegex(self._doc(), r"列表[^。]*(?:变|重排|刷新)[^。]*(?:风控|限流)")


class PortalsRunInParallel(unittest.TestCase):
    """四家是四个独立账号，跨平台并行安全；同一家内部并发危险。"""

    def _doc(self):
        return (ROOT / "workflows" / "job-scrape.md").read_text(encoding="utf-8")

    def test_same_account_waits_other_sites_can_continue(self):
        import datetime as dt
        import portal_budget as pb
        now = dt.datetime(2030, 1, 1, 12)
        for kind, seconds in (("navigate", 8), ("fetch", 4), ("click", 3)):
            with self.subTest(kind=kind):
                data = {}
                pb.note(data, "BOSS", 1, now, kind)
                for site in ("智联", "猎聘", "前程无忧"):
                    self.assertTrue(pb.check(data, site, now)[0])
                self.assertFalse(pb.check(data, "BOSS", now + dt.timedelta(seconds=seconds - 1))[0])
                self.assertTrue(pb.check(data, "BOSS", now + dt.timedelta(seconds=seconds))[0])

    def test_parallel_across_sites(self):
        d = self._doc()
        self.assertRegex(d, r"(?:跨账号|四家|不同平台)[^。]*(?:并行|一起开工|同时启动)")
        self.assertRegex(d, r"(?:同一家|同账号|同平台)[^。]*(?:禁止|不得|不可)[^。]*并发")

    def test_priority_changes_page_budget_not_start_order(self):
        d = self._doc()
        self.assertRegex(d, r"BOSS\s*>\s*智联\s*>\s*猎聘\s*>\s*前程无忧[^。]*(?:翻页|额度)[^。]*不[^。]*(?:启动|开工)")
        self.assertRegex(d, r"(?m)^\|\s*BOSS\s*\|[^|]*命中率")


class TheBlockBannerLinksToTheFix(unittest.TestCase):
    """只说「要短信验证」不给入口，等于把最后一步又扔回给用户。"""

    # 这三条原来直接读写 `data["猎聘"]["where"]` / `blocked_until`，
    # 也就是**绑死了存储结构而不是规则**。2026-08-21 封控改成按通道分开存，
    # 三条一起坏——而它们要守的那件事（拦截页链接到得了用户手上、解封真的解得开）
    # 一个字都没变。改成走公开读口 `block_state()` / `clear()`。
    def test_budget_records_where(self):
        import datetime as dt
        import portal_budget as pb
        now = dt.datetime.now()
        data = {}
        pb.block(data, "猎聘", "要验证", now,
                 "https://safe.liepin.com/v/intercept/verifysms")
        self.assertEqual(pb.block_state(data, "猎聘", now)["where"],
                         "https://safe.liepin.com/v/intercept/verifysms")

    def test_it_falls_back_to_the_home_page(self):
        """没记到拦截页也要给个能点的——让用户自己去翻哪页要验证是最差的一种。"""
        import datetime as dt
        import portal_budget as pb
        now = dt.datetime.now()
        data = {}
        pb.block(data, "BOSS", "风控", now)
        self.assertTrue(pb.block_state(data, "BOSS", now)["where"]
                        .startswith("https://"))

    def test_clear_wipes_it(self):
        import datetime as dt
        import portal_budget as pb
        now = dt.datetime.now()
        data = {}
        pb.block(data, "智联", "风控", now, "https://x.example")
        self.assertFalse(pb.check(data, "智联", now)[0], "封了却没拦住")
        pb.clear(data, "智联", now)
        ok, _ = pb.check(data, "智联", now)
        self.assertTrue(ok, "解冷却之后还是被拦着")

    def test_a_rate_limited_cli_gets_no_fake_link(self):
        """**CLI 撞的是限流，没有页面可去。**

        `block()` 原来一律把 `where` 退到该平台首页。对浏览器那条是对的
        （用户真要去那儿过验证），对 CLI 那条是**编了一个入口**：
        点开只是猎聘首页，什么也不做，而用户会以为自己漏了一步。
        """
        import datetime as dt
        import portal_budget as pb
        now = dt.datetime.now()
        data = {}
        pb.block(data, "liepin-search", "撞了 RATE_LIMITED", now)
        self.assertEqual(pb.block_state(data, "猎聘", now)["where"], "",
                         "给一条没有页面可去的限流编了个「去处理」链接")
        # 浏览器那条照旧要有——那才是用户真正要去的地方。
        data2 = {}
        pb.block(data2, "liepin-browser", "要短信验证", now)
        self.assertTrue(pb.block_state(data2, "猎聘", now)["where"]
                        .startswith("https://"), "浏览器那条反而没给入口")

    def test_the_panel_says_different_things_for_the_two_lanes(self):
        """面板对两种封控要说不同的话，否则对 CLI 说的每一句都是错的。

        原来两者共用一段文案：「点『去处理』在 Chrome 里打开」（CLI 没有页面）、
        「处理完回来点『我处理好了』」（他什么也没处理）——而那个按钮点下去，
        会在接口**仍然限流**的情况下恢复抓取。
        """
        c = (ROOT / "web" / "src" / "components" / "Portals.tsx").read_text(
            encoding="utf-8")
        self.assertIn("blockedLane", c, "组件没读通道，只能对两者说同一句")
        self.assertIn("搜索和详情均正常后自动恢复", c)
        self.assertIn("python tools/liepin_health.py", c)
        self.assertIn("立即检测", c)
        self.assertIn("needsYou.map", c)
        self.assertNotIn("我换好网络了，继续抓", c)
        ts = (ROOT / "web" / "src" / "types.ts").read_text(encoding="utf-8")
        self.assertIn("blockedLane", ts, "类型里没有 blockedLane")
        ex = (ROOT / "tools" / "export_web_data.py").read_text(encoding="utf-8")
        self.assertIn("blockedLane", ex, "导出没带通道，字段到不了前端")

    def test_a_blocked_portal_is_visible_without_clicking_anything(self):
        """告警**默认就得看得见**，不能藏在折叠区里等人去点开。

        组件里那句注释写着「要顶到最上面，不能只在自己那一行里加个小字」，
        而整块告警都在「从哪些招聘网站找岗」这个默认折叠的 Collapse 底下。
        2026-08-21 在浏览器里真看了一眼才发现：猎聘 CLI 封着 9 小时，
        面板首屏一个字都没有 —— 用户看到的现象只会是「怎么最近都没新岗」。

        **读源码看不出这个**：JSX 全对、文案全对，缺的是 `defaultActiveKey`。
        """
        app = (ROOT / "web" / "src" / "App.tsx").read_text(encoding="utf-8")
        # **2026-08-24：容器换了第三次，守的事没变。**
        # 折叠时代靠 `defaultActiveKey` 自动展开；抽屉时代靠一颗固定按钮；
        # 现在是侧栏「工具与设置」里那一排文字按钮的「招聘网站」—— 宽屏首屏
        # 就能看到，所以**不需要自动展开任何东西**，也不该弹窗打断人。
        # 判据从「会不会自动展开」换成「不点开看不看得见」。
        i = app.index('key: "portals"')
        seg = app[i:i + 4200]
        self.assertIn("被拦住了", seg, "按钮上没有任何被拦住的信号")
        self.assertIn("blockNeedsYou", seg, "那枚标记跟被拦住无关")
        self.assertIn(DESKBAR, app,
                      "那一排按钮没了 —— 告警又要靠点开才看得见")
        css = (ROOT / "web" / "src" / "theme" / "cockpit.css").read_text(
            encoding="utf-8")
        self.assertIn(".deskbtn-alarm {", css, "那枚标记没有样式，会是一团裸字")

    def test_the_link_reaches_the_component(self):
        """「去处理」那个链接要真的走到组件里。

        **2026-08-21：告警条从「一家一行」改成「一条通道一行」**，链接跟着搬进
        `blockedLanes[].url`。平铺的 `blockedUrl` 还在（它是把一家塌成一条的结果，
        别处还在读），但**组件不再读它** —— 断言要跟着搬，否则守的是一个
        没人再走的字段。守的那件事一个字没变：地址要到用户手上、要能点、要新开页。
        """
        c = (ROOT / "web" / "src" / "components" / "Portals.tsx").read_text(encoding="utf-8")
        self.assertIn("blockedLanes", c,
                      "组件没读按通道分行的那份数据，第二条被封的通道界面上不存在")
        self.assertIn("href={b.url}", c, "那一行没把「去处理」的地址接上")
        self.assertIn("去处理", c, "没有可点的入口")
        self.assertIn('target="_blank"', c, "链接不在新标签页开，会把面板顶掉")
        ts = (ROOT / "web" / "src" / "types.ts").read_text(encoding="utf-8")
        self.assertIn("blockedUrl", ts, "类型里没有 blockedUrl")
        self.assertIn("blockedLanes", ts, "类型里没有 blockedLanes")


class TheCliLaneIsPacedAndAccounted(unittest.TestCase):
    def test_requests_are_accounted_before_dispatch_even_when_failed(self):
        import fetch_details as fd
        import portal_budget as pb

        self.assertEqual(fd.INTERVAL_S, pb.gap_for("fetch"))
        rows = [{"url": f"https://example.org/{i}", "title": str(i)} for i in range(5)]
        budget, calls, delays = {}, [], []

        def fetch(runtime, url):
            calls.append(url)
            self.assertEqual(len(budget["猎聘"]["actions"]), len(calls))
            self.assertEqual(budget["猎聘"]["last_kind"], "fetch")
            return {"error": "模拟响应", "code": "RATE_LIMITED" if len(calls) == 3 else "UNKNOWN"}

        with patch.object(fd, "find_runtime", return_value=[]):
            result = fd.run("u", rows, True, fetch=fetch, sleep=delays.append, budget=budget)
            self.assertEqual(result["stopped"], "RATE_LIMITED")
            self.assertEqual(len(budget["猎聘"]["actions"]), 3)
            self.assertEqual(delays, [pb.gap_for("fetch")] * 2)
            retry = fd.run("u", rows, True, fetch=fetch, sleep=delays.append, budget=budget)
            self.assertEqual(retry["stopped"], "BLOCKED")
        self.assertEqual(calls, [r["url"] for r in rows[:3]])

    def test_a_blocked_lane_really_stops_that_lane(self):
        """**问的那条通道**封着就停 —— 批量调用方据此收手。

        原来这条问的是 `remaining_today() == 0`。2026-08-26 那个函数随日上限
        一起删了，于是改问 `check()` —— 本来就该问它：两道公共闸门对同一个
        名字给相反答案，正是这条判据 2026-08-21 记下的那次事故。现在只剩一道。
        """
        import datetime as dt
        import portal_budget as pb
        now = dt.datetime.now()
        data = {}
        pb.block(data, "liepin-search", "IP 被拦截", now)
        self.assertFalse(pb.check(data, "liepin-search", now)[0],
                         "CLI 那条封着还放行——926 次就是这么发出去的")
        # **另一条不受连累**：浏览器只是放慢，不是停。
        self.assertTrue(pb.check(data, "liepin-browser", now)[0],
                        "CLI 的冷却把浏览器那条也停了")
        self.assertTrue(pb.check(data, "猎聘", now)[0],
                        "裸平台名把整家都判停了")
        # 两条都封了才是真的停。
        pb.block(data, "liepin-browser", "要短信验证", now)
        self.assertFalse(pb.check(data, "猎聘", now)[0])

class UnblockingIsAlwaysManual(unittest.TestCase):
    def test_elapsed_time_does_not_clear_a_new_cli_block(self):
        import datetime as dt
        import portal_budget as pb
        data = {}
        now = dt.datetime(2030, 1, 1)
        later = now + dt.timedelta(days=2)
        pb.block(data, "liepin-search", "接口限流", now)
        self.assertFalse(pb.check(data, "liepin-search", later)[0])
        self.assertTrue(pb.check(data, "liepin-browser", later)[0])
        pb.clear(data, "liepin-search", later)
        self.assertTrue(pb.check(data, "liepin-search", later)[0])

    def test_clearing_the_cli_does_not_clear_a_browser_challenge(self):
        import datetime as dt
        import portal_budget as pb
        data = {}
        now = dt.datetime(2030, 1, 1)
        for channel in ("liepin-search", "liepin-browser"):
            pb.block(data, channel, "受限", now)
        pb.clear(data, "liepin-search", now)
        self.assertFalse(pb.check(data, "liepin-browser", now)[0])
        self.assertTrue(pb.check(data, "liepin-search", now)[0])

    def test_the_code_really_never_auto_clears(self):
        """文档说的那件事，拿代码现验一遍 —— 光改文字会再飘一次。

        **这条 2026-08-26 反过来了**：原来验的是「满了要自动放行」。
        它当时验得没错，错的是它验的那件事。"""
        import datetime as _dt
        import portal_budget as _pb
        data = {}
        now = _dt.datetime(2026, 1, 1, 12, 0)
        _pb.block(data, "BOSS", "撞了", now)
        self.assertTrue(_pb.block_state(data, "BOSS", now)["blocked"])
        for days in (1, 2, 30):
            with self.subTest(days=days):
                after = now + _dt.timedelta(days=days)
                self.assertTrue(_pb.block_state(data, "BOSS", after)["blocked"],
                                f"{days} 天后自己解开了 —— 那文档那句"
                                "「工具永远不自动解」又成了空话")
        _pb.clear(data, "BOSS", now + _dt.timedelta(days=1))
        self.assertFalse(_pb.block_state(data, "BOSS",
                                         now + _dt.timedelta(days=1))["blocked"],
                         "人动手也解不开")

    def test_the_server_exposes_an_unblock_endpoint(self):
        s = (ROOT / "tools" / "serve.py").read_text(encoding="utf-8")
        self.assertIn("/api/unblock", s, "面板上没法点解封")
        self.assertIn("def apply_unblock", s)
        self.assertIn('seen_path(user).with_name("portal_budget.json")', s,
                      "解封写的是这个文件，不盯它的 mtime 就不会重导出，"
                      "点完告警条还挂着")

    def test_the_button_and_the_halted_badge_exist(self):
        c = (ROOT / "web" / "src" / "components" / "Portals.tsx").read_text(encoding="utf-8")
        self.assertIn("postUnblock", c, "按钮没接接口")
        self.assertIn("我处理好了", c, "没有解封按钮")
        self.assertIn("portal-halt", c,
                      "勾选框旁边没标「被平台拦住」——用户看到勾是开的会以为它在抓")
        # 钉的是**类名**不是那个词（措辞 2026-08-21 从「已停用」改成
        # 「被平台拦住」：勾选框自己已经在说「用不用」，两件事不能共用一个词）。
        self.assertIn("被平台拦住", c, "那个标记没有说清「拦住」和「你没勾」的区别")


if __name__ == "__main__":
    unittest.main()


class TheTwoTimingsCrossReference(unittest.TestCase):
    """浏览器当场抓、猎聘 CLI 下一条命令抓——两种时机都对，但必须互相指向对方。

    不交叉引用的下场是：读 `cdp-portals.md` 的人看到「同一次访问里读 JD」，
    读 `job-rank.md` 的人看到「Step 7 才抓」，两边都以为对方写错了，
    然后有人去「统一」它们——统一到哪一边都会退化。
    """

    def test_cdp_doc_explains_why_cli_differs(self):
        d = (ROOT / "workflows" / "reference" / "cdp-portals.md").read_text(encoding="utf-8")
        self.assertRegex(d, r"浏览器[^。]*列表[^。]*。CLI[^。]*分批[^。]*。[^。]*预筛[^。]*前")

    def test_rank_separates_browser_visits_and_preselects_before_cli_fetch(self):
        d = (ROOT / "workflows/job-rank.md").read_text(encoding="utf-8")
        seg, = [s for s in re.split(r"(?m)^## ", d)
                if "cdp-portals.md" in s and "prescreen.py --annual-floor" in s]
        self.assertRegex(seg, r"浏览器[^。]*不[^。]*抓取[^。]*/job-scrape[^。]*cdp-portals\.md")
        self.assertRegex(seg, r"预筛[^。\n]*淘汰[^。\n]*排序[^。\n]*。[^。]*预筛后[^。]*fetch_details\.py")
        self.assertLess(seg.index("预筛"), seg.index("fetch_details.py"))

    def test_browser_policy_covers_liepin(self):
        d = (ROOT / "workflows/reference/cdp-portals.md").read_text(encoding="utf-8")
        self.assertIn("猎聘", d.splitlines()[0])
        self.assertRegex(d, r"(?:真实性|入库)[^。]*猎聘[^。]*(?:适用|执行|遵守)")

    def test_cli_is_preferred_but_browser_is_an_exclusive_fallback(self):
        s = (ROOT / "workflows/job-scrape.md").read_text(encoding="utf-8")
        seg, = [part for part in re.split(r"(?m)^#{2,3} ", s)
                if "portal_budget.py --round" in part and "liepin-browser" in part and "--check" in part]
        self.assertRegex(seg, r"(?:放行|可用)[^。]*(?:都要抓|均抓|都抓)")
        self.assertRegex(seg, r"CLI[^。]*(?:挡住|限流|受阻)[^。]*浏览器[^。]*(?:照常|继续|不停)")
        self.assertRegex(seg, r"同一[^。]*(?:不要|禁止|不可)[^。]*(?:同时|并发)[^。]*通道")
        self.assertRegex(seg, r"猎聘[^。]*CLI[^。]*(?:优先|首选)")
        self.assertNotRegex(s, r"猎聘只走\s*CLI|不进常规轮次，只在\s*CLI\s*长期不可用")


class SnapshotsAreSelfContained(unittest.TestCase):
    """`posting.md` 是**归档**，`job_scraper/details/` 是**工作缓存**。
    一份依赖缓存的归档不是归档。

    2026-08-20 对账：284 份快照里 163 份（57%）的 JD 已经取不回来——79 份写着
    「JD 正文见 details/」而缓存里没有那条（指针悬空），84 份两样都没有。
    而这批恰恰是**已经出过材料、有些已经投出去**的岗：面试通常在投递后二到三周，
    届时职位早下线，快照是唯一能回查原文的地方。

    悬空指针比坦白没有更糟——它看起来像存过。所以规则是二选一：
    要么自带正文，要么明写「本轮没取到 JD 正文」。
    """

    def test_the_rule_is_in_the_workflow(self):
        d = (ROOT / "workflows" / "job-apply.md").read_text(encoding="utf-8")
        self.assertRegex(d, r"JD\s*正文[^。]*(?:必须|务必)[^。]*posting\.md[^。]*(?:不许|禁止|不能)[^。]*只写")
        self.assertRegex(d, r"(?:本轮没取到 JD|没取到 JD 正文)")

    def test_snapshot_audit_distinguishes_dangling_and_missing(self):
        import audit_pipeline as audit

        check = audit.check_posting_snapshots_are_self_contained
        self.assertIn(check, dict(audit.CHECKS).values())
        with TemporaryDirectory() as tmp, patch.object(audit, "ROOT", Path(tmp)), \
                patch.object(audit._cli, "pick_user", return_value="u"):
            app = Path(tmp) / "users/u/documents/applications/job"
            app.mkdir(parents=True)
            for body, expected in (("JD 正文见 details/", ["error"]), ("", ["warn"]),
                                   ("本轮没取到 JD 正文", []), ("岗位职责" * 50, [])):
                with self.subTest(body=body[:10]):
                    (app / "posting.md").write_text("- 链接：https://example.org/job\n## JD 原文\n" + body,
                                                    encoding="utf8")
                    self.assertEqual([r[0] for r in check({}, {})], expected)


class TheJdLifecycleIsFullyCovered(unittest.TestCase):
    """JD 三段（抓取→判断→存储）每一格都要有人管，且缺口要说得出来。

    2026-08-20 拉矩阵查出三个空格：

    1. **判词自称「读过 JD」却没存**（283 个）——`needs_recheck` 按 `来源` 措辞判，
       而这些的措辞恰恰是最可信的那一档，从复核队列整个漏出去；
    2. **补抓队列只覆盖猎聘**——缺 JD 的 1116 个里 392 个在浏览器渠道上，
       没有任何工具会去补，而报告只说「待抓 N 个」，读起来像已经全覆盖；
    3. **存了 JD 却还挂「未抓 JD」判词**（156 个）——正文已在库里，判词还是旧的。

    三个都不是「代码写错」，是**没人负责这一格**——所以钉的是覆盖，不是行为。
    """

    def test_claimed_read_without_body_is_a_distinct_predicate(self):
        """「判据够不够硬」和「证据还在不在」是两个问题，不能合并。"""
        import fetch_details as fd
        e = {"rank_breakdown": {"来源": "粗筛（读过 JD 正文）"}}
        self.assertFalse(fd.needs_recheck(e), "措辞可信，第一个谓词本来就不该认它")
        # 第二个谓词按「库里有没有」判——没有活动用户时用假用户，必然查不到
        self.assertTrue(fd.judged_without_stored_body("__不存在的用户__", e))

    def test_recheck_and_cli_report_separate_browser_work(self):
        import contextlib
        import io
        import fetch_details as fd

        with TemporaryDirectory() as tmp, patch.object(fd, "ROOT", Path(tmp)), \
                patch.object(fd.st, "ROOT", Path(tmp)), patch.object(fd._cli, "pick_user", return_value="u"):
            data = {
                "card": {"证据": "⚠ 依据来自列表页字段，未经 JD 正文复核"},
                "claim": {"来源": "粗筛（读过 JD 正文）"},
                "other": {},
            }
            seen = {k: {"url": "https://example.org/" + k, "title": k, "status": "ranked",
                        "portal": "liepin-search", "rank_breakdown": v} for k, v in data.items()}
            seen["browser"] = {"url": "https://www.zhipin.com/job_detail/1.html", "title": "浏览器岗",
                               "status": "new", "portal": "boss-browser"}
            folder = Path(tmp) / "users/u/job_scraper"
            folder.mkdir(parents=True)
            (folder / "seen_jobs.json").write_text(json.dumps({"seen": seen}), encoding="utf8")
            self.assertEqual(fd.missing_urls("u"), [])
            self.assertCountEqual([r["title"] for r in fd.missing_urls("u", recheck=True)], ["card", "claim"])
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(fd.main(["--recheck"]), 0)
            self.assertRegex(output.getvalue(), r"boss-browser\s+1")
            self.assertRegex(output.getvalue(), r"列表[^。]*(?:变|重排)[^。]*/job-scrape")
            self.assertIn("--browser-list", output.getvalue())

    def test_the_audit_watches_the_evidence_gap(self):
        import audit_pipeline as audit
        names = [n for n, _ in audit.CHECKS]
        self.assertTrue(any("自称读过" in n for n in names),
                        "审计里没有「判词自称读过就必须存下」这一项")
