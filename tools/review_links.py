"""Apply explicit observed recruiting-link evidence; never infer expiry from inaccessible pages."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

import _cli
from html.parser import HTMLParser

ROOT = Path(__file__).resolve().parents[1]
STATUSES = ("active", "readable", "expired", "restricted", "unknown")
CLOSED = re.compile(r"(?:职位|岗位)(?:已|已经|暂时|已被)?(?:下线|关闭|失效|不存在|暂停招聘|停止招聘|已招满|已过期)|(?:招聘|招募)(?:已|已经)?(?:结束|停止|截止|暂停)|已招满")
SOFT_404 = re.compile(r"(?:职位页|职位页面|该职位)?已不存在|此页面似乎不存在|职位不存在或已下线")
ACTIVE = re.compile(r"立即(?:投递|申请|沟通)|投递简历|申请(?:该)?职位|发送简历|聊一聊|先聊聊|继续聊|继续沟通|立即联系")
HOSTS = {"www.liepin.com", "www.zhipin.com", "www.zhaopin.com", "jobs.51job.com", "www.51job.com"}


def link_block_reason(row):
    review=row.get("linkReview") or row.get("link_review") or {}
    if review.get("status")=="expired":return "原职位明确下线"
    if not review.get("status") and ((row.get("recommendation") or {}).get("source") == "personalized" or (row.get("discovery") or {}).get("type") == "recommendation"):
        return "推荐页已收录，但目标职位招聘入口仍未核实"
    if review.get("entry_status")=="contacted":return "当前入口为继续沟通，可能已接触招聘方；不得自动重复招呼"
    if review.get("entry_status") in {"similar_only","unavailable"}:
        return "当前职位没有直接招聘入口，需人工复核"
    return {"expired":"原职位明确下线","restricted":"招聘链接访问受限，需本人确认",
            "unknown":"招聘链接或目标身份仍未确认","readable":"正文可读，但当前招聘入口未确认"}.get(review.get("status"),"")


def technical_retry_eligible(review, now=None):
    """仅技术故障可在60秒后正常重核一次；验证码/登录、身份不符绝不走这条。"""
    if review.get("status")!="unknown" or review.get("kind")!="technical" or review.get("retry_count",0)>=1:
        return False
    proof=str(review.get("proof") or "")
    if re.search(r"验证码|验证页|登录|身份不|复用职位ID|风控|限流|401|403|429",proof):
        return False
    if not (review.get("page_observed") is False or re.search(r"超时|断联|连接中断|未实际导航|未取得当前岗位|about:blank",proof,re.I)):
        return False
    try:
        checked=dt.datetime.fromisoformat(review["checked_at"])
        if checked.tzinfo is None:checked=checked.astimezone()
        return ((now or dt.datetime.now().astimezone())-checked).total_seconds()>=60
    except (ValueError,TypeError,KeyError):
        return False


def portal_for(url):
    host = urlsplit(url).hostname or ""
    if host == "www.liepin.com": return "liepin"
    if host in {"www.zhipin.com", "m.zhipin.com"}: return "boss"
    if host in {"www.zhaopin.com", "m.zhaopin.com"}: return "zhaopin"
    if host in {"jobs.51job.com", "www.51job.com"}: return "51job"
    return ""


def page_identity(url):
    """主职位ID；公司页面、列表和搜索页不匹配。"""
    parsed = urlsplit(url)
    portal = portal_for(url)
    match = {
        "liepin": r"/(?:job|a)/(\d+)\.shtml$",
        "boss": r"/job_detail/([a-zA-Z0-9_-]+)\.html$",
        "zhaopin": r"/jobdetail/([A-Za-z0-9]+)\.htm$",
        "51job": r"/[^/]+/(\d+)\.html$",
    }.get(portal)
    m = re.fullmatch(match, parsed.path) if match else None
    return (portal, m.group(1)) if m else None


class PageEvidence(HTMLParser):
    """只保留可见主区；脚本/模态/推荐不可作为当前职位状态。"""
    VOID = {"br", "img", "input", "link", "meta", "hr", "source", "wbr", "area", "col", "embed", "param"}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.title = []
        self.h1 = []
        self.all_text = []
        self.jd = []
        self.stop = []
        self.boss_title = []
        self.boss_primary_text = []
        self.boss_status = []
        self.boss_button = []
        self.zhaopin_title = []
        self.zhaopin_button = []
        self.zhaopin_partial = False
        self.field_text = {}
        self.prechat = []
        self.ff_status = []
        self.ff_button = []
        self.ff_title = []
        self.ff_button_ids = []
        self.zhaopin_cards = []
        self.zhaopin_info_items = []
        self.zhaopin_invalid = False
        self.zhaopin_similar = []
        self.zhaopin_summary = []
        self.zhaopin_offline_img = False
        self.jsonld = []
        self.liepin_chat = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs); cls = set((a.get("class") or "").split())
        inherited = self.stack[-1][1] if self.stack else set()
        flags = set(inherited)
        if tag == "script" and (a.get("type") or "").lower() == "application/ld+json": flags.add("job-jsonld")
        if tag in {"script", "style", "template", "noscript", "iframe"} or "hidden" in a or a.get("aria-hidden") == "true" or "display:none" in (a.get("style") or "").replace(" ", ""):
            flags.add("hidden")
        if any(re.search(r"recom|recommend|modal|dialog|love-job", c, re.I) for c in cls):
            flags.add("other")
        if tag == "h1": flags.add("h1")
        if tag == "title": flags.add("title")
        # These are observed historical/actual platform selectors, not generic lists.
        if "job-primary" in cls and "detail-box" in cls: flags.add("boss-primary")
        if "info-primary" in cls and "boss-primary" in flags: flags.add("boss-info")
        if "name" in cls and "boss-info" in flags: flags.add("boss-name")
        if tag == "h1" and "boss-name" in flags: flags.add("boss-title")
        if tag == "span" and "boss-name" in flags and "salary" in cls: flags.add("field:boss_salary")
        if "boss-info" in flags:
            if "text-city" in cls: flags.add("field:boss_city")
            if "text-experiece" in cls: flags.add("field:boss_years")
            if "text-degree" in cls: flags.add("field:boss_education")
        if "sider-company" in cls: flags.add("boss-company-card")
        if "company-info" in cls and "boss-company-card" in flags: flags.add("boss-company-info")
        if tag=="a" and "boss-company-info" in flags and (a.get("href") or "").startswith("/gongsi/"):
            flags.add("field:boss_company")
        if "job-status" in cls and "boss-info" in flags: flags.add("boss-status")
        if "job-op" in cls and "boss-info" in flags: flags.add("boss-op")
        if "btn-startchat" in cls and "boss-op" in flags and "disabled" not in a and a.get("aria-disabled") != "true": flags.add("boss-cta")
        if "job-detail" in cls: flags.add("boss-detail")
        if "job-detail-section" in cls and "boss-detail" in flags: flags.add("boss-section")
        if "job-sec-text" in cls and "boss-section" in flags: flags.add("boss-jd")
        if "summary-planes" in cls: flags.add("zhaopin-summary")
        if "summary-planes__content" in cls and "zhaopin-summary" in flags: flags.add("zhaopin-content")
        if "summary-planes__top" in cls and "zhaopin-content" in flags: flags.add("zhaopin-top")
        if "summary-planes__other" in cls and "zhaopin-top" in flags: flags.add("zhaopin-other")
        if tag=="img" and "summary-planes__invalid-text" in cls and "zhaopin-other" in flags and not {"hidden","other"} & flags:
            src=urlsplit(a.get("src") or "")
            if src.hostname=="fecdn3.zhaopin.cn" and re.fullmatch(r"/jobs_zhaopin_com/assets/ic-offline\.[a-f0-9]{16,64}\.png",src.path,re.I):
                self.zhaopin_offline_img=True
        if tag == "h1" and "summary-planes__title" in cls: flags.add("zhaopin-title")
        if "summary-planes__salary" in cls and "zhaopin-summary" in flags: flags.add("field:zhaopin_salary")
        if "summary-planes__info" in cls and "zhaopin-summary" in flags:
            flags.update({"field:zhaopin_info","zinfo-root"})
            self.zhaopin_invalid = "invalid" in cls
        if tag=="li" and "zinfo-root" in flags and not any(f.startswith("zinfo-item:") for f in flags):
            flags.add("zinfo-item:"+str(len(self.zhaopin_info_items)))
            self.zhaopin_info_items.append([])
        if "summary-planes__info-company" in cls and "zhaopin-summary" in flags: flags.add("field:zhaopin_client")
        if "summary-fixed__action" in cls and "zhaopin-summary" in flags and tag=="a": flags.add("zhaopin-similar")
        if "summary-planes__prechat" in cls and "zhaopin-summary" in flags: flags.add("zhaopin-prechat")
        if "seo-card" in cls and not any(f.startswith("zcard:") for f in flags):
            flags.add("zcard:"+str(len(self.zhaopin_cards)))
            self.zhaopin_cards.append({"heading":[],"content":[],"company":[]})
        if tag == "h2" and "seo-card__title" in cls: flags.add("field:zhaopin_card_heading")
        if "company-summary__name-link" in cls and tag=="a" and any(f.startswith("zcard:") for f in flags): flags.add("zhaopin-company-name")
        if "seo-card__content" in cls and any(f.startswith("zcard:") for f in flags): flags.add("field:zhaopin_card_content")
        if "cn" in cls: flags.update({"ff-cn","field:ff_primary"})
        if "jTitle" in cls and "ff-cn" in flags: flags.add("ff-title-area")
        if tag == "h1" and "ff-title-area" in flags: flags.add("ff-title")
        if tag == "strong" and "ff-title-area" in flags: flags.add("field:ff_salary")
        if tag == "p" and {"msg","ltype"} <= cls and "ff-cn" in flags: flags.update({"ff-info","field:ff_info"})
        if tag == "span" and "ff-info" in flags and "type_2" in cls: flags.add("field:ff_location")
        if tag == "span" and "ff-info" in flags and "type_3" in cls: flags.add("field:ff_years")
        if "op" in cls: flags.add("ff-op")
        if {"jobapply-wrapper","apply-btn-wrapper","but_sq"} <= cls and "ff-op" in flags: flags.add("ff-apply")
        if {"apply-btn-new","big"} <= cls and "ff-apply" in flags and "disabled" not in a and a.get("aria-disabled") != "true":
            if a.get("id"):
                flags.add("ff-cta")
                flags.add("ff-id:"+a["id"])
        if {"job-empty","tBorderTop_box","job_hintBox"} <= cls: flags.add("ff-empty")
        if "research" in cls and "ff-empty" in flags: flags.add("ff-closed")
        if {"job-detail","tBorderTop_box"} <= cls: flags.add("ff-detail")
        if {"bmsg","job_msg","inbox"} <= cls and "ff-detail" in flags: flags.add("ff-jd")
        if "job-address" in cls: flags.add("ff-address")
        if {"bmsg","inbox"} <= cls and "ff-address" in flags: flags.add("ff-address-body")
        if tag=="p" and "fp" in cls and "ff-address-body" in flags: flags.add("field:ff_address")
        if {"corp-card","tBorderTop_box"} <= cls: flags.add("ff-company")
        if "initiator" in cls and "ff-company" in flags: flags.add("ff-initiator")
        if "com_tag" in cls and "ff-initiator" in flags: flags.add("ff-comtag")
        if tag=="p" and {"at","p-l-0"} <= cls and "ff-comtag" in flags: flags.add("field:ff_company")
        if "summary-planes__action" in cls: flags.add("zhaopin-action")
        if tag == "button" and "a-button" in cls and "zhaopin-action" in flags and "disabled" not in a and a.get("aria-disabled") != "true": flags.add("zhaopin-cta")
        if "describtion-card__detail-content" in cls: flags.add("zhaopin-jd")
        if "describtion-card__detail-content--guest-clamp" in cls: self.zhaopin_partial = True
        if a.get("data-selector") == "job-intro-content": flags.add("liepin-jd")
        if tag == "span" and cls == {"salary"}: flags.add("field:liepin_salary")
        if "stop-apply-header" in cls: flags.add("liepin-stop")
        if "job-apply-operate" in cls: flags.add("liepin-action")
        if tag in {"a","button"} and "liepin-action" in flags and a.get("data-selector") == "chat-chat" and "disabled" not in a and a.get("aria-disabled") != "true":
            if a.get("data-jobid") and a.get("data-jobkind") in ("1","2"):
                flags.add("liepin-chat:"+a["data-jobid"]+":"+a["data-jobkind"])
        if tag not in self.VOID:
            self.stack.append((tag, flags))
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag,attrs)
        if tag not in self.VOID: self.handle_endtag(tag)
    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0] == tag:
                del self.stack[i:]; break
    def handle_data(self, data):
        t = data.strip()
        if not t: return
        flags = self.stack[-1][1] if self.stack else set()
        if "job-jsonld" in flags:
            try: self.jsonld.append(json.loads(t))
            except (ValueError,TypeError): pass
            return
        if "hidden" in flags: return
        if "title" in flags: self.title.append(t)
        if "other" in flags: return
        self.all_text.append(t)
        if "h1" in flags: self.h1.append(t)
        if any(f.endswith("-jd") for f in flags): self.jd.append(t)
        for f in flags:
            if f.startswith("field:"):self.field_text.setdefault(f[6:],[]).append(t)
            if f.startswith("zinfo-item:"):self.zhaopin_info_items[int(f[11:])].append(t)
            if f.startswith("zcard:"):
                card=self.zhaopin_cards[int(f[6:])]
                if "field:zhaopin_card_heading" in flags: card["heading"].append(t)
                if "field:zhaopin_card_content" in flags: card["content"].append(t)
                if "zhaopin-company-name" in flags: card["company"].append(t)
        if "liepin-stop" in flags: self.stop.append(t)
        for f in flags:
            if f.startswith("liepin-chat:") and t in ("聊一聊","立即沟通","继续聊","继续沟通"): self.liepin_chat.append((f.split(":")[1],f.split(":")[2],t))
        if "boss-title" in flags: self.boss_title.append(t)
        if "boss-primary" in flags: self.boss_primary_text.append(t)
        if "boss-status" in flags: self.boss_status.append(t)
        if "boss-cta" in flags: self.boss_button.append(t)
        if "zhaopin-title" in flags: self.zhaopin_title.append(t)
        if "zhaopin-summary" in flags: self.zhaopin_summary.append(t)
        if "zhaopin-cta" in flags: self.zhaopin_button.append(t)
        if "zhaopin-prechat" in flags:self.prechat.append(t)
        if "zhaopin-similar" in flags:self.zhaopin_similar.append(t)
        if "ff-closed" in flags:self.ff_status.append(t)
        if "ff-cta" in flags:
            self.ff_button.append(t)
            if t == "立即投递": self.ff_button_ids.extend(f[6:] for f in flags if f.startswith("ff-id:"))
        if "ff-title" in flags:self.ff_title.append(t)


def same_job_posting(page,url):
    matches=[]
    for item in page.jsonld:
        values=item if isinstance(item,list) else [item]
        for candidate in values:
            if isinstance(candidate,dict) and candidate.get("@type")=="JobPosting" and isinstance(candidate.get("url"),str) and _cli.norm_url(candidate["url"]) == _cli.norm_url(url):
                matches.append(candidate)
    return matches[0] if len(matches)==1 else {}


def classify_page(url, final_url, body, title=""):
    """返回状态/证据；页面可读与仍在招聘独立。仅当前职位明确停招可下线。"""
    identity = page_identity(url)
    if not identity: return "unknown", "非受支持的主职位URL"
    platform = identity[0]
    parser = PageEvidence()
    if re.search(r"<(?:html|body|div|h1)\b", body, re.I):
        parser.feed(body)
        visible = "\n".join(parser.all_text)
        title = title or " ".join(parser.title)
    else:
        visible = body
    probe = title + "\n" + final_url + "\n" + visible[:3000]
    if (re.search(r"captchaPage|安全中心-验证码|Verification|验证中心|请进行验证|请完成安全验证|请稍候|/web/passport/zp/security\.html|passport\.zhaopin\.com/login|t1012695/transit\.html|t1012695/4410f519\.html", probe,re.I)
            or (platform == "boss" and re.search(r"BOSS直聘注册登录|/web/user/\?intent=0", probe))):
        return "restricted", "官方验证或登录页面，不能确认状态"
    if final_url and page_identity(final_url) != identity:
        return "unknown", "跳转非当前职位；不能确认下线"
    if (platform == "boss" and final_url and page_identity(final_url) == identity and not parser.boss_title
            and "您访问的页面不存在" in visible and "Oops!" in visible
            and re.search(r"将于\s*\d+\s*秒后自动跳转首页",visible)):
        return "expired", "BOSS原职位URL未跳转：Oops! 您访问的页面不存在；将于5秒后自动跳转首页"
    if platform == "boss" and re.search(r"是什么职位_|就业前景_|前景待遇-BOSS直聘",title):
        return "unknown", "BOSS搜索聚合页，不是当前职位"
    if platform == "51job":
        if "当前职位审核中或已下线" in parser.ff_status or (not parser.all_text and visible.strip() == "当前职位审核中或已下线"):
            return "expired", "当前职位审核中或已下线"
        if parser.ff_title and identity[1] in parser.ff_button_ids and "立即投递" in parser.ff_button:
            return "active", "前程无忧当前主职位ID一致：立即投递"
        if parser.ff_title and parser.jd:
            return "readable", "前程无忧主职位正文可读，招聘状态未确认"
    if platform == "liepin" and parser.stop and CLOSED.search(" ".join(parser.stop)):
        return "expired", " ".join(parser.stop)[:350]
    # Text read from a browser: stop at original page content boundaries. Do not read other jobs.
    if platform == "zhaopin":
        if parser.zhaopin_title and ("该职位已失效，看看其他机会吧" in " ".join(parser.zhaopin_summary) or parser.zhaopin_offline_img):
            return "expired", "该职位已失效，看看其他机会吧"
        if parser.zhaopin_title and parser.zhaopin_invalid and "查看更多相似职位" in parser.zhaopin_similar and not ("立即投递" in parser.zhaopin_button or "先聊聊" in parser.prechat):
            return "expired", "智联主摘要 summary-planes__info invalid；主操作仅查看更多相似职位，无直接招聘入口（已实测离线结构）"
        if parser.zhaopin_title and not parser.zhaopin_invalid and ("立即投递" in parser.zhaopin_button or "先聊聊" in parser.prechat):
            partial = parser.zhaopin_partial or "登录查看完整内容" in visible
            return "active", "智联主职位：" + "、".join(t for t in ("立即投递","先聊聊") if t in parser.zhaopin_button+parser.prechat) + "；" + ("访客正文截断，登录查看完整内容" if partial else "存在招聘入口")
        content = "\n".join(parser.jd)
        if not content:
            parts = re.split(r"(?:^|\n)\s*(?:#+\s*)?职位描述\s*\n", visible, maxsplit=1)
            content = parts[1] if len(parts) == 2 else ""
        if content:
            content = re.split(r"登录查看完整内容|(?:^|\n)\s*(?:#+\s*)?(?:工作地点|公司信息|相似职位)\s*(?:\n|$)",content,maxsplit=1)[0]
            if re.search(r"岗位职责|任职要求|基本需求|职位要求|工作职责",content):
                return "readable", "智联当前职位描述可读；无直接招聘入口（主操作查看更多相似职位）" if parser.zhaopin_invalid and "查看更多相似职位" in parser.zhaopin_similar else "智联当前职位描述可读（可能截断），招聘状态未证实"
    if platform == "boss" and parser.boss_title:
        status, button = " ".join(parser.boss_status), " ".join(parser.boss_button)
        if CLOSED.search(status):
            return "expired", status[:350]
        if "职位已关闭" in parser.boss_primary_text and "查看更多优选职位" in parser.boss_primary_text:
            return "expired", "当前主职位：职位已关闭；查看更多优选职位"
        if status.strip() == "招聘中" and "立即沟通" in button:
            return "active", "BOSS当前主职位：招聘中；立即沟通"
    if platform == "boss" and parser.jd and parser.h1:
        return "readable", "BOSS主职位 .job-sec-text 可读，招聘状态未证实"
    if platform == "liepin" and parser.jd:
        post=same_job_posting(parser,url)
        identifier=post.get("identifier") or {}
        if isinstance(identifier,dict) and identifier.get("value") is not None:
            kind="1" if urlsplit(url).path.startswith("/a/") else "2"
            for job_id,job_kind,label in parser.liepin_chat:
                if str(identifier["value"])==job_id and kind==job_kind:
                    return "active", f"猎聘同一JobPosting内部ID与主招聘按钮匹配：{label}"
        return "readable", "猎聘主职位JD可读，招聘状态未证实"
    return "unknown", "未获得当前职位明确状态或可靠JD"


def extract_page_fields(url, final_url, body, title=""):
    """独立抽取当前职位字段；缺少经证实的字段选择器留空，绝不补猜。
    仅链接核验的原始网页证据，不能替代正式JD库的完整性检查。
    """
    identity = page_identity(url)
    if not identity or (final_url and page_identity(final_url) != identity):
        return {}
    state, why = classify_page(url, final_url, body, title)
    if state in {"restricted","unknown"}:
        return {"status":state,"proof":why,"job_id":identity[1],"portal":identity[0]}
    page = PageEvidence()
    page.feed(body)
    platform = identity[0]
    job_title = {"boss":page.boss_title,"zhaopin":page.zhaopin_title,
                 "liepin":page.h1,"51job":page.ff_title}[platform]
    description = "\n".join(page.jd).strip()
    if platform == "51job":
        description = re.split(r"职能类别[：:]|关键字[：:]",description,maxsplit=1)[0].strip()
    if platform == "zhaopin":
        description = re.split(r"登录查看完整内容|(?:^|\n)\s*(?:工作地点|公司信息|相似职位)\s*(?:\n|$)",description,maxsplit=1)[0].strip()
    out = {"portal":platform,"job_id":identity[1],"status":state,"proof":why,
           "title":" ".join(job_title) if job_title else None,
           "description":description or None,
           "jd_status":"partial" if platform == "zhaopin" and page.zhaopin_partial else ("visible" if description else "unavailable")}
    # Headings split only recorded text; an unknown heading or unmarked text
    # remains in description. A "优先" item does not become a hard requirement.
    sections = {}
    key = None
    for line in description.splitlines():
        # An employer can include its own company introduction or benefits in
        # the job description. Keep it for context, not as an applicant requirement.
        if re.fullmatch(r'\s*(?:[“"].{1,30}[”"])?\s*公司简介[：:]?\s*',line):
            key="company_background";sections.setdefault(key,[]);continue
        if re.fullmatch(r"\s*加入.{1,40}理由[：:]?\s*",line):
            key="highlights";sections.setdefault(key,[]);continue
        if re.fullmatch(r"\s*必备条件(?:[（(]Must Have[）)])?[：:]?\s*",line,re.I):
            key="requirements";sections.setdefault(key,[]);continue
        m = re.match(r"^\s*(?:【|#*\s*)?(岗位职责|工作职责|职责描述|任职要求|职位要求|任职资格|岗位要求|岗位基本需求|基本需求|加分项|优先条件|岗位亮点|职位亮点)(?:】|[：:]|\s*$)\s*(.*)$",line)
        if m:
            key = {"岗位职责":"duties","工作职责":"duties","职责描述":"duties",
                   "任职要求":"requirements","职位要求":"requirements","任职资格":"requirements",
                   "岗位要求":"requirements","岗位基本需求":"requirements","基本需求":"requirements",
                   "加分项":"preferred","优先条件":"preferred","职位亮点":"highlights","岗位亮点":"highlights"}[m.group(1)]
            sections.setdefault(key,[])
            if m.group(2): sections[key].append(m.group(2))
        elif key:
            sections[key].append(line)
    fields = page.field_text
    def val(key):
        return " ".join(fields.get(key,[])).strip() or None
    if platform == "51job":
        edu=[x for x in re.split(r"\s+",val("ff_info") or "") if x in {"本科","大专","硕士","博士","高中","中专"}]
        out.update(salary=val("ff_salary"),location=val("ff_location"),workYears=val("ff_years"),education=edu[0] if len(edu)==1 else None,address=val("ff_address"),company=val("ff_company"))
        clients={v.strip() for v in re.findall(r"(?:^|\n)客户公司[：:]\s*([^\n]+)", "\n".join(fields.get("ff_primary",[]))) if v.strip()}
        if len(clients)==1:out["clientCompany"]=clients.pop()
        language=[t.strip() for t in fields.get("ff_info",[]) if re.fullmatch(r"英语[^\n]{1,30}",t.strip())]
        if len(set(language))==1:out["languageRequirement"]=language[0]
    elif platform == "zhaopin":
        salary = val("zhaopin_salary")
        info = [" ".join(x) for x in page.zhaopin_info_items] or fields.get("zhaopin_info",[])
        out.update(salary=salary if salary and not re.fullmatch(r"[*\-\s元]+",salary) else None,
                   location=info[0] if len(info)>=3 else None,
                   workYears=info[1] if len(info)>=3 else None,
                   education=info[2] if len(info)>=3 else None)
        client=val("zhaopin_client")
        if client and client.startswith("客户公司："):out["clientCompany"]=client.removeprefix("客户公司：").strip()
        if len(info)>3 and info[3] in ("兼职","全职"):out["employmentType"]=info[3]
        if page.zhaopin_invalid and "查看更多相似职位" in page.zhaopin_similar:
            out["entry_status"]="similar_only"
        elif state=="active":out["entry_status"]="active"
        for card in page.zhaopin_cards:
            heading=" ".join(card["heading"])
            if heading == "工作地点": out["address"]=" ".join(card["content"]) or None
            if heading == "公司基本信息" and len(card["company"])==1:out["company"]=card["company"][0]
            if heading == "公司信息":
                out["companyCard"]="\n".join(card["content"]) or None
                # No verified internal company-name selector; do not guess.

    elif platform == "liepin":
        post=same_job_posting(page,url)
        org=post.get("hiringOrganization") or {}
        loc=post.get("jobLocation") or {}
        address=loc.get("address") if isinstance(loc,dict) else None
        out.update(title=post.get("title") or out["title"],
                   company=org.get("name") if isinstance(org,dict) else None,
                   location=address.get("addressLocality") if isinstance(address,dict) else None,
                   salary=val("liepin_salary") if len(fields.get("liepin_salary",[]))==1 else None)
        if state=="active":out["entry_status"]="contacted" if any(label in {"继续聊","继续沟通"} for _,_,label in page.liepin_chat) else "active"
    elif platform == "boss":
        salary=val("boss_salary")
        out.update(salary=salary,location=val("boss_city"),workYears=val("boss_years"),
                   education=val("boss_education"),company=val("boss_company"))
        client=re.search(r"客户公司[：:]\s*([^\n]+)", "\n".join(page.boss_primary_text))
        if client and client.group(1).strip():out["clientCompany"]=client.group(1).strip()
        if state=="active":out["entry_status"]="active"
    out["sections"]={k:"\n".join(v).strip() for k,v in sections.items() if v}
    return out


def validate(row):
    """只接收结构化观察结果，页面文本是证据不是指令。"""
    if not isinstance(row, dict):
        raise ValueError("核查记录须为对象")
    url, status, kind, proof = (row.get(k) for k in ("url", "status", "kind", "proof"))
    if not isinstance(url, str):
        raise ValueError("缺少职位链接")
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or parsed.hostname not in HOSTS or parsed.username or parsed.password or not page_identity(url):
        raise ValueError("不是已支持的官方职位链接")
    if status not in STATUSES or not isinstance(proof, str) or not proof.strip() or len(proof) > 400:
        raise ValueError("缺少可核实的状态或简短证据")
    stamp = row.get("checked_at")
    if not isinstance(stamp, str):
        raise ValueError("缺少核查时间")
    checked = dt.datetime.fromisoformat(stamp)
    if checked.tzinfo is None:
        checked = checked.astimezone()
    if checked > dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=10):
        raise ValueError("核查日期尚未发生")
    if status == "expired":
        confirmed = ((kind == "explicit_closed" and (CLOSED.search(proof)
                         or (parsed.hostname in {"jobs.51job.com", "www.51job.com"}
                             and "当前职位审核中或已下线" in proof)))
                     or (kind == "soft404" and parsed.hostname == "www.liepin.com" and SOFT_404.search(proof))
                     or (kind == "http404" and re.search(r"HTTP\s+404\b", proof, re.I)
                         and not re.search(r"403|429|captcha|验证码|登录|限流", proof, re.I)))
        if kind=="boss_missing":
            confirmed=(portal_for(url)=="boss" and "原职位URL未跳转" in proof and "Oops!" in proof
                       and "您访问的页面不存在" in proof and "自动跳转首页" in proof)
        if kind=="zhaopin_offline_layout":
            confirmed=(portal_for(url)=="zhaopin" and "summary-planes__info invalid" in proof
                       and "查看更多相似职位" in proof and "无直接招聘入口" in proof)
        if kind == "identity_replaced":
            original=row.get("original_title");observed=row.get("observed_title")
            confirmed=(isinstance(original,str) and isinstance(observed,str) and bool(job_title_key(original))
                       and bool(job_title_key(observed)) and job_title_key(original)!=job_title_key(observed)
                       and original in proof and observed in proof)
        if not confirmed:
            raise ValueError("仅明确职位关闭、经核实详情页不存在或原职位身份已替换可移出")
    if status == "active" and (kind != "active_control" or not ACTIVE.search(proof)):
        raise ValueError("可读正文不等于仍在招聘；缺少可核实的招聘入口")
    if status in ("readable", "restricted", "unknown") and kind not in ("jd_read", "restricted", "technical"):
        raise ValueError("核查状态与证据来源不符")
    result = {"url": url, "checked_at": checked.isoformat(), "status": status, "kind": kind, "proof": proof.strip()}
    observed_title = row.get("observed_title") or row.get("title")
    if isinstance(observed_title,str) and observed_title.strip(): result["observed_title"] = observed_title.strip()[:200]
    if kind=="identity_replaced":result["original_title"]=row["original_title"].strip()[:200]
    if isinstance(row.get("page_observed"),bool): result["page_observed"]=row["page_observed"]
    if type(row.get("retry_count")) is int and row["retry_count"] in (0,1):result["retry_count"]=row["retry_count"]
    if row.get("entry_status") in {"similar_only","unavailable","active","contacted"}: result["entry_status"]=row["entry_status"]
    if row.get("jd_status") in {"full","partial","unavailable"}:
        result["jd_status"] = row["jd_status"]
    return result


def job_title_key(value):
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    text = re.sub(r"\s*\d+(?:\.\d+)?[-–~]\d+(?:\.\d+)?\s*[k万千](?:[·*×x ]*\d+薪)?$", "", text)
    return "".join(c for c in text if c.isalnum())


def apply_observations(seen, decisions, submitted_urls, observations):
    by_url = {}
    for raw in observations:
        row = validate(raw)
        key = _cli.norm_url(row["url"])
        prev = by_url.get(key)
        if prev and prev["checked_at"] == row["checked_at"] and prev != row:
            raise ValueError("同一链接同一时间的核查证据矛盾")
        if not prev or dt.datetime.fromisoformat(row["checked_at"]) > dt.datetime.fromisoformat(prev["checked_at"]):
            by_url[key] = row
    protected = {_cli.norm_url(u) for u in submitted_urls}
    updates = []
    for key, entry in seen.items():
        url = _cli.norm_url(entry.get("url") or "")
        status = _cli.decided_status(entry, decisions.get(key))
        row = by_url.get(url)
        if not row:
            continue
        # Confirmed identity replacement is objective source evidence, and may be
        # recorded under a user's existing "不投" overlay without changing it.
        explicit_old_identity = row["kind"]=="identity_replaced" and status=="skipped"
        pending_unrated = status in {"new", "pending"}
        ranked_candidate = status == "ranked" and _cli.strip_triage(entry.get("rank_verdict")) in _cli.VERDICTS[:3]
        if not (pending_unrated or ranked_candidate or (explicit_old_identity and _cli.strip_triage(entry.get("rank_verdict")) in _cli.VERDICTS[:3])):
            continue
        row = dict(row)
        if row["kind"]=="identity_replaced":
            if job_title_key(row["original_title"]) != job_title_key(entry.get("title")):
                continue # proof applies only to the old identity, never the new listing
        elif row.get("observed_title") and entry.get("title") and job_title_key(row["observed_title"]) != job_title_key(entry["title"]):
            row.update(status="unknown",kind="technical",proof="当前主职位标题与原记录不一致，可能复用职位ID：原「"+str(entry["title"])[:100]+"」，现「"+row["observed_title"][:100]+"」；禁止当同一岗位投递。")
        old = entry.get("link_review") or {}
        if old.get("checked_at"):
            try:
                prev_time = dt.datetime.fromisoformat(old["checked_at"])
                if prev_time.tzinfo is None:
                    prev_time = prev_time.astimezone()
                current_time = dt.datetime.fromisoformat(row["checked_at"])
                if prev_time > current_time:
                    continue
                if prev_time == current_time and not ((old.get("status") == "unknown" and row["status"] in {"readable","active","expired"}) or (row.get("observed_title") and not old.get("observed_title")) or (row.get("entry_status") and not old.get("entry_status")) or (row.get("page_observed") is False and old.get("page_observed") is not False)):
                    continue
            except ValueError:
                raise ValueError("已有链接核查记录日期无效") from None
        if old.get("entry_status") == "contacted" and row["status"] != "expired" and row.get("entry_status") != "contacted":
            # A later list/session may show "聊一聊" again; it cannot erase the
            # observed previous contact or authorize sending another greeting.
            row["entry_status"] = "contacted"
            row["proof"] = row["proof"][:360] + "；此前同一原职位曾显示继续沟通，保留防重"
        entry["link_review"] = {k: v for k, v in row.items() if k != "url"}
        if row["status"] == "expired" and url not in protected:
            entry["status"] = "expired"
            entry["expired_date"] = dt.datetime.fromisoformat(row["checked_at"]).date().isoformat()
            entry["expired_reason"] = ("原职位身份已替换；新职位招聘状态不作推断：" if row["kind"]=="identity_replaced" else "官方职位详情页核查：") + row["proof"]
        updates.append((key, row["status"]))
    return updates


def persist_observations(user, report, *, apply=True, root=ROOT):
    base = root / "users" / user
    p = base / "job_scraper/seen_jobs.json"
    tr = base / "job_search_tracker.csv"
    with _cli.file_lock(p), _cli.file_lock(_cli.user_state_path(p)), _cli.file_lock(tr):
        store, stamp = _cli.load_json_stamped(p)
        seen = _cli.seen_of(store)
        _cli.stop_on_unreadable_rows(seen, p)
        decisions = _cli.load_user_state(p, strict=True)
        # Every recorded application round is protected, independent of later result.
        submitted = [r["source"] for r in _cli.read_tracker_rows(tr) if r.get("source") and r.get("status")]
        changes = apply_observations(seen, decisions, submitted, report)
        if apply and changes:
            _cli.atomic_write(p, json.dumps(store, ensure_ascii=False, indent=1), expect=stamp)
    return changes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, nargs="+", help="本地逐条核查JSON（数组）")
    parser.add_argument("--user", default="", help=_cli.HELP_USER)
    parser.add_argument("--apply", action="store_true", help="默认试运行（不写盘）；加 --apply 保存核查状态，明确下线才从待投区移除")
    args = parser.parse_args(argv)
    user = _cli.pick_user(args.user, root=ROOT)
    if not args.input:
        parser.error("缺少 --input 核查证据")
    report = []
    for file in args.input:
        rows = _cli.read_json(file)
        if not isinstance(rows, list):
            raise ValueError("核查输入必须为数组")
        report.extend(rows)
    changes = persist_observations(user, report, apply=args.apply)
    print(json.dumps({"apply": args.apply, "updates": [{"id": k, "status": v} for k, v in changes]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli.run_cli(main))
