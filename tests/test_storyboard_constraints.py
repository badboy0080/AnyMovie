import unittest

from backend.app import parse_storyboard_total_duration, validate_project_constraints


SAMPLE_ONE_SHOT = """# 测试 · 完整分镜表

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
  - 描述

### 场景
- **L1 场景**：`assets/x/L1.jpg`
  - 描述

### 道具
- **P1 道具**：`assets/x/P1.jpg`
  - 描述

### BGM
测试 BGM

## 使用说明
测试
"""


class StoryboardConstraintTests(unittest.TestCase):
    def test_parse_total_duration(self):
        self.assertEqual(parse_storyboard_total_duration(SAMPLE_ONE_SHOT), 15)

    def test_validate_one_shot_passes(self):
        data = {"target_duration_sec": 15, "target_shot_count": 1}
        issues = validate_project_constraints(SAMPLE_ONE_SHOT, data)
        self.assertEqual(issues, [])

    def test_validate_wrong_shot_count(self):
        data = {"target_duration_sec": 15, "target_shot_count": 1}
        bad = SAMPLE_ONE_SHOT + "\n### S2（5秒）\n\n**旁白**：x\n\n**画面**：<role>R1</role>说：'x'\n"
        issues = validate_project_constraints(bad, data)
        self.assertTrue(any("分镜数必须为 1 镜" in item for item in issues))

    def test_validate_wrong_total_duration(self):
        data = {"target_duration_sec": 15, "target_shot_count": 1}
        bad = SAMPLE_ONE_SHOT.replace("### S1（15秒）", "### S1（10秒）")
        bad = bad.replace("| S1 | 15s |", "| S1 | 10s |")
        issues = validate_project_constraints(bad, data)
        self.assertTrue(any("各镜时长之和必须为 15 秒" in item for item in issues))


if __name__ == "__main__":
    unittest.main()
