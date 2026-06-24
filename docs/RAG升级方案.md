# 导演知识库 RAG 升级方案（计划 v1）

> 面向：AnyMovie 导演 Agent 知识检索  
> 现状：关键词 + 标签匹配（MVP）  
> 目标：提升「语义相近但用词不同」时的命中率，并为知识库扩容做准备  
> 读者：产品 / 研发  
> 日期：2026-06-23

---

## 1. 为什么要升级

### 1.1 现在怎么工作

```
文档 → 规则切分(chunk) → index.json → 关键词打分 → Top-K → 拼进 Doubao Prompt
```

- 入库：`loop/knowledge/ingest.py`（表格行 / 预设项 / 标题+段落）
- 检索：`loop/knowledge/retriever.py`（正则分词 + 词重叠 + tags 加权）
- 生效点：
  - 生成故事版：Top-5，主要用标题摘要
  - 导演规划：Top-10，用完整段落（**主战场**）

### 1.2 当前局限

| 问题 | 举例 | 影响 |
|------|------|------|
| 同义不同词 | 剧本写「紧张逃亡」，知识库写「危机追逐跟拍」 | 可能检索不到 |
| 语义相关 | 「机甲亮相」vs「英雄出场低机位」 | 词面无重叠则 miss |
| 英文/中英混写 | seedance 文档含英文术语 | 中文剧本难命中 |
| 无检索可观测 | 不知道某次规划用了哪几段 | 难调试、难验收 |
| 扩容后性能 | 目前 ~282 段可遍历；上千本书后 | 需索引结构 |

### 1.3 不升级也可以继续用的场景

- 知识库以**表格 + 明确「适配情节」标签**为主（如运镜经验.md）
- 剧本用词与知识库标签高度一致
- 文档量 < 500 段

---

## 2. 升级目标（可量化）

| 指标 | 现状（估） | Phase 2 目标 |
|------|-----------|--------------|
| 标注集 Recall@8 | 未系统测 | ≥ 85%（20 条黄金查询） |
| 同义查询命中 | 弱 | 「紧张逃亡」能命中含「危机/追逐」段落 |
| 单次导演规划检索延迟 | < 50ms | < 200ms（含 embedding 查询） |
| 可观测性 | 无 | 每次规划落盘 `rag_hits.json` |
| 回滚能力 | 无开关 | `DIRECTOR_RAG_MODE` 一键切回 keyword |

---

## 3. 方案对比（三档）

### 方案 A：增强关键词（低成本，1～2 天）

**做法**

- 引入中文分词（如 `jieba`）替代纯正则分词
- 同义词表：`config/director_kb_synonyms.json`（危机→紧张、跟拍→tracking…）
- BM25 打分（`rank-bm25`）替代简单 overlap
- 可选：Query 扩展（从剧本抽情节词再查一遍）

**优点**：无 embedding、无 GPU、改动小、本地可离线  
**缺点**：仍不理解深层语义；同义词表需维护  
**适合**：快速止血，文档量不大

---

### 方案 B：向量检索 Hybrid（推荐，3～5 天）

**做法**

```
查询文本 → Embedding → 向量 Top-K
                ↘
剧本+情节词 → BM25/关键词 Top-K  →  融合排序(RRF)  → Top-K → Prompt
```

**Embedding 选型（按优先级）**

| 选项 | 说明 | 优点 | 缺点 |
|------|------|------|------|
| **B1. 本地 bge-small-zh-v1.5** | sentence-transformers | 免费、离线、中文好 | 首次下载模型 ~100MB；需 CPU 推理 |
| B2. 火山方舟 Embedding API | 与现有 ARK 同一账号 | 无本地模型 | 按量计费；需查可用模型 |
| B3. OpenAI 兼容 Embedding | 第三方 | 效果好 | 多一套密钥与合规 |

**向量存储（282 段规模）**

- **推荐**：`index.json` 元数据 + `output/director_kb/vectors.npy`（numpy 矩阵）
- 备选：Chroma 本地持久化（知识库上千段时再迁）

**融合策略**

- RRF（Reciprocal Rank Fusion）：关键词榜 + 向量榜合并，工业界常用、实现简单
- 保留 tags / preset_ids 加权 bonus（运镜经验表仍优先）

**优点**：语义 + 关键词双保险；规模小无需重型向量库  
**缺点**：多一个 embedding 步骤；ingest 变慢

---

### 方案 C：向量 + Rerank + 分镜级检索（完整版，1～2 周）

在方案 B 基础上：

1. **Rerank**：对 Top-20 用 cross-encoder 或 API rerank 精排 → Top-8  
2. **分镜级检索**：不只查全剧本，每镜用 `shot.prompt + 前后句` 单独检索  
3. **引用追踪**：规划 JSON 的 `reasoning` 必须带 `chunk_id`  
4. **前端**：知识库页增加「最近一次规划命中片段」只读展示  

**优点**：导演规划最准；可解释性最好  
**缺点**：开发量大；每镜多一次检索，延迟上升  

---

## 4. 推荐路线（分阶段）

```mermaid
flowchart TB
  P1[Phase 1 现状 MVP] --> P2A[Phase 2A 观测+评测集]
  P2A --> P2B[Phase 2B Hybrid 向量检索]
  P2B --> P2C[Phase 2C 分镜级+Rerank]
  P2C --> P3[Phase 3 可选云端向量库]
```

### Phase 2A — 打地基（优先，约 1 天）

**目标**：能测、能看、能回滚，再谈升级算法。

| 任务 | 说明 |
|------|------|
| 抽象检索接口 | `Retriever` 协议：`retrieve(query, plot_keywords, top_k) -> hits` |
| 环境开关 | `DIRECTOR_RAG_MODE=keyword\|hybrid`（默认 keyword，升级后改 hybrid） |
| 检索日志 | 导演规划后写 `output/projects/<id>/loop-runs/<run>/rag_hits.json` |
| 黄金评测集 | `tests/fixtures/rag_golden_queries.json`（20 条：查询 + 期望命中 title/chunk_id） |
| 基线报告 | 跑一遍 keyword 模式 Recall@8，存档 |

**验收**：pytest 新增 `test_rag_golden_keyword_baseline`；日志可在项目目录看到 hits。

---

### Phase 2B — Hybrid 向量检索（核心，约 3～4 天）

**目标**：同义/语义相关查询明显变好，且可回滚。

| 任务 | 说明 |
|------|------|
| Embedding 模块 | `loop/knowledge/embedder.py`（本地 BGE 或 ARK API，可配置） |
| 向量索引 | ingest 时为每 chunk 算向量；存 `vectors.npy` + chunk_id 映射 |
| HybridRetriever | BM25 + 向量 cosine + tags bonus → RRF 融合 |
| ingest 升级 | `ingest-knowledge --rebuild` 同时重建向量 |
| 依赖 | 方案 B1：`sentence-transformers`, `numpy`；可选 `jieba`, `rank-bm25` |
| 文档 | 更新 `config/director_knowledge/README.md`、运镜使用文档 |

**验收**

- 黄金集 Recall@8 ≥ 85%（hybrid 模式）
- 不低于 keyword 基线（无回归）
- ingest 282 段 < 60s（本地 BGE CPU）
- `ARK_DIRECTOR_PLAN=1` 下机甲标杆剧本 E2E：分镜卡有「AI 已配置运镜」且 reasoning 更贴情节

---

### Phase 2C — 体验与精度（可选，约 3～5 天）

| 任务 | 说明 |
|------|------|
| 分镜级检索 | `plan_shots` 内对每镜单独 retrieve，再汇总去重 |
| Rerank | Top-20 → rerank → Top-8 |
| chunk 引用 | `reasoning` 格式：`[book-0012] 危机场景选手持跟拍` |
| 前端只读 | 分镜详情展示「本镜参考知识库片段」 |

---

### Phase 3 — 扩容（知识库 > 2000 段时再考虑）

- Chroma / SQLite-vec 替代 numpy 全量扫描
- 增量 ingest（只 re-embed 变更文件）
- 按 `kind` 分索引（move_experience / book / preset）

---

## 5. 模块改造范围（研发清单）

```
loop/knowledge/
  ingest.py          # + embedding 写入
  store.py           # + vector 字段 / 外部 npy 路径
  retriever.py       # 拆为 keyword.py + vector.py + hybrid.py
  embedder.py        # 新增
  rank.py            # BM25 / RRF 融合
  logging.py         # rag_hits 落盘

capabilities/director.py   # 可选：分镜级 retrieve
backend/director_pipeline.py  # 写 rag 日志

tests/
  test_director_kb.py        # 保留
  test_rag_golden.py         # 新增
  fixtures/rag_golden_queries.json

config/
  director_kb_synonyms.json  # Phase 2A/2B 可选
```

**不改动的原则**

- 知识库 md 文件格式不变
- 前端上传流程不变
- `camera_contract` 输出 schema 不变（2C 才扩展 reasoning 格式）

---

## 6. 配置项设计（草案）

| 变量 | 默认 | 说明 |
|------|------|------|
| `DIRECTOR_RAG_MODE` | `keyword` | `keyword` / `hybrid` |
| `DIRECTOR_RAG_TOP_K` | `10` | 导演规划检索条数 |
| `DIRECTOR_RAG_EMBED_MODEL` | `BAAI/bge-small-zh-v1.5` | 本地模型名或 ARK model id |
| `DIRECTOR_RAG_EMBED_PROVIDER` | `local` | `local` / `ark` |
| `DIRECTOR_RAG_HYBRID_ALPHA` | `0.5` | 向量 vs 关键词融合权重 |
| `DIRECTOR_RAG_LOG` | `1` | 是否落盘 rag_hits |

---

## 7. 风险与对策

| 风险 | 对策 |
|------|------|
| 本地模型下载失败 | 文档写镜像源；fallback 纯 keyword |
| ingest 变慢 | 向量缓存；仅变更文件 re-embed |
| 检索噪声（语义太宽） | Hybrid + tags 加权 + preset 表优先 |
| 规划质量难量化 | 黄金集 + 人工抽检 5 个标杆项目 |
| 依赖变重 | sentence-transformers 可选 extra；CI 仍跑 keyword 模式 |

---

## 8. 成本粗估

| 项 | Phase 2A | Phase 2B (本地 BGE) | Phase 2B (ARK Embedding) |
|----|----------|---------------------|--------------------------|
| 开发人天 | 1 | 3～4 | 3～4 |
| 运行时 API 费 | 0 | 0 | 按 token（282 段 rebuild 很低） |
| 磁盘 | 可忽略 | +~150MB 模型 | 可忽略 |
| 机器 | 无要求 | CPU 即可 | 无要求 |

---

## 9. 建议排期（2 周迭代）

| 周 | 交付 |
|----|------|
| W1 D1-D2 | Phase 2A：接口抽象、开关、黄金集、基线测试、rag 日志 |
| W1 D3-D5 | Phase 2B：embedder + hybrid retriever + ingest 联调 |
| W2 D1-D2 | 黄金集调参、E2E 机甲剧本验收、文档更新 |
| W2 D3+ | 视效果决定是否启动 Phase 2C |

---

## 10. 产品决策点（需你拍板）

1. **Embedding 用本地还是火山 API？**  
   - 推荐：**本地 BGE**（零边际成本、离线可用）  
   - 若不想装模型：选 ARK API

2. **默认何时切 hybrid？**  
   - 推荐：开发测通后，`DIRECTOR_RAG_MODE=hybrid` 写进 `.env.example`，生产默认 hybrid

3. **Phase 2C 是否纳入近期？**  
   - 推荐：**等 2B E2E 验收通过再做**；分镜级检索对质量帮助大，但复杂度高

4. **评测标准谁验收？**  
   - 建议：你提供 3 个真实剧本（含机甲），对照「运镜是否合理、是否贴 seedance 规则」人工打勾

---

## 11. 下一步（若批准 Phase 2A）

1. 创建 `tests/fixtures/rag_golden_queries.json`（20 条）
2. 实现 `Retriever` 抽象 + `DIRECTOR_RAG_MODE` 开关
3. 导演规划写入 `rag_hits.json`
4. 跑基线报告，贴到本文件附录

---

## 附录 A：黄金查询示例（草案）

| id | query | plot_keywords | 期望命中类型 |
|----|-------|---------------|--------------|
| q01 | 警报突发，危机爆发，紧张追逐 | 危机,爆发 | move_experience 手持/跟拍 |
| q02 | 英雄出场，权力压制，低机位仰拍 | 英雄出场 | move_experience + preset |
| q03 | 图生视频只写动作不要重复描述画面 | I2V | seedance-03 book |
| q04 | 一镜只能一种主运镜 | One-Move | seedance-01 book |
| q05 | 雨夜女子独自站立 vulnerable mood | 剧情 | 意图导向 prompt 段落 |

（完整 20 条在 Phase 2A 实施时写入 fixture 文件。）
