"""Personalized recommendation pages: explicit source, same-site URLs, verified job identity.

Browser agents collect visible cards and details. This module validates their evidence;
it deliberately does not fetch pages, click application controls, or infer availability.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urljoin, urlsplit, urlunsplit

import _cli
from review_links import page_identity

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_URLS = {
    "猎聘": "https://www.liepin.com/zhaopin/",
    "BOSS": "https://www.zhipin.com/web/geek/jobs",
    "智联": None,
    "前程无忧": "https://we.51job.com/pc/search",
}
ROUTES = {
    "猎聘": ("www.liepin.com", "/zhaopin"),
    "BOSS": ("www.zhipin.com", "/web/geek/jobs"),
    "智联": ("www.zhaopin.com", "/jobs"),
    "前程无忧": ("we.51job.com", "/pc/search"),
}
IDENTITIES = {"猎聘": "liepin", "BOSS": "boss", "智联": "zhaopin", "前程无忧": "51job"}
MODE = {"猎聘": "same-page", "BOSS": "same-page", "智联": "same-page", "前程无忧": "detail-page"}
_KEYWORD = {"猎聘": "key", "BOSS": "query", "智联": "kw", "前程无忧": "keyword"}
_SENSITIVE = re.compile(r"(?:^|[_-])(?:session|token|password|passwd|auth|cookie|credential|security_check)(?:$|[_-])", re.I)


def validate_url(site, url):
    """Keep the user's real filter URL, not credentials or another page/host."""
    if site not in ROUTES:
        raise ValueError("不支持的推荐平台")
    if not isinstance(url, str):
        raise ValueError("推荐页地址必须是字符串")
    if not url.strip():
        return DEFAULT_URLS[site]
    url = url.strip()
    if len(url) > 4096 or re.search(r"[\x00-\x20\x7f\\]", url):
        raise ValueError("推荐页地址格式无效")
    try:
        u = urlsplit(url)
        params = parse_qsl(u.query, keep_blank_values=True, max_num_fields=100)
    except ValueError as exc:
        raise ValueError("推荐页地址格式无效") from exc
    host, path = ROUTES[site]
    if (u.scheme != "https" or u.netloc != host or u.path.rstrip("/") != path
            or u.fragment):
        raise ValueError("只接受该招聘网站的官方 HTTPS 推荐列表页")
    if any(_SENSITIVE.search(k) or re.sub(r"[_-]", "", k.lower()) in {"authorization", "accesstoken", "refreshtoken", "sessionid", "securitycheck", "sid", "sso", "ticket", "apikey", "authtoken"}
           for k, _ in params):
        raise ValueError("推荐地址不能包含登录或安全验证凭证")
    if any(k == _KEYWORD[site] and v.strip() for k, v in params):
        raise ValueError("推荐页不使用关键词搜索地址，请清空关键词后保存")
    if site == "智联" and [v for k, v in params if k == "pageMode"] != ["recommend"]:
        raise ValueError("智联请登录后选好地区和条件，保存 pageMode=recommend 的真实地址")
    return urlunsplit((u.scheme, u.netloc, u.path, u.query, ""))


def preferences_path(user, root=ROOT):
    return _cli.store_dir(user, root) / "recommendations.json"


def load_preferences(user, root=ROOT):
    p = preferences_path(user, root)
    result = dict(DEFAULT_URLS)
    if not p.exists():
        return result
    raw = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or set(raw) - set(DEFAULT_URLS):
        raise ValueError("推荐页配置格式无效")
    for site, url in raw.items():
        result[site] = validate_url(site, url) if url is not None else DEFAULT_URLS[site]
    return result


def save_preference(user, site, url, root=ROOT):
    chosen = validate_url(site, url)
    p = preferences_path(user, root)
    p.parent.mkdir(parents=True, exist_ok=True)
    with _cli.file_lock(p):
        saved = load_preferences(user, root)
        saved[site] = chosen
        _cli.atomic_write(p, json.dumps(saved, ensure_ascii=False, indent=2))
    return chosen


def liepin_url(job_id, kind):
    if not isinstance(job_id, str) or not re.fullmatch(r"[0-9]{7,9}", job_id):
        raise ValueError("猎聘卡片职位 ID 无效")
    if kind == "1":
        return f"https://www.liepin.com/a/{job_id}.shtml"
    if kind == "2":
        return f"https://www.liepin.com/job/{1900000000 + int(job_id)}.shtml"
    raise ValueError("猎聘卡片类型未确认")


def canonical_boss_job(raw):
    """Keep the real official detail path only, not transient security parameters."""
    if not isinstance(raw, str) or not raw:
        return None
    try:
        u = urlsplit(urljoin("https://www.zhipin.com/", raw))
    except ValueError:
        return None
    if u.scheme != "https" or u.netloc != "www.zhipin.com" or not re.fullmatch(r"/job_detail/[a-zA-Z0-9_-]+\.html", u.path):
        return None
    return urlunsplit((u.scheme, u.netloc, u.path, "", ""))


def canonical_job(site, raw):
    """A job identity never inherits transient tracking/security URL parameters."""
    if site == "BOSS":
        return canonical_boss_job(raw)
    if not isinstance(raw, str) or not raw:
        return None
    try:
        u = urlsplit(raw)
        identity = page_identity(raw)
        if u.scheme != "https" or u.username or u.password or u.port is not None or not identity or identity[0] != IDENTITIES.get(site):
            return None
    except ValueError:
        return None
    return urlunsplit((u.scheme, u.netloc, u.path, "", ""))


def canonical_company_url(site, raw):
    """Compare only the verified official origin and company path; never guess aliases."""
    if not isinstance(raw, str) or not raw:
        return None
    hosts = {"智联": "www.zhaopin.com", "前程无忧": "jobs.51job.com"}
    host = hosts.get(site)
    if not host:
        return None
    try:
        u = urlsplit(urljoin("https://" + host + "/", raw))
    except ValueError:
        return None
    if u.scheme != "https" or u.netloc != host:
        return None
    if site == "智联" and not re.fullmatch(r"/companydetail/[A-Za-z0-9+_.%-]+\.htm", u.path):
        return None
    if site == "前程无忧" and not re.fullmatch(r"/[^/]+/co[A-Za-z0-9_%-]+\.html", u.path):
        return None
    return urlunsplit((u.scheme, u.netloc, u.path, "", ""))


def load_company_aliases(user, root=ROOT):
    """Owner-confirmed pairs are local data, never taken from a scraped batch."""
    path = _cli.store_dir(user, root) / "recommendation_company_aliases.json"
    if not path.exists():
        return []
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(entries, list):
            raise ValueError("公司别名确认记录必须是列表")
    except (OSError, ValueError) as exc:
        print(f"公司别名确认记录不可用，已停用别名匹配（常规同路径核验不受影响）：{exc}", file=sys.stderr)
        return []
    return entries


def company_identity_matches(site, a, b, *, company=None, aliases=()):
    left, right = canonical_company_url(site, a), canonical_company_url(site, b)
    if left is None or right is None:
        return False
    if left == right:
        return True
    # No name-only or transitive matching: the owner must confirm this exact
    # official pair for this company; batch-provided evidence cannot grant it.
    for entry in aliases:
        if not isinstance(entry, dict) or not same_title(company, entry.get("company")) or not entry.get("confirmedAt"):
            continue
        urls = entry.get("canonicalUrls")
        if isinstance(urls, list) and len(urls) == 2 and {canonical_company_url(site, u) for u in urls} == {left, right}:
            return True
    return False


def private_glyphs(value):
    return isinstance(value, str) and any(0xE000 <= ord(c) <= 0xF8FF or 0xF0000 <= ord(c) <= 0xFFFFD or 0x100000 <= ord(c) <= 0x10FFFD for c in value)


def card_identity(site, row, proof, *, aliases=()):
    """A recommendation record must carry the exact visible list card identifier."""
    url = row.get("url")
    if not isinstance(url, str):
        return None
    try:
        parsed = urlsplit(url)
        identity = page_identity(url)
        port = parsed.port
    except ValueError:
        return None
    if parsed.scheme != "https" or parsed.username or parsed.password or port is not None:
        return None
    if not identity or identity[0] != IDENTITIES[site]:
        return None
    if site == "猎聘":
        try:
            if urlsplit(liepin_url(proof.get("cardId"), proof.get("cardKind"))).path != parsed.path:
                return None
        except ValueError:
            return None
    elif site == "BOSS":
        if (proof.get("cardScope") != "job-card-box" or proof.get("cardLinkSelector") != "a.job-name"
                or canonical_boss_job(proof.get("cardUrl")) != url
                or not same_title(row.get("company"), proof.get("cardCompany"))):
            return None
    elif site == "智联":
        # Left cards have no exposed job ID. Only the selected card and right
        # detail link together supply a trustworthy identity after switching.
        if (proof.get("selectedCard") is not True or proof.get("detailReady") is not True
                or proof.get("detailScope") != "job-detail-modules__detail"
                or canonical_job(site, proof.get("detailUrl")) != url
                or not same_title(row.get("title"), proof.get("detailTitle"))
                or not same_title(row.get("company"), proof.get("cardCompany"))
                or not same_title(row.get("company"), proof.get("detailCompany"))
                or not company_identity_matches(site, proof.get("cardCompanyUrl"), proof.get("detailCompanyUrl"), company=row.get("company"), aliases=aliases)):
            return None
        if proof.get("initialSelection") is not True:
            prior = proof.get("previousDetailUrl")
            prior_id = page_identity(canonical_job(site, prior) or "")
            if not prior_id or prior_id == identity:
                return None
    elif str(proof.get("cardId") or "") != identity[1]:
        return None
    if site == "前程无忧":
        if (proof.get("detailMode") != "detail-page" or canonical_job(site, proof.get("detailUrl")) != url
                or proof.get("detailReady") is not True
                or proof.get("detailScope") != "job-detail .bmsg.job_msg.inbox"
                or str(proof.get("detailId") or "") != identity[1]
                or not same_title(row.get("title"), proof.get("detailTitle"))
                or not same_title(row.get("company"), proof.get("detailCompany"))
                or not company_identity_matches(site, proof.get("cardCompanyUrl"), proof.get("detailCompanyUrl"), company=row.get("company"), aliases=aliases)):
            return None
    return identity


def same_title(a, b):
    return isinstance(a, str) and isinstance(b, str) and bool(a.strip()) and "".join(a.split()) == "".join(b.split())


def verified_row(site, row, *, aliases=()):
    """Reject fabricated links; unbound details are discarded, not marked read."""
    if not isinstance(row, dict) or not isinstance(row.get("recommendationEvidence"), dict):
        raise ValueError("推荐记录缺少实际卡片身份证据")
    row = dict(row, url=canonical_job(site, row.get("url")))
    proof = row["recommendationEvidence"]
    identity = card_identity(site, row, proof, aliases=aliases)
    if not identity or not same_title(row.get("title"), proof.get("cardTitle")):
        raise ValueError("推荐卡片与职位链接或标题不一致")
    detail = None
    body = row.get("description")
    same = (proof.get("detailMode") == MODE[site]
            and proof.get("detailId") == proof.get("cardId")
            and same_title(row.get("title"), proof.get("detailTitle"))
            and proof.get("detailReady") is True)
    if site == "猎聘":
        same = (same and proof.get("detailKind") == proof.get("cardKind")
                and proof.get("detailScope") == "search-job-detail")
    elif site == "智联":
        same = (proof.get("detailMode") == MODE[site] and proof.get("detailReady") is True
                and proof.get("detailScope") == "job-detail-modules__detail" and canonical_job(site, proof.get("detailUrl")) == row["url"])
    elif site == "前程无忧":
        same = (proof.get("detailMode") == "detail-page" and proof.get("detailReady") is True
                and canonical_job(site, proof.get("detailUrl")) == row["url"] and proof.get("detailScope") == "job-detail .bmsg.job_msg.inbox")
    elif site == "BOSS":
        same = (proof.get("detailMode") == MODE[site] and proof.get("detailReady") is True
                and proof.get("detailScope") == "job-detail-box"
                and proof.get("detailLinkSelector") == "a.more-job-btn"
                and canonical_boss_job(proof.get("detailUrl")) == row["url"]
                and same_title(row.get("title"), proof.get("detailTitle"))
                and (same_title(row.get("company"), proof.get("detailCompany"))
                     or (_cli.is_anonymous_employer(row.get("company")) and proof.get("recruiterRole") == "猎头顾问"
                         and bool(proof.get("recruiterCompany")) and proof.get("recruiterCompany") == proof.get("detailCompany"))))
    else:
        same = False
    if same and isinstance(body, str) and len(body.strip()) >= _cli.JD_MIN_BODY and (site != "BOSS" or proof.get("bodySource") == "innerText"):
        detail = {"url": row["url"], "title": row["title"], "description": body.strip(),
                  "partial": proof.get("detailComplete") is not True}
    clean = {k: v for k, v in row.items() if k not in {"description", "recommendationEvidence", "found_by", "_verifiedActive", "recruiterCompany", "clientCompany", "languageRequirement"}}
    if same:
        for field in ("clientCompany", "languageRequirement"):
            if isinstance(proof.get(field), str) and proof[field].strip():
                clean[field] = proof[field].strip()
        if site == "BOSS" and proof.get("recruiterRole") == "猎头顾问" and isinstance(proof.get("recruiterCompany"), str) and proof["recruiterCompany"].strip():
            clean["recruiterCompany"] = proof["recruiterCompany"].strip()
        if site == "智联":
            # Months may be a separate tag on the same left card, absent in
            # the right salary display; preserve only the explicitly observed tag.
            tags = proof.get("cardTags") if isinstance(proof.get("cardTags"), list) else []
            months = {int(m.group(1)) for tag in tags if isinstance(tag, str) and (m := re.fullmatch(r"(\d{1,2})薪", tag.strip()))}
            clean.pop("salaryMonths", None)
            if len(months) == 1:
                clean["salaryMonths"] = months.pop()
    if (same and site == "猎聘" and proof.get("primarySelector") == "detail-ready-header"
            and proof.get("primaryCount") == 1 and proof.get("primaryEnabled") is True
            and proof.get("primaryVisible") is True and proof.get("primaryText") in {"聊一聊", "继续聊"}):
        label = proof["primaryText"]
        clean["_verifiedActive"] = {"proof": "实际猎聘推荐卡与右详情ID、类型及标题一致；当前 detail-ready 主标题区唯一可用入口：" + label,
                                    "entry_status": "contacted" if label == "继续聊" else "active"}
    if site == "BOSS":
        salary = clean.get("salary")
        if not isinstance(salary, str) or not salary.strip() or private_glyphs(salary) or proof.get("salaryEvidence") not in {"visible-text", "dom-clear"}:
            clean.pop("salary", None)
            clean.pop("salaryMonths", None)
        if (same and proof.get("primaryEnabled") is True and proof.get("primarySelector") == "op-btn-chat"
                and proof.get("primaryText") == "立即沟通" and proof.get("primaryKa") == "cpc_job_list_chat_" + identity[1]):
            clean["_verifiedActive"] = {"proof": "实际BOSS推荐卡与当前右详情真实链接、标题及公司一致；主立即沟通入口 ka 同职位", "entry_status": "active"}
    if same and site == "智联" and proof.get("primaryEnabled") is True:
        if (proof.get("primarySelector"), proof.get("primaryText")) in {
            ("job-detail-summary__prechat", "先聊聊"), ("job-detail-summary__apply", "立即投递")
        }:
            clean["_verifiedActive"] = {"proof": "实际选中智联推荐卡与右详情身份、标题、公司一致；目标主入口：" + proof["primaryText"], "entry_status": "active"}
    if same and site == "前程无忧" and proof.get("primaryEnabled") is True:
        if proof.get("primarySelector") == "apply-btn-new" and str(proof.get("primaryId") or "") == identity[1] and proof.get("primaryText") == "立即投递":
            clean["_verifiedActive"] = {"proof": "实际前程推荐卡与打开的职位 ID、标题、公司一致；主立即投递按钮 ID 同职位", "entry_status": "active"}
    return clean, detail


def verify_batch(site, saved_url, meta, rows, *, rejected=None, aliases=()):
    """Verify the loaded recommendation page, not the URL alone or another list."""
    if not saved_url or not isinstance(meta, dict):
        raise ValueError("没有已保存并实际打开的推荐页")
    raw_url = meta.get("url")
    if not isinstance(raw_url, str) or not raw_url.strip():
        raise ValueError("推荐页缺少实际观察到的URL")
    declared = validate_url(site, raw_url)
    if declared != saved_url or meta.get("state") != ("results" if rows else "empty"):
        raise ValueError("实际推荐页与保存地址不一致或未确认结果")
    if meta.get("pageObserved") is not True:
        raise ValueError("未实际确认推荐页加载")
    verified = []
    for number, row in enumerate(rows, 1):
        try:
            verified.append(verified_row(site, row, aliases=aliases))
        except ValueError as exc:
            if rejected is None:
                raise
            rejected.append({"row": number, "reason": str(exc)})
    return verified


def main(argv=None):
    ap = argparse.ArgumentParser(description="查看或保存独立的个性化推荐页地址；不会访问网站")
    ap.add_argument("--user", help=_cli.HELP_USER)
    ap.add_argument("--set", nargs=2, metavar=("平台", "URL"))
    args = ap.parse_args(argv)
    user = _cli.pick_user(args.user or "", root=ROOT)
    if args.set:
        save_preference(user, *args.set)
    print(json.dumps(load_preferences(user), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli.run_cli(main))
