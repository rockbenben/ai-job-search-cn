import type { Portal } from "../types";

const stages = { list: "职位列表", detail: "职位详情", salary: "薪资" } as const;

export function verificationNotice(portals: Pick<Portal, "name" | "pageResults" | "pageHolds">[]) {
  const sites = portals.flatMap(portal => {
    const steps = new Set(portal.pageHolds?.map(hold => hold.label));
    for (const stage of ["list", "detail", "salary"] as const) {
      if (portal.pageResults?.[stage] === "需验证") steps.add(stages[stage]);
    }
    return steps.size ? [portal.name + "的" + [...steps].join("、")] : [];
  });
  return sites.length ? sites.join("；") + "需要你在原标签页完成验证" : "";
}
