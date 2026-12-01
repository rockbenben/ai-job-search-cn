import { theme, type ThemeConfig } from "antd";

/**
 * 晴纸工作台 · 双主题令牌
 *
 * antd 组件只当底座（交互逻辑 + 可达性），视觉全部由这里的 token 与
 * `cockpit.css` 里的 CSS variables 接管。默认浅色纸面底、支持一键切换深色。
 *
 * 三条贯穿全局的取向：
 *
 * 1. **克制微圆角**。面板 10px、按钮/输入框 6px、小标 4px，而招牌「四态方章」
 *    继续守住 2px 硬朗印章形制，区分「内容容器」与「权威判定」。
 * 2. **等宽数字**。分数、薪资、计数全部 tabular-nums，纵向对齐可比。
 * 3. **中文优先的字号下限**。汉字最小 12px，正文 15px / 行高 1.7，浅底深底均过 AA。
 */

export type ThemeMode = "light" | "dark";

/**
 * 浅色模式调色板（默认）。对比度一律按最不利的那层底 `panelRaised`（#EBF0F4）算，
 * 这样在纯白 `panel` / 灰白 `bay` 上自然更高。
 * `tests/test_contrast.py` 把注释里的 ≈ 比值当断言验：注释和色值对不上就红。
 */
export const palette = {
  bay: "#F4F6F8", // 画布底（冷灰白）
  panel: "#FFFFFF", // 主工作面 / 卡片底
  panelRaised: "#EBF0F4", // 次级区块 / 悬浮 / 选中底（浅色最深面）
  edge: "#DCE3EA", // 轻分隔线
  edgeStrong: "#B8C4D0", // 可交互边框
  lit: "#111827", // 主文字 ≈15.5:1
  dim: "#475569", // 次要文字 ≈6.6:1
  faint: "#5A6778", // 弱文字 ≈5.0:1，AA 下限
  data: "#0F766E", // 深翠青：主强调、读数、满足 ≈4.8:1
  dataDeep: "#115E59", // 翠青深调：边框与悬停
  caution: "#A15C07", // 深琥珀：待确认、提醒 ≈4.5:1
  lock: "#BE123C", // 绛红：不满足、越界 ≈5.5:1
  lockDeep: "#9F1239", // 绛红深调：斜纹方章印面底色
  onData: "#FFFFFF", // 强调底上的反白字 ≈5.5:1
  onLock: "#FFFFFF", // 否决底上的反白字 ≈8.0:1
} as const;

/**
 * 深色模式调色板。对比度一律按最亮的那层底 `panelRaised`（#1E2834）算。
 */
export const darkPalette = {
  bay: "#0F141B", // 舱内底
  panel: "#161E27", // 面板
  panelRaised: "#1E2834", // 抬起的面板（深色最亮面）
  edge: "#2A3644", // 分隔线
  edgeStrong: "#3C4C5E", // 可交互边框
  lit: "#EDF2F7", // 主文字 ≈13.2:1
  dim: "#A9B6C4", // 次要文字 ≈7.2:1
  faint: "#8999AA", // 弱文字 ≈5.1:1，AA 下限
  data: "#3CCBBF", // 数据青：读数、通过 ≈7.5:1
  dataDeep: "#1E6E68", // 数据青的暗调，用于边框
  caution: "#E8AC3A", // 琥珀：未知 / 待确认 ≈7.4:1
  lock: "#F06B63", // 红：不满足 / 越界 ≈5.0:1
  lockDeep: "#8A332E", // 红的暗调：斜纹方章印面底色
  onData: "#0F141B", // 强调底上的深字 ≈9.2:1
  onLock: "#EDF2F7", // 否决底上的亮字 ≈7.2:1
} as const;

const FONT_SANS =
  '"Noto Sans SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif';
const FONT_MONO =
  '"JetBrains Mono","IBM Plex Mono",ui-monospace,"Cascadia Mono",Consolas,monospace';

export function getCockpitTheme(mode: ThemeMode): ThemeConfig {
  const p = mode === "dark" ? darkPalette : palette;
  const isDark = mode === "dark";

  return {
    hashed: false,
    algorithm: isDark ? theme.darkAlgorithm : theme.defaultAlgorithm,
    token: {
      // 关掉 antd 进场动画，避免 prefers-reduced-motion 下弹窗停在 opacity: 0
      motion: false,

      colorPrimary: p.data,
      colorInfo: p.data,
      colorSuccess: p.data,
      colorWarning: p.caution,
      colorError: p.lock,

      colorBgBase: p.bay,
      colorTextBase: p.lit,
      colorBgContainer: p.panel,
      colorBgElevated: p.panelRaised,
      colorBgLayout: p.bay,
      colorBorder: p.edge,
      colorBorderSecondary: p.edge,

      colorText: p.lit,
      colorTextSecondary: p.dim,
      colorTextTertiary: p.faint,
      colorTextQuaternary: p.faint,

      // 显式钉住焦点环颜色（WCAG 1.4.11 >= 3:1，避免 darkAlgorithm 推导出暗灰绿）
      colorPrimaryBorder: p.data,

      borderRadius: 6,
      borderRadiusLG: 10,
      borderRadiusSM: 4,
      borderRadiusXS: 2,

      fontFamily: FONT_SANS,
      fontFamilyCode: FONT_MONO,
      fontSize: 15,
      fontSizeSM: 13,
      fontSizeLG: 16,
      fontSizeHeading3: 20,
      fontSizeHeading4: 16,
      lineHeight: 1.7,

      controlHeight: 36,
      controlOutlineWidth: 2,
      boxShadow: isDark
        ? "0 2px 8px rgba(0,0,0,0.32)"
        : "0 1px 3px rgba(15,23,42,0.06)",
      boxShadowSecondary: isDark
        ? "0 10px 28px rgba(0,0,0,0.52)"
        : "0 10px 28px rgba(15,23,42,0.10)",
      boxShadowTertiary: "none",
      wireframe: false,
      motionDurationMid: "0.12s",
    },
    components: {
      Table: {
        headerBg: p.panelRaised,
        headerColor: p.dim,
        headerSplitColor: p.edge,
        borderColor: p.edge,
        rowHoverBg: p.panelRaised,
        rowSelectedBg: p.panelRaised,
        rowSelectedHoverBg: p.panelRaised,
        cellPaddingBlock: 12,
        cellPaddingInline: 14,
        headerBorderRadius: 0,
      },
      Collapse: {
        headerBg: p.panel,
        contentBg: p.panel,
        headerPadding: "11px 16px",
        contentPadding: 0,
        borderRadiusLG: 10,
      },
      Tag: {
        defaultBg: p.panelRaised,
        defaultColor: p.dim,
        borderRadiusSM: 4,
      },
      Descriptions: {
        labelBg: "transparent",
        titleColor: p.lit,
        contentColor: p.dim,
        itemPaddingBottom: 6,
      },
      Button: {
        defaultBg: p.panel,
        defaultBorderColor: p.edgeStrong,
        defaultColor: p.lit,
        primaryColor: p.onData,
        primaryShadow: "none",
        defaultShadow: "none",
        fontWeight: 500,
      },
      Tooltip: {
        colorBgSpotlight: isDark ? p.panelRaised : p.lit,
        colorTextLightSolid: isDark ? p.lit : p.panel,
        borderRadius: 6,
      },
      Progress: { defaultColor: p.data, remainingColor: p.panelRaised },
      Divider: { colorSplit: p.edge },
      Empty: { colorTextDescription: p.faint },
      Select: {
        optionSelectedBg: p.panelRaised,
      },
      Input: {
        activeBorderColor: p.data,
        hoverBorderColor: p.edgeStrong,
      },
    },
  };
}

/** 档位 → 语义 CSS 变量，自动随浅色/深色主题切换。 */
export type Verdict = "强匹配" | "值得投" | "可以考虑" | "不建议" | "跳过";

export const verdictColor: Record<Verdict, string> = {
  强匹配: "var(--data)",
  值得投: "var(--lit)",
  可以考虑: "var(--caution)",
  不建议: "var(--lock)",
  跳过: "var(--faint)",
};

/**
 * 关掉 antd 默认给恰好两个汉字的按钮中间插空格（避免「挂了」变「挂 了」）。
 */
export const cockpitComponents = {
  button: { autoInsertSpace: false },
} as const;
