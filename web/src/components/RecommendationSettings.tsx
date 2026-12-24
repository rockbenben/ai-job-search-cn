import { useEffect, useState } from "react";
import type { Portal } from "../types";
import { Cmd } from "./Cmd";
import { postRecommendation } from "../data/excluded";

function RecommendationRow({ portal, live, onChanged }: {portal: Portal; live: boolean; onChanged?: () => void}) {
  const [saved, setSaved] = useState(portal.recommendationUrl ?? null);
  const [draft, setDraft] = useState(portal.recommendationUrl ?? "");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    setSaved(portal.recommendationUrl ?? null);
    setDraft(portal.recommendationUrl ?? "");
  }, [portal.recommendationUrl]);
  const submit = async (value: string) => {
    if (!live || busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await postRecommendation(portal.name, value.trim());
      setSaved(result.url ?? null);
      setDraft(result.url ?? "");
      setNotice("已保存");
      onChanged?.();
    } catch (error) {
      setError(error instanceof Error ? error.message : "没保存成功，请刷新后重试");
    } finally { setBusy(false); }
  };
  return <div className="recommendation-row">
    <div className="recommendation-title">
      <b>{portal.name === "BOSS" ? "BOSS 直聘" : portal.name === "智联" ? "智联招聘" : portal.name}</b>
      <span className={saved ? "recommendation-state" : "recommendation-state missing"}>
        {saved ? saved === portal.recommendationDefaultUrl ? "默认推荐页" : "已配置" : "未配置"}
      </span>
      {saved && /^https:\/\//i.test(saved) && <a href={saved} target="_blank" rel="noopener noreferrer">打开推荐页 ↗</a>}
    </div>
    {!saved && portal.name === "智联" && <p className="recommendation-hint">先登录智联招聘，进入推荐页选择符合自己的条件，再复制浏览器地址粘贴保存。</p>}
    {live ? <form className="recommendation-form" onSubmit={(e) => { e.preventDefault(); void submit(draft); }}>
      <input type="url" aria-label={`${portal.name}推荐页地址`} value={draft}
        placeholder={portal.name === "智联" ? "登录并选择推荐条件后的完整网页地址" : "粘贴该网站的推荐页地址"}
        onChange={(e) => { setDraft(e.target.value); setNotice(""); setError(""); }} disabled={busy} />
      <button type="submit" className="portal-unblock" disabled={busy || !draft.trim() || draft.trim() === saved}>保存</button>
      <button type="button" className="portal-unblock" disabled={busy || (saved === (portal.recommendationDefaultUrl ?? null) && draft === (saved ?? ""))}
        onClick={() => void submit("")}>{portal.recommendationDefaultUrl ? "恢复默认" : "清除配置"}</button>
    </form> : saved && <p className="recommendation-hint recommendation-url">{saved}</p>}
    {busy && <p className="recommendation-hint" role="status">正在保存…</p>}
    {notice && <p className="recommendation-hint" role="status">{notice}</p>}
    {error && <p className="portal-err-banner" role="alert">{error}</p>}
  </div>;
}

export function RecommendationSettings({ portals, live, onChanged }: {portals: Portal[]; live: boolean; onChanged?: () => void}) {
  // 旧快照缺字段时，不虚构默认地址或展示无法落盘的新配置。
  const supported = portals.filter((p) => p.recommendationUrl !== undefined || p.recommendationDefaultUrl !== undefined);
  if (!supported.length) return null;
  return <section className="recommendation-settings" aria-label="平台推荐页设置">
    <div className="sec-head"><span className="kicker">平台推荐页设置</span>
      <span className="sec-note">{supported.filter((p) => p.recommendationUrl).length}/{supported.length} 家已配置</span></div>
    <p className="recommendation-hint">个性化推荐入口与上方关键词搜索渠道开关独立。保存地址仅更新配置，不会立即抓取。</p>
    {supported.map((p) => <RecommendationRow key={p.name} portal={p} live={live} onChanged={onChanged} />)}
    {!live && <p className="portal-foot">修改配置请通过本地服务打开总览： <Cmd>python tools/serve.py</Cmd></p>}
  </section>;
}
