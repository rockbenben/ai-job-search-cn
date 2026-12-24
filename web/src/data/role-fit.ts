import type { Job } from "../types";

/** 显示名称与持久化判词分离，旧命令和筛选键继续可用。 */
const actionLabels: Record<string, string> = {
  强匹配: "优先投递", 值得投: "建议投递", 可以考虑: "先核实",
  不建议: "暂不推荐", 跳过: "已排除",
};
export function actionLabel(canonical: string, provided?: string): string {
  return provided?.trim() || (actionLabels[canonical] ?? canonical);
}

const fitLabels = {high: "高度匹配", good: "较匹配", partial: "部分匹配", mismatch: "不匹配", uncertain: "待核实"};
const evidenceLabels = {complete: "已取得完整 JD", partial: "仅有部分 JD", missing: "缺少 JD"};

export function roleFitView(job: Pick<Job, "roleFit" | "skill" | "skillWhy">) {
  const fit = job.roleFit;
  // 完整证据是显示明确匹配档次的前提；旧快照中混合技能分仅供参考。
  const status = fit?.evidence === "complete" ? fit.status : "uncertain";
  const score = status !== "uncertain" && typeof fit?.professional === "number"
    && (status !== "mismatch" || fit.professional < 40) ? fit.professional : null;
  const domain = fit?.evidence === "complete" && typeof fit.domain === "number" ? fit.domain : null;
  const legacy = !fit && typeof job.skill === "number" ? job.skill : null;
  const evidence = fit ? evidenceLabels[fit.evidence] : "旧快照缺少独立职责匹配证据";
  const title = [evidence, score != null ? `专业能力 ${score}/100` : "专业能力分待核实",
    domain != null ? `行业经验 ${domain}/100` : "", fit?.reason,
    legacy != null ? `旧技能与行业综合参考 ${legacy}/100（不是职责匹配分）` : "",
    legacy != null ? job.skillWhy : ""].filter(Boolean).join(" · ");
  return { status, label: fitLabels[status], score, domain, legacy, evidence, title };
}

/** 保持原 skill 排序控件的 ID，按真实匹配档级排序，不使用旧合成分填补未知。 */
export function roleFitSortValue(job: Pick<Job, "roleFit" | "skill" | "skillWhy">): number | null {
  const fit = roleFitView(job);
  if (fit.status === "uncertain") return null;
  const tier = { mismatch: 1, partial: 2, good: 3, high: 4 }[fit.status];
  return tier * 101 + (fit.score ?? 0);
}
