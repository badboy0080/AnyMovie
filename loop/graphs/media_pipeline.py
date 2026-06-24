from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

from capabilities.base import ProjectContext, VerifyResult
from capabilities.registry import get_registry
from loop.engine import LoopEngine


def run_capability_loop(
    project_id: str,
    project_path: Path,
    *,
    capability_id: str,
    task_name: str,
    max_iterations: int = 2,
    running_message: str = "Loop 执行中…",
) -> dict[str, Any]:
    """EXECUTE → VERIFY → ITERATE，并写入 task / loop-runs Memory。"""
    from backend.project_store import append_log, loop_runs_dir, read_project, set_task

    run_id = uuid4().hex[:12]
    memory_path = loop_runs_dir(project_path) / f"{run_id}.md"
    set_task(
        project_path,
        task_name,
        "running",
        running_message,
        loop_run_id=run_id,
        iteration=0,
    )
    append_log(project_path, f"启动 {capability_id} Loop (run_id={run_id})")

    registry = get_registry()

    def execute_with_refresh(_hint: str | None) -> Any:
        ctx = ProjectContext(
            project_path=project_path,
            project_id=project_id,
            data=read_project(project_path),
        )
        return registry.run(capability_id, ctx)

    def verify_output(output: Any) -> VerifyResult:
        ctx = ProjectContext(
            project_path=project_path,
            project_id=project_id,
            data=read_project(project_path),
        )
        return registry.verify(capability_id, ctx, output)

    engine = LoopEngine(
        capability_id=capability_id,
        max_iterations=max_iterations,
        memory_path=memory_path,
    )
    result = engine.run_until_pass(execute_with_refresh, verify_output)

    if result.passed:
        set_task(
            project_path,
            task_name,
            "succeeded",
            f"完成（Loop {result.iterations} 轮校验通过）",
            loop_run_id=run_id,
            iteration=result.iterations,
            verify_issues=[],
        )
        append_log(project_path, f"{capability_id} 完成，Loop {result.iterations} 轮")
        return {
            "passed": True,
            "iterations": result.iterations,
            "loop_run_id": run_id,
            "output": result.output,
        }

    set_task(
        project_path,
        task_name,
        "needs_human",
        "未通过自动校验，请检查后重试或手动调整",
        loop_run_id=run_id,
        iteration=result.iterations,
        verify_issues=result.last_issues,
    )
    append_log(
        project_path,
        f"{capability_id} 未通过校验：" + "；".join(result.last_issues[:5]),
    )
    raise RuntimeError(
        "未通过自动校验：" + "；".join(result.last_issues)
    )


def run_storyboard_to_assets(project_id: str, project_path: Path) -> dict[str, Any]:
    result = run_capability_loop(
        project_id,
        project_path,
        capability_id="assets.generate",
        task_name="assets_generate",
        max_iterations=2,
        running_message="正在 Loop 生成参考图资产…",
    )
    return {"assets": result.get("output"), **result}


def run_assets_to_clips(project_id: str, project_path: Path) -> dict[str, Any]:
    result = run_capability_loop(
        project_id,
        project_path,
        capability_id="clips.generate",
        task_name="clips_generate",
        max_iterations=2,
        running_message="正在 Loop 生成分镜视频…",
    )
    return {"clips": result.get("output"), **result}
