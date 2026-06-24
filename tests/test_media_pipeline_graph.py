import unittest
from pathlib import Path
from unittest.mock import patch

from capabilities.base import ProjectContext
from capabilities.media import ClipsGenerateCapability


class MediaPipelineGraphTests(unittest.TestCase):
    def test_clips_verify_accepts_ready_status(self):
        cap = ClipsGenerateCapability()
        ctx = ProjectContext(project_path=Path("dummy"), project_id="test-proj", data={})
        fake_file = Path("output/projects/test/clips/S1/v001_10s.mp4")

        with patch("backend.project_store.read_project") as read:
            read.return_value = {
                "shots": [{"shot_id": "S1"}],
                "clips": {
                    "S1": {
                        "status": "ready",
                        "current_version": 1,
                        "versions": [{"version": 1, "path": str(fake_file).replace("\\", "/")}],
                    }
                },
            }
            with patch.object(Path, "is_file", return_value=True):
                result = cap.verify(ctx, {})
                self.assertTrue(result.passed)


class AppGraphWiringTests(unittest.TestCase):
    def test_generate_assets_endpoint_uses_graph(self):
        import inspect

        import backend.app as app

        src = inspect.getsource(app.generate_assets)
        self.assertIn("generate_assets_via_graph", src)

    def test_generate_clips_endpoint_uses_graph(self):
        import inspect

        import backend.app as app

        src = inspect.getsource(app.generate_clips)
        self.assertIn("generate_clips_via_graph", src)

    def test_regenerate_clip_forwards_prompt_blocks(self):
        import inspect

        import backend.app as app

        src = inspect.getsource(app.regenerate_clip)
        self.assertIn("prompt_blocks", src)
        self.assertIn("generate_clip_version(path, shot_id, p, b)", src)

if __name__ == "__main__":
    unittest.main()
