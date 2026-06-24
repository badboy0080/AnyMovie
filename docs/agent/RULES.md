# AnyMovie · Loop Engineering 硬规则

## Loop 五阶段

| 阶段 | 实现 |
|------|------|
| DISCOVER | 读取 `project.json`、目标 graph |
| PLAN | Coordinator 选 capability 链 |
| EXECUTE | Maker Agent 调 Capability |
| VERIFY | Verifier（纯代码） |
| ITERATE | `LoopEngine.run_until_pass`，带上 `retry_hint` |

## 必须遵守

1. **VERIFY 用代码**：`validate_project_constraints`、`validate_generated_storyboard` 等，禁止解析 LLM 自然语言判断通过。
2. **ITERATE 上限**：故事版默认 3 次（`ARK_STORYBOARD_ATTEMPTS`），资产/分镜默认 2 次。
3. **终止条件**：`verify_passed` / `iteration >= max` / `needs_human`（HITL）。
4. **单 Agent ≤ 5 工具**：Coordinator / StoryMaker / MediaMaker / Verifier 分离。
5. **State 存原始数据**：不存拼好的 mega-prompt。
6. **Memory 落盘**：每次迭代写 `loop-runs/{run_id}.md`。

## 禁止

- Verifier 调用生成类 API（防「自己给自己打分」）
- 无上限 Loop（防刷 API 费用）
- 在 Prompt 里写「说 OK 就行」代替代码校验

## 相关代码

- `capabilities/` — 能力单元
- `loop/engine.py` — LoopEngine
- `loop/graphs/` — LangGraph 流水线
- `loop/agents/` — Coordinator / Maker / Verifier
