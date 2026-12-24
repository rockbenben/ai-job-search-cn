"""站内投递助手。浏览器负责实际点击，这里只选岗、防重和记录确认结果。"""
import argparse
from datetime import date
import json
import hashlib
from pathlib import Path
import re
import secrets
import unicodedata

import _cli
import export_web_data as web
import tracker
import jd_store

ROOT = Path(__file__).resolve().parents[1]
OPTIONS = ("repeat_company", "repeat_contact", "allow_unknown_company", "allow_unknown_contact", "ai_judge", "ai_polish")
SITES = {
    "猎聘": r"www\.liepin\.com/(?:a|job)/[0-9]+\.shtml",
    "智联招聘": r"www\.zhaopin\.com/jobdetail/[A-Za-z0-9]+\.htm",
    "前程无忧": r"jobs\.51job\.com/[a-z0-9-]+/[0-9]+\.html",
    "BOSS 直聘": r"www\.zhipin\.com/job_detail/[A-Za-z0-9_-]+\.html",
}


def norm(value):
    return "".join(unicodedata.normalize("NFKC", value or "").casefold().split())


def contact(value):
    name = norm(value)
    if (len(name) < 2 or "仅提供姓氏" in name or "*" in name
            or name in {"hr", "hrbp", "猎头", "招聘者", "招聘专员", "未知", "匿名"}
            or name.endswith(("先生", "女士", "老师", "经理", "总监"))):
        return ""
    return name


def link_block_reason(row):
    status=(row.get("linkReview") or row.get("link_review") or {}).get("status")
    return {"expired":"原职位明确下线","restricted":"招聘链接访问受限，需本人确认","unknown":"招聘链接或目标身份仍未确认"}.get(status,"")


def candidates(data, site, *, review_maybe=False, include_conflicts=False):
    prefs = {p["key"]: p["enabled"] for p in data.get("prefs", [])}
    for j in web.material_candidates(data["jobs"], prefs):
        if (j.get("channel") != site or not (web.is_strong(j.get("verdict") or "")
                    or (review_maybe and web.bare_verdict(j.get("verdict") or "") == "可以考虑")
                    or (include_conflicts and j.get("requirementConflicts") and web.is_strong(j.get("originalVerdict") or "")))
                or (link_block_reason(j) and not include_conflicts)
                or not j.get("evaluationSaved") or j.get("restale") or j.get("blocked") or j.get("sourceSalaryConflict") or (j.get("requirementConflicts") and not include_conflicts)
                or "materials" not in j.get("funnels", []) or "applied" in j["funnels"]
                or not j.get("title") or j.get("gatesNotJudged")
                or any(g["state"] == "fail" for g in j.get("gates", []))):
            continue
        url = j.get("url") or ""
        if (re.fullmatch("https://" + SITES[site], url)
                and web.stable_id(url, j["title"]) == j["id"]):
            yield j


def review_context(user, job, batch):
    udir = ROOT / "users" / user
    profile = udir / "profile" / "candidate.md"
    detail = jd_store.read_detail(udir / "job_scraper" / "details" / f"{job['id']}.json")
    if not jd_store.has_body(detail) or jd_store.is_partial(detail):
        raise SystemExit("AI复核缺少完整岗位JD")
    if (jd_store.key_for(detail.get("url"), detail.get("title")) != job["id"]
            or not profile.is_file()):
        raise SystemExit("AI复核缺少匹配的岗位或候选资料")
    candidate = profile.read_text(encoding="utf-8")
    description = detail.get("description") or ""
    greeting = (job.get("materials") or {}).get("greeting", "")
    if not candidate.strip() or not isinstance(greeting, str):
        raise SystemExit("AI复核缺少有效候选资料")
    fields = {k: job.get(k) for k in ("id", "url", "title", "company", "score", "skill", "verdict", "gates", "gatesNotJudged", "askBefore", "requirementConflicts", "linkReview")}
    snapshot = [user, batch["token"], batch["options"], fields, detail, candidate, greeting]
    digest = hashlib.sha256(json.dumps(snapshot, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return {"fingerprint": digest, "job_id": job["id"], "jd": description, "candidate": candidate,
            "greeting": greeting, "verdict": web.bare_verdict(job.get("verdict") or "")}


def validated_review(user, job, batch, review_file):
    if not review_file:
        raise SystemExit("缺少本次AI复核结果")
    context = review_context(user, job, batch)
    try:
        review = _cli.read_json(Path(review_file))
    except (OSError, ValueError):
        raise SystemExit("AI复核文件无效")
    if (not isinstance(review, dict) or review.get("fingerprint") != context["fingerprint"]
            or review.get("job_id") != job["id"]):
        raise SystemExit("AI复核已过期或岗位不一致")
    def evidence(field, source):
        quotes = review.get(field)
        if not isinstance(quotes, list) or not quotes or not all(isinstance(q, str) and q.strip() and q in source for q in quotes):
            raise SystemExit("AI复核引用证据未通过校验")
    if batch["options"].get("ai_judge"):
        if (review.get("verdict") != context["verdict"] or not web.is_strong(context["verdict"])
                or review.get("gaps") != [] or not isinstance(review.get("reason"), str)
                or not review["reason"].strip()):
            raise SystemExit("AI判断未达到可自动投递标准或仍有关键疑问")
        evidence("jd_evidence", context["jd"])
        evidence("candidate_evidence", context["candidate"])
    if batch["options"].get("ai_polish"):
        draft = review.get("greeting")
        mode = review.get("polish_action")
        if (mode not in ("keep", "light", "rewrite") or not isinstance(review.get("greeting_reason"), str)
                or not review["greeting_reason"].strip()
                or (mode == "keep") != (draft == context["greeting"])):
            raise SystemExit("AI润色方式和草稿不一致")
        if (not isinstance(draft, str) or not draft.strip() or len(draft) > 200
                or _cli.greeting_problems(draft)):
            raise SystemExit("AI润色招呼未通过规则校验")
        evidence("greeting_evidence", context["candidate"])
        evidence("greeting_jd_evidence", context["jd"])
    return {k: v for k, v in review.items() if k in {"fingerprint", "job_id", "verdict", "reason", "gaps",
            "jd_evidence", "candidate_evidence", "greeting", "greeting_evidence", "greeting_jd_evidence", "polish_action", "greeting_reason"}}


def fresh_requirement_check(user, job):
    """Recheck actual cached JD at reservation, even if dashboard snapshot is stale."""
    base = ROOT / "users" / user / "job_scraper"
    detail = jd_store.read_detail(base / "details" / f"{job['id']}.json")
    if (not jd_store.has_body(detail) or jd_store.is_partial(detail)
            or jd_store.key_for(detail.get("url"), detail.get("title")) != job["id"]):
        raise SystemExit("缺少完整且身份一致的职位正文，不能只凭招聘卡片自动投递")
    source = {"workYears": job.get("experience"), "eduLevel": job.get("education") or job.get("eduLevel")}
    seen_path = base / "seen_jobs.json"
    if seen_path.is_file():
        seen = _cli.seen_of(_cli.read_json(seen_path))
        stored = seen.get(job["id"])
        if not isinstance(stored, dict) or (stored.get("url"), stored.get("title")) != (job["url"], job["title"]):
            matches = [e for e in seen.values() if isinstance(e, dict)
                       and (e.get("url"), e.get("title")) == (job["url"], job["title"])]
            stored = matches[0] if len(matches) == 1 else None
        if not isinstance(stored, dict):
            raise SystemExit("当前职位记录身份不一致，可能复用职位ID")
        if stored.get("status") in ("expired","skipped"):
            raise SystemExit("当前职位已下线或已排除")
        if link_block_reason(stored):
            raise SystemExit(link_block_reason(stored))
        source.update(stored)
    checked = web.requirement_conflicts(source, detail["description"])
    if checked:
        raise SystemExit(condition_conflict_reason({"requirementConflicts": checked}))


def condition_conflict_reason(job):
    conflicts = job.get("requirementConflicts") or []
    return "；".join(f"{c.get('field', '要求')}：卡片「{c.get('card', '')}」、正文「{c.get('body', '')}」待核实" for c in conflicts)


def reason(job, history, args, *, live=False):
    if link_block_reason(job): return link_block_reason(job)
    if job.get("requirementConflicts"):
        return condition_conflict_reason(job)
    company = "" if job.get("anonymousEmployer") else norm(job.get("company"))
    person = contact(job.get("contact_person"))
    account = job.get("account")
    for row in history:
        if row.get("source", "").split("?")[0].split("#")[0] == job["url"]:
            return "该岗位已投或结果待核实"
        if (not args.repeat_company and company and not row.get("anonymousEmployer")
                and company == norm(row.get("company"))):
            return "公司重复"
        if not args.repeat_contact:
            if account and account == row.get("account"):
                return "接收人账号重复"
            if person and person == contact(row.get("contact_person")):
                return "接收人同名"
    if not args.allow_unknown_company and not company:
        return "公司未公开"
    if live and not (account or person or args.allow_unknown_contact):
        return "接收人无法识别"
    return ""


def run(args):
    user = _cli.pick_user(root=ROOT)
    if args.user and user != args.user:
        raise SystemExit("活动用户已切换，已停止")
    log = _cli.store_dir(user, ROOT) / "submission_attempts.json"
    csv = ROOT / "users" / user / "job_search_tracker.csv"
    with _cli.file_lock(log), _cli.file_lock(csv):
        state = _cli.read_json(log) if log.exists() else {"attempts": {}}
        attempts = state["attempts"]

        def save():
            _cli.atomic_write(log, json.dumps(state, ensure_ascii=False))

        if args.reserve or args.review_context:
            batch = state.get("batch")
            if not batch or args.batch != batch["token"] or (args.reserve or args.review_context) not in batch["ids"]:
                raise SystemExit("不在本次授权范围")
            if batch["remaining"] <= 0:
                raise SystemExit("已达到本次投递上限")
            if any(a.get("batch") == args.batch and not a.get("sent") for a in attempts.values()):
                raise SystemExit("上一条投递结果待核实")
            args.site = batch["site"]
            vars(args).update({key: batch["options"].get(key, False) for key in OPTIONS})

        if args.sent or args.unsent:
            token = args.sent or args.unsent
            entry = attempts.get(token)
            if not entry or entry.get("sent"):
                raise SystemExit("找不到这次待核实的投递")
            if args.sent:
                result = tracker.set_status(csv, None, entry, "applied", entry["date"],
                                            contact=entry["contact_person"])
                if not result["ok"]:
                    # CSV may already have been committed before the process stopped
                    # writing its receipt. Reconcile exactly one confirmed history row,
                    # without duplicating it or reverting a later interview/outcome.
                    identity = {"source": entry["url"], "company": entry["company"],
                                "role": entry["title"]}
                    _, recorded = tracker.load(csv)
                    matches = [row for row in recorded if tracker._same(row, identity)]
                    submitted = tracker.LABEL.keys() | tracker.FINAL_STATUSES
                    if (result.get("code") != "stale_write" or len(matches) != 1
                            or matches[0].get("status", "").strip() not in submitted):
                        raise SystemExit(result["error"])
                entry["sent"] = True
            else:
                del attempts[token]
            save()
            return "已记录投递" if args.sent else "已解除待核实状态"

        data = _cli.read_json(_cli.dashboard_dir(user, ROOT) / "data.json")
        if data.get("activeUser") != user:
            raise SystemExit("请先运行 python tools/export_web_data.py 刷新总览")
        cols, rows = tracker.load(csv)
        if not {"date", "source", "company", "role", "status", "notes"} <= set(cols):
            raise SystemExit("投递记录缺少必要列")
        history = rows + list(attempts.values())
        jobs = sorted(candidates(data, args.site, review_maybe=args.ai_judge and not args.reserve,
                                 include_conflicts=not (args.reserve or args.review_context)), key=lambda j: -(j.get("queuedDays") or 0))
        if args.review_context:
            job = next((j for j in jobs if j["id"] == args.review_context), None)
            if not job or not (args.ai_judge or args.ai_polish):
                raise SystemExit("该岗位不在本次AI复核范围")
            return review_context(user, job, batch)
        if args.reserve:
            job = next((j for j in jobs if j["id"] == args.reserve), None)
            if not job:
                current = next((j for j in data["jobs"] if j.get("id") == args.reserve), None)
                if current and link_block_reason(current):
                    raise SystemExit(link_block_reason(current))
                if current and current.get("requirementConflicts"):
                    raise SystemExit(condition_conflict_reason(current))
                raise SystemExit("该岗位不在可投范围")
            if any(g.get("state") == "unknown" and not g.get("offSpec") for g in job.get("gates", [])):
                raise SystemExit("仍有硬性条件待核实")
            fresh_requirement_check(user, job)
            entry = {k: job[k] for k in ("id", "url", "title", "company")}
            entry.update(anonymousEmployer=job.get("anonymousEmployer", False),
                         source=job["url"], date=date.today().isoformat(),
                         contact_person=args.name if contact(args.name) else "",
                         account=f"{args.site}/{args.account}" if args.account else "")
            why = reason({**job, **entry}, history, args, live=True)
            if why:
                raise SystemExit(why)
            if args.ai_judge or args.ai_polish:
                entry["ai_review"] = validated_review(user, job, batch, args.review_file)
            token = secrets.token_hex(12)
            entry["batch"] = args.batch
            batch["remaining"] -= 1
            batch["ids"].remove(args.reserve)
            attempts[token] = entry
            save()
            return {"凭据": token, "职位": entry["url"], **({"招呼草稿": entry["ai_review"]["greeting"]} if args.ai_polish else {})}

        result = {"用户": user, "历史记录缺完整姓名": sum(not contact(r.get("contact_person")) for r in rows),
                  "待核实": {k: v["url"] for k, v in attempts.items() if not v.get("sent")},
                  "需到站内核实接收人": [], "跳过": []}
        for job in jobs:
            why = reason(job, history, args)
            item = {k: job[k] for k in ("id", "company", "title", "url")}
            item["actionLabel"] = web.action_label(job.get("verdict") or "")
            if why:
                result["跳过"].append(dict(item, 原因=why))
            else:
                result["需到站内核实接收人"].append(item)
        if args.begin:
            result["批次"] = secrets.token_hex(12)
            state["batch"] = {
                "token": result["批次"], "site": args.site, "remaining": args.limit,
                "ids": [j["id"] for j in result["需到站内核实接收人"]],
                "options": {key: getattr(args, key) for key in OPTIONS},
            }
            save()
        return result


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--preview", action="store_true")
    action.add_argument("--begin", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--batch")
    action.add_argument("--reserve")
    action.add_argument("--review-context", help="读取该批次指定岗位的本地AI复核快照")
    parser.add_argument("--review-file", help="本次AI复核结果的本地JSON，预留时校验")
    action.add_argument("--sent")
    action.add_argument("--unsent")
    parser.add_argument("--site", choices=SITES)
    parser.add_argument("--user", help="本次预览确认的活动用户，避免跨用户误投")
    parser.add_argument("--name", default="")
    parser.add_argument("--account", default="")
    for flag in OPTIONS:
        help_text = {"ai_judge": "本次使用AI重新判断岗位匹配度", "ai_polish": "本次使用AI轻润色或重写招呼草稿"}.get(flag)
        parser.add_argument("--" + flag.replace("_", "-"), action="store_true", help=help_text)
    args = parser.parse_args(argv)
    if not (args.preview or args.begin or args.reserve or args.review_context or args.sent or args.unsent):
        if args.user:
            _cli.pick_user(args.user, root=ROOT)
        parser.error("请选择 --preview、--begin、--reserve、--review-context、--sent 或 --unsent")
    if args.begin and (not args.limit or args.limit < 1):
        parser.error("请指定正整数 --limit")
    if (args.reserve or args.review_context) and not args.batch:
        parser.error("请指定本次 --batch")
    if args.review_file and not args.reserve:
        parser.error("--review-file 只能用于预留")
    if (args.preview or args.begin) and not args.site:
        parser.error("请指定 --site")
    if not args.preview and not args.user:
        parser.error("请指定预览中的 --user")
    if args.name and (len(args.name) > 64 or not re.fullmatch(r"[\w· .-]+", args.name)):
        parser.error("请使用完整姓名")
    if args.account and not re.fullmatch("[A-Za-z0-9_-]{1,128}", args.account):
        parser.error("请使用平台公开的招聘者账号标识")
    return args


if __name__ == "__main__":
    print(json.dumps(run(parse_args()), ensure_ascii=False, indent=2))
