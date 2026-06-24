import unittest

from seedance import cinematic


class CinematicTests(unittest.TestCase):
    def test_segment_durations_split_long_shot(self):
        self.assertEqual(cinematic.segment_durations(30), [15, 15])
        self.assertEqual(cinematic.segment_durations(32), [15, 15, 2])
        self.assertEqual(cinematic.segment_durations(12), [12])

    def test_enhanced_prompt_contains_camera_and_continuity(self):
        data = {
            "cinematic_options": {
                "director_language_id": "pressure_suspense",
                "default_camera_move_id": "slow_push",
                "default_technical_transition_id": "cut",
            }
        }
        shot = {
            "shot_id": "S1",
            "duration_sec": 10,
            "prompt": "曹植站在殿中。<location>L1</location><role>R3</role>说：'臣弟惶恐。'",
            "camera_contract": {
                "framing": "近景",
                "move_id": "slow_push",
                "speed": "缓慢",
                "angle": "低角度",
                "emotion": "制造压迫感",
            },
            "continuity_in": "镜头从地面缓慢上移。",
            "continuity_out": "镜头推近计时香特写。",
        }

        prompt = cinematic.build_enhanced_prompt(
            shot["prompt"],
            data=data,
            shot=shot,
            presets=cinematic.DEFAULT_PRESETS,
        )

        self.assertIn("一个主运镜", prompt)
        self.assertIn("压迫悬疑", prompt)
        self.assertIn("开场从镜头从地面缓慢上移自然进入", prompt)
        self.assertIn("结尾用最后约2秒完成镜头推近计时香特写", prompt)
        self.assertNotIn("承接上一镜：", prompt)
        self.assertNotIn("镜头契约：", prompt)

    def test_segment_prompt_marks_tail_frame_continuation(self):
        prompt = cinematic.build_segment_prompt("基础提示", segment_index=2, segment_count=3)

        self.assertIn("长镜头内部片段 2/3", prompt)
        self.assertIn("上一段尾帧", prompt)
        self.assertIn("原角色和场景图", prompt)

    def test_story_bridge_is_promoted_to_visible_shot_order(self):
        data = {"cinematic_options": {}}
        shot = {
            "shot_id": "S2",
            "duration_sec": 10,
            "prompt": "角色停下毛笔，看向窗外。",
            "continuity_in": "下一镜开头从遮住镜头的手掌背后拉远，重新露出人物和场景。",
            "continuity_out": "本镜结尾角色看向画外，镜头停在他的视线方向。",
        }

        prompt = cinematic.build_enhanced_prompt(
            shot["prompt"],
            data=data,
            shot=shot,
            presets=cinematic.DEFAULT_PRESETS,
        )

        self.assertLess(prompt.find("开场从"), prompt.find("角色停下毛笔"))
        self.assertIn("开场从本镜开头从遮住镜头的手掌背后拉远", prompt)
        self.assertIn("结尾用最后约2秒完成本镜结尾角色看向画外", prompt)
        self.assertNotIn("剧情桥执行顺序", prompt)
        self.assertNotIn("视频第一个画面必须执行", prompt)
        self.assertNotIn("不要把剧情桥当成文字说明", prompt)

    def test_blocks_render_includes_camera_name_and_prompt(self):
        """验证块渲染：text 块原样输出，capsule 块展开为"镜头名 + 提示词"。"""
        blocks = [
            {"type": "text", "text": "曹植站在殿中，"},
            {"type": "capsule", "category": "framing", "id": "full_shot"},
            {"type": "text", "text": " 表情庄重"},
            {"type": "capsule", "category": "move_id", "id": "slow_push"},
        ]
        rendered = cinematic.render_blocks_to_prompt(blocks, cinematic.DEFAULT_PRESETS)
        self.assertIn("曹植站在殿中", rendered)
        self.assertIn("全景 Full Shot", rendered)
        self.assertIn("人物完整入镜", rendered)
        self.assertIn("缓慢推近", rendered)
        self.assertIn("逐步靠近主体", rendered)

    def test_normalize_blocks_drops_invalid_entries(self):
        """验证块规范化：丢掉非法 type、缺字段、空 text。"""
        raw = [
            {"type": "text", "text": "你好"},
            {"type": "unknown", "foo": "bar"},
            {"type": "text", "text": ""},
            {"type": "capsule", "category": "framing", "id": "close_up"},
            {"type": "capsule", "category": "framing"},
            {"type": "capsule", "category": "bad", "id": "x"},
            "not a dict",
        ]
        normalized = cinematic.normalize_blocks(raw)
        self.assertEqual(len(normalized), 2)
        self.assertEqual(normalized[0], {"type": "text", "text": "你好"})
        self.assertEqual(normalized[1], {"type": "capsule", "category": "framing", "id": "close_up"})

    def test_build_enhanced_prompt_uses_prompt_blocks_over_visual_prompt(self):
        """验证 build_enhanced_prompt 在提供 prompt_blocks 时优先使用 blocks。"""
        shot = {"shot_id": "S1", "duration_sec": 10, "prompt": "原始 string 视觉化文本"}
        blocks = [
            {"type": "text", "text": "块渲染的视觉化文本"},
            {"type": "capsule", "category": "framing", "id": "close_up"},
        ]
        prompt = cinematic.build_enhanced_prompt(
            shot["prompt"],
            data={"cinematic_options": {}},
            shot=shot,
            presets=cinematic.DEFAULT_PRESETS,
            prompt_blocks=blocks,
        )
        self.assertIn("块渲染的视觉化文本", prompt)
        self.assertIn("特写 Close-up", prompt)
        self.assertNotIn("原始 string 视觉化文本", prompt)

    def test_presets_have_all_six_camera_categories(self):
        """验证 cinematic_presets 包含 6 类运镜。"""
        for key in ("framings", "camera_moves", "camera_speeds", "camera_angles", "camera_emotions", "camera_actions"):
            self.assertIn(key, cinematic.DEFAULT_PRESETS)
            self.assertGreaterEqual(len(cinematic.DEFAULT_PRESETS[key]), 5)

    def test_get_camera_meta_resolves_all_categories(self):
        """验证 get_camera_meta 能从 6 类任一分类正确取数据。"""
        presets = cinematic.DEFAULT_PRESETS
        cases = [
            ("framing", "full_shot", "全景 Full Shot"),
            ("move_id", "slow_push", "缓慢推近"),
            ("speed", "fast", "快速"),
            ("angle", "low", "仰拍"),
            ("emotion", "lyrical", "抒情诗意"),
            ("action", "act_kneel", "跪地"),
        ]
        for category, item_id, expect_name in cases:
            meta = cinematic.get_camera_meta(category, item_id, presets)
            self.assertEqual(meta.get("name"), expect_name, f"category={category} id={item_id}")


    def test_enhanced_prompt_skips_angle_when_move_implies_angle(self):
        data = {"cinematic_options": {"director_language_id": "warm_story"}}
        shot = {
            "shot_id": "S1",
            "duration_sec": 10,
            "prompt": "英雄登场。",
            "camera_contract": {
                "framing": "中景",
                "move_id": "low_angle_move",
                "speed": "缓慢",
                "angle": "平视",
                "emotion": "服务剧情情绪变化",
            },
        }
        prompt = cinematic.build_enhanced_prompt(
            shot["prompt"],
            data=data,
            shot=shot,
            presets=cinematic.DEFAULT_PRESETS,
        )
        self.assertIn("仰拍视角", prompt)
        self.assertNotIn("平视视角", prompt)
        self.assertNotIn("镜头服务于服务", prompt)


if __name__ == "__main__":
    unittest.main()
