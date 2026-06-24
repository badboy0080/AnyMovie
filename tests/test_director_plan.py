import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.director_apply import apply_director_plan, verify_director_plan
from backend.paths import ROOT
from backend.project_store import read_project, write_project
from seedance import cinematic


SAMPLE_PLAN = {
    "director_language_id": "pressure_suspense",
    "shots": [
        {
            "shot_id": "S1",
            "camera_contract": {
                "framing": "中景 Medium Shot",
                "move_id": "handheld",
                "speed": "极快",
                "angle": "平视",
                "emotion": "烘托紧张",
            },
            "continuity_in": "",
            "continuity_out": "机甲特写",
            "technical_transition_id": "cut",
            "prompt_blocks": [{"type": "text", "text": "警报响起，机甲启动。<location>L1</location>"}],
            "reasoning": "危机场景选手持+极快，知识库匹配冲突现场",
        },
        {
            "shot_id": "S2",
            "camera_contract": {
                "framing": "特写 Close-up",
                "move_id": "slow_push",
                "speed": "缓慢",
                "angle": "平视",
                "emotion": "制造压迫感",
            },
            "continuity_in": "从机甲特写拉远",
            "continuity_out": "",
            "technical_transition_id": "cut",
            "prompt_blocks": [{"type": "text", "text": "驾驶员眼神坚定。"}],
            "reasoning": "情绪递进用缓慢推近",
        },
    ],
    "transitions": {
        "S1->S2": {
            "bridge_id": "prop_match",
            "continuity_out": "推近机甲驾驶舱面板特写",
            "continuity_in": "从面板特写拉远到驾驶员",
        }
    },
}


class DirectorPlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_path = Path(self.temp_dir.name) / "demo-project"
        self.project_path.mkdir(parents=True)
        data = {
            "id": "demo-project",
            "title": "机甲测试",
            "cinematic_options": {"director_language_id": "warm_story"},
            "shots": [
                {"shot_id": "S1", "duration_sec": 10, "prompt": "警报响起", "ref_ids": []},
                {"shot_id": "S2", "duration_sec": 10, "prompt": "驾驶员特写", "ref_ids": []},
            ],
            "clips": {},
            "transitions": {},
        }
        write_project(self.project_path, data)
        (self.project_path / "storyboard.md").write_text("# storyboard", encoding="utf-8")
        (self.project_path / "script.txt").write_text("机甲危机剧本", encoding="utf-8")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_verify_accepts_valid_plan(self):
        data = read_project(self.project_path)
        presets = cinematic.load_presets(ROOT)
        issues = verify_director_plan(SAMPLE_PLAN, data, presets)
        self.assertEqual(issues, [])

    def test_apply_writes_shots_clips_transitions(self):
        apply_director_plan(self.project_path, SAMPLE_PLAN)
        data = read_project(self.project_path)
        s1 = data["shots"][0]
        self.assertEqual(s1["camera_contract"]["move_id"], "handheld")
        self.assertEqual(s1["camera_contract"]["speed"], "极快")
        self.assertEqual(s1.get("director_notes"), SAMPLE_PLAN["shots"][0]["reasoning"])
        self.assertIn("prompt_blocks", data["clips"]["S1"])
        self.assertIn("S1->S2", data["transitions"])
        self.assertEqual(data["cinematic_options"]["director_language_id"], "pressure_suspense")

    @patch("capabilities.director.plan_shots_with_ark")
    def test_capability_apply_via_registry(self, mock_plan):
        mock_plan.return_value = SAMPLE_PLAN
        from capabilities.base import ProjectContext
        from capabilities.registry import get_registry

        ctx = ProjectContext(project_path=self.project_path, project_id="demo-project")
        registry = get_registry()
        plan = registry.run("director.plan_shots", ctx)
        self.assertEqual(plan["shots"][0]["shot_id"], "S1")
        data = read_project(self.project_path)
        self.assertEqual(data["clips"]["S1"]["prompt"], "警报响起，机甲启动。<location>L1</location>")


if __name__ == "__main__":
    unittest.main()
