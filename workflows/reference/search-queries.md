# 职位搜索查询策略

个性化查询来自活动用户的 `profile/search-queries.md`，由 `/job-setup --section search` 根据 `profile.example/search-queries.md` 生成。本文件只说明策略，不能把占位符传给搜索工具。

## 已安装的 portal CLI（`/job-scrape` 的主路径）

按 `.agents/skills/*/cli/src/cli.ts` 发现已安装的渠道。猎聘优先用 `liepin-search`。新增渠道走 `/job-add-portal`。

## 搜索站点（含各家覆盖方式）

BOSS 直聘、智联招聘、前程无忧优先走工具自带的浏览器能力，缺失时再看 `web-access`，最后用 `site:` 域名限定搜索。登录态与渠道差异见 `workflows/reference/cdp-portals.md`。企业官网和公众号按可核实的域名搜索。

将 `{"city":"城市","queries":["关键词"]}` 从标准输入交给 `python tools/query_yield.py --plan`。按返回的已启用渠道和去重结果执行，`fallback` 仅用于降级，不代表已完成搜索。

### 无 CLI 平台的 `site:` 兜底查询模板
域名按渠道选 `site:zhipin.com`、`site:zhaopin.com` 或 `site:51job.com`，搜索式由 `--plan` 生成。

## 目标城市

从用户资料核对主要城市、可接受城市和明确排除范围。通勤按实际时长判断，只有区名时先说明不确定性。


## 查询分类

根据本人经历和求职目标，按主方向、可迁移方向、相邻方向、兜底排序。保留用户明确排除的范围，低产词先看各平台实际表现。没有跑过与跑过但没有结果要区分，不凭一次低产自动删词。

### 需要主动规避的方向
只收录本人确认的排除项，歧义先问。

### 实测低效、可跳过的关键词
按渠道看有效产出，不把一轮空结果当作永久排除。

## 时间过滤

只看 **14 天内更新** 的职位：CLI 传 `--jobage 14`。

注意猎聘的 `date` 是「更新时间」不是「发布时间」——一个长期挂着的岗位可以有很新的更新
时间。判断职位是否真实在招，看 `04-job-evaluation.md` 的「职位真伪信号」一节，不要只看日期。

## 按焦点调整

用户指定焦点时（如 `/job-scrape <焦点词>`），从匹配的分类里选查询，并额外生成 2-3 条针对该
焦点的查询。
