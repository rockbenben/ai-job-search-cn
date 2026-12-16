# /job-html-report —— 投后分析报表：哪类岗回复率高、卡在哪一环

拿 `job_search_tracker.csv` 和 `documents/applications/` 下的投递归档，生成一份**自包含的 HTML 报表**。产物就是**一个 `.html` 文件**——不用起服务、没有任何依赖，浏览器直接打开就能看。

本命令里所有路径——输入和输出——都是**活动用户的**，即在 `users/<活动用户>/` 下（解析规则见 `AGENTS.md`「活动用户与多用户」）。**先读 `.active_user`**；缺失或为空就让用户去跑 `/job-setup` 或 `/job-user`，然后停。**这份报表只汇总一个人的投递——绝不许把 `users/` 下几个人的行合在一起。**

## Step 0：解析参数

- **没给任何参数** → 输出到活动用户的 `reports/application-dashboard.html`（即 `users/<活动用户>/reports/application-dashboard.html`）
- **给了一个路径**（例 `/job-html-report ~/Desktop/report.html`）→ **原样用那个路径**（那是他自己选的，可以在 `users/` 之外）
- `--open` 交给脚本处理。将用户指定的路径和选项原样传入。

## Step 1：生成离线报告

```bash
python tools/application_report.py
```

以脚本输出为准。没有有效投递记录时，引导用 `/job-outcome` 登记；资料有误时指出具体问题，不猜测缺项。报告包含私人备注，只交付本地路径。

## Step 2：解释结果

按投递次数统计，同公司不同岗位分别计数。`job-outcome.md` 归档只补充材料。漏斗按曾到达各阶段的累计次数解读，当前状态互斥。没有回复且多数还在等待窗口内时，`outcome_stats` 按 `followups.QUIET_DAYS` 判断，暂不展示比例。没有分母时也不能说比例为零。

对照平台、行业与谁在招，区分公司直招和猎头。渠道由 `tracker.channel_of` 从 `channel` 或 `source` 推断，未识别的来源不猜。样本少时说明局限，避免凭一两条记录建议换方向。选一个最值得调整的环节，结合具体岗位给出一条能执行的建议，不催用户追问。

## Step 3：交付

给出本地路径并说明打开结果。用户要求重新打开已生成的报告时，无需重新导出。

```bash
python -c "import pathlib,sys,webbrowser; webbrowser.open(pathlib.Path(sys.argv[1]).resolve().as_uri())" "<报告路径>"
```

没有执行权限时说明未能打开，保留文件路径供用户手动打开。
