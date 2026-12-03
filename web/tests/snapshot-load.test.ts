import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { createServer, type ViteDevServer } from "vite";

let vite: ViteDevServer;
let loadSnapshot: typeof import("../src/data/load").loadSnapshot;
before(async () => {
  vite = await createServer({ server: { middlewareMode: true, hmr: false, watch: null } });
  ({ loadSnapshot } = await vite.ssrLoadModule("/src/data/load.ts"));
});
after(() => vite.close());

test("本机服务首次请求超时，显示超时原因", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  t.mock.method(globalThis, "fetch", (_url, { signal }) =>
    new Promise((_, reject) => signal.addEventListener("abort", () => reject(signal.reason))));
  const pending = loadSnapshot();
  t.mock.timers.tick(20000);
  assert.match((await pending).loadError ?? "", /20 秒/);
});

test("收到损坏的数据时显示格式错误", async (t) => {
  t.mock.method(globalThis, "fetch", async () => new Response("{"));
  assert.match((await loadSnapshot()).loadError ?? "", /格式/);
});

test("本机服务页面首次断连也显示错误", async (t) => {
  t.mock.method(globalThis, "fetch", async () => { throw new TypeError("offline"); });
  Object.defineProperty(globalThis, "window", { configurable: true, value: { __API_TOKEN__: "fixture" } });
  try {
    assert.match((await loadSnapshot()).loadError ?? "", /连不上/);
  } finally {
    Reflect.deleteProperty(globalThis, "window");
  }
});
