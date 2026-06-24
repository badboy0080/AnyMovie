from __future__ import annotations

from pathlib import Path

from loop.graphs.storyboard_to_assets import run_assets_to_clips, run_storyboard_to_assets
from loop.graphs.video_to_storyboard import run_video_to_storyboard


def run_full_production(project_id: str, project_path: Path) -> dict:
    results: dict = {}
    results["video_to_storyboard"] = dict(run_video_to_storyboard(project_id, project_path))
    results["storyboard_to_assets"] = run_storyboard_to_assets(project_id, project_path)
    results["assets_to_clips"] = run_assets_to_clips(project_id, project_path)
    from capabilities.base import ProjectContext
    from capabilities.registry import get_registry
    from backend.project_store import read_project

    ctx = ProjectContext(project_path=project_path, project_id=project_id, data=read_project(project_path))
    final_path = get_registry().run("compose.final", ctx)
    verify = get_registry().verify("compose.final", ctx, final_path)
    if not verify.passed:
        raise RuntimeError("合成未通过校验：" + "；".join(verify.issues))
    results["compose"] = {"path": str(final_path)}
    return results
