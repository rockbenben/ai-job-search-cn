"""只读生成同步计划。没有网络调用，不读个人资料或附件内容。"""
import argparse
import json
from pathlib import Path, PureWindowsPath
import re
from urllib.parse import urlsplit

import _cli
import tracker
from export_web_data import bare_verdict

ROOT = Path(__file__).resolve().parents[1]
UPDATE = ("Status", "Score", "Verdict", "Deadline", "Ranked", "Applied on", "Channel",
          "CV file", "Cover letter")
STATUS = {"ranked": "已排序", "expired": "已过期", **tracker.LABEL, **tracker.SAY_EXTRA}
FIT = {"high": "高", "medium": "中", "low": "低"}


def properties(key, job, row):
    company = row.get("company") or job.get("company") or ""
    title = row.get("role") or job.get("title") or ""
    status = row.get("status") or job.get("status") or ""
    url = row.get("source") or job.get("url") or ""
    if status.strip().lower() not in STATUS:
        raise ValueError("请先核对投递状态")
    link = urlsplit(url)
    verdict = bare_verdict(job.get("rank_verdict") or "")
    if "硬门 FAIL" in verdict:
        verdict = "不满足硬性条件"
    score = job.get("rank_score")
    if score is not None and (type(score) not in (int, float) or not 0 <= score <= 100):
        raise ValueError("请核对岗位分数")
    return {"Key": key, "Name": f"{title} — {company}", "Company": company,
            "Status": STATUS.get(status.strip().lower()), "Verdict": verdict or None,
            "Score": score, "Fit": FIT.get(job.get("fit")), "Deadline": job.get("deadline"),
            "First seen": job.get("first_seen"), "Ranked": job.get("rank_date"),
            "Applied on": row.get("date") or None, "Channel": tracker.channel_of(dict(row, source=url)) if row else None,
            "CV file": PureWindowsPath(row.get("cv_file") or "").name or None,
            "Cover letter": PureWindowsPath(row.get("cover_letter_file") or "").name or None,
            "URL": url if link.scheme in ("https", "http") and link.hostname and not link.username else None}


def plan(entries, rows, threshold=60):
    if threshold is not None and not 0 <= threshold <= 100:
        raise ValueError("分数线应为 0 至 100")
    result, pairs, used = {}, {}, set()
    for key, job in entries.items():
        pair = tuple((job.get(k) or "").strip().casefold() for k in ("company", "title"))
        pairs.setdefault(pair, []).append(key)
        if job.get("status") == "ranked":
            data = properties(key, job, {})
            if threshold is None or (data["Score"] is not None and data["Score"] >= threshold):
                result[key] = data
    for row in rows:
        pair = tuple(row[k].strip().casefold() for k in ("company", "role"))
        if not all(pair):
            raise ValueError("投递记录缺公司或岗位")
        matches = pairs.get(pair, [])
        if len(matches) > 1 and row.get("source"):
            same = [k for k in matches if _cli.norm_url(entries[k].get("url") or "") ==
                    _cli.norm_url(row["source"])]
            if same:
                matches = same
        if len(matches) > 1:
            raise ValueError("同公司同岗位有多个可能的匹配，请核对来源链接")
        key = matches[0] if matches else re.sub(r"\s+", "_", "_".join(pair))
        if not matches and key in entries:
            raise ValueError("投递记录与职位库编号冲突")
        data = properties(key, entries.get(key, {}), row)
        if key in used and data != result[key]:
            raise ValueError("同一编号对应不同投递信息，请先核对")
        used.add(key)
        result[key] = data
    return list(result.values())


def operation(data, existing, rebuild=False):
    if existing > 1 or existing < 0:
        raise ValueError("远端编号不唯一，请先核对")
    return {"action": "update" if existing else "create",
            "properties": {k: data[k] for k in UPDATE} if existing else data,
            "body": not existing or rebuild}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--user", help=_cli.HELP_USER)
    scope = ap.add_mutually_exclusive_group()
    scope.add_argument("--min-score", type=int, default=60)
    scope.add_argument("--all", action="store_true")
    ap.add_argument("--rebuild", action="store_true")
    args = ap.parse_args(argv)
    user = _cli.pick_user(args.user or "", root=ROOT)
    base = ROOT / "users" / user
    try:
        seen = _cli.seen_of(_cli.read_json(base / "job_scraper/seen_jobs.json", default={}))
        cols, raw = tracker.load(base / "job_search_tracker.csv")
        if raw and not {"company", "role", "status"}.issubset(cols):
            ap.error("请核对投递记录表头")
        rows = [row for row in raw if row["status"].strip()]
        jobs = plan(seen, rows, None if args.all else args.min_score)
        print(json.dumps({"count": len(jobs), "jobs": [
            {"create": operation(job, 0), "update": operation(job, 1, args.rebuild)}
            for job in jobs]}, ensure_ascii=False))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        ap.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli.run_cli(main))
