# output 目录说明

本目录用于存放**本地生成的项目数据**，不会上传到 GitHub。

## 结构

```text
output/
  projects/<项目ID>/     # 每个视频项目的完整数据
    script.txt           # 原始剧本
    storyboard.md        # 故事版
    project.json         # 项目配置（比例、时长、导演语言卡等）
    assets/              # 角色/场景参考图
    clips/               # 分镜视频片段
    final/               # 合成成品
  deleted-projects/      # 已删除项目的备份
```

首次运行「新建剧本」后，项目会自动创建在此目录下。
