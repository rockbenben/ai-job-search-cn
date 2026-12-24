"""检查共享参考文档是否仍能找到规则实现和行为测试。"""
import argparse
import ast
from pathlib import Path
import re
import sys

import lint_agent_docs

ROOT = Path(__file__).resolve().parents[1]
# 文件名、实现入口与对应的回归套件。工具文件名也必须出现在指引中。
RULES = {
    "03-writing-style": ("check_outreach.problems_in", "writing_rules"),
    "04-job-evaluation": ("scoring.calculated_score", "evaluation_rules"),
    "05-cv-templates": ("verify_pdf.verify_pdf", "cv_guard"),
    "06-outreach-templates": ("check_outreach.problems_in", "outreach_rules"),
    "07-interview-prep": ("interview.render_round", "interview_rules"),
    "cdp-portals": ("browser_results.verified_search", "portal_rules"),
    "portal-detail-evidence": ("review_links.extract_page_fields", "review_links"),
    "search-queries": ("query_yield.search_plan", "search_plan"),
}


# 仅检查读取共享资料的测试，区分供解析的字段与对历史说明逐字匹配的断言。
_HISTORY = re.compile(r"20\d\d-\d\d-\d\d|\d+\s*(?:份|个岗|个 FAIL)|实测|旧规格|第一版|当时|这一节原来|只改一处的后果")


def prose_assertions(source):
    tree = ast.parse(source)
    docs = set()

    def references_doc(expr):
        for node in ast.walk(expr):
            if isinstance(node, ast.Name) and node.id in docs:
                return True
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if any(node.value.endswith(stem + ".md") for stem in RULES):
                    return True
        return False

    for statement in tree.body:
        if isinstance(statement, ast.Assign) and references_doc(statement.value):
            docs.update(t.id for t in statement.targets if isinstance(t, ast.Name))
    bad = []
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
            continue
        op = call.func.attr
        if op not in {"assertIn", "assertRegex", "assertEqual"} or len(call.args) < 2:
            continue
        literal, subject = call.args[:2]
        if op == "assertRegex" or (op == "assertEqual" and not isinstance(literal, ast.Constant)):
            literal, subject = subject, literal
        if not isinstance(literal, ast.Constant) or not isinstance(literal.value, str):
            continue
        if not references_doc(subject):
            continue
        if _HISTORY.search(literal.value):
            bad.append(call.lineno)
    return bad


def check(root, *, wiring=True):
    errors = []
    for test in sorted((root / "tests").glob("test_*.py")):
        source = test.read_text(encoding="utf-8-sig")
        if any(stem + ".md" in source for stem in RULES):
            for line in prose_assertions(source):
                errors.append(f"{test.name}:{line} 请用行为样本替代参考文档的历史文案断言")
    folder = root / "workflows/reference"
    for path in sorted(folder.glob("*.md")):
        if path.stem not in RULES:
            errors.append(f"{path.name} 尚未登记规则及测试")
    for stem, (target, suite) in RULES.items():
        doc = folder / (stem + ".md")
        module, function = target.split(".")
        tool = root / "tools" / (module + ".py")
        test = root / "tests" / ("test_" + suite + ".py")
        for path in (doc, tool, test):
            if not path.is_file():
                errors.append(f"缺少 {path.relative_to(root)}")
        for path, name in ((tool, function), (test, None)):
            if not path.is_file():
                continue
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            if not any(isinstance(n, ast.FunctionDef) and
                       (n.name == name if name else n.name.startswith("test_")) for n in ast.walk(tree)):
                errors.append(f"{path.name} 缺少 {name or '行为测试'}")
        if not doc.is_file():
            continue
        text = doc.read_text(encoding="utf-8-sig")
        errors.extend(lint_agent_docs.check_text(root, doc, text))
        if not text.startswith("# ") or not re.search(r"^## .+", text, re.M):
            errors.append(f"{doc.name} 缺少标题或章节")
        if wiring and f"tools/{tool.name}" not in text:
            errors.append(f"{doc.name} 未指向 tools/{tool.name}")
    return errors


def main(argv=None):
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    errors = check(ROOT)
    for problem in errors:
        print(problem, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
