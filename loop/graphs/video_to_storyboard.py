from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from capabilities.base import ProjectContext
from capabilities.registry import get_registry
from loop.state import ProjectLoopState


def _ctx(state: ProjectLoopState) -> ProjectContext:
    path = Path(state["project_path"])
    from backend.project_store import read_project

    return ProjectContext(
        project_path=path,
        project_id=state["project_id"],
        data=read_project(path),
    )


def discover_node(state: ProjectLoopState) -> dict[str, Any]:
    path = Path(state["project_path"])
    from backend.project_store import read_project

    data = read_project(path)
    return {
        "stage": data.get("stage", "script"),
        "goal": state.get("goal") or "video_to_storyboard",
        "errors": [],
    }


def plan_node(state: ProjectLoopState) -> dict[str, Any]:
    steps: list[str] = []
    path = Path(state["project_path"])
    from backend.paths import ROOT
    from capabilities.video_pipeline import resolve_source_video_path
    from backend.project_store import read_project

    data = read_project(path)
    source_url = data.get("source_video_url") or ""
    video_path = resolve_source_video_path(data, ROOT)
    if source_url and not (video_path and video_path.is_file()):
        steps.append("video.download")
    if not (path / "source" / "analysis.md").is_file():
        steps.append("video.analyze")
    steps.append("storyboard.from_video_analysis")
    return {"metadata": {"planned_steps": steps}}


def download_node(state: ProjectLoopState) -> dict[str, Any]:
    registry = get_registry()
    try:
        registry.run("video.download", _ctx(state))
        return {"errors": []}
    except Exception as exc:
        return {"errors": [f"download: {exc}"]}


def analyze_node(state: ProjectLoopState) -> dict[str, Any]:
    registry = get_registry()
    try:
        text = registry.run("video.analyze", _ctx(state))
        return {"analysis_md": text, "errors": []}
    except Exception as exc:
        return {"errors": [f"analyze: {exc}"]}


def storyboard_node(state: ProjectLoopState) -> dict[str, Any]:
    registry = get_registry()
    ctx = _ctx(state)
    try:
        md = registry.run(
            "storyboard.from_video_analysis",
            ctx,
            analysis=state.get("analysis_md"),
            run_id=state.get("loop_run_id", "v2s"),
        )
        verify = registry.verify("storyboard.verify", ctx, md)
        return {
            "storyboard_md": md,
            "verify_passed": verify.passed,
            "issues": verify.issues,
            "iteration": state.get("iteration", 0) + 1,
            "errors": [] if verify.passed else [],
        }
    except Exception as exc:
        return {
            "verify_passed": False,
            "issues": [str(exc)],
            "iteration": state.get("iteration", 0) + 1,
            "errors": [f"storyboard: {exc}"],
        }


def deliver_node(state: ProjectLoopState) -> dict[str, Any]:
    path = Path(state["project_path"])
    from backend.project_store import read_project, write_project

    data = read_project(path)
    data["stage"] = "storyboard"
    write_project(path, data)
    return {"stage": "storyboard", "verify_passed": True}


def route_after_plan(state: ProjectLoopState) -> Literal["download", "analyze", "storyboard"]:
    steps = (state.get("metadata") or {}).get("planned_steps") or []
    if "video.download" in steps:
        return "download"
    if "video.analyze" in steps:
        return "analyze"
    return "storyboard"


def route_after_download(state: ProjectLoopState) -> Literal["analyze", "storyboard", "failed"]:
    if state.get("errors"):
        return "failed"
    steps = (state.get("metadata") or {}).get("planned_steps") or []
    if "video.analyze" in steps:
        return "analyze"
    return "storyboard"


def route_after_analyze(state: ProjectLoopState) -> Literal["storyboard", "failed"]:
    return "failed" if state.get("errors") else "storyboard"


def route_after_storyboard(state: ProjectLoopState) -> Literal["deliver", "storyboard", "hitl"]:
    if state.get("verify_passed"):
        return "deliver"
    max_iter = 3
    if state.get("iteration", 0) >= max_iter:
        return "hitl"
    return "storyboard"


def hitl_node(state: ProjectLoopState) -> dict[str, Any]:
    from backend.project_store import set_task

    path = Path(state["project_path"])
    issues = state.get("issues") or []
    set_task(
        path,
        "video_to_storyboard",
        "needs_human",
        "故事版未通过自动校验，请人工修改",
        verify_issues=issues,
        iteration=state.get("iteration"),
    )
    return {"human_approved": False}


def failed_node(state: ProjectLoopState) -> dict[str, Any]:
    return {"verify_passed": False}


def build_video_to_storyboard_graph(*, use_checkpointer: bool = True):
    builder = StateGraph(ProjectLoopState)
    builder.add_node("discover", discover_node)
    builder.add_node("plan", plan_node)
    builder.add_node("download", download_node)
    builder.add_node("analyze", analyze_node)
    builder.add_node("storyboard", storyboard_node)
    builder.add_node("deliver", deliver_node)
    builder.add_node("hitl", hitl_node)
    builder.add_node("failed", failed_node)

    builder.set_entry_point("discover")
    builder.add_edge("discover", "plan")
    builder.add_conditional_edges("plan", route_after_plan)
    builder.add_conditional_edges("download", route_after_download)
    builder.add_conditional_edges("analyze", route_after_analyze)
    builder.add_conditional_edges(
        "storyboard",
        route_after_storyboard,
        {"deliver": "deliver", "storyboard": "storyboard", "hitl": "hitl"},
    )
    builder.add_edge("deliver", END)
    builder.add_edge("hitl", END)
    builder.add_edge("failed", END)

    if use_checkpointer:
        return builder.compile(checkpointer=MemorySaver())
    return builder.compile()


def run_video_to_storyboard(project_id: str, project_path: Path) -> ProjectLoopState:
    """同步执行 video→storyboard 流水线（供后台任务调用）。"""
    from uuid import uuid4

    from backend.project_store import append_log, set_task
    from loop.state import ProjectLoopState

    app = build_video_to_storyboard_graph(use_checkpointer=False)
    run_id = uuid4().hex[:12]
    initial: ProjectLoopState = {
        "project_id": project_id,
        "project_path": str(project_path),
        "goal": "video_to_storyboard",
        "loop_run_id": run_id,
        "iteration": 0,
        "verify_passed": False,
        "issues": [],
        "errors": [],
    }
    set_task(project_path, "video_to_storyboard", "running", "Loop 流水线启动…", loop_run_id=run_id)
    append_log(project_path, f"启动 video_to_storyboard graph (run_id={run_id})")
    final = app.invoke(initial)
    if final.get("verify_passed") and final.get("storyboard_md"):
        append_log(project_path, "爆款视频已转为故事版")
    elif final.get("errors"):
        set_task(project_path, "video_to_storyboard", "failed", "; ".join(final["errors"]))
    return final
