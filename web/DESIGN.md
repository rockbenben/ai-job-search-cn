---
version: beta
name: 晴纸工作台 · 总览页设计契约
description: web/src 总览页（React 19 + antd 6 + cockpit.css）的设计系统正本。令牌取自 theme/tokens.ts 与 cockpit.css 的 :root / [data-theme="dark"]，与代码一一对应；默认浅色纸面工作台，支持右上角一键切换深色。

colors:
  bay: &bay "#F4F6F8"
  panel: &panel "#FFFFFF"
  panel-raised: &panel-raised "#EBF0F4"
  edge: "#DCE3EA"
  edge-strong: "#B8C4D0"
  lit: &lit "#111827"
  dim: &dim "#475569"
  faint: &faint "#5A6778"
  data: &data "#0F766E"
  data-deep: "#115E59"
  caution: "#A15C07"
  lock: "#BE123C"
  lock-deep: &lock-deep "#9F1239"
  on-data: &on-data "#FFFFFF"
  on-lock: &on-lock "#FFFFFF"

  # antd `ThemeConfig` 角色名映射（见 tokens.ts）
  antd-colorBgBase: *bay
  antd-colorBgContainer: *panel
  antd-colorBgElevated: *panel-raised
  antd-colorPrimary: *data
  antd-onPrimary: *on-data
  antd-colorText: *lit
  antd-colorTextSecondary: *dim
  antd-colorTextTertiary: *faint

dark-colors:
  bay: "#0F141B"
  panel: "#161E27"
  panel-raised: "#1E2834"
  edge: "#2A3644"
  edge-strong: "#3C4C5E"
  lit: "#EDF2F7"
  dim: "#A9B6C4"
  faint: "#8999AA"
  data: "#3CCBBF"
  data-deep: "#1E6E68"
  caution: "#E8AC3A"
  lock: "#F06B63"
  lock-deep: "#8A332E"
  on-data: "#0F141B"
  on-lock: "#EDF2F7"

typography:
  display-score:
    fontFamily: "var(--mono)"
    fontSize: 46px
    fontWeight: 700
    lineHeight: 0.90
    letterSpacing: 0px
  number-xl:
    fontFamily: "var(--mono)"
    fontSize: 34px
    fontWeight: 700
    lineHeight: 1
    letterSpacing: 0px
  number-lg:
    fontFamily: "var(--mono)"
    fontSize: 26px
    fontWeight: 700
    lineHeight: 1
    letterSpacing: 0px
  number-md:
    fontFamily: "var(--mono)"
    fontSize: 22px
    fontWeight: 700
    lineHeight: 1
    letterSpacing: 0px
  title-lg:
    fontFamily: "var(--mono)"
    fontSize: 17px
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: 0px
  body-md:
    fontFamily: sans
    fontSize: 15px
    fontWeight: 400
    lineHeight: 1.7
    letterSpacing: 0px
  label-md:
    fontFamily: sans
    fontSize: 13.5px
    fontWeight: 500
    lineHeight: 1.5
    letterSpacing: 0px
  body-sm:
    fontFamily: sans
    fontSize: 13px
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: 0px
  meta-md:
    fontFamily: sans
    fontSize: 12.5px
    fontWeight: 400
    lineHeight: 1.45
    letterSpacing: 0px
  meta-sm:
    fontFamily: sans
    fontSize: 12px
    fontWeight: 400
    lineHeight: 1.4
    letterSpacing: 0px
  number-sm:
    fontFamily: "var(--mono)"
    fontSize: 11px
    fontWeight: 500
    lineHeight: 1.35
    letterSpacing: 0px
  stamp-glyph:
    fontFamily: "var(--serif)"
    fontSize: 14px
    fontWeight: 700
    lineHeight: 1
    letterSpacing: 0px

rounded:
  none: 0px
  stamp: 2px
  badge: 4px
  control: 6px
  panel: 10px

spacing:
  xxs: 2px
  xs: 4px
  sm: 6px
  md: 8px
  lg: 10px
  xl: 12px
  xxl: 14px
  section: 24px
  gutter: clamp(16px, 2.5vw, 34px)

components:
  stamp-pass:
    backgroundColor: "{colors.data}"
    textColor: "{colors.on-data}"
    typography: "{typography.stamp-glyph}"
    rounded: "{rounded.stamp}"
    width: 30px
    height: 30px
  stamp-fail:
    backgroundColor: "{colors.lock-deep}"
    textColor: "{colors.on-lock}"
    typography: "{typography.stamp-glyph}"
    rounded: "{rounded.stamp}"
    width: 30px
    height: 30px
  stamp-unknown:
    backgroundColor: "color-mix(in srgb, {colors.caution} 9%, transparent)"
    textColor: "{colors.caution}"
    typography: "{typography.stamp-glyph}"
    rounded: "{rounded.stamp}"
    width: 30px
    height: 30px
  stamp-na:
    backgroundColor: transparent
    textColor: "{colors.faint}"
    typography: "{typography.stamp-glyph}"
    rounded: "{rounded.stamp}"
    width: 30px
    height: 30px
  panel-card:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.lit}"
    typography: "{typography.body-md}"
    rounded: "{rounded.panel}"
    padding: "{spacing.xxl}"
  rail-cell:
    backgroundColor: "{colors.panel-raised}"
    textColor: "{colors.data}"
    typography: "{typography.number-xl}"
    rounded: "{rounded.control}"
    states:
      - default
      - hover
      - focus-visible
      - active
  shortlist-row:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.lit}"
    typography: "{typography.body-md}"
    rounded: "{rounded.control}"
    height: 34px
    states:
      - default
      - hover
      - selected
      - focus-visible
  chip-meta:
    backgroundColor: "{colors.panel-raised}"
    textColor: "{colors.dim}"
    typography: "{typography.meta-md}"
    rounded: "{rounded.badge}"
    padding: "1px 7px"
    states:
      - default
      - hover
      - disabled
  button-default:
    backgroundColor: transparent
    textColor: "{colors.dim}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.control}"
    height: 34px
    states:
      - default
      - hover
      - focus-visible
      - disabled
  input-search:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.lit}"
    typography: "{typography.body-md}"
    rounded: "{rounded.control}"
    height: 34px
    states:
      - default
      - hover
      - focus-visible
      - error

states:
  hover:
    components:
      - rail-cell
      - shortlist-row
      - chip-meta
      - button-default
    requirement: cockpit.css 有 24 条 hover 规则（2026-11-18 重数）；antd 表格行由 tokens.ts 的 rowHoverBg 接管。
  focus-visible:
    components:
      - rail-cell
      - shortlist-row
      - button-default
      - input-search
    requirement: 一律 2px solid {colors.data} + outline-offset 2px；非文字对比 8.56:1，满足 3:1。
  active:
    components:
      - rail-cell
      - chip-meta
      - button-default
    requirement: 一档静态底色（沉到 bay、字提到 lit）。这一页 motion:false，按下不能靠动画。表行与 .have-jump 故意不进这一套。
  disabled:
    components:
      - chip-meta
      - button-default
    requirement: 14 条规则（2026-11-18 重数）；文案侧由 test_web_copy 的 ADisabledControlPromisesNothing 盯住「禁用态不许承诺还没发生的事」。
  loading:
    components:
      - button-default
      - rail-cell
    requirement: 有意不用。写操作一律乐观更新 + 可回滚，spinner / 变灰恰恰是用户报过四次的那个「点了没反应」。
  empty:
    components:
      - panel-card
    requirement: EmptySectionsSayTheyAreEmpty 断言空区块必须自陈是空的。
  error:
    components:
      - input-search
    requirement: 用 {colors.lock} 表述越界与不满足；ReassuranceIsNotStyledAsWarning 禁止把安慰渲染成警告。

rules:
  - 克制微圆角与形制分工。外层工作面板 10px（--r-lg）、交互控件 6px（--r-md）、状态标签 4px（--r-sm）、四态判定方章 2px（--r-stamp），不使用药丸形（999px）。
  - 等宽字体只给纯数字与拉丁文，且不加字距——0.17em 摊在数字上会把一个数拆成几个。中文进 mono 类由 test_css_and_cjk_text 拦。
  - 汉字不许小于 12px（FLOOR=12.0），由 test_cjk_never_goes_below_the_floor 拦静态字面量；数据驱动的文案它测不到。
  - 颜色只用语义 CSS 变量（中性档 + 语义色，浅色在 :root、深色在 [data-theme="dark"]），不在应用代码里写 hex 或 rgba。
  - 要半透明底纹就从语义色派生（color-mix(in srgb, var(--data) 8%, transparent)），不另写字面量。
  - 压暗用的黑色 alpha（方章斜纹、浮层投影）不算配色，不受上一条约束；除此之外不许出现 rgba。
  - 覆盖 antd 组件与本层控件的定点样式，作用域必须从 body 起，不能挂 .cockpit：面板（Modal）与 Tooltip 是 portal 到 body 的，挂在 .cockpit 底下的一条都进不去。钉在 test_css_and_cjk_text 的作用域判据上。
  - 分层靠明度差、{colors.edge} 边线、微弱纸面阴影与留白，不堆重度投影；浮层用真实投影压住背景。
  - inline style 只许用于**由数据算出来的值**（进度条宽度、判词颜色）；静态样式一律进 class。
  - 写盘按钮点下去，屏幕上必须立刻有东西变（乐观更新 + 失败回滚）；不许用 spinner 或变灰冒充反馈。
  - 关掉 antd 进场动画（motion: false），因为 prefers-reduced-motion 下 antd 会把元素停在 opacity:0 那一帧。
  - 关掉 antd 的中文按钮插空格（button.autoInsertSpace: false），否则「挂了」上屏变成「挂 了」。
  - 给用户看的措辞换成内地求职者自己的话；内部框架词与判定码不上屏，由 test_display_wording 扫。
  - 从文件正文流向界面的字段要先剥掉 markdown 标记（** 与反引号），显示层负责，不让星号上屏。
  - 每一处「下一步」都要写出可以照敲的命令，且只写一条。
---

# 晴纸工作台 · 总览页设计契约

## Overview

这一页是**本机跑的求职流水线工作台**（`tools/serve.py` 端上 `web/dist`，端口 29029），
不是公开站点。它的气质是「晴纸工作台」：浅色纸面底为默认（右上角支持一键切换深色并写入本地偏好）、
克制微圆角、四态方章、等宽数字纵向对齐。桌面端（`> 1024px`）采用左右双栏 Master-Detail 布局——左侧扫描筛选岗位，右侧固定展示详情与「去投递 → 话术 → 记状态」三步行动卡；窄屏退回单栏表格就地展开，兼容全部可达性与触控要求。

## Colors

支持浅色（默认 `:root`）与深色（`[data-theme="dark"]`）两套调色板：`{colors.bay}` 为画布底，`{colors.panel}` 为主卡片面，`{colors.panel-raised}` 为次级底与悬停/选中底。
浅色下文字三档 `{colors.lit}` / `{colors.dim}` / `{colors.faint}` 对最不利面 `#EBF0F4` 实测 15.46 / 6.60 / 5.02:1；深色下对最亮面 `#1E2834` 实测 13.24 / 7.23 / 5.11:1。
语义色四个：`{colors.data}` 青＝读数与「满足」，`{colors.caution}` 琥珀＝待确认，`{colors.lock}` 红＝不满足与越界，`{colors.faint}` 兼作「跳过」；另有 `--on-data` / `--on-lock` 保证实心强调按钮与方章印文对比度 >= 5.47:1。

`tests/test_contrast.py` 会同时对 `palette`（浅色）与 `darkPalette`（深色）逐项校验，注释与色值对不上即红。

## Typography

正文走 `body-md`（15px / 1.7），次要说明走 `label-md`、`body-sm`、`meta-md`、`meta-sm`。

frontmatter 里 `fontFamily` 只写三个短名，不写字面量——它们是**指向正本的引用**，
正本各只有一份，抄进本文就会和代码飘：

```
sans   antd fontFamily 令牌 = tokens.ts 的 FONT_SANS
       "Noto Sans SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif
mono   cockpit.css:29 --mono（tokens.ts 的 fontFamilyCode 是同族另一份字面量）
serif  cockpit.css:30 --serif，只给方章的印文用
```

`mono` / `serif` 有 CSS 变量可直接 `var(--mono)`；`sans` 没有（页面从 `body` 继承），
所以本文用 `sans` 这个名字指代它，不复制那串。

其中 `{typography.meta-md}` 12.5px 是**全页用量最大的档**（`var(--fs-meta)` 在 cockpit.css 出现 77 次，2026-11-18 重数），
`{typography.meta-sm}` 12px 是中文的地板。
`{typography.number-sm}` 11px 只许进纯数字与拉丁文（`.mono-label`、`.rail-step`）。
数字展示档 `number-md` … `display-score` 是给分数和流水线读数用的等宽大字，
不构成文字层级。

文字档现在落在 `cockpit.css` 的 `:root` 上：`--fs-micro` 12 / `--fs-meta` 12.5 /
`--fs-small` 13 / `--fs-label` 13.5 / `--fs-content` 14 / `--fs-body` 15，另有一枚
`--fs-stamp` 14 给方章印文（那一格见方里的单字不是文字层级，别混进标度）。
原来 20 个散取值里的 14.5 与 15.5 是纯漂移，各收进相邻一档（差 0.5px，无视觉台阶）。
**数字与拉丁的小字号 11 / 11.5px 与展示用大字（17 / 19 / 20 / 22 / 25 / 26 / 27 / 28 / 34 / 46）
仍写字面量**：前者是层级不是文字档，后者每个数都绑在它那块盒子里，
硬套一套「大字标度」是给不存在的需求让路。

## Layout

`.cockpit` 居中，`max-width: 1480px`，两侧留出 `{spacing.gutter}`（`clamp(16px, 2.5vw, 34px)`）。顶部是精简的「下一步」行动条；主工作区（`#positions`）在宽屏（`> 1024px`）分为两栏（`.positions-split`：`minmax(380px, 430px) 1fr`）：左侧 `.list-pane` 集中放进度切换、搜索筛选与紧凑岗位卡片（`.split-item`），右侧 `.detail-pane` 吸顶显示当前选中岗位的完整详情与「1. 链接/PDF → 2. 结论/话术 → 3. 记状态」三步行动区。底部工具与进度区（`#workspace-tools` `.workspace-dock`）收纳五步流水线 `.rail`、工具按钮 `.deskbar` 与折叠提醒，页头提供一键直达锚点。

## Spacing

组件内距从 `{spacing.xxs}` 到 `{spacing.xxl}` 取；`{spacing.section}` 用于区块之间。
规则：新写的间距优先用已命名的档。

## Shapes

四档圆角按语义层级递增：`--r-stamp: 2px`（四态方章）→ `--r-sm: 4px`（状态角标、排序按钮）→ `--r-md: 6px`（按钮、输入框、列表行）→ `--r-lg: 10px`（主工作区面板、详情卡、弹窗），不使用胶囊大圆角。

## Elevation & Depth

层级主要依靠三档明度（`bay` → `panel` → `panel-raised`）、`{colors.edge}` 边线与轻度 `--panel-shadow` 分离；浮层与弹窗使用 `--shadow-float` 压住背景。

## Components

实现层与本文的对应关系（详见 `web/src/components/`）。**族名是设计契约词汇，不是 CSS 类名**
（例如 `stamp-*` 在代码里是 `.stamp[data-state]`）——按名字 grep 不到是正常的，对应关系看下面：

- `GateStamp.tsx` → 四态方章 `stamp-pass` / `stamp-fail` / `stamp-unknown` / `stamp-na`，
  30px 见方、宋体单字。`data-size="sm"` 是 17px 无字版。
- `Shortlist.tsx` → `shortlist-row`（antd Table，行 `role="button"` + Enter/Space）。
- `JobReadout.tsx` → 行内详情，复用方章与 `InterviewLog`。
- `Cmd.tsx` → `chip-meta` 形态的命令复制片。
- `Portals.tsx` / `HidePrefs.tsx` / `HrAnswers.tsx` → 渠道行与全原生 button 的偏好面板。
- `App.tsx` 的 `nav.rail` → `rail-cell`（5 格流水线）；`aside.workspace-aside` 里的 `nav.deskbar` + `Modal` → 8 个 desk（`desks` 的定义见 `App.tsx`）。

每个族自带哪些状态，frontmatter 的 `components.*.states` 逐项列了，这里是判读口径：
可点的族（`rail-cell` / `shortlist-row` / `chip-meta` / `button-default` / `input-search`）
必须有 `default` / `hover` / `focus-visible` / `disabled` 四件，`input-search` 另加 `error`；
`:active` 是一套统一的静态底色（见 States），新控件要一起进那条选择器列表；
`loading` 这一族**不适用**——写操作走乐观更新，理由见下面 States。
方章 `stamp-*` 四态是**判定结果**不是交互态，所以它不吃 `hover` / `focus`，只吃 Tooltip 的
aria 关联。

## States

`hover`、`focus-visible`、`disabled` 三件成体系，`empty` 与 `error` 有专门的文案断言在盯。
**`:active` 是一档静态底色**：底色沉到 `{colors.bay}`、字提到 `{colors.lit}`，
统一挂在 `body` 上（面板里的按钮与主页面同源）。表行走整行展开、`.have-jump` 的底色是
筛选开/关的**状态色**，两者都不叠这一下。
`loading` **不算缺口，是不该有**——`serve.py` 写完盘要在响应前同步跑导出子进程
（实测 3.4-4.2 秒），那几秒用乐观更新吸收；`tests/test_every_write_button_answers_immediately.py`
明写「把控件转起来或变灰」不算反馈，那正是用户报过四次「点了没反应」的东西。
所以这一页不引 spinner，写操作一律**点下去立刻变 + 失败回滚**。
键盘可达性上：交互件里只有表格行 1 处 `tabIndex`（键盘展开）；另有 2 处 `tabIndex={-1}` 是跳转锚点的落点（`#positions`、`#workspace-tools`）。其余交互件都是原生 `<button>`，
浮层有 Esc 与外点出口。

## Accessibility

文字：三档灰阶在最亮底上 ≥4.98:1，全部达 AA。
非文字：焦点环取 `{colors.data}`，对 `panel` 8.56:1，满足 1.4.11 的 3:1；
antd 侧由 `colorPrimaryBorder` 显式钉成同一个色。
**已知不达标一处**：`{colors.edge-strong}` 对 `panel` 1.75:1，当它是「这里可以点」的
唯一线索时不够（WCAG 1.4.11 要 3:1）；靠它划**分隔**的地方不受这条约束，那是装饰。
方章那一处已经修掉了：`stamp-fail` 原来是白字压 `{colors.lock}`，纯色底只有 3.32:1，
而 14px 不算大号字、AA 要 4.5；现在印面走 `{colors.lock-deep}`、字走 `{colors.lit}`，
实测 7.40:1。斜纹（26% 黑）只会让暗底更暗，所以对亮字是**只帮不害**——
这一族的配色前提是「暗底亮字」，反过来用就把斜纹的余量吃干了。
触屏目标按**渲染后的盒子**量，不按 CSS 里写的数猜：2026-09-30 首屏加七个面板全量扫完，
低于 24px 的只剩两类——antd 的复制图标（13×15，全页 141 颗）和四个文字型小控件
（`.nextstep-more` 21、`.have-jump` 23、`.portal-refresh` 21、`.portal-sw` 22）。
复制图标那批不是尺寸不够，是**作用域进不了面板**（见 Rules）；两者都按同一个办法修：
内边距撑开命中区、等量负边距抵掉，版面一个像素不动。现在复测：图标 27×29，四颗全 ≥24。
`controlHeight: 34` 本身已过 2.5.8，不为 AAA 的 44px 整体拉高。
中文地板同理——静态扫不到「从数据来的文案」，实测只有漏斗图例一处 11px，已抬到 12.5。

## Motion

`motion: false`。原因写在 `tokens.ts`：antd 的 `ant-zoom-appear` / `ant-fade-appear`
把 `opacity: 0` 放在动画起始帧，而本页在 `prefers-reduced-motion` 下关掉动画，
元素会永远透明——所以从源头关，而不是缩短时长。这一页本来没有需要动画传达的信息。

## Copy Rules

措辞的正本不在这里，在 `workflows/reference/03-writing-style.md`（铁律 / AI 味清单 /
句式 / 语气）与 `AGENTS.md`「给用户看的措辞」那张内部词对照表。这一节只记**这一页**
特有的三件事：

- **同一把尺子要量三个出口。** 上屏的字有三个来源：导出的 `data.json`、
  `serve.py` 打给终端的字、以及**组件里写死的 JSX 文本节点**。
  判据原来只量前两个，于是 `OutcomeStats` 里「就该回去调权重」这类句子一直绿着
  （2026-09-30 是在渲染后的 DOM 里量出来的，不是读源码读出来的）。
  新写文案时按这三个出口想一遍，别假设有人在管。
- **标记一律由显示层剥。** markdown 的 `**` 与反引号、以及 `<br>` 这类 HTML 标签，
  进的都是纯文本节点与 `title=`，浏览器不渲染——清理住在 `export_web_data.plain()`，
  一处生效于三个出口。它只剥**列得出名字的标签**：命令模板里的 `<职位链接>`
  是用户要照敲的内容，通吃版会把它吃掉。
- **人称。** 要发出去的话用「我」；给他看的分析（评估结论、打分说明、判定依据）
  用「你」；两种都不许用「他」。判据见 03 的「语气」一节。
- **工具自己的话不上屏。** 打分器在依据末尾追加的那段自述（「⚠️ 某日 `score.py`
  现算订正：…」）是写给**下一个改评估文件的人**的——防手改，不是给他看的分析，
  而它说的那三个数面板本来就有。留在盘上，剥在显示层（`_SCORE_LOG`）。
  认「现算订正」这四个字，**不认 ⚠️**：别的 ⚠️ 段是真提醒，一个都不许跟着剥。

## Do's and Don'ts

Do：只用 13 个语义变量；新间距优先取已命名档；焦点环统一 `{colors.data}`；
中文标签走 `.kicker`，等宽只给数字；给用户看的下一步必须是一条可照敲的命令。

Don't：不要在应用代码里写 hex 或 `rgba()`；不要写 `border-radius: 3px`；
不要用 `var(--不存在的变量)`（不会报错，只会让整条声明静默失效，
`CommandBook.tsx` 的 `--text-secondary` / `--text-tertiary` 就是这么活下来的）；
不要把 markdown 的 `**` 和反引号送上屏；不要用红色表述「安慰」类文案。

## Responsive

四个宽度断点：1024 / 720 / 620 / 560（`max-width`），与 `prefers-reduced-motion` 一起集中在 `cockpit.css` 的一节里，
由 `BreakpointsStayTogether` 盯住不许散落。媒体查询选择器必须比被覆盖规则多一层特异性
（`test_media_queries_actually_win`）。
宽度大于 1024px 时（`.positions-split`）呈现左侧岗位卡片列 + 右侧固定详情面板；`<= 1024px` 退回单栏 antd Table 就地展开，保证平板与手机不需横向滚动即可浏览与操作。
窄屏的塌缩规则原来有 9 条挂在 `.cockpit` 下、进不了面板（含 `.portal-row`、`.cmdbook-row`
那批），改到 `body` 作用域后 390px 实测：`.portal-row` 两列、`.cmdbook-row` 一列。

## Known Gaps

以下按 `needs-design-decision` 登记，不在文档里悄悄定策：

- 已裁定（见 States）：`loading` **不用** spinner、也不用骨架——写操作一律乐观更新 + 失败回滚。
- needs-design-decision: `edge-strong` 作为可控件边界不达标时，是加边框宽度还是抬亮。
- 已裁定（2026-10-02，用户原话「不用改存量」）：**存量评估正文不改。**
  那批字里仍以第三人称写着使用者本人（「他的产品一直是一个人用 AI 跑完」），
  夹着「硬门槛」「权重」这类框架词；另有 8 条职位记录的 `location` 字段存着
  判定码 `PASS`（城市被同名键挤掉了）。措辞规则只管**新写出去的字**
  （03 的「语气」一节），显示层负责不再把标记、判定码和工具自述送上屏。
  **这条不是待办**：要改那批字只能动 `users/` 里的个人数据，或重跑那批评估
  （会连带改动分数上下文）——两条都已否。读到一句老写法就照旧，
  宁可如此，也不去改用户的文件。
