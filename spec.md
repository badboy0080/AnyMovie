# 本地视频生成工作台 · 技术与功能 Spec

> 文档版本：v1.0（基于代码现状梳理）  
> 适用版本：截至 2026-06-17 的代码实现  
> 项目代号：图生视频小脚本 / 本地工作台 / IdiomsOps 子集

---

## 0. 怎么读这份文档

- 第 1~3 章是**整体鸟瞰**，讲清楚产品是什么、由什么技术拼起来、长什么样。
- 第 4~6 章是**数据 + 流程**，讲清楚一个项目从创建到下载成片，状态怎么变、文件怎么落。
- 第 7~9 章是**功能细节**，按 5 个 Tab 一一拆开讲。
- 第 10~14 章是**API / 目录 / 启动 / 风险 / 后续**。

阅读顺序建议：从第 1 章顺读，需要细节时跳到对应章节。

---

## 1. 产品定位（一句话）

一个**本地跑的 Web 小工具**，把"剧本 → 分镜 → 角色/场景/道具参考图 → 分镜视频 → 成片"做成一条**半自动 + 人工把关**的流水线，背后调的是火山方舟的 Seedream（生图）和 Seedance（图生视频）。

适用对象：**成语故事 / 历史典故 / 短剧脚本**类短视频创作，单人本地使用，不联网多人协作。

---

## 2. 整体技术架构

### 2.1 一张总览图

```
┌──────────────────────────────────────────────────────────┐
│                  浏览器（前端 SPA）                       │
│   Vite + React 19 + lucide-react · http://127.0.0.1:5173  │
│   ├─ 侧边栏：项目列表 + 全局资产库                       │
│   ├─ 顶部：项目名 + 任务状态指示                         │
│   ├─ 中部：5 个 Tab（剧本/故事版/资产/分镜/合成）         │
│   └─ 右下：任务面板（实时状态 + API 请求日志 + 日志）     │
└──────────────────────┬───────────────────────────────────┘
                       │  HTTP / JSON
                       ▼
┌──────────────────────────────────────────────────────────┐
│              FastAPI 后端（Python 3.11+）                 │
│         http://127.0.0.1:8000  ·  单进程                  │
│   ├─ 路由层：app.py 暴露 /api/* 与 /media/*              │
│   ├─ 业务层：项目/故事版/资产/分镜/合成 CRUD              │
│   ├─ 异步层：threading 后台任务 + 锁                     │
│   ├─ 编排层：cinematic.py · storyboard_edit.py           │
│   └─ 适配层：batch_i2v.py · generate_characters.py       │
└──────┬──────────────────────┬────────────────────────────┘
       │ HTTPS                │ 本地文件读写
       ▼                      ▼
┌──────────────────┐   ┌────────────────────────────────┐
│  火山方舟 API    │   │  本地工作目录 d:\AIcoding\...   │
│  Seedream 生图   │   │   ├─ output/projects/<id>/     │
│  Seedance 视频   │   │   │   ├─ script.txt            │
│  doubao LLM      │   │   │   ├─ storyboard.md         │
│  (ARK_BASE_URL)  │   │   │   ├─ assets/<R|L|P>/vN.*  │
└──────────────────┘   │   │   ├─ clips/<S>/...         │
                       │   │   ├─ final/final_xxx.mp4   │
                       │   │   ├─ api_requests.jsonl   │
                       │   │   └─ project.json         │
                       │   └─ config/ · seedance/ · tests/
                       └────────────────────────────────┘
```

### 2.2 技术选型一句话总结

| 层 | 选型 | 为什么这么选 |
|----|------|--------------|
| 前端框架 | Vite 7 + React 19 + JSX（无 TS） | 启动快、热更新爽、纯静态构建 |
| 前端图标 | lucide-react | 轻量、风格统一 |
| 后端框架 | FastAPI + Uvicorn | 异步友好、OpenAPI 自动出 |
| 数据格式 | JSON（项目状态）+ Markdown（故事版）+ 文件（媒体） | 项目状态可追溯、故事版可人工编辑 |
| 视频/图片生成 | 火山方舟 Seedream 5.0（生图）+ Seedance 2.0（图生视频） | 国内可访问，单段 4–15 秒、有角色一致性参考图能力 |
| LLM | 火山方舟 doubao-seed-1-6-250615（默认） | 中文长 prompt 稳定 |
| 视频处理 | ffmpeg / ffprobe（命令行调用） | 抽尾帧 / 拼接 / 探测音轨 |
| 并发模型 | Python threading + 内存字典 | 单用户本地工具，进程内线程够用 |
| 鉴权 | 无（仅本机访问） | 第一版明确"不上公网" |
| 持久化 | 项目文件夹 = 数据库（`project.json` + 文件） | 不引数据库，便于直接复制备份 |

### 2.3 启动方式（两种）

- **一键启动**：`start.bat`，自动拉起后端 8000 + 前端 5173，浏览器自动开
- **手动启动**：
  - 后端：`python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000`
  - 前端：`cd frontend && npm install && npm run dev`

---

## 3. 模块划分

### 3.1 前端模块（`frontend/src/`）

| 模块 | 文件 | 职责 |
|------|------|------|
| 入口 | `App.jsx` | 整体布局、路由、API 调用、状态管理 |
| 侧边栏 | `App.jsx` 内 | 项目列表、刷新、资产库入口、折叠 |
| 剧本 Tab | `ScriptPanel` | 标题输入、上传/粘贴剧本、创建项目 |
| 故事版 Tab | `StoryboardPanel` | Markdown 编辑/预览、电影语言设置、保存/重新生成 |
| 资产 Tab | `AssetsPanel` + `AssetCard` + `LibraryPickerModal` + `ImageModal` | 角色/场景/道具分组、生成、重生成、版本切换、上传替换、资产库替换、放大预览 |
| 资产库 Tab | `AssetLibraryPanel` | 跨项目所有图片/视频资产聚合浏览 |
| 分镜 Tab | `ClipsPanel` + `ClipCard` + `TransitionCard` + `TailFramePreviewModal` + `ShotInsertModal` + `ShotDeleteConfirmModal` | 分镜视频卡片、镜头设置、剧情桥/技术转场、尾帧缩略图、插入/删除分镜 |
| 合成 Tab | `ComposePanel` | 合并所有 ready 分镜为成片，播放预览 |
| 任务面板 | `TaskPanel` | 任务状态、API 请求日志、项目日志 |
| 工具函数 | 同文件 | `api` 封装、`media` URL、`renderMarkdown` 极简 MD 解析、`taskRunning` 判断 |

样式：纯 CSS（`styles.css`），深色主题，红橙品牌色 `#e64b3c`。

### 3.2 后端模块（`backend/` + `seedance/`）

| 模块 | 文件 | 职责 |
|------|------|------|
| HTTP 路由 | `backend/app.py` | 所有 `/api/*` 和 `/media/*` 端点 |
| 项目状态机 | `backend/app.py` | 创建/读取/写入/同步 `project.json` |
| 异步任务 | `backend/app.py` 内 | `run_background` 启线程、`set_task` 写任务状态、`mark_stale_tasks` 回收僵尸 |
| 故事版生成 | `backend/app.py` 内 + `seedance/cinematic.py` | LLM 生成 / 校验 / 补全 / 保存 |
| 故事版结构编辑 | `seedance/storyboard_edit.py` | 插入 / 删除 / 重编号（Markdown 正则） |
| 参考资产生成 | `seedance/generate_characters.py` | Seedream 调用，下载图片，产物 manifest |
| 图生视频 | `seedance/batch_i2v.py` | Seedance API 任务创建/轮询/下载/重试 |
| 电影语言库 | `seedance/cinematic.py` + `config/cinematic_presets.json` | 导演语言卡 / 运镜 / 剧情镜头桥 / 技术转场 |
| 增强提示词 | `seedance/cinematic.py` 内 | 拼出"导演语言 + 镜头契约 + 承接/引出 + 技术转场 + 剧情桥优先" |
| 视频拼接 | `backend/app.py` 内 | ffmpeg concat + 抽尾帧（多 offset 重试） |
| 测试 | `tests/test_cinematic.py` | 单元测试电影语言模块 |

### 3.3 配置 & 文档

| 路径 | 作用 |
|------|------|
| `config/storyboard_system_prompt.md` | 故事版生成 LLM 的 system prompt（含 max_product_assets: 2） |
| `config/cinematic_presets.json` | 电影语言预置库（可被用户改） |
| `requirements.txt` | `fastapi uvicorn pydantic python-multipart` |
| `frontend/package.json` | Vite 7、React 19、lucide-react、playwright（dev） |
| `xyq_storyboard.md` | 故事版模板（LLM 参考用） |
| `handoff-log.md` | 交接日志（最近 5 次工作记录） |
| `workUp.md` | 每日效率复盘 |

---

## 4. 核心数据模型

### 4.1 项目文件夹 = 数据库

每个项目一个文件夹，路径：`output/projects/<项目ID>/`

```
<项目ID>/
├── script.txt                # 原始剧本（用户上传/粘贴的）
├── storyboard.md             # 故事版 Markdown（LLM 生成或人工编辑）
├── project.json              # 项目状态机（最重要）
├── api_requests.jsonl        # 所有外部 API 调用的请求/响应快照
├── assets/                   # 参考素材
│   ├── R2/                   # 角色
│   │   ├── v001.png
│   │   └── v002.png
│   ├── L1/                   # 场景
│   └── P1/                   # 道具
├── clips/                    # 分镜视频
│   ├── S1/
│   │   ├── v001_10s.mp4      # 合并后的成片片段
│   │   ├── v001_10s_tail.png # 抽出的尾帧（用作下一镜首帧参考）
│   │   └── segments/         # 长镜头内部多段
│   │       ├── v001_S1-1_10s.mp4
│   │       ├── v001_S1-1_10s_tail.png
│   │       ├── v001_S1-2_10s.mp4
│   │       └── v001_S1-2_10s_tail.png
│   └── S2/...
├── final/                    # 合并后的成片
│   ├── concat.txt
│   └── final_1718600000.mp4
├── deleted-shots/            # 删除分镜时，视频文件软删除到这里
```

### 4.2 `project.json` 关键字段

```json
{
  "id": "AI模型-683743",
  "title": "AI模型",
  "stage": "storyboard",         // script → storyboard → assets → clips → compose → done
  "created_at": "...",
  "updated_at": "...",
  "paths": { "root": "...", "script": "...", "storyboard": "..." },

  "tasks": {                     // 异步任务表
    "storyboard_generate": { "status": "succeeded", "message": "...", "started_at": "...", "finished_at": "..." },
    "asset_R2": { "status": "succeeded" },
    "clip_S1":  { "status": "running" }
  },

  "logs": [                      // 最近 120 条项目日志（自动截断）
    { "time": "...", "message": "项目已创建" }
  ],

  "shots": [                     // 从 storyboard.md 解析得到
    {
      "shot_id": "S1",
      "duration_sec": 10,        // 用户设定的逻辑时长（5~60）
      "api_duration": 10,        // 提交给 API 的时长（5~15，受限）
      "prompt": "...",
      "ref_ids": ["R2", "L1"],
      "camera_contract": {       // 镜头契约
        "framing": "中景",
        "move_id": "slow_push",
        "speed": "缓慢",
        "angle": "平视",
        "emotion": "服务剧情情绪变化"
      },
      "continuity_in": "...",    // 本镜开头承接
      "continuity_out": "...",   // 本镜结尾引出
      "technical_transition_id": "cut",
      "long_shot": false
    }
  ],

  "cinematic_options": {         // 项目级电影语言默认
    "director_language_id": "warm_story",
    "default_camera_move_id": "slow_push",
    "default_story_bridge_id": "none",
    "default_technical_transition_id": "cut"
  },

  "transitions": {               // 剧情镜头桥
    "S1->S2": {
      "from_shot_id": "S1",
      "to_shot_id": "S2",
      "bridge_id": "ground_tilt",
      "continuity_out": "...",
      "continuity_in": "...",
      "technical_transition_id": "tail_frame"
    }
  },

  "shot_overrides": {            // 覆盖 Markdown 中的时长
    "S3": { "duration_sec": 20 }
  },

  "assets": {                    // 角色/场景/道具
    "R2": {
      "asset_id": "R2", "kind": "role", "name": "...",
      "description": "...",
      "prompt": "...",
      "current_version": 1,
      "status": "ready",
      "archived": false,
      "versions": [
        { "version": 1, "path": "output/projects/.../assets/R2/v001.png",
          "prompt": "...", "created_at": "...", "source": "generated" }
      ]
    }
  },

  "clips": {                     // 分镜视频
    "S1": {
      "shot_id": "S1",
      "prompt": "...",
      "current_version": 1,
      "status": "ready",         // pending / running / ready / failed / stale / needs_regenerate
      "remote_task_id": "...",
      "tail_frame": "output/.../clips/S1/v001_10s_tail.png",
      "message": "完成",
      "versions": [
        {
          "version": 1,
          "path": "output/.../clips/S1/v001_10s.mp4",
          "task_id": "...",
          "probe": { "has_video": true, "has_audio": true, "duration": 10.2 },
          "tail_frame": "output/.../clips/S1/v001_10s_tail.png",
          "segments": [
            { "segment_id": "S1-1", "duration_sec": 10, "path": "...", "tail_frame": "..." }
          ],
          "created_at": "..."
        }
      ]
    }
  },

  "final_video": {               // 合成后的成片
    "path": "output/.../final/final_xxx.mp4",
    "probe": { ... }
  }
}
```

### 4.3 状态机

**项目级 stage**：`script → storyboard → assets → clips → compose → done`，允许回退。

**任务级 status**：`pending → running → succeeded / failed / stale`，由 `mark_stale_tasks` 在后端启动时把孤儿 running 标 stale。

**资产生命周期**：`pending → running → ready / failed`，可重新生成产生新版本，**永远不覆盖**。

**分镜视频生命周期**：同资产，多了 `needs_regenerate` 状态（镜头设置/剧情桥改了但还没重生成）。

---

## 5. 完整业务流程

### 5.1 五大阶段

```
① 剧本          ② 故事版           ③ 参考素材        ④ 分镜视频        ⑤ 合并成片
   ↓               ↓                 ↓                 ↓                ↓
 上传剧本  →   LLM 生成分镜表  →  Seedream 生图   →  Seedance 生视频  →  ffmpeg 拼接
   ↓               ↓                 ↓                 ↓                ↓
 创建项目      人工编辑保存        单张重生成        单段重生成        在线预览
                插入/删除分镜       资产库替换        镜头设置         下载 mp4
                电影语言设置        上传替换          剧情镜头桥
                                  切回历史版本       长镜头拆段
```

### 5.2 一次完整跑通

1. **创建项目**：填标题 + 粘贴/上传剧本 → 后端建文件夹、初始化 `project.json`、写 `script.txt`
   - **或**：新建剧本页选「视频链接」，粘贴 B站/抖音/小红书链接 → 自动下载（yt-dlp）→ 视频理解 → 生成故事版
   - 链接下载失败时可改传本地 mp4（`POST /api/projects/{id}/source-video/upload`）
2. **生成故事版**：LLM 按 `config/storyboard_system_prompt.md` 生成 Markdown；自动校验 + 失败时尾部补全
3. **生成素材**：按 R/L/P 顺序调 Seedream，下载到 `assets/<id>/v001.png`
4. **生成视频**：每个分镜调 Seedance；长镜头顶多 60 秒，按 15 秒上限拆内部段，每段带"上一段尾帧 + 原角色/场景参考图"
5. **合并成片**：所有分镜 `ready` 后，ffmpeg concat `clips/Sx/v001_10s.mp4` → `final/final_xxx.mp4`

### 5.3 异步任务模式

所有"生成"接口都是**同步立即返回 `{status: started}`**，实际工作由 `threading.Thread` 在后台跑：

```
POST /api/projects/{id}/storyboard/generate
   ↓ 立刻返回 200 {status: started}
   ↓ 后台线程跑（可能 30 秒到 30 分钟）
   ↓ 任务状态写到 project.json 的 tasks.<name>.status
   ↓ 前端每 2.5s（运行中）/ 6s（空闲）轮询 GET /api/projects/{id}
```

幂等保护：同 `task_name` 已有 alive 线程 → 直接返回 `running`，不重复开。

---

## 6. 核心机制详解

### 6.1 故事版自动校验 + 补全

LLM 生成的 Markdown 必须满足：

- 必含 7 个章节：`## 分镜明细` `## 各镜详情` `## 参考素材清单` `### 角色` `### 场景` `### 道具` `### BGM`
- 角色 ≥ 1、场景 ≥ 1、道具 ≥ 1 且 ≤ `max_product_assets: 2`
- 道具/场景/角色描述不能空
- 分镜引用的 R/L/P 编号必须在清单中存在
- 画面里要有 `<role>X</role>说：'...'` 句式

校验失败时：
- 整体格式问题 → 把 issues 拼回 prompt 让 LLM 重试（最多 3 次）
- 尾部素材清单问题 → 单独发一次"补全请求"，让 LLM 补 `## 参考素材清单` `### BGM` 之后的内容
- 仍然失败 → 草稿写入 `storyboard.md`，前端继续显示

### 6.2 增强提示词（cinematic.build_enhanced_prompt）

最终喂给 Seedance 的 prompt **不是**用户写的画面描述，而是按这套顺序拼出来：

1. **剧情桥执行顺序**（如果该镜有 continuity_in/out）—— 提升为"优先级最高"
   - 开头承接：视频第一个画面必须执行：...
   - 主体段落：执行原分镜的一个主要动作或一个主要情绪变化
   - 结尾引出：视频最后2秒必须执行：...
2. **原画面描述**（用户写的）
3. **Seedance 稳定规则**（一镜一运镜一动作等）
4. **导演语言**（如"温情生活化镜头语言，节奏平稳"）
5. **镜头契约**（景别+主运镜+速度+角度+情绪目的）
6. **承接上一镜 / 引出下一镜**（独立句子形式）
7. **技术衔接**（如"直接切"）

剧情桥文本还会做归一化：把"下一镜开头"自动改为"本镜开头"，避免语义错位。

### 6.3 长镜头拆段（segment_durations）

- 单镜逻辑时长上限 **60 秒**（`MAX_LOGICAL_SHOT_SECONDS`）
- 单次 API 调用上限 **15 秒**（`MAX_SEGMENT_SECONDS`，Seedance 限制）
- 自动拆段算法：一直按 15 秒切，最后一段可能 < 15
- 例：30 秒 → `[15, 15]`，32 秒 → `[15, 15, 2]`

拆段后每段单独调一次 API：
- 第 1 段：原角色/场景参考图
- 第 2..N 段：**额外带上一段尾帧**（参考图排在最前），且 prompt 加"从上一段尾帧自然继续..."
- 全部完成后，ffmpeg concat 拼回 `clips/<Sx>/v001_<duration>s.mp4`
- 抽整段视频的尾帧，写入 `v001_<duration>s_tail.png`

### 6.4 首尾帧续接（跨分镜）

当 `transitions[<from>-><to>].technical_transition_id == "tail_frame"` 时：

- 生成后一镜时，先查前一镜的 `current_version.tail_frame`（或 `clip.tail_frame`）
- 把这张图作为**额外参考图**放到 content 列表最前
- prompt 开头加："首尾帧续接：以参考图中的上一镜尾帧作为本镜第一个画面的视觉承接依据..."
- 续接卡片在 UI 上显示这张尾帧缩略图，点击放大

### 6.5 尾帧抽取（多 offset 重试）

```python
for offset in ("-0.08", "-0.5", "-1"):
    ffmpeg -sseof <offset> -i <video> -frames:v 1 <out.png>
```

三档偏移量覆盖"视频最后 0.08 秒抽不到帧"的常见问题。

### 6.6 资产版本管理

每个资产/分镜的 `versions` 数组**只增不删**。重生成产生 vN+1：
- 旧的 `current_version` 还在
- 前端用下拉选历史版本 + "恢复"按钮切回去
- 切回去会同时改 `prompt`、`status: ready`、`archived: false`

切回历史版本后，**下游分镜视频不会被自动标 stale**（避免误伤），下次生成时如果 prompt 改了才会重新走增强 prompt 流程。

### 6.7 全局资产库

`GET /api/asset-library` 扫描所有项目文件夹，聚合：
- 图片资产：所有 `assets/<id>/v*.png` + 项目元信息
- 视频资产：所有 `clips/<Sx>/v*.mp4` + 项目元信息
- 过滤掉 `archived` 标记的和 `_` 开头测试项目

资产库可被当前项目"按图替换"：选一张图 → 复制到 `assets/<id>/v002.png` → 切换 current_version → 后续图生视频用这张新图。

### 6.8 异步任务状态恢复

后端重启后，已结束的线程不见了，但 `tasks[name].status = "running"` 还残留在 `project.json`。`mark_stale_tasks` 在 `GET /api/projects` 和 `GET /api/projects/{id}` 时被调用：

- 遍历 `tasks`
- 找 status=running 但线程已死的
- 标 `stale`，写"后端已重启或任务线程已结束，状态可能中断..."
- 同时把对应 `clips[name]/assets[name]` 也标 stale
- 用户可点"重新生成"或"继续轮询"恢复

### 6.9 项目级隔离 + 删除软归档

- 每次读 `project.json` 走 `project_file_lock`（threading.RLock），防止并发写坏
- 写入用 `tmp + replace` 原子操作
- `DELETE /api/projects/{id}` → 移动整个文件夹到 `output/deleted-projects/<id>-deleted-<时间戳>/`
- 删除前检查没有 alive 线程，否则 409
- 项目列表只显示不以 `_` 开头的项目（避免测试项目混进）

---

## 7. 前端 5 个 Tab 详解

### 7.1 剧本 Tab

| 控件 | 行为 |
|------|------|
| 标题输入 | 默认从文件名取，可改 |
| 文件选择 | 选 `.txt`/`.md` → 读内容填到 textarea |
| 剧本 textarea | 大文本框，粘贴剧本 |
| 创建项目按钮 | 调 `POST /api/projects` → 跳到故事版 Tab |

### 7.2 故事版 Tab

| 控件 | 行为 |
|------|------|
| **电影语言选择**（4 个 select + 保存按钮） | 选导演语言卡、默认主运镜、默认剧情桥、默认技术转场 → `PUT /cinematic-options` |
| 模式切换（编辑/预览） | 编辑是 textarea，预览是极简 Markdown 渲染 |
| 生成故事版按钮 | 异步 → 轮询直到 `tasks.storyboard_generate.status = succeeded` |
| 保存确认按钮 | 校验后 `PUT /storyboard`，触发后端 `sync_storyboard_state` |

电影语言保存后，会**重新同步**所有分镜的镜头契约默认值；如果分镜已有人工改过镜头设置，不会被覆盖。

### 7.3 资产 Tab

每个资产卡片包含：

| 元素 | 行为 |
|------|------|
| 图片（点击放大） | 调 `onPreview` → 弹 `ImageModal` |
| 缩放提示 + 加载遮罩 | 生成中显示 spinner |
| **替换按钮**（右上角） | 弹菜单：上传 / 从资产库选 |
| **历史版本下拉 + 恢复按钮** | 调 `POST /assets/{id}/versions/{v}/activate` |
| **Prompt 编辑 + 重新生成** | 调 `POST /assets/{id}/regenerate` → 新版本入栈 |

资产按 R / L / P 三组分类卡片墙展示。

### 7.4 分镜 Tab

核心是 `ClipCard`（每镜一张）和 `TransitionCard`（每两镜之间一张）。

**ClipCard** 内容：

- 视频播放器（current version）
- 时长下拉（5–60 秒，受 5 秒步进）
- 状态条（pending / running / ready / failed / stale / needs_regenerate）
- 镜头摘要（运镜名 / 情绪 / 剧情桥标签 / 需重生成 / 长镜头段数）
- **镜头设置** 折叠面板：
  - 景别 / 主运镜 / 速度 / 角度 / 情绪目的
  - 本镜开头承接 / 本镜结尾引出
  - 技术转场
  - 长镜头勾选
  - 保存按钮
- 长镜头内部段列表
- 历史版本切换
- Prompt 编辑 + **重新生成** + **继续轮询**

**TransitionCard** 内容：

- 折叠/展开
- 镜头桥 select（剧情镜头桥库）
- 技术转场 select
- 上一镜结尾 / 下一镜开头 textarea
- **首尾帧续接参考图**（仅当技术转场=tail_frame 时显示）—— 显示上一镜尾帧缩略图，点击放大
- 保存衔接按钮

**分镜间分隔线** 上有 + 按钮 → 弹 `ShotInsertModal`（时长/旁白/画面）→ 后端 `POST /shots/insert`，自动重编号

**每张卡左上角** 有删除按钮 → 弹确认 → 后端 `DELETE /shots/{id}`，软删视频文件 + 重编号

### 7.5 资产库 Tab

分段显示：

- **图片资产**：项目缩略 + 资产编号 + 名称 + 类型 + 版本号 + 创建时间 + prompt
- **视频资产**：项目缩略 + 镜头号 + 版本号 + 创建时间 + prompt

不可编辑，只读 + 可被当前项目引用。

### 7.6 合成 Tab

- 检查所有分镜都 `ready`（无 stale / failed）才能点合并
- 调 `POST /compose` → ffmpeg concat → 写 `final/final_xxx.mp4`
- 显示成片播放器 + 路径

### 7.7 任务面板（常驻右侧）

- **任务状态列表**：所有 `tasks.*`（含 status / message / remote_task_id）
- **最近 API 请求**：从 `api_requests.jsonl` 读最近 12 条
- **项目日志**：从 `project.json.logs` 倒序展示最近 120 条

---

## 8. 后端 API 完整列表

### 8.1 项目

| 方法 | 路径 | 用途 |
|------|------|------|
| GET | `/api/projects` | 列出所有项目（按更新时间倒序） |
| POST | `/api/projects` | 创建项目（body: `{title, script}`） |
| GET | `/api/projects/{id}` | 获取项目详情（含 shots/assets/clips/transitions） |
| DELETE | `/api/projects/{id}` | 软删除（移到 deleted-projects） |

### 8.2 故事版

| 方法 | 路径 | 用途 |
|------|------|------|
| GET | `/api/projects/{id}/storyboard` | 读 Markdown 原文 |
| PUT | `/api/projects/{id}/storyboard` | 保存 Markdown 原文（触发 sync） |
| POST | `/api/projects/{id}/storyboard/generate` | 异步 LLM 生成 |

### 8.3 电影语言

| 方法 | 路径 | 用途 |
|------|------|------|
| GET | `/api/cinematic-presets` | 读预置库（导演/运镜/镜头桥/技术转场） |
| PUT | `/api/projects/{id}/cinematic-options` | 保存项目级电影语言 |
| PUT | `/api/projects/{id}/shots/{shot_id}/cinematic` | 保存单镜镜头设置 |
| PUT | `/api/projects/{id}/transitions/{from}/{to}` | 保存相邻分镜的剧情桥 + 技术转场 |

### 8.4 资产

| 方法 | 路径 | 用途 |
|------|------|------|
| GET | `/api/asset-library` | 跨项目资产聚合 |
| POST | `/api/projects/{id}/assets/generate` | 全部资产异步生成 |
| POST | `/api/projects/{id}/assets/{aid}/regenerate` | 单资产用新 prompt 重生成 |
| POST | `/api/projects/{id}/assets/{aid}/replace-from-library` | 从资产库选图替换 |
| POST | `/api/projects/{id}/assets/{aid}/upload-replacement` | 上传本地图片替换 |
| POST | `/api/projects/{id}/assets/{aid}/versions/{v}/activate` | 切回历史版本 |

### 8.5 分镜

| 方法 | 路径 | 用途 |
|------|------|------|
| POST | `/api/projects/{id}/clips/generate` | 全部分镜异步生成 |
| POST | `/api/projects/{id}/clips/{shot_id}/regenerate` | 单镜重生成（带新 prompt） |
| POST | `/api/projects/{id}/clips/{shot_id}/poll` | 继续轮询远端已存在的 task_id |
| POST | `/api/projects/{id}/clips/{shot_id}/versions/{v}/activate` | 切回历史视频版本 |
| POST | `/api/projects/{id}/shots/insert` | 在指定分镜后插入新镜（自动重编号） |
| DELETE | `/api/projects/{id}/shots/{shot_id}` | 删除分镜（软删视频 + 重编号） |
| PUT | `/api/projects/{id}/shots/{shot_id}` | 改时长 |

### 8.6 合成

| 方法 | 路径 | 用途 |
|------|------|------|
| POST | `/api/projects/{id}/compose` | 合并成片（ffmpeg concat） |

### 8.7 媒体 & 调试

| 方法 | 路径 | 用途 |
|------|------|------|
| GET | `/api/projects/{id}/api-requests` | 读 API 请求日志（`api_requests.jsonl`） |
| GET | `/media/{file_path:path}` | 返回本地文件（防越权：必须落在 ROOT 下） |

---

## 9. 预置库详情

### 9.1 导演语言卡（5 个）

`warm_story` 温情生活 / `pressure_suspense` 压迫悬疑 / `epic_blocking` 史诗调度 / `comic_timing` 喜剧节奏 / `poetic_empty` 诗意留白

### 9.2 运镜库（8 个）

`locked` 固定 / `slow_push` 缓慢推近 / `slow_pull` 缓慢拉远 / `pan` 横摇 / `tracking` 跟拍 / `high_angle` 俯拍 / `low_angle` 仰拍 / `orbit` 环绕

### 9.3 剧情镜头桥（7 个）

`none` 无 / `hand_cover` 手遮镜头 / `ground_tilt` 地面承接 / `prop_match` 道具特写 / `eyeline` 视线承接 / `action_match` 动作接动作 / `sound_lead` 声音先行

### 9.4 技术转场（4 个）

`cut` 直接切 / `short_fade` 极短淡入淡出 / `cross_dissolve` 交叉溶解 / `tail_frame` 首尾帧续接

---

## 10. 目录结构

```
d:\AIcoding\图生视频小脚本\
├── backend/
│   ├── app.py                 # FastAPI 入口，所有路由
│   └── __pycache__/
├── seedance/
│   ├── batch_i2v.py           # Seedance 视频 API 客户端（独立可 CLI）
│   ├── generate_characters.py # Seedream 生图客户端（独立可 CLI）
│   ├── storyboard_edit.py     # 故事版 Markdown 增删改
│   └── cinematic.py           # 电影语言/运镜/提示词拼接
├── config/
│   ├── storyboard_system_prompt.md  # LLM system prompt
│   └── cinematic_presets.json       # 预置库（可编辑）
├── tests/
│   └── test_cinematic.py      # 单元测试
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   └── styles.css
│   ├── index.html
│   └── package.json
├── output/
│   ├── projects/              # 正式项目
│   │   └── <项目ID>/
│   │       ├── project.json
│   │       ├── script.txt
│   │       ├── storyboard.md
│   │       ├── assets/
│   │       ├── clips/
│   │       ├── final/
│   │       ├── deleted-shots/
│   │       └── api_requests.jsonl
│   ├── deleted-projects/      # 软删除的项目
│   ├── chunwang-chihan-assets/   # 旧 CLI 跑出的素材
│   └── time-immigrant-ep1-assets/
├── docs/
│   ├── design/  plans/  导演运镜知识/
├── start.bat / _run_*.bat
├── requirements.txt
├── README-webapp.md
├── handoff-log.md
├── workUp.md
└── spec.md                    # ← 本文件
```

---

## 11. 环境配置

| 变量 | 必填 | 默认 | 用途 |
|------|------|------|------|
| `ARK_API_KEY` | ✅ | — | 火山方舟 API Key |
| `ARK_BASE_URL` | ❌ | `https://ark.cn-beijing.volces.com` | 火山方舟根地址 |
| `ARK_LLM_MODEL` | ❌ | `doubao-seed-1-6-250615` | 故事版 LLM |
| `ARK_STORYBOARD_ATTEMPTS` | ❌ | `3` | 故事版生成失败重试次数 |

ARK_API_KEY 加载顺序：进程环境变量 → Windows 用户环境变量 → 仓库根 `.env` → `seedance/.env`。

依赖（Python）：`fastapi uvicorn pydantic python-multipart`

依赖（Node）：`react@19 react-dom@19 lucide-react vite@7 @vitejs/plugin-react@5`，dev：`playwright`

外部命令：`ffmpeg` / `ffprobe`（PATH 中）

---

## 12. 关键约束与风险

| 风险 | 现象 | 缓解 |
|------|------|------|
| Seedance 单次 ≤15s | 长分镜必须拆段 | `cinematic.segment_durations` 自动拆 |
| Seedance 偶尔抽不到尾帧 | 末帧黑屏/重复帧 | 多 offset 重试（-0.08 / -0.5 / -1） |
| 网络抖动 | 任务长时间 running | 标记 stale，保留 `task_id` 可继续轮询 |
| 远端内容审核拦截 | 部分含刀兵的成语失败 | 提示词工程 + 用户手动改 prompt |
| 后端重启丢线程 | running 状态残留 | `mark_stale_tasks` 启动时清理 |
| 多人同时编辑一个项目 | 写冲突 | `threading.RLock` + 原子写 |
| `ARK_API_KEY` 未配置 | 启动报错 | 启动时立刻 raise，UI 显式提示 |
| 单进程无队列 | 极端大项目会堵 | 当前阶段不优化（单用户本地） |
| 故事版未通过校验 | 体验卡顿 | 自动重试 + 尾部补全 + 保留草稿 |
| 镜头设置/剧情桥改了视频没变 | 误以为已生效 | `mark_clips_need_regenerate` + UI 红标 |

---

## 13. 已知限制（明确不做）

- ❌ 一键全自动模式（必须有人工把关）
- ❌ 多用户登录 / 权限
- ❌ 公网部署（首版只本机）
- ❌ TTS 配音 / 字幕自动对齐（设计文档已写，代码未实现）
- ❌ 封面色卡选择 / AI 生成封面
- ❌ BGM 库与自动 ducking
- ❌ AI 辅助审核（独立模型出意见）
- ❌ 多语言 / 国际化（界面纯中文）

---

## 14. 后续可扩展点

按 ROI 排序：

1. **TTS 配音 + 字幕自动对齐**（最影响成片观感）
2. **BGM ducking + 响度归一化**（混音质量）
3. **封面设计**（流量入口）
4. **AI 辅助审核**（每阶段独立模型出意见）
5. **多项目素材库 + 一致性注入**（多参考图 / role LoRA）
6. **首尾帧模式**（除单图外，加 first+last 两图）
7. **批量并发编排**（尊重 Seedance QPS / 押金限制）
8. **成本面板**（token + 视频秒数计费）
9. **AI 生成合规水印**（硬要求，2026 新规）
10. **真·合成预览 / 草稿下载**（提前看效果）

---

## 15. 验证清单

> 改完任何东西，跑一遍这四步：

1. **后端编译**：`python -m py_compile backend\app.py seedance\cinematic.py seedance\storyboard_edit.py`
2. **单元测试**：`python -m unittest tests.test_cinematic -v`
3. **前端构建**：`cd frontend && npm run build`
4. **接口冒烟**：`python -m uvicorn backend.app:app --port 8000`，再 `curl http://127.0.0.1:8000/api/cinematic-presets` 看 200

---

文档结束。
