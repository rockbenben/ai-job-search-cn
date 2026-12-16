"""只读枚举经历材料，校验已确认条目并生成待追加内容。"""
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import sys

import _cli
import doctor
from setup_user import inventory

ROOT = Path(__file__).resolve().parents[1]
GROUPS = {"主力能力": "技能", "次要能力": "技能", "领域知识": "技能", "工作方法": "技能",
          "工具": "工具", "证照类": "执业资格与证照", "项目": "作品与项目的分层"}
DISCLOSURE = ("能点名", "只能脱敏", "完全不能提")


def sources(base):
    docs = base / "documents"
    groups = inventory(docs)
    unique = {}
    for kind in ("cv", "linkedin", "diplomas", "references"):
        for rel in groups.get(kind, {}).get("files", []):
            path = docs / rel
            if path.name.startswith(".") or path.name == "README.md":
                continue
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(65536), b""):
                    digest.update(chunk)
            unique.setdefault(digest.digest(), []).append(rel)
    return list(unique.values())


def line(value):
    if not isinstance(value, str) or not value.strip() or len(value.splitlines()) != 1 or "|" in value:
        raise ValueError("每项需为单行文字，不能含表格分隔符")
    return value.strip()


def prepare(base, items, today):
    if not isinstance(items, list):
        raise ValueError("需要条目列表")
    changes, seen = [], set()
    for item in items:
        if not isinstance(item, dict) or item.get("confirmed") is not True:
            raise ValueError("条目未经确认")
        group, source, text = (line(item[k]) for k in ("group", "source", "text"))
        behavior = group == "协作与行为"
        file = "behavioral.md" if behavior else "candidate.md"
        section = line(item["section"]) if behavior else GROUPS[group]
        target = base / "profile" / file
        if target.resolve() != target or not target.is_file():
            raise ValueError(f"请先跑 /job-setup 核对 {file}")
        if behavior and doctor.still_template(base, file):
            raise ValueError("行为资料仍有占位符，请只在总结里列出推断")
        for path in (ROOT / "profile.example" / file, target):
            body = path.read_text(encoding="utf-8-sig")
            if len(re.findall(r"^#{2,3}[ \t]+" + re.escape(section) + r"[ \t]*$", body, re.M)) != 1:
                raise ValueError(f"请核对小节 {section}")
        key = section, re.sub(r"\s+", "", text).casefold()
        if key in seen:
            raise ValueError("同一小节出现重复条目")
        seen.add(key)
        stamp = f"{today.isoformat()} /job-expand · {source}"
        if group == "项目":
            mode = line(item["disclosure"])
            if mode not in DISCLOSURE:
                raise ValueError("项目缺少有效的可披露口径")
            track, start, claim = (line(item[k]) for k in ("track", "start", "claim"))
            content = f"| {track} | {start} | {text} | {claim}（{stamp}） | {mode} |"
        else:
            note = "推断，使用前确认 · " if behavior else ""
            content = f"- {text}（{note}{stamp}）"
        if content not in body.splitlines():
            changes.append(dict(file=file, section=section, content=content))
    return changes


def inspect_sources(base):
    profile = base / "profile/candidate.md"
    if profile.resolve() != profile or not profile.is_file():
        raise ValueError("请先跑 /job-setup")
    missing = doctor.profile_gaps(base, "rank")["block"]
    if missing:
        raise ValueError("请先跑 /job-setup 补齐" + "、".join(missing))
    return {"sources": sources(base),
            "has_links": bool(re.search(r"https?://", profile.read_text(encoding="utf-8-sig"), re.I))}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--user", help=_cli.HELP_USER)
    ap.add_argument("--prepare", action="store_true", help="从标准输入校验已确认的条目")
    args = ap.parse_args(argv)
    user = _cli.pick_user(args.user or "", root=ROOT)
    base = ROOT / "users" / user
    try:
        info = inspect_sources(base)
        data = prepare(base, json.load(sys.stdin), date.today()) if args.prepare else info
        print(json.dumps(data, ensure_ascii=False))
    except (ValueError, KeyError, OSError) as exc:
        ap.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli.run_cli(main))
