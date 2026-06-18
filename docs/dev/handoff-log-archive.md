# 交接日志归档

### 2026-06-11 · 修复资产库 key 警告与故事版素材清单漏生成

- **用户问题**：
  - React 报 `Encountered two children with the same key, 煮豆燃箕4-225eb2`
  - 故事版生成失败：缺少 `## 参考素材清单`、`### 角色/场景/道具/BGM`
- **根因**：
  - `_insert-test-temp`、`_delete-test-temp` 测试项目的 `project.json` id 与正式项目重复
  - 故事版素材清单位于文末，模型长输出时容易漏尾；system prompt 里还存在素材清单顺序矛盾句
- **已完成**：
  - `backend/app.py`：项目列表和资产库跳过 `_` 开头目录；新增故事版尾部补全逻辑
  - `frontend/src/App.jsx`：项目列表 key 改为 `id + index`
  - `config/storyboard_system_prompt.md`：修正素材清单顺序要求，缩短角色描述建议长度
- **验证**：`python -m py_compile backend\app.py` 通过；`npm run build` 通过；`/api/projects` 返回 5 个项目且无重复 id；8000 后端已重启

### 2026-06-11 · 全局资产库与素材替换

- **用户目标**：侧边栏新增资产库；生成的角色、道具、场景、视频进入资产库；资产卡片可上传或从资产库选图替换，后续图生视频使用替换图。
- **已完成**：
  - `backend/app.py`：新增 `GET /api/asset-library`、`POST /assets/{asset_id}/replace-from-library`、`POST /assets/{asset_id}/upload-replacement`
  - `frontend/src/App.jsx`：新增资产库页、资产卡片替换菜单、资产库图片选择弹窗
  - `frontend/src/styles.css`：新增资产库网格、替换菜单、选择弹窗样式
  - `requirements.txt`：新增 `python-multipart`
- **验证**：
  - `python -m py_compile backend\app.py` 通过
  - `npm run build` 通过
  - 后端接口测试：资产库返回 64 张图片、17 个视频；从库替换和上传替换均通过，测试产生的单个文件已清理且 `project.json` 已还原
  - 页面验证：资产库入口可打开；资产生成页 9 张卡片均有替换按钮；弹窗显示 64 张图片，点击图片后确认按钮可用且只高亮 1 张
- **注意**：已重启 8000 后端到新代码；5173 前端沿用原有开发服务。

## 2026-06-10 及更早旧记录摘要

### 2026-06-11 · 快速启动 bat

- **用户目标**：一键启动前后端
- **已完成**：新增 `启动工作台.bat`（自动 npm install、开两个窗口、打开浏览器）
- **用法**：双击 `启动工作台.bat`

### 2026-06-11 · 洛阳纸贵故事版生成失败排查与修复

- **用户问题**：洛阳纸贵项目故事版生成 failed，报缺少场景/道具/BGM、台词格式等
- **根因**：校验过严、输出过长、素材清单未完整输出
- **已完成**：放宽台词校验；重试 3 次；失败保留草稿到 storyboard.md；system prompt 限制角色/场景数量与台词格式
- **待办**：重启后端后对洛阳纸贵再点「生成故事版」

### 2026-06-10 · 故事版角色三视图提示词规则

- **用户目标**：在 `config/storyboard_system_prompt.md` 中规定人物角色生图的三视图规范
- **已完成**：更新第 8、9 条——主视觉区/补充信息区/局部细节区/比例照/白底/跟随用户风格
- **待办**：重新生成故事版后，新角色描述才会按新规则输出

### 2026-06-10 · API 网络 SSL 错误自动重试

- **用户问题**：`SSL: UNEXPECTED_EOF_WHILE_READING` 网络错误
- **已完成**：`batch_i2v.urlopen_with_retry` 对 API/下载请求自动重试 4-5 次；错误提示引导使用「继续轮询」
- **待办**：若仍失败检查 VPN/代理/防火墙

### 2026-06-10 · 分镜重新生成使用卡片最新提示词

- **用户目标**：修改卡片内文案后点「重新生成」，应以最新文案作为图生视频提示词
- **已完成**：`resolve_visual_prompt` 优先使用卡片传入/已保存的画面描述；`generate_clip_version` 保存卡片文案；`ClipCard` 轮询刷新时不再覆盖用户未提交编辑
- **验证**：`py_compile` 通过

### 2026-06-10 · 分镜页删除分镜功能

- **用户目标**：分镜卡片右上角垃圾桶，二次确认后删除分镜
- **已完成**：`seedance/storyboard_edit.py` 增加删除与重编号；`backend/app.py` 增加 `DELETE /shots/{shot_id}`；前端增加删除按钮和确认弹窗
- **验证**：集成测试删除 S2 成功；删至只剩 1 镜时返回 400

### 2026-06-10 · 分镜页插入分镜功能

- **用户目标**：分镜与分镜之间加 + 按钮，手动插入分镜并自动重编号
- **已完成**：`seedance/storyboard_edit.py` 增加插入、重编号、更新元数据；后端增加 `POST /shots/insert`；前端增加插入按钮和弹窗
- **验证**：`py_compile` 通过；集成测试在临时项目副本插入成功

### 2026-06-10 · 保存分镜插入功能实施计划

- **用户目标**：把「分镜间 + 按钮插入分镜」计划存成 md 文档
- **已完成**：写入 `docs/plans/分镜间插入按钮-实施计划.md`
- **待办**：用户确认后可按文档开始开发
### 2026-06-11 · 修复启动 bat 编码问题

- **用户问题**：双击 bat 报 `'vicorn'/'tart'/'ho.'` 等乱码命令错误
- **根因**：UTF-8 中文 + LF 换行，Windows CMD 解析异常
- **已完成**：改为 ASCII 主脚本 `start.bat` + `_run_backend.bat` / `_run_frontend.bat`；CRLF 换行；`启动工作台.bat` 转调 `start.bat`
- **用法**：双击 `start.bat` 或 `启动工作台.bat`
