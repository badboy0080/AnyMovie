from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from capabilities.base import ProjectContext
from capabilities.registry import get_registry
from backend.project_store import append_log


def director_plan_enabled() -> bool:
    return os.environ.get("ARK_DIRECTOR_PLAN", "1").strip() != "0"


def run_director_plan_for_project(project_path: Path, *, run_id: str = "storyboard") -> dict[str, Any]:
    """故事版校验通过后：RAG + 导演规划 + 写入 project.json。"""
    if not director_plan_enabled():
        append_log(project_path, "导演自动规划已关闭（ARK_DIRECTOR_PLAN=0）")
        return {"skipped": True}

    from backend.project_store import read_project

    registry = get_registry()
    data = read_project(project_path)
    if not data.get("shots"):
        append_log(project_path, "跳过分镜运镜规划：尚无分镜")
        return {"skipped": True, "reason": "no_shots"}

    append_log(project_path, "开始导演 Agent 分镜运镜规划…")
    ctx = ProjectContext(project_path=project_path, project_id=data.get("id") or project_path.name, data=data)
    plan = registry.run("director.plan_shots", ctx, run_id=run_id)
    verify = registry.verify("director.verify_plan", ctx, plan)
    if not verify.passed:
        raise RuntimeError("导演规划校验失败：" + "；".join(verify.issues))
    append_log(project_path, f"导演规划完成，已写入 {len(plan.get('shots', []))} 镜镜头设置")
    return {"applied": True, "shot_count": len(plan.get("shots", []))}
