from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable

from backend.paths import PROJECTS_DIR, ROOT

PROJECT_LOCK = threading.Lock()
PROJECT_FILE_LOCKS: dict[str, threading.RLock] = {}


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def slugify(value: str) -> str:
    value = re.sub(r"[^\w\s-]", "", value, flags=re.UNICODE)
    value = re.sub(r"[\s_-]+", "-", value.strip())
    return value.lower()[:48] or "project"


def project_dir(project_id: str) -> Path:
    path = PROJECTS_DIR / project_id
    if not path.is_dir():
        raise FileNotFoundError(f"项目不存在: {project_id}")
    return path


def project_json_path(path: Path) -> Path:
    return path / "project.json"


def rel(path: Path | str) -> str:
    return str(Path(path).resolve().relative_to(ROOT.resolve())).replace("\\", "/")


def project_file_lock(path: Path) -> threading.RLock:
    key = str(path.resolve())
    with PROJECT_LOCK:
        lock = PROJECT_FILE_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            PROJECT_FILE_LOCKS[key] = lock
        return lock


def read_project(path: Path) -> dict[str, Any]:
    with project_file_lock(path):
        return json.loads(project_json_path(path).read_text(encoding="utf-8-sig"))


def write_project(path: Path, data: dict[str, Any]) -> None:
    with project_file_lock(path):
        data["updated_at"] = now()
        target = project_json_path(path)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(target)


def update_project(path: Path, mutator: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
    with project_file_lock(path):
        data = json.loads(project_json_path(path).read_text(encoding="utf-8-sig"))
        mutator(data)
        data["updated_at"] = now()
        target = project_json_path(path)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(target)
        return data


def set_task(path: Path, name: str, status: str, message: str = "", **extra: Any) -> None:
    def mutate(data: dict[str, Any]) -> None:
        current = data.setdefault("tasks", {}).get(name, {})
        item = {
            **current,
            "status": status,
            "message": message,
            "updated_at": now(),
        }
        if status == "running":
            item.setdefault("started_at", now())
            item["finished_at"] = ""
            item["error"] = ""
        if status in {"succeeded", "failed", "stale", "needs_human"}:
            item["finished_at"] = now()
        if status == "failed":
            item["error"] = message
        item.update({k: v for k, v in extra.items() if v is not None})
        data.setdefault("tasks", {})[name] = item

    update_project(path, mutate)


def append_log(path: Path, message: str) -> None:
    def mutate(data: dict[str, Any]) -> None:
        logs = data.setdefault("logs", [])
        logs.append({"time": now(), "message": message})
        del logs[:-120]

    update_project(path, mutate)


def api_log_path(path: Path) -> Path:
    return path / "api_requests.jsonl"


def append_api_request(path: Path, item: dict[str, Any]) -> None:
    entry = {"time": now(), **item}
    with project_file_lock(path):
        with api_log_path(path).open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_api_requests(path: Path, limit: int = 40) -> list[dict[str, Any]]:
    log_path = api_log_path(path)
    if not log_path.is_file():
        return []
    with project_file_lock(path):
        lines = log_path.read_text(encoding="utf-8").splitlines()
    items: list[dict[str, Any]] = []
    for line in lines[-limit:]:
        try:
            items.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return list(reversed(items))


def loop_runs_dir(path: Path) -> Path:
    folder = path / "loop-runs"
    folder.mkdir(parents=True, exist_ok=True)
    return folder
