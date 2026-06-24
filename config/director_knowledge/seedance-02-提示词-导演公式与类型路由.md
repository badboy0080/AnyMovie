# 提示词 · 导演公式与类型路由

> 适配情节：写分镜 prompt、故事版运镜列、导演 Agent 规划  
> 来源：Seedance 2.0 seedance-prompt v5.0

## 指导哲学

把模型当成 **AI 导演**：告诉它 **要什么** 和 **什么感觉**，不要微管理每个像素。

中文提示词在 Seedance 上通常 **2000 字以内** 效果更好；AnyMovie 单镜 API prompt 建议保持 **简洁、可测量**。

## 导演公式

默认结构（30–100 英文词；中文可等比例压缩）：

```
[主体 Subject] + [动作 Action] + [场景 Scene] + [镜头 Camera] + [风格 Style] + [约束 Constraints]
```

## 类型路由表

先判断内容类型，再决定 prompt 侧重点与长度：

| 类型 | 优先写什么 | 建议长度 | 关键段落 |
|------|-----------|---------|---------|
| 产品电商 | 主体 | 30–50 词 | Subject, Camera, Style |
| 生活社交 | 动作 | 40–60 词 | Action, Scene, Style |
| 剧情叙事 | 场景 | 60–100 词 | Scene, Action, Camera |
| 音乐视频 | 风格 | 50–80 词 | Style, Action, Camera |
| 风光旅行 | 场景 | 30–60 词 | Scene, Camera, Style |
| 商业品牌 | 风格 | 40–70 词 | Style, Scene, Action |
| 动漫艺术 | 风格 | 50–90 词 | Style, Action, Scene |
| UGC 竖屏 | 动作 | 20–40 词 | Action, Scene, Camera(handheld) |

## I2V vs T2V 门禁

- **有参考图（I2V / 图生视频）**：prompt **只写动作和运镜**，不要重复描述服装、场景、风格（模型已从图里看到）
- **无参考图（T2V）**：从零描述全部视觉元素

AnyMovie 默认走 **I2V**，分镜 prompt 以 `<location>` `<role>` 标签 + 动作 + 运镜块为主。

## 物理语言（代替空泛形容词）

用 **可观察的物理结果** 代替「震撼、好看」：

- `tires smoke` 轮胎冒烟
- `gravel sprays` 碎石飞溅
- `dust erupts violently` 尘土猛烈扬起
- `sweat flies off in slow motion` 汗珠慢动作甩飞
- `oil bubbles form` 油花冒泡

## 程度副词（强度必须写出来）

模型不能从图片猜强度，需明确：`缓慢地` `猛烈地` `轻柔地` `慌乱地` 等。

## 意图 vs 精度（Intent vs Precision）

❌ 精度堆砌（易失败）：
「30 岁金发女性，穿红色丝绸高领裙，站在湿沥青路，钠灯 15 度角雨……50mm f/1.8 低角度 8 秒推镜……」

✅ 意图导向（更易成功）：
「雨夜湿街，红裙女子独自站立， vulnerable  yet  defiant， lonely  noir  mood。缓慢推近面部。」

**你是摄影指导，不是跟焦员**——定场景、定情绪、定运镜，细节交给模型。

## 与 AnyMovie 导演 Agent 的配合

- 故事版 LLM：用类型路由选「导演语言卡」+ RAG 情节匹配
- director.plan：输出结构化 `camera_contract` + `prompt_blocks`（不含重复运镜）
- 最终 API：`build_enhanced_prompt` 拼 bridge + 画面 + 镜头句
