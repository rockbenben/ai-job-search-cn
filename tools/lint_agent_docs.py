"""检查工作流的本地依赖、内容重复和自动化门禁是否齐全。"""
import argparse
import ast
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
# 工作流 → 实现与负责验证行为的测试模块
GATES = {
    "expand": ("profile_expand", "profile_expand"),
    "html-report": ("application_report", "application_report"),
    "add-template": ("template_registry", "template_registry"),
    "notion-sync": ("notion_sync", "notion_sync_plan"),
    "reset": ("reset_plan", "reset_plan"),
    "user": ("user_inventory", "user_inventory"),
    "refresh": ("resume_refresh", "when_did_you_last_refresh_your_resume"),
    "dashboard": ("serve", "serve_path_containment"),
    "cv": ("verify_pdf", "verify_pdf"),
}


def check_text(root, path, text):
    errors = []
    code = False
    paragraphs = set()
    for n, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("~~~") or line.strip().startswith(chr(96) * 3):
            code = not code
        if not code and len(line.strip()) >= 100 and not line.startswith((">", "|")):
            key = " ".join(line.split())
            if key in paragraphs:
                errors.append(f"{path.name}:{n} 重复段落")
            paragraphs.add(key)
        for ref in re.findall(r"(?<![\w/.-])((?:tools/[\w-]+\.py|workflows/(?:reference/)?[\w-]+\.md))\b", line):
            if not (root / ref).is_file():
                errors.append(f"{path.name}:{n} 找不到 {ref}")
    if code:
        errors.append(f"{path.name} 代码围栏不完整")
    return errors


def check_wiring(root):
    errors = []
    for name, (module, _) in GATES.items():
        doc = root / "workflows" / f"job-{name}.md"
        if not doc.is_file():
            errors.append(f"缺少 {doc.name}")
            continue
        text = doc.read_text(encoding="utf-8-sig")
        if name == "cv":
            if "job-apply.md" not in text and "verify_pdf.py" not in text:
                errors.append(f"{name} 没有指向定制简历校验流程")
        elif f"tools/{module}.py" not in text:
            errors.append(f"{name} 未接入 {module}.py")
    return errors


def check(root):
    errors = []
    for path in sorted((root / "workflows").glob("job-*.md")):
        errors.extend(check_text(root, path, path.read_text(encoding="utf-8-sig")))
    for name, (module, test) in GATES.items():
        doc = root / "workflows" / f"job-{name}.md"
        tool = root / "tools" / f"{module}.py"
        suite = root / "tests" / f"test_{test}.py"
        for path in (doc, tool, suite):
            if not path.is_file():
                errors.append(f"缺少 {path.relative_to(root)}")
        if suite.is_file():
            tree = ast.parse(suite.read_text(encoding="utf-8-sig"))
            if not any(isinstance(n, ast.FunctionDef) and n.name.startswith("test_") for n in ast.walk(tree)):
                errors.append(f"{suite.name} 缺少测试用例")
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wiring", action="store_true", help="校验自动化命令接入")
    args = parser.parse_args(argv)
    errors = check(ROOT)
    if args.wiring:
        errors.extend(check_wiring(ROOT))
    for error in errors:
        print(error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
