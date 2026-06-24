# 图生视频工作台

本地 Web 小工具：把 **剧本 → 故事版 → 参考图 → 分镜视频 → 成片** 串成一条流水线，调用火山方舟的 Seedream（生图）、Seedance（图生视频）和 Doubao（文本/视频理解）。

适合：成语故事、历史典故、短剧脚本等短视频创作。仅本机使用，请勿部署到公网。

---

## 功能概览

| 模块 | 说明 |
|------|------|
| 新建剧本 | 粘贴剧本，或输入 B站/抖音/小红书链接自动分析 |
| 故事版 | AI 生成分镜脚本，支持比例、总时长、分镜数约束 |
| 资产 | 角色(R)、场景(L)、道具(P) 参考图生成 |
| 分镜 | 图生视频，支持导演语言卡、运镜块 |
| 合成 | 拼接分镜片段为成片 |

---

## 快速开始

### 1. 环境要求

- Python 3.11+
- Node.js 18+（含 npm）
- [yt-dlp](https://github.com/yt-dlp/yt-dlp/releases)（可选，用于视频链接下载）

### 2. 安装依赖

```powershell
# Python 依赖
pip install -r requirements.txt

# 前端依赖
cd frontend
npm install
cd ..
```

### 3. 配置密钥

复制 `.env.example` 为 `.env`，填入火山方舟 API Key：

```powershell
copy .env.example .env
# 编辑 .env，填写 ARK_API_KEY=
```

### 4. 启动

**方式一（推荐）**：双击 `start.bat`，会自动开前后端并打开浏览器。

**方式二**：手动启动

```powershell
# 终端 1 - 后端（端口 8001）
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8001

# 终端 2 - 前端
cd frontend
npm run dev
```

浏览器打开：<http://127.0.0.1:5173>

---

## 目录结构

```text
├── backend/          # FastAPI 薄 API 层 + project_store + tasks
├── capabilities/     # 可组合能力（execute + verify）
├── loop/             # Loop Engine + LangGraph + Agent
│   ├── engine.py     # VERIFY + ITERATE 闭环
│   ├── graphs/       # video_to_storyboard / full_production 等
│   └── agents/       # Coordinator / Maker / Verifier
├── frontend/         # Vite + React 前端
├── seedance/         # 火山方舟底层适配
├── config/           # Prompt 与预设
├── docs/agent/       # Agent 愿景与 Loop 硬规则
├── scripts/dev/      # 本地调试脚本
├── output/           # 本地项目数据（不上传 GitHub）
├── start.bat
├── spec.md
└── tests/
```

每个项目保存在 `output/projects/<项目ID>/`，含 `script.txt`、`storyboard.md`、`assets/`、`clips/`、`final/`、`project.json`、`loop-runs/`（Loop 迭代记录）。

## Loop CLI（可选）

```powershell
python -m loop.cli list capabilities
python -m loop.cli run video_to_storyboard --project-id <项目ID>
```

详见 [docs/agent/RULES.md](docs/agent/RULES.md)。

---

## 环境变量

| 变量 | 说明 |
|------|------|
| `ARK_API_KEY` | 火山方舟 API Key（必填） |
| `ARK_LLM_MODEL` | 故事版文本模型，默认 `doubao-seed-1-6-250615` |
| `ARK_VIDEO_MODEL` | 视频理解模型，默认 `doubao-seed-2-0-pro-260215` |
| `YTDLP_COOKIES_FILE` | 抖音/小红书下载 Cookie 文件路径（可选） |

完整说明见 `.env.example`。

---

## 运行测试

```powershell
python -m pytest tests/ -q
```

---

## 注意事项

- `output/`、`image/` 为本地生成数据，体积大，已在 `.gitignore` 中排除。
- 抖音/小红书链接下载可能不稳定，可改用「上传 mp4」兜底。
- 8000 端口若被占用，本项目默认使用 **8001**。

---

## 更多文档

- [docs/产品说明.md](docs/产品说明.md) — 产品向使用说明（推荐产品经理阅读）
- [spec.md](spec.md) — 完整技术与功能说明
- [docs/dev/handoff-log.md](docs/dev/handoff-log.md) — 开发交接日志
