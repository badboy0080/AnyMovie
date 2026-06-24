import tempfile
import unittest
from pathlib import Path

from backend.app import apply_voice_bindings_to_text
from seedance import batch_i2v


class VoiceAssetTests(unittest.TestCase):
    def test_parse_voice_tags_without_polluting_image_refs(self):
        content = """
### S1（10秒）

**旁白**：测试

**画面**：<location>L1</location><role>R1</role>用<Voice>V1</Voice>的音色说：'你好'，<role>R2</role>用<Voice>V2</Voice>的音色说：'收到'。
"""
        with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8", delete=False) as temp:
            temp.write(content)
            temp_path = Path(temp.name)
        try:
            shot = batch_i2v.parse_storyboard_md(temp_path)[0]
        finally:
            temp_path.unlink(missing_ok=True)

        self.assertEqual(shot.ref_ids, ["L1", "R2"])
        self.assertEqual(shot.voice_ids, ["V1", "V2"])

    def test_apply_voice_binding_inserts_and_replaces_once(self):
        content = (
            "<role>R1</role>说：'旁白'。\n"
            "<role>R2</role>用<Voice>V9</Voice>的音色说：'旧音色'。"
        )
        updated = apply_voice_bindings_to_text(content, {"R1": "V1", "R2": "V2"})

        self.assertIn("<role>R1</role>用<Voice>V1</Voice>的音色说：'旁白'", updated)
        self.assertIn("<role>R2</role>用<Voice>V2</Voice>的音色说：'旧音色'", updated)
        self.assertNotIn("V9", updated)
        self.assertEqual(updated.count("<Voice>V2</Voice>"), 1)

    def test_parse_loose_ref_tags_with_descriptive_names(self):
        content = """
### S1（5秒）

**旁白**：测试

**画面**：航拍<location>L1机甲冲突区与核心光柱</location>，台上有<product>P1巨型机甲</product>，<role>R1</role>说：'台词'
"""
        with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8", delete=False) as temp:
            temp.write(content)
            temp_path = Path(temp.name)
        try:
            shot = batch_i2v.parse_storyboard_md(temp_path)[0]
        finally:
            temp_path.unlink(missing_ok=True)

        self.assertEqual(shot.ref_ids, ["L1", "P1"])

    def test_build_request_body_attaches_multiple_voice_references(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            image = root / "L1.jpg"
            image.write_bytes(b"fake-image")
            audio_files = []
            for index in range(4):
                fp = root / f"V{index + 1}.mp3"
                fp.write_bytes(b"fake-audio")
                audio_files.append(fp)

            shot = batch_i2v.Shot(
                shot_id="S1",
                duration_sec=10,
                prompt="<location>L1</location><role>R1</role>用<Voice>V1</Voice>的音色说：'你好'",
                ref_ids=["L1"],
                voice_ids=["V1", "V2", "V3", "V4"],
                api_duration=10,
            )
            shot.refs = [("L1", str(image))]

            body = batch_i2v.build_request_body(
                shot,
                ratio="16:9",
                storyboard_style="2D动画",
                bgm="",
                generate_audio=True,
                watermark=False,
                audio_path=None,
                audio_refs=[(f"V{index + 1}", fp) for index, fp in enumerate(audio_files)],
            )

        audio_items = [item for item in body["content"] if item.get("type") == "audio_url"]
        self.assertEqual(len(audio_items), 3)
        self.assertIn("音频1对应<Voice>V1</Voice>音色参考", body["content"][0]["text"])
        self.assertIn("音频3对应<Voice>V3</Voice>音色参考", body["content"][0]["text"])
        self.assertNotIn("音频4对应", body["content"][0]["text"])
        self.assertNotIn("分镜S1", body["content"][0]["text"])
        self.assertNotIn("目标时长", body["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
