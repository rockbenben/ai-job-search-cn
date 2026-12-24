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


def batch_prompt(rank):
    block = section(rank, "代理", "岗位名", "公司", "链接", "提示", "硬门", "年限")
    if not re.search(r"代理.{0,40}提示|提示.{0,40}代理", block):
        raise AssertionError("The scoring inputs must be supplied to the worker")
    return block
