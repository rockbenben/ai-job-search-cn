---
name: job-application-assistant
description: >
  求职顾问与材料助手：看这个岗能不能投、按岗位改简历、写打招呼话术和求职信、
  准备面试。聊到求职就自动接管，不必记命令。
  触发词：求职、投递、这个岗能投吗、简历、求职信、面试、岗位匹配、职业规划、
  job posting、CV、cover letter、interview prep、apply
allowed-tools: Read, Glob, Grep, WebFetch, WebSearch, Edit, Write, AskUserQuestion
---

# 求职助手

先遵守根目录 `AGENTS.md`。按任务选读参考资料，工作流另有必读要求时照办。

- 评估岗位用 `workflows/reference/04-job-evaluation.md`
- 撰写材料用 `workflows/reference/03-writing-style.md`
- 定制简历查 `workflows/reference/05-cv-templates.md`
- 写开场白、邮件或求职信查 `workflows/reference/06-outreach-templates.md`
- 准备面试用 `workflows/reference/07-interview-prep.md`

## 咨询与执行按宿主权限区分

普通咨询先读资料、给判断、写建议。用户已明确要求抓岗、评估或准备材料，且当前
会话具备所需权限时，直接转入对应命令的工作流，不要求用户再输入一次命令。
默认由用户自己投递，不能因自动转入工作流而代投。仅用户当次明确指定 `/job-auto --submit <平台> --limit <数量>` 时，按 `workflows/job-auto.md` 的独立投递分支执行。

**Codex** 按当前会话的实际工具和权限执行，映射见 `docs/codex.md`。
`allowed-tools` 不能用作 Codex 的权限白名单。仅在缺少能力或权限时提示用户接手。

**支持并执行 `allowed-tools` 限制的宿主**：这份咨询壳不申请 Bash 或 Agent。
出材料需要编译与审稿时，若不能直接切换到命令壳，就让用户敲
`/job-apply <职位链接>`；需要定制简历则给 `/job-cv <职位链接>`。
权限由目标命令壳自己的工作流派生，不绕过宿主限制，也不用 Write 手搓材料代替。

给用户的命令写法按 `AGENTS.md`「每一处引导都要写出该敲的命令」适配：
Codex 给 `$job-apply <职位链接>`；其它工具默认保留斜杠（含未识别助手、OpenCode GUI）；
OpenCode CLI 按用户实测给「请读取并执行 workflows/job-apply.md <职位链接>」。
这份壳各族逐字相同、不经过渲染层，由读到它的助手现场适配。
