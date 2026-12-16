"""按投递记录生成离线报表，不修改原数据。"""
import argparse
from collections import Counter
from datetime import date
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
import webbrowser

import _cli
import build_dashboard as dashboard
from export_web_data import outcome_stats
import followups
import tracker

ROOT = Path(__file__).resolve().parents[1]
LABELS = ("已投递", "面试中", "拿到 offer", "入职了", "挂了 / 没下文")
COLORS = ("#3b82f6", "#f59e0b", "#8b5cf6", "#22c55e", "#ef4444")
STATES = dict(zip(("applied", "interview", "offer", "hired"), LABELS))
STATES.update({key: LABELS[-1] for key in tracker.FINAL_STATUSES if key != "hired"})


def summary(rows):
    counts = Counter(STATES[row["status"]] for row in rows)
    stages = [counts[k] for k in LABELS]
    interviews = sum(row["status"] in dashboard._INTERVIEW_STATUSES for row in rows)
    funnel = dict(zip(LABELS[:4], [len(rows), interviews, sum(stages[2:4]), stages[3]]))
    jobs = [{"applied": row, "company": row.get("company"),
             "viaHeadhunter": row.get("via_headhunter")} for row in rows]
    feedback = outcome_stats(jobs, rows)
    resolved = stages[3] + stages[4]
    early = feedback["repliedRate"] is None
    return {"total": len(rows), "states": dict(zip(LABELS, stages)), "funnel": funnel,
            "reply": feedback["repliedRate"],
            "pass": None if early else round(100 * funnel[LABELS[1]] / len(rows)),
            "closed": None if early or not resolved else round(100 * stages[4] / resolved)}


def period(row):
    raw = row.get("date", "").strip()
    day = followups.parse_date(raw)
    if day:
        return f"{day.year} 年第 {(day.month - 1) // 3 + 1} 季度"
    return raw + " 年" if re.fullmatch(r"\d{4}", raw) else "日期不详"


def chart(title, counts, ring=False):
    items = list(counts.items())
    total, maximum = sum(counts.values()), max(counts.values(), default=0) or 1
    desc = escape("，".join(f"{key} {n}" for key, n in items))
    height = max(150, len(items) * 32)
    parts = [f'<section><h3>{title}</h3><svg role="img" aria-label="{desc}" viewBox="0 0 480 {height}">']
    offset = 0
    for i, (name, n) in enumerate(items):
        y = 24 + i * 32
        label = escape(name if len(name) < 17 else name[:15] + "…")
        parts.append(f'<g><title>{escape(name)} · {n}</title>')
        if ring:
            length = 100 * n / (total or 1)
            parts.append(f'<circle cx="90" cy="80" r="58" fill="none" stroke="{COLORS[i]}" '
                         f'stroke-width="22" pathLength="100" stroke-dasharray="{length} {100-length}" '
                         f'stroke-dashoffset="{-offset}"/><rect x="200" y="{y-11}" width="10" height="10" fill="{COLORS[i]}"/>')
            offset += length
        else:
            parts.append(f'<rect x="255" y="{y-13}" rx="4" width="{175*n/maximum}" height="14" fill="#3972cc"/>')
        parts.append(f'<text x="{220 if ring else 0}" y="{y}">{label}</text>'
                     f'<text x="475" y="{y}" text-anchor="end">{n}</text></g>')
    return "".join(parts) + "</svg></section>"


def rates(data):
    def fmt(key):
        value = data[key]
        return "还没有" if value is None else f"{value}%"
    return f'回复率 {fmt("reply")}　过简历关 {fmt("pass")}　拒绝率 {fmt("closed")}'


def option_list(name, values):
    return f'<select aria-label="{name}"><option value="">全部{name}</option>' + "".join(
        f"<option>{escape(v)}</option>" for v in sorted(set(values))) + "</select>"


def table_row(row):
    notes = row.get("notes") or ""
    url = (row.get("source") or "").strip()
    link = "—"
    try:
        parsed = urlsplit(url)
        if parsed.scheme in ("http", "https") and parsed.hostname and not parsed.username:
            link = f'<a rel="noopener noreferrer" target="_blank" href="{escape(url)}">查看</a>'
    except ValueError:
        pass
    cells = "".join(f'<td>{escape(row.get(key) or "—")}</td>'
                    for key in ("date", "company", "role", "sector", "channel"))
    idx = LABELS.index(STATES[row["status"]])
    short = notes[:80] + ("…" if len(notes) > 80 else "")
    return (f'<tr>{cells}<td><span style="border-color:{COLORS[idx]}">{LABELS[idx]}</span></td>'
            f'<td title="{escape(notes)}">{escape(short) or "—"}</td><td>{link}</td></tr>')


STYLE = """
body{margin:auto;padding:3vw;max-width:1180px;background:#f3f6fb;color:#142846;font:15px/1.6 system-ui}
header,.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:16px}
header{grid-template-columns:repeat(auto-fit,minmax(125px,1fr))}
section,article{background:white;border-radius:12px;padding:18px;box-shadow:0 3px 14px #223a5510}
article,span{border-left:4px solid;padding-left:10px}span{white-space:nowrap}strong{display:block;font-size:26px}
svg{width:100%;fill:#263952}input,select{padding:9px;margin:6px;border:1px solid #bdcbdd;border-radius:6px}
table{width:100%;border-collapse:collapse;text-align:left}td,th{padding:10px;overflow-wrap:anywhere;min-width:5em}
tr:nth-child(even){background:#f1f5fa}footer{margin-top:24px;color:#526885}a{color:#205ca7}
"""
FILTER = """
const [state,industry]=document.querySelectorAll('select'),search=document.querySelector('input');
document.addEventListener('input',()=>{
  for(const row of document.querySelectorAll('tbody tr')){
    const c=Array.from(row.cells,cell=>cell.textContent);
    row.hidden=(state.value && state.value!==c[5]) || (industry.value && industry.value!==c[3]) ||
      !c.slice(1,4).join(' ').toLowerCase().includes(search.value.trim().toLowerCase());
  }
});
"""


def archive_context(apps, rows):
    """只把唯一匹配的已结案记录并入备注，其余单列，不改变漏斗分母。"""
    if apps.resolve() != apps:
        raise ValueError("归档路径无效")
    def key(company, role):
        return tuple(re.sub(r"[\W_]+", "", s.casefold()) for s in (company, role))

    targets = {}
    for row in rows:
        targets.setdefault(key(row.get("company", ""), row.get("role", "")), []).append(row)
    notes = []
    for path in sorted(apps.glob("*/job-outcome.md")):
        if path.resolve() != path or not path.is_file():
            raise ValueError("请先核对归档链接")
        text = path.read_text(encoding="utf-8-sig")
        header = text.split("\n## ", 1)[0]
        status = re.search(r"^\*\*状态[：:]\*\*[ \t]*(.+)$", header, re.M)
        if not status or status[1].strip().lower() not in tracker.FINAL_STATUSES:
            continue
        match = re.search(r"^# 投递结果[：:][ \t]*(.+?)\s+—\s+(.+)$", header, re.M)
        pair = key(*match.groups()) if match else ("", "")
        stages = re.findall(r"^[-*] \[[xX]\] (.+)$", text.split("\n## 记录")[0], re.M)
        history = re.search(r"^## 记录[ \t]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
        detail = " · ".join(filter(None, [*stages, history[1].strip() if history else ""]))
        if detail and all(pair) and len(targets.get(pair, [])) == 1:
            row = targets[pair][0]
            row["notes"] = " · ".join(filter(None, (row.get("notes"), detail)))
        elif detail:
            notes.append(f"{path.parent.name} · {detail}")
    return notes


def render(rows, entries, today, apps=None):
    groups = dashboard.report_groups(rows, entries)
    rows = groups["overall"]
    if not rows:
        raise ValueError("还没有投递记录，请先跑 /job-outcome")
    for row in rows:
        row["status"] = row["status"].strip().lower()
        if row["status"] not in STATES:
            raise ValueError("无法识别投递状态，请先核对记录")
    unlinked = archive_context(apps, rows) if apps else []
    extra = ("<h2>未对应到唯一投递的归档</h2>" + "".join(f"<p>{escape(s)}</p>" for s in unlinked)
             if unlinked else "")
    data = summary(rows)
    direct = groups["direct"]
    comparison = rates(summary(direct)) if groups["show_direct_rates"] else f"直招只有 {len(direct)} 个，还不够下结论"
    cards = {"总投递": len(rows), **data["states"]}
    header = "".join(f'<article style="border-color:{color}"><strong>{n}</strong>{label}</article>'
                     for (label, n), color in zip(cards.items(), ("#142846", *COLORS)))
    sectors = Counter(r["sector"] for r in rows)
    kind = {True: "猎头代招", False: "企业直招", None: "判不出"}
    charts = [chart("状态分布", data["states"], True), chart("按行业", sectors),
              chart("按渠道", Counter(r["channel"] or "未标注渠道" for r in rows)),
              chart("谁在招", Counter(kind[r["via_headhunter"]] for r in rows)),
              chart("投递漏斗", data["funnel"]), chart("按时间", Counter(period(r) for r in rows))]
    rows.sort(key=lambda r: (-(followups.parse_date(r.get("date")) or date.min).toordinal(),
                             r.get("company", "")))
    html = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>投递回顾</title>
<style>{STYLE}</style><h1>投递回顾</h1><header>{header}</header>
<p>整体　{rates(data)}</p><p>直招　{comparison}</p>
<div class="grid">{''.join(charts)}</div><h2>投递记录</h2>
{option_list('状态', LABELS)}{option_list('行业', sectors)}<input type="search" aria-label="搜索" placeholder="公司、岗位或行业">
<section style="overflow:auto"><table><thead><tr>{''.join('<th>'+v+'</th>' for v in '日期 公司 岗位 行业 渠道 状态 备注 来源'.split())}</tr></thead>
<tbody>{''.join(map(table_row, rows))}</tbody></table></section>{extra}
<footer>由 ai-job-search 生成 · {today.isoformat()}</footer><script>{FILTER}</script></html>"""
    return html, data


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--user", help=_cli.HELP_USER)
    ap.add_argument("output", nargs="?")
    ap.add_argument("--open", action="store_true")
    args = ap.parse_args(argv)
    user = _cli.pick_user(args.user or "", root=ROOT)
    base = ROOT / "users" / user
    try:
        cols, raw = tracker.load(base / "job_search_tracker.csv")
        if raw and not {"status", "company", "role"}.issubset(cols):
            ap.error("投递记录缺少状态、公司或岗位列")
        rows = [r for r in raw if r["status"].strip()]
        if not rows:
            print("还没有投递记录，请先跑 /job-outcome")
            return 0
        entries = _cli.seen_of(_cli.read_json(base / "job_scraper/seen_jobs.json", default={}))
        html, data = render(rows, entries, date.today(), base / "documents/applications")
        path = Path(args.output).expanduser().absolute() if args.output else base / "reports/application-dashboard.html"
        if path.suffix.lower() not in (".html", ".htm") or path.resolve() != path:
            ap.error("请指定没有链接跳转的 HTML 文件路径")
        if path.is_relative_to(ROOT / "users") and not path.is_relative_to(base):
            ap.error("不能写入其他用户目录")
        path.parent.mkdir(parents=True, exist_ok=True)
        _cli.atomic_write(path, html)
        print(path)
        print(json.dumps(data["states"], ensure_ascii=False), rates(data))
        if args.open and not webbrowser.open(path.as_uri()):
            print("未能自动打开，请用浏览器查看上面的文件")
    except (OSError, ValueError, KeyError) as exc:
        ap.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli.run_cli(main))
