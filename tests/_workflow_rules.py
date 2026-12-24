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


def _plain(text: str) -> str:
    """比对前先把标记剥掉。

    引的人和被引的人对**强调标记**的处理常常不一样：正本的标题写着
    `### 章节顺序按行业定**一次**，之后不再动`，引的人写「章节顺序按行业定一次」
    —— 那不是断链，是同一句话。反引号与「」同理。
    不剥的话这条守卫会报出一串假阳性，然后被整条关掉。
    """
    for ch in ("**", "`", "「", "」"):
        text = text.replace(ch, "")
    return text


# Existing references name a topic. Resolve each against the relevant section,
# not against a copy of the reference or an unrelated mention in the target.
_AGENT_TOPICS = {
    "users": r"(?:## )?活动用户与多用户",
    "writers": r"(?:往 candidate.md 里写东西：)?小节名以模板为准|一条规则只贴在一个写手身上(?:，另外两个照样会犯)?",
    "stages": r"资料没填完是分档的(?:，不是一个整体判断)?",
    "privacy": r"全局安全铁律",
    "startup": r"会话开始(?:：先跑自检)?",
    "wording": r"给用户看的措辞|未解释的英文码|内部词不要搬到台面上",
    "daily": r"一次跑到头(?:：只有三条命令)?",
    "entries": r"工具特化",
    "capabilities": r"能力对照表",
}

# Full matches prevent an invented section with a familiar prefix from resolving.
# The patterns on the right must all hold in ONE section of the named document.
_RULE_LINKS = {
    "AGENTS.md": (
        (r"每一处引导都要写出该敲的命令", "完整|可执行", "<Cmd>", "/job-rank"),
        (r"命令形式按当前工具给，只给一种", "JOBS_CODE_TOOL", r"\$job-auto", "一种|单一"),
        (r"一条引导对应一条命令", "一条.{0,8}一条|每次.{0,6}一个", "<Cmd>"),
        (r"等", "等", "下一步", "<Cmd>"),
        (r"取数渠道的顺位", r"1\..*公开.*API", r"2\..*浏览器", r"3\..*CDP", r"4\..*site:"),
        (r"浏览器不设任何自定的闸门", "portal_budget.py", "限流", "验证码", "权限"),
        (r"只有一处要人(?:：投出去那一下)?", "--submit", "--limit", "当次|本次", "默认.{0,30}(?:本人|用户|要人|手动)"),
        (r"跟进归用户，工具不催", "/job-outcome followup", "SHORTLIST_FLOOR", "不主动|自行|不催"),
        (r"命令怎么自动衔接(?:（谁接谁，断点在哪）)?", "/job-scrape", "/job-rank --auto", "/job-apply", "--submit"),
        (r"有一件事不必回命令行", "tools/serve.py", "/job-outcome", "撤销"),
        (r"唯一权威来源", "唯一.{0,5}(?:来源|正本)", "docs/tool-entries.md"),
    ),
    "job-auto.md": (
        (r"什么归机器，什么永远归人", "用户.{0,6}知道", "后果.{0,10}承担"),
        (r"归机器", "writeback --apply", "export_web_data", "prescreen"),
        (r"存档是事实源，工具不单边篡改", "冲突", "writeback", "拒收|拒绝|不.*改"),
        (r"补货", "/job-scrape --no-rank", "portals.json"),
        (r"单独看一个仍然可以", r"/job-apply\s+<职位链接>", "jd_store.py --show"),
        (r"总账末尾", "/job-refresh", "材料", "刷新"),
    ),
    "job-apply.md": (
        (r"按档批量", "/job-apply --top", "/job-apply 全部", "/job-apply 可以考虑"),
        (r"### 后续步骤", "/job-outcome", "/job-interview"),
        (r"behavioral\.md 未填时：降级，不中止", "behavioral.md", "跳过|略过", "语域|语气"),
        (r"第 5 步", "templates/active-cv.md", "templates/active-cover-letter.md"),
    ),
    "job-scrape.md": (
        (r"谁在等它", "recruiterSurname", "recruiterTitle", "contact_person"),
        (r"抓取按渠道枚举，不按平台枚举", "portal_budget.py --round", "--no-browser"),
        (r"开抓前先看一眼有没有把大头关掉", "portal_budget.py", "勾选|关掉"),
        (r"跑过就要留痕", "query_log", "登记", "轮次"),
    ),
    "job-rank.md": (
        (r"回头补 JD", "fetch_details.py --missing", "--recheck", "--browser-list", "--apply", "预览|试运行"),
        (r"Step 2 回传的每个字段，落在哪", "hard_gates", "rank_breakdown", "gate_fail_reason"),
        (r"通道决定批大小(?:，不是拍一个数)?", "--fetch", "CLI", "浏览器"),
        (r"FLAG 判完，结论落到哪个字段", "学历待确认", "学历已核", "rank_breakdown"),
        (r"不要动 job_search_tracker\.csv", "job_search_tracker.csv", "不要动|不写|不修改|禁止"),
        (r"Step 4：写回状态|校验并写回本批评分", "rank_breakdown", "职责复核", "条件差异", "排除依据"),
    ),
    "job-setup.md": ((r"教育背景", "Section 2", "教育背景", "培养方式"),),
}


def resolves_rule(filename, label, text):
    label = _plain(label)
    if filename == "AGENTS.md":
        for key, alias in _AGENT_TOPICS.items():
            if re.fullmatch(alias, label):
                return any(identify(s) == key for s in sections(text))
    for alias, *conditions in _RULE_LINKS.get(filename, ()):
        if re.fullmatch(alias, label):
            blocks = re.split(r"(?m)^#{1,4}[ \t]+", text)
            return any(includes(block, *conditions) for block in blocks)
    # A literal quote with no declared topic must still have a verifiable source.
    return None
