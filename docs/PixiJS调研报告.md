# PixiJS 调研报告 · AnyMovie 适用性分析

> **文档类型**：技术调研 / 产品可行性  
> **调研对象**：[PixiJS 2026 年 6 月更新](https://pixijs.com/blog/june-2026)（v8.18.0 / v8.19.0）及 PixiJS v8 整体能力  
> **面向读者**：产品经理、编导、决策层（非前端工程师也可读）  
> **关联项目**：AnyMovie（图生视频工作台）  
> **日期**：2026-06-23  

---

## 1. 调研背景与问题

### 1.1 为什么要调研

2026 年 6 月 PixiJS 发布重要更新，包括 **HTML 嵌入 Canvas 纹理**、**Graphics 导出 SVG**、**官方 AI Agent Skills** 等，npm 周下载量已超 **50 万**。

需要回答三个问题：

1. PixiJS **能做出什么视觉效果和交互**？  
2. 对 AnyMovie **有没有实际价值**？  
3. 若要用，**怎么接入、怎么用**？

### 1.2 AnyMovie 现状（对照基准）

| 维度 | 现状 |
|------|------|
| 前端 | React 19 + Vite，普通 HTML/CSS 界面 |
| 核心能力 | 故事版编辑、资产生成、分镜视频、合成成片 |
| 渲染方式 | DOM 列表 + 表单 + `<video>` 预览 |
| 与 PixiJS 关系 | **当前未使用**，无 Canvas/WebGL 依赖 |

结论前置：**PixiJS 不是生视频 API 的替代品**，它是 **浏览器里的 2D 图形引擎**，负责「怎么在网页上画和动」，不负责调用 Seedance 图生视频。

---

## 2. PixiJS 是什么（人话版）

**PixiJS** 是一个运行在浏览器里的 **2D 渲染引擎**：

- 底层用 **WebGL / WebGPU / Canvas** 把图形交给 **GPU（显卡）** 绘制  
- 适合 **大量精灵（图片块）、动画、粒子、遮罩、滤镜**  
- 常见用途：H5 游戏、数据可视化、互动广告、编辑器画布、动效-heavy 的 Web App  

和 React 的关系：

- **React**：管页面结构、表单、状态、路由（「网页长什么样」）  
- **PixiJS**：管一块 **画布区域** 里的高性能绘制（「这块区域里怎么动」）  
- 实践中常 **React 包一层 + 中间嵌一块 PixiJS Canvas**，而不是整站替换 React  

官方文档：<https://pixijs.com>  
API（v8.19）：<https://pixijs.download/v8.19.0/docs/index.html>

---

## 3. 2026 年 6 月更新要点

来源：[PixiJS Update - June](https://pixijs.com/blog/june-2026)

| 功能 | 版本 | 一句话 | 成熟度 |
|------|------|--------|--------|
| **HTML-in-Canvas 纹理** | v8.19 | 把真实 DOM（表单、链接）同步画进 GPU 纹理，DOM 仍可交互 | ⚠️ 实验性，Chrome 需开 flag |
| **Graphics → SVG 导出** | v8.18 | 矢量图形一键导出 SVG 字符串 | ✅ 稳定 |
| **Sprite 遮罩通道** | v8.18 | 遮罩可选 red / alpha 通道，贴近 Figma 导出 PNG | ✅ 稳定 |
| **FillPattern textureSpace** | v8.19 | 纹理平铺：全局连续 or 每形状独立 | ✅ 稳定（升级需注意行为变化） |
| **粒子继承混合模式** | v8.18 | 父级「发光/叠加」模式对粒子生效 | ✅ 稳定（升级行为变化） |
| **25 个官方 Agent Skills** | v8.19 | 教 AI 按 PixiJS v8 正确写代码 | ✅ 生态配套 |
| **npm 50 万周下载** | — | 社区体量大，资料多 | — |

---

## 4. PixiJS 能实现什么效果

下面按 **产品可感知的效果** 分类，并标注实现难度（对 AnyMovie 团队）。

### 4.1 基础 2D 展示

| 效果 | 说明 | 典型场景 |
|------|------|----------|
| 高清图片精灵 | 大量 PNG/JPG 以 60fps 缩放、平移 | 资产墙、分镜缩略图墙 |
| 视频纹理 | 把 `<video>` 当纹理贴到精灵上 | 分镜预览带滤镜/边框/画中画 |
| 文本 | BitmapText / HTML 文本 | 时间码、镜号标签（大量时 GPU 更稳） |
| 九宫格 / 圆角框 | 可缩放 UI 框 | 选中态、卡片高亮 |

**难度**：低～中  

### 4.2 动画与交互

| 效果 | 说明 | 典型场景 |
|------|------|----------|
| 拖拽 | 精灵/容器跟随鼠标 | 时间线上拖动 S1、S2 顺序 |
| 缩放平移画布 | 整 stage  zoom / pan | 大型分镜板、节点图 |
| 补间动画 | 位置、透明度、旋转渐变 | 切 Tab 时的镜头飞入 |
| 点击 /  hover 命中检测 | 精确点选图形 | 点击某一镜打开详情 |

**难度**：中  

### 4.3 视觉增强

| 效果 | 说明 | 典型场景 |
|------|------|----------|
| 滤镜 | 模糊、发光、调色 | 预览「压迫悬疑」风格 |
| 遮罩 | 圆形/星形/PNG alpha 遮罩 | 资产预览抠图、转场示意 |
| 混合模式 | 叠加、滤色、发光 | 警报红灯闪烁层 |
| 粒子 | 火花、雨雪、光点 | 片头、空状态装饰（偏装饰） |

**难度**：中～高  

### 4.4 编辑器类（和 AnyMovie 最相关）

| 效果 | 说明 | 价值 |
|------|------|------|
| **分镜时间线** | 横轴=时间，块=镜头，可拖长度 | 直观看到 10s+15s+… 总时长 |
| **节点流程图** | video→storyboard→assets→clips | 给 PM 看 Loop 流水线 |
| **运镜示意图** | 箭头表示推/拉/摇/仰拍 | 配合 [`运镜使用文档.md`](运镜使用文档.md) 降低理解成本 |
| **参考图布局板** | R/L/P 标签连到分镜 | 看清「这镜用了哪些资产」 |

**难度**：高（产品+前端都要投入）  

### 4.5 2026 新特性专属效果

| 特性 | 能做什么 | 对 AnyMovie 价值 |
|------|----------|------------------|
| HTML-in-Canvas | React 表单「嵌入」画布统一缩放/旋转 | ⚠️ 低：实验性，且你们表单不必进 GPU |
| Graphics→SVG | 导出运镜示意图、简单分镜图标 | ✅ 中：可用于文档/分享 |
| 遮罩 alpha 通道 | 设计稿 PNG 直接当遮罩 | ✅ 中：资产预览 |
| Agent Skills | Cursor 写 PixiJS 代码更准 | ✅ 中：仅 **决定采用 PixiJS 之后** |

---

## 5. 与 AnyMovie 五大 Tab 的映射

```
新建剧本 → 故事版 → 资产 → 分镜 → 合成
```

| Tab | 现在怎么做 | PixiJS 可增强点 | 是否值得 |
|-----|------------|-----------------|----------|
| 新建剧本 | 表单 + 文本框 | 几乎无 | ❌ |
| 故事版 | Markdown 编辑/预览 | 结构化分镜卡片画布（非必须） | △ |
| 资产 | 卡片网格 | 大图墙 + 拖拽排序 + 发光选中 | △ |
| 分镜 | 列表 + 视频 + 镜头设置 | **时间线、运镜动画示意、节点预览** | ✅ 潜力最大 |
| 合成 | 按钮 + 最终预览 | 时间线总览、转场可视化 | ✅ |

**优先级建议**（若立项）：

1. **分镜时间线（Mini Timeline）** — 投入产出比最高  
2. **流水线节点图（只读）** — 帮助理解系统，开发量中等  
3. **运镜示意动画** — 小模块，可 POC  
4. 整站 Canvas 化 — ❌ 不推荐  

---

## 6. 怎么使用 PixiJS

### 6.1 环境要求

- 现代浏览器（Chrome / Edge / Firefox / Safari 新版本）  
- Node.js 18+（与现有 Vite 项目一致）  
- **HTML-in-Canvas** 额外要求：Chrome 实验 flag，**勿用于生产**  

### 6.2 安装（接入 AnyMovie 前端）

在 `frontend/` 目录：

```bash
npm install pixi.js@8.19.0
```

CDN 方式（不推荐与 Vite 混用，仅演示）：

```html
<script src="https://cdn.jsdelivr.net/npm/pixi.js@8.19.0/dist/pixi.min.js"></script>
```

### 6.3 最小示例：Hello Canvas

新建独立 demo 文件（不影响现有 App）：

```javascript
import { Application, Graphics, Text } from 'pixi.js';

const app = new Application();
await app.init({
  width: 800,
  height: 400,
  background: '#141414',
  antialias: true,
});
document.getElementById('pixi-root').appendChild(app.canvas);

// 画一个代表「分镜 S1」的块
const shot = new Graphics()
  .roundRect(40, 80, 200, 60, 8)
  .fill({ color: 0x3b82f6 });

const label = new Text({
  text: 'S1 · 10s',
  style: { fill: 0xffffff, fontSize: 14 },
});
label.x = 52;
label.y = 100;

app.stage.addChild(shot, label);
```

**解读**：`Application` = 画布应用；`Graphics` = 矢量矩形；`stage` = 根容器；后续可在 `shot` 上加 `eventMode = 'static'` 实现拖拽。

### 6.4 与 React 集成（推荐模式）

AnyMovie 应 **局部嵌入**，不要重写整个 `App.jsx`：

```jsx
// frontend/src/components/PixiTimeline.jsx
import { useEffect, useRef } from 'react';
import { Application, Graphics } from 'pixi.js';

export default function PixiTimeline({ shots }) {
  const hostRef = useRef(null);
  const appRef = useRef(null);

  useEffect(() => {
    let destroyed = false;
    (async () => {
      const app = new Application();
      await app.init({ width: 900, height: 120, background: '#1a1a1a' });
      if (destroyed) { app.destroy(true); return; }
      hostRef.current.appendChild(app.canvas);
      appRef.current = app;
      renderShots(app, shots);
    })();
    return () => {
      destroyed = true;
      appRef.current?.destroy(true);
      appRef.current = null;
    };
  }, [shots]);

  return <div ref={hostRef} className="pixi-timeline-host" />;
}
```

要点：

- React 管 **数据**（`shots` 从 `/api/projects/...` 来）  
- PixiJS 管 **绘制**（块长度 ∝ `duration_sec`）  
- 组件卸载时必须 `app.destroy()`，否则内存泄漏  

### 6.5 新特性用法摘要

#### （1）Graphics 导出 SVG — 适合运镜示意图分享

```javascript
import { Graphics, graphicsContextToSvg } from 'pixi.js';

const g = new Graphics()
  .moveTo(0, 40)
  .lineTo(200, 10)
  .stroke({ color: 0xffbf3d, width: 3 }); // 表示「推镜」箭头

const svg = graphicsContextToSvg(g, 2);
// svg 可下载、贴进飞书文档
```

#### （2）遮罩 alpha 通道 — 适合资产预览

```javascript
photo.setMask({ mask: maskSprite, channel: 'alpha' });
```

#### （3）HTML-in-Canvas — 仅 POC

```javascript
import { HTMLSource } from 'pixi.js/html-source';
// 需 Chrome 实验 API；DOM 必须是 canvas 子节点
```

**AnyMovie 建议**：前三条里 **只用 (1)(2)**；(3) 观望。

### 6.6 官方 AI Skills（给 Cursor / Claude 用）

若团队开始写 PixiJS 代码：

```bash
npx skills add https://github.com/pixijs/pixijs-skills
```

或安装 `pixi.js` 后从 `node_modules/pixi.js/skills/` 读取。  
作用：减少 AI 生成 **v7 过时 API** 的错误。  
详见：[PixiJS LLMs 页](https://pixijs.com/llms)

### 6.7 与 AnyMovie 后端的配合方式

```
┌─────────────┐     REST API      ┌──────────────┐
│ React +     │ ◄──────────────► │ backend/app  │
│ PixiJS 画布 │   shots/clips    │ Python       │
└─────────────┘                   └──────────────┘
       │                                   │
       │  只读展示 / 拖拽后 PUT 顺序        │  生视频仍走
       └──────────────────────────────────►│  Seedance API
```

PixiJS **不替代**：

- `generate_clip_version`  
- `build_enhanced_prompt`  
- 资产 / 分镜生成任务  

PixiJS **可以增强**：

- 展示 `project.shots` 时长与顺序  
- 拖拽后调用现有 `PUT /shots/{id}` 或新增「排序」接口  

---

## 7. 方案对比

| 方案 | 优点 | 缺点 | 适合 |
|------|------|------|------|
| **维持纯 React** | 零学习成本，与现团队一致 | 复杂时间线/大量动画会卡 | 当前阶段 ✅ |
| **React + PixiJS 局部** | 时间线/节点图体验好 | 需学 WebGL 概念，双人维护 | 产品要可视化编排时 |
| **整站 PixiJS** | 统一渲染 | 表单、Markdown、无障碍差 | ❌ |
| **现成时间线 React 库**（如 react-calendar-timeline 类） | 上手快 | 定制运镜示意弱 | 只要简单时间轴 |
| **Remotion / 视频合成 Web** | 真视频时间线 | 与「AI 生成分镜」链路不同 | 后期包装，非 MVP |

---

## 8. 成本、风险与依赖

### 8.1 人力粗估（仅前端）

| 里程碑 | 内容 | 粗估人天 |
|--------|------|----------|
| POC | 静态分镜条，显示 S1–Sn 时长 | 2–3 |
| MVP | 拖拽排序 + 调时长 + 保存 API | 5–8 |
| 节点图 | 只读 Loop 流程图 | 3–5 |
| 运镜示意 | 每镜小动画 + 对接镜头设置 | 5–10 |
| 生产可用 | 性能、卸载、错误边界、移动端 | +5 |

（不含后端新接口、不含设计稿）

### 8.2 主要风险

| 风险 | 说明 | 缓解 |
|------|------|------|
| 技术栈分裂 | DOM 一套、Canvas 一套 | 严格「单组件封装」 |
| 内存泄漏 | 忘记 destroy Application | Code review + 统一 Hook |
| 无障碍 | Canvas 内文字屏幕阅读器差 | 关键操作保留 DOM 按钮 |
| HTML-in-Canvas | 浏览器支持不全 | **不用于生产** |
| 与产品主线脱节 | 做了酷界面但没提高成片质量 | 优先「时间线看清时长/顺序」 |

### 8.3 许可证

PixiJS 核心为 **MIT**，可商用；集成前确认滤镜等扩展包许可证（若使用 `@pixi/*` 生态）。

---

## 9. 推荐实施路径（若 PM 拍板要做）

### 阶段 0：不改动（当前推荐）

继续 React 列表 + [`运镜使用文档.md`](运镜使用文档.md) 降低配置门槛。

### 阶段 1：POC（1 周）

- 在 **分镜 Tab 顶部** 增加可选「时间条预览」组件  
- 只读：镜号 + 时长比例 + 状态色（pending/running/ready）  
- 不接拖拽，验证性能和观感  

### 阶段 2：MVP（2–3 周）

- 拖拽改顺序 → 调后端保存 shot 顺序（需新增或复用 API）  
- 点击某块滚动到对应 `ClipCard`  

### 阶段 3：增强

- 运镜示意 SVG 导出（v8.18 `graphicsContextToSvg`）  
- 只读 Loop 节点图（给内部培训用）  

**不建议** 在阶段 1 之前引入 HTML-in-Canvas 或整站 Canvas 化。

---

## 10. 结论与建议

| 问题 | 结论 |
|------|------|
| PixiJS 能做什么？ | 浏览器里高性能 2D 动画、编辑器画布、时间线、节点图、滤镜遮罩粒子等 |
| 对 AnyMovie 必须吗？ | **不必须**；当前 React 界面足够支撑 MVP |
| 什么时候值得上？ | 产品明确需要 **分镜时间线 / 可视化流水线 / 运镜示意** 且愿意投入前端专项 |
| 2026 更新里最值得关注的？ | **Graphics→SVG**、**Agent Skills**；HTML-in-Canvas **观望** |
| 怎么用？ | `npm install pixi.js@8.19.0` → React 局部组件 → 读 `project.shots` 绘制 → 可选接保存 API |

**给产品经理的一句话**：  
PixiJS 是「把分镜和流程 **画成一张可交互的地图**」的工具，不是「让 AI 视频更清晰」的工具；要提升成片质量，仍应优先 **提示词、运镜配置、参考图**（见运镜使用文档），PixiJS 属于 **体验升级**，适合作为独立小版本立项。

---

## 11. 参考资料

| 资源 | 链接 |
|------|------|
| PixiJS 2026 年 6 月更新博文 | <https://pixijs.com/blog/june-2026> |
| PixiJS 官网 | <https://pixijs.com> |
| v8.19 API 文档 | <https://pixijs.download/v8.19.0/docs/index.html> |
| Agent Skills 仓库 | <https://github.com/pixijs/pixijs-skills> |
| AI / LLM 集成说明 | <https://pixijs.com/llms> |
| AnyMovie 产品说明 | [`docs/产品说明.md`](产品说明.md) |
| AnyMovie 运镜配置说明 | [`docs/运镜使用文档.md`](运镜使用文档.md) |
| 前端现状 | [`frontend/package.json`](../frontend/package.json) |

---

## 12. 附录：名词表

| 名词 | 解释 |
|------|------|
| Canvas | 网页上的「画布」元素，可 2D 绘制 |
| WebGL / GPU | 用显卡加速绘制，适合大量图形 |
| Sprite | PixiJS 里的一张图/一块可移动对象 |
| Stage | 舞台，所有精灵的根容器 |
| Texture | 纹理，贴在 Sprite 上的图像数据 |
| React | 现 AnyMovie 前端 UI 框架 |
| POC | 概念验证，小范围试用 |

---

*如需将「阶段 1 时间条 POC」排进迭代，建议单独立项，与「提示词/运镜正确写入 API」类 bug 修复分开优先级。*
