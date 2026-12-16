"""招聘网页上可复核的搜索条件、工作城市和正文范围。"""
import re
from urllib.parse import parse_qs, urlencode, urlsplit


DOMAINS = {"猎聘": "liepin.com", "BOSS": "zhipin.com", "智联": "zhaopin.com", "前程无忧": "51job.com"}


def liepin_search_link(raw, query):
    """只重建已观察到的官方关键词、城市搜索，不复制会话参数。"""
    if not isinstance(raw, str) or not isinstance(query, str) or not query.strip():
        return None
    try:
        url = urlsplit(raw)
    except ValueError:
        return None
    if (url.scheme != "https" or url.netloc != "www.liepin.com"
            or url.path.rstrip("/") != "/zhaopin"):
        return None
    params = parse_qs(url.query, keep_blank_values=True)
    if params.get("key") != [query]:
        return None
    filters = {}
    for name in ("city", "dq"):
        if name in params:
            if len(params[name]) != 1 or not re.fullmatch(r"[0-9]{3,9}", params[name][0]):
                return None
            filters[name] = params[name][0]
    return "https://www.liepin.com/zhaopin/?" + urlencode({**filters, "key": query})


def verified_search(evidence, site, query, city, rows):
    if not isinstance(evidence, dict):
        return False
    try:
        url = urlsplit(str(evidence.get("url") or ""))
        host = url.hostname or ""
        if url.username is not None or url.port == 0:
            return False
    except ValueError:
        return False
    if site not in DOMAINS or not isinstance(query, str) or not isinstance(city, str):
        return False
    domain = DOMAINS[site]
    params = parse_qs(url.query, keep_blank_values=True)
    query_key = {"BOSS": "query", "智联": "kw", "前程无忧": "keyword", "猎聘": "key"}[site]
    if not url.path.strip("/") and query_key not in params:
        return False
    if site == "BOSS" and url.path.rstrip("/") == "/web/geek/jobs" and query_key not in params:
        return False
    if query_key in params and params[query_key] != [query]:
        return False
    return (url.scheme in ("http", "https") and (host == domain or host.endswith("." + domain))
            and bool(query.strip()) and evidence.get("query") == query
            and bool(city.strip()) and evidence.get("city") == city
            and evidence.get("state") == ("results" if rows else "empty"))


def title_city_conflict(title, location):
    card_city = re.split(r"[·\s/－-]", str(location or "").strip())[0].removesuffix("市")
    if not card_city:
        return None
    # 只采用明确标注的工作城市。公司名、客户城市、可选城市都不能证明实际驻地。
    match = re.search(r"(?:岗位base|(?<![a-z])base|工作地点|常驻地|办公地点)\s*[：:在]?\s*"
                      r"([\u4e00-\u9fff]{2,7}?)(?:市)?(?=[）)】\]，,。;；]|$)", str(title or ""), re.I)
    if not match or re.search(r"[/／、或和与]|均可|可选", match[1]):
        return None
    city = match[1]
    if city == card_city or city.startswith(card_city) or not re.fullmatch(
        r"(?:北京|上海|天津|重庆|广州|深圳|杭州|南京|苏州|成都|武汉|西安|长沙|合肥|"
        r"郑州|青岛|宁波|无锡|厦门|福州|济南|佛山|东莞|大连|沈阳|哈尔滨|长春|昆明|"
        r"南宁|南昌|贵阳|海口|珠海|石家庄|太原|兰州|乌鲁木齐|呼和浩特)$", city
    ):
        return None
    return {"card": str(location), "title": match[0]}


def search_counts(rows, city):
    locations = [str(r.get("location") or "").strip() for r in rows]
    title_conflicts = [title_city_conflict(r.get("title"), loc) for r, loc in zip(rows, locations)]
    rated = [r["directionMatch"] for r in rows if type(r.get("directionMatch")) is bool]
    return {"total": len(rows), "cityMatch": sum(bool(loc) and not conflict and
            (city == "全国" or loc.startswith(city.removesuffix("市")))
            for loc, conflict in zip(locations, title_conflicts)),
            "cityUnknown": sum(not loc or bool(conflict) for loc, conflict in zip(locations, title_conflicts)),
            "roleMatch": sum(rated), "roleUnknown": len(rows) - len(rated)}
