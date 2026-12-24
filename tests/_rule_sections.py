"""Locate individual rules by inputs and outputs, independent of headings."""
import re


def plain(text):
    return re.sub(r"\s+", " ", text.replace("**", "").replace("`", "")).strip()


def raw_section(text, *patterns, depth=4):
    blocks = re.split(r"(?m)^#{1," + str(depth) + r"}[ \t]+[^\n]*\n", text)
    matches = [body for body in blocks if all(re.search(p, plain(body)) for p in patterns)]
    if len(matches) != 1:
        raise AssertionError(f"Expected one section matching {patterns}, got {len(matches)}")
    return matches[0]


def section(text, *patterns, depth=4):
    return plain(raw_section(text, *patterns, depth=depth))


def questionnaire_id(text, *anchors):
    body = raw_section(text, *anchors, depth=3)
    heading = text[:text.index(body)].rstrip().splitlines()[-1]
    match = re.match(r"^###\s+Section\s+(\d+[a-z]?)\b", heading)
    if not match:
        raise AssertionError(f"Missing --section target for {anchors}")
    return match[1]


def exclusion_policy(rank):
    rule = section(rank, "profile/candidate.md", "明确排除", "明确的能力边界", "排除条目|逐项|按条目")
    return bool(re.search(r"资料.{0,6}(?:没有|缺少|未列).{0,10}不.{0,8}门", rule)
                and re.search(r"不.{0,6}硬门.{0,22}扣分", rule)
                and not re.search(r"资料.{0,5}(?:没有|未列).{0,10}(?:直接|一律)(?:淘汰|判 FAIL)", rule))


def search_questions(text):
    return raw_section(text, "--section search", "query_yield.py", "YOUR_SALARY_FLOOR", depth=3)


def setup_handoff(text):
    return raw_section(text, "profile/search-queries.md", "resume/main.typ", "/job-auto", depth=2)


def followup_parts(text):
    steps = re.split(r"(?m)^(?:\d+\.\s+|#{1,4}\s+)", text)
    draft, = [s for s in steps if "contact_person" in s and "followups.py" in s and "rejected" in s and "closed" in s]
    routing, = [s for s in steps if "agency_map" in s and "channel" in s and "send_hint" in s and "|" in s]
    if steps.index(draft) >= steps.index(routing):
        raise AssertionError("Choose questions before formatting the follow-up")
    return draft, routing


def followup_table(text):
    routes = followup_parts(text)[1]
    header, = re.finditer(r"(?m)^[ \t]*\|[^\n]+\|\s*\n[ \t]*\|[-: |]+\|", routes)
    return routes[header.start():]


def credential_source(text):
    rule = section(text, "中留服官网", "学历认证", "境外", depth=2)
    if not re.search(r"中留服官网.{0,6}(?:当期|最新|现行)公告.{0,8}(?:为准|优先)", rule):
        raise AssertionError("Certification timing must follow the current official notice")
    if not re.search(r"中留服官网[^。]*(?:别|禁止|不)[^。]*转述", rule):
        raise AssertionError("Do not quote a second-hand processing time")


def outreach_check(text):
    # 自检是对外话术模板内的私有字段，不能拿模板外的讲解顶替。
    template, = [s for s in re.findall(r"(?ms)^```[^\n]*\n(.*?)^```", text)
                 if "## 自检" in s and "resume.pdf" in s]
    return re.split(r"(?m)^##\s+自检[^\n]*\n", template)[1].split("\n## ", 1)[0]


def style_groups(text):
    # 逐项读取所有类别，不用检查器现有类别过滤新增的规则。
    blocks = re.split(r"(?m)^##\s+.*$", text)
    block, = [s for s in blocks if len(re.findall(r"(?m)^- \*\*[^*]+\*\*[：:]", s)) >= 4]
    groups = {}
    for key, body in re.findall(r"(?m)^- \*\*([^*]+)\*\*[：:]([^\n]+(?:\n[ \t]+[^\n]+)*)", block):
        if key in groups:
            raise AssertionError(f"Duplicate style category: {key}")
        words = re.sub(r"（[^）]*）", "", body.split("——")[0])
        groups[key] = {w.strip() for w in re.split(r"[、,/]", words) if w.strip()}
    return groups


def batch_prompt(rank):
    block = section(rank, "代理", "岗位名", "公司", "链接", "提示", "硬门", "年限")
    if not re.search(r"代理.{0,40}提示|提示.{0,40}代理", block):
        raise AssertionError("The scoring inputs must be supplied to the worker")
    return block
