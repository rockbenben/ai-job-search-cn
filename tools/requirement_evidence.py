"""Conservative, source-quotable conflicts between listing and JD requirements."""
import re

_FIELDS = {"工作年限": "workYears", "学历": "eduLevel", "地点": "location", "薪资": "salary"}
_DASH = r"[-~～至–—−]"
_CARD_YEARS = re.compile(rf"(?:经验\s*)?(\d{{1,2}})\s*(?:{_DASH}\s*(\d{{1,2}})\s*)?年(?:\s*(?:及)?以上|\s*\+)?")
_YEARS = re.compile(rf"(?<!\d)(?P<min>\d{{1,2}})\s*年?(?:\s*{_DASH}\s*\d{{1,2}}\s*年|\s*(?:及)?以上|\s*年\s*\+)(?:[^。；;，,！？\n]{{0,45}}?经验)?")
_EDU = re.compile(r"(?:统招|全日制)?(?:大专|专科|本科|硕士|研究生|博士)(?:及以上|以上|或以上|学历|学位)")
_OPTIONAL = re.compile(r"优先|加分|最好|优先考虑|可放宽|非必需|不限")
_SECTION_PREFIX = r"^(?:[一二三四五六七八九十0-9]+[、.．]\s*)?"
_NESTED = re.compile(r"其中")
_LADDER = {"大专": 1, "专科": 1, "本科": 2, "硕士": 3, "研究生": 3, "博士": 4}


def _degree(text):
    ranks = [v for k, v in _LADDER.items() if k in text]
    return min(ranks) if ranks else None


def _clauses(description):
    """Avoid optional sections and subordinate requirements; retain literal quotes."""
    optional_section = False
    for line in re.split(r"[。；;！？\n]", description):
        text = line.strip()
        if re.match(_SECTION_PREFIX + r"(?:加分项|优先条件|优先考虑|优先项|非必需条件)(?:[:：]|$)", text):
            optional_section = True
        elif re.match(_SECTION_PREFIX + r"(?:任职要求|职位要求|岗位要求|必备条件|硬性要求|基本要求)(?:[:：]|$)", text):
            optional_section = False
        if optional_section:
            continue
        pieces = re.split(r"[，,]", text)
        for i, part in enumerate(pieces):
            # A comma before “优先” is still the same optional condition.
            follows_optional = i + 1 < len(pieces) and re.match(r"\s*(?:者)?(?:优先|加分|最好)", pieces[i+1])
            if part.strip() and not (_OPTIONAL.search(part) or _NESTED.search(part) or follows_optional):
                yield part


def conflicts(entry, description):
    """Only report differences supported by actual listing fields and JD text.

    The listing lower bound matters: 3–5 years and 5+ years overlap at one
    endpoint, yet the permitted 3–4 year candidates differ. This is an action
    hold pending confirmation, not an automatic rejection.
    """
    if not isinstance(description, str) or not description.strip():
        return []
    out = []
    breakdown = entry.get("rank_breakdown") or {}
    records = breakdown.get("条件差异") if isinstance(breakdown, dict) else None
    for item in records if isinstance(records, list) else []:
        if not isinstance(item, dict):
            continue
        field, card, body = item.get("项目"), item.get("卡片"), item.get("正文")
        if (isinstance(field, str) and field in _FIELDS and isinstance(card, str) and card.strip() and card in str(entry.get(_FIELDS[field]) or "")
                and isinstance(body, str) and body.strip() and body in description):
            record = {"field": field, "card": card, "body": body}
            if record not in out:
                out.append(record)
    clauses = list(_clauses(description))
    card = str(entry.get("workYears") or "").strip()
    bounds = _CARD_YEARS.fullmatch(card)
    if (bounds or card in ("不限", "经验不限", "工作经验不限")) and not any(c["field"] == "工作年限" for c in out):
        card_min = int(bounds[1]) if bounds else 0
        for clause in clauses:
            for match in _YEARS.finditer(clause):
                quote = match[0]
                prefix = clause[:match.start()]
                # Avoid interpreting e.g. time spent at company as experience.
                if "经验" not in quote and not re.search(r"(?:工作|从业|相关)?经验\s*[:：]?\s*$", prefix):
                    continue
                minimum = int(match["min"])
                if minimum > card_min or (minimum < card_min and re.search(r"(?:工作|从业)经验", quote + prefix)):
                    if "经验" not in quote:
                        quote = re.search(r"(?:工作|从业|相关)?经验\s*[:：]?\s*$", prefix)[0] + quote
                    out.append({"field": "工作年限", "card": card, "body": quote})
                    break
            if any(c["field"] == "工作年限" for c in out):
                break
    card = str(entry.get("eduLevel") or "").strip()
    card_degree = 0 if card in ("不限", "学历不限") else _degree(card)
    if card_degree is not None and not any(c["field"] == "学历" for c in out):
        for clause in clauses:
            # Alternatives mean the minimum is ambiguous unless expressed explicitly.
            if re.search(r"(?:本科|硕士|博士|专科|大专)[或/、](?:本科|硕士|博士|专科|大专)", clause):
                continue
            match = _EDU.search(clause)
            if match and _degree(match[0]) != card_degree:
                out.append({"field": "学历", "card": card, "body": match[0]})
                break
    return out
