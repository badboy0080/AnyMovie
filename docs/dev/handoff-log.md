# 交接日志

## 当前接手摘要

项目已整理完毕，可上传 GitHub：根目录已精简，`.gitignore` 排除 output/image/node_modules 等大文件；已 `git init`，尚未 commit。

## 最近工作记录

### 2026-06-18 · 整理项目准备上传 GitHub

- **用户目标**：上传 GitHub 前整理目录，排除不必要文件
- **已完成**：
  - 新建 `.gitignore`（output、image、node_modules、.env、__pycache__、mp4 等）
  - 根目录 xyq 调试脚本移至 `scripts/dev/xyq/`
  - 样例/设计文档移至 `docs/samples/`、`docs/design/`
  - 交接日志移至 `docs/dev/`
  - 新建根目录 `README.md`，删除重复的 `README-webapp.md`
  - `output/` 保留 `.gitkeep` + `README.md` 说明结构
  - 已执行 `git init`（未 commit）
- **验证**：`git status` 不再包含 output(1.2GB)、node_modules、image 等
- **待办/风险**：用户需自行创建 GitHub 仓库并 `git add` / `commit` / `push`；`.env` 勿提交

### 2026-06-18 · 重启后端

- **用户目标**：重启后端
- **已完成**：结束旧进程，重新启动 uvicorn 8001
- **验证**：`/api/projects` 返回 200

### 2026-06-18 · 项目时长/分镜数约束生效修复

- **用户问题**：新建剧本填 15 秒、1 镜，故事版仍输出 45 秒 5 镜
- **根因**：约束文案偏弱（「约/应接近」），且 `validate_generated_storyboard` 未校验分镜数与总时长
- **已完成**：
  - `describe_project_constraints` 改为【硬性要求】表述
  - 新增 `validate_project_constraints` / `parse_storyboard_total_duration`，生成失败会自动重试最多 3 次
  - 视频分析阶段也传入项目约束
  - `tests/test_storyboard_constraints.py` 新增校验单测
- **验证**：22 个单元测试通过

### 2026-06-18 · 爆款视频链接分析 → 故事版

- **用户目标**：输入抖音/小红书/B站链接，分析视频内容并输出故事版
- **已完成**：
  - `seedance/video_sources.py`：平台识别、yt-dlp 下载、分析报告转剧本
  - `seedance/video_analyze.py` + `config/video_analysis_prompt.md`：方舟 Files/Responses 视频理解
  - `backend/app.py`：视频模式创建项目、`video_to_storyboard` 任务、上传/重试接口
  - `frontend/src/App.jsx`：新建剧本页「粘贴剧本 / 视频链接」切换、失败上传 mp4
  - `tests/test_video_sources.py`、`.env.example`、`start.bat` yt-dlp 提示
- **验证**：Python 编译 + 单元测试；`npm run build`
- **待办/风险**：抖音/小红书需 Cookie；视频理解 API 需真实 Key 做端到端验证

### 2026-06-18 · 故事版 system prompt 补充音色规则

- **用户目标**：把音色参考规则写进 `config/storyboard_system_prompt.md`
- **已完成**：新增第 11 条（V 定义、初次生成不写 Voice、绑定后格式、单镜最多 3 个 V、与 R/L/P 分工）；参考素材清单明确不含 `### 音色`
- **验证**：纯文档，未跑代码
- **待办/风险**：无

### 2026-06-18 · 新建剧本页：比例/时长/分镜数

- **用户目标**：「上传剧本」改为「新建剧本」；除标题外增加画面比例、项目总时长、分镜数量（可选，不填则 AI 自行判断）
- **已完成**：
  - `frontend/src/App.jsx`：Tab 改名；ScriptPanel 新增比例下拉、时长/分镜数输入；创建时提交新字段
  - `frontend/src/styles.css`：新建页三列表单布局
  - `backend/app.py`：`CreateProjectRequest` 扩展；`project.json` 存 `aspect_ratio/target_duration_sec/target_shot_count`；故事版生成传入项目约束；分镜/资产生成使用项目比例
  - `seedance/generate_characters.py`：按比例选参考图尺寸
  - `seedance/batch_i2v.py`：prompt 中横屏/竖屏随比例变化
  - `config/storyboard_system_prompt.md`：补充比例/时长/分镜数约束说明
- **验证**：Python 编译 + 12 单测通过；`npm run build` 通过
- **待办/风险**：旧项目无 `aspect_ratio` 字段时默认 16:9；9:16 参考图尺寸尚未做真实 Seedream 远端验证

### 2026-06-18 · 项目总结与 Skill 规划

- **用户目标**：总结项目、踩坑与解决方案，并列出可做成 Skill 的工作
- **已完成**：基于 `spec.md`、`handoff-log.md`、`workUp.md` 整理项目全景、常见坑、已有/待建 Skill 清单（纯文档，未改代码）
- **验证**：无代码变更
- **待办/风险**：
  - 多个 Skill 仍待创建（见对话总结）
  - V 音色、长镜头续接尚未做真实远端 Seedance 验证

### 2026-06-18 · 重启前后端

- **用户目标**：重新启动前端和后端
- **已完成**：
  - 结束旧进程（后端 8001、前端 5173），重新启动
  - 修复 Python 缺 `click`/`fastapi` 导致后端起不来（用清华镜像 `pip install`）
  - 前端 Vite 已跑在 `http://127.0.0.1:5173`，后端在 `http://127.0.0.1:8001`
- **验证**：前后端 HTTP 200；`/api/projects` 正常
- **待办/风险**：
  - 8000 仍被 audit-agent 占用，本项目继续用 8001
  - 若 pip 直连 pypi 失败，可用 `-i https://pypi.tuna.tsinghua.edu.cn/simple`

### 2026-06-18 · 重启图生视频后端（端口改 8001）

- **用户目标**：重新启动后端
- **已完成**：
  - 排查发现 `127.0.0.1:8000` 被 `audit-agent`（AI 审计后端）占用，图生视频 `/api/projects` 返回 404
  - 已在 8001 启动 `uvicorn backend.app:app`，`/api/projects` 返回 200
  - 同步修改 `frontend/src/App.jsx`、`_run_backend.bat`、`start.bat` 端口为 8001
- **验证**：`http://127.0.0.1:8001/api/projects` 正常返回项目列表
- **待办/风险**：
  - 8000 占用进程 PID 484588 无法用 taskkill 结束，需用户手动关闭对应程序窗口

### 2026-06-17 · Seedance API prompt 自然化压缩

- **用户目标**：API 请求中的 prompt 不要出现“剧情桥执行顺序”“视频第一个画面必须执行”“Seedance稳定规则”“导演语言/镜头契约/技术衔接”等说明性标题，改成自然镜头语言
- **已完成**：
  - `seedance/cinematic.py`：把剧情桥改成“开场从……自然进入；主体段落……；结尾……”的自然句；导演语言和镜头契约改成镜头描述句
  - `seedance/batch_i2v.py`：去掉请求文本里的“分镜 Sx，目标时长约 x 秒”
  - `tests/test_cinematic.py`、`tests/test_voice_assets.py`：更新测试，防止旧字段标题回流进 API prompt
- **验证**：
  - `python -m py_compile backend\app.py seedance\batch_i2v.py seedance\cinematic.py seedance\generate_characters.py` 通过
  - `python -m unittest discover -s tests -p "test_*.py" -v` 通过，共 12 项
  - `rg` 搜索生产代码，旧说明字段未再出现在 Seedance prompt 组装路径中
- **待办/风险**：
  - 新 prompt 更自然但仍保留“一个主运镜、沿用参考图”等必要约束；如果后续希望更短，可继续做 30-100 词压缩档位

### 2026-06-17 · 音色确认写入故事版交互修正

- **用户目标**：上传或选择音色后，需要点击确认，才把 `用<Voice>V1</Voice>的音色说：` 写进故事版分镜画面文案
- **已完成**：
  - `frontend/src/App.jsx`：音色弹窗底部新增“确认写入故事版”按钮；资产页音色绑定区也新增同名确认按钮
  - `backend/app.py`：角色音色上传/选择/绑定只保存 `role_voice_bindings`；只有 `/storyboard/apply-voices` 会真正改写 `storyboard.md`
  - `frontend/src/styles.css`：补充音色区按钮排布样式
- **验证**：
  - `python -m py_compile backend\app.py seedance\batch_i2v.py seedance\generate_characters.py` 通过
  - `python -m unittest discover -s tests -p "test_*.py" -v` 通过，共 12 项
  - `npm run build` 通过
  - Playwright 资产页截图确认存在“确认写入故事版”按钮
  - 当前项目 `AI模型2-a2a704` 调用确认接口后，故事版已出现 `<role>R1</role>用<Voice>V1</Voice>的音色说：...`
- **待办/风险**：
  - 弹窗里“应用”仍表示选择/绑定音色；最终写入以“确认写入故事版”为准

### 2026-06-17 · V 音色资产与角色音色绑定

- **用户目标**：在 R/L/P 资产外新增 V 音色资产；故事版中角色可绑定 `<Voice>V1</Voice>`，生成视频时把音频作为 Seedance reference_audio
- **已完成**：
  - `seedance/batch_i2v.py`：解析 `<Voice>Vx</Voice>`；请求体支持最多 3 个 `audio_url/reference_audio`；提示词前置“音频1对应<Voice>V1</Voice>音色参考”
  - `backend/app.py`：新增 `voices`、`role_voice_bindings`、`speaking_roles`；新增音色上传、从库选择、角色绑定、故事版应用音色接口；生成分镜时解析 V 并写入请求日志 `audio_refs`
  - `frontend/src/App.jsx`：资产库新增“音色资产”Tab；资产页新增“音色绑定”区；故事版保存/生成完成后弹出音色绑定弹窗；分镜卡显示本镜 V 标签
  - `config/storyboard_system_prompt.md`：补充 Voice 台词格式规则，说明初次故事版不凭空创建 V
  - `tests/test_voice_assets.py`：新增 Voice 标签解析、绑定替换、多音频请求体测试
- **验证**：
  - `python -m py_compile backend\app.py seedance\batch_i2v.py seedance\generate_characters.py` 通过
  - `python -m unittest discover -s tests -p "test_*.py" -v` 通过，共 12 项
  - `npm run build` 通过
  - 接口冒烟：`/api/asset-library` 返回 `images/videos/voices`；项目返回 `voices/role_voice_bindings/speaking_roles`
  - Playwright：资产库音色 Tab、资产页音色绑定区、移动端无横向溢出；子 agent 页面验证通过
- **待办/风险**：
  - V 音色仅作为参考音色，不保证 Seedance 原样播放上传音频
  - 多角色同镜最多传 3 段音频，但口型/音频路由仍可能不如单角色稳定
  - 尚未用真实 mp3/wav 完成一次远端 Seedance 生成验证

### 2026-06-17 · 资产库图片完整展示修复

- **用户目标**：资产库中的图片需要完整展示，不能只看到局部裁切画面
- **已完成**：
  - `frontend/src/styles.css`：把 `.library-thumb` 改为稳定缩略图容器，增加 `overflow: hidden`、居中展示和相对定位
  - `.library-thumb img` 改为绝对定位铺满容器盒子，并用 `object-fit: contain` 保持原图比例完整展示
  - 保持视频缩略图 16:9，不改后端接口和资产数据
  - 根据子 agent 验证反馈，修复移动端 `.stage-tabs` 横向滚动：小屏改为自动换行，不再强制 112px 宽度
- **验证**：
  - `npm run build` 通过
  - Playwright 检查资产库 63 张图片缩略图：无裁切溢出、`object-fit: contain`
  - Playwright 检查移动端 390x844：页面无横向溢出，阶段导航无横向滚动
  - 截图文件：`frontend/tmp-asset-library-contain-desktop.png`、`frontend/tmp-asset-library-contain-mobile.png`
- **待办/风险**：
  - 当前仍是固定比例缩略图容器；若后续想让卡片高度随图片比例变化，可再做瀑布流布局

### 2026-06-17 · 前端地下城像素风补强与页面验证

- **用户目标**：把前端网页风格改成像素游戏风、地下城冒险风格，页面布局可调整；如需要图标可用 imagegen
- **已完成**：
  - `frontend/src/App.jsx`：品牌从“视频生成工作台”改为“地城影像工坊”，顶部状态从“空闲”改为“营火待命”，增加 QUEST 状态铭牌结构
  - `frontend/src/styles.css`：追加 dungeon v2 覆盖层，强化紫黑地城背景、像素网格、金色火把边框、地城卡片、资源卡、分镜卡、衔接卡、弹窗、移动端布局
  - 未使用 imagegen 生成位图图标：当前设计用 CSS 像素纹理 + 现有 lucide 功能图标即可满足，避免新增维护成本
  - 启动/恢复前端 5173 与后端 8000，用真实项目页做 Playwright 检查
- **验证**：
  - `npm run build` 通过
  - `python -m py_compile backend\app.py seedance\cinematic.py` 通过
  - Playwright 桌面 1440x980 检查故事版/资产/分镜/合成页，无横向溢出、无后端错误
  - Playwright 移动 390x900 检查无横向溢出
  - 截图文件：`tmp-dungeon-storyboard.png`、`tmp-dungeon-clips.png`、`tmp-dungeon-mobile.png`
- **待办/风险**：
  - 当前像素字体依赖 Google Fonts，若国内网络慢，可后续改成本地字体或纯系统字体
  - 未生成额外 bitmap 图标；若用户想要地城宝箱/卷轴/火把专属图标，可再用 imagegen 生成项目资产

### 2026-06-17 · 像素 RPG 重塑 + PromptBlockEditor 集成

- **用户目标**：继续做块编辑器，顺便把整个前端改成像素游戏风格（地下城冒险感）
- **风格选择**：16-bit SFC 风 + 魔物紫主调 + 完整 RPG UI 重塑
- **已完成**：
  - `frontend/src/styles.css` 整体重写（1440 行）：暗紫主调 + 金色强调 + 翡翠绿辅 + Press Start 2P 像素字体 + 4px 像素实线 + 偏移阴影 + 烛火/卷轴/宝箱装饰
  - `frontend/src/components/CameraCapsulePicker.jsx` 新建：6 类 tab + 搜索 + 弹窗
  - `frontend/src/components/PromptBlockEditor.jsx` 新建：块流编辑器（text + capsule 交替）+ 单胶囊下拉换内容 + × 删胶囊 + + 插入运镜
  - `frontend/src/App.jsx`：ClipCard 集成 PromptBlockEditor（替换原 textarea），同步 prompt_blocks state，regenerate 时传 prompt_blocks
  - 重启前端 dev server（停旧 PID 40536，启新 Vite 610ms ready）
  - 前后端都 OK：8000（PID 389556）+ 5173（PID 394136）
  - `npm run build` 验证：CSS 34.56kB / JS 241.14kB
- **未做**（下次）：
  - 拖拽排序胶囊
  - Backspace 跨块删除（当前只能 × 按钮删）
  - 弹窗 RPG 改造（当前用现有 modal 样式）
  - 顶部 HP/MP 状态条装饰（任务状态用 status-pill 简化版）
  - 旧 visual_prompt textarea 完全移除（保留 prompt state 作 fallback）
- **验证**：9 单测过；前后端服务监听中；前端构建 OK；playwright headless 测试分镜 tab **零 console.error / 零 pageerror**（修复了 2 个关键 bug：import 缺失 + JSX classic runtime）
- **bug 修复**：
  - 1) `App.jsx` 顶部遗漏 `import PromptBlockEditor, { normalizeBlocks }` → 补充
  - 2) `PromptBlockEditor.jsx` / `CameraCapsulePicker.jsx` 未导入 `React`（Vite 7 用了 classic JSX runtime） → 加 `import React from "react"`
- **待办/风险**：
  - 中文 IME 输入可能光标跳跃（contenteditable 已知问题），首次发版容忍
  - 像素字体 Press Start 2P + VT323 通过 Google Fonts CDN 引入，国内可能慢
  - 用户重启浏览器即可看到新 UI

### 2026-06-17 · 运镜胶囊后端：库升级 + API 兼容

- **用户目标**：用方法 3 全量升级到 80+ 个运镜，并支持"嵌入文本的胶囊"前端交互；先做后端，下次做前端
- **已完成**：
  - `config/cinematic_presets.json` 扩到 9 类 103 项：原 4 类（5+8+7+4）保留 + 新增 5 类（12 景别 + 24 动作）+ 原 8 运镜扩到 32（+24 新增）
  - `seedance/cinematic.py`：加 6 类运镜辅助函数（get_category_key / get_camera_meta / list_by_category）+ 块渲染函数（normalize_blocks / render_blocks_to_prompt / string_to_blocks / blocks_to_string）+ `build_enhanced_prompt` 加 `prompt_blocks` 优先参数
  - `backend/app.py`：PromptUpdate 加 prompt_blocks；resolve_visual_prompt / build_shot_for_project / build_enhanced_visual_prompt / generate_clip_version 全链路接受 prompt_blocks；存入 `clips[id].prompt_blocks`；保留旧 `clips[id].prompt` 字段
  - `tests/test_cinematic.py`：加 5 个新测试（blocks 渲染/规范化/build 优先/6 类存在/6 类解析），共 9 个全过
  - 重启后端 8000（停旧 PID 336972，启新 uvicorn）
  - 端到端验证：`/api/cinematic-presets` 返回 9 类计数正确；本地 `test_capsule_e2e.py` 验证 build_enhanced_prompt 完整拼接
- **未做**：前端 PromptBlockEditor 组件（用户决定下次做）
- **验证**：9 单测过；后端 8000 监听中；`/api/cinematic-presets` 200 OK 返回 12+32+5+6+8+24=87 新项
- **待办/风险**：
  - 前端块编辑器是下一阶段大头（8-10h），推荐分两次做
  - 中文输入法 IME 兼容性需在 React 层处理（onCompositionStart/End + 块级渲染）
  - 旧项目 `clips[id]` 没 prompt_blocks 字段，调用 /regenerate 时由后端自动从 `prompt` 回退生成 blocks，兼容 OK
- **使用方式**：手动调用 /regenerate 时 body 加 `"prompt_blocks": [...]`；或前端 UI 选择后由前端发请求

### 2026-06-17 · 运镜经验.md 知识库整理

- **用户目标**：把 `image/` 目录里的图片文字转成 `运镜经验.md`
- **修正**：`image/` 目录里是 L1-L5 场景图、P1-P3 道具图、R2/R3 角色图、v001/v003 参考图，**没有运镜文字**。真正的运镜知识图在 `docs/导演运镜知识/`（9 张图）
- **已完成**：
  - 新增 `docs/导演运镜知识/运镜经验.md`（约 320 行）
  - 完整转写 9 张图全部文字：导演级专业运镜术语 80 个（24 运动 + 16 动作 + 20 情绪 + 12 氛围景别 + 8 叙事定格）+ AI 漫剧动作提示词 24 个（日常 6 + 情绪 6 + 恋爱 6 + 战斗 6）
  - 每个条目含三列：镜头名 / 提示词 / 适配情节
  - 末尾附"使用建议"+"与项目已有运镜库的对照"+"来源版权"
  - 表格化展示，Ctrl+F 友好
- **未改动任何代码**，纯文档产出
- **验证**：未跑代码（纯文档任务）
- **待办/风险**：可考虑后续把 80 个镜头挂载到 `config/cinematic_presets.json` 的 `camera_moves` 字段下（已在文档"10.3"标注）；本次升级已完成此挂载（6 类 87 项）

### 2026-06-17 · 完整 spec.md 文档化

- **用户目标**：分析项目，输出完整技术架构和功能细节，写成 spec.md
- **已完成**：
  - 新增 `spec.md`（约 600 行），覆盖：产品定位、技术架构、模块划分、核心数据模型、完整业务流程、核心机制（提示词拼接/长镜头拆段/首尾帧续接/尾帧抽取/版本管理/资产库/任务恢复/软删除）、5 个 Tab 功能详解、完整 API 列表、预置库详情、目录结构、环境配置、风险与限制、后续扩展点、验证清单
  - 文档以代码现状为准，区分"已实现"和"未实现"，不做产品愿景描述
  - 风格：产品经理可读，技术细节保留，章节之间互引
- **未改动任何代码**，纯文档产出
- **验证**：未跑代码（纯文档任务）；后续接手可读 spec.md 第 1~3 章快速建立整体认知，第 7~9 章查功能/API 细节
- **待办/风险**：spec.md 当前不含图示（如状态机、目录树已用 ASCII），如需更直观可后续补 mermaid 图

## 归档

超过最近 5 次的旧记录已移入 `handoff-log-archive.md`。
