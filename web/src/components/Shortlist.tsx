import { useEffect, useMemo, useRef, useState } from "react";
import { Cmd } from "./Cmd";
import { useCodeTool } from "../context/CodeToolContext";
import { Table, Tooltip } from "antd";
import { JobReadoutBody } from "./JobReadout";
import type { ColumnsType } from "antd/es/table";
import type { SortOrder } from "antd/es/table/interface";
import { verdictColor, type Verdict } from "../theme/tokens";
import type { Job } from "../types";
import { actionLabel, roleFitView, roleFitSortValue } from "../data/role-fit";

/**
 * 窄到放不下三个数字列了吗。
 * 620px 跟 CSS 里已有的断点对齐，不另立一个。
 */
function useNarrow() {
  const [narrow, setNarrow] = useState(
    () => typeof window !== "undefined" && window.matchMedia?.("(max-width: 620px)").matches,
  );
  useEffect(() => {
    const mq = window.matchMedia?.("(max-width: 620px)");
    if (!mq) return;
    const on = (e: MediaQueryListEvent) => setNarrow(e.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return narrow;
}

export function plainVerdict(v: string): string {
  return (v || "").replace(/^粗筛[：:]\s*/, "").trim();
}

export function matchesJobSearch(job: Job, keyword: string, channel: string): boolean {
  return (!channel || job.channel === channel)
    && (!keyword || [job.title, job.company, job.location, plainVerdict(job.verdict), actionLabel(plainVerdict(job.verdict), job.actionLabel), roleFitView(job).label, job.channel, job.salary]
      .some((value) => (value || "").toLowerCase().includes(keyword)));
}

/**
 * 排序比较器：**没有值的永远沉底**，升序降序都一样。
 */
function nullsLast(
  x: number | null | undefined,
  y: number | null | undefined,
  order?: SortOrder,
): number {
  const flip = order === "descend" ? -1 : 1;
  if (x == null && y == null) return 0;
  if (x == null) return flip;
  if (y == null) return -flip;
  return x - y;
}

type SplitSort = "score" | "skill" | "annual";

export function Shortlist({
  jobs,
  selectedId,
  recommendedId,
  onSelect,
  onExclude,
  onExpire,
  onChanged,
  filtered,
  searching,
  namedDirectBelow,
  observedMonths,
  reasons,
  byDate,
  hideColumns,
  appliedCompanies,
  hiddenCount,
  baseResumePdf,
  baseResumePdfStale,
  split = false,
}: {
  jobs: Job[];
  selectedId: string;
  /** 推荐先投的那一个岗——工具的职责是给出推荐，不是摆一张排序表让人自己猜 */
  recommendedId?: string;
  onSelect: (id: string) => void;
  /** 把这个岗移出「可以投」——写回盘上或暂存本地，见 data/excluded.ts */
  onExclude: (id: string) => void;
  /** 标「职位已下线」。与 onExclude 是两件事，只在有本地服务时可用 */
  onExpire?: (id: string) => void;
  /** 投递状态写进盘上之后叫一声，让上层重取快照（计数、下一步都要跟着变）。 */
  onChanged?: (advance?: boolean, id?: string,
               phase?: "now" | "settled") => void;
  /** 是否处于流水线筛选视图（已投递/面试中/材料已备）。 */
  filtered?: boolean;
  searching?: boolean;
  /** 「可以考虑」那一档里有几个是具名公司的直招。 */
  namedDirectBelow?: number;
  /** 库里明写薪数的岗，薪数中位数。 */
  observedMonths?: number | null;
  /** 「挂了」可以点的原因，原样透给 JobReadoutBody。 */
  reasons?: { value: string; label: string }[];
  /** 这份名单看的是已经投出去的吗（默认按投递时间倒序）。 */
  byDate?: boolean;
  /** 要关掉的列（key 取自 `data/hidden.ts` 的 HIDEABLE_COLUMNS）。 */
  hideColumns?: string[];
  /** 已经投过的公司名（归一化）。 */
  appliedCompanies?: Set<string>;
  /** 被「不想看什么」藏掉了几个。 */
  hiddenCount?: number;
  /** 主简历 PDF 的地址。 */
  baseResumePdf?: string;
  /** 主简历 PDF 是否比源文件旧。 */
  baseResumePdfStale?: boolean;
  /** 宽屏左右分栏模式：左侧渲染紧凑卡片列表，点击右侧实时更新详情。 */
  split?: boolean;
}) {
  const narrow = useNarrow();
  const { formatCommand } = useCodeTool();
  const [sortBy, setSortBy] = useState<SplitSort>("score");
  const activeSort: SplitSort = (hideColumns ?? []).includes(sortBy) ? "score" : sortBy;

  const rows = byDate
    ? [...jobs].sort((a, b) =>
        (b.applied?.date || "").localeCompare(a.applied?.date || "")
        // 同一天投的按分数排——那天投了十几个时，这个次序比随机顺序有用
        || (b.score ?? -1) - (a.score ?? -1))
    : split
      ? [...jobs].sort((a, b) => {
          if (activeSort === "skill") {
            return -nullsLast(roleFitSortValue(a), roleFitSortValue(b), "descend")
              || -nullsLast(a.score, b.score, "descend");
          }
          if (activeSort === "annual") {
            return -nullsLast(a.annual?.low, b.annual?.low, "descend")
              || -nullsLast(a.score, b.score, "descend");
          }
          return (b.score ?? -1) - (a.score ?? -1);
        })
      : narrow
        ? [...jobs].sort((a, b) => (b.score ?? -1) - (a.score ?? -1))
        : jobs;

  const listRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!selectedId) return;
    if (split) return;
    const id = requestAnimationFrame(() => {
      const row = listRef.current?.querySelector<HTMLElement>(
        `tr[data-row-key="${CSS.escape(selectedId)}"]`,
      );
      if (!row) return;
      const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      // 76 不是在避让什么——窄屏单栏表格视图下没有任何 sticky 元素（宽屏分栏的 .detail-pane 吸顶只在桌面端右侧栏生效，不走这段滚动）。
      const top = row.getBoundingClientRect().top + window.scrollY - 76;
      window.scrollTo({ top: Math.max(top, 0), behavior: reduce ? "auto" : "smooth" });
    });
    return () => cancelAnimationFrame(id);
  }, [selectedId]);

  const constants = useMemo(() => {
    if (searching || jobs.length < 3) return null;
    const agencyN = jobs.filter((j) => j.viaHeadhunter === true).length;
    const all = (f: (j: Job) => unknown) => {
      const first = f(jobs[0]);
      return first && jobs.every((j) => f(j) === first) ? String(first) : "";
    };
    return {
      verdict: all((j) => actionLabel(plainVerdict(j.verdict), j.actionLabel)),
      city: all((j) => j.location),
      anon: jobs.every((j) => j.anonymousEmployer) ? "公司都没公开" : "",
      agency: agencyN * 5 < jobs.length * 4
        ? ""
        : agencyN === jobs.length ? "都是猎头代招" : `${agencyN} 个是猎头代招`,
      agencyAll: jobs.length > 0 && agencyN === jobs.length,
    };
  }, [jobs, searching]);

  const constNote = constants
    ? [constants.verdict && `都是「${constants.verdict}」`,
       constants.city && `都在${constants.city}`,
       constants.anon, constants.agency].filter(Boolean).join(" · ")
    : "";

  function renderJobChips(job: Job) {
    const hasChips =
      Boolean(job.applied)
      || (!job.applied && appliedCompanies?.has((job.company || "").trim().toLowerCase()))
      || (!job.applied && job.id === recommendedId)
      || job.roleFit?.evidence !== "complete" && Boolean(job.roleFit)
      || !job.evaluated
      || Boolean(job.materials)
      || Boolean(job.queuedLong)
      || Boolean(job.restale)
      || Boolean(job.linkReview)
      || job.staleDays != null;

    if (!hasChips) return null;

    return (
      <span className="job-chips">
        {job.applied && (
          <Tooltip title={`${job.applied.date} 通过${job.applied.channel || "未记录渠道"}投递`}>
            <span className="sent-chip">已投 · {job.applied.statusLabel || job.applied.status}</span>
          </Tooltip>
        )}
        {!job.applied && appliedCompanies?.has((job.company || "").trim().toLowerCase()) && (
          <Tooltip title="这家公司你投过别的岗了。同一家同时联系两个招聘方容易撞车——要不要投，你自己定；不想再看到可以在「不想看什么」里勾掉。">
            <span className="co-chip">这家投过</span>
          </Tooltip>
        )}
        {!job.applied && job.id === recommendedId && (
          <span className="rec-chip">推荐先投</span>
        )}
        {job.roleFit?.evidence === "missing" && <span className="ask-chip">缺 JD</span>}
        {job.roleFit?.evidence === "partial" && <span className="ask-chip">部分 JD</span>}
        {!job.evaluated && !job.jdRead && (
          <Tooltip title="这个岗只按列表卡片上的信息评的：完整 JD 没读、硬性条件没核对、公司没查。分数仅供排序参考，投之前先自己看一眼原文。">
            <span className="raw-chip">没读 JD</span>
          </Tooltip>
        )}
        {!job.evaluated && job.jdRead && (!job.roleFit || job.roleFit.evidence === "complete") && (
          <Tooltip title="读过 JD，有职位正文参考。硬性条件是否满足仍看详情。还没做的是公司调研和双角色审稿——出材料时会补上。">
            <span className="raw-chip raw-chip-soft">没查公司</span>
          </Tooltip>
        )}
        {job.materials && (
          plainVerdict(job.verdict) === "可以考虑" ? (
            (job.askBefore ?? []).length > 0 ? (
              <Tooltip title="开场白已经写好了，但这一档的意思是「先问清楚再决定投不投」——评估里列了这个岗还没弄明白的地方，投之前先把那几条问了。问清楚之后觉得行，再把开场白发出去。">
                <span className="ask-chip">话术备好 · 先问清</span>
              </Tooltip>
            ) : (
              <Tooltip title={`开场白已经写好了，但这一档的意思是「先问清楚再决定投不投」。这个岗的评估里没留下要问什么（那一节是后来才要求的，早先出的那份没写）——想让它补一份，重跑 ${formatCommand("/job-apply")} 加这个岗的链接。`}>
                <span className="ask-chip" data-thin>话术备好 · 这档得先问</span>
              </Tooltip>
            )
          ) : <span className="mat-chip">材料就绪</span>
        )}
        {/* **顶上那句「从它们开始」指的就是这几个。** 名单按分数排、没有任何东西标出是哪几个；那个是招聘方多久没动这个岗，这个是**你压了它多久**。 */}
        {job.queuedLong && job.queuedDays != null && (
          <Tooltip title={`发现这个岗已有 ${job.queuedDays} 天。${job.materials?.generatedOn ? `话术生成于 ${job.materials.generatedOn}。` : ""}分数不会因为放久了变低——变少的是它还挂在平台上的时间（实测已经有岗在发出去之前就下线了）。先发排得最久的这几个。`}>
            <span className="queued-chip">发现于 {job.queuedDays} 天前</span>
          </Tooltip>
        )}
        {job.linkReview && (
          <Tooltip title={`${job.linkReview.checked_at.slice(0,10)} · ${job.linkReview.proof}`}>
            <span className="raw-chip raw-chip-soft">{job.linkReview.status !== "expired" && job.linkReview.entry_status === "similar_only" ? "无直接招聘入口" : job.linkReview.entry_status === "contacted" ? "继续沟通 · 防重" : ({active:"有招聘入口",expired:"确认下线",restricted:"链接访问受限",readable:"正文可读",unknown:"链接待核"} as const)[job.linkReview.status]}</span>
          </Tooltip>
        )}
        {job.restale && (
          <Tooltip title={`这个岗的判断现在不该再信：${job.restale}。重跑它会把职位描述读回来、重新判一遍，材料也跟着重出。一次一个跑 ${formatCommand("/job-apply")} 加这个岗的链接；这一批一起跑是 ${formatCommand("/job-apply")} --stale。`}>
            <span className="ask-chip" data-thin>该重跑 · {job.restale}</span>
          </Tooltip>
        )}
        {job.staleDays != null && (
          <Tooltip title={`我们抓到这个岗的时候，它上一次刷新是 ${job.staleDays} 天前。国内平台上超过两周没动的岗，多半是招到人了、编制冻了，或者没人在跟——投之前先点开看看它还在不在。注意两点：这个时间是抓到那天记下的，之后没再查过（它后来被刷新过我们看不到）；而且只有猎聘给这个日期，其余平台没有，不代表它们更新。`}>
            <span className="stale-chip">抓到时已 {job.staleDays} 天没刷新</span>
          </Tooltip>
        )}
      </span>
    );
  }

  function requirementNote(job: Job) {
    if (job.cityConflict) return (
      <Tooltip title={`标题写「${job.cityConflict.title}」，列表地点为「${job.cityConflict.card}」`}>
        <span className="ask-chip">实际工作城市待确认</span>
      </Tooltip>
    );
    if (!job.requirementConflicts?.length) return null;
    return (
      <Tooltip title={job.requirementConflicts.map(c => `${c.field}：列表写「${c.card}」，正文写「${c.body}」`).join("；")}>
        <span className="ask-chip">要求待核实</span>
      </Tooltip>
    );
  }

  function renderSkill(job: Job) {
    const fit = roleFitView(job);
    return (
      <Tooltip title={fit.title}>
        <span className="fit-cell">
          <span className="role-fit" data-fit={fit.status}>
            <span>{fit.label}</span>
            {fit.score != null && <b>{fit.score}</b>}
          </span>
          {fit.legacy != null && <small className="fit-legacy">技能与行业综合参考 {fit.legacy}</small>}
        </span>
      </Tooltip>
    );
  }

  function renderAnnual(job: Job) {
    if (!job.annual) return <span className="skill-none">—</span>;
    return (
      <Tooltip
        title={[
          job.annual.assumed12
            && (observedMonths
              ? `平台只给了月薪、没写几薪，这里按 12 薪保守算。你库里明写薪数的岗中位是 ${observedMonths} 薪——真实数多半比这里显示的高。`
              : "平台只给了月薪、没写几薪，这里按 12 薪保守算。"),
          job.annual.estimated &&
            "这个数是推算的：原文要么按日/小时结算（按法定月计薪天数 21.75 天、每日 8 小时折），要么只写了「万」没写按月还是按年（数值到了这个量级只可能是年包）。都不是读到的确切值。",
          job.annual.variable &&
            "原文带提成/绩效/计件——这个数只是底薪，浮动部分没算进去。",
          `原文：${job.salary}`,
        ]
          .filter(Boolean)
          .join(" ")}
      >
        <span
          className="annual"
          data-assumed={job.annual.assumed12 || job.annual.estimated}
        >
          {job.annual.low}-{job.annual.high}
          <em>万</em>
          {job.annual.variable && <em className="annual-plus">+浮动</em>}
        </span>
      </Tooltip>
    );
  }

  function renderMetaLine(job: Job) {
    return (
      <>
        <b>{job.company}</b>
        {!constants?.anon && job.anonymousEmployer
          && !(job.company || "").includes("某") && "（公司未公开）"}
        {constants?.agencyAll
          ? null
          : constants?.agency
            ? (job.viaHeadhunter === false && "（企业直招）")
            : (job.viaHeadhunter === true && "（猎头代招）")}
        {job.duplicates && job.duplicates.length > 0 && (
          <Tooltip
            title={`这个岗还挂在另外 ${job.duplicates.length} 个地方：${job.duplicates
              .map((d) => d.salary || "薪资未标")
              .join("、")}——各家挂的价不同，详情里有链接`}
          >
            <span className="dup-chip">另挂 {job.duplicates.length} 处</span>
          </Tooltip>
        )}
        {[constants?.city ? "" : job.location, job.experience]
          .filter(Boolean).map((x) => ` · ${x}`)}
      </>
    );
  }

  const emptyLocale = {
    emptyText: searching ? (
      <div className="shortlist-empty">
        <p className="se-lead">
          <span>没有符合搜索条件的岗位。可以换个关键词或清空筛选。</span>
        </p>
      </div>
    ) : hiddenCount ? (
      <div className="shortlist-empty">
        <p className="se-lead">
          <span>岗都在，只是被你自己的屏蔽规则藏起来了——点上面的「不想看什么」，里面有「全部清掉」。</span>
        </p>
      </div>
    ) : filtered ? (
      <div className="shortlist-empty">
        <p className="se-lead">这个进度下还没有岗位。可以切回「待投」查看其他岗位。</p>
      </div>
    ) : (
      <div className="shortlist-empty">
        <p className="se-lead">还没有职位可以看——资料建好了，下一步是去找岗。</p>
        <div className="se-steps">
          <div className="se-step">
            <Cmd>/job-scrape</Cmd>
            <span>按你资料里的目标岗位和城市去各平台搜一轮</span>
          </div>
          <div className="se-step">
            <Cmd>/job-rank</Cmd>
            <span>给搜到的岗打分排序，能投的会出现在这里</span>
          </div>
        </div>
        <p className="se-foot">两条都在命令行里跑。跑完刷新这一页就有了。</p>
      </div>
    ),
  };

  const columns: ColumnsType<Job> = [
    {
      title: "职位",
      className: "position-cell",
      dataIndex: "title",
      key: "title",
      render: (_, job) => (
        <div>
          <div className="job-title" data-open={job.id === selectedId}>
            {job.title}
          </div>
          {narrow && (
            <div className="job-nums">
              <b style={{ color: verdictColor[plainVerdict(job.verdict) as Verdict] }}>
                {job.score ?? "—"}
              </b>
              <span className="jn-k">投递优先度</span>
              {requirementNote(job)}
              {!constants?.verdict && (
                <i style={{ color: verdictColor[plainVerdict(job.verdict) as Verdict] }}>
                  {actionLabel(plainVerdict(job.verdict), job.actionLabel)}
                </i>
              )}
              {showSkillCol && <span className="jn-k">职责匹配 {renderSkill(job)}</span>}
              {job.annual && (
                <span className="jn-k">
                  <b>{job.annual.low}-{job.annual.high}</b>万
                  {job.annual.variable && "+浮动"}
                </span>
              )}
            </div>
          )}
          <div className="job-meta">
            {renderMetaLine(job)}
            {renderJobChips(job)}
          </div>
        </div>
      ),
    },
    {
      title: <Tooltip title="综合职责匹配、薪资、公司和发展等条件；不是简历匹配分。"><span>投递优先度</span></Tooltip>,
      dataIndex: "score",
      key: "score",
      width: 108,
      align: "center",
      sorter: (a, b, order) => nullsLast(a.score, b.score, order),
      defaultSortOrder: byDate ? null : "descend",
      render: (_, job) => {
        const label = plainVerdict(job.verdict);
        const color = verdictColor[label as Verdict] ?? undefined;
        return (
          <div className="score">
            <b style={{ color }}>{job.score ?? "—"}</b>
            {requirementNote(job)}
            {!constants?.verdict && <i style={{ color }}>{actionLabel(label, job.actionLabel)}</i>}
          </div>
        );
      },
    },
    {
      title: (
        <Tooltip title="按完整 JD 与候选资料判断实际核心职责匹配，不含薪资、公司或投递优先级。缺少证据时显示待核实。">
          <span>职责匹配</span>
        </Tooltip>
      ),
      dataIndex: "skill",
      key: "skill",
      width: 112,
      align: "center",
      sorter: (a, b, order) => nullsLast(roleFitSortValue(a), roleFitSortValue(b), order),
      render: (_, job) => renderSkill(job),
    },
    {
      title: "年包",
      key: "annual",
      width: 108,
      align: "right",
      sorter: (a, b, order) => nullsLast(a.annual?.low, b.annual?.low, order),
      render: (_, job) => renderAnnual(job),
    },
  ];

  const toggle = (id: string) => onSelect(split ? id : (id === selectedId ? "" : id));
  const showSkillCol = !(hideColumns ?? []).includes("skill");
  const showAnnualCol = !(hideColumns ?? []).includes("annual");

  return (
    <div className="shortlist" ref={listRef}>
      {constNote && <p className="sl-const">这 {jobs.length} 个{constNote}</p>}
      {constants?.agency && (namedDirectBelow ?? 0) > 0 && (
        <p className="sl-const sl-const-alt">
          {`猎头代招是简历先进他的库，推不推由他定，你没有第二条路。想找人内推的话，下面「先核实」那一档里有 ${namedDirectBelow} 个具名公司的直招岗——那批才有人可找。跑这一档，产出里会多一段发给在职员工的内推请托（已经有材料的只补那一段）：`}
          <Cmd>/job-apply 可以考虑</Cmd>
        </p>
      )}

      {!split ? (
        <Table<Job>
          key={`${byDate ? "by-date" : "by-score"}-${narrow ? "narrow" : "wide"}`}
          rowKey="id"
          columns={columns.filter(
            (c) => !(hideColumns ?? []).includes(String(c.key))
              && !(narrow && ["score", "skill", "annual"].includes(String(c.key))),
          )}
          dataSource={rows}
          pagination={false}
          showHeader={!narrow}
          showSorterTooltip={false}
          expandable={{
            expandedRowKeys: selectedId ? [selectedId] : [],
            onExpand: (_, job) => toggle(job.id),
            expandedRowRender: (job) => (
              <JobReadoutBody
                job={job}
                onExclude={() => onExclude(job.id)}
                onExpire={onExpire ? () => onExpire(job.id) : undefined}
                onChanged={(advance, phase) =>
                  onChanged?.(advance, job.id, phase)}
                reasons={reasons}
                baseResumePdf={baseResumePdf}
                baseResumePdfStale={baseResumePdfStale}
              />
            ),
            showExpandColumn: false,
          }}
          onRow={(job) => ({
            onClick: () => toggle(job.id),
            tabIndex: 0,
            role: "button",
            "data-selected": job.id === selectedId,
            onKeyDown: (e: React.KeyboardEvent) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                toggle(job.id);
              }
            },
            "aria-expanded": job.id === selectedId,
          })}
          locale={emptyLocale}
        />
      ) : (
        rows.length === 0 ? emptyLocale.emptyText : (
          <>
            {!byDate && rows.length > 1 && (
              <div className="split-sort" role="group" aria-label="列表排序">
                <span className="kicker">排序</span>
                {(
                  [
                    ["score", "投递优先度"],
                    ...(showSkillCol ? [["skill", "职责匹配"] as const] : []),
                    ...(showAnnualCol ? [["annual", "年包"] as const] : []),
                  ] as [SplitSort, string][]
                ).map(([k, label]) => (
                  <button
                    key={k}
                    type="button"
                    className="split-sort-btn"
                    aria-pressed={activeSort === k}
                    onClick={() => setSortBy(k)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            )}
            <div className="split-list">
              {rows.map((job) => {
                const label = plainVerdict(job.verdict);
                const color = verdictColor[label as Verdict] ?? undefined;
                const open = job.id === selectedId;
                return (
                  <div
                    key={job.id}
                    className="split-item"
                    role="button"
                    tabIndex={0}
                    data-selected={open}
                    aria-current={open ? "true" : undefined}
                    onClick={() => toggle(job.id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        toggle(job.id);
                      }
                    }}
                  >
                    <div className="split-item-top">
                      <div className="split-score">
                        <b style={{ color }}>{job.score ?? "—"}</b>
                        {requirementNote(job)}
                        {!constants?.verdict && <i style={{ color }}>{actionLabel(label, job.actionLabel)}</i>}
                      </div>
                      <div className="split-item-head">
                        <div className="job-title" data-open={open}>
                          {job.title}
                        </div>
                      </div>
                      {showAnnualCol && job.annual && (
                        <div className="split-annual">{renderAnnual(job)}</div>
                      )}
                    </div>
                    <div className="split-item-meta">
                      <span className="job-meta">{renderMetaLine(job)}</span>
                      {showSkillCol && (
                        <span className="split-skill">
                          职责匹配 {renderSkill(job)}
                        </span>
                      )}
                    </div>
                    {renderJobChips(job)}
                  </div>
                );
              })}
            </div>
          </>
        )
      )}
    </div>
  );
}

/** 不投的岗：硬性条件没过、方向不对、分太低，以及你自己排除掉的。 */
export function ShelvedList({
  jobs,
  excluded,
  onRestore,
}: {
  jobs: Job[];
  excluded?: Set<string>;
  onRestore?: (id: string) => void;
}) {
  if (jobs.length === 0) {
    return <p className="shelf-why">没有被挡下的职位。</p>;
  }
  const rank = (j: Job) =>
    (excluded?.has(j.id) ? 0 : (j.expired || j.ruleSkipped) ? 1 : 2);
  const sorted = [...jobs].sort((a, b) => rank(a) - rank(b));
  const CAP = 60;
  const MINE_CAP = 12;
  const mineRows = sorted.filter((j) => excluded?.has(j.id));
  const restRows = sorted.filter((j) => !excluded?.has(j.id));
  const shown = [...mineRows.slice(0, MINE_CAP),
                 ...restRows.slice(0, CAP - Math.min(mineRows.length, MINE_CAP))];
  const rest = sorted.length - shown.length;
  return (
    <div>
      {shown.map((job) => {
        const mine = excluded?.has(job.id) ?? false;
        const gone = job.expired ?? false;
        // 规则淘汰的岗更要留放回口：它一个 JD 字都没读过，谁下的结论谁最可能错。
        const canRestore = mine || gone || (job.ruleSkipped ?? false);
        const why = gone
          ? `已下线${job.expiredDate ? `（${job.expiredDate} 标的）` : ""}`
          : mine
          ? `${job.skipReason || "你排除的"}${job.skipDate ? `（${job.skipDate} 标的）` : ""}`
          : job.skipReason
          ? job.skipReason
          : actionLabel(plainVerdict(job.gateFailReason || job.verdict), job.gateFailReason ? undefined : job.actionLabel);
        // 完整停招原因可能是一整句话，直接印出来会撑爆版式，只放进悬浮提示。
        const tip =
          gone && job.expiredReason ? `${why}：${job.expiredReason}` : why;
        return (
          <div className="shelf-row" key={job.id} data-mine={mine} data-gone={gone}>
            <Tooltip title={tip}>
              <span
                className="stamp"
                data-state={gone ? "unknown" : mine ? "na" : "fail"}
                data-size="sm"
                role="img"
                aria-label={gone ? `已下线：${job.title}`
                  : mine ? `你排除的：${job.title}` : `不投：${why}`}
              >
                <span aria-hidden>{gone ? "停" : mine ? "无" : "否"}</span>
              </span>
            </Tooltip>
            <span>
              {job.title} · {job.company}
              {job.annual && ` · ${job.annual.low}-${job.annual.high}万`}
            </span>
            {canRestore && onRestore ? (
              <>
                {(!mine || gone) && <span className="shelf-why">{why}</span>}
                <button
                  type="button"
                  className="shelf-restore"
                  onClick={() => onRestore(job.id)}
                  title={gone ? "职位其实还在？放回待处理岗位，分数与评估都还在"
                    : mine ? "放回待处理岗位"
                    : "这条是规则判的（没读 JD）。放回后它会回到待评，重新走一遍评估"}
                >
                  放回待处理
                </button>
              </>
            ) : (
              <span className="shelf-why">{why}</span>
            )}
          </div>
        );
      })}
      {rest > 0 && (
        <p className="shelf-more">
          另外 {rest} 个不列了——都是<b>硬性条件没过</b>
          {"或分太低的，页面上也没有可点的东西。上面这些是你自己标的、已下线的、" +
           "以及只按规则判掉的：需要复核的是这几类。"}
        </p>
      )}
    </div>
  );
}
