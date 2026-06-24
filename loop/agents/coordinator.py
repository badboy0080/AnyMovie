from __future__ import annotations

from pathlib import Path
from typing import Any

from capabilities.base import ProjectContext
from capabilities.registry import get_registry


class CoordinatorAgent:
    """PLAN：选择 capability 或 graph。"""

    TOOLS = ("list_capabilities", "get_project", "run_capability", "run_graph")

    def list_capabilities(self) -> list[str]:
        return get_registry().list_ids()

    def get_project(self, project_id: str) -> dict[str, Any]:
        from backend.project_store import project_dir, read_project

        return read_project(project_dir(project_id))

    def run_capability(self, project_id: str, capability_id: str, **kwargs: Any) -> Any:
        from backend.project_store import project_dir, read_project

        path = project_dir(project_id)
        ctx = ProjectContext(project_path=path, project_id=project_id, data=read_project(path))
        return get_registry().run(capability_id, ctx, **kwargs)

    def run_graph(self, graph_id: str, project_id: str) -> dict[str, Any]:
        path = __import__("backend.project_store", fromlist=["project_dir"]).project_dir(project_id)
        if graph_id == "video_to_storyboard":
            from loop.graphs.video_to_storyboard import run_video_to_storyboard

            return dict(run_video_to_storyboard(project_id, path))
        if graph_id == "storyboard_to_assets":
            from loop.graphs.storyboard_to_assets import run_storyboard_to_assets

            return dict(run_storyboard_to_assets(project_id, path))
        if graph_id == "assets_to_clips":
            from loop.graphs.assets_to_clips import run_assets_to_clips

            return dict(run_assets_to_clips(project_id, path))
        if graph_id == "full_production":
            from loop.graphs.full_production import run_full_production

            return dict(run_full_production(project_id, path))
        raise ValueError(f"未知 graph: {graph_id}")
