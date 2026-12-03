import assert from "node:assert/strict";
import test from "node:test";
import { verificationNotice } from "../src/data/portal-verification.ts";

test("明确到需本人验证的网站及步骤，重复记录只提醒一次", () => {
  assert.equal(verificationNotice([
    {name: "BOSS", pageResults: {list: "需验证"}},
    {name: "智联", pageResults: {list: "可读", detail: "需验证"},
     pageHolds: [{label: "职位详情", command: ""}]},
  ]), "BOSS的职位列表；智联的职位详情需要你在原标签页完成验证");
});

test("恢复后移除验证提醒，限流和缺少登录各保留原有状态", () => {
  assert.equal(verificationNotice([{name: "BOSS", pageResults: {list: "可读"}},
    {name: "智联", pageResults: {detail: "需登录"}}, {name: "猎聘", pageResults: {list: "被限流"}}]), "");
});
