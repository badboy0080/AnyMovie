from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from backend.paths import ROOT


def poster_file(project_path: Path) -> Path:
    return project_path / "meta" / "poster.jpg"


def poster_source_shot_id(data: dict[str, Any]) -> str | None:
    shots = data.get("shots") or []
    if shots:
        shot_id = shots[0].get("shot_id")
        return str(shot_id) if shot_id else None
    clip_ids = sorted(data.get("clips", {}).keys())
    return str(clip_ids[0]) if clip_ids else None


def resolve_clip_video_path(data: dict[str, Any], shot_id: str) -> Path | None:
    clip = data.get("clips", {}).get(shot_id) or {}
    if clip.get("status") != "ready":
        return None
    version_num = clip.get("current_version")
    version = next((item for item in clip.get("versions", []) if item.get("version") == version_num), None)
    if not version:
        return None

    def _resolve_rel(rel_path: str | None) -> Path | None:
        if not rel_path:
            return None
        target = (ROOT / rel_path).resolve()
        if not str(target).startswith(str(ROOT.resolve())) or not target.is_file():
            return None
        return target

    direct = _resolve_rel(version.get("path"))
    if direct:
        return direct
    for segment in version.get("segments") or clip.get("segments") or []:
        resolved = _resolve_rel(segment.get("path"))
        if resolved:
            return resolved
    return None


def extract_first_frame(video_path: Path, image_path: Path) -> None:
    image_path.parent.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    for seek in ("0.04", "0", "0.12"):
        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            seek,
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(image_path),
        ]
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if result.returncode == 0 and image_path.is_file() and image_path.stat().st_size > 0:
            return
        errors.append(result.stderr[-800:] or f"seek {seek} 未生成首帧")
    raise RuntimeError(errors[-1] if errors else "抽取首帧失败")


def _rel(path: Path) -> str:
    return str(path.resolve().relative_to(ROOT.resolve())).replace("\\", "/")


def maybe_refresh_poster(project_path: Path, data: dict[str, Any], *, persist: bool = False) -> str | None:
    """从首镜分镜视频截取第一帧作为项目封面。返回相对路径。"""
    shot_id = poster_source_shot_id(data)
    if not shot_id:
        return data.get("poster_path") or None

    video_path = resolve_clip_video_path(data, shot_id)
    cached = data.get("poster_path") or ""
    poster_path = poster_file(project_path)
    source_key = _rel(video_path) if video_path else ""

    if not video_path:
        if cached and (ROOT / cached).is_file():
            return cached
        return None

    if poster_path.is_file():
        same_source = data.get("poster_source") == source_key
        if same_source and poster_path.stat().st_mtime >= video_path.stat().st_mtime:
            if not cached:
                data["poster_path"] = _rel(poster_path)
                data["poster_source"] = source_key
            return data.get("poster_path")

    try:
        extract_first_frame(video_path, poster_path)
    except RuntimeError:
        if cached and (ROOT / cached).is_file():
            return cached
        return None

    rel_poster = _rel(poster_path)
    data["poster_path"] = rel_poster
    data["poster_source"] = source_key
    if persist:
        from backend.project_store import write_project

        write_project(project_path, data)
    return rel_poster
