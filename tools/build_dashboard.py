#!/usr/bin/env python3
"""求职总览页的**数据层**：解析投递目录、匹配投递记录、算流水线与逐岗的下一步。

## 它曾经还负责渲染

这个文件自己吐过一整页 HTML，与 `web/` 那个 React 应用并存。两套各有一份布局、
一份文案、一份 CSS，于是「同一条规则只修一侧」反复发生：

- 判词的「粗筛：」前缀在网页版剥掉了，单页版一直印着
- `optional` 与 `silent_fail` 两个字段单页版守着，而导出器没带给网页版，它守不住
- 两边 CSS 变量名不一样，还互相抄错过
- 「材料就绪」的计数口径飘过一次

渲染那 738 行已经删掉。`/job-dashboard` 改成起 `serve.py`，页面是 `web/` 那套 React。
**这里只剩解析与计算**。`serve.py` 与 `export_web_data.py` 读的是
`match_tracker` / `job_next_step` / `next_step` / `resolve_score` / `load_tracker` /
`find_applications` 这一组，所以本文件**不要删**——名字里虽然有 dashboard，
它已经不再产出任何 HTML。

⚠️ **`build_model()` 与 `load_seen_jobs()` 只有测试在调**（本文件没有 `main()`，
两个消费者也都没导入它们）。那是**故意的**，不是没人管：判据、代价、以及撤掉它
的两条路，全写在 `build_model` 自己的 docstring 里，**不在这儿复述**。

> 这一段原来复述了一遍，而且停在旧结论上（「要么让消费者真去用它，要么把围着它
> 的测试改成对着 `export_web_data` 断言」）—— 函数那边后来把账算清了：8 个测试
> 各造一棵临时目录树才能替代它，所以它留下，代价用一条钉两边相等的测试兜住。
> **同一个决定两个住址，读模块头的人会去做一件已经被否掉的重构。**
> 2026-09-01 扫「一句话几个生产者」时撞见。

无第三方依赖；仓库内只用 `doctor` 与 `_cli`——两者都不回头 import 本文件，方向单向。
"""
from __future__ import annotations

import csv
import datetime as _dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cli  # noqa: E402  （词表正本；stdlib-only，方向单向）

# 环境探测与「打过分」的计数都复用 `doctor.py`——判断只写一遍，命令行与面板的口径
# 就不会漂。doctor 只用标准库、不 import 本仓库任何模块，所以依赖是**单向的**：
# 这里可以用它，它不能用这里。
#
# > `n_processed` 原来定义在本文件，而 doctor 自己数了一套（`status == "ranked"`）。
# > 实测两处对不上：自检说「已评 193」，面板说「打过分 195」。想让 doctor 改用这里
# > 的函数时撞上**循环导入**——build_dashboard 要 doctor 的 probe_env，doctor 又要
# > 这里的 n_processed，谁先加载决定成败，而失败是**静默降级**成各数各的。
# > 所以把函数挪到了依赖链的下游（doctor），这里再导出给别人用。
#
# import 失败不该让整个导出挂掉：面板的主要价值是流水线视图，环境那块是附加的。
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tracker  # noqa: E402  终结态与状态词表的家（见 job_next_step）——没有兜底，
#                             它挂了就该炸在 import，而不是在半路 NameError

from doctor import n_processed, n_waiting  # noqa: E402,F401
#                             ^ 两个计数**没有兜底**，和上面的 `tracker` 同一个理由：
#                             它们是口径正本，doctor 挂了就该炸在 import。
#
# 这里原来有一份 `except` 里的副本，写着「口径必须与那边一致」——而没有任何东西
# 在验那句话。**它复制的恰恰是本文件上面记着的那次事故的主角**：`n_processed`
# 两处各写一套，自检说「已评 193」、面板说「打过分 195」。为「doctor 被删/改坏」
# 这种情况留一份静默偏离的副本，正是把那次事故的条件重新装回来。
#
# 而「import 失败不该让整个导出挂掉」那条理由只覆盖**环境那块**（下面两个），
# 它们有 `if ... else` 的消费点，缺了页面照样完整；计数缺了页面就是错的。
try:
    from doctor import (probe_env as _probe_env,  # noqa: F401
                        template_tokens as _template_tokens,
                        placeholders as _placeholders)
except Exception:  # pragma: no cover - 只在 doctor.py 被删/改坏时触发
    _probe_env = None
    _template_tokens = None
    _placeholders = None

REPO_ROOT = Path(__file__).resolve().parent.parent

# 摘要行里有全角（）·，cp1252 编不了。dashboard.html 早已正确写盘之后，print 抛
# UnicodeEncodeError 会让 /job-dashboard 以非零退出 + traceback 收场，agent 于是报告
# 「生成失败」，末尾那条「哪些投递目录没上板」的警告也一并丢失。
# 与 tools/lint_skills.py 的同类保护一致。
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="backslashreplace")

# ---------------------------------------------------------------- data loading


#: 「可以投的岗位」少于这个数就该去补货。**这是全仓库唯一的「够不够」定义**，
#: 面板催补货、前端的材料缺口提示都以它为准。
#: （`/job-auto --target` **曾经**默认取它，2026-08-13 按 `job-auto.md` 那条
#: 改掉了 —— 现在 auto 不再拿它当目标。）
#:
#: 取 5 的理由与前端 `App.tsx` 的 `MATERIALS_FLOOR` 同源（那边是同一个 5，
#: 管的是「材料缺口」提示）：手上少于 5 个能投的岗时，投递这件事随时可能停摆，
#: 而补货走一轮要几分钟——**补货的前置时间比名单见底的速度长**，
#: 所以要在见底之前就提醒，不能等到 0。
#:
#: **这一支 2026-10-14 给的命令是 `/job-auto`**（原来写的是
#: 「`/job-scrape` + `/job-rank` 走一轮」，那句有两处过时：`/job-scrape`
#: 抓完已经自动评分，而它也不出材料）。`/job-auto` 同样先抓，
#: 「前置时间比见底长」那条理由一点没丢。
#:
#: > 这个数被拍过第二次：`/job-auto` 的 `--target` 一度写成 10，而本常量是 5，
#: > 两个数管同一件事（手上要有几个能投的岗）。同一概念两个数，用户看面板和看
#: > auto 的报告会得到两种「够了」。**要改就改这里，别在流程文件里另写一个。**
SHORTLIST_FLOOR = 5

#: 国内招聘的季节节奏：月份 → (档位, 为什么)。
#:
#: **这是全国性的劳动力市场节奏，不是某个行业的偏好**——所以它不违反
#: 「工具行业无关」那条：它跟着日历走，不跟着行业走。
#:
#: 两个峰、两个谷，成因都在制度上：
#:   金三银四 —— 年终奖发完，人开始动；新一年的编制和预算也刚下来。
#:   金九银十 —— 下半年编制释放，且要赶在年底前让人到岗、过完试用期。
#:   七八月   —— HR 与面试官休假，面试排不齐；上半年编制多已用完。
#:   十二到二月 —— 年底封编制，多数人等年终奖，年后才动。
#: 五六月与十一月是平季：不旺不淡，没什么可说的，就不说。
HIRING_SEASON = {
    3: ("旺", "金三银四"), 4: ("旺", "金三银四"),
    9: ("旺", "金九银十"), 10: ("旺", "金九银十"),
    7: ("淡", "七八月是淡季：HR 和面试官都在休假，面试排不齐"),
    8: ("淡", "七八月是淡季：HR 和面试官都在休假，面试排不齐"),
    12: ("淡", "年底封编制，多数人等年终奖，年后才动"),
    1: ("淡", "年底封编制，多数人等年终奖，年后才动"),
    2: ("淡", "年底封编制，多数人等年终奖，年后才动"),
}

#: **校招的日历和社招不是一回事。** 上面那张是社招节奏；在读/应届按这张。
#:
#: 最要紧的分歧在七八月：社招那边是淡季（HR 休假、面试排不齐），
#: 而校招那边正是**秋招提前批** —— 全年最重要、也最早的一个窗口。
#: 一个在读的学生八月打开面板，照社招那张表会被告知「七八月是淡季」，
#: **正好说反**，而那正是他该动起来的时候。
#:
#: 十二月到一月同理：社招封编制、等年终奖，校招那边是秋招收尾加春招备战，
#: 不是「什么都别做」。
CAMPUS_SEASON = {
    7: ("旺", "秋招提前批"), 8: ("旺", "秋招提前批"),
    9: ("旺", "秋招正式批"), 10: ("旺", "秋招正式批"),
    11: ("旺", "秋招正式批"),
    3: ("旺", "春招"), 4: ("旺", "春招"),
    5: ("淡", "五六月是校招空档：秋招还没开、春招已经收尾"),
    6: ("淡", "五六月是校招空档：秋招还没开、春招已经收尾"),
}

#: 资料里「求职状态」写着这些词时，按校招日历算。
#: **判据只认这一个字段**，不去猜年龄、学历、工作年限 —— 猜错的代价是
#: 给一个正在秋招的学生说「现在是淡季」。
CAMPUS_WORDS = ("在读", "应届", "在校")


#: 春节（农历正月初一）的**公历**日期。上面那两张表按公历月分档，而这一天
#: 是农历的 —— 它在 1 月 21 日到 2 月 20 日之间浮动，年份不同能差整整一个月。
#:
#: ## 为什么非要它不可
#:
#: 国内一年里最深的招聘低谷不是「十二到二月」这么粗的一档，是**春节前后那三四周**：
#: HR 大量休假、面试排不上、审批停摆，节后开工才逐步恢复。而「金三银四」的
#: 那个「三」，起点是**元宵之后**，不是公历 3 月 1 日 —— 2026 年春节在 2 月 17，
#: 元宵在 3 月 3，那一年三月头一周市场还没醒，而按月分档的表已经在喊旺季了。
#:
#: ## 只有表，没有算法
#:
#: 农历要天文历，而这个仓库只用标准库。春节日期几十年前就定死了，是硬事实，
#: 查一次抄进来即可。**表用完就诚实地说「不知道」，绝不外推** ——
#: 「上一年加 11 天」这种近似会错到十几天，比不说更坏
#: （同这个模块已有的那条「认不出来就返回 None，不猜」）。
SPRING_FESTIVAL = {
    2026: (2, 17), 2027: (2, 6), 2028: (1, 26), 2029: (2, 13), 2030: (2, 3),
    2031: (1, 23), 2032: (2, 11), 2033: (1, 31), 2034: (2, 19), 2035: (2, 8),
}

#: 节前多少天开始冻：腊月中下旬起，返乡与年会把日程吃掉，新流程基本不开。
FREEZE_BEFORE = 14
#: 节后多少天算「还没开工」：正月初七 / 初八是通行的开工日。
FREEZE_AFTER = 7
#: 到元宵（正月十五）才算真正回到常态 —— 也是「金三银四」真正的起点。
LANTERN_AFTER = 15


def spring_festival(year: int):
    """那一年的春节是哪天。**表里没有就返回 None**，不外推。"""
    md = SPRING_FESTIVAL.get(year)
    return _dt.date(year, *md) if md else None


#: 国庆黄金周：**公历固定 10 月 1–7 日**，不用查表（春节要表是因为它是农历的）。
#:
#: 它和春节那个坎是两件事，别合并：
#:
#:     春节   三四周的冻结，**压过**月份表 —— 那段时间「现在是淡季」这句话
#:            既太轻也太晚，他要知道的是「没回音不怪你的材料」。
#:     国庆   七天的暂停，落在「金九银十」的**正中间**。十月是旺季没错，
#:            但头一周没人上班 —— 所以它是**补一句**，不是改结论。
#:
#: 全仓搜过（2026-08-24）：`国庆` / `黄金周` / `长假` 全是 0 命中。
NATIONAL_DAY_BEFORE = 5
NATIONAL_DAY_LAST = 7
NATIONAL_DAY_AFTER = 14


def national_day_phase(today):
    """国庆假期这一档 → 一句补充，不在这个窗口里就 None。

    **只补一句，不改结论。** 十月本来就是旺季，这七天不改变「该投」这件事，
    只改变「这几天发出去什么时候有人看」和「这几天的沉默算不算数」。
    """
    y = today.year
    start = _dt.date(y, 10, 1)
    end = _dt.date(y, 10, NATIONAL_DAY_LAST)
    if start - _dt.timedelta(days=NATIONAL_DAY_BEFORE) <= today <= end:
        return ("假期",
                "不过 10 月 1–7 日是国庆假期：这几天发出去的要等节后才有人看，"
                "别按这几天的沉默下结论")
    if end < today <= _dt.date(y, 10, NATIONAL_DAY_AFTER):
        return ("刚回来",
                "不过国庆刚过：假期里积压的简历这一周一起被翻，"
                "回得比平时慢一点是正常的，先别急着改材料")
    return None


def spring_festival_phase(today):
    """现在是不是卡在春节那个坎上 → (档位, 说给用户的话)，不是就 None。

    三档，因为它们对「下一步做什么」的含义完全不同：

        冻结    节前两周 ~ 节后开工。投了也多半没人看 ——
                这一档最要紧的作用是**别让他把没回音当成简历的问题**。
        刚开工  开工 ~ 元宵。人回来了但还在收拾，是个爬坡。
        （其余） 不说。

    **年份不在表里就一句都不说**，和 `hiring_calendar` 认不出求职状态时同一个
    处理：说错季节比不说更坏。
    """
    cny = spring_festival(today.year)
    if cny is None:
        return None
    gap = (today - cny).days
    if -FREEZE_BEFORE <= gap <= FREEZE_AFTER:
        return ("冻结",
                f"这几周是春节前后（今年正月初一是 {cny.month} 月 {cny.day} 日）："
                f"HR 大量休假、面试排不上、审批也停着。"
                f"这段时间投出去没回音说明不了你材料的事，别据此改简历。"
                f"节后开工那两周人一起回来，是全年最好的窗口之一——现在把料备齐")
    if FREEZE_AFTER < gap <= LANTERN_AFTER:
        return ("刚开工",
                f"刚过春节，人陆续回岗但还在收拾（元宵之后才算完全恢复）。"
                f"现在投是对的时候——比节前那两周强得多，"
                f"但头几天回得慢，别急着下结论")
    return None


def hiring_calendar(stage: str | None):
    """按他在职业的哪一段挑日历。**认不出来就返回 None** —— 不猜。

    认不出时上层一句季节的话都不说：说错季节比不说更坏 ——
    它会让人在该动的时候按兵不动，或者在真淡季白投一轮。
    """
    s = (stage or "").strip()
    if not s:
        return None
    if any(w in s for w in CAMPUS_WORDS):
        return CAMPUS_SEASON
    return HIRING_SEASON


#: 距下一个旺季还有多少天以内，才值得在建议里提它。
#: 一个月：再早说，用户这一个月什么也做不了，那就成了噪音。
SEASON_HEADS_UP_DAYS = 31


def off_supply_note(off) -> str:
    """「你关掉的那家其实是主要供给」—— 一句话，拼在任何劝人补货的建议后面。

    `off` 是 `export_web_data.off_supply()` 的返回：`(名字, 个数, 占比)` 或 None。
    判据（什么时候够格说、为什么用累计数而不是「现在还剩」）都在那边，
    **这里不重判**，只负责措辞。

    **不替他决定开不开。** 他关掉那家可能有自己的理由（命中率确实低）。
    这句话只负责让「去补货」和「供给关着」在同一屏上出现 —— 此前它们
    从不照面：实测 2026-08-24，面板一边劝「旺季用来补新的」，一边
    在渠道那一段把贡献了 84% 可投岗的那家显示成关着。
    """
    if not off:
        return ""
    name, n, share, held = (list(off) + [0])[:4]
    # **中文名两边不加空格，拉丁名要加。** 四家里「BOSS」是拉丁的，
    # 「猎聘 / 智联 / 前程无忧」是中文 —— 一律加空格会印出「你把 猎聘 关掉了」。
    name = name if re.search(r"[一-鿿]", name) else f" {name} "
    head = (f"不过你把{name}关掉了，而你能投的岗有 {share}% 是它给的"
            f"（累计 {n} 个）")
    if held:
        # **它现在打开也抓不到。** 开关是他的，封控是平台的（两份状态、
        # 两个主人，见 `off_supply`）——这句话此前只读了开关那一份，
        # 于是在封控期里照样劝「开回来」，照做的结果是抓到 0 个。
        # 供给占比那半仍然要说：那是他放行之后该动手的理由。
        # **不许说「到点之后再开」。** 2026-08-26 起封控不会自动到点解开
        # （`portal_budget._one_lane`）—— 那句话会让他一直等一个不会来的时刻。
        #
        # ⚠️ **这里带的是「已经封了多久」，不是解封时刻。** 原来插的是
        # `blockedUntil`，而那是一串 ISO：屏幕上真的会印
        # 「被平台拦着（2026-08-27T15:56 起）」—— 机器格式上屏，
        # 而且用「起」去说一个「解封」时刻，语义还是反的。
        # 判据同 `portal_budget`「报『已经封了多久』，不报『还剩多久』」。
        return (head + f"。它现在被平台拦着（已经停了 {held} 小时），"
                f"这会儿开回来也抓不到 —— 先去上面那条告警里放行它，"
                f"再回这一页的「招聘网站」那一段点一下")
    return (head + f"——不开回来，这一轮补到的会少一大半。"
            f"要开就在这一页的「招聘网站」那一段点一下")


def application_index(applications, entries):
    apps, peers = {}, {}
    for rows, grouped in ((applications, apps), (entries, peers)):
        for row in rows:
            url = _cli.norm_url(row.get("url") or "").split("#", 1)[0]
            grouped.setdefault(url, []).append(row)
    return apps, peers


def match_application(entry: dict, applications: list, entries, *, index=None) -> dict | None:
    url = _cli.norm_url(entry.get("url") or "").split("#", 1)[0]
    if not url:
        return None
    candidates = index[0].get(url, []) if index is not None else [a for a in applications
                  if _cli.norm_url(a.get("url") or "").split("#", 1)[0] == url]
    if not candidates:
        return None
    peers = index[1].get(url, []) if index is not None else [e for e in entries
             if _cli.norm_url(e.get("url") or "").split("#", 1)[0] == url]
    exact = [a for a in candidates if a.get("url") == entry.get("url")]
    if len(candidates) > 1 or len(peers) > 1 or not exact:
        title = re.sub(r"[\W_]+", "", (entry.get("title") or "").lower())
        titles = {re.sub(r"[\W_]+", "", (e.get("title") or "").lower()) for e in peers}
        matched = []
        for app in candidates:
            folder = re.sub(r"[\W_]+", "", app.get("dir", "").lower())
            longest = max((t for t in titles if t and t in folder), key=len, default="")
            if title and title in folder and (not longest or title == longest):
                matched.append(app)
        candidates = matched
    return max(candidates, key=lambda a: (bool(a.get("outreach")), bool(a.get("resume")),
                                         len(a.get("interview_preps") or [])), default=None)


def dedup_apps_by_url(apps) -> dict:
    """`url -> 那个投递目录`。同一链接下有两个目录时，留信息更全的那个。

    同一 URL 可能对应多个投递目录（对同一岗跑过两次 `/job-apply`，公司名归一化
    不同：腾讯 vs 腾讯科技）。直接字典推导是「后者胜出」，会把前一个目录里已经
    生成好的 resume.pdf 与面试准备链接静默藏起来。保留信息更全的那个，
    并把冲突说出来。

    **这一段原来在两个文件里逐字各一份**（本文件的 `build_model` 与
    `export_web_data.main`）—— 连那句警告的措辞都一样。挑哪个更全是**判断**，
    两份判断迟早分叉：一边改了排序键，另一边照旧，同一份数据两个面板显示
    不同的目录，而警告还都说「面板只显示 X」。
    """
    out: dict = {}
    for a in apps:
        if not a["url"]:
            continue
        prev = out.get(a["url"])
        if prev is None:
            out[a["url"]] = a
            continue
        richer = max(prev, a, key=lambda r: (bool(r.get("outreach")), r["resume"],
                                             len(r["interview_preps"])))
        out[a["url"]] = richer
        print(f"警告: 投递目录 {prev['dir']} 与 {a['dir']} 指向同一职位链接，"
              "总览会结合职位名匹配材料", file=sys.stderr)
    return out


def season_note(months, today, stage: str | None = None,
                ready: int = 0, off_supply=None) -> str:
    """「你这批投在什么季节、现在是什么季节」——一句话，说不出就返回空串。

    **只在它能改变下一步做什么的时候才说。** 三种情况：

    1. 那批投在淡季、而旺季就要来 → 别急着再投，这两周把材料备好；
    2. 那批投在淡季、而现在已经进旺季 → 可以再投一轮了，条件变了；
    3. 其余（投在旺季、或现在还在淡季深处）→ 不说。季节解释不了它，
       硬提一句只会给人一个「不是我的问题」的台阶下。

    `months` 是那批投递的月份列表。判据看**多数**：偶尔一两个落在淡季
    说明不了什么，八成以上都在淡季才是「这批赶上了淡季」。
    """
    months = [m for m in months if m]
    if not months:
        return ""
    # **先挑日历。** 校招和社招的旺淡月份不一样，最要紧的分歧在七八月：
    # 社招淡、校招正是秋招提前批。挑不出来（资料里没写求职状态）就一句都不说 ——
    # 说错季节比不说更坏，它会让人在该动的时候按兵不动。
    cal = hiring_calendar(stage)
    if cal is None:
        return ""
    slack = sum(1 for m in months if cal.get(m, ("", ""))[0] == "淡")
    if slack < len(months) * 0.8:
        return ""                       # 不是「这批赶上了淡季」，别拿季节说事
    # **春节那个坎压过月份表。** 那两张表按公历月分档，而这件事按农历走：
    # 卡在冻结期里时，「现在是淡季」这句话既太轻也太晚 —— 他要知道的是
    # 「没回音说明不了你材料的事」和「节后开工那两周就是窗口」。
    # 表里没有那一年就返回 None，这一段自动跳过（`spring_festival_phase`）。
    phase = spring_festival_phase(today)
    if phase:
        return "另外：" + phase[1]
    # **国庆那七天是补一句，不是改结论**（判据见 `national_day_phase`）——
    # 和上面春节那个坎正相反：十月本来就是旺季，假期不改变「该投」，
    # 只改变「这几天发出去什么时候有人看」。所以它拼在句尾，不 return。
    holiday = national_day_phase(today)
    tail = ("。" + holiday[1]) if holiday else ""
    # 只拼在「已经进旺季」那一支：假期窗口（9/26–10/14）整个落在旺季月份里，
    # 下面那条「旺季还有 N 天」永远轮不到 —— 在那儿也加一份是投机代码。
    now_tier, now_why = cal.get(today.month, ("平", ""))
    if now_tier == "旺":
        return (f"另外：那批全投在淡季，而现在已经进{now_why}了"
                f"——条件变了，值得再投一轮{tail}")
    # 下一个旺季还有多远
    #
    # ⚠️ **三月那一档的起点跟着春节走，不是 3 月 1 日。** 「金三银四」的「三」
    # 指的是元宵之后 —— 2026 年春节 2 月 17、元宵 3 月 3，那一年三月头一周
    # 市场还没醒，而按月分档的表已经在喊旺季了。校招的「春招」同理。
    # 算得出元宵就用它，算不出（年份不在表里）就退回月初，并且**不声张** ——
    # 退回去只是少几天精度，不是错话。
    cny = spring_festival(today.year) or spring_festival(today.year + 1)
    lantern = cny + _dt.timedelta(days=LANTERN_AFTER) if cny else None
    for ahead in range(1, SEASON_HEADS_UP_DAYS + 1):
        d = today + _dt.timedelta(days=ahead)
        tier, why = cal.get(d.month, ("平", ""))
        if tier == "旺" and d.month == 3 and lantern and d < lantern:
            continue                    # 三月到了，元宵还没到 —— 那还不算开春
        if tier == "旺":
            head = f"另外：那批全投在淡季，而{why}还有 {ahead} 天开始"
            # **「备料等旺季」只对手上没料的人成立。**
            # 手上已经攒着一批备好没发的时候，这句话是在让他压着不发 ——
            # 而岗位会关：实测活动用户 2026-08-23，11 个岗的材料做出来了，
            # 岗却在他发出去之前先下线（`lost`）。压两周，这一类只会更多。
            #
            # 旺季的价值在**新岗多、HR 活跃**，那是给下一批用的；
            # 手上这批的窗口是各自的职位挂多久，跟旺季没关系。
            # 两件事不冲突，但说反了就会让人白等。
            if ready >= SHORTLIST_FLOOR:
                # **「别等」之后那句「那先发哪个」不在这里，在 `_ready_text`。**
                #
                # 这里原来也印一份（`old_tail`）。两处当年在不同的分支上，
                # 只会触发一个；这个函数 2026-08-30 挪进 ready 那一支之后
                # **两处同时触发**，用户那句「下一步」里同一件事说了两遍。
                # 判据见 `_ready_text._tail` 的 docstring —— 那里现在是唯一住址。
                #
                # 这一段仍然合理地引出它：上一句刚说完岗位会在他发出去之前下线
                # （实测 2026-08-23：>14 天那一档 8/34 已下线，≤14 天只有 2-7%），
                # 而 `_ready_text` 那句就排在这一段前面，读下来是连的。
                #
                # 「旺季用来补新的」是一条补货建议 —— 供给关着时它兑现不了。
                # 判据见 `off_supply_note`。
                # 「已经白做了几个」那半句**不在这里** —— 它跟季节没关系，
                # 现在住在 `_ready_text._tail`，两季都说。
                return (head + f"——但手上那 {ready} 份备好的别等："
                        f"岗位各有各的窗口，跟旺季没关系。"
                        f"旺季用来补新的"
                        + (f"。{off_supply_note(off_supply)}"
                           if off_supply_note(off_supply) else ""))
            return head + "——这两周正好把简历和材料备齐，到时候集中投"
    return ""


#: 「投了这么多、一个回音都没有」要报警的门槛：**已决出结果**的投递数。
#:
#: 用三倍法则（rule of three）推出来的，不是拍的：N 次里 0 次成功时，
#: 真实成功率的 95% 上界约等于 3/N。20 → 15%，而国内主流招聘平台
#: 网申/打招呼的正常回复率就在 5-15% 这一档 —— 也就是说到 0/20，
#: 「我这批明显低于正常」才刚说得出口；更早报警是在拿运气当结论。
NO_REPLY_ALARM = 20


def report_groups(rows, entries):
    """为投后报表补全显示字段，保留原始投递行及顺序，不改动输入。"""
    by_url = {}
    for entry in entries.values():
        if isinstance(entry, dict) and isinstance(entry.get("url"), str) and entry["url"].strip():
            by_url.setdefault(_cli.norm_url(entry["url"]), []).append(entry)
    overall, direct = [], []
    for row in rows:
        source = (row.get("source") or "").strip()
        matches = by_url.get(_cli.norm_url(source), []) if source else []
        if len(matches) > 1:
            matches = [e for e in matches if row.get("role") and e.get("title") == row["role"]]
        job = matches[0] if len(matches) == 1 else {}
        fallback = job.get("compIndustry")
        industry = (row.get("sector") or "").strip() or (fallback.strip() if isinstance(fallback, str) else "")
        agency = _cli.via_headhunter(job)
        item = dict(row, sector=industry or "未标注行业", channel=tracker.channel_of(row),
                    via_headhunter=agency)
        overall.append(item)
        if agency is False:
            direct.append(item)
    return {"overall": overall, "direct": direct, "show_direct_rates": len(direct) >= NO_REPLY_ALARM}


#: 「去催一下」那半句 —— **一句话，一个出处，且里面不许再有第二个天数。**
#:
#: 它原来是六份硬写的字面串（本文件 5 处 + `doctor.py` 1 处），
#: 内容是「先催一遍（投完 X-Y 天跟进是常规动作）」。两个毛病：
#:
#: 1. **它给了第二个天数。** 而这句话只在**已经越过静默线**
#:    （`followups.QUIET_DAYS`）之后才显示 —— 于是自检的第一屏长这样：
#:
#:        投出去 85 个，76 个已经过了 10 天，一个回音都没有。下一步：
#:            /job-outcome followup     # 先催一遍（投完 X-Y 天跟进是常规动作）
#:
#:    读的人只会得出一个结论：那我早该催了，你怎么等到第 10 天才说。
#:    那个小数说的是**礼节上多久可以催**，静默线是**工具什么时候主动提醒**——
#:    两件事，并排放着没人分得出来。这句话被显示的时候，那个数从来不成立。
#: 2. **六份实现。** `test_one_silence_line` 早就立过同一条规矩，
#:    但它只扫 `workflows/`，够不着 `tools/` —— 六份就在那儿活了下来。
#:
#: 现在这句话不带数，只留它真正要给的东西：**催一下不算催得紧**。
#: 全仓的天数只剩 `followups.QUIET_DAYS` 一个。
#: （`doctor.py` 另有一份内联副本 —— 它按契约不许 import 本仓库任何模块，
#: 那边的注释指回这里。改这句要两处一起改，`test_one_silence_line` 盯着。）


def _ready_text(left: int, strong=None, old_n: int = 0,
                asked=None, lost: int = 0) -> str:
    """「材料备好还没投」这句话，要按判词分两档说。

    `04-job-evaluation.md` 给这两档的定义本来就不是一回事：
    「值得投」是**投**，在沟通中补缺口；「可以考虑」是**先问清楚**关键信息再决定。
    前者是一个动作，后者是一个待办。

    2026-08-13 实测：这句话报「还有 63 个岗材料就绪但没投」，而那 63 个里
    **59 个是「可以考虑」**，真正可以直接发的只有 4 个。用户读到的是「63 次
    复制粘贴」，实际是「4 次复制粘贴 + 59 件要先想清楚的事」。

    `strong` 传 None（老调用点没传）时退回原来那句，不猜。

    ## `old_n`：这批里排得最久的那几个，先发

    岗位会在他发出去之前先下线。实测 2026-08-23，有材料没投的岗按**队列岗龄**
    （`first_seen` → 今天）分桶，已下线的比例是
    **≤7 天 2/27、8-14 天 2/95、>14 天 8/34（23%）** —— 超过两周那一档，
    将近四分之一已经没了；而他手上正有 13 个在那一档。

    所以**先发最老的**：新的明天还在，老的可能就没了。这不是「老的更值得投」——
    分数一点没变，变的只是**还剩多少时间**。

    ⚠️ 这句只在真有那一批时才说（`old_n > 0`），而且**只加一句**，不改上面
    那两档的分法：判词分档回答「该不该发」，岗龄回答「先发哪个」，两件事。
    """
    def _tail() -> str:
        """**这句话只有这一个住址。**

        它原来还有一份在 `season_note` 里（`old_tail`）。两处当年在不同的分支上，
        只会触发一个；`season_note` 2026-08-30 挪进这一支之后**两处同时触发**，
        用户那句「下一步」里同一件事说了两遍 —— 实测那一行 230 字，
        「其中 N 个排了两周以上……分数没变，是它们还剩的时间少了」出现两次。

        当时有一条守卫写着 `BD.count("分数没变，是它们还剩的时间少了") == 2`，
        注释是「同一件事的另一个入口」—— **它把「两个住址」当成了正确状态**，
        于是分支合并之后照样绿。判据现在反过来：只许有一份。

        合并时留下的是两处各自更好的那一半：这边的实测数据（那一档近四分之一
        在发出去之前下线），加上那边的「怎么认出是哪几个」——
        「从它们开始」说得出「哪几个」才有用，名单是按分数排的，
        实测活动用户 2026-08-25：那 15 个一个都不在首屏那 6 行里。

        ⚠️ **不说是哪一档**：落在哪一档随数据变，写死档名就是等它过期。
        """
        bits = []
        if old_n:
            bits.append(f"这里面有 {old_n} 个已经排了两周以上，先发它们——"
                        f"分数没变，是它们还剩的时间少了（实测这一档已经有"
                        f"近四分之一在发出去之前下线）；"
                        f"名单上标着「排了 N 天没发」的就是")
        # **这一句原来住在 `season_note` 的「旺季还有 N 天」那一支里。**
        # 那是把一件材料的事挂在了季节上 —— 而同一个函数自己写着
        # 「手上这批的窗口是各自的职位挂多久，跟旺季没关系」。
        #
        # 代价 2026-09-01 当场兑现：那天进了金九银十，`season_note` 改走
        # 「已经进旺季」那一支 return，这句话**整句消失**，而手上正有 12 个
        # 已经白做了。守卫 `test_on_real_data_it_is_not_zero_by_accident`
        # 逮到的就是这一下（它算得出 12，那句建议里没有它）。
        #
        # 终端那边从来是对的：`doctor.ready_note` 只问「有没有」，不问季节。
        # 两个入口对同一个事实一个说一个不说，判据得是同一条。
        if lost:
            bits.append(f"另有 {lost} 个岗在你发出去之前就下线了，那几份白做了")
        return "；".join(bits)

    def _join(head: str) -> str:
        tail = _tail()
        return f"{head}。{tail}" if tail else head

    if strong is None or strong == left:
        return _join(f"还有 {left} 个岗材料就绪但没投。投完回来记一笔"
                     if not old_n else f"还有 {left} 个岗材料就绪但没投")
    def _fill(maybe: int) -> str:
        """那一档里**没写要问什么**的那几个，以及一次补完的命令。

        「展开看每个岗的疑问」原来一直挂在这句话尾巴上 —— 而实测
        2026-08-31：这一档 56 个里只有 9 个真列了要问什么。对另外 47 个，
        那半句指着一份**不存在的东西**：他去展开，什么也没有，然后连带
        不信这一整句。`doctor` 那一侧早为同一件事分了两枚章，这一侧没跟。

        指地方不算引导（`AGENTS.md`「每一处引导都要写出该敲的命令」）：
        这件事只有一个答案，写出来就是了 —— `/job-apply 可以考虑` 对
        已有材料的岗只补缺的那一节，不重跑深评。

        `asked` 拿不到就不多说这半句（老调用点没传，不猜）。
        """
        if not isinstance(asked, int) or asked >= maybe:
            return ""
        return f"；其中 {maybe - asked} 个没写要问什么，一次补完：/job-apply 可以考虑"

    if strong == 0:
        return _join(f"备好的 {left} 个都是「可以考虑」这一档——这一档的意思是"
                     f"先问清楚关键信息再决定，别当群发名单{_fill(left)}")
    return _join(f"先发这 {strong} 个「值得投」的，材料都备好了；"
                 f"另外 {left - strong} 个是「可以考虑」，投之前先把它们的疑问"
                 f"问清楚{_fill(left - strong)}")


#: 已决出的投递里，走**会话打招呼**的占到这个比例以上时，零回音的第一诊断
#: 就不是简历 —— 简历还没到对方手上。
#:
#: ## 判据不是猜的，是这个仓库自己写过的
#:
#: `job-apply.md` 那条「简历不是第一道门」原话：**「猎聘/BOSS 是先打招呼、
#: 对方有兴趣才要简历」**。也就是说这类投递里对方先读到的是会话列表上
#: **那一行开场白**，简历排在它后面 —— 而零回音的建议一直是「回头审简历」。
#: **同一个仓库两个相反的模型**，一个写在出材料那一侧，一个写在诊断这一侧。
#:
#: 实测活动用户 2026-08-24：76 个已决出的投递里 **71 个（93%）是会话打招呼**
#: 发出去的；而那 71 条开场白按 `_cli.greeting_hits` 扫，**72/80 踩线、
#: 其中 68 条第一行就是「你好，看到 XX 这个岗」** —— 会话列表里对方唯一
#: 看得见的那一行，信息量为零。
#:
#: 一半：这条只在「大多数投递都走聊天框」时改口径。走网申/邮件的那批简历
#: 确实提交了，对它们「审简历」仍然是对的建议。
CHAT_FIRST_SHARE = 0.5


#: 直招那组里标过「对方点开没点开」的岗，未查看占到这个比例以上时，
#: 「审简历」这条建议就是错的 —— 简历根本没被打开。
#:
#: ## 这一步此前是个死胡同
#:
#: `job-outcome.md` Step 2b 那张表早就写着判据：
#:
#:     大多已查看、还是没回  → HR 打开了看完没往下走，这才轮到审简历
#:     大多未查看            → 简历根本没被打开，**改简历没用**
#:
#: 而它**只写在那一个工作流里**：让用户去平台的「投递记录」页看一眼，
#: 然后那个答案无处可落 —— 查一次忘一次，诊断永远停在「先催一遍」。
#: 2026-08-24 给它加了落点（面板上每个投过的岗有两个按钮，
#: 写进 `user_state.json` 的 `hr_viewed`），这一条才判得了。
#:
#: **只看直招那一组**：猎头那组的「已查看」是顾问看了，不是用人方看了。
#: **没标过的不进分母** —— 「没查」和「查过是没打开」是两件事。
VIEWED_BAD_SHARE = 0.5


#: 这里原来还有 `resume_unopened` / `chat_first` / `_why_silent` / `NUDGE`
#: 四件，专为「零回音 → 先催一遍，再回头审简历」那一支服务。那一支
#: 2026-08-29 按用户裁定撤掉（见 `AGENTS.md`「跟进归用户，工具不催」），
#: 它们随之没了调用方，一并删掉。
#:
#: **判据本身是对的、也验证过**（简历没被打开时改简历改不到那一份；
#: 会话渠道里对方只看得到开场白第一行）—— 撤的是「据此推一个动作」，
#: 不是这些事实。真要再用，从 git 历史里取回来比重写省事。


def next_step(counts: dict, profile_ok: bool, top_ranked_url=None,
              n_unranked: int = 0, unmatched_apps=None, n_sellable=None):
    """(说明, 可选命令) —— 据流水线状态给本步最该做的一件事。

    **倒着判断**，从流水线最靠后已经发生的事开始。早先的实现是从前往后（抓→评→材料→
    投→面试，第一个不满足的就是下一步），那假设状态严格线性推进；而真实状态会跳跃，
    靠前的条件先命中就会给出**倒退的建议**。两个实测到的例子：

    - 唯一的职位是硬门 FAIL：`ranked` 计数 > 0（它确实被评过），于是说「排好了，给头部岗
      生成材料」；但 gate_fail 的岗不该投，`top_ranked_url` 是 None，命令退化成
      `/job-apply <职位URL>` 占位符 —— 等于让用户去投一个不存在的岗。
    - 已投但那个岗已过期：`status` 是 `expired` 不是 `ranked`，`ranked` 计数为 0，
      于是说「还没排名：跑 /job-rank」，而用户其实已经投了、在等回复。

    参数里 `top_ranked_url` 为 None 表示**没有可投的已评岗**（全是 gate_fail / 低分），
    这跟「还没评」是两件事，不能共用一条建议。
    """
    # 资料没建是唯一的前置硬条件：没有它，后面每一步的产出都不可信。
    if not profile_ok:
        return ("先建资料：跑 /job-setup 填好你的求职资料", "/job-setup")

    # 以下从后往前。
    # **钱排在面试前面。** 判据和逐岗那条是同一条（见 `_OFFER_STATUSES`）：
    # 拿到 offer 之后该做的是算可守区间、过背调红线、和别的 offer 比，
    # 不是再练一轮面试题。用 `.get`：老调用方传的 counts 里没有这一格。
    if counts.get("offers", 0) > 0:
        return ("拿到 offer 了，先谈钱：可守区间、背调红线、多个 offer 怎么比",
                "/job-offer <公司>")
    if counts["interviewing"] > 0:
        return ("有面试了，去备面", "/job-interview <公司>")

    # ── 零回音**不再给出「下一步」** —— 用户 2026-08-29 裁定 ──
    #
    # 原话：「job-outcome followup 是干嘛的，我之前不是说了没必要 followup 吗，
    # 真有反馈，应该用户自己去跟进，在这里记录意义不大」。
    #
    # 这里原来有一整支：投出去一片、一个回音都没有时，把「先催一遍」
    # （`/job-outcome followup`）印成唯一的下一步，后面还接一段解读
    # （是简历的问题 / 是开场白的问题 / 是时机的问题）。整支撤掉，
    # 状态交给下面的流水线判据（有材料没发 → 先发；没有 → 接着抓）。
    #
    # **注意这条裁定此前说过一次，而谁也没写下来** —— 于是它今天原样冒了
    # 出来，用户第二次说同一句话。规则只活在一次会话里，换一轮就整条丢掉；
    # 正本现在在 `AGENTS.md`「跟进归用户，工具不催」那一节。
    #
    # 撤的是**推动作**，不是数据：`decided` / `replied` 都还在，
    # 投后分析（`/job-html-report`）照常算回复率。
    # （`_why_silent` 跟着推动作一起删了 —— 它只服务于催的那条路。）
    # `/job-outcome followup` 这条命令本身也保留 —— 他想催的时候敲得到，
    # 只是工具不再替他决定该催了。

    # **名单见底优先于「去投递」。** 这一条原来整个不存在：只要投过一次，
    # 下面 `applied > 0` 那支就永远接管，在「还有 N 个材料没投」与
    # 「都投出去了，等回复」之间来回，**没有任何一条路通向补货**。
    # 而同一时刻终端自检说的是「跑 /job-scrape 补充名单 —— 手上在跑的岗越少，
    # 越不该停下找岗」（那是 2026-08-13 之前的话，2026-08-29 改成 `/job-auto`）。
    # 两份实现给出不同的行动建议，用户看哪个算哪个。
    #
    # 放在这里而不是更后面：手上还有 3 个能投的岗时，「去投那 3 个」和
    # 「去补货」都对，但**补货有前置时间**，晚说不如早说；而面试已经在跑
    # 时不抢它的位置（那一条更要紧，所以在它之后）。
    # `ranked > 0` 这道门：一次都没评过的全新状态谈不上「见底」——放它落到
    # 下面 `n_unranked > 0` 那条本来就有的干净分支（「还有 N 个抓到但没评的
    # 职位：跑 /job-rank」），不在这里用「名单快见底」的措辞吓人。
    if (n_sellable is not None and n_sellable < SHORTLIST_FLOOR
            and counts["ranked"] > 0):
        # 有「抓到但没评」的积压时，补货的第一步是把库存评完，不是再去抓。
        # 第一版没有这个分支：刚 /job-scrape 完 543 个、0 个已评的新用户，名单当然
        # 是 0——于是被指回 /job-scrape，/job-scrape → /job-scrape 死循环（新抓的没评分，
        # n_sellable 永远是 0），而 doctor 在同一状态下说的是「跑 /job-rank」。
        # 见底分支插在所有「还没评」分支**之前**，就必须自己把这种状态让出去。
        # `n_unranked` 的缺省值是 `None`，而这里原来直接 `n_unranked > 0` ——
        # **任何省掉它的调用方都会炸 `TypeError`，整个面板出不来**。
        # 现有两个调用方都传了数，所以它一直没露；2026-10-14 把
        # `doctor.count_restock` 接上「读不到就交回 None」的约定之后，
        # `None` 成了一个真实可达的值。
        # 判据用 `isinstance`，与上面 `n_sellable` 那一行同一个写法。
        if isinstance(n_unranked, int) and n_unranked > 0:
            return (f"可以投的名单快见底，而还有 {n_unranked} 个抓到没评的："
                    f"先跑 /job-rank 把库存评完，不够再抓", "/job-rank")
        left_txt = f"只剩 {n_sellable} 个" if n_sellable else "一个都不剩了"
        # 老提示教人抓完手动接打分，已过时：/job-scrape 抓完默认自动评分
        # （job-scrape.md Step 5.5），面板再教人手动接一步，等于把已经焊死的接缝
        # 重新说成断的。
        #
        # **2026-10-14 两处改动，都是这一支自己的问题：**
        #
        # **一、命令从 `/job-scrape` 换成 `/job-auto`。** 它抓完自动评分，但
        # **不出材料** —— 敲完他手上是一排没材料的岗，还得再敲一条才走得到
        # 能发的那一步。`tests/test_the_next_step_is_the_spine.py` 正文原话
        # 就是这个，而终端那一支因此被钉成 `/job-auto`。面板这一支给
        # `/job-scrape`，等于同一个仓库里对同一件事有两种答案。
        # `/job-auto` 把抓、评、出材料一气跑完，**并不丢这一支的理由** ——
        # 上面那句「补货有前置时间，晚说不如早说」照样成立，它先抓的。
        #
        # **二、「手上在跑的岗」这个说法和那个数对不上。** `n_sellable` 走
        # `is_sellable`，含「可以考虑」；而「可以考虑」按 `04` 的定义是
        # **先问清楚再决定，是一个待办不是一个动作**，不是「在跑」。
        # 4 个「可以考虑」+ 0 个强档时，原来那句会说他「手上只剩 4 个在跑的」——
        # 而他实际有 **0 个能直接发**。删掉「在跑」，数与话就对上了。
        # **数本身不动**：那个数与页面行集同源是刻意的（见 `export_web_data`
        # 里 `n_sellable` 上面那段），要改得连页面标签一起改，那是另一件事。
        return (f"可以投的岗位{left_txt}——越少越不该停下找岗。"
                f"跑一轮 /job-auto 补货，抓完会自动评分排序，接着出材料"
                + (f"。{off_supply_note(counts.get('off_supply'))}"
                   if off_supply_note(counts.get("off_supply")) else ""),
                "/job-auto")

    if counts["applied"] > 0:
        # `applied` 是**已记录的投递数**，不是「有一笔没记的投递」。
        # 原来这里直接说「投了，先把这笔记下来 → /job-outcome」，于是只要投过一次，
        # 这条建议就**永远不再变**：刚跑完 /job-outcome 它还让你去跑 /job-outcome，
        # 投了 20 个全记完也一样。判据说的和文案说的不是一件事。
        #
        # 已经有投递记录之后，真正该做的下一件事只有两种：把剩下备好的材料投出去，
        # 或者等回复、该催的时候催。
        # **直接数「有材料且没投」，不要拿 materials − applied 去减。**
        # 那个减法假设「投过的岗一定留了材料目录」，而这不成立：手动投的、
        # 或 /job-outcome 直接记一笔的岗，`applied` 有、`materials` 没有，
        # 减法就会把它多减一次。2026-08-12 实测面板报 104，实际 105——
        # 差的正是这么一个岗（投了但没材料目录）。
        # 计数由调用方按各自的行集算好传进来，口径与页面一致；
        # 没传时退回旧减法，只为兼容老调用点。
        left = counts.get("ready")
        if left is None:
            left = counts["materials"] - counts["applied"]
        if left > 0:
            # 投递在招聘网站上做，这里没有命令可跑；但**投完那一步有**——
            # 引导要一直给到「下一个能敲的命令」，不能停在「去投吧」。
            #
            # 季节那一句原来挂在「零回音」那一支上，那一支 2026-08-29 撤了
            # （见下面那段裁定），它就成了没有调用方的死代码 —— 而它自己有
            # 10 个测试文件的覆盖（春节冻结、国庆、校招/社招两套日历）。
            # 接到这里：它回答的本来就是「现在该不该发、发得及不及时」，
            # 和这一支是同一件事，**不是**对回音的解读。
            _head = _ready_text(left, counts.get("ready_strong"),
                                counts.get("ready_old") or 0,
                                counts.get("ready_asked"),
                                counts.get("expired_unsent") or 0)
            _season = season_note(counts.get("applied_months") or [],
                                  _dt.date.today(), counts.get("stage"),
                                  counts.get("ready") or 0,
                                  counts.get("off_supply"))
            # 两段各自成句，接缝要补标点：`_ready_text` 收在「）」上、
            # 季节那句起手是「另外：」，直接相加会读成「…下线）另外：」。
            if _season and not _head.rstrip().endswith(("。", "；", "，")):
                _head = _head.rstrip() + "。"
            # **备好的一个都不能直接发时，不给 `/job-outcome`。**
            #
            # `_ready_text` 在 `ready_strong == 0` 时说的是「**别当群发名单**」
            # —— 而这里原来无条件交出 `/job-outcome <公司>`，那是「记一笔已投递」。
            # 同一句话前半句叫他别发、后半句叫他记一笔投递，**自相矛盾**，
            # 而且错的那一半踩的是全局安全铁律：记一笔 = 替用户认定「投出去了」，
            # 它写进 `job_search_tracker.csv`，往后回复率、漏斗、面试/offer
            # 三条分支全从这行记录长出来。`workflows/job-auto.md`
            # 「什么归机器，什么永远归人」那张表的判据是
            # 「**后果是不是只有用户承担**」——**记一笔正好是他承担**。
            #
            # 「有材料没发 → 先发」那条裁定（2026-08-29）的前提是备好的那些
            # **发得出去**；一个都发不出去时，那个前提不成立。
            #
            # 该给的是补齐那一档缺的东西：`04` 规定「投前必问」写不出来
            # 就说明它不属于这一档（`job-apply.md` 的补法表原话），所以
            # `/job-apply 可以考虑` 逼着每个岗自己结一次案，而不是替他记一笔假的。
            _rs = counts.get("ready_strong")
            _ra = counts.get("ready_asked")
            _maybe = left if _rs == 0 else None
            if _maybe is not None and isinstance(_ra, int) and _ra >= _maybe:
                # 都列了要问什么 → 没有什么可敲的了，人就在页面上，自己看。
                # 命令留空是诚实的：这一页没有第二条命令可给。
                return (_head + _season, "")
            if _maybe is not None:
                return (_head + _season, "/job-apply 可以考虑")
            return (_head + _season, "/job-outcome <公司>")
        # 手上的都发完了 —— 下一步是补货，不是催。
        #
        # 这里原来是「都投出去了，等回复。超过 N 天没动静的可以催一次」，
        # 命令给的是 `/job-outcome followup`。2026-08-29 按用户裁定改掉
        # （见下面那段，正本在 `AGENTS.md`「跟进归用户，工具不催」）。
        # 顺带解掉的还有一条老毛病：**「等」不是下一步**（`AGENTS.md`
        # 「每一处引导都要写出该敲的命令」里点名的那条）——「等回复」
        # 那半句他动不了手，而现在这一句是他敲得动的。
        return ("可以投的都发出去了，手上没有待处理的。接着抓下一批",
                "/job-auto")
    if counts["materials"] > 0:
        # 曾经写「投出后勾「已发」」——那个勾选框**只存在于单页版**
        # （build_dashboard 自己渲染的 `<input class="sent-toggle">`），网页版没有。
        # 而这句话由两个面板共用，于是网页版用户会去找一个不存在的控件。
        # 共用的文案里不许出现任一边独有的控件名。
        # 说「复制开场白」不说「复制话术」：屏幕上那个按钮就叫「复制开场白」。
        # 一个动作从被指路到被按下，得用同一个名字。
        return ("材料就绪，去投递：复制开场白、开职位链接投出去。投完回来记一笔",
                "/job-outcome <公司>")

    # 有材料却不在 seen_jobs 里（手动找到的岗直接跑了 /job-apply）——这些目录是真实存在的
    # 产出，只是面板匹配不上，不能只说「还没抓职位」把它们晾在一边。
    stray = list(unmatched_apps or [])
    if stray:
        return (f"这些投递目录已有材料，但对应职位不在 seen_jobs 里，未上面板："
                f"{'、'.join(stray)}。投了就跑 /job-outcome 记一笔；想让它们上面板，"
                f"下轮 /job-scrape 收录到即可", "/job-outcome <公司>")

    if top_ranked_url:
        # **给批量入口，不给单岗链接。**
        #
        # 原来这里是 `f"/job-apply {top_ranked_url}"` ——「排好了，给头部岗生成材料」。
        # 那个理由是「排序结果写在机器读的文件里，人能看的只有总览页，所以他得先
        # 去挑一个」（`doctor` 同一支的注释原话）。**它对单岗成立，对这一支不成立**：
        # 这一支的条件是「有可投的已评岗没材料」，而**用户不知道该做什么时问的正是
        # 「我手上还有什么没做完的」**，答案是一批，不是那一个。
        #
        # 后果不是多敲一次：面板叫他一个一个敲，而他之所以在敲第 3 个，
        # 恰恰是因为他不知道有批量那条路。`job-apply.md`「按档批量」那一节
        # （`全部` = 「除了不投的都准备好」）就是为这句话准备的。
        #
        # `top_ranked_url` 现在只当**条件**用（有没有可投的已评岗），不再当答案 ——
        # 它在 `export_web_data` 里算出来时就已经是「可投」那三档里最高分的一个了。
        return ("排好了，把可投的批量出材料", "/job-apply 全部")

    # 到这里：没有可投的已评岗。区分「还没评」与「评完了但没一个能投」。
    if isinstance(n_unranked, int) and n_unranked > 0:
        return (f"还有 {n_unranked} 个抓到但没评的职位：跑 /job-rank 批量打分", "/job-rank")
    if counts["ranked"] > 0:
        return ("已评的职位没有一个通过筛选（硬性条件没过，或者分太低）——先去找更多岗，"
                "或者回头调整 profile 里的硬性条件与期望", "/job-scrape")
    if counts["scraped"] == 0:
        # 脊梁那条，不是它的分解 —— 判据同 `doctor.next_step` 里那一支
        #（`AGENTS.md`「一次跑到头：只有三条命令」，以及紧跟着那句
        # 「别把这条脊梁说成四步」）。
        return ("还没抓职位：跑 /job-auto 抓岗评分出材料，中途不用盯着", "/job-auto")
    return ("抓到了但还没排名：跑 /job-rank 批量打分", "/job-rank")


def load_seen_jobs(path: Path) -> dict:
    """Load the scraper state. Exit with guidance when absent/empty."""
    if not path.is_file():
        raise SystemExit(_cli.no_store(path))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"seen_jobs.json 解析失败（{exc}）—— 文件可能损坏，可重新运行 /job-scrape 重建")
    # **两代格式都要认**：真实结构是 `{"seen": {…}}`，早期库顶层直接就是
    # `{key: {…}}`。正本是 `_cli.seen_of`。写成 `.get("seen") or {}` 的后果是
    # 老库上直接报「里面没有职位」——比静默归零响，但同样是错的
    # （`doctor.py` 那处是静默版，2026-08-21 同日修的）。
    seen = _cli.seen_of(data)
    if not seen:
        raise SystemExit("seen_jobs.json 里没有职位 —— 请先运行 /job-scrape 抓取职位")
    return seen


def _section(text: str, keyword: str) -> str:
    """标题里**含** keyword 的那一节的正文，到下一个 `## ` 为止。

    关键词可以出现在标题的任何位置，不必紧跟 `## `。apply.md 自己就规定了
    「渠道 N：」这种编号前缀（见其「### 渠道 4：求职信」），所以 AI 产出
    `## 渠道 1：打招呼开场白（…）` 和 `## 打招呼开场白（…）` 都合法。
    原来要求关键词紧跟 `## `，于是带编号前缀的那种整篇解析为空 —— 面板上
    「三渠道话术」点开什么都没有。实测 4 个真实投递目录里 1 个中招，
    而它恰好是分最高、材料最全的那个岗。
    """
    # **`##+` 不是 `##`。** 这里原来两处都写死两个井号，于是 `### 结论：…` 这种
    # 三级标题整节读不出来 —— 而 `04-job-evaluation.md` 的输出格式里，结论那一节
    # 用的正是 `### 结论：`。同一个文件里判词那条锚点正则早就写成 `^##+\s*结论`，
    # 只有这里没跟上。
    #
    # 后果不是「读不出」，是**读错**：`parse_evaluation` 的兜底写着
    # `_section(text, "结论") or text` —— 这一节读不出就退回**扫全文**，
    # 而全文里最早出现的那个档位词可能是任何一句解释。
    #
    # 实测（2026-08-26）：一份 80 分、结论写着「值得投」的评估，头部有一行
    # 「`behavioral.md` 未填，本轮**跳过**语气/文化匹配校准」——判词被读成
    # 「跳过」，`writeback` 照着把职位库改成了「跳过」。那个岗当时是分最高的一个，
    # 而「跳过」在面板上会把它扔进「不投的岗位」。**误报向下比向上更难发现**：
    # 向上会被用户投一次戳穿，向下是这个岗从此不再出现在他眼前。
    m = re.search(
        rf"^##+\s+[^\n]*?{re.escape(keyword)}[^\n]*\n(.*?)(?=^##+ |\Z)",
        text,
        re.S | re.M,
    )
    return m.group(1).strip() if m else ""


def _strip_tail_meta(x: str) -> str:
    """反复剥尾部元数据：字数行、操作备注、HTML 注释、分隔线。

    开场白与邮件正文共用这一份——两处各写一遍必然飘，而这两处剥的
    正是同一批尾巴（字数校验、`---`、写给你自己看的附件备注）。
    """
    prev = None
    while prev != x:
        prev = x
        # 「字数」前面可能还带别的字（真实产出里有「（正文字数：397，含署名…）」），
        # 所以不能锚死在括号开头。
        x = re.sub(r"（[^）]*字数[：:][^）]*）\s*$", "", x)      # （字数：199）
        x = re.sub(r"（[^）]*\*\*[^）]*\d+\s*字\*\*[^）]*）\s*$", "", x)  # （正文 **约 390 字**…）
        # 尾部的**操作备注**：写给你看的，不是要发给对方的。真实产出里有
        # 「**附件命名**：某某-某某岗-简历.pdf」「⚠️ **附件改名**：落盘的文件叫 resume.pdf…」
        # 「**收件人留空**：…」——它们跟在署名之后、自成一段，而这段正文是
        # 用户**整段粘进邮件**发给对方的。6 份真实邮件里 3 份带着这种尾巴。
        # 判据要窄：必须是**独立一段**、以可选的警告号开头、随后是一个短加粗
        # 标签加冒号。正文里的加粗（「**租户权限…我没有做过**，」）不在段首，
        # 也不带冒号，碰不到。
        # 警告号要写成 `+`：`⚠️` 是**两个码位**（U+26A0 加变体选择符 U+FE0F），
        # 字符类一次只吃一个，写成 `?` 时它只吃掉前半个，后半个顶在 `**` 前面
        # 匹配就断了——实测那一条备注因此没被剥掉，而它下面那条被剥了。
        x = re.sub(r"(?s)\n\s*\n(?:[⚠️⚠]+\s*)?\*\*[^*\n]{1,14}\*\*[：:].*$", "", x)
        # 尾部那行**引用体的字数自检**（`> 字数校验：约 385 字，≤400 ✓`）。
        # 按它**说了什么**认，不按「是不是引用行」认：后者会把整段引用的
        # 正文一行行吃光（下面 `_strip_wordcount` 那段注释记着这个坑）。
        x = re.sub(r"\n\s*>[^\n]*(?:字数|字符数|校验)[^\n]*$", "", x)
        # 尾部 HTML 注释。**必须挡住跨注释匹配**：`<!--.*?-->` 的非贪婪只是
        # 「找最近的 -->」，配上 `$` 锚点后，匹配从**第一个** `<!--` 一直吞到
        # 结尾——「开头提示注释 + 正文 + 尾部自检注释」这种两头都有注释的
        # 开场白会被整段吃成空串（实测），而空串在面板上表现为「话术是空的」，
        # 比带标记更难发现。tempered dot：中途再遇到 `<!--` 就不许继续。
        x = re.sub(r"(?s)<!--(?:(?!<!--).)*?-->\s*$", "", x)
        x = re.sub(r"\n?\s*(?:---+|\*\*\*+)\s*$", "", x)     # 尾部分隔线
        x = x.strip()
    return x


def _strip_wordcount(s: str) -> str:
    """剥掉话术尾部的**元数据**，只留要发出去的正文。

    开场白是直接粘进聊天框发给 HR 的，混进任何一行说明都会被一起发出去。
    真实产出里出现过这几种尾巴，都必须剥：

      （字数：199）
      （正文字数：397，含署名、不含主题与附件名）
      > 字数校验：**192 字**（去空白字符计），≤200 ✓；第一句即为最硬匹配点 ✓
      **附件命名**：某某-某某岗-简历.pdf        ← 写给你自己看的，不是给对方的
      ---

    剥的动作在模块级的 `_strip_tail_meta` 里，与 `_clean_email_body` 共用一份。

    只从**尾部**反复剥，不动正文中间的内容（万一正文里真有引用行）。
    """
    # 三段，顺序不能换。
    #
    # **① 先剥掉尾部的非引用元数据**（字数行、分隔线、HTML 注释）。
    # **② 再看剩下的是不是整段引用块**，是就把行首 `> ` 剥掉。
    # **③ 最后才剥尾部的引用行**（那是自检备注，形如 `> 字数校验：…`）。
    #
    # ① 必须在 ② 之前：真实文件里引用块后面跟着一行 `（**168 字**…）`，
    # 有它在，「整段都是引用」判不成立，② 就不会触发。
    # ③ 必须在 ② 之后：③ 会**反复**剥尾部引用行，整段都是引用时它会一行一行
    # 把正文全吃光，返回空串——实测就是这样（`test_outreach_parsing` 报
    # 「开场白解析成空」）。而空串在面板上表现为「话术是空的」，比带标记更难发现。
    #
    # 为什么非剥不可：开场白是**直接粘进聊天框**的，`> ` 会原样跟着粘过去，
    # HR 收到一段每行带尖括号的话。面板上的复制按钮取的就是这里的返回值。
    # 实现在模块级的 `_strip_tail_meta`——邮件正文要用同一份。

    s = _strip_tail_meta(s)
    # 开头的 HTML 注释（给写文件的人看的提示）同样不能进正文
    s = re.sub(r"(?s)^\s*<!--.*?-->\s*", "", s).strip()

    # 只在**整段都是引用行**时剥（空行不算），避免动正文中间偶然出现的一行引用
    # ——比如引 JD 原话那种，剥掉会让引用失去边界。
    lines = s.split("\n")
    body = [ln for ln in lines if ln.strip()]
    if body and all(ln.lstrip().startswith(">") for ln in body):
        s = "\n".join(re.sub(r"^\s*>\s?", "", ln) for ln in lines).strip()

    prev = None
    while prev != s:
        prev = s
        s = _strip_tail_meta(s)
        # **换行不是可选的。** 这里要剥的是「最后**一整行**是引用」（自检备注长那样），
        # 而那个 `?` 让它退化成「最后一行里**任意位置**的尖括号到行尾」——于是
        # `转化率 3% > 行业均值 1.8%。` 会被削成 `转化率 3%`，一句话从中间断掉。
        # 而这段字是**直接粘进聊天框发给 HR 的**，断句会原样发出去。
        # 实测活动用户 2026-08-23：245 个要发出去的小节里只有 1 个含尖括号，今天没踩到；
        # 但开场白是大模型现写的自由文本，「A > B」这种比较写法随时会出现。
        # 判据见 `tests/test_a_greater_than_is_not_a_quote_line.py`。
        #
        # 去掉 `?` 不会漏掉「整段都是引用」那种：那一支在上面第 ② 步已经处理过
        # （整段引用先被剥成正文），到这里不可能还剩一个行首引用。
        s = re.sub(r"\n\s*>[^\n]*$", "", s)             # 尾部引用行（自检备注）
        s = s.strip()
    return s


def _strip_body_label(s: str) -> str:
    """剥掉正文开头的「**正文：**」标签行 —— 它是排版标记，不是要发出去的内容。"""
    return re.sub(r"^\*\*正文[：:]?\*\*[：:]?\s*", "", s.strip()).strip()


def _clean_email_body(s: str) -> str:
    """邮件正文：剥到只剩要发出去的字。

    **不能直接套 `_strip_wordcount`。** 那个函数最后一段会**逐行**剥尾部的引用行
    （开场白的自检备注长那样），而邮件正文常常是整段 `> ` 引用块——一旦这一节的
    开头还有「**主题行**」和一段围栏（真实产出里就有），「整段都是引用」判不成立，
    于是那一步从后往前一行一行把正文吃光，只剩标题。实测就是这样。

    所以邮件走自己这一串：剥围栏 → 剥「**正文**」标签 → 剥尾部元数据 →
    整段都是引用就去掉行首前缀。**唯独不做**「逐行剥尾部引用」那一步。
    """
    # **先剥围栏、再剥标签。** 主题那段代码围栏的收尾留在正文开头，
    # 标签「**正文**」排在它后面——反过来剥的话，标签前面顶着三个反引号，
    # 锚在行首的那条规则匹配不上，于是「**正文**」原样进了要发出去的邮件。
    s = re.sub(r"^```[^\n]*\n?", "", s.strip())
    s = re.sub(r"\n```\s*$", "", s).strip()
    s = _strip_body_label(s)
    s = _strip_tail_meta(s)
    lines = s.split("\n")
    body = [ln for ln in lines if ln.strip()]
    if body and all(ln.lstrip().startswith(">") for ln in body):
        s = "\n".join(re.sub(r"^\s*>\s?", "", ln) for ln in lines).strip()
    return s.strip()


def outreach_fields(head: str, portal: str, via_headhunter=None) -> tuple[str, ...]:
    """可用于这次投递的正文类型，优先使用话术抬头记录的路径。"""
    routes = re.findall(r"^[ \t]*-?[ \t]*(?:渠道判定|投递路径)[ \t]*[：:][ \t]*(.*)$",
                        head.replace("**", ""), re.M)
    for route in routes:
        if "无对话方" in route:
            email = "邮箱" in route or "邮件" in route
            form = any(word in route for word in ("网申", "表单", "报名", "校招", "考编"))
            if email != form:
                return ("emailBody",) if email else ("wangshen",)
            return ("emailBody", "wangshen")
        if "有对话方" in route:
            return ("greeting",)
    if _cli.has_chat_box(portal, via_headhunter) is True:
        return ("greeting",)
    # 旧材料没有标投递路径，站内信、邮箱和网申都可能适用。
    return ("greeting", "emailBody", "wangshen")


def parse_outreach(text: str) -> dict:
    # 冒号全角半角都认——标签是 AI 写的，两种都真实出现过。
    url_m = _cli.LINK_LINE.search(text)
    head = _cli.head_of(text)
    generated = re.search(r"(?m)^[ \t>*-]*生成日期[ *]*[：:][ *]*([^\s*（(]+)", head)
    generated_on = parse_date(generated[1].strip()) if generated else None
    email_sec = _section(text, "邮件")
    # 四种写法都要认，真实产出里都出现过：
    #   `**主题**：xxx`、`**主题：** xxx`（冒号在加粗内）、
    #   `**主题行**` 后面另起一行、以及主题被放进一段代码围栏里。
    # 少认一种的代价不是「没主题」而已：认不出来时整段（含「**主题行**」和围栏）
    # 都会当成正文，用户复制走的邮件里带着一行标题和三个反引号。
    subj_m = re.search(
        r"\*\*主题(?:行)?[：:]?\*\*[：:]?[ \t]*(?:\n+```[^\n]*\n)?[ \t]*(.+)",
        email_sec)
    return {
        "url": url_m.group(1) if url_m else "",
        "hasReferral": bool(_section(text, "内推请托").strip()),
        "greeting": _strip_wordcount(_section(text, "打招呼开场白")),
        "email_subject": subj_m.group(1).strip() if subj_m else "",
        # **邮件正文和开场白一样要剥元数据。** 原来只剥了「**正文：**」那个标签，
        # 于是字数校验行、`> ` 引用前缀、尾部的「附件改名 / 收件人留空」备注
        # 全留在正文里——而这段字是用户整段粘进邮件发给用人方的。
        # 开场白那一侧从一开始就走 `_strip_wordcount`，邮件这一侧漏了。
        "email_body": _clean_email_body(
            email_sec[subj_m.end():] if subj_m else email_sec),
        "wangshen": _strip_wordcount(_section(text, "网申自评")),
        # 抬头那一块（第一个 `## ` 之前）。**「在跟谁说话」那半句写在这儿**，
        # 而它决定第二轮怎么说话（猎头问薪资直接答，直招不主动展开）。
        # 判据在 `_cli.addressee_problem`，消费方是导出侧那条 `addresseeWarn`。
        "head": head,
        "generated_on": generated_on.isoformat() if generated_on else None,
        # 「本次使用的公司事实」那一节列了哪几条。**空的不等于漏了**
        # —— 只有开场白真对公司下了断言时才算问题，判据在
        # `_cli.claim_without_source`（与审计同一份）。
        "facts": _cli.fact_items(text),
    }


#: 五个档位。判词只可能是它们之一，所以直接按字面找最稳。
#: 正本在 `_cli.VERDICTS` —— 此前四个文件各写一份，后来收拢到那里。
#: 这里原来叫 `VERDICT_BANDS` —— 和 `scoring.VERDICT_BANDS`（分数档
#: `((75,"强匹配"), …)`）同名不同物，读的人只能靠猜。2026-08-30 改回本名。
VERDICTS = _cli.VERDICTS


#: 把结论写进 `##` 标题的那一种：`## 不满足硬性条件，不打分`。
#:
#: 锚在标题上而不是全文搜「不满足硬性条件」，因为**硬性条件那张表里逐条都有
#: 「不满足」**——全文搜会把一份正常打了分的评估也当成硬门 FAIL。
GATE_FAIL_HEADING = re.compile(r"^#{1,6}\s*\**\s*不满足硬性条件", re.M)


def is_gate_fail(text: str) -> bool:
    """这份评估的结论是「硬性条件没过」——框架规定它**不打分、也没有档位判词**。

    判据放在这里而不是 `writeback.py`，是因为**面板这条路也要用**：
    `export_web_data` 依赖本模块，反向依赖会成环。writeback 引用这一份。

    **第三种写法原来漏在这里。** 认的两种是「不打分（硬性条件过硬）」与
    「结论：不满足硬性条件」，而真实产出的那一批走的是**标题式**
    `## 不满足硬性条件，不打分`（实测活动用户那份 AI 启蒙教育评估就是这么写的）

    —— 于是它落进「读不出综合得分」那一支，被报成**解析失败**。
    守卫 `tests/_live.py` 早就认标题式了（`413a96c` 那次补的），**只有生产侧没跟上**，
    两边对同一份文件给出不同答案。

    标题是「这一份停在这儿了」的结构信号，行内措辞不是——而那张表里恰恰逐条
    写着「不满足」，所以只能锚标题。
    """
    return ("不打分（硬性条件没过）" in text
            or "结论：不满足硬性条件" in text
            or bool(GATE_FAIL_HEADING.search(text)))


def parse_evaluation(text: str) -> dict:
    """从 evaluation.md 里读出综合得分与判词。

    **必须容忍多种写法**。这是同一类 bug 的第三次（前两次：话术标题的「渠道 N：」
    前缀、邮件主题的加粗冒号位置）——AI 按 markdown 习惯写出多种合法变体，
    解析器只认一种，一部分真实数据就静默解析成空。实测 4 份真实产出里 2 份读不出来：

        **综合得分：64/100**                          ← 模板规定的写法，认
        **综合得分：约 62/100 —— 值得投，…**          ← 「约」把正则挡掉了
        **综合 = 55×0.30 + … = 62 → 「值得投」**       ← 写成加权算式，完全不认

    后果不是报错，是**深评分被丢弃、面板继续显示 /job-rank 的粗筛分**。
    所以这里按「宽进」处理：分数找 `<数字>/100` 或算式末尾的 `= <数字>`，
    判词直接在结论段里找五个档位的字面。
    """
    flags = [
        ln.strip()
        for ln in text.splitlines()
        if "|" in ln and ("FAIL" in ln or "假设值" in ln)
    ]
    # **硬性条件没过的评估要先接住，不能落到下面的正文兜底。**
    # 它的结论标题（`### 结论：不满足硬性条件`）不含五个档位词中的任何一个，
    # 于是 `banded` 为空、退回扫「结论」段正文——而翻案类评估的结论段几乎必然
    # 写着「上一轮给了 63「值得投」」这样的解释句，那句就被当成了判词。
    # 实测：某大型游戏公司 AI FDE，存档明写「结论：不满足硬性条件」，
    # 面板显示「值得投」并把它排进「可以投的岗位」。**误报只会向上**——
    # 让用户去投一个硬性条件根本不满足的岗，比不显示危险得多。
    # 门名要 `parse_gates`（在导出器里，反向依赖会成环），所以这里只给到
    # 「硬门 FAIL」四个字；带门名的完整写法由 `resolve_score` 从库里补。
    if is_gate_fail(text):
        return {"score": "", "verdict": "硬门 FAIL", "gate_flags": flags}
    # 分数：先在含「综合」的**行内**找 `NN/100`，取该行**最后一个**；
    # 再退回加权算式末尾的 `= NN`。
    #
    # 原来第一条是 `综合[^\n]{0,12}?(\d{1,3})/100`，用 12 字的邻近预算圈范围。
    # 那个预算挡掉了框架**自己的规则会生成**的写法——`candidate.md` 2026-08-14 定了
    # 专业不在 JD 清单里扣 5 分，写出来就是：
    #
    #     **综合得分：72 − 5（专业减分）= 67/100**     ← 「得分：72 − 5（专业减分）= 」17 字，超预算，读不出来
    #     **综合得分：78 − 5 = 73/100**                 ← 同一条规则、不写标签就只有 6 字，读得出来
    #
    # 一条规则的两种自然写法，一种认一种不认，而且**不认的那种恰恰是把话说清楚的
    # 那种**。后果照旧是这个函数 docstring 开头警告的那件事：不报错，深评分被静默
    # 丢弃，面板继续显示 /job-rank 的粗筛分。实测 2026-08-17 一轮 31 份深评中 3 份中招。
    #
    # 改成按行取最后一个：算式的**最终答案在末尾**，`72 − 5 = 67/100` 要的是 67。
    # `(?<![0-9])` 是必需的——不加的话贪婪回溯会从 `67/100` 里切出 `7/100`，
    # 把 67 分读成 7 分（分数只会**向下**错，比读不出来更隐蔽）。
    score_m = None
    for _ln in text.splitlines():
        if "综合" not in _ln:
            continue
        _hits = list(re.finditer(r"(?<![0-9])([0-9]{1,3})\s*/\s*100", _ln))
        if _hits:
            score_m = _hits[-1]
            break
    if score_m is None:
        score_m = re.search(
            r"^[^\n]*综合[^\n]*=\s*([0-9]{1,3})\s*(?:→|->|\s|$)", text, re.M)
    # 判词：优先锚定的写法（`## 结论：` 标题 / `**结论：**` 加粗行 / `→ **档位**`），
    # 都没有才扫全文——而且按**文中位置**取最早出现的档位，不按档位优先级。
    #
    # 原来兜底是 `next(b for b in VERDICTS if b in tail)`：按档位表顺序找，
    # 强匹配排第一。而评估正文的「判词天花板」核对句里几乎总会出现「强匹配」字样
    # （「技能 93 ≥80 → 天花板强匹配，不压」）——于是一份结论明写「值得投」的评估，
    # 面板显示成「强匹配」。解释文字污染判词，档位只会**向上**误报，比不显示更糟。
    # 锚点可能不止一个：真实评估里硬门小节也有一行「**结论：硬门全部通过，可以进入
    # 打分。**」，它在文中先出现——只取第一个会把这句**中间结论**当成判词端上屏
    # （还带着内部词「硬门」）。所以收集全部锚点，只留**含档位词**的，取**最后一个**
    # ——终局结论总在文末。
    anchored = (re.findall(r"^##+\s*结论[：:]\s*(.+)$", text, re.M)
                + re.findall(r"\*\*结论[：:]\s*([^\n*]{1,30})", text)
                + re.findall(r"→\s*\*\*([^\n*]{1,12})\*\*", text))
    banded = [next(b for b in VERDICTS if b in raw)
              for raw in anchored if any(b in raw for b in VERDICTS)]
    if banded:
        verdict = banded[-1]
    else:
        tail = _section(text, "结论") or text
        hits = [(tail.index(b), b) for b in VERDICTS if b in tail]
        verdict = min(hits)[1] if hits else ""
    return {
        "score": score_m.group(1) if score_m else "",
        "verdict": verdict,
        "gate_flags": flags,
        "advice": _section(text, "建议").strip(),
    }


#: 接回软折行时，那个位置本来该是空格还是什么都没有。
#: 折点落在**本来就允许断开**的地方：中文之间不需要空格；中英、中数之间按中文排版
#: 惯例要一个空格；英文单词之间那个换行原本就是个空格。所以——**至少一边是拉丁
#: 字母或数字**时补空格，两边都是汉字/假名时不补。标点两侧一律不补（标点自带间距，
#: 「。」后面再加空格就是多的）。
_ASCII_WORD = re.compile(r"[0-9A-Za-z]")
_HAN = re.compile(r"[぀-ヿ一-鿿]")     # 假名 + 汉字，**不含**标点


#: 另起一块的行——接回去会把列表压成一行。这不是自造的方言，是 markdown 自己的
#: 块级标记；列表项的续行（不带这些标记的缩进行）按 markdown 的惰性续行照常接回。
_BLOCK_START = re.compile(r"""^[ \t]*(
      [-*+][ \t]                 # 无序列表
    | \d+[.)][ \t]               # 有序列表
    | >                          # 引用
    | \#{1,6}[ \t]               # 标题
    | \|                         # 表格行
    | (-{3,}|\*{3,}|_{3,})[ \t]*$  # 分隔线
)""", re.X)


def unwrap_soft_wraps(text: str) -> str:
    """把 markdown 的**软折行**接回去，只留作者真正想要的分行。

    这里修的是一处**约定不一致**：`outreach.md` 是一段一行写的，`interview_log.md`
    却按 80 列硬折行——同样一个 `\\n`，前者是真断行，后者只是排版。渲染层看到的
    都只是 `\\n`，光靠 CSS 分不出来，所以语义必须在**取数层**定死。

    定的就是 markdown 自己的规矩，不另造一套：

    - 段落内的单个换行是**软折行**，接回去（怎么接见 `_ASCII_WORD` 那段注释）
    - **空行**才是分段，保留
    - `- ` / `1. ` / `> ` / `#` / `|` 开头的行**另起一块**，不接
    - ``` 围栏里的原样不动——代码的换行和缩进都是内容

    > 曾经反过来修过一次：只在 CSS 上加 `white-space: pre-line`，让所有 `\\n`
    > 都变成硬换行。结果 4 个换行里 3 个是 80 列折行，句子被从中间劈开，
    > 「升级成 / 可用产品」还是断的——只是把「中间多个空格」换成了「中间硬换行」。
    > **换行该不该是换行，取数层才知道；CSS 只能一视同仁。**

    ⚠ **不要顺手推广到 `parse_outreach`。** 那个文件是**一段一行**写的，相邻两行
    本身就是结构：网申自评里「1. 对岗位的理解」下面紧跟正文，接回去就成了
    「1. 对岗位的理解这个岗位要解决的是…」，实测 14 行压成 7 行。
    **约定是逐文件的，由那个文件的解析器各自认。**
    `test_interview_log.py` 里有一条钉死这个边界。
    """
    # 围栏按**外层**跟踪，不用奇偶开关：只有裸 ``` 闭合外层，带 info string 的
    # （```json 之类）一律当作嵌套开头。奇偶会被嵌套围栏带偏，翻到最后正好反过来，
    # 于是**围栏外的软折行不再被接回去**——面板上就是句子中间断行，而且一声不吭。
    #
    # 同一个写法 2026-08-20 在 `tests/test_workflow_prose_is_chinese.py` 上真栽过
    # （判据少报了 15 行英文，而少报比没有判据更坏）。这里是预防：拿活动用户的
    # 805 份归档实测，**围栏数为奇数的 0 个、嵌套的 0 个**，改前改后输出逐字节相同。
    #
    # **闭合按反引号个数配对（CommonMark 的规矩），不是「谁先来谁算」。**
    # 上一版把 `depth` 当成 0/1 的开关：外层是 ```` 时，里面那个三反引号
    # 代码块的**闭合**行（裸 ```）会被当成外层的闭合，此后整块正文都被当成
    # 围栏外的散文接了起来。实测：
    #     ````markdown / ```json / {} / ``` / 正文一 / 正文二 / ````
    # 产出 `正文一正文二` —— 粘在代码块里面。`tests/md.fenced_lines` 早就是
    # 按游程长度配的，两边现在是同一套语义。
    out: list[str] = []
    fence = 0                      # 当前外层围栏的反引号个数；0 = 不在围栏里
    for line in text.split("\n"):
        s = line.lstrip()
        if s.startswith("```"):
            run = len(s) - len(s.lstrip("`"))
            info = s.lstrip("`").strip()
            if not fence:
                fence = run
            elif not info and run >= fence:
                fence = 0          # 只有**不带标签、且不比开头短**的那行能闭合
            out.append(line)
            continue
        depth = fence
        # `out[-1]` 是围栏行时也不接 —— **围栏行本身是块边界**。
        # 不挡的话，闭合 ``` 后面紧跟的正文会被粘到那一行上，把围栏整个弄坏：
        #     ```           →   ```这是围栏后的第一句
        #     这是围栏后的第一句
        # **它不是假想的**：2026-08-20 拿活动用户的 805 份归档实测，
        # 围栏行后面紧跟非空行的地方有 181 处，其中**闭合**围栏后紧跟正文的 1 处，
        # 那一份 `posting.md` 改之前产出的正是
        #     ```（第 3 条及以后未在列表页右栏完整渲染，…）
        # ——围栏被那句备注粘住，整个废掉。这条是那 1 处的修复。
        # 是本函数自己的变异用例把它暴露出来的：先修围栏跟踪，再写用例，用例露出这个。
        if (depth or not out or not line.strip() or not out[-1].strip()
                or out[-1].lstrip().startswith("```")
                or _BLOCK_START.match(line)):
            out.append(line)
            continue
        prev, cur = out[-1].rstrip(), line.strip()
        a, b = prev[-1:], cur[:1]
        both_wordish = ((_ASCII_WORD.match(a) or _HAN.match(a))
                        and (_ASCII_WORD.match(b) or _HAN.match(b)))
        one_latin = _ASCII_WORD.match(a) or _ASCII_WORD.match(b)
        out[-1] = prev + (" " if both_wordish and one_latin else "") + cur
    return "\n".join(out)


def parse_interview_log(path: Path) -> list:
    """`interview_log.md` → `[{round, date, stage, scene, qa:[{q,a,feedback}]}]`。

    格式由 `interview.md` 的 Step 4b 规定：`## 第 N 轮 · 日期 · 阶段`，其下
    `### Q1 问题` + `**答**：` + `**反馈**：`。

    **宽进**：轮次/日期/阶段任何一段缺了都照样收，缺的留空——练习记录是手写的，
    为一个格式瑕疵丢掉整轮问答，比少显示一个日期糟得多。但**不猜**：读不出的
    字段留空字符串，不去推断。
    """
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    rounds = []
    # 以 `## ` 切轮次；`### ` 是轮内的题
    for chunk in re.split(r"^##\s+(?!#)", text, flags=re.M)[1:]:
        head, _, body = chunk.partition("\n")
        parts = [p.strip() for p in re.split(r"[·•]", head) if p.strip()]
        rnd = next((m.group(1) for p in parts
                    if (m := re.search(r"第\s*(\d+)\s*轮", p))), "")
        date = next((p for p in parts if re.fullmatch(r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}", p)), "")
        stage = next((p for p in parts
                      if p and not re.search(r"第\s*\d+\s*轮", p) and p != date), "")
        scene = ""
        m = re.search(r"^\s*[-*]\s*场景[：:]\s*(.+)$", body, re.M)
        if m:
            scene = m.group(1).strip()
        qa = []
        for q in re.split(r"^###\s+", body, flags=re.M)[1:]:
            qhead, _, qbody = q.partition("\n")
            ans = re.search(r"\*\*答\*\*[：:]\s*(.*?)(?=\n\s*\*\*反馈\*\*|\Z)",
                            qbody, re.S)
            fb = re.search(r"\*\*反馈\*\*[：:]\s*(.*)", qbody, re.S)
            qa.append({
                # 去掉「Q1 」这类编号前缀，编号由界面自己排
                "q": re.sub(r"^Q?\d+[.、）)\s]*", "", qhead.strip()).strip(),
                # 两个字段都是**多行正文**，都要过 `unwrap_soft_wraps`
                "a": unwrap_soft_wraps(ans.group(1).strip()) if ans else "",
                "feedback": unwrap_soft_wraps(fb.group(1).strip()) if fb else "",
            })
        if qa or scene:
            rounds.append({"round": rnd, "date": date, "stage": stage,
                           "scene": scene, "qa": qa})
    return rounds


#: 逐岗的下一步。**与流水线那条 `next_step` 不是一回事**：那条回答「整体该干什么」，
#: 这条回答「**这个岗**卡在哪」。同一时刻两者可以指向不同的事——整体也许该去投别的岗，
#: 而这个岗正等着记面试结果。
def is_optional(item: dict) -> bool:
    """这个依赖是**可选**的吗（不装也能正常用）。

    可选项不能算进「缺 N 项」：pdftotext / Bun / 浏览器取数不装完全能用，
    把它们算进去会让新用户以为出了大问题，然后去装一堆不需要的东西。

    **导出器也从这里 import 这一个判断。** 原来它是单页版里的一个内嵌函数，而导出给网页版的
    `envItems` 干脆把 `optional` 字段丢了——于是一台没装 Bun 的机器上，网页版会说
    「还差 Bun（可选）」并每次默认展开，催人去装一个他不需要的东西。

    认显式标记；老数据（没这个字段）才退回嗅 label 字面。
    """
    if "optional" in item:
        return bool(item["optional"])
    return "可选" in (item.get("label") or item.get("name") or "")


def is_parked(job: dict) -> bool:
    """这个岗还是不是待办。**「不催它」和「不数它」必须是同一个判断。**

    三类：标了不投（用户的判断）、已下线（外面的事实）、重复挂法（同岗在别处，
    不单独占行）。它们都进搁置区，页面的行集看不到。

    原来只有 `funnels_of` 知道这件事，`job_next_step` 不知道——于是
    2026-08-20 实测 90 个岗一边躺在搁置区、一边在详情里被告知
    「材料就绪，还没投——复制开场白、开职位链接自己投出去」：
    77 个是用户自己标的不投，**12 个的职位已经关了**。
    催一个关掉的岗去投，比不催更糟。
    """
    return bool(job.get("dupOf") or job.get("skipped") or job.get("expired"))


def is_out_verdict(verdict: str) -> bool:
    """判词说这个岗出局了吗（硬门没过 / 已下线 / 跳过 / 不建议）。

    **和 `is_parked` 是同一族的两半**：那半问「状态说它还是不是待办」，
    这半问「判词说它还是不是待办」。`funnels_of` 一直两个都问，
    而 `job_next_step` 只问了前一半 —— 于是 2026-08-26 出现了
    `is_parked` 的说明里记的那个形状的**第二遍**：
    一个岗材料做完之后判词才降到「跳过」（发现同一家的这个岗早就投过），
    页面一边把它算作出局、一边在详情里催「材料就绪，还没投，快去投」。

    这个函数原来住在 `export_web_data`，而催与不催的那处在这个文件里，
    够不着。搬过来放在 `is_parked` 旁边，两半从此在同一屏上。

    ## 与 `is_sellable` 不是同一个问题

    这个函数管的是「哪些岗不进流水线格子」—— 一个硬门没过的岗不该出现在可投
    名单里，但它要是**已经投出去了**，「已投递」那格就必须数它，
    否则格子上的数和点开看到的行数对不上。

    **黑名单，前缀容错。** 判词带门名后缀是常态（`不满足硬性条件 (学历)`），
    所以用 startswith 不用 ==。2026-08-13 就是精确匹配落空，
    让硬门没过的岗混进了可投名单。

    ## **「已下线」也是出局，而且是最确定的那种**

    它原来不在这张表里，靠的是另一条路兜住：`funnels` 前面先跑 `is_parked`、
    `archive.pick` 先看 `status == "expired"`，两处都会把这些岗排掉，
    于是漏了也看不出来。实测活动用户 2026-08-23：4 个判词以「已下线」开头的岗，
    4 个都已被 `is_parked` 排掉 —— **补进来一个结果都不变**。

    那为什么还要补：这个函数管的就是「判词说出局」这一侧。它漏掉最确定的
    一种，等于把正确性押在「状态那一侧一定同时也对」上 —— 而判词是打分器
    写的、状态是下线探测写的，两者本来就可能不同步（真出现时那个岗会永远
    留在热库，而 `archive` 存在的理由正是「热库不涨」）。

    **不能加进 `GATE_FAIL_PREFIXES`**：那张表是给门名解析用的
    （`gate_in_verdict` 要从里面抠出是哪道门），而「已下线」不是一道门。
    """
    v = (verdict or "").strip()
    return (v.startswith(_cli.GATE_FAIL_PREFIXES) or v.startswith("已下线")
            or "跳过" in v or "不建议" in v)


#: 静默多少天算「该催了」。**正本在 `followups.QUIET_DAYS`**，这里只引用。
#:
#: 那个常量的说明里点名了这句话：「面板的『超过十天没动静可以催一次』……
#: 都以它为准」。**而它以前不是** —— 下面那句里写的是中文数字「十天」，
#: 和常量之间没有任何连接：改成 14 天，面板照样说「十天」。
#: （2026-08-21 通读逐岗「下一步」时发现。）
#:
#: **裸 import，不给兜底。** 原来这里是 `try: … except Exception: QUIET_DAYS = 10`
#: ——而兜底值就是那个字面量本身，也就是把刚收拢掉的那份抄件又抄了回来：
#: 哪天正本改成 14，只要 import 因为任何原因失败，面板会安安静静地继续说 10，
#: 而 `/job-outcome followup` 说 14。`except` 还把失败的原因一起吞了。
#: 本文件对 `tracker` 的 import 就写着「没有兜底，它挂了就该炸在 import」，
#: 同一条规矩。`followups` 只依赖标准库 + `_cli` + `tracker`，都在这之上，
#: 不存在循环。
from followups import QUIET_DAYS, parse_date  # noqa: E402


def _days_since(day: str, today: _dt.date | None = None) -> int | None:
    """这个日期到今天几天。读不出来返回 None —— 不猜。

    **日期解析走 `followups.parse_date`。** 台账是**人手填的**，那个函数为此
    认四种写法（`2026-07-15` / `2026/07/12` / `2026.07.12` / `2026年7月12日`），
    而这里原来只认 ISO：同一行 `2026/07/12` 在 `/job-outcome followup` 里
    判「该催了」，在面板同一个岗上却读不出日期、退回那句将来时的
    「超过 10 天没动静可以催一次」。两处说同一件事就该用同一个解析器。

    `(day or "")` 挡不住非字符串（手改过的 CSV/JSON 里的整数、日期对象），
    那会抛 `AttributeError` —— 一行坏数据就能把整份导出掀翻，
    而下面本来就写好了「日期读不出来」那一支。所以三种异常一起接。
    """
    try:
        s = (day or "").strip()
        # 整串先试（`2026年11月12日` 比 10 个字符长），不成再切前 10 个
        # ——那是为 `2026-08-21T10:00` 这种带时间的写法留的。
        d = parse_date(s) or parse_date(s[:10])
    except (TypeError, ValueError, AttributeError):
        return None
    if d is None:
        return None
    return ((today or _dt.date.today()) - d).days


#: 「建议」那一节以什么开头就算「别投」。**只看开头**，见 `job_next_step` 里
#: 那段说明 —— 这一节里顺口提到「不投」的句子太多了。
_AGAINST = ("不投", "别投", "不建议投", "不要投", "暂不推荐")


def _advises_against(job: dict) -> bool:
    """这个岗的评估结论是不是「先别投」。取不到「建议」就当没意见。

    **两种形状都要认。** 这个函数被两条路调用，而它们手上的 job 长得不一样：

        build_dashboard 的投递记录   job["evaluation"]["advice"]   （嵌在里面）
        export_web_data 导出的岗     job["advice"]                 （平铺）

    只认其中一种就是「本机跑得通、面板上没生效」—— 实测 2026-09-02 第一版
    只读嵌套那种，导出之后 13 个岗照旧印着「材料就绪，还没投，快去投」，
    而 `advice` 字段明明已经在 `data.json` 里了。
    """
    adv = (job.get("advice")
           or (job.get("evaluation") or {}).get("advice") or "").strip()
    adv = adv.lstrip("*_ -—·").lstrip()
    return adv.startswith(_AGAINST)


def job_next_step(job: dict, today: _dt.date | None = None) -> dict | None:
    """`{text, command?}`，没有可推进的动作时返回 None。

    倒着判断，与 `next_step` 同一原则：从最靠后已经发生的事开始。正着判会给出
    倒退的建议——比如已经面完的岗，因为「有材料」而被建议「去投递」。

    `today` 只为测试注入，正常调用不传。
    """
    applied = job.get("applied") or {}
    status = (applied.get("status") or "").strip().lower()
    company = job.get("company") or ""
    # 终结态用 tracker 的那份，不另抄——这里原来抄的一份漏了 `no_response`
    # （下划线体），同一条旧记录 followups 说「已终结」、这里却还催。
    if status in tracker.FINAL_STATUSES:
        return None                                   # 已结案，没有下一步
    # offer 要**先于** interview 判。合在一起给 `/job-interview` 是错的：拿到 offer
    # 之后该做的是算可守区间、过背调红线、和别的 offer 比——那是 `/job-offer`，
    # 不是再练一轮面试题。这一步给错，用户就会在最该谈钱的时候去背题。
    if status in _OFFER_STATUSES:
        return {"text": "拿到 offer 了。谈薪区间、背调红线（报的数字要和个税记录对得上）、"
                        "多个 offer 怎么比，都在这一步",
                "command": f"/job-offer {company}"}
    if status == "interview":
        n = len(job.get("interviewLog") or [])
        return {"text": f"进面试了{'，已练 %d 轮' % n if n else '——还没练过'}。"
                        "备面与模拟面在对话里跑",
                "command": f"/job-interview {company}"}
    if applied:
        # 「有消息了回来记一笔」删了：记那一笔的按钮就摆在这句话右边，
        # 一句话又教一遍它旁边那个按钮怎么用，24 行里每行都教一遍。
        #
        # **按已经等了多久说话。** 原来这句是静态的：不论投出去 3 天还是 11 天，
        # 一律写「超过十天没动静可以催一次」—— 一个**将来时的条件句**，
        # 而对已经过线的岗，那件事早就发生了。
        # 实测（2026-08-21）：84 个已投的岗全是这一句，其中 18 个已经过了线；
        # 同一份数据里「投出去的那些怎么样了」把它们归进了「大概率没戏」，
        # **而每个岗自己那一行毫不知情**。
        # 违反的是 AGENTS.md 那条「按**当前状态**给下一步」。
        day = (applied.get("date") or "").strip()
        n = _days_since(day, today)
        if n is not None and n >= QUIET_DAYS:
            head = f"{day} 投的，已经 {n} 天没动静"
            # 这里原来第一句是「可以催一次」。2026-08-29 按用户裁定去掉
            # （`AGENTS.md`「跟进归用户，工具不催」）——催不催归他，
            # 这一行只说事实，加上他在这儿真能点的那个按钮。
            tail = ("——确认没戏了就点右边的「没下文」，"
                    "别让它一直挂在「还在等」里")
        elif n is not None:
            # 「0 天前」不是话。当天投的就说「今天」。
            when = "今天投的" if n <= 0 else f"{day} 投的（{n} 天前）"
            head = f"{when}，等回复"
            tail = ""
        else:                            # 日期读不出来：退回原来那句，不猜
            head, tail = f"{day} 已投，等回复", ""
        return {"text": (head + tail).strip(),
                "command": f"/job-outcome {company}"}
    # 位置在「在飞的」之后、催投递之前：已投/面试/offer 讲的是**已经发生的事**，
    # 那几步照给；从这里往下都是在催他**开始**做点什么，而搁置的岗不该被催。
    if is_parked(job):
        return None
    # **判词出局的岗不催去投，哪怕材料已经做好了。**
    #
    # 这一条原来在下面 —— 在 `if job.get("materials")` **之后**。于是判词
    # 后来降档的岗（材料先做好、之后才发现硬门没过或已经投过同一个岗）
    # 永远走不到那儿，页面一直催「材料就绪，还没投，快去投」。
    # 实测 2026-08-26：一个岗材料出完之后才对上台账里 13 天前的同一次投递，
    # 判词改成「跳过」，而详情里那句催投的话原样还在。
    #
    # 判据与 `funnels_of` 同一个函数（`is_out_verdict`）——
    # 「不催它」和「不数它」得是同一个判断，见 `is_parked` 的说明。
    if is_out_verdict(str(job.get("verdict") or "")):
        return None
    # **评估自己写着「不投」的岗，不催去投。**
    #
    # 这是上面 `is_out_verdict` 那条的同一形状再深一层。判词是打分器给的档，
    # 而「建议」是读完这个岗之后写下的结论 —— 两者可以合法地不一致：
    # 判词「可以考虑」＋建议「不投。同一个岗有薪资更高的挂法，投那一条」。
    #
    # 问题不在它们不一致，在于**「建议」没有任何消费方**：`data.json` 里
    # 从来没有这个字段，于是屏幕上只剩判词那一半。
    # 实测 2026-09-02：50 份深评的「建议」以「不投」开头，其中 13 个的
    # 「下一步」正印着「材料就绪，还没投——复制开场白、开职位链接自己投出去」。
    # `AGENTS.md` 管这个叫「同一份文档一边发出邀请，一边把门关上」。
    #
    # **只认开头**：`建议` 那一节里提到「不投」的句子太多了
    #（「不投这一条，投那一条」「若不投也可以…」），按包含判会把一堆真该投的
    # 也拦下来。开头那一句才是这一节的结论。
    if _advises_against(job):
        # **一条引导只给一个动作**（`AGENTS.md`「每一处引导都要写出该敲的命令」
        # 第 3 条）。这里确实有分支，所以按那一条允许的写法**写清哪种情况做哪件事**：
        # 同意 → 点这一行的按钮（不必敲命令）；不同意 → 重跑一遍那条命令。
        #
        # 理由不必在这儿复述：`advice` 已经渲染在这个岗的详情最上面。
        return {"text": "评估的结论是先别投（理由在上面那行）。"
                        "同意就点这一行的「不投这个岗」；"
                        "觉得这个判断不对，就重跑一遍：",
                "command": f"/job-apply {job.get('url') or '<职位链接>'}"}
    if job.get("materials"):
        # 投递本身只能你自己做（这个仓库不替你提交）。但**投完那一步**有命令，
        # 原来这条却什么都不给——于是「投出去」之后线索就断了，
        # 投递记录一直是空的，后面的催进度、备面、报表全都无从谈起。
        # 「投完回来记一笔」**必须留着**：它交代的是这条命令的先后位置——
        # 投是你自己去投的，`/job-outcome` 是投完之后才敲的。没有这半句，
        # 一条命令紧跟在「去投递」后面，读起来就像这条命令能替你提交
        # （`test_interview_log.PerJobNextStepGoesBackwards` 盯着这件事）。
        # 删掉的是再往后那半句「后面的催进度和备面都靠这条记录」——那是在给
        # 记一笔找理由，而它会出现在每一个备好料的岗上。
        return {"text": "材料就绪，还没投——复制开场白、开职位链接自己投出去，投完回来记一笔",
                "command": f"/job-outcome {company}"}
    if job.get("score") is None:
        return None                                   # 硬性条件没过/已跳过
    # **只有可投的两档才催出材料。** 唯一的守门原来是 `score is None`，
    # 而「不建议」「跳过」是**有分数的**——于是它们照样被催去 `/job-apply`。
    # 实测（2026-08-20）461 个「还没出材料」里：不建议 265、跳过 9，
    # 合计 274 个岗在教用户敲一条会白跑的命令——`job-apply.md` 的批量闸门
    # 明写这几档「停在这里，只落 evaluation.md，不出开场白」。
    #
    # 「可以考虑」那 175 个单独给话：04 的定义是「**先问清楚**关键信息再决定」，
    # 它是一个待办不是一个动作。催他去出材料，等于替他把「要不要投」这个
    # 还没做的决定当成已经做了。
    verdict = _cli.strip_triage(job.get("verdict"))
    if verdict == VERDICTS[2]:                   # 可以考虑
        return {"text": "这一档要先问清楚再决定投不投——想连它一起备料就跑下面这条",
                "command": "/job-apply 可以考虑"}
    if verdict in VERDICTS[3:]:                  # 不建议 / 跳过：不催
        return None
    # 判词缺失或认不出时**照常催**。方向要往「多说一句」偏，不往「静默吞掉」偏：
    # 多催一次的代价是用户跑一条没产出的命令；静默吞掉的代价是一个真能投的岗
    # 从「下一步」里整个消失，而他不会知道少了什么。
    return {"text": "还没出材料", "command": f"/job-apply {job.get('url') or ''}"}


def find_applications(apps_dir: Path) -> list:
    apps = []
    if not apps_dir.is_dir():
        return apps
    for d in sorted(apps_dir.iterdir()):
        if not d.is_dir():
            continue
        try:
            rec = {
                "dir": d.name,
                "url": "",
                "outreach": None,
                "evaluation": None,
                "resume": (d / "resume.pdf").is_file(),
                "interview_preps": sorted(
                    p.name for p in d.glob("interview_prep_*.md")
                ),
                "interview_log": parse_interview_log(d / "interview_log.md"),
            }
            o = d / "outreach.md"
            if o.is_file():
                rec["outreach"] = parse_outreach(o.read_text(encoding="utf-8"))
                rec["url"] = rec["outreach"]["url"]
            if not rec["url"]:
                p = d / "posting.md"
                if p.is_file():
                    # 标签宽进：实测 6 份真实归档里 3 份写的不是「原始链接：」——
                    # 有半角冒号的、有只写「链接：」的，全靠 outreach.md 那行侥幸
                    # 兜底才没丢材料。少写一行，整个投递目录就接不上职位：材料
                    # 消失、硬性条件消失，且无声。标签变体 + 冒号全半角都认；
                    # 都对不上再退到「文件头部第一个链接」——posting.md 开头是
                    # 元信息块，正文里雇主写的链接混不进前几行。
                    pt = p.read_text(encoding="utf-8")
                    m = (re.search(r"(?:原始链接|职位链接|链接|URL)\s*[：:]\s*(https?://\S+)", pt)
                         or re.search(r"(https?://\S+)",
                                      "\n".join(pt.splitlines()[:12])))
                    if m:
                        rec["url"] = m.group(1)
            e = d / "evaluation.md"
            if e.is_file():
                rec["evaluation"] = parse_evaluation(e.read_text(encoding="utf-8"))
            apps.append(rec)
        except (UnicodeDecodeError, OSError) as exc:
            # 静默 continue 会让整个投递目录从面板上消失：三渠道话术与简历链接都不见，
            # counts["materials"] 归零，下一步又变回「给头部岗生成材料」——叫用户对一个
            # 材料已经在磁盘上的岗重跑 /job-apply。至少要说出来。
            print(f"警告: 跳过投递目录 {d.name}（{type(exc).__name__}: {exc}）——"
              f"该岗的材料不会出现在面板上", file=sys.stderr)
            continue
    return apps


def load_tracker(path: Path, *, submitted_only=False) -> list:
    """投递记录 CSV。**读法在 `_cli.read_tracker_rows`，这里只是那个名字。**

    八个调用方引的是这个名字，所以壳留着；BOM 与 GBK 那两条的判据和理由
    都搬去了正本 —— `followups` 反过来被本文件 import（`parse_date`），
    直接引就成环，那也是它当初自己开一份、又漏接 `UnicodeDecodeError` 的原因。
    """
    return _cli.read_tracker_rows(path, submitted_only=submitted_only)


#: 占位符那条正则原来**在这里也编译了一份**（`_PLACEHOLDER_RE`），与
#: `doctor._PLACEHOLDER` 同值而不同名 —— 按名字找副本的守卫看不见它，
#: 按值找副本的那条（`test_one_value_one_home`）当时还不看 `re.compile`。
#: 2026-08-31 归到 `doctor.placeholders`，代价写在那个函数的 docstring 里。


def profile_ready(candidate_path: Path) -> bool:
    """资料填完了没有——判据是**模板里的占位符还剩几个**，不是「有没有 `[YOUR_`」。

    原来写的就是 `"[YOUR_" not in text`。可 `profile.example/candidate.md` 里 74 种
    占位符，这条只看得见 38 种：`[DEGREE]`（学历）、`[COMPANY_TYPE]`、
    `[DISQUALIFYING_KEYWORDS]`（排除关键词）、`[FORBIDDEN_CLAIM_1]`（能力边界禁区）
    这一大类都不以 `YOUR_` 开头。**实测**把模板里 `[YOUR_*]` 那一半填上、其余原样
    留着，这道门判「已就绪」——而那份资料还剩 36 个占位符，学历和能力边界禁区全是
    模板。面板于是接着建议去抓职位、去投递，`/job-apply` 拿这份资料去核对「有没有越过
    能力边界」，对照的是 `[FORBIDDEN_CLAIM_1]`。

    占位符清单**现从模板抽**（`doctor.template_tokens`），不在这里另抄一份——抄一份
    的下场是模板加了新占位符、检查还认着旧的。取交集而不是直接扫 `[A-Z_]+`：用户
    自己写的 `[TODO]`、`[API]` 不该被当成没填完。

    模板取不到时（`profile.example/` 被删、doctor 被改坏）退回原来那条窄判据：
    那时无从判断，既不放宽也不收紧，保持既有行为。
    """
    if not candidate_path.is_file():
        return False
    try:
        text = candidate_path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        print(f"警告: {candidate_path} 不是 UTF-8（{exc.reason}），无法判断资料是否就绪；"
              f"请把它另存为 UTF-8", file=sys.stderr)
        return False
    tokens = _template_tokens("candidate.md") if _template_tokens else set()
    if not tokens:
        return "[YOUR_" not in text
    return not (tokens & _placeholders(text))


# ---------------------------------------------------- matching & stage deriving

_PUNCT_RE = re.compile(r"[\W_]+", re.UNICODE)


def normalize_key(s: str) -> str:
    return _PUNCT_RE.sub("", (s or "").lower())


def _fuzzy(a: str, b: str) -> bool:
    a, b = normalize_key(a), normalize_key(b)
    return bool(a) and bool(b) and (a in b or b in a)


def normalize_role(role: str) -> str:
    return normalize_key(re.sub(r"[（(](?:社招|急招)[）)]$", "", role or ""))


def tracker_index(rows: list) -> dict[str, list]:
    """按归一化链接分组。空链接组保留手工记录的原始顺序。"""
    by_url = {}
    for row in rows:
        by_url.setdefault(_cli.norm_url(row.get("source")), []).append(row)
    return by_url


def match_tracker(job: dict, url: str, tracker: list, *, strict=False, index=None):
    """source URL 精确优先；退化 company+role 模糊（与 /job-html-report 同法）。

    **URL 比对前先剥协议**（`_cli.norm_url`）。同一个岗在台账里存 `https://`、
    在职位库里存 `http://` 是真实会发生的——智联的页面锚点给 `http://`，
    而早前入库的同一批岗是 `https://`。协议不同就认不出的后果是**把已投的岗
    重新摆回可投名单**，而重复投同一家正是求职最容易犯的错。
    这个仓库为「同一个岗有多把钥匙」付过四次学费（裸 URL vs `url#职位名`、
    同名材料目录、`validThrough` vs `deadline`、http vs https），这是第五处。
    """
    key = _cli.norm_url(url)
    if index is None:
        index = tracker_index(tracker)
    same_url = index.get(key, []) if key else []
    title = normalize_role(job.get("title") or "")
    exact = [row for row in same_url if normalize_role(row.get("role") or "") == title]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        if strict:
            raise ValueError("同一岗位有多条投递记录，请先核对投递记录")
        return None
    if len(same_url) > 1:
        if strict:
            raise ValueError("这个链接对应多个岗位，请先核对完整职位名")
        return None
    # 手工记录可能没填职位名，只有链接唯一时才可单凭链接认领。
    if same_url and not (same_url[0].get("role") or "").strip():
        return same_url[0]
    # 有链接的岗只对无链接记录做模糊匹配；两边都有链接时，跨链接就是另一笔投递。
    matches = []
    for row in (index.get("", []) if key else tracker):
        # **脱敏串不构成公司身份。** 猎聘给猎头岗打的「某知名公司」「某上海互联网
        # 公司」是占位符不是名字：全库 2638 个岗里 1355 个脱敏，光「某知名公司」
        # 一个串就出现 158 次 —— 那是 158 家不同的用人方。拿它当键做模糊匹配，
        # 一条手工记的、没有链接的投递记录就能把库里 6 个岗一起标成已投
        # （实测活动用户），它们随即从可投名单里消失。
        # 上面那段说的「同一个岗有多把钥匙」是同一族的反面：这里是**一把钥匙
        # 开了六把锁**。没有链接又是脱敏公司时，宁可漏认，不可错认 ——
        # 漏认只是让他多看见一个已投的岗，错认是让六个没投的岗永远消失。
        if _cli.is_anonymous_employer(row.get("company", "")):
            continue
        if _fuzzy(row.get("company", ""), job.get("company", "")) and _fuzzy(
            row.get("role", ""), job.get("title", "")
        ):
            matches.append(row)
    if len(matches) > 1:
        exact = [row for row in matches if normalize_role(row.get("role") or "") == title]
        matches = exact or matches
    if len(matches) > 1 and strict:
        raise ValueError("有多条手工投递记录可能是这个岗位，请先核对职位名和链接")
    return matches[0] if len(matches) == 1 else None


def matched_tracker_rows(entries: dict, rows: list) -> dict:
    """一行只归一个岗位。精确链接、职位名优先，仍有歧义的手工记录留给用户核对。"""
    if not rows:
        return {}
    index = tracker_index(rows)
    claims = {}
    for key, entry in entries.items():
        if not isinstance(entry, dict):
            continue
        url = entry.get("url") or ""
        row = match_tracker(entry, url, rows, index=index)
        if row is not None:
            claims.setdefault(id(row), []).append(key)

    result = {}
    for row in rows:
        candidates = claims.get(id(row), [])
        if len(candidates) > 1:
            source = _cli.norm_url(row.get("source"))
            linked = [key for key in candidates if source and _cli.norm_url(entries[key].get("url")) == source]
            candidates = linked or candidates
            title = normalize_role(row.get("role") or "")
            named = [key for key in candidates if title and normalize_role(entries[key].get("title") or "") == title]
            candidates = named or candidates
        if len(candidates) == 1:
            result[candidates[0]] = row
    return result


_INTERVIEW_STATUSES = {"interview", "offer", "hired"}

#: 「拿到 offer 了」的状态值。**单独有它是因为 offer 要先于 interview 判**——
#: 这条规则本文件已经写过一次（逐岗那条：「拿到 offer 之后该做的是算可守区间、
#: 过背调红线、和别的 offer 比——那是 `/job-offer`，不是再练一轮面试题」），
#: 而流水线头顶那条从来不认它：`_INTERVIEW_STATUSES` 把 offer 一起收了，
#: 于是拿到 offer 的人在面板最显眼那一格读到的是「有面试了，去备面」。
#: 同一时刻终端说的是「有 1 个 offer 在手，跑 /job-offer」（2026-09-01 实测）。
#: 两个入口给相反的建议，而这一格是全流程最该谈钱的那一步。
_OFFER_STATUSES = {"offer"}


def derive_stage(job: dict, app, trow) -> str:
    """spec「职位 → 阶段派生」的优先级，从高到低。"""
    if trow and (trow.get("status") or "").strip():
        return "applied"
    if job.get("status") == "expired":
        return "expired"
    if str(job.get("rank_verdict") or "").startswith("硬门 FAIL"):
        return "gate_fail"
    if app is not None and app.get("outreach"):
        return "materials"
    if job.get("status") == "ranked" and job.get("rank_score") is not None:
        if job.get("rank_verdict") in ("不建议", "跳过"):
            return "low"
        return "ranked"
    return "unranked"


def build_model(seen: dict, apps: list, tracker: list, profile_ok: bool,
                active_user: str = "", users=None, env_items=None) -> dict:
    """把 seen / 投递目录 / 台账 组装成一份内存模型。

    ⚠️ **这是测试夹具，不是生产路径。** 本文件没有 `main()`，`serve.py` 与
    `export_web_data.py` 都不导入它——面板看到的每一个数都由 `export_web_data`
    自己那条流水线算，`data.json` 也由它写。留着它是因为它是唯一能**在内存里**
    驱动「seen + 投递目录 + 台账 → 模型」的入口：`export_web_data` 只有一个读
    用户目录的 `main()`，8 个测试要为此各造一棵临时目录树才能替代它。

    ⚠️ **代价要说清：这里的计数与 `export_web_data` 各算一份，drift 是静默的。**
    2026-08-18 的审查就是这么发现 `ready_strong` 在这里读错了字段（读
    `rank_verdict`，而本函数造的 dict 里那一格叫 `verdict`）——恒为 0，测试全绿，
    而面板那份一直是对的。**在这里改任何计数，都要回头确认 `export_web_data`
    那份是不是也要改**；判词白名单已由
    `tests/test_ready_strong_counts_the_right_field` 钉住两边相等，其余口径没有。

    要撤掉这份重复，只有两条路，都不是小改动：让 `export_web_data` 暴露一个
    可注入的组装函数并让本函数退成它的薄壳；或者把那 8 处调用改成造临时目录树
    直接跑导出器。别第三种——尤其别「再加一份计数」。
    """
    # env_items 显式传入（默认 None = 不渲染环境面板），这样测试不必真跑 subprocess
    # 探测；main() 负责在真实运行时调用 probe_env() 传进来。
    env_items = env_items or []
    dedup_apps_by_url(apps)
    jobs = []
    for key, entry in seen.items():
        url = entry.get("url") or (key if key.startswith("http") else "")
        app = match_application(dict(entry, url=url), apps, seen.values())
        trow = match_tracker(entry, url, tracker)
        stage = derive_stage(entry, app, trow)
        interviewing = bool(
            (trow and (trow.get("status") or "").strip().lower() in _INTERVIEW_STATUSES)
            or (app and app["interview_preps"])
        )
        _resolved = resolve_score(entry, app)
        jobs.append({
            "url": url,
            # 用户在网页版点「不投」写回的状态。单页版原来完全没读它——
            # 于是同一份数据，网页版把它放进「不投的岗位」、单页版还当它是待办，
            # 「材料就绪」的数也就对不上。`derive_stage` 里没有 skipped 这一档
            # （那套阶段划分只表达流程推进，不表达用户的主动排除），所以单独带上。
            "skipped": entry.get("status") == "skipped",
            # seen_jobs 的键：CDP 渠道（BOSS/智联/前程）的条目**未必**有详情 URL——
            # 三家列表页大多有（BOSS `/job_detail/<id>.html`、智联 `/jobdetail/<id>.htm`、
            # 51job `jobs.51job.com/all/<id>.html`），但 51job 实测约 1/20 的卡片没有，
            # 所以 scrape.md 记的是 `<url_or_company_title_key>` 形式。「已发」勾选状态以
            # data-url 为 localStorage 键，若所有无 URL 的卡都渲染成空串，它们会共用
            # 同一个键——勾一张全部变已投，取消一张全部清空。
            "key": key,
            "title": entry.get("title") or "",
            "company": entry.get("company") or "",
            "portal": entry.get("portal") or "",
            # 深评优先——不能让面板一直显示 /job-rank 的粗筛分
            "score": _resolved[0],
            "verdict": _resolved[1],
            "evaluated": _resolved[2],
            "stage": stage,
            "interviewing": interviewing,
            "offer": bool(trow and (trow.get("status") or "").strip().lower()
                          in _OFFER_STATUSES),
            "app": app,
        })
    counts = {
        "scraped": len(jobs),
        # 导出器**从本文件 import 同一个实现**（单页版已删，现在只有一个消费方）。
        # 曾经两边各写各的：这里数 `status == "ranked"`，那边数「有分数或已结案」，
        # 于是同一份数据两个面板显示 193 和 195。差额正是用户手动标「不投」的那 2 个
        # ——它们当然处理过了。而 `test_pipeline_counts.py` 里那个类叫
        # `CountsAgreeAcrossEntryPoints`，却只比了导出与盘上数据，从没比过这两个入口，
        # 名字承诺的比它做的多。同一个量只留一个实现，才谈得上一致。
        "ranked": n_processed(seen),
        # 与网页版同口径：标了「不投」的岗不算待办。那边的格子可以点开筛选，
        # 数字必须等于点开看到的；导出器与面板同一个格子更不能给出不同的数。
        #
        # 判的是**盘上的 `status`**，不是 `stage`——`derive_stage` 里压根没有
        # `skipped` 这个取值（手动标的不投在那套阶段划分里没被表达），
        # 拿 `stage != "skipped"` 判会永远为真，等于没写。
        "materials": sum(1 for j in jobs
                         if j["app"] and j["app"].get("outreach")
                         and j.get("skipped") is not True),
        "applied": sum(1 for j in jobs if j["stage"] == "applied"),
        "interviewing": sum(1 for j in jobs if j["interviewing"]),
        # 谈钱那一格要单独数，否则它被 `interviewing` 吃掉（`_OFFER_STATUSES`
        # 上面那段记着代价）。**只认投递记录里的状态**——`interview_preps`
        # 是「练过面试题」，练过不等于拿到了 offer。
        "offers": sum(1 for j in jobs if j["offer"]),
    }
    # 「材料备好、还没投」的真实条数。口径照抄上面 `materials` 那格（有 outreach、
    # 没标不投），只多一条「还没投」——用 `stage` 判会错，`derive_stage` 是单值优先级，
    # 投过的岗 stage 就变成 `applied`，材料还在也数不到它。
    counts["ready"] = sum(1 for j in jobs
                          if j["app"] and j["app"].get("outreach")
                          and j.get("skipped") is not True
                          and j["stage"] != "applied")
    # 这批里可以**直接发**的那两档。「可以考虑」按框架是「先问清楚再决定」，
    # 和「值得投」加成一个数去催人发，等于替用户做了他还没做的决定。
    # 判词读 job dict 上的 `verdict`（`resolve_score` 的返回，深评优先）。
    # **不是 `rank_verdict`**——那是 `seen_jobs.json` 里的键名，这里的 dict 上没有，
    # `.get()` 恒为 None，`ready_strong` 就恒为 0：备好的全是「强匹配」也会被
    # 劝一句「都是可以考虑这一档，别当群发名单」。`test_ready_strong_counts_the_right_field`
    # 直接跑 build_model 数这个数，不比常量。
    # 仍要容 `粗筛：` 前缀：resolve_score 只在深评那一支剥它，没深评时原样返回。
    counts["ready_strong"] = sum(
        1 for j in jobs
        if j["app"] and j["app"].get("outreach")
        and j.get("skipped") is not True
        and j["stage"] != "applied"
        and _cli.strip_triage(j.get("verdict")
                              ).startswith(VERDICTS[:2]))  # 「可投」两档=档序前二
    seen_urls = {j["url"] for j in jobs}
    unmatched_apps = [
        a["dir"] for a in apps if a.get("outreach") and a["url"] not in seen_urls
    ]
    ranked_urls = [j["url"] for j in sorted(
        (j for j in jobs if j["stage"] == "ranked" and j["score"] is not None),
        key=lambda j: -float(j["score"])) ] if any(
        j["stage"] == "ranked" for j in jobs) else []
    # 「抓到但还没评」的数量：next_step 要用它区分「还没评」与「评完了但没一个能投」。
    n_unranked = sum(1 for j in jobs if j["stage"] == "unranked")
    ns_text, ns_cmd = next_step(counts, profile_ok,
                                ranked_urls[0] if ranked_urls else None,
                                n_unranked=n_unranked,
                                unmatched_apps=unmatched_apps)
    return {
        "jobs": jobs, "counts": counts, "profile_ok": profile_ok,
        "unmatched_apps": unmatched_apps,
        "active_user": active_user, "users": users or [],
        "next_step": {"text": ns_text, "command": ns_cmd},
        "env": env_items,
    }


# -------------------------------------------------------------------- rendering





def n_parked(seen: dict) -> int:
    """降权泊车的数量：还在待评里，但只有标题这一层依据显示方向不对。

    它们**没有结案**——标题判不了死刑（见 `prescreen.py` 的规则分组说明）。
    但也不该和真正待办的混在一个数里：抓 JD 的额度有限，先花在没被降权的上面。
    分开计数就是当初那个「队列排不空」的记账问题的正解——用记账解决，不用判词。
    """
    return sum(1 for e in seen.values()
               if (e.get("status") or "") == "new" and e.get("deprioritized"))




def resolve_score(entry: dict, app) -> tuple:
    """返回 (分数, 判词, 是否深评过)。**有 evaluation.md 就以它为准。**

    `/job-rank` 的粗筛分只读职位文本，不做公司调研、不做能力边界比对；`/job-apply` 的深评分
    两样都做了。实测同一个岗粗筛 76「强匹配」、深评 62「值得投」——14 分的落差，
    而落差正好来自粗筛没做业务领域匹配。

    `apply.md` 要求把深评分写回 `seen_jobs`，但**光靠流程指令不够**：AI 漏一步，
    用户就又看到虚高的分。所以这里再兜一道——两道保险任一生效都能得到正确结果。
    """
    ev = (app or {}).get("evaluation") or {}
    score, verdict = ev.get("score"), (ev.get("verdict") or "").strip()
    # **判「有没有」，不判「真不真」。** 原来是 `if score or verdict`，
    # 于是深评给 0 分、判词又恰好没解析出来时整个分支被跳过，面板回退去显示
    # 粗筛的高分——正好绕开这个函数存在的理由。
    # 真实数据里暂时没有 0 分深评（2026-08-20 查过 284 个材料目录），
    # 但 0 是合法分数，而这一步的代价是把虚高的分端给用户。
    has_score = score is not None and str(score).strip() != ""
    if has_score or verdict:
        try:
            n = int(str(score).strip()) if str(score).strip() else None
        except ValueError:
            n = None
        # 深评结论不带「粗筛：」前缀
        v = _cli.strip_triage(verdict)
        # `parse_evaluation` 只认得出「硬门 FAIL」四个字（门名要 parse_gates，
        # 在导出器里）。库里存的是带门名的完整写法，两者同为硬门 FAIL 时
        # 取信息更全的那个，免得面板上「不满足硬性条件」后面缺了是哪一条没过。
        #
        # **两种存法都要认。** 库里的硬门写法有两代：老的 `硬门 FAIL (学历院校)`
        # （485 条存量）和新词表 `不满足硬性条件（专业）`（2026-08-13 起）。
        # 这里原来只认老写法——2026-08-14 按裁定翻案 9 个岗（评估、库都写了
        # 带门名的新写法）之后，面板显示的却是光秃秃的「硬门 FAIL」：门名丢了，
        # 还把内部英文码端给了用户。
        stored = entry.get("rank_verdict") or ""
        if v == "硬门 FAIL" and stored.startswith(("硬门 FAIL (", "不满足硬性条件")):
            v = stored
        return n, v, True
    # **库里那个分也要过同一道转换。** 上面深评那一支早就 `try/except` 转成
    # `int` 了（分数是人和 AI 都写的，写成字符串是常事），而这条兜底路径
    # 一直把原值直接递出去 —— 实测 2026-09-01：库里一个 `"七十"`，导出器在
    # `jobs.sort(key=... -(j["score"] or 0))` 上 `TypeError`，**整个面板出不来**。
    #
    # 转不动就当没分（`None`）：面板上它显示成「还没评分」，看得见；
    # 而不是让一个岗把整页数据带走。判据与上面那一支同一条，不另立。
    # ⚠️ **判 `is None`，别用 `or`。** 写成 `str(raw or "")` 的话 `0` 被
    # 当成空 —— 而 0 是合法分数，这个函数上面那一支为同一件事记过一课
    #（「原来是 `if score or verdict`，于是深评给 0 分时整个分支被跳过」）。
    # 我自己第一版就踩回去了，测试当场红。
    raw = entry.get("rank_score")
    txt = "" if raw is None else str(raw).strip()
    try:
        n2 = int(txt) if txt else None
    except ValueError:
        n2 = None
    return n2, (entry.get("rank_verdict") or ""), bool(entry.get("evaluated"))








#: 命令分组：跟着流程走，不按字母序。键是 workflow 名（= 文件名去掉 .md）。
#:
#: 分组本身是**给用户看的编排**，不是数据——所以写在这里而不是塞进 AGENTS.md
#: 那张表（那张表是给 AI 工具用的索引，加一列展示用的分组会污染它）。
#: 但**成员资格必须完整**：漏掉一个，它就掉进「其它」里失去上下文。
#: `tests/test_command_reference.py` 会检查 `workflows/*.md` 全部落在某个组里。
#: 名字取自 `workflows/INDEX.md` 索引里的 `workflows/<名>.md`，所以带 job- 前缀。
#: 漏一个不会报错，只会被归进「其它」——`test_command_reference` 盯着这件事。
COMMAND_GROUPS = [
    ("开始之前", ["job-setup", "job-user"]),
    ("找岗、挑岗", ["job-scrape", "job-rank", "job-auto", "job-expand",
                "job-add-portal"]),
    ("投一个岗", ["job-resume", "job-refresh", "job-apply", "job-cv",
              "job-add-template"]),
    ("投出去之后", ["job-outcome", "job-interview", "job-offer", "job-upskill"]),
    ("看数据、同步", ["job-dashboard", "job-html-report", "job-gmail-sync",
                 "job-notion-sync"]),
    ("其它", ["job-reset"]),
]


def _md_plain(x: str) -> str:
    """索引表里的 markdown 记号 → 纯文本。面板那几格不是 markdown。

    `workflows/INDEX.md` 的索引表本身是 markdown，`**所有**` 在那里是对的；而面板把这几格
    当纯文本节点渲染，星号会原样上屏。同一份内容两种载体，转换点就在读进来这一下。
    """
    return re.sub(r"\*\*([^*\n]+)\*\*", r"\1", x).replace("`", "").strip()


def parse_commands() -> list[dict]:
    """从 `workflows/INDEX.md` 的「工作流索引」表里读出全部命令。

    **不在前端写死这张表。** 写死必然跟索引飘：加一个工作流、改一句说明，
    面板还停在上一版，而用户没有任何理由怀疑面板漏了东西。索引是权威来源
    （正本就在 `workflows/INDEX.md`，`AGENTS.md` 那一节只剩指向这里的指针），
    这里只做展示层的分组。

    表长这样：

        | 任务 | 正文 | 怎么敲（举例） | 不给参数时 |
        | 深评一个岗：… | `workflows/job-apply.md` | `/job-apply <职位链接…>` · … | 可以投的全部备料，不限量 |

    第三列按 ` · ` 分成多条举例，**每条都留着**（原来只取第一个斜杠命令，其余
    直接丢掉——而那一列本来就叫「示例」，丢掉的正是用户最需要的东西：这个命令
    还能怎么敲）。第一条是标准形式，`cmd` 从它取（连同 `<参数>` 提示）；
    括号里的补充说明跟着各自那条走，不拆开。

    **第四列「不给参数时」是可选的**，缺了就是空串。它回答的是用户敲下裸命令
    之前最想知道的那件事——「我什么都不填，它会干什么」。这问题原来只有读
    `workflows/<名>.md` 才有答案，而那正是面板存在的意义要消灭的动作。
    （2026-08-13 用户要求：「命令说明里提供供新手简单使用的命令和具体的
    每个命令的说明，适合后期进阶」——脊梁那几条给新手，这一列给进阶。）
    （脊梁是几条以 `AGENTS.md`「一次跑到头」为准，此刻三条：setup / auto / outcome。）
    """
    src = REPO_ROOT / "workflows" / "INDEX.md"
    if not src.is_file():
        return []
    text = src.read_text(encoding="utf-8", errors="replace")
    # 锚到「工作流索引」这一节，别把文件开头那段「谁是正本」的引言也吃进来
    m = re.search(r"^##\s*工作流索引\s*$(.*?)(?=^##\s|\Z)", text, re.S | re.M)
    if not m:
        return []

    by_name: dict[str, dict] = {}
    for ln in m.group(1).splitlines():
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) < 3 or cells[1].startswith("---"):
            continue
        wf = re.search(r"workflows/([\w-]+)\.md", cells[1])
        cmd = re.search(r"(/[a-z-]+)((?:\s*<[^>]+>)?)", cells[2])
        if not wf or not cmd:
            continue
        # 反引号和星号都是 markdown 的记号，不是要显示的内容。反引号早就剥了
        # （留着用户照抄命令会多敲两个字符）；**星号一直没剥**——面板上因此印着
        # 「拿你投过的**所有**岗一起算」，四个星号原样上屏。索引表是 markdown，
        # 而面板这一格是纯文本节点，两边的规矩不一样，进来时就得换掉。
        examples = [_md_plain(e) for e in cells[2].split("·") if e.strip()]
        by_name[wf.group(1)] = {
            "name": wf.group(1),
            "cmd": (cmd.group(1) + cmd.group(2)).strip(),
            "does": _md_plain(cells[0]),
            "examples": examples,
            # 第四列可选：老表只有三列时不该炸，也不该凭空编一个默认行为出来
            "bare": (_md_plain(cells[3]) if len(cells) > 3 else ""),
        }

    out, placed = [], set()
    for title, names in COMMAND_GROUPS:
        items = [by_name[n] for n in names if n in by_name]
        placed.update(i["name"] for i in items)
        if items:
            out.append({"group": title, "items": items})
    # 没归组的**不能丢**——丢了用户就永远看不到它。放进「其它」，
    # 测试会因为它出现在那里而变红，逼人回来给它一个位置。
    rest = [v for k, v in by_name.items() if k not in placed]
    if rest:
        other = next((g for g in out if g["group"] == "其它"), None)
        if other:
            other["items"] += rest
        else:
            out.append({"group": "其它", "items": rest})
    return out


























# -------------------------------------------------------------------------- cli






