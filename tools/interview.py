"""只读查找面试材料。可从标准输入保存准备包或追加一轮模拟面试。"""
import argparse
from datetime import date, datetime
import json
from pathlib import Path
import re
import sys

import _cli
import followups

ROOT = Path(__file__).resolve().parents[1]


def context(base, company=None, role=None):
    today = date.today()
    rows = followups.records(base / "job_search_tracker.csv", today, company, role)
    if not company:
        rows = [r for r in rows if r["status"].strip().lower() in ("interview", "offer", "applied")]
    if not rows:
        return []
    apps = base / "documents/applications"
    by_url = followups.archive_index(apps)
    resume = base / "resume"
    pdfs = sorted(p.name for p in resume.glob("*.pdf") if p.is_file())
    for row in rows:
        key = _cli.norm_url(row["source"]).split("#", 1)[0]
        folders = row["archives"] = by_url.get(key, [])
        row["anonymous"] = _cli.is_anonymous_employer(row["company"])
        row["resume"] = None
        row["pdfs"] = pdfs
        row["changed_since_application"] = None
        if len(folders) > 1:
            continue
        if folders and (apps / folders[0] / "resume.pdf").is_file():
            row["resume"] = f"documents/applications/{folders[0]}/resume.pdf"
            continue
        if pdfs == ["main.pdf"]:
            row["resume"] = "resume/main.pdf"
        sent = followups.parse_date(row["date"])
        modified = [datetime.fromtimestamp(p.stat().st_mtime).date()
                    for p in (resume / "main.typ", resume / "main.pdf") if p.is_file()]
        if sent and modified:
            row["changed_since_application"] = max(modified) > sent
    return rows


def field(value, *, line=False):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("阶段、场景、问题、回答和反馈都需填写")
    if line and len(value.splitlines()) != 1:
        raise ValueError("标题和场景须为单行")
    if "\r" in value.replace("\r\n", ""):
        raise ValueError("请使用标准换行符")
    if re.search(r"^#{2,3}\s|\*\*(答|反馈)\*\*[：:]", value, re.M):
        raise ValueError("内容与问答格式冲突，请检查标题或答题标记")
    return value.strip()


def archive_path(base, folder, name):
    if not _cli.valid_user_name(folder) or folder != folder.strip():
        raise ValueError("请指定归档目录名")
    path = base / "documents/applications" / folder / name
    if path.resolve() != path or not path.parent.is_dir():
        raise ValueError("请先确认当前用户的投递归档")
    return path


def save_prep(base, folder, number, text):
    if type(number) is not int or number < 1 or not text.strip():
        raise ValueError("请提供正整数关次和准备包正文")
    path = archive_path(base, folder, f"interview_prep_{number}.md")
    with _cli.file_lock(path):
        if path.exists():
            raise ValueError("这一关已有准备包，请先核对原文件")
        _cli.atomic_write(path, text)
    return path.name


def render_round(data):
    stage = field(data["stage"], line=True)
    ordinal = r"[\d一二三四五六七八九十]+"
    if (re.search(rf"[·•]|第\s*{ordinal}\s*[轮关]", stage)
            or re.fullmatch(rf"第?\s*{ordinal}\s*面", stage)
            or followups.parse_date(stage)):
        raise ValueError("阶段不能包含轮次或分隔符")
    scene = field(data["scene"], line=True)
    if not isinstance(data["qa"], list) or not data["qa"]:
        raise ValueError("至少需要一组问答")
    parts = [f"- 场景：{scene}"]
    for i, pair in enumerate(data["qa"], 1):
        parts.extend([f"### Q{i} {field(pair['q'], line=True)}", f"**答**：{field(pair['a'])}"])
        feedback = field(pair["feedback"])
        if "star" in pair:
            star = pair["star"]
            if not isinstance(star, dict) or set(star) != set("STAR"):
                raise ValueError("案例需分别提供情境、任务、行动、结果")
            details = "；".join(label + "：" + field(star[k], line=True)
                                for k, label in zip("STAR", ("情境", "任务", "行动", "结果")))
            feedback += "\n" + details
        parts.append(f"**反馈**：{feedback}")
    return stage, parts


def append_round(base, folder, data):
    path = archive_path(base, folder, "interview_log.md")
    stage, parts = render_round(data)
    with _cli.file_lock(path):
        old = path.read_bytes().decode("utf-8") if path.exists() else ""
        nums = re.findall(r"^##\s+第\s*(\d+)\s*轮", old.lstrip("\ufeff"), re.M)
        n = max(map(int, nums), default=0) + 1
        parts.insert(0, f"## 第 {n} 轮 · {date.today().isoformat()} · {stage}")
        sep = "\r\n" if "\r\n" in old else "\n"
        text = "\n\n".join(parts).replace("\r\n", "\n").replace("\n", sep)
        _cli.atomic_write(path, old + (sep * 2 if old else "") + text + sep, newline="")
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--company")
    ap.add_argument("--role")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--prep", metavar="DIR", help="在已有投递归档下保存准备包")
    ap.add_argument("--round", type=int, help="准备包对应的面试关次")
    mode.add_argument("--append", metavar="DIR", help="已有投递归档的目录名")
    ap.add_argument("--user", help=_cli.HELP_USER)
    args = ap.parse_args(argv)
    user = _cli.pick_user(args.user or "", root=ROOT)
    base = ROOT / "users" / user
    if args.role and not args.company:
        ap.error("指定岗位时请同时指定公司")
    try:
        if (args.prep is None) != (args.round is None):
            ap.error("--prep 与 --round 需要一起使用")
        if args.append is not None or args.prep is not None:
            if args.company or args.role:
                ap.error("写入时只使用已确认的归档目录名")
            if args.prep is not None:
                result = {"file": save_prep(base, args.prep, args.round, sys.stdin.read())}
            else:
                result = {"round": append_round(base, args.append, json.load(sys.stdin))}
        else:
            result = context(base, args.company, args.role)
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        ap.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli.run_cli(main))
