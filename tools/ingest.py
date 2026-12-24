#!/usr/bin/env python3
"""把这一轮抓到的候选写进职位库 —— **入库的唯一出口**。

## 为什么要有这个工具

整条流水线上每一步都有工具：额度 `portal_budget.py`、预筛 `prescreen.py`、
正文 `jd_store.py`、补抓 `fetch_details.py`、词表 `query_yield.py`、归档
`archive.py`、写回 `writeback.py`、现算 `score.py`、导出 `export_web_data.py`。

**唯独「把抓到的候选写进职位库」没有**——它是一段流程文档里的散文，
执行者读完自己往 `seen_jobs.json` 里塞。于是判重这一步是**手工**的。

实测代价（2026-10-12，活动用户）：一轮补货入库 362 个新岗，**58 个是热库与存档
同时已有的**，被当新岗插了回去。两份随后各自演化——同一份 JD，一份记
「硬门 FAIL」、一份记「55 可以考虑」，面板上哪个是真的看不出来。

而这**不是第一次**。`workflows/job-scrape.md` Step 4 记着同一形状的前五次：

    裸 URL vs `url#职位名`            30 条重复
    同公司同职位名撞进一个材料目录      催办清不掉
    协议不一致（http vs https）       20 个新岗里 4 个重复
    51job 同一职位号两种路径          9 组
    查重没连存档一起查                28 个已归档的岗被当新岗插回
    连存档一起查了，但比的是键          3.7%（键换过三代没迁过）

规则写得对，守卫也有，**但没有机制**——这正是本仓库反复记的那两课：
「注释不是机制」「规则在，没人验」。本工具把那句散文变成一个入口：
**要入库就走这里**，判重由 `_cli.seen_index` 做，不由执行者做。

## 三道去重，一道比一道宽

按 `job-scrape.md` Step 2 那三道，顺序不能换（宽的放前面会把窄的挡掉）：

1. **「链接 + 职位名」见过**（热库 ∪ 存档，判据是 `_cli.job_token`）
   → 已见过。**只更新 `date`**，别的字段一个字不动（Step 4 那条）。
2. **「公司 + 岗位名」见过**（换了链接的兜底）→ 跳过。
3. **「公司 + 岗位」投过了**（`job_search_tracker.csv`）→ 跳过。

### 第 2 道为什么是「跳过」而不是「当新岗」

**这是用户 2026-10-12 裁的**：同一家公司、同一个岗位名，**换了链接也跳过**。

它原来不是这样。Step 4 写着「同一个岗换了 URL 重新挂出的照旧当新岗处理」，
而 Step 2 写着「公司 + 岗位名已经在库里就跳过」——**同一份文档对同一个输入
给了两条相反的指令**，执行者只能猜。裁的是「宁可漏过一个重挂的岗，
也不要库里多一份说法不一的同一个岗」，与 `prescreen.py` 的「宁可放过不可误杀」
同一个取向。

### 第 3 道眼下从不单独触发，但它不能删

实测 2026-10-12：投递台账里 115 对「公司 + 岗位」，**115 对全都在热库**。
所以第 2 道永远先拦下，第 3 道一道也没独立命中过。

**它仍然要留着**，因为那个「全在」是**当前的巧合**，不是不变量：台账里的岗
一旦被 `archive.py` 收进存档，它就不在热库的 `公司+岗位` 集合里了 ——
而存档只读，第 2 道也就看不见它。届时的唯一拦它的地方就是这一道。
删掉它换来的只是一次「现在没有后果」的干净，赔上的是以后一次静默的重复。

判重时**比链接不比键**：键只是给机器记路的，身份在条目的 `url` + `title` 里。
按键比过一次，实测 2026-10-12（活动用户）：对存档 3156 条只认出 116 条
（`rekey.py` 之前）、**0 条**（换键之后）——那是 `job-scrape.md` Step 4
自己记的第六次事故。

## 新岗写什么

平台字段见 CARRY。日期单独归一化，来源和轮次由查询参数或结果元数据提供。

`status` 一律 `new`：入库不做判断，判断是 `prescreen.py`（预筛）和
`/job-rank`（打分）的活。**这里下判断就是第二个真相。**

键是 `_cli.job_key(entry)`（= `stable_id(url, title)`），没有链接的走
`<渠道>_<公司>_<职位名>` 兜底。**两条岗算出同一个键时拒绝写盘**——
那条比任何一条规则都重要：写下去就是静默覆盖掉另一个岗。

## 用法

    python tools/ingest.py --input 本轮.json --query "Agent产品经理" --portal liepin-search
    python tools/ingest.py --input -            # 从标准输入读
    python tools/ingest.py --input 本轮.json ... # 试运行，不写盘

输入是一个 JSON 数组，每项至少要有 `url`、`title`、`company`。
缺 `url` 的走兜底键，但**第 1 道判重对它无效**（没有链接就没有身份）——
那种岗宁可多收一次，`seen_index` 的 docstring 写着同一条取舍。

零第三方依赖。
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
import uuid
from collections.abc import Collection
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import _cli  # noqa: E402
import browser_results  # noqa: E402
import recommendations  # noqa: E402
import review_links  # noqa: E402
import jd_store  # noqa: E402
from query_yield import PORTAL_ALIAS, PORTALS  # noqa: E402

ATTEMPT_OUTCOMES = ("login_required", "captcha", "load_failed", "rate_limited")

#: 原样搬进新条目的字段。**只搬这几个** —— 其余的一律不猜。
#:
#: 为什么列出来：写进去的东西日后会被 `prescreen.py` 当判据用
#: （`eduLevel` 比学历下限、`salary`/`salaryMonths` 算年包），
#: 漏一个字段的后果是**预筛判据整个失效**，而那不会报错。
#: 不在这张表里的字段要么是抓取当次没有，要么是不该由本工具编。
CARRY = ("url", "title", "company", "location", "salary", "salaryMonths",
         "eduLevel", "workYears", "compIndustry", "compScale", "compStage",
         "isHeadhunter", "recruiterTitle", "recruiter", "recruiterSurname",
         "employmentType", "addressDetail", "benefits", "clientCompany", "recruiterCompany", "languageRequirement")


def listing_date(value):
    """平台可能返回 ISO 时间戳，缺失或无效时不上报日期。"""
    if not isinstance(value, str):
        return ""
    try:
        return _dt.date.fromisoformat(value.strip()[:10]).isoformat()
    except ValueError:
        return ""

#: 「公司 + 岗位名」这一对怎么归一。两边都去空白、脱敏名照原样留着
#: ——`is_anonymous_employer` 的 docstring 记着拿脱敏串当键的后果。
def pair_key(company: str, title: str) -> str:
    return f"{(company or '').strip()}|{(title or '').strip()}"


def load_batch(src: str) -> tuple[list, dict]:
    """读这一轮的候选。`--input -` 从标准输入。

    **BOM 要剥，而且可能不止一个。** Windows 上 `... | python ingest.py --input -`
    喂进来的是带 BOM 的 UTF-8，实测（PowerShell 5.1 + `python -X utf8`）
    **开头是两个 `﻿`** —— 写一份的编码给一份的解码各加一次。
    JSON 解析器不认它，报出来的是
    `Unexpected UTF-8 BOM (decode using utf-8-sig)` —— 一句与「你喂的到底
    是什么形状的 JSON」毫无关系的话。文件那条用 `utf-8-sig` 读，
    标准输入这条原来只判了一个字符，于是同一个坑只在管道这一种用法上现形。
    `_cli.read_tracker_rows` 的 docstring 记着同一课（台账存成 Excel 导出的
    CSV 时带 BOM，`row.get("date")` 从此返回 `None`，**静默**）。
    """
    if src == "-":
        raw = sys.stdin.read().lstrip("﻿")
    else:
        p = Path(src)
        if not p.is_file():
            raise SystemExit(f"读不到输入文件：{src}")
        raw = p.read_text(encoding="utf-8-sig")
    try:
        rows = json.loads(raw)
    except ValueError as e:
        raise SystemExit(f"输入不是合法 JSON：{e}")
    meta = {}
    if isinstance(rows, dict):
        meta = rows.get("meta", {})
        if not isinstance(meta, dict):
            raise SystemExit("搜索结果的 meta 须为 JSON 对象")
        for name in ("droppedNoDate", "droppedTooOld", "recoveredNoDate"):
            if name in meta and (type(meta[name]) is not int or meta[name] < 0):
                raise SystemExit(f"搜索结果中的 {name} 须为非负整数")
        if "results" in rows:
            rows = rows["results"]
        elif "jobs" in rows or "rows" in rows:
            rows = rows.get("jobs", rows.get("rows"))
        else:
            raise SystemExit("输入对象需要 jobs 或 rows 数组，也可直接传猎聘的 results 与 meta")
    if not isinstance(rows, list):
        raise SystemExit("输入应该是一个数组，或 {\"jobs\": [...]} 这样的外壳")
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise SystemExit(f"输入的第 {number} 条候选记录须为 JSON 对象")
    return rows, meta


def store_path(user: str) -> Path:
    return _cli.store_dir(user, ROOT) / "seen_jobs.json"


def tracker_pairs(user: str) -> set:
    """投递台账里的「公司 + 岗位」对。读不到就当没投过（少跳过一个，
    多一个重复由 `audit_pipeline` 事后报出来 —— 比整轮抓取挂掉好）。

    列名是 `company` / `role`（`job_search_tracker.csv` 的实际表头，
    2026-10-12 实读确认；不是「公司」「岗位」—— 猜错的后果是**键全成
    `公司名|`**：岗位名那一截空着，于是这道门只对「连岗位名都没填」的
    候选生效，看起来在跑、实际几乎不拦）。
    """
    p = ROOT / "users" / user / "job_search_tracker.csv"
    if not p.is_file():
        return set()
    out = set()
    for r in _cli.read_tracker_rows(p, submitted_only=True):
        c = str(r.get("company") or "").strip()
        t = str(r.get("role") or "").strip()
        if c or t:
            out.add(pair_key(c, t))
    return out


def classify(row: dict, idx: dict, pairs: set, seen_pairs: Collection[str],
             batch_tokens: Collection[str]) -> tuple:
    """这一条属于哪一类。返回 `(类别, 命中的键或 None)`。

    `idx` 是 `_cli.seen_index`：令牌 → **库键**（热库优先，冷库其次）。
    命中「见过」时返回的那个键可以直接拿去改条目。

    类别：`new` / `seen`（见过的，只刷 date）/ `same_pair`（换了链接的同岗）
    / `applied`（投过了）/ `dup_in_batch`（这一批自己里重复）
    """
    url = str(row.get("url") or "")
    title = str(row.get("title") or "")
    company = str(row.get("company") or "")
    if not title:
        return "no_title", None
    tok = _cli.job_token(url, title) if url else None
    if tok and tok in idx:
        return "seen", idx[tok]
    if tok and tok in batch_tokens:
        return "dup_in_batch", None
    pk = pair_key(company, title)
    if not _cli.is_anonymous_employer(company) and pk in seen_pairs:
        return "same_pair", pk
    if not _cli.is_anonymous_employer(company) and pk in pairs:
        return "applied", pk
    return "new", None


def refresh_recommendation(entry, key, row, detail, decisions, submitted_urls):
    """Enrich one exact, unsubmitted record, without changing rank or original identity."""
    same_company = (not entry.get("company") or not row.get("company")
                    or recommendations.same_title(entry.get("company"), row.get("company")))
    effective = _cli.decided_status(entry, decisions.get(key))
    if (not same_company or effective not in {"new", "pending", "ranked"}
            or _cli.norm_url(entry["url"]) in {_cli.norm_url(u) for u in submitted_urls}):
        return False, 0
    if effective in {"new", "pending"}:
        for field in CARRY:
            if field not in {"url", "title", "company"} and not entry.get(field) and row.get(field):
                entry[field] = row[field]
    if not row.get("_verifiedActive"):
        return True, 0
    observation = {**row["_verifiedActive"], "url": entry["url"], "status": "active", "kind": "active_control",
                   "checked_at": _dt.datetime.now().astimezone().isoformat(), "observed_title": row["title"],
                   "page_observed": True, "jd_status": "partial" if detail and detail.get("partial") else "full" if detail else "unavailable"}
    return True, len(review_links.apply_observations({key: entry}, decisions, submitted_urls, [observation]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="把这一轮抓到的候选写进职位库。不加 --apply 就是试运行。")
    ap.add_argument("--input", metavar="文件",
                    help="岗位数组、带 jobs 或 rows 的对象，或猎聘原始搜索 JSON；填 - 从标准输入读")
    ap.add_argument("--recommendation", action="store_true", help="独立推荐页证据导入，不计作关键词查询")
    ap.add_argument("--query", metavar="词", help="这批是哪个词搜到的，写进 found_by")
    ap.add_argument("--city", metavar="城市", help="实际搜索的城市；猎聘原始结果会自动带出")
    ap.add_argument("--portal", metavar="渠道", help="内部渠道键（如 liepin-search）")
    ap.add_argument("--start-round", action="store_true", help="登记一轮抓取并打印轮次 ID")
    ap.add_argument("--round-id", metavar="轮次ID", help="把本次查询关联到已登记的一轮")
    ap.add_argument("--page", type=int, help="本次查询的页码，翻页时填写")
    ap.add_argument("--stage", choices=("list", "detail", "salary"), default="list",
                    help="记录列表、职位正文或薪资的读取结果")
    ap.add_argument("--job-url", help="所查岗位的详情链接，详情与薪资结果必填")
    ap.add_argument("--confirmed-empty", action="store_true", help="浏览器页面已明确提示没有职位")
    ap.add_argument("--outcome", choices=(*ATTEMPT_OUTCOMES, "ok", "unavailable", "partial"),
                    help="记录未取得结果的原因，不读候选文件")
    ap.add_argument("--expected", nargs="*", choices=PORTALS,
                    help="本轮实际安排的平台，仅与 --start-round 同用；默认按总览开关")
    ap.add_argument("--today", metavar="YYYY-MM-DD", help="今天（测试用），默认今天")
    ap.add_argument("--apply", action="store_true", help="真的写进 seen_jobs.json")
    ap.add_argument("--user", help=_cli.HELP_USER)
    args = ap.parse_args(argv)
    if args.stage != "list" and not (args.outcome and args.job_url):
        ap.error("记录详情或薪资需要 --outcome 和 --job-url")
    if args.outcome == "partial" and args.stage != "detail":
        ap.error("partial 只用于职位详情")
    if args.stage == "list" and (args.job_url or args.outcome in ("ok", "unavailable")):
        ap.error("列表成功时用 --input 记录岗位")
    if args.confirmed_empty and not args.input:
        ap.error("--confirmed-empty 需要 --input")

    if args.recommendation and (not args.input or args.query or args.city or args.round_id or args.outcome or args.start_round or args.page is not None):
        ap.error("推荐页导入需要 --input，不能与关键词、城市、关键词轮次或查询结果混用")
    user = _cli.pick_user(args.user or "", root=ROOT)
    # `--input` **不设 required**：设了的话 `ingest.py --user 查无此人` 会先被
    # argparse 拦下（报「缺 --input」），那个不存在的用户**根本没被校验**——
    # 而「读不到数据 → 当成还没开始 → 导出一份空面板」正是
    # `test_cli_contract` 钉的那件事。先认用户，再问输入。
    if args.start_round and any((args.input, args.portal, args.query, args.city, args.round_id, args.outcome,
                                 args.page is not None)):
        ap.error("--start-round 不接受查询结果或渠道参数")
    if args.page is not None and (args.page <= 0 or not args.round_id):
        ap.error("--page 需要正整数页码和 --round-id")
    if args.expected is not None and not args.start_round:
        ap.error("--expected 需要 --start-round")
    if args.outcome and args.portal not in PORTAL_ALIAS:
        ap.error("--round-id 需要有效的 --portal")
    if args.outcome and (not args.round_id or args.input):
        ap.error("--outcome 需要 --round-id 和 --portal，不能同时传 --input")
    if not (args.input or args.start_round or args.outcome):
        ap.error("要入库得给 --input（候选文件，或 - 表示从标准输入读）")
    today = args.today or _dt.date.today().isoformat()
    path = store_path(user)
    if (args.start_round or args.recommendation) and not path.exists():
        # atomic_write 再核对缺失戳，并发建轮不能覆盖先写入的轮次。
        data, stamp = {"seen": {}}, (0, 0)
    else:
        if not path.is_file():
            raise SystemExit(_cli.no_store(path))
        try:
            data, stamp = _cli.load_json_stamped(path)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"职位库 JSON 有误：{path}（第 {exc.lineno} 行）") from None
        if (not isinstance(data, dict)
                or not isinstance(data.get("seen", data), dict)
                or ("query_log" in data and not isinstance(data["query_log"], list))
                or ("recommendation_log" in data and not isinstance(data["recommendation_log"], list))):
            raise SystemExit(f"职位库格式有误，请检查 {path}")
    seen = _cli.seen_of(data)
    _cli.stop_on_unreadable_rows(seen, path)

    if args.start_round:
        if not args.apply:
            print(_cli.DRY_RUN_NOTE)
            return 0
        expected = args.expected
        if expected is None:
            from portal_budget import switched_off
            off = switched_off(user, root=ROOT)
            expected = [site for site in PORTALS if site not in off]
        round_id = uuid.uuid4().hex
        data.setdefault("query_log", []).append(
            {"round_id": round_id, "date": today, "expected": list(dict.fromkeys(expected))})
        _cli.atomic_write(path, json.dumps(data, ensure_ascii=False, indent=1), expect=stamp)
        print(round_id)
        return 0
    header = next((item for item in data.get("query_log", []) if
        isinstance(item, dict) and item.get("round_id") == args.round_id and "expected" in item
    ), None)
    if args.round_id and header is None:
        ap.error("找不到这个轮次 ID，请使用 --start-round 返回的 ID")
    if args.outcome:
        if PORTAL_ALIAS[args.portal] not in header["expected"]:
            ap.error("该渠道不属于本轮登记的平台，请核对 --round-id 和 --portal")
        if not args.apply:
            print(_cli.DRY_RUN_NOTE)
            return 0
        record = {
            "round_id": args.round_id, "date": today, "portal": args.portal,
            "query": args.query or "", "city": args.city or "", "outcome": args.outcome,
        }
        if args.page is not None:
            record["page"] = args.page
        if args.stage == "list":
            data.setdefault("query_log", []).append(record)
        else:
            header.setdefault("page_checks", []).append(dict(record, stage=args.stage, url=args.job_url))
        _cli.atomic_write(path, json.dumps(data, ensure_ascii=False, indent=1), expect=stamp)
        if args.outcome == "captcha":
            step = {"list": "职位列表", "detail": "职位详情", "salary": "薪资"}[args.stage]
            print(f"{PORTAL_ALIAS[args.portal]}的{step}需要本人验证。请在原浏览器标签页完成验证，"
                  "然后回复「已处理」，我会从这里接着查。")
        else:
            print("已记录渠道结果")
        return 0
    rows, meta = load_batch(args.input)
    portal = args.portal or meta.get("portal") or ""
    query = args.query or meta.get("query") or ""
    city = args.city or meta.get("city") or ""
    page = args.page if args.page is not None else meta.get("page")
    for name, value in (("portal", portal), ("query", query), ("city", city)):
        if not isinstance(value, str) or (meta.get(name) and meta[name] != value):
            ap.error(f"请核对搜索结果与命令参数中的 {name}")
    if args.round_id and portal not in PORTAL_ALIAS:
        ap.error("--round-id 需要有效的 --portal 或含渠道的搜索结果")
    if args.round_id and PORTAL_ALIAS[portal] not in header["expected"]:
        ap.error("该渠道不属于本轮登记的平台，请核对 --round-id 和 --portal")
    if page is not None and (type(page) is not int or page < 1 or meta.get("page", page) != page):
        ap.error("请核对搜索结果与命令参数中的页码")
    retry_without_age = not rows and meta.get("droppedNoDate", 0) > 0
    if args.confirmed_empty and rows:
        ap.error("有岗位的列表不能标为确认无结果")
    pending_list = (not rows and not retry_without_age and PORTAL_ALIAS.get(portal) == "BOSS"
                    and not args.confirmed_empty)
    received = len(rows)
    site = PORTAL_ALIAS.get(portal)
    recommendation_details = {}
    recommendation_source = None
    recommendation_rejected = []
    if args.recommendation:
        if query or city or page is not None or site not in recommendations.DEFAULT_URLS:
            ap.error("推荐页记录需要有效平台，不能伪造关键词、城市或页码")
        try:
            saved = recommendations.load_preferences(user, ROOT)[site]
            pairs_verified = recommendations.verify_batch(site, saved, meta.get("recommendation"), rows, rejected=recommendation_rejected, aliases=recommendations.load_company_aliases(user, ROOT) if site in {"智联", "前程无忧"} else ())
        except (ValueError, OSError) as exc:
            ap.error(str(exc))
        rows = [row for row, _detail in pairs_verified]
        for row, detail in pairs_verified:
            if not detail:
                continue
            token = _cli.job_token(row["url"], row["title"])
            previous = recommendation_details.get(token)
            if previous and not previous.get("partial") and detail.get("partial"):
                continue
            recommendation_details[token] = detail
        recommendation_source = {"site": site, "date": today, "source": "personalized", "url": saved}
        pending_list = False
    elif meta.get("recommendation") is not None:
        ap.error("推荐页结果必须通过 --recommendation 显式导入")
    browser_query = portal.endswith(("-browser", "-cdp")) and bool(args.round_id and query)
    unverified = browser_query and not browser_results.verified_search(
        meta.get("browserSearch"), site, query, city, rows)
    counts = None
    if unverified:
        rows = []
    elif browser_query:
        counts = browser_results.search_counts(rows, city)
        pending_list = False
    city_mismatches = []
    if PORTAL_ALIAS.get(portal) == "智联" and city and city != "全国":
        matched = []
        for row in rows:
            location = str(row.get("location") or "").strip()
            if location and not location.startswith(city.strip().removesuffix("市")):
                city_mismatches.append(location)
            else:
                matched.append(row)
        rows = matched

    idx = _cli.seen_index(user, root=ROOT, seen=seen)
    # **公司名缺失的条目不进「公司+岗位」集合。** `|岗位名` 不是一家公司；
    # 拿它去挡别的候选，等于把两个只是同名、却可能毫无关系的岗当成同一个。
    # 批内新增那一侧也按同一条判据（见下面 `if company:`），两边必须对称。
    seen_pairs = {pair_key(v.get("company"), v.get("title")): v
                  for v in seen.values()
                  if isinstance(v, dict) and (v.get("company") or "").strip()}
    pairs = tracker_pairs(user)

    tally = {"new": 0, "seen": 0, "same_pair": 0, "applied": 0,
             "dup_in_batch": 0, "no_title": 0}
    added: dict = {}                                  # 新键 → 条目
    touched: dict[str, str] = {}                      # 已有岗位键 → 本批最新 date
    batch_tokens: dict[str, str] = {}                 # 本批新增身份 → 岗位键
    collide: list = []
    recommendation_matches: dict = {}
    recommendation_updates = 0
    recommendation_decisions = _cli.load_user_state(path, strict=True) if recommendation_source else {}
    recommendation_submitted = []
    if recommendation_source:
        tracker = ROOT / "users" / user / "job_search_tracker.csv"
        if tracker.is_file():
            recommendation_submitted = [r["source"] for r in _cli.read_tracker_rows(tracker) if r.get("source") and r.get("status")]

    for row in rows:
        kind, key = classify(row, idx, pairs, seen_pairs, batch_tokens)
        tally[kind] = tally.get(kind, 0) + 1
        url = str(row.get("url") or "")
        title = str(row.get("title") or "")
        date = listing_date(row.get("date")) or listing_date(row.get("datePosted"))
        if kind == "seen":
            # 存档和现有职位可能共用旧键，更新日期前再核对职位身份。
            existing = seen.get(key)
            if (not existing or _cli.job_token(existing.get("url"), existing.get("title"))
                    != _cli.job_token(url, title)):
                continue
            if recommendation_source:
                detail = recommendation_details.get(_cli.job_token(url, title))
                accepted, changed = refresh_recommendation(existing,key,row,detail,recommendation_decisions,recommendation_submitted)
                if accepted:
                    recommendation_matches[key] = row
                    recommendation_updates += changed
            if date > touched.get(key, listing_date(existing.get("date"))):
                touched[key] = date
            continue
        if kind == "dup_in_batch":
            token = _cli.job_token(url, title)
            match_key = batch_tokens[token]
            existing = added[match_key]
            existing["date"] = max(existing["date"], date)
            if recommendation_source:
                _, changed = refresh_recommendation(existing,match_key,row,recommendation_details.get(token),{},recommendation_submitted)
                recommendation_updates += changed
            continue
        if kind == "same_pair":
            primary = seen_pairs[key]
            location = str(row.get("location") or "").strip()
            primary_location = str(primary.get("location") or "").strip()
            if (location and primary_location and location != primary_location
                    and url.startswith(("https://", "http://")) and primary.get("url")
                    and _cli.norm_url(url) != _cli.norm_url(primary["url"])):
                links = primary.setdefault("otherLocations", [])
                if not any(_cli.norm_url(item["url"]) == _cli.norm_url(url) for item in links):
                    links.append({"location": location, "url": url})
            continue
        if kind != "new":
            continue

        entry = {k: row[k] for k in CARRY if k in row}
        entry["url"] = url
        entry["title"] = title
        entry.setdefault("company", str(row.get("company") or ""))
        entry["portal"] = portal or str(row.get("portal") or "")
        deadline = listing_date(row.get("validThrough")) or listing_date(row.get("deadline"))
        if deadline:
            entry["deadline"] = deadline
        entry["date"] = date
        entry["first_seen"] = today
        entry["status"] = "new"
        if args.round_id:
            entry["scrape_round_id"] = args.round_id
        if recommendation_source:
            entry["recommendation"] = recommendation_source.copy()
            verified_active = row.get("_verifiedActive")
            if verified_active:
                entry["link_review"] = {**verified_active, "status": "active", "kind": "active_control",
                                        "checked_at": _dt.datetime.now().astimezone().isoformat(),
                                        "observed_title": title, "page_observed": True}
        elif query:
            entry["found_by"] = query
        elif row.get("found_by"):
            entry["found_by"] = row["found_by"]
        new_key = _cli.job_key(entry)
        if new_key is None:
            new_key = f"{entry['portal'] or '未知渠道'}_{entry['company']}_{title}"
        if new_key in seen or new_key in added:
            collide.append((new_key, title or entry["company"]))
            continue
        added[new_key] = entry
        # **这一批里新加的也要进「公司+岗位」集合。** 只在开头读一次库存的话，
        # 同一个岗换个链接在同批出现两次，两条都会当新岗写进去。公司名缺失时
        # 不加：`|岗位名` 不是「同一家公司」，不能拿它去挡别的候选。
        company = (entry.get("company") or "").strip()
        if company:
            seen_pairs[pair_key(company, title)] = entry
        if url:
            batch_tokens[_cli.job_token(url, title)] = new_key

    # query_log：跑过就要留痕，零产出尤其。
    if recommendation_source:
        data.setdefault("recommendation_log", []).append({**recommendation_source, "rows": received, "new": len(added),
                                                           "seen": tally["seen"], "detailVerified": len(recommendation_details),
                                                           "outcome": "partial" if recommendation_rejected else "ok",
                                                           "rejected": recommendation_rejected})
        if recommendation_rejected:
            print(f"推荐页 {len(recommendation_rejected)} 条身份或字段证据未确认，保留待核，不入库、不判下线；其余独立处理。")
    elif query or portal:
        ql = data.setdefault("query_log", [])
        record = {"query": query, "city": city, "portal": portal,
                  "date": today, "rows": received, "new": len(added)}
        if meta:
            record["meta"] = {k: meta[k] for k in ("droppedNoDate", "droppedTooOld", "recoveredNoDate")
                              if k in meta}
        if args.round_id:
            record.update(round_id=args.round_id, outcome="ok")
        page_evidence = meta.get("browserSearch")
        if browser_query and site == "猎聘" and isinstance(page_evidence, dict):
            search_link = browser_results.liepin_search_link(
                page_evidence.get("resultsUrl") or page_evidence.get("url"), query)
            if search_link:
                record["searchUrl"] = search_link
        if counts is not None:
            record["coverage"] = counts
        if retry_without_age:
            record["outcome"] = "missing_dates"
        if pending_list:
            record["outcome"] = "load_failed"
        if unverified:
            record["outcome"] = "search_unconfirmed"
            print("搜索未完成：需要核对提交后的关键词、城市、页面地址和新列表。此次卡片未入库。")
        if city_mismatches:
            record["city_mismatches"] = len(city_mismatches)
            record["outcome"] = "city_mismatch"
            print(f"有 {len(city_mismatches)} 条地点待核实，暂缓入库（如 {city_mismatches[0]}）。"
                  f"在网站重选{city}后，沿用本轮查询重新入库。")
        if page is not None:
            record["page"] = page
        ql.append(record)

    print(f"候选 {len(rows)} 条 · 新增 {len(added)} · "
          f"见过（只刷 date）{tally['seen']} · 同公司同岗换链接 {tally['same_pair']} · "
          f"投过了 {tally['applied']} · 批内重复 {tally['dup_in_batch']} · "
          f"没有岗位名 {tally['no_title']}")
    if touched:
        print(f"  会更新 date 的 {len(touched)} 个："
              + "、".join(key[:28] for key in list(touched)[:3])
              + ("……" if len(touched) > 3 else ""))
    if collide:
        print(f"  ✗ {len(collide)} 条的新键与库里重了，已剔除（写下去就是覆盖掉另一个岗）：")
        for k, t in collide[:5]:
            print(f"      {k}  ←  {t}")
        return 1
    for k, e in list(added.items())[:8]:
        print(f"  + {k}  {e.get('company', '')} · {e.get('title', '')}")

    if not args.apply:
        print("\n" + _cli.DRY_RUN_NOTE)
        return 0

    seen.update(added)
    for key, date in touched.items():
        seen[key]["date"] = date
    _cli.atomic_write(path, json.dumps(data, ensure_ascii=False, indent=1),
                      expect=stamp)
    if recommendation_source:
        saved_details = 0
        # The same ID/title and a readable, bound JD are prerequisites. Never
        # overwrite a prior full JD, especially an already evaluated/applied record.
        for key in set(added) | set(recommendation_matches):
            entry = seen[key]
            detail = recommendation_details.get(_cli.job_token(entry.get("url"), entry.get("title")))
            if not detail:
                continue
            previous = jd_store.load(user, entry["url"], entry["title"])
            if jd_store.has_body(previous) and not jd_store.is_partial(previous):
                continue
            if jd_store.save(user, {**detail, "source": "recommendation"}):
                saved_details += 1
        print(f"推荐页已独立记录来源；保存 {saved_details} 份身份验证的职位正文；更新 {recommendation_updates} 条已有岗位的真实招聘入口（不覆盖已有完整正文）")
    print(f"\n已写进 {path.relative_to(ROOT).as_posix()}：新增 {len(added)} 个、"
          f"刷了 {len(touched)} 个 date")
    if unverified:
        print("请在浏览器重新确认结果，再运行 python tools/ingest.py --help 查看入库参数。")
    elif pending_list:
        print("列表尚未确认加载完成。等到岗位或无结果提示出现，再运行本次入库命令；"
              "页面明确提示无结果时加 --confirmed-empty。")
    elif retry_without_age:
        print("本页有岗位缺少发布日期。沿用原词、城市、页码重新查询："
              "node .agents/skills/liepin-search/cli/src/cli.ts search -q <关键词> -l <城市> "
              "--page <页码> --jobage 14 --retry-undated")
    else:
        print("下一步：python tools/prescreen.py"
              "（判断交给它，这里不做）")
    return 0


if __name__ == "__main__":
    # 带戳写盘，撞车是**正常的**（抓取那几分钟里用户在总览页点一下很常见）。
    # 走 `_cli.run_cli`，撞车时是一句「再跑一遍」，不是几十行 Traceback。
    raise SystemExit(_cli.run_cli(main))
