"""核对自动流程的补货轮次和材料进度。"""
import argparse
import json
from pathlib import Path

import _cli
from build_dashboard import outreach_fields
from export_web_data import BATCH_MODES, batch_plan, is_strong, material_candidates
from query_yield import norm

ROOT = Path(__file__).resolve().parents[1]


def progress(jobs, target=None, prefs=None, *, deferred=()):
    eligible = [j for j in material_candidates(jobs, prefs) if is_strong(j.get("verdict") or "")]
    ready = 0
    pending = []
    postponed = []
    deferred = set(deferred)
    for job in eligible:
        materials = job.get("materials") or {}
        fields = job.get("outreachFields") or outreach_fields(
            "", job.get("channel") or "", job.get("viaHeadhunter"))
        if (job.get("evaluationSaved") and not job.get("restale") and not job.get("blocked")
                and any((materials.get(field) or "").strip() for field in fields)):
            ready += 1
        elif job["id"] in deferred:
            postponed.append(job["id"])
        else:
            pending.append(job["id"])
    available = ready + len(pending)
    remaining = max(0, target - ready) if target is not None else None
    return {"target": target, "ready": ready, "eligible": available, "ranked": len(eligible),
            "remaining": remaining, "stop_search": target is not None and available >= target,
            "complete": remaining == 0 if target is not None else not (pending or postponed),
            "pending": pending, "deferred": postponed}


def round_progress(log, seen, round_ids, decisions=None):
    """用本次运行传入的轮次 ID 区分零产出、未抓完和未评完。"""
    rounds = {}
    attempts = {}
    for event in log:
        if not isinstance(event, dict) or event.get("round_id") not in round_ids:
            continue
        rid = event["round_id"]
        if isinstance(event.get("expected"), list):
            rounds[rid] = {"id": rid, "expected": sorted(set(event["expected"])),
                           "new": 0, "strong": 0, "unrated": 0}
            attempts[rid] = {}
            if event.get("page_checks"):
                rounds[rid]["page_checks"] = event["page_checks"]
        elif rid in rounds:
            site = norm(event.get("portal"))
            if site not in rounds[rid]["expected"]:
                continue
            query = str(event.get("query") or "").strip()
            city = str(event.get("city") or "").strip()
            page = event.get("page")
            new = event.get("new")
            if event.get("outcome") == "city_mismatch" and type(new) is int and new > 0:
                rounds[rid]["new"] += new
            ok = event.get("outcome", "ok") == "ok" and type(new) is int and new >= 0
            if ok:
                # 同平台换渠道成功也算恢复。无关键词的失败属于登录等前置检查。
                attempts[rid].pop((site, "", "", None), None)
                attempts[rid].pop((site, "", city, None), None)
                rounds[rid]["new"] += new
            attempts[rid][site, query, city, page] = ok

    decisions = decisions or {}
    attributed = dict.fromkeys(rounds, 0)
    for key, entry in seen.items():
        if not isinstance(entry, dict):
            continue
        rid = entry.get("scrape_round_id")
        if rid not in rounds:
            continue
        attributed[rid] += 1
        status = _cli.decided_status(entry, decisions.get(key))
        verdict = _cli.strip_triage(entry.get("rank_verdict"))
        if status == "ranked" and (verdict in _cli.VERDICTS or verdict.startswith(_cli.GATE_FAIL_PREFIXES)):
            rounds[rid]["strong"] += is_strong(verdict)
        elif status not in ("skipped", "expired"):
            rounds[rid]["unrated"] += 1

    scopes = {}
    for rid, row in rounds.items():
        scopes[rid] = {(site, query, city)
                       for (site, query, city, _), ok in attempts[rid].items() if ok}
        successful = {site for site, _, _ in scopes[rid]}
        failed = {site for (site, _, _, _), ok in attempts[rid].items() if not ok}
        row["incomplete"] = sorted((set(row["expected"]) - successful) | failed)
        row["searched"] = bool(row["expected"]) and not row["incomplete"]
        # 旧轮次记录了数量，但岗位可能没有轮次标记，不能据此认定已评完。
        row["unrated"] += max(0, row["new"] - attributed[rid])

    requested = list(dict.fromkeys(round_ids))
    missing = [rid for rid in requested if rid not in rounds]
    latest = requested[-2:]
    comparable = (not missing and len(latest) == 2
                  and all(rounds[rid]["searched"] for rid in latest)
                  and scopes[latest[0]] == scopes[latest[1]]
                  and all(query and city for _, query, city in scopes[latest[0]]))
    return {"rounds": [rounds[rid] for rid in requested if rid in rounds], "missing": missing,
            "stop_empty": comparable and all(rounds[rid]["new"] == 0 for rid in latest),
            "stop_paging": comparable and all(
                rounds[rid]["new"] > 0 and not (rounds[rid]["unrated"] or rounds[rid]["strong"])
                for rid in latest)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=int, help="材料就绪的目标数量，缺省列出全部待备岗位")
    parser.add_argument("--deferred-id", action="append", default=[],
                        help="本次运行确认暂时做不了的岗位 ID，可重复")
    parser.add_argument("--round-id", action="append", default=[],
                        help="核对本次搜索的轮次 ID，按运行顺序传入最近两轮")
    parser.add_argument("--batch", choices=BATCH_MODES,
                        help="按档列出需要准备、补写或重跑的岗位")
    parser.add_argument("--top", type=int, help="仅处理得分最高的前几个岗位")
    parser.add_argument("--user", default="", help=_cli.HELP_USER)
    args = parser.parse_args(argv)
    user = _cli.pick_user(args.user, root=ROOT)
    if args.top is not None and (not args.batch or args.top <= 0):
        parser.error("--top 需要 --batch 和正整数")
    if args.batch and (args.target is not None or args.round_id):
        parser.error("请分开执行批量选岗和自动流程进度检查")
    if args.target is not None and args.target <= 0:
        parser.error("请提供大于零的 --target 目标数量")
    if args.round_id and (args.target is not None or args.deferred_id):
        parser.error("请分开核对搜索轮次和材料进度")
    if args.round_id:
        path = _cli.store_dir(user, ROOT) / "seen_jobs.json"
        if not path.is_file():
            raise SystemExit(_cli.no_store(path))
        store = _cli.read_json(path)
        seen = {**_cli.archived(user, ROOT), **_cli.seen_of(store)}
        result = round_progress(store.get("query_log") or [], seen, args.round_id,
                                _cli.load_user_state(path, strict=True))
    else:
        path = _cli.dashboard_dir(user, ROOT) / "data.json"
        if not path.is_file():
            raise SystemExit("请先运行 python tools/export_web_data.py 刷新总览数据")
        data = _cli.read_json(path)
        if data.get("activeUser") != user:
            raise SystemExit("总览用户不一致，请运行 python tools/export_web_data.py 后重试")
        prefs = {row["key"]: row["enabled"] for row in data.get("prefs") or []}
        if args.batch:
            path = _cli.store_dir(user, ROOT) / "prefs.json"
            if path.is_file():
                prefs = _cli.read_json(path)
            result = batch_plan(data["jobs"], args.batch, prefs, top=args.top, deferred=args.deferred_id)
        else:
            result = progress(data["jobs"], args.target, prefs, deferred=args.deferred_id)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli.run_cli(main))
