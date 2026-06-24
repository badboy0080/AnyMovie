from __future__ import annotations

from typing import Any, TypedDict


class ProjectLoopState(TypedDict, total=False):
    project_id: str
    project_path: str
    goal: str
    stage: str
    script: str
    storyboard_md: str
    source_video_url: str
    source_video_path: str
    platform: str
    analysis_md: str
    issues: list[str]
    iteration: int
    verify_passed: bool
    loop_run_id: str
    human_approved: bool
    errors: list[str]
    metadata: dict[str, Any]
