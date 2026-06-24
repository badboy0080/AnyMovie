# 导演知识库目录

把导演/剪辑类书籍转为 **Markdown（.md）** 或 **纯文本（.txt）** 后放在本目录。

## 如何使用

### 方式一：网页上传（推荐）

1. 打开前端左侧 **「知识库」** 入口
2. 点击右上角 **「上传文档」**，选择 `.md` 或 `.txt` 文件
3. 上传后系统会自动重建索引，生成故事版时即可检索

### 方式二：命令行

1. 按章节拆分文件，例如 `01-景别与构图.md`、`02-剪辑转场.md`
2. 把文件放入本目录后执行：

```bash
python -m loop.cli ingest-knowledge
```

3. 强制重建索引：

```bash
python -m loop.cli ingest-knowledge --rebuild
```

## 自动入库来源

除本目录外，系统还会自动索引：

- `docs/导演运镜知识/运镜经验.md`
- `config/cinematic_presets.json`

本目录已内置 **Seedance 2.0 运镜与提示词整理**（`seedance-01` ～ `seedance-08` 共 8 份），与 `运镜经验.md` 等用户文档一起入库。

索引文件落在 `output/director_kb/index.json`，不影响已有项目数据。

## 注意事项

- 一期不支持 PDF，请先转成 md/txt
- 文件更新后需重新 ingest
- 生成故事版时会检索 Top-K 片段辅助导演规划
