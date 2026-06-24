import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from capabilities.storyboard import (
    StoryboardFromVideoAnalysisCapability,
    looks_like_storyboard,
    validate_generated_storyboard,
)

MINIMAL_STORYBOARD = """# 测试 · 完整分镜表

- **比例**：16:9 横屏
- **风格**：测试
- **总时长**：约 15 秒
- **分镜数**：1 镜
- **故事线**：测试

## 分镜明细

| 镜号 | 时长 | 运镜 | 旁白（节选） |
| S1 | 15s | 固定 | 测试 |

## 各镜详情

### S1（15秒）

**旁白**：测试旁白

**画面**：<location>L1</location><role>R1</role>说：'测试台词'

## 参考素材清单

### 角色
- **R2 角色**：`assets/x/R2.jpg`
  - 可直接生图的完整描述词

### 场景
- **L1 场景**：`assets/x/L1.jpg`
  - 可直接生图的完整描述词

### 道具
- **P1 道具**：`assets/x/P1.jpg`
  - 可直接生图的完整描述词

### BGM
测试 BGM

## 使用说明
测试
"""


class LooksLikeStoryboardTests(unittest.TestCase):
    def test_detects_storyboard_structure(self):
        self.assertTrue(looks_like_storyboard(MINIMAL_STORYBOARD))

    def test_rejects_old_analysis_report(self):
        old = "## 视频概述\n\n## 分镜时间线\n\n| S1 | 0-5s | ... |"
        self.assertFalse(looks_like_storyboard(old))


class StoryboardFromVideoAnalysisTests(unittest.TestCase):
    def test_adopts_valid_analysis_without_llm(self):
        issues = validate_generated_storyboard(MINIMAL_STORYBOARD)
        self.assertEqual(issues, [])

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            project.mkdir(parents=True, exist_ok=True)
            (project / "source").mkdir()
            (project / "source" / "analysis.md").write_text(MINIMAL_STORYBOARD, encoding="utf-8")
            (project / "project.json").write_text('{"title": "测试"}', encoding="utf-8")
            from capabilities.base import ProjectContext

            ctx = ProjectContext(project_path=project, project_id="test", data={"title": "测试"})
            cap = StoryboardFromVideoAnalysisCapability()
            with patch("capabilities.storyboard.generate_storyboard_with_ark") as mock_llm:
                output = cap.execute(ctx, analysis=MINIMAL_STORYBOARD)
            mock_llm.assert_not_called()
            self.assertEqual(output, MINIMAL_STORYBOARD.strip())
            self.assertTrue((project / "storyboard.md").is_file())
            self.assertTrue((project / "script.txt").is_file())


if __name__ == "__main__":
    unittest.main()
