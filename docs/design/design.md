# TapNow 设计参考 · AnyMovie UI 借鉴指南

- **日期**：2026-06-22
- **参考站点**：[TapNow | Your Agentic Creative Canvas](https://app.tapnow.ai/home)
- **用途**：为 AnyMovie（图生视频工作台）后续 UI 改版提供配色、组件与 CSS Token 对照
- **范围**：本文档仅作设计参考，**不修改**现有前端代码；落地时改 [`frontend/src/styles.css`](../../frontend/src/styles.css)

---

## 1. 参考来源

分析基于 TapNow 公开首页及同类产品常见页面（截图观察，SPA 无法直接读取其私有 CSS，色值为视觉提取，允许 ±1 档微调）：

| 页面 | 观察要点 |
|------|----------|
| **Home** (`/home`) | 顶部胶囊导航、居中 Hero 输入框、最近项目卡片网格、精选推荐横滑 |
| **Pricing** | 毛玻璃 Modal、四列套餐卡、蓝 Badge、白底 CTA「订阅」 |
| **TapTV / 作品流** | 筛选 Tab、搜索 pill、16:9 内容卡片、底部渐变遮罩 + 标题 |

TapNow  Slogan：*Agentic Creative Canvas* — 强调「创作画布 + AI 对话入口」，视觉让**内容（缩略图/视频）**成为主角。

---

## 2. 设计原则（借鉴时遵守）

1. **内容优先**：UI 退到暗色背景后，缩略图、分镜预览、资产图占视觉中心。
2. **暗底 + 层级色差**：少用装饰纹理；用 `#0E → #1A → #25` 三级背景区分页面 / 卡片 / 弹层。
3. **大圆角、少硬阴影**：按钮、输入框、卡片统一 12–16px 圆角；阴影极轻或不用，避免像素偏移阴影。
4. **高对比 CTA**：主操作 = **白底黑字 pill**；次要操作为透明底 + 细边框。
5. **留白充足**：模块间距 24–32px；卡片内边距 16–20px；长时间编辑不压抑。

---

## 3. 整体气质对照

| 维度 | TapNow | AnyMovie 现状 |
|------|--------|---------------|
| 主题 | 深色极简、SaaS、创作工具 | 16-bit 像素 RPG、黑金 |
| 背景 | 近黑 + 可选点阵网格 | 黑底 + 金色斜纹 + 径向光晕 |
| 圆角 | 12–16px pill | 直角 / 小台阶 |
| 阴影 | 几乎无 / 轻 blur | `--shadow-pixel` 4px 硬偏移 |
| 字体 | Inter / PingFang SC 无衬线 | Press Start 2P + VT323 |
| 主按钮 | 白底黑字 | 金边 RPG 按钮 |
| 导航 | 顶栏居中胶囊 Tab | 左侧竖向五阶段侧栏 |
| 强调色 | 电蓝 Badge / 链接 | 金色 + 魔物绿 + 危险红 |

---

## 4. 色彩 Token

### 4.1 TapNow 语义色板

| Token | 建议值 | 用途 |
|-------|--------|------|
| `bg-page` | `#0E0E0E` | 页面最底层 |
| `bg-surface` | `#141414` | 侧栏、面板底 |
| `bg-card` | `#1A1A1A` ~ `#1E1E1E` | 卡片、输入框 |
| `bg-elevated` | `#252525` | 下拉、hover 层 |
| `bg-modal` | `#1A1A1A` + `backdrop-filter: blur(20px)` | 定价弹层 |
| `text-primary` | `#FFFFFF` | 标题、正文 |
| `text-secondary` | `#999999` | 描述、元数据 |
| `text-muted` | `#666666` | 占位符、禁用 |
| `border-subtle` | `rgba(255,255,255,0.08)` | 卡片描边 |
| `border-default` | `rgba(255,255,255,0.12)` | 输入框描边 |
| `border-active` | `#FFFFFF` | 聚焦 / 当前 Tab |
| `accent-blue` | `#3B82F6` | Badge、折扣、链接 |
| `accent-blue-dim` | `#2563EB` | Badge 深色态 |
| `cta-bg` | `#FFFFFF` | 主按钮背景 |
| `cta-text` | `#0E0E0E` | 主按钮文字 |
| `nav-active-bg` | `#FFFFFF` | 胶囊导航选中底 |
| `nav-active-text` | `#000000` | 胶囊导航选中字 |
| `brand-gradient` | 粉→橙→蓝（仅 Logo） | 不用于全站主色 |

### 4.2 状态色（AnyMovie 可保留语义，仅调饱和度）

| 语义 | TapNow 风格建议 | 说明 |
|------|-----------------|------|
| 成功 | `#22C55E` | 比像素绿更现代 |
| 失败 | `#EF4444` | 与 TapNow 危险操作一致 |
| 警告 / 需人工 | `#F59E0B` | `needs_human` 任务 |
| 信息 / 链接 | `#3B82F6` | 替代 `--magic-bright` |

---

## 5. 字体与排版

### 5.1 字体栈

```css
/* TapNow 风格建议 */
--font-body: 'Inter', 'PingFang SC', 'Noto Sans SC', 'Microsoft YaHei', system-ui, sans-serif;
--font-mono: 'JetBrains Mono', 'SF Mono', ui-monospace, monospace;
/* 标题与正文同一栈，靠字重区分 */
--font-pixel: var(--font-body); /* 废弃 8bit 标题，或仅品牌 Logo 保留 */
```

### 5.2 字号阶梯

| 级别 | 大小 | 字重 | 用途 |
|------|------|------|------|
| Display | 28–32px | 600 | Hero「今天要点什么?」 |
| H1 | 20–24px | 600 | 区块标题 |
| H2 | 16–18px | 600 | 卡片标题 |
| Body | 14–15px | 400 | 正文、表单 |
| Caption | 12–13px | 400 | 时间、统计、Badge |
| Mono | 13px | 400 | task_id、API 日志 |

行高：正文 `1.5–1.6`；标题 `1.2–1.3`。

---

## 6. 间距与圆角

### 6.1 间距（8pt 体系，可与现有 `--px-*` 并存）

| Token | 值 | 用途 |
|-------|-----|------|
| `--space-1` | 4px | 图标与文字间隙 |
| `--space-2` | 8px | 紧凑内边距 |
| `--space-3` | 12px | 按钮内边距 |
| `--space-4` | 16px | 卡片内边距 |
| `--space-6` | 24px | 区块间距 |
| `--space-8` | 32px | 页面边距 |

### 6.2 圆角

| Token | 值 | 用途 |
|-------|-----|------|
| `--radius-sm` | 8px | 小 Badge、Tag |
| `--radius-md` | 12px | 卡片、输入框 |
| `--radius-lg` | 16px | 大卡片、Modal |
| `--radius-pill` | 9999px | 按钮、导航胶囊、搜索框 |

---

## 7. 组件规范

### 7.1 顶栏 Header

```
┌─────────────────────────────────────────────────────────────┐
│ [Logo TapNow]     ( 主页 | 工作空间 | TapTV )     价格  🔔 用户 │
└─────────────────────────────────────────────────────────────┘
```

- 高度约 **56–64px**；背景与页面同色或略浅 `#141414`
- 导航为 **居中浮动胶囊**：整体 `#1A1A1A` 底，单项 padding `8px 16px`
- **激活项**：白底 `#FFF` + 黑字；未激活：透明 + 灰字 `#999`

**AnyMovie 映射**：阶段 Tab（新建剧本→合成）可改为顶栏胶囊，或保留侧栏但样式 pill 化。

### 7.2 Hero 输入区（Home）

- 居中标题 + 大输入框（宽约 **720px**，min-height **120px`）
- 圆角 `--radius-lg`；背景 `#1A1A1A`；placeholder `#666`
- 右下角：**发送**圆形按钮（白底或浅灰底 + 上箭头图标）
- 可选左下角：麦克风图标

**AnyMovie 映射**：[`App.jsx`](../../frontend/src/App.jsx) 新建剧本区的 `textarea.script-box`、视频链接输入。

### 7.3 项目卡片 ProjectCard

- 比例约 **4:3** 或 **16:9** 缩略图区 + 下方 meta
- 圆角 `--radius-md`；背景 `#1A1A1A`
- Meta：标题 `#FFF` + 「编辑于 N 个月前」`#999`
- 「新建项目」卡：同尺寸，居中 `+` 与文案，无 thumbnail

**AnyMovie 映射**：侧栏项目列表 `.side-list` 项、资产/分镜 `.asset-card` / `.clip-card` 外框。

### 7.4 内容流卡片（TapTV）

- **16:9** 缩略图，圆角 `--radius-md`
- 底部 **linear-gradient** 黑色遮罩（约 40% 高度），保证白字可读
- 左下：用户名 `@xxx` + 标题；右下：星标 + 数字

**AnyMovie 映射**：分镜 `.clip-card` 视频预览区、资产库 `.library-grid` 缩略图。

### 7.5 主按钮 PrimaryButton

```css
/* TapNow CTA */
background: #FFFFFF;
color: #0E0E0E;
border: none;
border-radius: 9999px;
padding: 10px 20px;
font-weight: 500;
```

Hover：略降亮度 `#F0F0F0`；Disabled：`opacity: 0.5`

**AnyMovie 映射**：`.rpg-button` 主色、`一键生成` 类按钮。

### 7.6 次要按钮 Secondary

- 透明底 + `border: 1px solid rgba(255,255,255,0.12)`
- 圆角 pill；hover 背景 `rgba(255,255,255,0.06)`

**AnyMovie 映射**：`.secondary` 按钮。

### 7.7 Badge / Tag

- 蓝底 `#3B82F6` + 白字；圆角 `--radius-sm`；字号 12px
- 文案示例：`45% OFF`、`Most Popular`

**AnyMovie 映射**：任务状态 `.task.running`、Loop 轮次标签。

### 7.8 筛选 Tab + 搜索

- Tab：下划线或文字色切换；激活白字 + 2px 白 underline
- 搜索：pill 形 `#1A1A1A`，左侧放大镜，宽约 240px

**AnyMovie 映射**：资产库分类、API 请求日志筛选（若后续添加）。

### 7.9 Modal / 定价层

- 全屏遮罩 `rgba(0,0,0,0.6)` + `backdrop-filter: blur(12px)`
- 内容区四列卡片；PRO 卡可选 **radial-gradient** 蓝紫光晕
- 套餐切换：pill toggle（月付 / 年付 / 企业）

**AnyMovie 映射**：音色绑定 `.voice-binding-modal`、图片预览 `.image-modal`（AnyMovie 暂无定价页，作扩展参考）。

### 7.10 点阵背景（可选）

```css
background-color: #0E0E0E;
background-image: radial-gradient(rgba(255,255,255,0.06) 1px, transparent 1px);
background-size: 24px 24px;
```

替代 AnyMovie 当前金色斜纹 `repeating-linear-gradient`。

---

## 8. 布局结构对照

```mermaid
flowchart LR
    subgraph tapnow [TapNow]
        TH[TopHeader]
        MW[MainWorkspace]
        TH --> MW
    end
    subgraph anymovie [AnyMovie 现状]
        SB[Sidebar 280px]
        WS[Workspace]
        TP[TaskPanel 右栏可选]
        SB --> WS
        WS --> TP
    end
```

| TapNow | AnyMovie 模块 |
|--------|---------------|
| 主页项目网格 | 侧栏 `.side-list` 项目列表 |
| Hero 输入 | 新建剧本 Tab |
| 工作空间 | 故事版 / 资产 / 分镜 / 合成 Workspace |
| TapTV 卡片流 | 资产库 Tab、分镜视频预览 |
| 顶栏用户区 | 暂无（本地工具） |

---

## 9. CSS Token 迁移对照表

> 策略：**保留现有变量名**，只改值，减少 JSX 改动。下表「操作」= 落地时在 `styles.css` 中的处理方式。

### 9.1 字体

| 变量 | 当前值 | TapNow 建议值 | 操作 |
|------|--------|---------------|------|
| `--font-pixel` | Press Start 2P… | 同 `--font-body` | 替换 |
| `--font-body` | VT323… | Inter, PingFang SC… | 替换 |
| `--font-mono` | VT323… | JetBrains Mono… | 替换 |

### 9.2 间距（可保留）

| 变量 | 当前值 | TapNow 建议 | 操作 |
|------|--------|-------------|------|
| `--px-1` ~ `--px-8` | 4–32px | 不变 | 保留 |

### 9.3 背景

| 变量 | 当前值 | TapNow 建议值 | 操作 |
|------|--------|---------------|------|
| `--bg-deep` | `#050505` | `#0E0E0E` | 替换 |
| `--bg-base` | `#0b0b0b` | `#141414` | 替换 |
| `--bg-elevated` | `#171717` | `#1E1E1E` | 替换 |
| `--bg-overlay` | `#242018` | `#252525` | 替换 |
| `--bg-input` | `#101010` | `#1A1A1A` | 替换 |

### 9.4 边框

| 变量 | 当前值 | TapNow 建议值 | 操作 |
|------|--------|---------------|------|
| `--border-dim` | `#3a2a12` | `rgba(255,255,255,0.06)` | 替换 |
| `--border-base` | `#8a641f` | `rgba(255,255,255,0.10)` | 替换 |
| `--border-bright` | `#d6a73a` | `rgba(255,255,255,0.16)` | 替换 |
| `--border-active` | `#ffd700` | `#FFFFFF` | 替换 |

### 9.5 文字

| 变量 | 当前值 | TapNow 建议值 | 操作 |
|------|--------|---------------|------|
| `--text-primary` | `#f4ead2` | `#FFFFFF` | 替换 |
| `--text-secondary` | `#c9b98f` | `#999999` | 替换 |
| `--text-dim` | `#82724f` | `#666666` | 替换 |
| `--text-on-gold` | `#2a1500` | `#0E0E0E` | 替换（CTA 上文字） |

### 9.6 强调 / 功能色

| 变量 | 当前值 | TapNow 建议值 | 操作 |
|------|--------|---------------|------|
| `--gold-bright` | `#ffd700` | `#FFFFFF` | 替换（语义→主 CTA 底） |
| `--gold-base` | `#ffb800` | `#F0F0F0` | 替换（CTA hover） |
| `--gold-dim` | `#b8860b` | `#E5E5E5` | 替换 |
| `--hp-bright` | `#7fff7f` | `#4ADE80` | 替换 |
| `--hp-base` | `#50c878` | `#22C55E` | 替换 |
| `--hp-dim` | `#2e8b57` | `#16A34A` | 替换 |
| `--danger-bright` | `#ff5252` | `#F87171` | 替换 |
| `--danger-base` | `#dc2626` | `#EF4444` | 替换 |
| `--danger-dim` | `#991b1b` | `#B91C1C` | 替换 |
| `--magic-bright` | `#8aa4bf` | `#3B82F6` | 替换 |
| `--magic-base` | `#58738f` | `#2563EB` | 替换 |

### 9.7 阴影

| 变量 | 当前值 | TapNow 建议值 | 操作 |
|------|--------|---------------|------|
| `--shadow-pixel` | `4px 4px 0 #000` | `none` 或 `0 4px 24px rgba(0,0,0,.35)` | 替换 |
| `--shadow-pixel-sm` | `2px 2px 0 #000` | `0 2px 8px rgba(0,0,0,.25)` | 替换 |
| `--shadow-pixel-lg` | `6px 6px 0 #000` | `0 8px 32px rgba(0,0,0,.4)` | 替换 |
| `--shadow-gold` | 金偏移 | `0 0 0 1px rgba(255,255,255,.1)` | 替换 |
| `--shadow-purple` | `#15110a` | 废弃或同 `--shadow-pixel` | 废弃 |

### 9.8 动画

| 变量 | 当前值 | TapNow 建议 | 操作 |
|------|--------|-------------|------|
| `--anim-candle` | steps(4) | 移除或改为 `ease` 过渡 | 可选废弃 |
| `--anim-blink` | steps(2) | 保留或改为 opacity pulse | 可选 |
| `--anim-shimmer` | steps(8) | 骨架屏 shimmer `linear` | 可选 |

### 9.9 建议新增变量

| 变量 | 建议值 | 用途 |
|------|--------|------|
| `--radius-sm` | `8px` | Badge |
| `--radius-md` | `12px` | 卡片 |
| `--radius-lg` | `16px` | Modal、Hero 输入 |
| `--radius-pill` | `9999px` | 按钮、导航 |
| `--accent-blue` | `#3B82F6` | 链接、Badge |
| `--accent-blue-dim` | `#2563EB` | Badge 深 |
| `--glass-bg` | `rgba(26,26,26,0.85)` | Modal |
| `--glass-blur` | `20px` | backdrop-filter |
| `--transition-fast` | `150ms ease` | hover |
| `--transition-base` | `250ms ease` | 面板展开 |

---

## 10. 建议 `:root` 代码块（TapNow 主题）

复制到 [`frontend/src/styles.css`](../../frontend/src/styles.css) 顶部 `:root` 区域即可试验（需同步改 `body` 背景与 `@import` 字体）：

```css
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap');

:root {
  /* 字体 */
  --font-body: 'Inter', 'PingFang SC', 'Noto Sans SC', 'Microsoft YaHei', system-ui, sans-serif;
  --font-pixel: var(--font-body);
  --font-mono: 'JetBrains Mono', 'SF Mono', ui-monospace, monospace;

  /* 间距（保留原 px 刻度） */
  --px-1: 4px;
  --px-2: 8px;
  --px-3: 12px;
  --px-4: 16px;
  --px-6: 24px;
  --px-8: 32px;

  /* 圆角（新增） */
  --radius-sm: 8px;
  --radius-md: 12px;
  --radius-lg: 16px;
  --radius-pill: 9999px;

  /* 背景 */
  --bg-deep: #0e0e0e;
  --bg-base: #141414;
  --bg-elevated: #1e1e1e;
  --bg-overlay: #252525;
  --bg-input: #1a1a1a;

  /* 边框 */
  --border-dim: rgba(255, 255, 255, 0.06);
  --border-base: rgba(255, 255, 255, 0.10);
  --border-bright: rgba(255, 255, 255, 0.16);
  --border-active: #ffffff;

  /* 文字 */
  --text-primary: #ffffff;
  --text-secondary: #999999;
  --text-dim: #666666;
  --text-on-gold: #0e0e0e;

  /* 主 CTA（沿用 gold 变量名） */
  --gold-bright: #ffffff;
  --gold-base: #f0f0f0;
  --gold-dim: #e5e5e5;

  /* 成功 */
  --hp-bright: #4ade80;
  --hp-base: #22c55e;
  --hp-dim: #16a34a;

  /* 危险 */
  --danger-bright: #f87171;
  --danger-base: #ef4444;
  --danger-dim: #b91c1c;

  /* 信息 / 链接 */
  --magic-bright: #3b82f6;
  --magic-base: #2563eb;

  /* 阴影 */
  --shadow-pixel: 0 4px 24px rgba(0, 0, 0, 0.35);
  --shadow-pixel-sm: 0 2px 8px rgba(0, 0, 0, 0.25);
  --shadow-pixel-lg: 0 8px 32px rgba(0, 0, 0, 0.4);
  --shadow-gold: 0 0 0 1px rgba(255, 255, 255, 0.1);
  --shadow-purple: 0 4px 24px rgba(0, 0, 0, 0.35);

  /* 强调（新增） */
  --accent-blue: #3b82f6;
  --accent-blue-dim: #2563eb;

  /* 动效 */
  --transition-fast: 150ms ease;
  --transition-base: 250ms ease;
  --anim-candle: none;
  --anim-blink: 1.2s ease-in-out infinite;
  --anim-shimmer: 2s linear infinite;
}

/* body 背景建议同步替换 */
body {
  background: var(--bg-deep);
  background-image: radial-gradient(rgba(255, 255, 255, 0.05) 1px, transparent 1px);
  background-size: 24px 24px;
}
```

### 10.1 替换 `:root` 后仍需手动调整的选择器（Phase 2+）

- `.sidebar`：`border-right: 4px solid` → `1px solid var(--border-base)`
- `.rpg-button` / `.pill`：`border-radius` → `var(--radius-pill)`；去掉 `box-shadow` 硬偏移
- `.asset-card` / `.clip-card`：圆角 + 去掉 `image-rendering: pixelated`
- `button, … { image-rendering: pixelated }` 全局规则：删除或限定仅装饰元素

---

## 11. 分阶段落地建议

| 阶段 | 内容 | 工作量 | 风险 |
|------|------|--------|------|
| **Phase 1** | 替换 `:root` Token + `body` 背景 + Google Inter 字体 | 小 | 低；全局色变即可感知 |
| **Phase 2** | 按钮/输入框/卡片圆角；去掉像素阴影；侧栏边框改细 | 中 | 需逐组件目测 |
| **Phase 3** | 顶栏胶囊导航（可选）；Hero 式新建剧本区；分镜卡片 16:9 + 渐变标题 | 大 | 涉及 `App.jsx` 结构 |
| **Phase 4** | Modal 毛玻璃、Badge 蓝、任务面板样式统一 | 中 | 与 Phase 2 可并行 |

---

## 12. 注意事项

- **不复制** TapNow Logo、品牌名、插画资产；仅借鉴交互与视觉体系。
- AnyMovie 是**本地工具**，无需定价页 / 用户积分；相关组件规范供未来扩展。
- 改版后需回归测试：五阶段 Tab、任务面板 `needs_human` 态、分镜 PromptBlockEditor、资产/分镜卡片长列表滚动。

---

## 13. 相关文档

- 现有像素主题实现：[`frontend/src/styles.css`](../../frontend/src/styles.css)
- 其他设计方向参考：[`docs/design/idioms-ops/brand-spec.md`](idioms-ops/brand-spec.md)（纸宣朱砂，与 TapNow 深色风不同）
- 产品说明：[`docs/产品说明.md`](../产品说明.md)
