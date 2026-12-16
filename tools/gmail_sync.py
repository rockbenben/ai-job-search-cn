"""生成查询、复核分类或保存处理进度。不会连接邮箱，也不修改投递记录。"""
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
import re
import sys
import unicodedata

import _cli
import tracker
import followups

ROOT = Path(__file__).resolve().parents[1]
DOMAINS = ("liepin.com", "zhipin.com", "zhaopin.com", "51job.com")
OVERSEAS = ("greenhouse.io", "lever.co", "myworkday.com", "ashbyhq.com")
SUFFIX = re.compile(r"(?:股份有限公司|有限责任公司|有限公司|集团|信息技术|科技|网络|"
                    r"\b(?:inc|llc|ltd|corp|corporation|group))$")


def company_key(name):
    key = unicodedata.normalize("NFKC", name).casefold()
    key = re.sub(r"(?<=\w)\(中国\)(?=(?:股份有限公司|有限责任公司|有限公司)?$)", "", key)
    key = re.sub(r"[^\w]+", " ", key).strip()
    while key:
        shorter = SUFFIX.sub("", key).strip()
        if not shorter or shorter == key:
            break
        key = shorter
    return key


def ids(values):
    if not isinstance(values, list) or not all(isinstance(v, str) and v.strip() for v in values):
        raise ValueError("邮件编号必须是非空字符串组成的列表")
    return list(dict.fromkeys(values))


def read_state(path):
    state = _cli.read_json(path, default={"processed_message_ids": [], "last_sync": None})
    if not isinstance(state, dict) or "processed_message_ids" not in state:
        raise ValueError("同步记录不完整，不能重置")
    state["processed_message_ids"] = ids(state["processed_message_ids"])
    if state.get("last_sync") is not None:
        date.fromisoformat(state["last_sync"])
    return state


def checkpoint(path, done, through=None):
    with _cli.file_lock(path):
        state = read_state(path)
        state["processed_message_ids"] = ids(state["processed_message_ids"] + ids(done))
        if through:
            state["last_sync"] = max(through, state.get("last_sync") or "")
        _cli.atomic_write(path, json.dumps(state, ensure_ascii=False, indent=2) + "\n")


def plan(rows, since=None, company=None, labels=(), overseas=False):
    counts = Counter(company_key(r.get("company", "")) for r in rows
                     if r.get("status", "").strip().lower() not in tracker.FINAL_STATUSES)
    active = []
    terms = []
    for index, row in enumerate(rows, 1):
        name = row.get("company", "").strip()
        if not name or row.get("status", "").strip().lower() in tracker.FINAL_STATUSES:
            continue
        if company is not None and name.casefold() != company.strip().casefold():
            continue
        key = company_key(name)
        active.append({"index": index, "company": name, "key": key, "role": row.get("role"),
                       "ambiguous": counts[key] > 1 or not key or _cli.is_anonymous_employer(name),
                       "channel": tracker.channel_of(row), "status": row.get("status"), "version": tracker.row_version(row)})
        if key and not _cli.is_anonymous_employer(name):
            terms.append(f'"{key}"')
    if not active:
        return {"records": [], "query": None}
    signals = list(dict.fromkeys(terms))
    for label in labels:
        if not re.fullmatch(r"[\w./ -]+", label) or not label.strip():
            raise ValueError("请核对标签")
        signals.append(f'label:"{label}"')
    signals.extend(f"from:{domain}" for domain in DOMAINS + (OVERSEAS if overseas else ()))
    window = date.fromisoformat(since).strftime("after:%Y/%m/%d") if since else "newer_than:30d"
    return {"records": active, "query": f"{window} in:inbox (" + " OR ".join(signals) + ")"}


def annotate_quiet(records, rows, apps, today):
    """按投递日期和归档记录的最新日期判断。缺日期或有歧义时留空。"""
    if not records:
        return
    index = followups.archive_index(apps)
    for record in records:
        record["quiet"] = None
        row = rows[record["index"] - 1]
        dates = [followups.parse_date(row.get("date", ""))]
        folders = index.get(_cli.norm_url(row.get("source", "")).split("#", 1)[0], [])
        if len(folders) > 1:
            continue
        if folders:
            path = apps / folders[0] / "job-outcome.md"
            if path.resolve() != path:
                continue
            if path.is_file():
                text = path.read_text(encoding="utf-8-sig")
                section = re.search(r"^##[ \t]+记录[ \t]*$(.*?)(?=^##[ \t]|\Z)", text, re.M | re.S)
                if section:
                    dates.extend(followups.parse_date(value) for value in re.findall(
                        r"^[ \t*-]*(\d{4}[-/.]\d{1,2}[-/.]\d{1,2})", section[1], re.M))
        last = max(filter(None, dates), default=None)
        if last:
            record["quiet"] = (today - last).days >= followups.QUIET_DAYS


def review(messages, records, processed):
    """全批先查冲突。只接受已读正文后的人工分类，不用关键词猜含义。"""
    targets = {"assessment": "interview", "interview": "interview",
               "reject": "rejected", "offer": "offer"}
    if not isinstance(messages, list):
        raise ValueError("请提交分类列表")
    seen = {mid: None for mid in processed}
    candidates = {r["index"]: r for r in records}
    changes = {}
    output = []
    for item in messages:
        if not isinstance(item, dict):
            raise ValueError("每条分类应为对象")
        mid, = ids([item["id"]])
        if mid in seen:
            if seen[mid] is not None and seen[mid] != item:
                raise ValueError("同一邮件编号的分类不一致")
            continue
        seen[mid] = item
        signal = item["signal"]
        if signal not in (*targets, "noise", "soft", "conflict"):
            raise ValueError("未知邮件类型")
        idx = item.get("index")
        record = candidates.get(idx) if type(idx) is int else None
        target = targets.get(signal)
        action = "confirm"
        if signal == "noise":
            action = "ignore"
        elif not record:
            action = "unmatched"
        elif item.get("version") != record["version"] or signal == "conflict":
            action = "conflict"
        elif target:
            changes.setdefault(idx, set()).add(target)
            current = record["status"].strip().lower()
            if current not in ("applied", "interview", "offer") or (
                    current == "offer" and target != "offer"):
                action = "conflict"
            elif (target != "offer" and not record["ambiguous"]
                  and item.get("unique") is True and item.get("certain") is True):
                action = "direct"
        if action == "conflict" or (signal == "soft" and record):
            changes.setdefault(idx, set()).add(None)
        output.append({"id": mid, "index": idx, "action": action, "target": target})
    for item in output:
        idx = item["index"]
        if item["target"] and type(idx) is int and len(changes.get(idx, ())) > 1:
            item["action"] = "conflict"
        if item["action"] in ("conflict", "unmatched"):
            item["target"] = None
    return output


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--user", help=_cli.HELP_USER)
    ap.add_argument("--company")
    ap.add_argument("--since", type=date.fromisoformat)
    ap.add_argument("--label", action="append", default=[])
    ap.add_argument("--overseas", action="store_true")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--filter", action="store_true", help="从标准输入的编号列表中去掉已处理邮件")
    mode.add_argument("--review", action="store_true", help="复核标准输入中的分类列表")
    mode.add_argument("--commit", action="store_true", help="仅记录已处理编号")
    ap.add_argument("--complete", action="store_true", help="全量扫描成功才更新日期")
    args = ap.parse_args(argv)
    user = _cli.pick_user(args.user or "", root=ROOT)
    base = ROOT / "users" / user
    path = base / "gmail_sync/state.json"
    if args.complete and (not args.commit or args.company is not None or args.since):
        ap.error("仅未限定公司和日期的完整扫描可更新全局日期")
    try:
        if path.resolve() != path:
            raise ValueError("同步记录不能指向其他目录")
        if args.commit:
            checkpoint(path, json.load(sys.stdin), date.today().isoformat() if args.complete else None)
            return 0
        state = read_state(path)
        prior = set(state["processed_message_ids"])
        if args.filter:
            result = [v for v in ids(json.load(sys.stdin)) if v not in prior]
        else:
            cols, rows = tracker.load(base / "job_search_tracker.csv")
            if rows and not {"status", "role", "company"}.issubset(cols):
                raise ValueError("投递记录缺公司、岗位或状态列")
            since = args.since.isoformat() if args.since else state.get("last_sync")
            result = plan(rows, since, args.company, args.label, args.overseas)
            if args.review:
                result = review(json.load(sys.stdin), result["records"], prior)
            else:
                annotate_quiet(result["records"], rows, base / "documents/applications", date.today())
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        ap.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli.run_cli(main))
