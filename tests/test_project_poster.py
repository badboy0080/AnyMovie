import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.project_poster import maybe_refresh_poster, poster_source_shot_id, resolve_clip_video_path


class ProjectPosterTests(unittest.TestCase):
    def test_poster_source_prefers_first_shot(self):
        data = {"shots": [{"shot_id": "S1"}, {"shot_id": "S2"}], "clips": {"S2": {"status": "ready"}}}
        self.assertEqual(poster_source_shot_id(data), "S1")

    def test_resolve_clip_video_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "clip.mp4"
            video.write_bytes(b"fake")
            data = {
                "clips": {
                    "S1": {
                        "status": "ready",
                        "current_version": 1,
                        "versions": [{"version": 1, "path": "clip.mp4"}],
                    }
                }
            }
            with patch("backend.project_poster.ROOT", root):
                resolved = resolve_clip_video_path(data, "S1")
            self.assertEqual(resolved, video.resolve())

    @patch("backend.project_poster.extract_first_frame")
    def test_maybe_refresh_poster_writes_meta(self, mock_extract):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project_path = root / "demo"
            project_path.mkdir()
            video = project_path / "clips" / "S1" / "v001_10s.mp4"
            video.parent.mkdir(parents=True)
            video.write_bytes(b"fake")
            rel_video = str(video.relative_to(root)).replace("\\", "/")
            data = {
                "shots": [{"shot_id": "S1"}],
                "clips": {
                    "S1": {
                        "status": "ready",
                        "current_version": 1,
                        "versions": [{"version": 1, "path": rel_video}],
                    }
                },
            }
            with patch("backend.project_poster.ROOT", root):
                rel_poster = maybe_refresh_poster(project_path, data, persist=False)
            self.assertTrue(rel_poster)
            mock_extract.assert_called_once()
            self.assertEqual(data.get("poster_source"), rel_video)


if __name__ == "__main__":
    unittest.main()
