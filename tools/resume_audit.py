"""只读检查主简历。--save 从标准输入接收审阅意见，只新增报告。"""
import argparse
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import _cli
import applied_jds
import doctor
import verify_pdf

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ("必须改", "建议改", "只是提醒", "没查的")
APPLIED = ("投递覆盖", "简历可以怎么改", "还需要补哪些能力", "没查的")


def coverage(sources, readings):
    """正文是否足以引用由审阅者判断，去重和计数由来源决定。"""
    if not isinstance(readings, list) or len(readings) != len(sources):
        raise ValueError("请按投递顺序标明每条记录的阅读情况")
    jobs = {}
    missing = 0
    for row, quality in zip(sources, readings):
        if quality == "missing":
            missing += 1
            continue
        if quality not in ("full", "partial") or not (row["posting"] or row["detail"]):
            raise ValueError("请核对岗位正文来源")
        if quality == "full" and row["partial"] and not row["posting"]:
            raise ValueError("只有节选的详情不能记为完整正文")
        key = _cli.stable_id(row["url"], row["title"]) if row["url"] else row["posting"]
        jobs[key] = jobs.get(key, False) or quality == "full"
    if not jobs:
        raise ValueError("没有可用正文，无法生成岗位对照报告")
    return (f"共 {len(sources)} 条投递，读到 {len(jobs)} 个不同岗位的正文，"
            f"其中 {sum(not full for full in jobs.values())} 个仅有节选。"
            f"缺正文或无法对应的记录有 {missing} 条。")


def page_count(source):
    with tempfile.TemporaryDirectory() as tmp:
        pdf = Path(tmp) / "check.pdf"
        try:
            subprocess.run(["typst", "compile", str(source), str(pdf)], check=True,
                           timeout=60, capture_output=True)
            return verify_pdf.count_pages(pdf), None
        except FileNotFoundError:
            return None, "没有安装 Typst"
        except subprocess.CalledProcessError:
            return None, "Typst 编译失败"
        except subprocess.TimeoutExpired:
            return None, "编译超时"
        except verify_pdf.VerificationError as exc:
            return None, str(exc)


def inspect(base, applied=False):
    source = base / "resume/main.typ"
    profile = base / "profile/candidate.md"
    for path in (source, profile):
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"请核对 {path.name}，缺失时跑 /job-setup")
    if not applied:
        missing = doctor.profile_gaps(base, "apply")["block"]
        if missing:
            raise ValueError("请先跑 /job-setup 补齐" + "、".join(missing))
    text = source.read_text(encoding="utf-8-sig")
    markers = list(re.finditer(r"(?m)^[ \t]*#show\s*:\s*resume\.with\s*\(", text))
    if len(markers) != 1:
        raise ValueError("无法唯一定位简历正文，请人工核对模板和正文分界")
    start = markers[0].start()
    framework = (ROOT / "workflows/reference/05-cv-templates.md").read_bytes()
    version = hashlib.sha256(framework).hexdigest()[:12]
    stamp = source.stat().st_mtime_ns
    digest = hashlib.sha256(text.encode())
    digest.update(profile.read_bytes())
    digest.update(f"{base.name}/{stamp}/{version}/{applied}".encode())
    pages, error = (None, None) if applied else page_count(source)
    sources = applied_jds.sources_for_directory(base) if applied else []
    digest.update(json.dumps(sources, sort_keys=True).encode())
    return dict(sources=sources, token=digest.hexdigest(), modified=datetime.fromtimestamp(stamp / 1e9).isoformat(),
                framework=version, pages=pages, page_error=error,
                extras=sorted(p.name for p in source.parent.glob("*.typ")
                              if p != source and p.name != "template.typ" and p.is_file()),
                first_line=text.count("\n", 0, start) + 1, body=text[start:])


def save(base, applied, payload):
    if not isinstance(payload, dict) or not payload.get("token"):
        raise ValueError("缺少本次审核的版本")
    info = inspect(base, applied)
    if info["token"] != payload["token"]:
        raise ValueError("审核材料已变化，请重新核对")
    headings = APPLIED if applied else AUDIT
    if payload.keys() - set(headings) - {"token"}:
        raise ValueError("请核对报告栏目")
    sections = {}
    for key in headings:
        if key == "投递覆盖":
            sections[key] = [coverage(info["sources"], payload.get(key))]
            continue
        values = payload.get(key, [])
        if not isinstance(values, list) or not all(isinstance(v, str) and v.strip() for v in values):
            raise ValueError(f"请为「{key}」提供非空文字组成的列表")
        sections[key] = [v.strip() for v in values]
    title = "已投岗位与简历" if applied else "简历审核"
    parts = [f"# {title} · {base.name}", f"主简历修改时间 {info['modified']} · 模板规则版本 {info['framework']}"]
    if not applied:
        parts.append(f"页数 {info['pages'] or '未核实'}")
        if not sections["必须改"]:
            parts.append("本次没有发现必须修改的内容。仅凭简历无法判断投递后没有回复的原因，还需结合选岗和渠道。")
        if info["page_error"]:
            sections["没查的"].append("页数未核实，" + info["page_error"])
    sections["没查的"].extend(f"{name} 未审核" for name in info["extras"])
    for key, items in sections.items():
        if items:
            parts.extend(["## " + key, "\n".join("- " + v.replace("\n", "\n  ") for v in items)])
    folder = base / "reports"
    if folder.resolve() != folder:
        raise ValueError("报告目录不能指向其他位置")
    folder.mkdir(exist_ok=True)
    stem = f"resume-{'applied' if applied else 'audit'}-{date.today().isoformat()}"
    path = folder / (stem + ".md")
    with _cli.file_lock(path):
        n = 1
        target = path
        while target.exists() or target.is_symlink():
            n += 1
            target = folder / f"{stem}-{n}.md"
        _cli.atomic_write(target, "\n\n".join(parts) + "\n")
    return target.relative_to(base).as_posix()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user", help=_cli.HELP_USER)
    parser.add_argument("--applied", action="store_true")
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args(argv)
    user = _cli.pick_user(args.user or "", root=ROOT)
    base = ROOT / "users" / user
    try:
        if args.save:
            print(save(base, args.applied, json.load(sys.stdin)))
        else:
            print(json.dumps(inspect(base, args.applied), ensure_ascii=False))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli.run_cli(main))
