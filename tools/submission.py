"""站内投递助手。浏览器负责实际点击，这里只选岗、防重和记录确认结果。"""
import argparse
from datetime import date
import json
from pathlib import Path
import re
import secrets
import unicodedata

import _cli
import export_web_data as web
import tracker

ROOT = Path(__file__).resolve().parents[1]
OPTIONS = ("repeat_company", "repeat_contact", "allow_unknown_company", "allow_unknown_contact")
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


def candidates(data, site):
    prefs = {p["key"]: p["enabled"] for p in data.get("prefs", [])}
    for j in web.material_candidates(data["jobs"], prefs):
        if (j.get("channel") != site or not web.is_strong(j.get("verdict") or "")
                or not j.get("evaluationSaved") or j.get("restale") or j.get("blocked")
                or "materials" not in j.get("funnels", []) or "applied" in j["funnels"]
                or not j.get("title") or j.get("gatesNotJudged")
                or any(g["state"] == "fail" for g in j.get("gates", []))):
            continue
        url = j.get("url") or ""
        if (re.fullmatch("https://" + SITES[site], url)
                and web.stable_id(url, j["title"]) == j["id"]):
            yield j


def reason(job, history, args, *, live=False):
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

        if args.reserve:
            batch = state.get("batch")
            if not batch or args.batch != batch["token"] or args.reserve not in batch["ids"]:
                raise SystemExit("不在本次授权范围")
            if batch["remaining"] <= 0:
                raise SystemExit("已达到本次投递上限")
            if any(a.get("batch") == args.batch and not a.get("sent") for a in attempts.values()):
                raise SystemExit("上一条投递结果待核实")
            args.site = batch["site"]
            vars(args).update(batch["options"])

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
        jobs = sorted(candidates(data, args.site), key=lambda j: -(j.get("queuedDays") or 0))
        if args.reserve:
            job = next((j for j in jobs if j["id"] == args.reserve), None)
            if not job:
                raise SystemExit("该岗位不在可投范围")
            entry = {k: job[k] for k in ("id", "url", "title", "company")}
            entry.update(anonymousEmployer=job.get("anonymousEmployer", False),
                         source=job["url"], date=date.today().isoformat(),
                         contact_person=args.name if contact(args.name) else "",
                         account=f"{args.site}/{args.account}" if args.account else "")
            why = reason({**job, **entry}, history, args, live=True)
            if why:
                raise SystemExit(why)
            token = secrets.token_hex(12)
            entry["batch"] = args.batch
            batch["remaining"] -= 1
            batch["ids"].remove(args.reserve)
            attempts[token] = entry
            save()
            return {"凭据": token, "职位": entry["url"]}

        result = {"用户": user, "历史记录缺完整姓名": sum(not contact(r.get("contact_person")) for r in rows),
                  "待核实": {k: v["url"] for k, v in attempts.items() if not v.get("sent")},
                  "需到站内核实接收人": [], "跳过": []}
        for job in jobs:
            why = reason(job, history, args)
            item = {k: job[k] for k in ("id", "company", "title", "url")}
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
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--preview", action="store_true")
    action.add_argument("--begin", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--batch")
    action.add_argument("--reserve")
    action.add_argument("--sent")
    action.add_argument("--unsent")
    parser.add_argument("--site", choices=SITES)
    parser.add_argument("--user")
    parser.add_argument("--name", default="")
    parser.add_argument("--account", default="")
    for flag in OPTIONS:
        parser.add_argument("--" + flag.replace("_", "-"), action="store_true")
    args = parser.parse_args(argv)
    if args.begin and (not args.limit or args.limit < 1):
        parser.error("请指定正整数 --limit")
    if args.reserve and not args.batch:
        parser.error("请指定本次 --batch")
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
