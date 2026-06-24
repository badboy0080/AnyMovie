import unittest

from capabilities.storyboard_timed_format import estimate_dialogue_seconds, validate_timed_visual

SAMPLE_15S = """时长：15 秒。
[00-05 秒] 镜头 1：老手（车内/特写）。
<location>L1</location> 雨点拍打挡风玻璃。
对白提示：<role>R2</role>微微点头，轻声说：'出发。'

[05-10 秒] 镜头 2：挑战者（车内/特写）。
<role>R3</role> 紧握方向盘。
对白提示：<role>R3</role>快速、急促地对自己说：'集中注意力。'

[10-15 秒] 镜头 3：绿灯亮起（全景动作）。
<location>L1</location> 两车加速，水花飞溅。
"""


class StoryboardTimedFormatTests(unittest.TestCase):
    def test_valid_15s_segments(self):
        issues = validate_timed_visual(SAMPLE_15S, expected_duration=15, shot_id="S1")
        self.assertEqual(issues, [])

    def test_dialogue_duration_normal(self):
        self.assertAlmostEqual(estimate_dialogue_seconds("出发"), 1.0)

    def test_dialogue_duration_fast(self):
        self.assertAlmostEqual(estimate_dialogue_seconds("集中注意力", fast=True), 1.25)

    def test_missing_timed_header(self):
        issues = validate_timed_visual("只有普通描述", expected_duration=10, shot_id="S2")
        self.assertTrue(any("时长" in item for item in issues))

    def test_dialogue_too_long_for_segment(self):
        long_line = "这是一段明显超过五秒钟能说完的正常语速旁白内容需要更多时间"
        visual = f"""时长：10 秒。
[00-05 秒] 镜头 1：测试。
对白提示：<role>R1</role>说：'{long_line}'
[05-10 秒] 镜头 2：收尾。
<location>L1</location> 静止。
"""
        issues = validate_timed_visual(visual, expected_duration=10, shot_id="S3")
        self.assertTrue(any("对白约需" in item for item in issues))


if __name__ == "__main__":
    unittest.main()
