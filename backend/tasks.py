from __future__ import annotations

import threading
from typing import Any, Callable

from backend.paths import PROJECTS_DIR
from backend.project_store import PROJECT_LOCK, append_log, read_project, set_task

RUNNING_TASKS: dict[str, threading.Thread] = {}


def task_key(project_id: str, task_name: str) -> str:
    return f"{project_id}:{task_name}"


def run_background(project_id: str, task_name: str, fn: Callable[[Any], None]) -> dict[str, str]:
    key = task_key(project_id, task_name)
    with PROJECT_LOCK:
        thread = RUNNING_TASKS.get(key)
        if thread and thread.is_alive():
            return {"status": "running", "message": "任务已在运行"}

        def runner() -> None:
            path = PROJECTS_DIR / project_id
            try:
                set_task(path, task_name, "running", "执行中", local_task_key=key)
                fn(path)
                data = read_project(path)
                current = data.get("tasks", {}).get(task_name, {})
                if current.get("status") == "needs_human":
                    return
                set_task(path, task_name, "succeeded", "完成")
            except Exception as exc:  # noqa: BLE001
                data = read_project(path)
                current = data.get("tasks", {}).get(task_name, {})
                if current.get("status") != "needs_human":
                    set_task(path, task_name, "failed", str(exc))
                append_log(path, f"[失败] {task_name}: {exc}")

        thread = threading.Thread(target=runner, daemon=True)
        RUNNING_TASKS[key] = thread
        thread.start()
        return {"status": "started", "message": "任务已开始"}


def mark_stale_tasks(project_id: str, path: Any, read_project: Callable, write_project: Callable) -> None:
    """Mark orphaned running tasks after backend restart."""
    from backend.project_store import project_file_lock

    changed = False
    data = read_project(path)
    for name, task in data.get("tasks", {}).items():
        if task.get("status") != "running":
            continue
        thread = RUNNING_TASKS.get(task_key(project_id, name))
        if thread and thread.is_alive():
            continue
        task["status"] = "stale"
        task["message"] = "后端已重启或任务线程已结束，状态可能中断，可重试或继续轮询远端 task_id"
        task["updated_at"] = __import__("backend.project_store", fromlist=["now"]).now()
        task["finished_at"] = task["updated_at"]
        if name.startswith("clip_"):
            shot_id = name.removeprefix("clip_")
            clip = data.setdefault("clips", {}).get(shot_id)
            if clip and clip.get("status") == "running":
                clip["status"] = "stale"
                clip["message"] = task["message"]
        if name.startswith("asset_"):
            asset_id = name.removeprefix("asset_")
            asset = data.setdefault("assets", {}).get(asset_id)
            if asset and asset.get("status") == "running":
                asset["status"] = "stale"
        changed = True
    if changed:
        write_project(path, data)
