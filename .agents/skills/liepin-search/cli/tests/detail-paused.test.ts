import { afterEach, describe, expect, test } from "bun:test"
import { runDetail } from "../src/commands/detail.ts"
import { extractPausedJobNotice, htmlFetch } from "../src/helpers.ts"

const paused = await Bun.file(new URL("./fixtures/detail-paused.html", import.meta.url)).text()
const detail = await Bun.file(new URL("./fixtures/detail-job.html", import.meta.url)).text()
const originalFetch = globalThis.fetch
const originalStderr = process.stderr.write
const url = "https://www.liepin.com/a/79395805.shtml"
afterEach(() => { globalThis.fetch = originalFetch; process.stderr.write = originalStderr })

describe("当前职位已暂停招聘（HTTP 200）", () => {
  test("精确主区域停招文案，推荐列表的按钮不能替代当前职位", () => {
    expect(extractPausedJobNotice(paused)).toBe("该职位已暂停招聘")
    expect(extractPausedJobNotice(paused.replace("猎头顾问", "示例公司"))).toBe("该职位已暂停招聘")
    expect(extractPausedJobNotice(paused.replace("示例职位", "【行业】示例职位"))).toBe("该职位已暂停招聘")
    // 实际另有 11992 字节的停招响应，推荐尚未 SSR；主卡证据仍完整。
    expect(extractPausedJobNotice(paused.split('<div class="love-job-container">')[0]! + "</body></html>")).toBe("该职位已暂停招聘")
  })
  test("仅 class 没有明确停招文字、隐藏主容器与脚本内模板均不判关闭", () => {
    expect(extractPausedJobNotice(paused.replace("该职位已暂停招聘", "当前无法显示"))).toBeNull()
    expect(extractPausedJobNotice(paused.replace('class="stop-apply-header"', 'class="stop-apply-header" hidden'))).toBeNull()
    expect(extractPausedJobNotice(paused.replace('class="stop-apply-header"', 'class="prefix-stop-apply-header"'))).toBeNull()
    expect(extractPausedJobNotice(paused.replace('<div class="stop-apply-header">', '<template><div class="stop-apply-header">').replace('</div>\n<div class="love-job-container">', '</div></template>\n<div class="love-job-container">'))).toBeNull()
  })
  test("正常详情及推荐区域内停招文本不影响主职位", () => {
    expect(extractPausedJobNotice(detail)).toBeNull()
    expect(extractPausedJobNotice(paused.replace('<div class="stop-apply-header">', '<div class="love-job-container"><div class="stop-apply-header">'))).toBeNull()
    expect(extractPausedJobNotice(paused.replace('<div class="stop-apply-header">', '<div class="stop-apply-header"></div>'))).toBeNull()
  })
  test("完整 URL 仅一请求，停招为 NOT_FOUND 而非 PARSE_FAILED", async () => {
    let calls = 0
    let stderr = ""
    process.stderr.write = ((chunk: unknown) => { stderr += String(chunk); return true }) as typeof process.stderr.write
    // 实际停招页逾 200KB；用空白补齐到非挑战页面的大小，fixture 仅存实际必要结构。
    globalThis.fetch = (async () => {
      calls++
      const res = new Response(paused + " ".repeat(5000), { status: 200 })
      Object.defineProperty(res, "url", { value: url })
      return res
    }) as typeof fetch
    expect(await runDetail({ id: url, format: "json" })).toBe(1)
    expect(calls).toBe(1)
    expect(stderr).toContain("NOT_FOUND")
    expect(stderr).toContain("该职位已暂停招聘")
  })
  test("落点变成别的职位时，不把对方停招提示当作本职位的", async () => {
    globalThis.fetch = (async () => {
      const res = new Response(paused + " ".repeat(5000), { status: 200 })
      Object.defineProperty(res, "url", { value: "https://www.liepin.com/a/79395806.shtml" })
      return res
    }) as typeof fetch
    await expect(htmlFetch(url)).rejects.toMatchObject({ code: "PARSE_FAILED" })
  })
})
