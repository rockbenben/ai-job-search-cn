# 职位搜索查询策略

只使用活动用户 `profile/search-queries.md` 的实际查询。建档模板为 `profile.example/search-queries.md`。补充搜索偏好走 `/job-setup --section search`。

## 已安装的 portal CLI（`/job-scrape` 的主路径）

按 `.agents/skills/*/cli/src/cli.ts` 发现已安装的渠道。猎聘优先用 `liepin-search`。新增渠道走 `/job-add-portal`。

## 搜索站点（含各家覆盖方式）

渠道顺位与降级见 `workflows/reference/cdp-portals.md`。企业官网和公众号只查可核实来源。

### 无 CLI 平台的 `site:` 兜底查询模板
将城市与查询词列表按 `job-scrape.md` 的输入格式交给 `python tools/query_yield.py --plan`。按返回的渠道执行，`fallback` 仅用于降级，不算已搜索。

## 目标城市

从用户资料核对主要城市、可接受城市和明确排除范围。通勤按实际时长判断，只有区名时先说明不确定性。

## 查询分类

按主方向、可迁移方向、相邻方向、兜底排序。区分没有执行和执行后无结果。

### 需要主动规避的方向
只收录本人确认的排除项，歧义先问。

### 实测低效、可跳过的关键词
按渠道看有效产出，不把一轮空结果当作永久排除。

## 时间过滤

按计划中的 14 天窗口筛选。猎聘 `date` 是更新时间，结合 `04-job-evaluation.md` 的「职位真伪信号」判断是否还在招。

## 按焦点调整

用户指定焦点时（如 `/job-scrape <焦点词>`），从匹配的分类里选查询，并额外生成 2-3 条针对该
焦点的查询。
