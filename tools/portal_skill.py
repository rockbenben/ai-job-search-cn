"""列出共享平台、生成未启用的搜索技能或核对浏览器渠道登记。"""
import argparse
import json
from pathlib import Path
import re
import shutil
import tempfile
from urllib.parse import urlsplit

import _cli

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = Path(__file__).parent / "portal_template"


def inventory(root):
    for cli in sorted((root / ".agents/skills").glob("*/cli/src/cli.ts")):
        folder = cli.parents[2]
        doc = folder / "SKILL.md"
        if not doc.is_file() or not cli.is_file() or folder.resolve() != folder:
            continue
        description = re.search(r"^description:[ \t]*([^\n]*(?:\n[ \t]+[^\n]+)*)",
                                doc.read_text(encoding="utf-8-sig"), re.M)
        ref = folder / "url-reference.md"
        urls = re.findall(r"https?://[A-Za-z0-9._-]+", ref.read_text(encoding="utf8")) if ref.is_file() else []
        yield {"name": folder.name, "description": description[1].strip() if description else "",
               "origins": sorted(set(urls))}


def domain(url):
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    if parsed.port == 0:
        raise ValueError("请核对平台网址端口")
    if (parsed.scheme not in ("http", "https") or parsed.username is not None
            or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z0-9-]+", host) or re.search(r"\s", url)):
        raise ValueError("请输入公开平台网址，不附带登录信息")
    return host.removeprefix("www.")


def scaffold(root, name, url, market, query):
    if not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*-search", name):
        raise ValueError("名称请用小写英文和数字，以 -search 结尾")
    host = domain(url)
    if any(not v.strip() or len(v.splitlines()) != 1 or v != v.strip() for v in (market, query)):
        raise ValueError("覆盖范围和测试词请各填一行")
    skills = root / ".agents/skills"
    dest = skills / name
    if skills.resolve() != skills or dest.exists() or dest.is_symlink():
        raise ValueError("技能名已存在或目录不安全")
    sample = skills / "liepin-search/cli"
    pkg = json.loads((sample / "package.json").read_text(encoding="utf8"))
    pkg.update(name=name[:-7] + "-cli", description=market, bin={name: "src/cli.ts"}, dependencies={})
    entry = f".agents/skills/{name}/cli/src/cli.ts"
    desc = json.dumps(f"{name} 职位搜索，覆盖{market}。找工作、搜职位、job search、find jobs。",
                      ensure_ascii=False)
    skill = f"""---
name: {name}
version: 1.0.0
description: {desc}
context: fork
enabled: false
allowed-tools: Bash(node {entry}:*), Bash(bun run {entry}:*)
---

# {name}

仅供个人求职使用。保持低频，不得商用或批量采集。

node {entry} --help

## Notes

待补充平台限制、地点和时间筛选的支持情况、真实示例及输出说明。
"""
    search = """import type { Query, Job } from "../helpers.ts"

export async function search(options: Query): Promise<Job[]> {
  throw Error("尚未接入搜索接口")
}
"""
    detail = """export async function detail(id: string): Promise<{description: string} | null> {
  throw Error("尚未接入详情接口")
}
"""
    with tempfile.TemporaryDirectory(dir=root / ".agents") as tmp:
        folder = Path(tmp) / name
        cli = folder / "cli"
        (cli / "src/commands").mkdir(parents=True)
        (cli / "tests").mkdir()
        for rel in ("tsconfig.json", "tests/helpers.ts"):
            shutil.copyfile(sample / rel, cli / rel)
        for file in ("cli.ts", "helpers.ts"):
            shutil.copyfile(TEMPLATES / (file + ".in"), cli / "src" / file)
        checks = (TEMPLATES / "search.test.ts.in").read_text(encoding="utf8")
        files = {
            folder / "SKILL.md": skill,
            folder / "url-reference.md": f"# 接口与字段\n\n平台 {urlsplit(url).scheme}://{urlsplit(url).netloc}\n",
            cli / "README.md": "# 开发\n\nnpm install 后执行 npm run typecheck 和 bun run test。\n",
            cli / "package.json": json.dumps(pkg, ensure_ascii=False, indent=2) + "\n",
            cli / "src/commands/search.ts": search,
            cli / "src/commands/detail.ts": detail,
            cli / "tests/search.test.ts": f"const TEST_QUERY = {json.dumps(query)}\nconst DOMAIN = {json.dumps(host)}\n" + checks,
        }
        for path, content in files.items():
            _cli.atomic_write(path, content)
        folder.rename(dest)
    return {"skill": name, "enabled": False}


def browser_gaps(root, name, url):
    import query_yield

    host = domain(url)
    ref = root / "workflows/reference"
    gaps = []
    if not _cli.PORTAL_DISPLAY.get(name):
        gaps.append("PORTAL_DISPLAY")
    if (host, name) not in _cli.PORTAL_HOSTS:
        gaps.append("PORTAL_HOSTS")
    if name not in query_yield.PORTALS:
        gaps.append("PORTALS")
    for suffix in ("-browser", "-cdp"):
        if not any(k.endswith(suffix) and v == name for k, v in query_yield.PORTAL_ALIAS.items()):
            gaps.append("PORTAL_ALIAS " + suffix)
    # 别名缺显示名时面板模块本身无法导入。先报出缺项。
    if set(query_yield.PORTAL_ALIAS.values()) - _cli.PORTAL_DISPLAY.keys():
        return gaps + ["PORTAL_ALIAS 中有未登记的显示名"]
    from export_web_data import PORTAL_FACTS
    facts = PORTAL_FACTS.get(name, {})
    if not (facts.get("how") and facts.get("note") and
            all(isinstance(facts.get(k), bool) for k in ("needsLogin", "jd"))):
        gaps.append("PORTAL_FACTS")
    for file, prefix in (("cdp-portals.md", r"https?://"), ("search-queries.md", "site:")):
        text = (ref / file).read_text(encoding="utf8")
        if not re.search(prefix + r"(?:[\w-]+\.)*" + re.escape(host) + r"(?![\w.-])", text, re.I):
            gaps.append(file)
    return gaps


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--list", action="store_true")
    mode.add_argument("--new", nargs=4, metavar=("NAME", "URL", "MARKET", "QUERY"))
    mode.add_argument("--browser", nargs=2, metavar=("NAME", "URL"))
    args = ap.parse_args(argv)
    try:
        if args.list:
            result = list(inventory(ROOT))
        elif args.new:
            result = scaffold(ROOT, *args.new)
        else:
            result = browser_gaps(ROOT, *args.browser)
        print(json.dumps(result, ensure_ascii=False))
        return int(bool(args.browser and result))
    except (OSError, ValueError) as exc:
        ap.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
