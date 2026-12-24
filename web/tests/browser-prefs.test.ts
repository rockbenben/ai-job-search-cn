import assert from "node:assert/strict";
import { after, before, beforeEach, test } from "node:test";
import { createServer, type ViteDevServer } from "vite";

let vite: ViteDevServer;
let hidden: typeof import("../src/data/hidden");
let excluded: typeof import("../src/data/excluded");
let storage: Map<string, string>;

before(async () => {
  vite = await createServer({ server: { middlewareMode: true, hmr: false, watch: null } });
  hidden = await vite.ssrLoadModule("/src/data/hidden.ts");
  excluded = await vite.ssrLoadModule("/src/data/excluded.ts");
});
beforeEach(() => {
  storage = new Map();
  Object.defineProperty(globalThis, "localStorage", { configurable: true, value: {
    getItem: (k: string) => storage.get(k) ?? null,
    setItem: (k: string, v: string) => storage.set(k, v),
  } });
});
after(async () => {
  Reflect.deleteProperty(globalThis, "localStorage");
  await vite.close();
});

test("未标归属的旧偏好不会自动隐藏其他用户的职位", () => {
  storage.set("jobSearchHidden.v1", JSON.stringify({ companies: ["甲公司"] }));
  assert.deepEqual(hidden.loadHidden().companies, ["甲公司"]);
  assert.deepEqual(hidden.loadHidden("乙").companies, []);
  hidden.saveHidden({ ...hidden.EMPTY, companies: ["甲公司"] }, "甲");
  assert.deepEqual(hidden.loadHidden("甲").companies, ["甲公司"]);
  assert.deepEqual(hidden.loadHidden("乙").companies, []);
});

test("旧格式不投标记仅用于匿名快照，命名用户只读取本人增量", () => {
  storage.set("jobSearchExcluded.v1", JSON.stringify(["same-job"]));
  assert.deepEqual([...excluded.loadDelta()], [["same-job", true]]);
  assert.equal(excluded.loadDelta("乙").size, 0);
  storage.set("jobSearchExcluded.v2", JSON.stringify({ "same-job": false }));
  assert.deepEqual([...excluded.loadDelta()], [["same-job", false]]);
  assert.equal(excluded.loadDelta("甲").size, 0);
  excluded.saveDelta(new Map([["same-job", true]]), "甲");
  assert.deepEqual([...excluded.loadDelta("甲")], [["same-job", true]]);
  assert.equal(excluded.loadDelta("乙").size, 0);
});
