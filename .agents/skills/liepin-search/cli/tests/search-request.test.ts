import { expect, spyOn, test } from "bun:test"
import { runSearch, type SearchOpts } from "../src/commands/search.ts"
import { parseJobCards } from "../src/helpers.ts"

const midnightInBeijing = Date.UTC(2020, 0, 15, 16)
const recent = "20200116090000"
const cutoff = "20200102080000"
const old = "20200101235959"

async function search(dates: (string | null)[], options: Partial<SearchOpts> = {}) {
  const jobCardList = dates.map((refreshTime, i) => ({
    job: { jobId: String(i), title: "研发", link: "https://example.org/" + i, refreshTime },
  }))
  const reply = { flag: 1, data: { pagination: { totalPage: 10 }, data: { jobCardList } } }
  // Freeze time only after the request. The shared throttle needs the real clock.
  const clock = spyOn(Date, "now")
  const fetch = spyOn(globalThis, "fetch").mockImplementation(async () => {
    clock.mockReturnValue(midnightInBeijing)
    return Response.json(reply)
  })
  const output = spyOn(process.stdout, "write").mockImplementation(() => true)
  try {
    const status = await runSearch({
      query: "研发", cityCode: "020", cityLabel: "上海", page: 1, jobage: 14, format: "json", ...options,
    })
    expect(status).toBe(0)
    expect(fetch).toHaveBeenCalledTimes(1)
    const form = JSON.parse(String(fetch.mock.calls[0][1]?.body)).data.mainSearchPcConditionForm
    const result = JSON.parse(output.mock.calls.map(([part]) => String(part)).join(""))
    return { form, meta: result.meta, ids: result.results.map((job: { id: string }) => job.id) }
  } finally {
    clock.mockRestore()
    output.mockRestore()
    fetch.mockRestore()
  }
}

for (const page of [1, 2, 10]) {
  test(`page ${page}: filter by Beijing date locally, including the cutoff`, async () => {
    const { form, meta, ids } = await search([recent, cutoff, old, null], { page })
    expect(form).toMatchObject({ currentPage: page - 1, pubTime: "", city: "020", dq: "020", key: "研发" })
    expect(ids).toEqual(["0", "1"])
    expect(meta).toMatchObject({ page, count: 2, hasNext: page < 10, droppedTooOld: 1, droppedNoDate: 1 })
  })

  test(`page ${page}: strict mode reports both causes of an empty result`, async () => {
    const { meta, ids } = await search([null, old, null], { page })
    expect(ids).toEqual([])
    expect(meta).toMatchObject({ droppedTooOld: 1, droppedNoDate: 2, recoveredNoDate: 0 })
  })

  test(`page ${page}: recover only undated cards from the same response`, async () => {
    const { meta, ids } = await search([null, old, null], { page, retryUndated: true })
    expect(ids).toEqual(["0", "2"])
    expect(meta).toMatchObject({ droppedTooOld: 1, droppedNoDate: 0, recoveredNoDate: 2 })
  })

  test(`page ${page}: keep strict results when at least one job is recent`, async () => {
    const { meta, ids } = await search([recent, null], { page, retryUndated: true })
    expect(ids).toEqual(["0"])
    expect(meta).toMatchObject({ droppedNoDate: 1, recoveredNoDate: 0 })
  })
}

test("default search preserves cards with missing screening fields", async () => {
  const { form, ids } = await search([recent])
  expect(form).toMatchObject({ eduLevel: "", workYearCode: "0", salary: "", industry: "", compScale: "" })
  expect(ids).toEqual(["0"])
})

test("explicit standalone filters reach the corresponding server fields", async () => {
  const { form } = await search([recent], { edu: "1", years: "2", salary: "3", industry: "4", compScale: "5" })
  expect(form).toMatchObject({ eduLevel: "1", workYearCode: "2", salary: "3", industry: "4", compScale: "5" })
})

test("a rejected filter is never interpreted as an empty search", () => {
  expect(() => parseJobCards({ flag: 0 })).toThrow(expect.objectContaining({ code: "RATE_LIMITED" }))
})
