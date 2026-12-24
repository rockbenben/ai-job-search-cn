import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Cmd } from "./components/Cmd";
import { JobPrefs } from "./components/JobPrefs";
import { HrAnswers } from "./components/HrAnswers";
import { CommandBook } from "./components/CommandBook";
import { BaseResume } from "./components/BaseResume";
import { ResumeRead } from "./components/ResumeRead";
import { JobReadout, JobStatusProvider } from "./components/JobReadout";
import { App as AntApp, Button, Collapse, Input, Select, ConfigProvider, Modal } from "antd";
import zhCN from "antd/locale/zh_CN";
import { cockpitComponents, getCockpitTheme, type ThemeMode } from "./theme/tokens";
import { Shortlist, ShelvedList, plainVerdict, matchesJobSearch } from "./components/Shortlist";
import { CodeToolProvider } from "./context/CodeToolContext";
import { OutcomeStatsPanel, sayRate } from "./components/OutcomeStats";
import { HidePrefs } from "./components/HidePrefs";
import { loadHidden, saveHidden, isHidden, compile, appliedCompanySet,
  EMPTY as EMPTY_HIDDEN } from "./data/hidden";
import { GATE_FAIL, type Job } from "./types";
import { loadSnapshot, type Snapshot } from "./data/load";
import { Portals, blockNeedsYou } from "./components/Portals";
import { verificationNotice } from "./data/portal-verification";
import {
  hasServer, loadDelta, saveDelta, deltaFrom, applyDelta, postSkip, postRestore,
  postExpire,
  postHrAnswer,
} from "./data/excluded";
import "./theme/cockpit.css";

function readInitialTheme(): ThemeMode {
  try {
    return window.localStorage?.getItem("job_dashboard_theme") === "dark" ? "dark" : "light";
  } catch {
    return "light";
  }
}

/**
 * 求职总览 · 晴纸工作台
 *
 * 宽屏采用左列表 + 右详情分栏，进度与工具区置于下方，顶栏直达告警、主题切换与用户管理；
 * 窄屏自动切换为单栏列表 + 行内展开。
 *
 * 屏幕上的措辞一律用求职者自己会说的话。`workflows/` 里的框架词
 * （硬门、能力边界、四维、台账）是给 AI 看的，不往界面上搬——见 types.ts 顶部说明。
 */
export default function App() {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [selectedId, setSelectedId] = useState("");
  const latestRequest = useRef(0);
  const refreshAnd = useCallback(async (next?: string) => {
    const request = ++latestRequest.current;
    const s = await loadSnapshot();
    if (request !== latestRequest.current) return;
    setSnap(s);
    if (next !== undefined) setSelectedId(next);
  }, []);
  useEffect(() => {
    void refreshAnd();
  }, [refreshAnd]);

  const [themeMode, setThemeMode] = useState<ThemeMode>(readInitialTheme);
  useEffect(() => {
    document.documentElement.dataset.theme = themeMode;
    try {
      window.localStorage?.setItem("job_dashboard_theme", themeMode);
    } catch {
      // 隐私模式下忽略写入失败
    }
  }, [themeMode]);

  const [isNarrowSplit, setIsNarrowSplit] = useState(
    () => typeof window !== "undefined" && window.matchMedia?.("(max-width: 1024px)").matches,
  );
  useEffect(() => {
    const mq = window.matchMedia?.("(max-width: 1024px)");
    if (!mq) return;
    const on = (e: MediaQueryListEvent) => setIsNarrowSplit(e.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  const split = !isNarrowSplit;

  const [justActed, setJustActed] = useState<Set<string>>(new Set());
  const [justExpired, setJustExpired] = useState<Set<string>>(new Set());
  const [hidden, setHidden] = useState(EMPTY_HIDDEN);
  const setHiddenSaved = (p: typeof hidden) => { setHidden(p); saveHidden(p, activeUser); };

  const afterStatus = (advance?: boolean, id?: string,
                       phase?: "now" | "settled") => {
    if (phase !== "settled" && id) {
      setJustActed((prev) => {
        const next = new Set(prev);
        if (advance) next.add(id);
        else next.delete(id);
        return next;
      });
    }
    if (phase !== "settled" && id) setSelectedId(advance ? nextInList(id) : id);
    if (phase === "now") return;
    return refreshAnd();
  };

  const jobs = snap?.jobs ?? [];
  const { pipeline, envItems, nextStep, activeUser, allUsers, parked } = snap ?? {
    pipeline: [], envItems: [], nextStep: { text: "" }, activeUser: "",
    allUsers: [], parked: 0,
  };
  useEffect(() => {
    if (activeUser) setHidden(loadHidden(activeUser));
  }, [activeUser]);

  const portals = snap?.portals ?? [];
  const nextCheck = portals.find((p) => p.enabled && p.liepinHealth)?.liepinHealth?.next;
  useEffect(() => {
    if (!nextCheck || !window.__API_TOKEN__) return;
    const timer = window.setInterval(() => {
      if (Date.now() >= Date.parse(nextCheck)) void refreshAnd();
    }, 60_000);
    return () => window.clearInterval(timer);
  }, [nextCheck, refreshAnd]);
  //: 有网站被平台拦住 —— 只用来点亮按钮上那枚标记，不弹窗、不自动展开；宽屏首屏就能看到，比原来更靠前。
  const jobPrefs = snap?.prefs ?? [];
  const [desk, setDesk] = useState<string | null>(null);
  const prefOff = useMemo(
    () => new Set(jobPrefs.filter((p) => !p.enabled).map((p) => p.key)),
    [jobPrefs]);
  const passesPrefs = useCallback(
    (j: Job) => prefOff.size === 0 || !(j.prefTags ?? []).some((t) => prefOff.has(t)),
    [prefOff]);
  const [userPanel, setUserPanel] = useState(false);

  useEffect(() => {
    if (!userPanel) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setUserPanel(false);
    const onDown = (e: MouseEvent) => {
      const t = e.target as HTMLElement;
      if (!t.closest(".mast-user")) setUserPanel(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onDown);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onDown);
    };
  }, [userPanel]);

  const live = hasServer();
  const [excluded, setExcluded] = useState<Set<string>>(() => new Set<string>());
  const [saveError, setSaveError] = useState("");
  const onDisk = useMemo(
    () => new Set((snap?.jobs ?? []).filter((j) => j.skipped).map((j) => j.id)),
    [snap],
  );
  useEffect(() => {
    if (!snap) return;
    setExcluded(live ? new Set(onDisk) : applyDelta(onDisk, loadDelta(activeUser)));
  }, [live, snap, onDisk, activeUser]);

  const exclude = (id: string, on: boolean) => {
    setExcluded((prev) => {
      const next = new Set(prev);
      if (on) next.add(id);
      else next.delete(id);
      if (!live) saveDelta(deltaFrom(onDisk, next), activeUser);
      return next;
    });
    if (!live) return;
    setSaveError("");
    if (on) setSelectedId(nextInList(id));
    (on ? postSkip(id, "在总览页标的不投") : postRestore(id))
      .then(() => {
        if (!on) setJustExpired((prev) => {
          const next = new Set(prev);
          next.delete(id);
          return next;
        });
        return refreshAnd();
      }).catch(
      (err: Error) => {
        setExcluded((prev) => {
          const back = new Set(prev);
          if (on) back.delete(id);
          else back.add(id);
          return back;
        });
        if (on) setSelectedId(id);
        setSaveError(err.message || "没写进去");
      },
    );
  };

  /**
   * 名单里紧跟在 `id` 后面的那个岗——它马上要顶上被移除的那一行。
   * 在当前可见的那份列表里找（主表或「可以考虑」折叠区），最后一行被移除时退回上一行，整段清空就返回空串。
   * 放在 `exclude` 之后、`expire` 之前，确保各自独立清楚。
   */
  function nextInList(id: string) {
    for (const list of [mainList, restList]) {
      const i = list.findIndex((j) => j.id === id);
      if (i >= 0) return list[i + 1]?.id ?? list[i - 1]?.id ?? "";
    }
    return "";
  }

  const expire = (id: string) => {
    if (!live) return;
    setSaveError("");
    const next = nextInList(id);
    setJustExpired((prev) => {
      const s = new Set(prev);
      s.add(id);
      return s;
    });
    setSelectedId(next);
    postExpire(id).then(() => refreshAnd()).catch((err: Error) => {
      setJustExpired((prev) => {
        const back = new Set(prev);
        back.delete(id);
        return back;
      });
      setSelectedId(id);
      setSaveError(err.message || "没写进去");
    });
  };

  const SELLABLE = ["强匹配", "值得投", "可以考虑"];
  const canSell = (v: string) => SELLABLE.includes(plainVerdict(v));
  const isOut = (v: string) => {
    const p = plainVerdict(v);
    return p.startsWith(GATE_FAIL) || p.startsWith("硬门")
      || p.includes("跳过") || p.includes("不建议");
  };

  const [funnel, setFunnel] =
    useState<"" | "materials" | "ready" | "applied" | "interview">("");
  const [query, setQuery] = useState("");
  const [channel, setChannel] = useState("");
  const kw = query.trim().toLowerCase();
  const searching = Boolean(kw || channel);
  const changeFunnel = (view: typeof funnel, jump = false) => {
    setFunnel(view);
    setSelectedId("");
    if (jump) {
      setQuery("");
      setChannel("");
      document.getElementById("positions")?.focus();
    }
  };
  const FUNNEL_OF: Record<number, typeof funnel> = {
    3: "materials", 4: "applied", 5: "interview",
  };
  const matchFunnel = (j: Job) =>
    funnel === "" || (j.funnels ?? []).includes(funnel);

  const applied = (j: Job) => Boolean(j.applied);
  const inPlay = useCallback(
    (j: Job) => !j.dupOf && canSell(j.verdict) && !excluded.has(j.id)
               && !j.expired && !justExpired.has(j.id),
    [excluded, justExpired],
  );
  const sellable = useMemo(
    () => jobs.filter((j) => inPlay(j) && !applied(j) && !justActed.has(j.id)),
    [jobs, inPlay, justActed],
  );
  const appliedCos = useMemo(() => appliedCompanySet(jobs), [jobs]);
  const hidePrefs = useMemo(() => compile(hidden), [hidden]);

  const funnelCounts = useMemo(() => {
    const c: Record<string, number> = { pending: 0, materials: 0, ready: 0, applied: 0, interview: 0 };

    for (const j of jobs) {
      if (!inPlay(j) || !passesPrefs(j) || isHidden(j, hidePrefs, appliedCos)) continue;
      if (!applied(j) && !justActed.has(j.id)) c.pending += 1;
      for (const f of j.funnels ?? []) {
        if (f in c && (f === "applied" || !justActed.has(j.id))) c[f] += 1;
      }
    }
    return c;
  }, [jobs, inPlay, passesPrefs, hidePrefs, appliedCos, justActed]);

  const shortlist = useMemo(
    () => jobs.filter((j) => inPlay(j) && matchFunnel(j)
                            && !(funnel === "" && applied(j))
                            && !(funnel !== "applied" && justActed.has(j.id))),
    [jobs, inPlay, funnel, justActed],
  );

  const TOP_N = 20;
  // **这个 5 和 Python 侧 `build_dashboard.SHORTLIST_FLOOR` 是同一个数**——
  // 问的是同一件事：手上够不够投一轮。改一处必须改两处。
  const MATERIALS_FLOOR = 5;
  const topReady = useMemo(() => {
    const top = [...sellable]
      .sort((a, b) => (b.score ?? -1) - (a.score ?? -1))
      .slice(0, TOP_N);
    return {
      size: top.length,
      ready: top.filter((j) => j.materials).length,
      raw: top.filter((j) => !j.evaluated && !j.jdRead).length,
    };
  }, [sellable]);
  const materialsThin =
    topReady.size >= MATERIALS_FLOOR && topReady.ready < MATERIALS_FLOOR;
  const readyToSend = useMemo(
    () => sellable.filter((j) => j.materials && !applied(j)).length,
    [sellable],
  );
  const blocked = useMemo(() => jobs.filter((j) => j.blocked?.需要), [jobs]);
  const shelved = useMemo(
    () => jobs.filter((j) => !j.dupOf
                            && (isOut(j.verdict) || excluded.has(j.id) || j.expired)),
    [jobs, excluded],
  );

  const maybeOnly = (j: Job) => plainVerdict(j.verdict) === "可以考虑";
  const available = useMemo(
    () => shortlist.filter((j) => passesPrefs(j) && !isHidden(j, hidePrefs, appliedCos)),
    [shortlist, hidePrefs, appliedCos, passesPrefs]);
  const hiddenCount = shortlist.length - available.length;
  const channels = useMemo(() => [...new Set(available.flatMap((j) => j.channel ? [j.channel] : []))]
    .sort().map((value) => ({ value, label: value })), [available]);
  const visible = useMemo(
    () => searching ? available.filter((j) => matchesJobSearch(j, kw, channel)) : available,
    [available, kw, channel, searching]);
  const worth = visible.filter((j) => !maybeOnly(j));
  const cut = worth.length > 0 && !searching && !funnel;
  const mainList = cut ? worth : visible;
  const restList = cut ? visible.filter(maybeOnly) : [];
  const namedDirectInRest = restList.filter(
    (j) => j.viaHeadhunter === false && !j.anonymousEmployer
      && (j.company || "").trim(),
  ).length;

  const shelfKinds = useMemo(() => {
    const k = { rule: 0, mine: 0, gate: 0, low: 0, gone: 0 };
    for (const j of shelved) {
      const v = plainVerdict(j.verdict);
      if (j.expired) k.gone += 1;
      else if (j.skipped) k.mine += 1;
      else if (j.ruleSkipped) k.rule += 1;
      else if (v.includes("不满足硬性条件")) k.gate += 1;
      else k.low += 1;
    }
    return k;
  }, [shelved]);

  const nRestRaw = restList.filter((j) => !j.evaluated && !j.jdRead).length;
  const nRestStale = restList.filter((j) => j.restale).length;
  const restScores = restList
    .map((j) => j.score)
    .filter((n): n is number => n !== null);

  const recommended = useMemo(
    () =>
      visible.reduce<(typeof visible)[number] | null>(
        (best, j) =>
          !maybeOnly(j) && j.roleFit?.status !== "uncertain" && (j.roleFit ? j.roleFit.evidence === "complete" : j.jdRead === true) && j.score !== null && (best === null
            || (plainVerdict(j.verdict) === "强匹配" && plainVerdict(best.verdict) !== "强匹配")
            || (plainVerdict(j.verdict) === plainVerdict(best.verdict) && (j.score ?? -1) > (best.score ?? -1)))
            ? j
            : best,
        null,
      ),
    [visible],
  );

  const updateSearch = (value: string, source: string) => {
    setQuery(value);
    setChannel(source);
    const selected = available.find((j) => j.id === selectedId);
    if (selected && !matchesJobSearch(selected, value.trim().toLowerCase(), source)) {
      setSelectedId("");
    }
  };
  const effectiveId = visible.some((j) => j.id === selectedId) ? selectedId : "";

  const activeJob = useMemo(() => {
    if (effectiveId) return visible.find((j) => j.id === effectiveId) ?? null;
    if (!split) return null;
    if (mainList.length > 0) return recommended ?? mainList[0];
    return restList[0] ?? null;
  }, [visible, effectiveId, split, mainList, restList, recommended]);

  const missing = envItems.filter((e) => e.ok === false);
  const need = missing.filter((e) => !e.optional);
  const optMissing = missing.filter((e) => e.optional);

  const blockedNeedsYou = portals.filter((p) => p.blocked && blockNeedsYou(p));
  const blockedNeedsIp = portals.filter((p) => p.blocked && !blockNeedsYou(p));
  const verifyNotice = verificationNotice(portals);
  const settingsAlarm =
    verifyNotice || (blockedNeedsYou.length
      ? `${blockedNeedsYou.map((p) => p.name).join("、")} 被拦住了`
      : blockedNeedsIp.length
        ? `${blockedNeedsIp.map((p) => p.name).join("、")} 被平台限流了，可在招聘网站里检测恢复情况`
        : need.length
          ? `还差 ${need.length} 项要装`
          : "");

  //: ⚠️ 这两个 hook 必须留在下面那个提前 `return` 之前，否则 snap===null 分支变化会导致页面整个空白而构建是绿的。
  const [nsHead, nsWhy] = useMemo(() => {
    const t = (nextStep.text || "").trim();
    const i = t.indexOf("。");
    if (i < 0 || i + 1 >= t.length || i + 1 > 60) return [t, ""];
    return [t.slice(0, i + 1), t.slice(i + 1).trim()];
  }, [nextStep.text]);
  const [nsOpen, setNsOpen] = useState(false);

  const cockpitTheme = useMemo(() => getCockpitTheme(themeMode), [themeMode]);

  if (snap === null) {
    return (
      <ConfigProvider theme={cockpitTheme} locale={zhCN} button={cockpitComponents.button}>
        <div className="cockpit">
          <p className="loading">
            正在读取本机数据…（岗位与投递记录）
          </p>
        </div>
      </ConfigProvider>
    );
  }

  if (snap.loadError) {
    return (
      <ConfigProvider theme={cockpitTheme} locale={zhCN} button={cockpitComponents.button}>
        <div className="cockpit">
          <p className="loading">读不到本机数据：{snap.loadError}</p>
          {/* 刻意不用 `sec-note`：那是段头旁注的样式，这里是一个整屏的失败态。 */}
          <p>
            面板要连着本机服务才有数据。先确认它还在跑，跑不起来就重开一次：
          </p>
          <p>
            如果你刚才点过按钮，那一笔可能没写进去；服务恢复后刷新这一页再确认。
          </p>
          <Cmd>python tools/serve.py</Cmd>
          <p>
            <Button onClick={() => {
              setSnap(null);
              void refreshAnd();
            }}>
              重试读取
            </Button>
          </p>
        </div>
      </ConfigProvider>
    );
  }

  const totalScraped = portals.reduce((n, p) => n + p.jobs, 0);
  const desks: {
    key: string; name: string; show: boolean;
    title: string; note: string; alarm?: string; chip?: string;
    chips?: { tone: "alarm" | "off"; text: string }[];
  }[] = [
    {
      key: "portals", name: "招聘网站", show: portals.length > 0,
      title: "从哪些招聘网站找岗",
      note: `${portals.filter((p) => p.enabled).length}/${portals.length} 个在用`
        + (totalScraped ? ` · 一共抓到 ${totalScraped} 个岗` : ""),
      alarm: settingsAlarm.includes("要装") ? "" : settingsAlarm,
      // 复用 blockNeedsYou 判定，按钮上只亮提示标记不弹窗打断
      chips: [
        ...(verifyNotice ? [{ tone: "alarm" as const, text: verifyNotice }] : []),
        ...(portals.filter((p) => p.blocked && blockNeedsYou(p)).length
          ? [{ tone: "alarm" as const,
               text: `${blockedNeedsYou.map((p) => p.name).join("、")} 被拦住了` }]
          : []),
        ...(blockedNeedsIp.length
          ? [{ tone: "alarm" as const,
               text: `${blockedNeedsIp.map((p) => p.name).join("、")} 被限流了，可在招聘网站里检测恢复情况` }]
          : []),
        ...(portals.some((p) => !p.enabled && !p.blocked && p.canScrape)
          ? [{ tone: "off" as const,
               text: portals
                 .filter((p) => !p.enabled && !p.blocked && p.canScrape)
                 .map((p) => {
                   const pct = totalScraped
                     ? Math.round((p.jobs / totalScraped) * 100)
                     : 0;
                   return pct >= 10
                     ? `${p.name} 你关着（占库里 ${pct}%）`
                     : `${p.name} 你关着`;
                 })
                 .join(" · ") }]
          : []),
        ...(portals.some((p) => p.enabled && p.webRefresh === false && p.resumeStale !== 0)
          ? [{ tone: (portals.some((p) => p.enabled && p.webRefresh === false && (p.resumeStale ?? 0) >= (snap?.resumeStaleDays ?? 14))
                       ? "alarm" as const : "off" as const),
               text: portals.filter((p) => p.enabled && p.webRefresh === false && p.resumeStale !== 0)
                            .map((p) => p.name).join("、") + " 需开 APP 刷新" }]
          : []),
      ],
    },
    {
      key: "jobprefs", name: "岗位类型", show: jobPrefs.length > 0,
      title: "这几类岗要不要看",
      note: jobPrefs.filter((p) => !p.enabled).length === 0
        ? "都看"
        : `关了 ${jobPrefs.filter((p) => !p.enabled).length} 类`,
    },
    {
      key: "env", name: "要装的工具", show: need.length > 0,
      title: "要装的工具",
      note: `还差 ${need.map((e) => e.name).join("、")}`
            + (optMissing.length
               ? `（另有 ${optMissing.length} 个可选的没装，不影响正常使用）` : ""),
      alarm: `还差 ${need.length} 项`,
    },
    {
      key: "baseresume", name: "你的简历", show: !!snap.baseResume,
      title: "你的简历",
      note: snap.baseResume
        ? (snap.baseResume.audit
            ? `上次审于 ${snap.baseResume.audit.date}`
              + (snap.baseResume.audit.stale ? "，之后改过没再审" : "")
            : "还没审过")
        : "",
      chip: snap.baseResume?.pdfStale && snap.baseResume?.audit?.stale
        ? "PDF 是旧的 · 改过没再审"
        : snap.baseResume?.pdfStale
          ? "PDF 是旧的"
          : snap.baseResume?.audit?.stale ? "简历改过没再审" : undefined,
    },
    {
      key: "resume", name: "市场怎么读你的简历", show: !!snap.resumeInsight,
      title: "市场怎么读你的简历",
      note: snap.resumeInsight
        ? `行业对口 ${snap.resumeInsight.sweetSpot.count} 个岗`
          + (snap.resumeInsight.blockers[0]
             ? ` · 挡你最多的是${snap.resumeInsight.blockers[0].name}`
               + `（${snap.resumeInsight.blockers[0].n}）`
             : "")
        : "",
      chip: (() => {
        const n = (snap.resumeInsight?.sweetSpot.asks ?? [])
          .filter((a) => a.inResume === false).length;
        return n > 0 ? `简历待补 ${n}` : undefined;
      })(),
    },
    {
      key: "ostats", name: "投出去的那些", show: (snap.outcomeStats?.total ?? 0) > 0,
      title: "投出去的那些怎么样了",
      note: snap.outcomeStats
        ? `投了 ${snap.outcomeStats.total} 个 · 有回音 `
          + sayRate(snap.outcomeStats.repliedRate)
        : "",
    },
    {
      key: "hrqa", name: "HR 常问的",
      show: (snap.hrAnswers ?? []).length > 0,
      title: "HR 常问的那几句",
      note: (() => {
        const all = snap.hrAnswers ?? [];
        const n = all.filter((x) => x.empty).length;
        return n ? `${all.length} 条 · 还有 ${n} 条没写` : `${all.length} 条都写好了`;
      })(),
      alarm: (snap.hrAnswers ?? []).some((x) => x.empty)
        ? `${(snap.hrAnswers ?? []).filter((x) => x.empty).length} 条没写` : "",
    },
    {
      key: "cmds", name: "能敲哪些命令",
      show: (snap.commands ?? []).length > 0,
      title: "能敲哪些命令",
      note: live
        ? "记状态在这一页点就行，要动脑子的才回命令行"
        : "这一页只显示，干活都在命令行",
      chip: `${(snap.commands ?? []).reduce((n, g) => n + g.items.length, 0)} 条`,
    },
  ].filter((d) => d.show);

  const positionViews: { id: typeof funnel; label: string; count: number }[] = [
    { id: "", label: "待投", count: funnelCounts.pending },
    { id: "ready", label: "材料已备", count: funnelCounts.ready },
    { id: "applied", label: "已投递", count: funnelCounts.applied },
    { id: "interview", label: "面试中", count: funnelCounts.interview },
  ];
  const serviceIsStale = (snap.staleCode?.length ?? 0) > 0;
  const hasNotices = blocked.length > 0 || materialsThin || Boolean(parked)
    || (snap.archivedCount ?? 0) > 0 || (snap.restaleCount ?? 0) > 0
    || serviceIsStale || pipeline.some((stage) => (stage.waiting ?? 0) > 0);
  const prefOffCount = jobPrefs.filter((p) => !p.enabled).length;

  return (
    <ConfigProvider theme={cockpitTheme} locale={zhCN} button={cockpitComponents.button}>
      <AntApp>
        <JobStatusProvider key={activeUser}>
        <CodeToolProvider initialTool={snap.detectedTool}>
          <div className="cockpit">
            <header className="mast">
              <div className="mast-brand">
                <h1 className="mast-word">求职总览</h1>
                <span className="mast-local">本机数据</span>
              </div>

              <div className="mast-actions">
                {settingsAlarm && (
                  <button
                    type="button"
                    className="mast-alarm"
                    onClick={() => setDesk(verifyNotice || blockedNeedsYou.length || blockedNeedsIp.length ? "portals" : "env")}
                  >
                    {settingsAlarm}
                  </button>
                )}
                <a className="tools-jump" href="#workspace-tools">工具与设置</a>
                <button
                  type="button"
                  className="theme-toggle"
                  aria-pressed={themeMode === "dark"}
                  onClick={() => setThemeMode((m) => (m === "dark" ? "light" : "dark"))}
                >
                  {themeMode === "dark" ? "浅色模式" : "深色模式"}
                </button>
                <div className="mast-user">
                  <span className="kicker">当前用户</span>
                  <b>{activeUser || "（还没建）"}</b>
                  <Button
                    size="small"
                    onClick={() => setUserPanel((v) => !v)}
                    aria-expanded={userPanel}
                  >
                    换个用户
                  </Button>
                  {userPanel && (
                    <div className="userpop" aria-label="切换或新建用户">
                      <p className="userpop-h">这个仓库里的用户</p>
                      <ul className="userpop-list">
                        {(allUsers ?? []).map((u) => (
                          <li key={u} data-active={u === activeUser}>
                            <span>{u}</span>
                            {u === activeUser ? (
                              <em>当前</em>
                            ) : (
                              <Cmd>{`/job-user ${u}`}</Cmd>
                            )}
                          </li>
                        ))}
                        {(allUsers ?? []).length === 0 && (
                          <li className="userpop-empty">还没有任何用户</li>
                        )}
                      </ul>
                      <p className="userpop-h">再建一个</p>
                      <Cmd>/job-user --new &lt;名字&gt;</Cmd>
                      <p className="userpop-note">
                        {"每个人的资料、职位、投递记录都各自独立。" +
                         "命令在命令行里跑，跑完刷新这一页就换过来了。"}
                      </p>
                    </div>
                  )}
                </div>
              </div>

              {!snap.isRealData && (
                <span className="demo-flag">
                  {activeUser ? (
                    <>
                      演示数据（虚构）· 链接与简历 PDF 都是假的，跑{" "}
                      <Cmd>python tools/export_web_data.py</Cmd> 换成你的真实数据
                    </>
                  ) : (
                    <>
                      还没有你的资料，现在看到的是<b>虚构</b>演示数据。到命令行跑{" "}
                      <Cmd>/job-setup</Cmd> 建档，再跑 <Cmd>/job-scrape</Cmd>{" "}
                      {"找职位——这一页会自动换成你自己的数据。"}
                    </>
                  )}
                </span>
              )}
            </header>

            <main className="workspace-main">
              {snap.lastSuccessfulExport && (
                <p role="status">
                  总览更新失败，当前显示 {snap.lastSuccessfulExport} 保存的数据。{" "}
                  <Button size="small" onClick={() => void refreshAnd()}>重试更新</Button>
                </p>
              )}
              {/* **「下一步」排在那几条提醒之前。** 这一页存在的理由就是那一句。提醒一条没删，只是排到它后面。 */}
              {/* ── 下一步：一句结论 + 一条命令，理由收在「为什么」后面（不做成 Modal） ── */}
              {/* 2026-08-24 这块曾长到 206px、8 行，所以砍的是位置，不是内容。 */}
              <section className="nextstep-panel" aria-label="下一步">
                <div className="nextstep">
                  <span className="nextstep-label">下一步</span>
                  <span className="nextstep-text">{nsHead}</span>
                  {nextStep.command?.startsWith("/job-outcome") && funnelCounts.ready > 0 && (
                    <Button type="primary" className="nextstep-action" onClick={() => changeFunnel("ready", true)}>
                      查看待发岗位
                    </Button>
                  )}
                  {nextStep.command && (
                    <span className="nextstep-cmd">
                      {nextStep.command.startsWith("/job-outcome") && (
                        <span className="nextstep-cmdlabel">发完记一笔</span>
                      )}
                      <Cmd>{nextStep.command}</Cmd>
                    </span>
                  )}
                  {nsWhy && (
                    <button
                      type="button"
                      className="nextstep-more"
                      aria-expanded={nsOpen}
                      onClick={() => setNsOpen((v) => !v)}
                    >
                      {nsOpen ? "收起" : "为什么"}
                    </button>
                  )}
                </div>
                {nsWhy && nsOpen && <p className="nextstep-why">{nsWhy}</p>}
              </section>

              {/* 还没建过档的人：命令表直接摊开（只摊脊梁三条，自动弹一个 Modal 比不弹更糟） */}
              {!activeUser && (snap.commands ?? []).length > 0 && (
                <section className="firstrun" aria-label="先跑这三条">
                  <p className="firstrun-h">先跑这三条</p>
                  <CommandBook groups={snap.commands ?? []} spineOnly />
                </section>
              )}

              <Modal
                open={desk !== null}
                title={desks.find((d) => d.key === desk)?.title ?? ""}
                onCancel={() => setDesk(null)}
                footer={null}
                width="min(1180px, 92vw)"
                className="desk-modal"
                /* 空串关掉进场动画，防止 prefers-reduced-motion 下弹窗**根本不出现**（DOM 里在、opacity 卡在 0） */
                transitionName=""
                maskTransitionName=""
                destroyOnHidden
              >
                {desk === "portals" && (
                  <Portals portals={portals} onChanged={() => void refreshAnd()}
                           staleDays={snap?.resumeStaleDays ?? null} />
                )}
                {desk === "jobprefs" && (
                  <JobPrefs prefs={jobPrefs} onChanged={() => void refreshAnd()} />
                )}
                {desk === "env" && (
                  <>
                    {envItems.filter((e) => e.silentFail && e.ok === false).map((e) => (
                      <p className="env-silent" key={e.name} role="alert">
                        <b>{e.name}没装</b>——这一项缺了<b>不会报错</b>
                        {"：简历 PDF 照样生成、招聘系统的文本层校验也过，" +
                         "但打开是一页方块。"}
                        {e.fix && <span className="env-fix">装法：{e.fix}</span>}
                      </p>
                    ))}
                    <div className="env-grid">
                      {envItems.map((e) => (
                        <div
                          className="env-item"
                          key={e.name}
                          data-ok={e.ok === null ? "na" : String(e.ok)}
                        >
                          <i className="env-led" />
                          <div>
                            <div className="env-name">{e.name}</div>
                            <div className="env-detail">{e.detail}</div>
                            <div className="env-unlock">{e.unlocks}</div>
                            {e.ok === false && e.fix && (
                              <div className="env-fix">{e.fix}</div>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                    <p className="env-cli">
                      想在命令行里再查一遍：<Cmd>python tools/doctor.py</Cmd>
                    </p>
                  </>
                )}
                {desk === "baseresume" && snap.baseResume && (
                  <BaseResume data={snap.baseResume} user={activeUser} />
                )}
                {desk === "resume" && snap.resumeInsight && (
                  <ResumeRead data={snap.resumeInsight} />
                )}
                {desk === "ostats" && snap.outcomeStats && (
                  <OutcomeStatsPanel s={snap.outcomeStats} />
                )}
                {desk === "hrqa" && (
                  <HrAnswers
                    items={snap.hrAnswers ?? []}
                    live={live}
                    onSave={async (q, a) => {
                      await postHrAnswer(q, a);
                      await refreshAnd();
                    }}
                  />
                )}
                {desk === "cmds" && <CommandBook groups={snap.commands ?? []} />}
              </Modal>

              <section id="positions" className="positions" aria-label="岗位名单" tabIndex={-1}>
                <div className="positions-split">
                  <div className="list-pane">
                    <div className="sec-head">
                      {funnel === "" ? <h2>待处理岗位</h2> : <h2>{positionViews.find((view) => view.id === funnel)?.label ?? "材料就绪"}</h2>}
                      <b className="sec-count" aria-live="polite">{visible.length}</b>
                      {mainList.length > 0 && (
                        <span className="sec-note">{split ? "点左侧切换详情" : "点任意一行看详情"}</span>
                      )}
                    </div>
                    <div className="position-views" role="group" aria-label="按投递进度查看">
                      {positionViews.map(({ id, label, count }) => (
                        <button key={id} type="button" className="position-view"
                          aria-pressed={funnel === id} onClick={() => changeFunnel(id)}>
                          {label}<span>{count}</span>
                        </button>
                      ))}
                    </div>
                    <div className="sl-searchbar">
                      <Input
                        aria-label="搜索当前名单"
                        allowClear
                        prefix={<span className="search-icon" aria-hidden="true" />}
                        placeholder="搜索职位、公司、地点或薪资"
                        value={query}
                        onChange={(e) => updateSearch(e.target.value, channel)}
                        className="sl-search"
                      />
                      {(channels.length > 1 || channel) && (
                        <Select
                          aria-label="按招聘网站筛选"
                          allowClear
                          placeholder="全部来源"
                          value={channel || undefined}
                          onChange={(value) => updateSearch(query, value ?? "")}
                          options={channels}
                          className="sl-filter"
                        />
                      )}
                      <HidePrefs prefs={hidden} onChange={setHiddenSaved} hiddenCount={hiddenCount} />
                      {jobPrefs.length > 0 && (
                        <button
                          type="button"
                          className="pref-toggle"
                          data-off={prefOffCount > 0 ? "1" : undefined}
                          onClick={() => setDesk("jobprefs")}
                        >
                          {prefOffCount > 0 ? `已关 ${prefOffCount} 类岗` : "岗位类型"}
                        </button>
                      )}
                      {funnel === "materials" && (
                        <button type="button" className="funnel-chip" onClick={() => changeFunnel("")}>
                          材料就绪（含已投） <span aria-hidden="true">×</span>
                        </button>
                      )}
                      {searching && (
                        <span className="sl-search-n" role="status">找到 <b>{visible.length}</b> 个 / 共 {available.length} 个</span>
                      )}
                    </div>

                    <Shortlist
                      split={split}
                      reasons={snap.outcomeReasons}
                      jobs={mainList}
                      namedDirectBelow={namedDirectInRest}
                      observedMonths={snap.observedMonths ?? null}
                      selectedId={split ? (activeJob?.id ?? "") : effectiveId}
                      recommendedId={funnel === "" || funnel === "ready" ? recommended?.id : undefined}
                      onSelect={setSelectedId}
                      onExclude={(id) => exclude(id, true)}
                      onExpire={live ? expire : undefined}
                      onChanged={afterStatus}
                      filtered={funnel !== ""}
                      searching={searching}
                      byDate={funnel === "applied"}
                      hideColumns={hidden.columns}
                      appliedCompanies={appliedCos}
                      hiddenCount={hiddenCount}
                      baseResumePdf={snap.baseResume?.pdf}
                      baseResumePdfStale={snap.baseResume?.pdfStale}
                    />

                    {restList.length > 0 && (
                      // **「可以考虑」这一档里混着两种**完全不同的事：一边是真读过 JD 判出的留待核实，一边是还没看过完整 JD、只按列表卡片粗筛的（覆盖到哪一目了然）。
                      <Collapse
                        className="panel-collapse panel-flush is-gap"
                        ghost
                        items={[
                          {
                            key: "maybe",
                            label: `还有 ${restList.length} 个待核实岗位`
                              + (restScores.length
                                ? `（投递优先度分 ${Math.min(...restScores)}-${Math.max(...restScores)}）`
                                : "")
                              + (nRestRaw > 0
                                ? ` · 其中 ${nRestRaw} 个还没读过 JD`
                                : "")
                              + (nRestStale > 0
                                ? ` · ${nRestStale} 个的判断该重跑`
                                : ""),
                            children: (
                              <Shortlist
                                split={split}
                                reasons={snap.outcomeReasons}
                                jobs={restList}
                                selectedId={split ? (activeJob?.id ?? "") : effectiveId}
                                onSelect={setSelectedId}
                                onExclude={(id) => exclude(id, true)}
                                onExpire={live ? expire : undefined}
                                onChanged={afterStatus}
                                filtered={funnel !== ""}
                                byDate={funnel === "applied"}
                                hideColumns={hidden.columns}
                                appliedCompanies={appliedCos}
                                hiddenCount={hiddenCount}
                                baseResumePdf={snap.baseResume?.pdf}
                                baseResumePdfStale={snap.baseResume?.pdfStale}
                              />
                            ),
                          },
                        ]}
                      />
                    )}

                    {shelved.length > 0 && (
                      <Collapse
                        className="panel-collapse panel-flush"
                        ghost
                        items={[
                          {
                            key: "shelf",
                            label: `不投的岗位（${shelved.length}）· 硬性条件没过、方向不对、分太低，或已下线`,
                            children: (
                              <>
                                <p className="shelf-tally">
                                  {`这 ${shelved.length} 个里：`}
                                  {([[shelfKinds.rule, "规则判的（点一下就能放回）"],
                                     [shelfKinds.mine, "你自己点的不投"],
                                     [shelfKinds.gate, "硬性条件没过"],
                                     [shelfKinds.low, "分太低"],
                                     [shelfKinds.gone, "已下线"]] as [number, string][])
                                    .filter(([n]) => n > 0)
                                    .map(([n, label]) => `${label} ${n}`).join(" · ")}
                                </p>
                                {(snap.gateFailTally ?? []).length > 0 && (
                                  <p className="shelf-tally">
                                    {`卡在硬性条件上的 ${(snap.gateFailTally ?? []).reduce((a, x) => a + x.n, 0)} 个：`}
                                    {(snap.gateFailTally ?? [])
                                      .map((x) => `${x.gate} ${x.n}`).join(" · ")}
                                    {(snap.gateFailTally ?? []).some(
                                      (x) => x.gate === "你资料里写明不要的") && (
                                      <span className="shelf-tally-note">
                                        {"「你资料里写明不要的」是你自己设的那份清单，"
                                          + "其余几道是市场那边的门、改不了。"}
                                        {(snap.topExclusions ?? []).length > 0 && (
                                          <>
                                            {"其中最贵的是："}
                                            {(snap.topExclusions ?? [])
                                              .map((x) => `「${x.rule}」挡掉 ${x.n} 个`)
                                              .join("；")}
                                            {"。"}
                                          </>
                                        )}
                                        {"想改这份清单，跑 "}
                                        <Cmd>/job-setup --section exclusions</Cmd>
                                        {" 改完再跑 "}
                                        <Cmd>/job-rank --all</Cmd>
                                        {" 重评。"}
                                      </span>
                                    )}
                                  </p>
                                )}
                                <ShelvedList
                                  jobs={shelved}
                                  excluded={excluded}
                                  onRestore={(id) => exclude(id, false)}
                                />
                              </>
                            ),
                          },
                        ]}
                      />
                    )}

                    {saveError && (
                      <div className="pending-bar" role="alert" data-tone="error">
                        <span className="pending-text">
                          没写进去：{saveError}。界面已经改回原样，本地服务还在跑的话再点一次。
                        </span>
                      </div>
                    )}

                    {!live && jobs.some((j) => excluded.has(j.id) && !j.skipped) && (
                      <div className="pending-bar" role="status">
                        <span className="pending-n">{jobs.filter((j) => excluded.has(j.id) && !j.skipped).length}</span>
                        <span className="pending-text">
                          个岗你标了「不投」，现在只藏在这台电脑的浏览器里。<b>复制这条命令</b>让它永久生效——不然重新生成页面它们会回来。
                        </span>
                        <Cmd>{`/job-rank --skip ${jobs.filter((j) => excluded.has(j.id) && !j.skipped).map((j) => j.url).join(" ")}`}</Cmd>
                      </div>
                    )}
                  </div>

                  {split && (
                    <div className="detail-pane" aria-label="选中岗位详情">
                      {activeJob ? (
                        <JobReadout
                          key={activeJob.id}
                          job={activeJob}
                          onExclude={() => exclude(activeJob.id, true)}
                          onExpire={live ? () => expire(activeJob.id) : undefined}
                          onChanged={(advance, phase) => afterStatus(advance, activeJob.id, phase)}
                          reasons={snap.outcomeReasons}
                          baseResumePdf={snap.baseResume?.pdf}
                          baseResumePdfStale={snap.baseResume?.pdfStale}
                        />
                      ) : (
                        <div className="detail-empty">
                          <h3>没有选中的岗位</h3>
                          <p>在左侧点一个岗位即可查看匹配分析、话术和投递状态。</p>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </section>

              <section className="workspace-dock" id="workspace-tools" tabIndex={-1} aria-label="进度、工具与提醒">
                <div className="dock-card">
                  <div className="dock-head">
                    <h2>求职进度</h2>
                    <span className="sec-note">后面三步点一下只看对应的岗</span>
                  </div>
                  {/* **每一格都留着「该敲什么」，只把那两行散文收进悬浮提示。**
                      原来五格是等高栅格，说明文字把每一格都撑到 220px；但命令不能收走：用户问「怎么让你继续抓取」时，每一格该敲什么从来没写在格子上。 */}
                  {/* **还敲不动的格子不给命令。** 一条都敲不动时只留空白和占位数字，遵守「一条引导对应**一条**命令」（2026-08-24）。 */}
                  <nav className="rail" aria-label="求职进度">
                    {pipeline.map((s) => {
                      const key = FUNNEL_OF[s.step];
                      const on = Boolean(key) && funnel === key;
                      const shown = key ? funnelCounts[key] ?? s.count : s.count;
                      const filtered = key ? s.count - shown : 0;
                      const actionable = Boolean(key) && shown > 0;
                      const nudged =
                        Boolean(s.cmd) && Boolean(nextStep.command) &&
                        s.cmd!.split(" ")[0] === nextStep.command!.split(" ")[0];
                      return (
                        <div
                          key={s.step}
                          className="rail-cell"
                          data-state={shown > 0 ? "active" : "zero"}
                          data-filter={key ? (on ? "on" : "off") : undefined}
                          data-nudge={nudged ? "on" : undefined}
                        >
                          <button
                            type="button"
                            className="rail-hit"
                            title={s.does || undefined}
                            disabled={!actionable}
                            onClick={() => key && changeFunnel(on ? "" : key, true)}
                            aria-pressed={key ? on : undefined}
                            aria-label={
                              actionable
                                ? `第 ${s.step} 步 ${s.label}：${shown} 个${
                                    filtered > 0 ? `（另有 ${filtered} 个被你的筛选挡住了）` : ""
                                  }，${on ? "取消筛选" : "只看这些"}`
                                : `第 ${s.step} 步 ${s.label}：${shown} 个`
                            }
                          >
                            <span className="rail-step" aria-hidden>
                              {s.step}
                            </span>
                            <div className="rail-v">{shown}</div>
                            <div className="rail-n">{s.label}</div>
                          </button>
                          {filtered > 0 && (
                            <p className="rail-filtered">
                              另有 {filtered} 个被你在「这几类岗要不要看」里关掉了
                            </p>
                          )}
                          {s.parkedNote && (
                            <p className="rail-filtered">{s.parkedNote}</p>
                          )}
                          {s.cmd && (shown > 0 || nudged) && (
                            <div className="rail-guide">
                              <Cmd>{s.cmd}</Cmd>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </nav>
                </div>

                {desks.length > 0 && (
                  <div className="dock-card">
                    <div className="dock-head">
                      <h2>工具与设置</h2>
                    </div>
                    <nav className="deskbar" aria-label="设置、统计与说明">
                      {desks.map((d) => (
                        <button
                          key={d.key}
                          type="button"
                          className="deskbtn"
                          data-desk={d.key}
                          data-alarm={d.alarm ? "1" : undefined}
                          aria-haspopup="dialog"
                          onClick={() => setDesk(d.key)}
                        >
                          <span className="deskbtn-name">{d.name}</span>
                          {/* 那句结论只留给要你处理的那几颗（判据不新写，复用 d.alarm / d.chips；点开弹窗里一个字都没少） */}
                          {d.note && (d.alarm || (d.chips ?? []).length > 0) && (
                            <span className="deskbtn-note">{d.note}</span>
                          )}
                          {(d.chips ?? []).map((c) => (
                            <span className="deskbtn-alarm" data-tone={c.tone} key={c.text}>
                              {c.text}
                            </span>
                          ))}
                          {d.alarm && (d.chips ?? []).length === 0 && (
                            <span className="deskbtn-alarm">{d.alarm}</span>
                          )}
                          {d.chip && <span className="deskbtn-chip">{d.chip}</span>}
                        </button>
                      ))}
                    </nav>
                  </div>
                )}

                {hasNotices && (
                  <details className="dock-card workspace-notices" open={serviceIsStale || blocked.length > 0 || undefined}>
                    <summary>{blocked.length > 0 ? `${blocked.length} 个岗位等你确认` : "岗位与服务提醒"}</summary>
                    {pipeline.some((s) => (s.waiting ?? 0) > 0) && (() => {
                      const st = pipeline.find((s) => (s.waiting ?? 0) > 0)!;
                      return (
                        <p className="parked-note">
                          {"还有 "}
                          <b>{st.waiting} 个抓回来没评分</b>
                          {"：能不能投还不知道，它们不在上面任何一份名单里。"}
                          {st.waitingNote && (
                            <span className="parked-stale">{st.waitingNote}。</span>
                          )}
                          <Cmd>/job-rank</Cmd>
                        </p>
                      );
                    })()}

                    {(parked ?? 0) > 0 && (
                      <p className="parked-note">
                        另有 <b>{parked} 个不用管</b>
                        {"：只看标题就放一边了——方向明显不对，没再去读完整描述。"}
                      </p>
                    )}

                    {(snap?.archivedCount ?? 0) > 0 && (
                      <p className="parked-note">
                        另有 <b>{snap!.archivedCount} 个老岗位收进了存档</b>
                        {"：出局超过两周、没投过也没出过材料的，不占上面的计数。存档文件在 "}<code>job_scraper/archive.json</code>{"；改了硬性条件想重新评它们时先跑 "}
                        <Cmd>python tools/archive.py --revive --apply</Cmd>
                      </p>
                    )}

                    {(snap?.restaleCount ?? 0) > 0 && (
                      <p className="parked-note">
                        有 <b>{snap!.restaleCount} 个岗的判断该重跑一遍</b>
                        {"：要么材料写的档位和现在的对不上，要么当初评它时就没读到完整的职位描述。已经投出去的不在里面。重跑一批 "}
                        <Cmd>/job-apply --stale</Cmd>
                      </p>
                    )}

                    {(snap?.staleCode?.length ?? 0) > 0 && (
                      <p className="parked-note">
                        <b>这一页的服务还在用旧代码跑</b>
                        {"：现在点按钮记的状态可能不准。再跑一次下面这条，它会告诉你怎么停掉旧的那个。"}
                        <Cmd>python tools/serve.py</Cmd>
                      </p>
                    )}

                    {materialsThin && (
                      <div className="mat-gap" role="status">
                        <b>
                          分最高的 {topReady.size} 个里，
                          {topReady.ready === 0
                            ? "一个备好材料的都没有"
                            : `只有 ${topReady.ready} 个备好了材料`}
                          {topReady.raw > 0 && `（其中 ${topReady.raw} 个还没读过 JD，分是粗筛给的）`}
                        </b>
                        <span>没材料就投不出去。下面这条按投递优先度从高往低补，查完公司发现不该投的只留评估。</span>
                        <Cmd>{`/job-apply --top ${TOP_N}`}</Cmd>
                        {readyToSend > 0 && (
                          <span className="mat-gap-have">
                            {"不过你手上已经有 "}
                            <button type="button" className="have-jump"
                                    aria-pressed={funnel === "ready"}
                                    onClick={() => changeFunnel(funnel === "ready" ? "" : "ready", true)}>
                              {readyToSend}
                            </button>
                            {` 个岗已备材料。它们优先度没进前 ${TOP_N}，`
                              + `请先发已核实、建议投递的岗位；先核实的岗位不要直接投递。`}
                          </span>
                        )}
                      </div>
                    )}

                    {blocked.length > 0 && (
                      <div className="mat-gap" role="status">
                        <b>有 {blocked.length} 个岗卡住了，等你一句话</b>
                        {/* 这里必须点名到具体的岗而不是批量（`--top N` 按分数取前 N，卡住的未必在里面）。 */}
                        <span>
                          批量出材料时碰到缺东西的地方没有回头问你，跳过继续跑了。答完这几条，逐个跑下面这条把它们补上（每次换成那一行的链接）。
                        </span>
                        <ul className="blocked-list">
                          {blocked.map((j) => (
                            <li key={j.id}>
                              <b>{j.title}</b>
                              <i>{j.company}</i>
                              <span>{j.blocked!.需要}</span>
                              <em>{j.blocked!.环节}</em>
                            </li>
                          ))}
                        </ul>
                        <Cmd>{`/job-apply ${blocked[0].url}`}</Cmd>
                      </div>
                    )}
                  </details>
                )}
              </section>
            </main>

            <p className="cockpit-foot">
              本页读的是这台电脑上的职位数据和投递记录 ·{" "}
              {live ? (
                "「我投了 / 约面了 / 不投」点了就存进本机数据，刷新还在"
              ) : (
                <>
                  这是一份静态快照，点了不算数——用{" "}
                  <Cmd>python tools/serve.py</Cmd>{" "}
                  打开，投递状态就能直接在这一页点
                </>
              )}
            </p>
          </div>
        </CodeToolProvider>
        </JobStatusProvider>
      </AntApp>
    </ConfigProvider>
  );
}
