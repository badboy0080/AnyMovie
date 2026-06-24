# AnyMovie · Agent 愿景

## 产品目标

把「剧本 / 爆款视频 → 故事版 → 参考图 → 分镜视频 → 成片」做成**可组合的能力流水线**，由 Loop Engineering 驱动质量闭环，而不是依赖人工逐步 Review。

## 架构原则

1. **能力可拆可组合**：每个步骤是独立 Capability，有明确的 input / output / verify。
2. **制造者 ≠ 验证者**：LLM 负责生成，Python 代码负责校验（禁止 LLM 自评通过）。
3. **Loop 自驱动**：DISCOVER → PLAN → EXECUTE → VERIFY → ITERATE，直到通过或达上限进入 HITL。
4. **Web UI 不变**：FastAPI 路由保持薄封装，底层走 Capability + LangGraph。

## 成功指标

- 任意 Capability 可单独 CLI 调用
- 故事版约束失败时自动迭代，Memory 写入 `output/projects/{id}/loop-runs/`
- 新 Pipeline 通过新增 Graph 组合，无需改核心业务
