import re

# 用章节内实际消费的路径或命令识别读者。章节标题和链接显示名可以变。
SECTIONS = {
    "profile.example/candidate.md": "docs/why/profile-guards.md",
    "STAGE_NEEDS": "docs/why/profile-guards.md",
    "plain()": "docs/why/wording.md",
    "/job-setup --section": "docs/why/guidance.md",
    "/job-interview": "docs/why/spine.md",
    "workflows/reference/": "workflows/INDEX.md",
    "/job-outcome followup": "docs/why/followup.md",
    "pdftotext": "workflows/reference/cdp-portals.md",
    "check_links.py": "docs/why/link-check.md",
    "seen_jobs.json": "docs/why/parallel-dispatch.md",
    "portal_budget.py": "docs/why/browser-gate.md",
    "gen_entries.py": "docs/tool-entries.md",
}


def sections(text):
    text = re.sub(r"(?ms)^```.*?^```[^\n]*", "", text)
    return re.split(r"(?m)^#{2,3}[ \t]+", text)


def destinations(body):
    return {code or link for code, link in re.findall(
        r"`((?:docs|workflows)/[^`\s]+\.md)`|\]\(((?:docs|workflows)/[^)\s]+\.md)\)", body)}
