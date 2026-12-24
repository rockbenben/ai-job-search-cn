import assert from "node:assert/strict";
import test from "node:test";
import { actionLabel, roleFitView, roleFitSortValue } from "../src/data/role-fit.ts";

test("投递行动标签不再冒充职责匹配，也没有修改持久化键", () => {
  assert.equal(actionLabel("强匹配"), "优先投递");
  assert.equal(actionLabel("值得投"), "建议投递");
  assert.equal(actionLabel("可以考虑"), "先核实");
  assert.equal(actionLabel("不建议"), "暂不推荐");
  assert.equal(actionLabel("跳过"), "已排除");
  assert.equal(actionLabel("值得投", "建议投递（服务端）"), "建议投递（服务端）");
  assert.equal(actionLabel("值得投", ""), "建议投递");
  assert.equal(actionLabel("不满足硬性条件"), "不满足硬性条件");
});
test("旧快照、缺少正文和部分正文都不能冒充真实匹配", () => {
  const old = roleFitView({skill: 90, skillWhy: "历史综合分"});
  assert.equal(old.label, "待核实"); assert.equal(old.score, null); assert.equal(old.legacy, 90);
  for (const evidence of ["missing", "partial"] as const) {
    const job = {roleFit: {status: "high" as const, professional: 92, domain: 89, evidence}};
    assert.equal(roleFitView(job).label, "待核实"); assert.equal(roleFitView(job).score, null);
    assert.equal(roleFitSortValue(job), null);
  }
});
test("实际职责匹配按照已验证状态排序，旧高分不会覆盖不匹配", () => {
  const high = {roleFit: {status: "high" as const, professional: 85, domain: 15, evidence: "complete" as const}};
  const mismatch = {roleFit: {status: "mismatch" as const, professional: 90, evidence: "complete" as const}};
  assert.equal(roleFitView(high).score, 85); assert.equal(roleFitView(high).domain, 15);
  assert.equal(roleFitView(mismatch).score, null);
  assert.ok(roleFitSortValue(high)! > roleFitSortValue(mismatch)!);
});
