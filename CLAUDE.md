# CLAUDE.md — Claude Code 特化入口

**先读并遵守 @AGENTS.md 的全部规则**——角色、活动用户与多用户解析、全局安全铁律、
能力对照表都在那里；21 条命令的索引表在 `workflows/INDEX.md`。本文件不复述。

以下仅为 Claude Code 特有的补充。

## Slash 命令与 skill 触发

- 命令入口由 `python tools/gen_entries.py` 生成，触发后执行对应的 `workflows/<名>.md`。
- 只在 `.claude/skills/job-application-assistant/SKILL.md` 编辑手写咨询入口，同一命令会同步其他工具。
- `allowed-tools` 必须覆盖工作流的实际调用。修改方法见 `CONTRIBUTING.md`「改技能壳」。

## 能力对照表的 Claude 侧落点

- Gmail 读取 → `mcp__claude_ai_Gmail__*`（claude.ai Settings → Connectors → Gmail）
- Notion 写入 → Notion MCP（OAuth）
- 浏览器取数与页面操作（含登录态） → **先用 Claude 浏览器扩展**
  （`mcp__claude-in-chrome__*`：`tabs_context_mcp` 拿标签页上下文、`navigate`、
  `computer` 点击/输入/截图、`read_page` 读可达性树）。先核实当前窗口和网站账号。
  扩展不可用时按 `workflows/reference/cdp-portals.md`「执行时自动选择浏览器」继续，先尝试已有的 Ego Lite 和其他直控工具。
  所有浏览器方式都不可用时再用 `site:` 搜索公开内容。
  ⚠️ 但**先看平台有没有公开 API**（猎聘就有，走它的 CLI 比读页面干净得多）——
  完整顺位见 `AGENTS.md`「取数渠道的顺位」，浏览器只是其中的第 2、3 层。

## 产出内容规则

- outreach 文案或简历里提及 agentic coding / AI 工具时，明确点名 **Claude Code**。
