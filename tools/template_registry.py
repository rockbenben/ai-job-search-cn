"""只读核对模板库、生成清单或检查激活条件。"""
import argparse
import json
from pathlib import Path
import re
import shutil
import sys

import _cli
import template_usage
import verify_pdf

ROOT = Path(__file__).resolve().parents[1]
KINDS = {"cv": "简历", "cover_letters": "求职信"}
ENGINES = {"typst": "typ", "xelatex": "tex", "lualatex": "tex"}


def location(root, kind, name):
    if (kind not in KINDS or name.casefold() == "default" or not _cli.valid_user_name(name)
            or not re.fullmatch(r"[\w]+(?:-[\w]+)*", name)):
        raise ValueError("请使用小写字母、数字和连字符，并指定模板类型")
    path = root / "templates" / kind / name
    if path.resolve() != path:
        raise ValueError("模板目录不能指向其他位置")
    return path


def manifest(kind, name, data):
    if not isinstance(data, dict):
        raise ValueError("清单必须是 JSON 对象")
    engine = data.get("engine", "typst")
    pages = data.get("pages", 2 if kind == "cv" else 1)
    if engine not in ENGINES or type(pages) is not int or pages < 1:
        raise ValueError("请核对排版引擎和页数上限")
    for field in ("fonts", "rules", "packages", "pitfalls"):
        value = data.get(field, "无" if field in ("packages", "pitfalls") else "")
        if not isinstance(value, str) or not value.strip() or len(value.splitlines()) != 1:
            raise ValueError(f"请核对 {field}")
    command = ("typst compile <file>.typ <file>.pdf" if engine == "typst" else
               f"{engine} -interaction=nonstopmode -no-shell-escape <file>.tex")
    fields = {"类型": KINDS[kind], "排版引擎": engine, "页数上限": f"{pages} 页",
              "字体": data["fonts"], "文档类与宏包": data.get("packages", "标准")}
    metadata = "\n".join(f"- **{key}：** {value}" for key, value in fields.items())
    return f"""# 模板：{name}

{metadata}

## 编译命令

    {command}

## 排版规则

{data['rules']}

## 已知的坑

{data.get('pitfalls', '无')}
"""


def validate(root, kind, name, pdf=None):
    folder = location(root, kind, name)
    doc = folder / "TEMPLATE.md"
    if doc.resolve() != doc or not doc.is_file():
        raise ValueError("找不到模板清单")
    text = doc.read_text(encoding="utf-8-sig")
    fields = {}
    for key in ("类型", "排版引擎", "页数上限", "字体"):
        matches = re.findall(r"^-[ \t]*\*\*" + key + r"[：:]\*\*[ \t]*(.+)$", text, re.M)
        if len(matches) != 1 or not matches[0].strip():
            raise ValueError("请核对模板清单中的" + key)
        fields[key] = matches[0].strip()
    engine = fields["排版引擎"]
    limit = re.fullmatch(r"([1-9]\d*)\s*页", fields["页数上限"])
    if engine not in ENGINES or fields["类型"] != KINDS[kind] or not limit:
        raise ValueError("引擎、类型或页数不正确")
    source = folder / ("template." + ENGINES[engine])
    if not source.is_file() or source.resolve() != source or not source.stat().st_size:
        raise ValueError("找不到模板骨架")
    if not shutil.which(engine):
        raise ValueError("缺少排版引擎 " + engine)
    pages = int(limit[1])
    if pdf is not None and not 1 <= verify_pdf.count_pages(pdf) <= pages:
        raise ValueError("试编译页数超过模板规定")
    return dict(name=name, kind=kind, engine=engine, pages=pages, fonts=fields["字体"],
                source=source.relative_to(root).as_posix())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--user", help=_cli.HELP_USER)
    ap.add_argument("--type", choices=KINDS)
    ap.add_argument("--name")
    ap.add_argument("--pdf", type=Path, help="试编译产物")
    ap.add_argument("--manifest", action="store_true", help="从标准输入生成清单草稿")
    args = ap.parse_args(argv)
    user = _cli.pick_user(args.user or "", root=ROOT)
    try:
        if not args.name:
            if args.manifest or args.pdf:
                ap.error("请指定模板名")
            for (kind, name), path in template_usage.registered().items():
                if args.type and kind != args.type:
                    continue
                try:
                    print(json.dumps(validate(ROOT, kind, name), ensure_ascii=False))
                except ValueError as exc:
                    print(kind, name, exc)
            return 0
        folder = location(ROOT, args.type, args.name)
        if args.manifest:
            if folder.exists() or template_usage.usage().get((args.type, args.name)):
                ap.error("同名模板已存在或正在使用，请另选名字")
            print(manifest(args.type, args.name, json.load(sys.stdin)))
        else:
            result = validate(ROOT, args.type, args.name, args.pdf)
            pointer = next(k for k, v in template_usage.ACTIVE_FILES.items() if v == args.type)
            result["pointer"] = "templates/" + pointer
            result["current"] = template_usage.active_template(ROOT / "users" / user, pointer)
            print(json.dumps(result, ensure_ascii=False))
    except (ValueError, KeyError, TypeError, OSError, verify_pdf.VerificationError) as exc:
        ap.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli.run_cli(main))
