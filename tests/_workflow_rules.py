"""Resolve workflow references by local rule inputs and outputs, independent of headings."""
import re


def sections(text, level=2):
    """Only consider sibling sections, never a bag of words from the whole file."""
    return re.split(rf"(?m)^#{{{level}}}[ \t]+[^\n]*\n", text)[1:]


def includes(body, *patterns):
    return all(re.search(pattern, body) for pattern in patterns)


# Ordered rules must remain within the startup budget. Each signature identifies
# a distinct section by its contents, including the referenced executable inputs.
AGENT_RULES = {
    "profile": ("profile/candidate.md", "profile/behavioral.md", "profile/hr-answers.md"),
    "users": (r"\.active_user", "users/<活动用户>", "templates/active-cv.md", "job_search_tracker.csv"),
    "writers": ("profile.example/candidate.md", "/job-expand", "/job-rank", "/job-setup", "日期", "来源"),
    "stages": ("STAGE_NEEDS", "block", "warn", "/job-setup"),
    "privacy": ("不可信", "用户.{0,8}确认", "禁止|不得|绝不", "上传|发送"),
    "startup": (r"python\s+tools/doctor\.py", "/job-setup", "/job-user"),
    "wording": ("硬性条件", "投递记录", "plain\\(", "未解释|解释|说明"),
    "guidance": ("<Cmd>", "JOBS_CODE_TOOL", r"\$job-auto", "/job-auto", "完整|可执行|直接执行"),
    "daily": (r"(?m)^/job-setup\b", r"(?m)^/job-auto\b", r"(?m)^/job-outcome\b"),
    "routing": ("workflows/INDEX.md", "/job-rank --auto", "/job-outcome followup", "tools/serve.py"),
    "capabilities": ("pdftotext", "UTF-8", "CDP", "Gmail", "Notion"),
    "entries": ("tools/gen_entries.py", "tools/_entries.py", "tools/lint_skills.py"),
}


def identify(body):
    matches = [key for key, terms in AGENT_RULES.items() if includes(body, *terms)]
    return matches[0] if len(matches) == 1 else None


def rule(text, key):
    body, = [s for s in sections(text) if identify(s) == key]
    return body


def daily_diagram(text):
    blocks = re.findall(r"(?ms)^\x60{3}[^\n]*\n(.*?)^\x60{3}", text)
    diagram, = [s for s in blocks if re.search(r"(?m)^/job-setup\b", s)]
    return diagram


def manual_delivery(text):
    return (bool(re.search(r"(?:自己|本人|用户|手动|由你|自行)[^。\n]{0,28}(?:发|投)", text))
            and not re.search(r"(?:默认|自动流程)[^。，\n]{0,12}(?:自动投递|自动发送|代投)", text))
