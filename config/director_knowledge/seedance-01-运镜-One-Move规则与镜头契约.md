# 运镜 · One-Move 规则与镜头契约

> 适配情节：分镜规划、图生视频运镜、避免镜头抖动/乱转  
> 来源：Seedance 2.0 seedance-camera v5.0

## 核心原则：One-Move 规则

**单个镜头只允许一个主运镜。** 不要叠加多种运镜（例如同时写「推镜 + 左摇 + 上仰」），这是抖动、乱转、生成失败的最常见原因。

## 镜头契约（Camera Contract）

每镜规划时填写以下字段，其中 **Move 只能选一项**：

| 字段 | 可选值示例 | 说明 |
|------|-----------|------|
| Framing 景别 | wide / medium / close-up 等 | 与项目 presets 景别 name 对齐 |
| Move 主运镜 | locked-off / dolly / pan / tilt / orbit / handheld / crane / tracking | **只选一个 id** |
| Speed 速度 | slow / moderate / fast / over 8 seconds | 写清节奏 |
| Angle 角度 | eye level / low angle / high angle | 仰拍/俯拍走 angle，不与 push 叠加冲突 |

## 类型片运镜推荐

| 类型 | 推荐运镜 | 避免 |
|------|---------|------|
| 产品展示 | orbit 环绕、slow push-in、static 固定 | handheld、whip pan 甩镜 |
| 生活/社交 | handheld 手持、static、slow pan | crane、dolly zoom |
| 剧情叙事 | slow push-in、pull-out 拉远、tracking 跟拍、static | fast orbit、snap zoom |
| 音乐视频 | whip pan、snap zoom、fast tracking、orbit | 无目的的 slow pan |
| 风光旅行 | slow aerial pullback、slow pan、static wide | handheld、快速运动 |
| 商业品牌 | tracking、crane up、slow push-in | 剧烈 handheld |
| 动漫/艺术 | dynamic low-angle、fast push-in、whip pan | 过于 subtle 的慢镜 |

## 可靠英文短语库（可译成中文注入 API）

- `locked-off static camera, no movement` → 固定机位，画面不动
- `slow dolly push from medium shot to tight close-up over 8 seconds` → 8 秒内从中景缓慢推至大特写
- `slow dolly pull back revealing the full environment` → 缓慢拉远，揭示环境
- `slow pan left revealing [new element]` → 缓慢左摇，揭示新信息
- `slow tilt up from [foreground] to [sky]` → 从前景缓慢上仰至天空
- `slow orbit left around the subject, constant distance` → 环绕主体左向匀速旋转
- `handheld tracking following the subject, subtle shake` → 手持跟拍，轻微晃动
- `crane shot rising from ground level to overhead` → 摇臂从地面升至俯拍

## 进阶（慎用）

- **镜内多切**：用 `[Cut to:]` 分段，**每段仍遵守 One-Move**
- **一镜到底**：用多张参考图定义连续路径，描述「旅程」而非堆叠运镜
- **运镜迁移**：参考 @Video 复制镜头运动（最稳妥的复杂运镜方式）

## 与 AnyMovie 的对应关系

- 项目 `camera_contract.move_id` = 唯一主运镜
- `angle` 字段负责仰拍/俯拍，避免与 move 重复描述
- `build_enhanced_prompt` 拼接时若 move 已含仰俯语义，不再重复 angle 句
