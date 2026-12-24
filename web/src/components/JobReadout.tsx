import { createContext, useContext, useState, type Dispatch, type ReactNode, type SetStateAction } from "react";
import { Cmd, CopyButton, CopyIcon } from "./Cmd";
import { App as AntApp, Button } from "antd";
// 「这道门算不算还没查到」只有一份实现，别在这里另写（`GateStamp` 是它的家）。
import { countsAsUnknown, GateGrid } from "./GateStamp";
import { InterviewLog } from "./InterviewLog";
// 判词去「粗筛：」前缀只有一份实现，别在这里另写（`Shortlist` 是它的家）。
import { plainVerdict } from "./Shortlist";
import { actionLabel, roleFitView } from "../data/role-fit";
import { hasServer, postHrViewed, postStatus, postStatusUndo }
  from "../data/excluded";
import { verdictColor, type Verdict } from "../theme/tokens";
import type { Dimension, Job } from "../types";

/**
 * 岗位详情——单个职位的完整视图。
 *
 * 宽屏分栏时直接作为右侧固定工作台（`JobReadout`），窄屏表格展开时复用 `JobReadoutBody`。
 * 行动区按求职者真实操作顺序排列：
 *   1. 去投递与材料（打开职位链接 + 打开简历 PDF）
 *   2. 评估结论、投前必问与话术（先看结论和要问什么，再复制开场白 / 邮件 / 网申）
 *   3. 记状态与移出名单（主动作「我投了」居左，负向动作「不投 / 已下线」靠右分隔）
 * 然后才是匹配理由、硬性条件、经历对不上的地方、待核实信息与面试记录。
 */

/**
 * 每一维的 note 按得分分成两列：≥70 算对口，其余（含没打分的）都进「要掂量」。
 *
 * **70 的出处：粗筛四档 30 / 50 / 70 / 85**。⚠️ **它不是 04 各维的分档（80/60/40），别把两者混起来。**
 * 改它要连 `audit_pipeline._PLUS_CUT` 一起改。
 *
 * **先把不计权的那些摘出去。** 评分明细表里偶尔会混进一行「地点（跨城搬迁）」——
 * 那是 Pass/Fail 的门，不是维度。实测 2026-08-23：238 份评分明细里 106 份有这一行，
 * 其中 **96 条写着「上海」** —— 他就在上海，**那是通过**，却被摆成了负面。
 * 判据用 `weighted`（服务端按名字给，见 `_cli.is_weighted_dim`），
 * **不能用「没有分数」或「权重为 0」**：真维度里也有 5 条没打分、716 条权重为 0。
 */
function splitReasons(dims: Dimension[]) {
  const scored = dims.filter((d) => d.weighted !== false);
  const plus = scored.filter((d) => d.score !== null && d.score >= 70);
  const minus = scored.filter((d) => d.score === null || d.score < 70);
  const gateLike = dims.filter((d) => d.weighted === false);
  return { plus, minus, gateLike };
}

export interface JobReadoutActionProps {
  job: Job;
  onExclude?: () => void;
  /** 标「职位已下线」。与 onExclude 是两件事：那是你的判断，这是外面的事实。 */
  onExpire?: () => void;
  /** 状态写进盘上之后叫一声，让上层重新取一次快照（计数、下一步都得跟着变）。 */
  onChanged?: (advance?: boolean, phase?: "now" | "settled") => void;
  /** 「挂了」可以点的原因，来自服务端 `tracker.REASONS`。空数组就不渲染那一排。 */
  reasons?: { value: string; label: string }[];
  /** 主简历 PDF 的地址；这个岗没有定制简历时，详情里给这一份。 */
  baseResumePdf?: string;
  /** 主简历 PDF 是否比源文件旧。 */
  baseResumePdfStale?: boolean;
}

/**
 * 内嵌在窄屏表格行下方时用这个：**不重复头部**。
 */
export function JobReadoutBody(props: JobReadoutActionProps) {
  return <ReadoutBody {...props} />;
}

export function JobReadout(props: JobReadoutActionProps) {
  const { job } = props;
  const label = plainVerdict(job.verdict);
  const color = verdictColor[label as Verdict] ?? undefined;

  return (
    <section className="readout" aria-label={`岗位详情：${job.title}`}>
      <header className="readout-head">
        <div className="readout-head-main">
          <h3 className="readout-title">{job.title}</h3>
          <p className="readout-meta">
            <b>{job.company}</b>
            {" · "}
            {job.viaHeadhunter == null
              ? "没判是猎头还是直招"
              : job.viaHeadhunter ? "猎头代招" : "企业 HR 直招"}
            {job.applied && (
              <span className="sent-chip">
                已投 · {job.applied.statusLabel || job.applied.status}
              </span>
            )}
          </p>
          <p className="readout-facts">
            {[
              job.annual
                ? `年包 ${job.annual.low}-${job.annual.high}万${job.annual.variable ? "+浮动" : ""}${job.salary ? `（原文 ${job.salary}）` : ""}`
                : job.salary,
              job.location,
              job.experience &&
                (job.experience.startsWith("经验")
                  ? job.experience
                  : `经验 ${job.experience}`),
              job.channel && `来自${job.channel}`,
            ]
              .filter(Boolean)
              .join(" · ")}
            {job.salaryMonthsUnknown && <span className="warn">（没写几薪）</span>}
          </p>
          {/* **这家你已经投过几个了。** 列表上挂 92 枚标记是噪音，放在详情页头部，决定投之前一定看得到。 */}
          {job.sameCompanyWarn && (
            <p className="readout-facts warn">{job.sameCompanyWarn}</p>
          )}
        </div>
        <div className="readout-score">
          <em className="score-src">投递优先度</em>
          <b style={{ color }}>{job.score ?? "—"}</b>
          <i style={{ color }}>{actionLabel(label, job.actionLabel)}</i>
          {job.score !== null && (
            <em className="score-src">
              {job.roleFit?.evidence === "missing" ? "缺少 JD · 待核实" : job.roleFit?.evidence === "partial" ? "部分职位正文 · 待核实" : job.evaluated ? "读过 JD、查过公司" : job.jdRead ? "读过职位正文 · 没查公司" : "只按列表信息评的 · 没读 JD、没查公司"}
            </em>
          )}
        </div>
      </header>

      <ReadoutBody {...props} />
    </section>
  );
}

//: 「建议」以什么开头就算「先别投」。与 `build_dashboard._AGAINST` 同值。
const ADVISES_AGAINST = /^[*_ \-—·]*(不投|别投|不建议投|不要投|暂不推荐)/;

const PRIMARY_STEP_VALUES = new Set(["applied", "interview", "offer", "hired"]);

type Marked = {
  prev: string | null;
  label: string;
  then: string;
  value: string;
  pending?: boolean;
  version?: string;
};

type JobStatus = {
  marked: Marked | null;
  reason: string;
  busy: string;
  statusErr: string;
};

const EMPTY_STATUS: JobStatus = { marked: null, reason: "", busy: "", statusErr: "" };
type StatusByJob = Record<string, JobStatus>;
const JobStatusContext = createContext<{
  statuses: StatusByJob;
  setStatuses: Dispatch<SetStateAction<StatusByJob>>;
} | null>(null);

export function JobStatusProvider({ children }: { children: ReactNode }) {
  // 宽屏切岗会卸载详情，撤销所需的版本和拒绝原因要留到用户点回该岗。
  const [statuses, setStatuses] = useState<StatusByJob>({});
  return <JobStatusContext.Provider value={{ statuses, setStatuses }}>{children}</JobStatusContext.Provider>;
}

function ReadoutBody({
  job,
  onExclude,
  onExpire,
  onChanged,
  reasons = [],
  baseResumePdf,
  baseResumePdfStale,
}: JobReadoutActionProps) {
  const statusStore = useContext(JobStatusContext);
  if (!statusStore) throw new Error("JobStatusProvider is required");
  const { statuses, setStatuses } = statusStore;
  // 同岗合并后，屏幕上显示主岗位，状态和撤销仍属于实际投递的那一条。
  const statusJobId = job.applied?.jobId ?? job.id;
  const { marked, reason, busy, statusErr } = statuses[statusJobId] ?? EMPTY_STATUS;
  const setStatus = (update: Partial<JobStatus> | ((current: JobStatus) => Partial<JobStatus>)) =>
    setStatuses((all) => {
      const current = all[statusJobId] ?? EMPTY_STATUS;
      return { ...all, [statusJobId]: { ...current, ...(typeof update === "function" ? update(current) : update) } };
    });
  const setMarked = (update: SetStateAction<Marked | null>) =>
    setStatus(({ marked: current }) => ({ marked: typeof update === "function" ? update(current) : update }));
  const setStatusErr = (statusErr: string) => setStatus({ statusErr });
  const steps = hasServer() ? job.nextStatuses ?? [] : [];
  const canAct = !busy && (!marked || (!marked.pending && job.applied?.status === marked.value));
  const { message } = AntApp.useApp();

  async function mark(value: string, label: string) {
    setStatusErr("");
    setMarked({ prev: null, label, then: "", value, pending: true });
    onChanged?.(true, "now");
    try {
      const r = await postStatus(statusJobId, value);
      setStatus(({ marked: current }) => current?.value === value
        ? { marked: { ...current, prev: r.prev, then: r.then, version: r.version, pending: false }, reason: "" }
        : {});
      onChanged?.(true, "settled");
      if (value === "applied") {
        const key = `status-${job.id}`;
        message.open({
          key,
          type: "success",
          className: "cockpit-flash",
          duration: 20,
          content: (
            <span>
              已记为「我投了」。
              <Button type="link" size="small"
                      onClick={() => { void undoAfterAdvance(r.prev, key, r.version); }}>
                撤销
              </Button>
            </span>
          ),
        });
      }
    } catch (e) {
      const why = (e as Error).message || "没写进去";
      setMarked(marked);
      setStatusErr(why);
      message.error({
        key: `status-${job.id}`,
        className: "cockpit-flash cockpit-flash-error",
        content: `没记上：${why}。界面已经改回去了，再试一次。`,
        duration: 6,
      });
      onChanged?.();
    }
  }

  async function saveReason(value: string) {
    if (!marked || marked.pending || busy) return;
    setStatus({ busy: "reason", statusErr: "", reason: reasons.find((r) => r.value === value)?.label || value });
    try {
      const result = await postStatus(statusJobId, "rejected", value);
      setMarked((current) => current ? { ...current, version: result.version } : current);
      onChanged?.();
    } catch (e) {
      setStatus({ reason, statusErr: (e as Error).message || "没写进去" });
    } finally {
      setStatus({ busy: "" });
    }
  }

  async function undo() {
    if (!marked || marked.pending) return;
    if (busy) return;
    const snapshot = marked;
    setStatus({ busy: "undo", statusErr: "", marked: null });
    try {
      await postStatusUndo(statusJobId, snapshot.prev, snapshot.version);
      setStatus({ reason: "" });
      onChanged?.();
    } catch (e) {
      setMarked(snapshot);
      setStatusErr((e as Error).message || "撤不掉");
    } finally {
      setStatus({ busy: "" });
    }
  }

  async function undoAfterAdvance(prev: string | null, key: string, version: string) {
    message.open({
      key, type: "loading", className: "cockpit-flash",
      content: "正在撤销…", duration: 0,
    });
    try {
      await postStatusUndo(statusJobId, prev, version);
      setStatus(({ marked: current }) => current?.version === version ? { marked: null, reason: "" } : {});
      onChanged?.();
      message.success({
        key, className: "cockpit-flash", content: "已撤销", duration: 2,
      });
    } catch (e) {
      message.error({
        key,
        className: "cockpit-flash cockpit-flash-error",
        content: `没撤成：${(e as Error).message || "没写进去"}`,
        duration: 6,
      });
      onChanged?.();
    }
  }

  const [viewed, setViewed] = useState<boolean | null | undefined>(job.hrViewed);
  async function markViewed(v: boolean | null) {
    const was = viewed;
    setViewed(v ?? undefined);
    setStatusErr("");
    try {
      await postHrViewed(job.hrViewedJobId ?? statusJobId, v);
      onChanged?.();
    } catch (e) {
      setViewed(was);
      setStatusErr((e as Error).message || "没写进去");
    }
  }

  const { plus, minus, gateLike } = splitReasons(job.dimensions);
  const unknowns = job.gates.filter(countsAsUnknown);
  const m = job.materials;
  const fit = roleFitView(job);
  const hasDetail =
    job.dimensions.length > 0 || job.gates.length > 0 || job.gaps.length > 0;
  const applyAbove = Boolean(job.nextStep?.command?.startsWith("/job-apply"));

  return (
    <div className="readout-body">
      {job.discovery?.type === "recommendation" && <p className="act-note">发现来源：{job.discovery.site}平台推荐页{job.discovery.date ? ` · ${job.discovery.date}` : ""}</p>}
      <section className="fit-summary" aria-label="职责匹配">
        <div className="fit-summary-title">
          <b>职责匹配</b><span className="role-fit" data-fit={fit.status}>{fit.label}</span>
          <span className="fit-evidence">{fit.evidence}</span>
        </div>
        <div className="fit-summary-scores">
          <span>专业能力 <b>{fit.score ?? "待核实"}</b>{fit.score != null && "/100"}</span>
          <span>行业经验 <b>{fit.domain ?? "待核实"}</b>{fit.domain != null && "/100"}</span>
          {fit.legacy != null && <span>技能与行业综合参考 <b>{fit.legacy}</b>/100（旧数据）</span>}
        </div>
        {job.roleFit?.reason && <p>{job.roleFit.reason}</p>}
        <p className="fit-evidence">职责匹配仅比较实际职责与已有能力证据；是否投递还须看硬性条件、薪酬、公司和发展等因素。</p>
      </section>
      {job.linkReview && <p className="act-note" title={job.linkReview.proof}>链接核验 · {({active:"仍有招聘入口",readable:"正文可读，招聘状态未确认",expired:"确认下线",restricted:"访问受限，保留待核",unknown:"未能确认招聘状态"} as const)[job.linkReview.status]} · {job.linkReview.checked_at.slice(0, 10)}{job.linkReview.jd_status === "partial" && " · 访客正文不完整，需登录核实"}{job.linkReview.entry_status === "similar_only" && " · 无直接招聘入口"}{job.linkReview.entry_status === "contacted" && " · 已有沟通入口，避免重复招呼"}</p>}
      {job.sourceSalaryConflict && <p className="act-note is-warn">同一职位链接、同一完整 JD 的不同记录存在薪资冲突，请在招聘平台核实，核实前不自动投递。</p>}
      {job.cityConflict && <p className="act-note is-warn">实际工作城市待确认。标题写「{job.cityConflict.title}」，列表地点为「{job.cityConflict.card}」。</p>}
      {job.partialDescription && <p className="act-note is-warn">已读部分正文。未显示的任职要求仍待核实。</p>}
      {job.originalVerdict && <p className="act-note">岗位条件有冲突，原评：{job.originalVerdict}，待核实后重新判断。</p>}
      {job.requirementConflicts?.map(({field, card, body}) => (
        <div className="act-note is-warn" key={field + body}>
          <strong>{field}要求待核实</strong> · 列表写「{card}」，职位正文写「{body}」。投前请确认以哪一处为准。
        </div>
      ))}
      {/* ---- 投递行动区：1. 去投递与材料 -> 2. 结论与话术 -> 3. 记状态 ---- */}
      <div className="act">
        {job.nextStep && (
          <div className="act-row jobstep">
            <span className="jobstep-tag">这个岗</span>
            <span className="jobstep-text">{job.nextStep.text}</span>
            {job.nextStep.command &&
              !(steps.length > 0 && job.nextStep.command.startsWith("/job-outcome")) && (
              <Cmd>{job.nextStep.command}</Cmd>
            )}
          </div>
        )}

        {/* Step 1: 去投递与材料 */}
        <div className="act-row act-links">
          <Button type="default" href={job.url} target="_blank" rel="noopener">
            {job.channel ? `在${job.channel}打开这个职位 ↗` : "打开这个职位 ↗"}
          </Button>
          {/* 没有定制简历时也要有简历可打开 —— 绝大多数岗只有开场白，详情里给主简历兜底。 */}
          {m?.resumePdf ? (
            <Button href={m.resumePdf} target="_blank" rel="noopener">
              打开定制简历 PDF
            </Button>
          ) : baseResumePdf ? (
            <Button href={baseResumePdf} target="_blank" rel="noopener">
              打开主简历 PDF
            </Button>
          ) : null}
          {!m?.resumePdf && baseResumePdf && baseResumePdfStale && (
            <span className="act-note is-warn">
              主简历 PDF 是旧版——发之前先在「你的简历」里重新编译，现在打开的是上一版。
            </span>
          )}
          {m?.resumeStale && (
            <span className="act-note is-warn">
              {`这份比主简历旧（主简历改于${m.resumeStale}）——发之前重出一份：`}
              <Cmd>{`/job-cv ${job.url}`}</Cmd>
            </span>
          )}
          {m?.coverLetter && <span className="act-note">求职信已生成，在同一目录</span>}
          {Boolean(job.otherLocations?.length) && (
            <span className="act-note">
              工作地点 · <a href={job.url} target="_blank" rel="noopener noreferrer">{job.primaryLocation || job.location}</a>
              {job.otherLocations?.map(item => (
                <span key={item.url}>、<a href={item.url} target="_blank" rel="noopener noreferrer">{item.location}</a></span>
              ))}
            </span>
          )}
          {job.duplicates && job.duplicates.length > 0 && (
            <span className="act-note">
              {job.duplicates.some(d => d.url === job.url) ? "同一职位还有重复记录，薪资标法可能不同：" : "这个岗在别处也挂着，价不一样："}
              {job.duplicates.map((d, i) => (
                <a key={d.url} href={d.url} target="_blank" rel="noopener noreferrer">
                  {i > 0 && "、"}
                  {d.salary || "薪资未标"}
                </a>
              ))}
            </span>
          )}
          {job.sameJd && job.sameJd.length > 0 && (
            <span className="act-note is-warn">
              这个岗的职位描述和另外 {job.sameJd.length} 个一字不差，公司写的却不是同一家：
              {job.sameJd.map((d, i) => (
                <a key={d.url} href={d.url} target="_blank" rel="noopener noreferrer">
                  {i > 0 && "、"}
                  {d.company || "公司未写"}
                  {d.salary ? `（${d.salary}）` : ""}
                </a>
              ))}
              。同一个岗两家猎头代招是常事——真是同一个就只投一个，两边都投会撞单
            </span>
          )}
          {unknowns.length > 0 && (
            <span className="act-note is-warn">
              投之前先问清 {unknowns.length} 条（见下方「硬性条件」）
            </span>
          )}
          {onExclude && !job.nextStep && (
            <Button className="act-drop" onClick={onExclude}>
              不投这个岗
            </Button>
          )}
        </div>

        {/* Step 2: 评估结论、投前必问与话术 */}
        {job.advice && (
          <p className={"job-advice" + (ADVISES_AGAINST.test(job.advice)
            ? " is-against" : "")}>
            <b>评估的结论：</b>{job.advice}
          </p>
        )}
        {(job.askBefore?.length ?? 0) === 0
          && plainVerdict(job.verdict) === "可以考虑" && (
          <p className="greet-warn">
            {"这一档的意思是「先问清楚再决定投不投」，而这个岗没写要问什么。"}
            {"发之前先补一份："}
            <Cmd>{`/job-apply ${job.url}`}</Cmd>
          </p>
        )}
        {(job.askBefore?.length ?? 0) > 0 && (
          <div className="ask-before">
            <div className="kicker">投之前先问清这几条</div>
            <ul>
              {job.askBefore!.map((q) => (
                <li key={q}>{q}</li>
              ))}
            </ul>
            <p>
              {plainVerdict(job.verdict) === "可以考虑"
                ? "这个岗属于「先核实」——先跟对面把这几条问清楚，觉得行再发下面的开场白。"
                : "这几条不影响现在投出去，只是等对方回复或约面时记得问一声。"}
            </p>
          </div>
        )}
        {m?.greeting || m?.emailBody || m?.wangshen ? (
          <div className="act-outreach">
            {m.greeting && (
              <>
                <div className="greet-head">
                  <CopyButton text={m.greeting} label="复制开场白" what="打招呼开场白" />
                  <span className="act-label">
                    {m.sendVia ?? (job.channel ? `粘到${job.channel}的聊天框直接发` : "粘到聊天框直接发")}
                  </span>
                  {m.counterpart && (
                    <span className="counterpart-tag">对方是{m.counterpart}</span>
                  )}
                </div>
                {(m.greetingWarn?.length ?? 0) > 0 && (
                  <p className="greet-warn">
                    发之前删掉：{m.greetingWarn!.join("；")}。
                    <i>这里只标不该出现的套话，具体措辞是否合适，你自己看一遍再发。</i>
                  </p>
                )}
                {m.addresseeWarn && (
                  <p className="greet-warn addressee-warn">
                    发之前先看一眼：{m.addresseeWarn}。
                  </p>
                )}
                {m.factWarn && (
                  <p className="greet-warn">
                    发之前先想一下：{m.factWarn}。想不起来出处就把那句删掉；要连材料一起重出：
                    <Cmd>{`/job-apply ${job.url}`}</Cmd>
                  </p>
                )}
                {m.counterpart === "用人方" && (
                  <p className="act-label">
                    对面是用人部门的人，不是 HR。他回你之后，讲具体怎么落地：上手第一件事、他现在卡在哪。别讲职业规划和稳定性。
                  </p>
                )}
                <p className="greeting">{m.greeting}</p>
              </>
            )}
            {(m.emailBody || m.wangshen) && (
              <details className="chan">
                <summary>还要邮件正文或网申自评？</summary>
                {m.emailBody && (
                  <div className="chan-one">
                    <div className="act-label">
                      邮件
                      <CopyIcon text={m.emailBody} what="邮件正文" />
                      {(() => {
                        /* Windows 的 mailto: 走 ShellExecute，URL 上限约 2083 字符——超了会静默截断正文或整个不响应。所以超限时只预填主题。 */
                        const subj = encodeURIComponent(m.emailSubject || "");
                        const body = encodeURIComponent(m.emailBody);
                        const full = `mailto:?subject=${subj}&body=${body}`;
                        const tooLong = full.length > 2000;
                        return (
                          <a
                            className="chan-mail"
                            href={tooLong ? `mailto:?subject=${subj}` : full}
                          >
                            {tooLong
                              ? "用邮箱打开（只预填主题——正文太长，请用上面的复制按钮粘）"
                              : "用邮箱打开（预填主题与正文）"}
                          </a>
                        );
                      })()}
                    </div>
                    {m.emailSubject && (
                      <p className="chan-subj">
                        <span className="act-label">主题</span>
                        {m.emailSubject}
                        <CopyIcon text={m.emailSubject} what="邮件主题" />
                      </p>
                    )}
                    <p className="greeting">{m.emailBody}</p>
                    {(m.emailBodyWarn?.length ?? 0) > 0 && (
                      <p className="greet-warn">
                        发之前删掉：{m.emailBodyWarn!.join("；")}。
                      </p>
                    )}
                  </div>
                )}
                {m.wangshen && (
                  <div className="chan-one">
                    <div className="act-label">
                      网申自评（粘进表单的自我评价栏）
                      <CopyIcon text={m.wangshen} what="网申自评" />
                    </div>
                    <p className="greeting">{m.wangshen}</p>
                    {(m.wangshenWarn?.length ?? 0) > 0 && (
                      <p className="greet-warn">
                        粘进去之前删掉：{m.wangshenWarn!.join("；")}。
                      </p>
                    )}
                  </div>
                )}
              </details>
            )}
          </div>
        ) : null}

        {/* Step 3: 记状态与移出名单 */}
        {(steps.length > 0 || (job.applied && hasServer()) || onExclude || onExpire || marked || statusErr) && (
          <div className="act-decision">
            {steps.length > 0 && canAct && (
              <span className="act-group act-advance">
                {steps.map((s) => (
                  <Button
                    key={s.value}
                    size="small"
                    type={PRIMARY_STEP_VALUES.has(s.value) ? "primary" : "default"}
                    onClick={() => mark(s.value, s.label)}
                  >
                    {s.label}
                  </Button>
                ))}
              </span>
            )}
            {job.applied && hasServer() && canAct && (
              <span className="act-group act-viewed">
                <span className="act-viewed-q">对方点开简历了吗</span>
                {([[true, "点开了"], [false, "还没点开"]] as const).map(
                  ([v, label]) => (
                    <Button
                      key={label}
                      size="small"
                      type={viewed === v ? "primary" : "default"}
                      title={viewed === v
                        ? "再点一下撤销"
                        : "去平台的「投递记录」页看一眼"}
                      onClick={() => markViewed(viewed === v ? null : v)}
                    >
                      {label}
                    </Button>
                  ))}
              </span>
            )}
            {(onExclude || onExpire) && canAct && job.nextStep && (
              <span className="act-group act-remove">
                <span className="act-sep" aria-hidden />
                {onExclude && (
                  <Button size="small" className="act-drop" disabled={Boolean(busy)}
                          onClick={onExclude}
                          title="我不想投这个岗。点了直接写进本机记录，刷新还在；想反悔到页面底部「不投的岗位」里放回">
                    不投这个岗
                  </Button>
                )}
                {onExpire && hasServer() && (
                  <Button size="small" className="act-expire" disabled={Boolean(busy)}
                          onClick={onExpire}
                          title="确认职位下线或报名已截止后再标记。跳到聚合页或要求登录时，请先核实。标记后仍可在「不投的岗位」里放回">
                    职位已下线
                  </Button>
                )}
              </span>
            )}
            {marked && (
              <span className="status-done">
                已记下：{marked.label}
                <button type="button" className="status-undo" onClick={undo}
                        disabled={Boolean(busy) || Boolean(marked.pending)}
                        title={marked.pending ? "正在写入，稍等一下再撤" : "撤回这一笔"}>
                  撤销
                </button>
                {marked.then && (
                  <Cmd>{`${marked.then} ${job.company}`}</Cmd>
                )}
              </span>
            )}
            {marked && marked.value === "rejected" && !marked.pending && reasons.length > 0 && (
              <div className="why-row">
                <span className="why-k">
                  {reason ? "记下了" : "知道原因的话点一下（可以不填）"}
                </span>
                {!reason && reasons.map((r) => (
                  <button type="button" key={r.value} className="why-chip"
                          disabled={Boolean(busy)}
                          onClick={() => saveReason(r.value)}>
                    {r.label}
                  </button>
                ))}
                {reason && <b>{reason}</b>}
              </div>
            )}
            {statusErr && (
              <span className="status-err" role="alert">
                没记上：{statusErr}
              </span>
            )}
          </div>
        )}
      </div>

      {!hasDetail && !job.jdRead && (
        <p className="no-detail">
          这个岗只按列表信息评过——<b>硬性条件一条都还没核对</b>
          {"，也没做公司调研、没比对你的经历缺口。"}
          {applyAbove ? (
            <>
              上面那条 <Cmd>/job-apply</Cmd> 跑完才会有这些。
            </>
          ) : (
            <>
              跑 <Cmd>{`/job-apply ${job.url}`}</Cmd> 才会有这些。
            </>
          )}
        </p>
      )}

      {hasDetail && (
        <>
          <div className="reasons">
            <section className="reason-col reason-plus">
              <h4>对口的地方</h4>
              {plus.length > 0 ? (
                <ul>
                  {plus.map((d) => (
                    <li key={d.name}>
                      <b>{d.name}</b>：{d.note}
                    </li>
                  ))}
                </ul>
              ) : (
                // plus 为空时有两种截然不同的情况：1) 全都没打分；2) 61 个是打过分、只是都低于 70。不能拿 minus.length === 0 判（那个等式**恒为真**）。
                minus.every((d) => d.score === null) ? (
                  <p className="reason-empty">这几项都还没打分，加分项无从谈起。</p>
                ) : (
                  <p className="reason-empty">没有明显加分项——分数主要靠没踩雷撑着。</p>
                )
              )}
            </section>
            <section className="reason-col reason-minus">
              <h4>要掂量的地方</h4>
              {minus.length > 0 ? (
                <ul>
                  {minus.map((d) => (
                    <li key={d.name}>
                      <b>{d.name}</b>：{d.score === null ? `这项没打分——${d.note}` : d.note}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="reason-empty">这 {plus.length + minus.length} 项都不拖后腿。</p>
              )}
            </section>
          </div>
          {/* 不计权的那些（如地点是否跨城）：原样列出来，不判好坏、不说「没打分」——对一道门来说不打分是设计如此。 */}
          {gateLike.length > 0 && (
            <p className="gate-note">
              {gateLike.map((d) => `${d.name}：${d.note}`).join(" · ")}
            </p>
          )}

          <div className="sec-head is-readout">
            <h2>{"硬性条件"}</h2>
            {job.gates.some(
              (g) => g.state === "fail" || countsAsUnknown(g) || g.assumed,
            ) && (
              <span className="sec-note">有一条不满足就别投 ·「还没查到」不算满足</span>
            )}
          </div>
          <GateGrid gates={job.gates} url={job.url} notJudged={job.gatesNotJudged} />

          {job.gaps.length === 0 && job.quality.length === 0 ? (
            <p className="gate-note">
              经历上没有对不上的地方，公司和职位信息也没有要核实的——写材料时按你的真实经历写就行。
            </p>
          ) : (
            <div className="two-col" data-single={job.gaps.length === 0 || job.quality.length === 0}>
              {job.gaps.length > 0 && (
                <section className="slab">
                  <div className="slab-head">
                    <h3>经历对不上的地方</h3>
                    <span className="sec-note">写材料时这几处不能吹</span>
                  </div>
                  {job.gaps.map((g) => (
                    <div className="gap-item" key={g.claim}>
                      {g.kind && <span className="gap-kind">{g.kind}</span>}
                      <span>
                        <strong>{g.claim}</strong>
                        {g.detail && <>{" —— "}{g.detail}</>}
                        {g.overclaim && (
                          <>
                            ，不能写成<s>「{g.overclaim}」</s>
                          </>
                        )}
                        。
                      </span>
                    </div>
                  ))}
                </section>
              )}

              {job.quality.length > 0 && (
                <section className="slab">
                  <div className="slab-head">
                    <h3>待核实的信息</h3>
                    <span className="kicker is-tag">
                      不算进分数
                    </span>
                  </div>
                  <ul className="quality-list">
                    {/* **标题可能是空的。** `04-job-evaluation.md` 给这一节的模板就是纯文本项目符号，无条件渲染 strong 会在行首吊冒号，和隔壁「缺口」那条注释说的「xx —— 。」是同一族残句。 */}
                    {job.quality.map((q, i) => (
                      <li key={`${i}-${q.title}`}>
                        {q.title ? (
                          <>
                            <strong>{q.title}</strong>：{q.detail}
                          </>
                        ) : (
                          q.detail
                        )}
                      </li>
                    ))}
                  </ul>
                  <p className="quality-foot">
                    这些是信息本身没核实清楚，不是岗位的缺点，所以不扣分。投不投你自己定。
                  </p>
                </section>
              )}
            </div>
          )}
        </>
      )}
      <InterviewLog job={job} />
    </div>
  );
}
