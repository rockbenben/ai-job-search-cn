"""校验本批评分。不加 --apply 就是试运行。"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

import _cli
import jd_store
import salary_profile
import scoring
from requirement_evidence import conflicts as requirement_conflicts

ROOT = Path(__file__).resolve().parents[1]
RANK_FIELDS = ("rank_score", "rank_verdict", "rank_date", "rank_breakdown")


def evidence_text(text):
    return re.sub(r"[\s*`]+", "", str(text or ""))


def exclusion_errors(entry, candidate, detail):
    verdict = str(entry.get("rank_verdict") or "")
    breakdown = entry.get("rank_breakdown") or {}
    if not isinstance(breakdown, dict):
        breakdown = {}
    gates = breakdown.get("硬性条件") or {}
    if not isinstance(gates, dict):
        gates = {}
    failed = any(_cli.gate_of(name) == "候选人明确排除"
                 and str(value).strip().startswith(("FAIL", "不满足", "fail"))
                 for name, value in gates.items())
    if not failed and _cli.gate_in_verdict(verdict)[0] != "候选人明确排除":
        return []
    evidence = breakdown.get("排除依据") or {}
    if not isinstance(evidence, dict):
        evidence = {}
    rule = str(evidence.get("个人条件") or "").strip()
    quote = str(evidence.get("职位原文") or "").strip()
    errors = []
    if not evidence_text(rule) or evidence_text(rule) not in evidence_text(candidate):
        errors.append("排除依据须引用个人资料中实际存在的具体条件")
    body = str(detail.get("description") or "") + "\n" + str(entry.get("title") or "")
    if not evidence_text(quote) or evidence_text(quote) not in evidence_text(body):
        errors.append("排除依据须引用该岗位已存正文或标题中的原文")
    return errors


def verified_exclusion(entry, candidate, detail):
    """只使用同时能从当前资料和该岗原文核实的结构化排除依据。"""
    breakdown = entry.get("rank_breakdown")
    evidence = breakdown.get("排除依据") if isinstance(breakdown, dict) else None
    if not isinstance(evidence, dict) or not all(
            isinstance(evidence.get(key), str) for key in ("个人条件", "职位原文")):
        return ""
    if _cli.gate_in_verdict(entry.get("rank_verdict") or "")[0] != "候选人明确排除":
        return ""
    if exclusion_errors(entry, candidate, detail or {}):
        return ""
    return evidence["个人条件"].strip()


def rank_errors(entry, detail=None):
    breakdown = entry.get("rank_breakdown") or {}
    if entry.get("status") != "ranked":
        return []
    if not isinstance(breakdown, dict):
        return ["评分明细须为对象"]
    errors = []
    if "deprioritized" in entry:
        errors.append("已评分岗位还留有待评时的降权标记")
    if "行业非必需证据" in breakdown:
        quote = breakdown.get("行业非必需证据")
        if (not scoring.industry_optional_of(breakdown) or not jd_store.has_body(detail)
                or jd_store.is_partial(detail) or quote not in detail["description"]):
            errors.append("行业非必需须由完整职位正文的逐字原文支持")
    for field in ("硬性条件", "硬门"):
        if field not in breakdown:
            continue
        decisions = breakdown[field]
        if not isinstance(decisions, dict):
            errors.append("硬性条件应按名称填写判定")
            continue
        for name, result in decisions.items():
            if not isinstance(name, str) or not (_cli.gate_of(name) or _cli.location_note(name, result)):
                errors.append(f"请核对硬性条件名称：{name}")
            if result not in ("PASS", "FLAG", "FLAG，非 FAIL", "FAIL", "未知", "不适用", "待确认",
                              "不过", "不过关", "不减分", "需留意", "需处理"):
                errors.append(f"请核对「{name}」的判定")
            if result in ("FAIL", "不过", "不过关") and entry.get("rank_score") is not None:
                errors.append("不满足硬性条件的岗位不能同时有综合分")
    if scoring.is_scoreless(entry):
        return errors
    if (_cli.strip_triage(entry.get("rank_verdict")) in ("强匹配", "值得投")
            and requirement_conflicts(entry, (detail or {}).get("description"))):
        errors.append("招聘卡片与职位正文的要求不一致；应以正文要求核对，冲突未确认前最高为可以考虑")
    if entry.get("eduLevel") in ("硕士", "博士"):
        gates = breakdown.get("硬性条件") or breakdown.get("硬门") or {}
        reviewed = isinstance(gates, dict) and any(
            _cli.gate_of(name) == "学历与院校" and value in ("PASS", "FLAG", "FAIL")
            for name, value in gates.items()
        )
        if not (reviewed or breakdown.get("学历待确认") or breakdown.get("学历已核")):
            errors.append("平台标为硕士或博士，请对照职位正文并记录学历核对结论")
    if scoring.is_triage(breakdown):
        if (_cli.strip_triage(entry.get("rank_verdict")) in _cli.VERDICTS[:3]
                and not jd_store.has_body(detail)):
            errors.append("「可以考虑」及以上的岗位须先保存职位正文"
                          "（python tools/jd_store.py --save <岗位ID> --apply）")
        for name in ("强度与公司性质", "发展与风险"):
            if breakdown.get(name) not in scoring.COARSE_LEVELS:
                errors.append(f"粗筛的「{name}」只能取 30、50、70、85")
    return errors


def prepare_rank(current, submitted, floor, expect, weights=None, detail=None):
    """只合并评分字段，保留平台字段与用户最新状态。"""
    if current.get("status") not in ("new", "ranked") or current.get("evaluated"):
        raise ValueError("岗位状态已改变或已有深评，请重新读取")
    if ((current.get("url"), current.get("title")) != (submitted.get("url"), submitted.get("title"))
            or submitted.get("status") != "ranked"):
        raise ValueError("提交记录与职位身份不符，或未标为已评分")
    if any(name not in submitted for name in RANK_FIELDS):
        raise ValueError("提交记录缺少必填评分字段")
    breakdown = submitted["rank_breakdown"]
    if not isinstance(breakdown, dict):
        raise ValueError("评分明细须为对象")
    job = dict(current, status="ranked")
    job.update({name: submitted[name] for name in RANK_FIELDS})
    job["rank_breakdown"] = breakdown = dict(breakdown)
    if submitted.get("deadline") is not None:
        job["deadline"] = submitted["deadline"]
    for field in ("rank_date", "deadline"):
        value = job.get(field)
        if field == "deadline" and value is None:
            continue
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except (ValueError, TypeError):
            raise ValueError(f"{field} 须为有效日期 YYYY-MM-DD") from None
    job.pop("deprioritized", None)
    verdict = str(job["rank_verdict"] or "")
    if verdict.startswith(("硬门", "不满足")):
        job["rank_score"] = None
    elif job["rank_score"] is None and _cli.strip_triage(verdict) == "跳过":
        pass  # 预筛结案没有综合分
    else:
        if "加分项命中数" in breakdown or verdict == "粗筛：待计算":
            if "加分项命中数" not in breakdown:
                raise ValueError("请填写加分项命中数，没有命中时填 0")
            professional, domain = breakdown.get("专业能力"), breakdown.get("业务领域")
            breakdown["技能与经验"] = scoring.skill_score(professional, domain, breakdown["加分项命中数"])
            breakdown["四维"] = f"专业能力{professional}×0.6+业务域{domain}×0.4"
        judged = (breakdown.get(name) for name in scoring.DIM_WEIGHTS if name != "薪资与职级")
        if not verdict or verdict.startswith("已下线"):
            raise ValueError("提交记录缺少粗筛结论或不是评分结果")
        if not all(type(value) in (int, float) and 0 <= value <= 100 for value in judged):
            raise ValueError("缺少有效的人工评分，分数须在 0 到 100 之间")
        if not scoring.is_triage(breakdown):
            raise ValueError("这里只写回粗筛，深评从评估文件写回")
        if floor is None or expect is None:
            raise ValueError("求职资料中的年包底线或期望区间无法读取")
        differences = requirement_conflicts(job, (detail or {}).get("description"))
        if differences:
            breakdown["条件差异"] = [{"项目": c["field"], "卡片": c["card"], "正文": c["body"]} for c in differences]
            if not scoring.review_ceiling_of(breakdown):
                breakdown["复核行动上限"] = "可以考虑"
                breakdown["复核依据"] = "卡片与职位正文要求不一致，以正文要求核对，待确认：" + "；".join(
                    f"{c['field']}，卡片「{c['card']}」、正文「{c['body']}」" for c in differences)
        dims, score, verdict = scoring.calculated_score(job, breakdown, floor, expect, coarse=True, weights=weights)
        breakdown.update(dims)
        note = scoring.pay_note(job, floor, expect)
        if note:
            breakdown["薪资口径"] = note
        else:
            breakdown.pop("薪资口径", None)
        job.update(rank_score=score, rank_verdict=f"粗筛：{verdict}")
    return job


def rank_summary(entries, today):
    """以每组最高分为基准，避免相邻分差链式扩展。未计分或过期的岗位单列。"""
    from export_web_data import action_label
    rows, excluded = [], []
    for key, entry in entries.items():
        deadline = entry.get("deadline")
        days = (date.fromisoformat(deadline) - today).days if deadline else None
        row = dict(id=key, score=entry["rank_score"], verdict=entry["rank_verdict"],
                   actionLabel=action_label(entry["rank_verdict"]), deadline=deadline, urgent=days is not None and 0 <= days <= 7)
        if days is not None and days < 0:
            row["expired"] = True
        if row.get("expired") or scoring.is_scoreless(entry):
            excluded.append(row)
        else:
            row["skill"] = entry["rank_breakdown"]["技能与经验"]
            professional = scoring.professional_of(entry["rank_breakdown"])
            if professional is not None:
                row["professional"] = professional
            rows.append(row)
    rows.sort(key=lambda row: -row["score"])
    ordered = []
    start = 0
    while start < len(rows):
        end = start + 1
        while end < len(rows) and rows[start]["score"] - rows[end]["score"] <= 5:
            end += 1
        ordered.extend(sorted(rows[start:end], key=lambda row: (-row["skill"], row["deadline"] or "9999-12-31")))
        start = end
    return {"scored": ordered, "excluded": excluded}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="待写入的本批 JSON，按 seen 或平铺结构保存")
    parser.add_argument("--summary", action="store_true", help="按本批评分输出排序和截止日期提示")
    parser.add_argument("--keys", nargs="+", help="本批写入的岗位 ID")
    parser.add_argument("--user", default="", help=_cli.HELP_USER)
    parser.add_argument("--apply", action="store_true", help="规范化并写回本批粗筛结果，须同时指定 --input")
    args = parser.parse_args(argv)
    user = _cli.pick_user(args.user, root=ROOT)
    if not args.keys:
        parser.error("请用 --keys 指定本批岗位 ID")
    if args.summary and args.input is None:
        parser.error("--summary 需要 --input")
    if args.apply and args.input is None:
        parser.error("--apply 需要 --input")
    base = ROOT / "users" / user
    path = base / "job_scraper/seen_jobs.json"
    seen = _cli.seen_of(_cli.read_json(args.input or path))
    candidate = (base / "profile/candidate.md").read_text(encoding="utf-8")
    weights, note = scoring.profile_weights(candidate)
    if note:
        print(note, file=sys.stderr)
    errors = []
    updates = {}
    if args.input:
        store, stamp = _cli.load_json_stamped(path)
        live = _cli.seen_of(store)
        decisions = _cli.load_user_state(path, strict=True)
        floor = salary_profile.annual_floor(user, ROOT)
        expect = salary_profile.annual_expect(user, ROOT)
    for key in args.keys:
        entry = seen.get(key)
        if not isinstance(entry, dict):
            errors.append(f"{key}：岗位不存在")
            continue
        if args.input:
            current = live.get(key)
            if not isinstance(current, dict) or _cli.decided_status(current, decisions.get(key)) not in ("new", "ranked"):
                errors.append(f"{key}：岗位已移走或已标为不投、下线，请重新读取")
                continue
            try:
                detail = jd_store.load(user, current.get("url") or "", current.get("title") or "") or {}
                entry = prepare_rank(current, entry, floor, expect, weights=weights, detail=detail)
                if note:
                    entry["rank_breakdown"]["权重说明"] = note
                else:
                    entry["rank_breakdown"].pop("权重说明", None)
            except ValueError as exc:
                errors.append(f"{key}：{exc}")
                continue
            updates[key] = entry
        detail = jd_store.load(user, entry.get("url") or "", entry.get("title") or "") or {}
        errors.extend(f"{key}：{reason}" for reason in
                      exclusion_errors(entry, candidate, detail) + rank_errors(entry, detail))
    if errors:
        print("\n".join(errors))
        return 1
    if args.apply:
        live.update(updates)
        _cli.atomic_write(path, json.dumps(store, ensure_ascii=False, indent=1), expect=stamp)
    if args.summary:
        print(json.dumps(rank_summary(updates, date.today()), ensure_ascii=False))
    elif args.apply:
        print(f"已校验并写回 {len(updates)} 个岗位")
    else:
        print("本批评分校验通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli.run_cli(main))
