from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECTS_DIR = ROOT / "output" / "projects"
DELETED_PROJECTS_DIR = ROOT / "output" / "deleted-projects"
TEMPLATE_STORYBOARD = ROOT / "scripts" / "dev" / "xyq" / "xyq_storyboard.md"
STORYBOARD_SYSTEM_PROMPT = ROOT / "config" / "storyboard_system_prompt.md"
VIDEO_ANALYSIS_PROMPT = ROOT / "config" / "video_analysis_prompt.md"
CINEMATIC_PRESETS = ROOT / "config" / "cinematic_presets.json"
DIRECTOR_KNOWLEDGE_DIR = ROOT / "config" / "director_knowledge"
DIRECTOR_PLANNER_PROMPT = ROOT / "config" / "director_planner_prompt.md"
DIRECTOR_KB_INDEX = ROOT / "output" / "director_kb" / "index.json"

CLIP_MIN_DURATION = 5
CLIP_MAX_DURATION = 15
VALID_ASPECT_RATIOS = frozenset({"9:16", "16:9", "3:4", "4:3"})
DEFAULT_ASPECT_RATIO = "16:9"
