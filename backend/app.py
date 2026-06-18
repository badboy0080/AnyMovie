from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
PROJECTS_DIR = ROOT / "output" / "projects"
DELETED_PROJECTS_DIR = ROOT / "output" / "deleted-projects"
TEMPLATE_STORYBOARD = ROOT / "xyq_storyboard.md"
STORYBOARD_SYSTEM_PROMPT = ROOT / "config" / "storyboard_system_prompt.md"

sys.path.insert(0, str(ROOT))
from seedance import batch_i2v  # noqa: E402
from seedance import cinematic  # noqa: E402
from seedance import generate_characters  # noqa: E402
from seedance import storyboard_edit  # noqa: E402
from seedance import video_analyze  # noqa: E402
from seedance import video_sources  # noqa: E402

app = FastAPI(title="本地视频生成工作台")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
DELETED_PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
PROJECT_LOCK = threading.Lock()
PROJECT_FILE_LOCKS: dict[str, threading.RLock] = {}
RUNNING_TASKS: dict[str, threading.Thread] = {}
CLIP_MIN_DURATION = 5
CLIP_MAX_DURATION = 15
SHOT_MAX_DURATION = cinematic.MAX_LOGICAL_SHOT_SECONDS
VALID_ASPECT_RATIOS = frozenset({"9:16", "16:9", "3:4", "4:3"})
DEFAULT_ASPECT_RATIO = "16:9"


class CreateProjectRequest(BaseModel):
    title: str
    script: str = ""
    aspect_ratio: str = DEFAULT_ASPECT_RATIO
    target_duration_sec: int | None = None
    target_shot_count: int | None = None
    source_video_url: str | None = None


class StoryboardUpdate(BaseModel):
    content: str


class PromptUpdate(BaseModel):
    prompt: str
    prompt_blocks: list[dict[str, Any]] | None = None


class LibraryReplaceRequest(BaseModel):
    source_path: str


class VoiceBindRequest(BaseModel):
    voice_id: str = ""


class VoiceLibraryReplaceRequest(BaseModel):
    voice_id: str = ""
    source_path: str
    role_id: str = ""


class ApplyVoicesRequest(BaseModel):
    bindings: dict[str, str] = {}


class ShotUpdate(BaseModel):
    duration_sec: int


class ShotInsert(BaseModel):
    after_shot_id: str | None = None
    duration_sec: int = 10
    narration: str = ""
    prompt: str = ""


class CinematicOptionsUpdate(BaseModel):
    director_language_id: str = ""
    default_camera_move_id: str = ""
    default_story_bridge_id: str = ""
    default_technical_transition_id: str = ""


class ShotCinematicUpdate(BaseModel):
    camera_contract: dict[str, Any] = {}
    continuity_in: str = ""
    continuity_out: str = ""
    technical_transition_id: str = ""
    long_shot: bool = False
    duration_sec: int | None = None


class TransitionUpdate(BaseModel):
    bridge_id: str = ""
    continuity_out: str = ""
    continuity_in: str = ""
    technical_transition_id: str = ""


def project_file_lock(path: Path) -> threading.RLock:
    key = str(path.resolve())
    with PROJECT_LOCK:
        lock = PROJECT_FILE_LOCKS.get(key)
        if not lock:
            lock = threading.RLock()
            PROJECT_FILE_LOCKS[key] = lock
        return lock


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def slugify(value: str) -> str:
    text = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", value.strip(), flags=re.UNICODE)
    text = re.sub(r"-+", "-", text).strip("-")
    return text[:48] or f"project-{int(time.time())}"


def project_dir(project_id: str) -> Path:
    path = PROJECTS_DIR / project_id
    if not path.is_dir():
        raise HTTPException(status_code=404, detail="项目不存在")
    return path


def project_json_path(path: Path) -> Path:
    return path / "project.json"


def rel(path: Path | str) -> str:
    return str(Path(path).resolve().relative_to(ROOT.resolve())).replace("\\", "/")


def media_url(path: str | None) -> str:
    return f"/media/{path}" if path else ""


def resolve_media_path(path: str) -> Path:
    target = (ROOT / path).resolve()
    if not str(target).startswith(str(ROOT.resolve())) or not target.is_file():
        raise HTTPException(status_code=404, detail="文件不存在")
    return target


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


def update_project(path: Path, mutator) -> dict[str, Any]:
    with project_file_lock(path):
        data = json.loads(project_json_path(path).read_text(encoding="utf-8-sig"))
        mutator(data)
        data["updated_at"] = now()
        target = project_json_path(path)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(target)
        return data


def clamp_clip_duration(seconds: int) -> int:
    return max(CLIP_MIN_DURATION, min(CLIP_MAX_DURATION, int(seconds)))


def clamp_shot_duration(seconds: int) -> int:
    return max(CLIP_MIN_DURATION, min(SHOT_MAX_DURATION, int(seconds)))


def normalize_aspect_ratio(value: str | None) -> str:
    ratio = (value or DEFAULT_ASPECT_RATIO).strip()
    return ratio if ratio in VALID_ASPECT_RATIOS else DEFAULT_ASPECT_RATIO


def project_aspect_ratio(data: dict[str, Any]) -> str:
    return normalize_aspect_ratio(data.get("aspect_ratio"))


def describe_project_constraints(data: dict[str, Any]) -> str:
    ratio = project_aspect_ratio(data)
    orientation = "竖屏" if ratio in {"9:16", "3:4"} else "横屏"
    lines = [f"- 画面比例：{ratio} {orientation}，最终成片按此比例输出。"]
    target_duration = data.get("target_duration_sec")
    target_shots = data.get("target_shot_count")
    if target_duration:
        duration = int(target_duration)
        lines.append(
            f"- 【硬性要求】总时长必须为 {duration} 秒：基础信息 `- **总时长**：约 {duration} 秒`，"
            f"且分镜明细表中各镜时长之和必须等于 {duration} 秒。"
        )
    else:
        lines.append("- 目标总时长：未指定，请根据剧本内容自行判断合理总时长。")
    if target_shots:
        shots = int(target_shots)
        shot_range = f"S1" if shots == 1 else f"S1 到 S{shots}"
        lines.append(
            f"- 【硬性要求】分镜数必须恰好为 {shots} 镜：基础信息 `- **分镜数**：{shots} 镜`，"
            f"分镜明细表与各镜详情只能包含 {shot_range}，不得多写或少写。"
        )
        if target_duration and shots == 1:
            lines.append(
                f"- 【硬性要求】仅 1 镜时，必须只有 `### S1（{int(target_duration)}秒）`，"
                f"该镜时长为 {int(target_duration)} 秒。"
            )
        elif target_duration and shots > 1:
            per_hint = max(CLIP_MIN_DURATION, int(target_duration) // shots)
            lines.append(
                f"- 【硬性要求】{shots} 镜总时长 {int(target_duration)} 秒，请合理分配各镜时长，"
                f"使各镜时长之和恰好等于 {int(target_duration)} 秒（单镜仍须 4-15 秒）。"
            )
    else:
        lines.append("- 目标分镜数：未指定，请根据剧本节奏自行判断合理镜数。")
    lines.append("- 以上带【硬性要求】的条目优先级高于参考模板、视频拆解报告和剧本长度，必须严格执行。")
    return "项目约束：\n" + "\n".join(lines)


def parse_storyboard_total_duration(content: str) -> int:
    total = 0
    for match in re.finditer(r"###\s+S\d+(?:-\d+)?（(\d+)秒）", content):
        total += int(match.group(1))
    if total:
        return total
    table_rows = re.findall(r"^\|\s*(S\d+(?:-\d+)?)\s*\|\s*(\d+)s?\s*\|", content, re.MULTILINE)
    if table_rows:
        return sum(int(duration) for _shot, duration in table_rows)
    header = re.search(r"-\s*\*\*总时长\*\*：约?\s*(\d+)\s*秒", content)
    if header:
        return int(header.group(1))
    return 0


def validate_project_constraints(content: str, data: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    target_shots = data.get("target_shot_count")
    target_duration = data.get("target_duration_sec")
    shot_ids = re.findall(r"###\s+(S\d+(?:-\d+)?)", content)
    if target_shots:
        expected = int(target_shots)
        if len(shot_ids) != expected:
            issues.append(f"分镜数必须为 {expected} 镜，当前为 {len(shot_ids)} 镜（{', '.join(shot_ids) or '无'}）")
        expected_ids = [f"S{index}" for index in range(1, expected + 1)]
        if shot_ids and shot_ids[:expected] != expected_ids:
            issues.append(f"镜号必须连续为 {', '.join(expected_ids)}，当前为 {', '.join(shot_ids)}")
    if target_duration:
        expected_total = int(target_duration)
        actual_total = parse_storyboard_total_duration(content)
        if not actual_total:
            issues.append(f"未能解析分镜时长，请确保各镜标题形如 ### S1（{expected_total}秒）且总时长为 {expected_total} 秒")
        elif actual_total != expected_total:
            issues.append(f"各镜时长之和必须为 {expected_total} 秒，当前合计 {actual_total} 秒")
        header = re.search(r"-\s*\*\*总时长\*\*：约?\s*(\d+)\s*秒", content)
        if header and int(header.group(1)) != expected_total:
            issues.append(f"基础信息总时长必须写约 {expected_total} 秒")
        count_match = re.search(r"-\s*\*\*分镜数\*\*：(\d+)\s*镜", content)
        if target_shots and count_match and int(count_match.group(1)) != int(target_shots):
            issues.append(f"基础信息分镜数必须写 {int(target_shots)} 镜")
    return issues


def apply_shot_overrides(data: dict[str, Any], shots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    overrides = data.get("shot_overrides", {})
    updated = []
    for shot in shots:
        item = dict(shot)
        duration = overrides.get(item["shot_id"], {}).get("duration_sec")
        if duration:
            item["duration_sec"] = clamp_shot_duration(duration)
            item["api_duration"] = clamp_clip_duration(duration)
        updated.append(item)
    return updated


def transition_lookup(data: dict[str, Any], shot_id: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    shots = data.get("shots", [])
    index = next((idx for idx, item in enumerate(shots) if item.get("shot_id") == shot_id), -1)
    if index < 0:
        return None, None
    transitions = data.get("transitions", {})
    prev_item = None
    next_item = None
    if index > 0:
        prev_id = shots[index - 1].get("shot_id")
        prev_item = transitions.get(cinematic.transition_key(prev_id, shot_id))
    if index < len(shots) - 1:
        next_id = shots[index + 1].get("shot_id")
        next_item = transitions.get(cinematic.transition_key(shot_id, next_id))
    return prev_item, next_item


def merge_shot_cinematic_data(data: dict[str, Any], shots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    existing = {shot.get("shot_id"): shot for shot in data.get("shots", [])}
    options = cinematic.normalize_options(data.get("cinematic_options"))
    merged = []
    for shot in shots:
        item = dict(shot)
        old = existing.get(item["shot_id"], {})
        item["camera_contract"] = {
            **cinematic.default_camera_contract(options["default_camera_move_id"]),
            **(old.get("camera_contract") or {}),
        }
        item["continuity_in"] = old.get("continuity_in", "")
        item["continuity_out"] = old.get("continuity_out", "")
        item["technical_transition_id"] = old.get("technical_transition_id") or options["default_technical_transition_id"]
        item["long_shot"] = bool(old.get("long_shot") or int(item.get("duration_sec", 0)) > CLIP_MAX_DURATION)
        prev_transition, next_transition = transition_lookup({**data, "shots": shots}, item["shot_id"])
        if prev_transition and prev_transition.get("continuity_in"):
            item["continuity_in"] = prev_transition["continuity_in"]
        if next_transition and next_transition.get("continuity_out"):
            item["continuity_out"] = next_transition["continuity_out"]
        merged.append(item)
    return merged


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
        if status in {"succeeded", "failed", "stale"}:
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


def task_key(project_id: str, task_name: str) -> str:
    return f"{project_id}:{task_name}"


def mark_stale_tasks(project_id: str, path: Path) -> None:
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
        task["updated_at"] = now()
        task["finished_at"] = now()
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


def run_background(project_id: str, task_name: str, fn) -> dict[str, str]:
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
                set_task(path, task_name, "succeeded", "完成")
            except Exception as exc:  # noqa: BLE001
                set_task(path, task_name, "failed", str(exc))
                append_log(path, f"[失败] {task_name}: {exc}")

        thread = threading.Thread(target=runner, daemon=True)
        RUNNING_TASKS[key] = thread
        thread.start()
        return {"status": "started", "message": "任务已开始"}


def enrich_project(data: dict[str, Any]) -> dict[str, Any]:
    for asset in data.get("assets", {}).values():
        for version in asset.get("versions", []):
            version["url"] = media_url(version.get("path"))
    for voice in data.get("voices", {}).values():
        for version in voice.get("versions", []):
            version["url"] = media_url(version.get("path"))
    for clip in data.get("clips", {}).values():
        for version in clip.get("versions", []):
            version["url"] = media_url(version.get("path"))
            version["tail_frame_url"] = media_url(version.get("tail_frame"))
            for segment in version.get("segments", []):
                segment["url"] = media_url(segment.get("path"))
                segment["tail_frame_url"] = media_url(segment.get("tail_frame"))
        for segment in clip.get("segments", []):
            segment["url"] = media_url(segment.get("path"))
            segment["tail_frame_url"] = media_url(segment.get("tail_frame"))
        clip["tail_frame_url"] = media_url(clip.get("tail_frame"))
    final_video = data.get("final_video")
    if final_video:
        final_video["url"] = media_url(final_video.get("path"))
    return data


def library_visible(version: dict[str, Any]) -> bool:
    return version.get("library_visible", True) is not False


def asset_library() -> dict[str, Any]:
    images: list[dict[str, Any]] = []
    videos: list[dict[str, Any]] = []
    voices: list[dict[str, Any]] = []
    if not PROJECTS_DIR.is_dir():
        return {"images": images, "videos": videos, "voices": voices}

    for item in sorted(PROJECTS_DIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not item.is_dir() or item.name.startswith("_") or not project_json_path(item).is_file():
            continue
        try:
            data = read_project(item)
        except Exception:
            continue
        project_info = {
            "project_id": data.get("id", item.name),
            "project_title": data.get("title", item.name),
        }
        for asset in data.get("assets", {}).values():
            if asset.get("archived"):
                continue
            for version in asset.get("versions", []):
                path_value = version.get("path")
                if not path_value or not library_visible(version):
                    continue
                try:
                    resolve_media_path(path_value)
                except HTTPException:
                    continue
                images.append(
                    {
                        **project_info,
                        "type": "image",
                        "kind": asset.get("kind", ""),
                        "asset_id": asset.get("asset_id", ""),
                        "name": asset.get("name", ""),
                        "version": version.get("version"),
                        "path": path_value,
                        "url": media_url(path_value),
                        "prompt": version.get("prompt") or asset.get("prompt", ""),
                        "created_at": version.get("created_at", ""),
                        "source": version.get("source", "generated"),
                    }
                )
        for clip in data.get("clips", {}).values():
            for version in clip.get("versions", []):
                path_value = version.get("path")
                if not path_value:
                    continue
                try:
                    resolve_media_path(path_value)
                except HTTPException:
                    continue
                videos.append(
                    {
                        **project_info,
                        "type": "video",
                        "shot_id": clip.get("shot_id", ""),
                        "version": version.get("version"),
                        "path": path_value,
                        "url": media_url(path_value),
                        "prompt": version.get("prompt") or clip.get("prompt", ""),
                        "created_at": version.get("created_at", ""),
                        "probe": version.get("probe", {}),
                    }
                )
        for voice in data.get("voices", {}).values():
            if voice.get("archived"):
                continue
            for version in voice.get("versions", []):
                path_value = version.get("path")
                if not path_value or not library_visible(version):
                    continue
                try:
                    resolve_media_path(path_value)
                except HTTPException:
                    continue
                voices.append(
                    {
                        **project_info,
                        "type": "voice",
                        "voice_id": voice.get("voice_id", ""),
                        "name": voice.get("name", ""),
                        "bound_roles": voice.get("bound_roles", []),
                        "version": version.get("version"),
                        "path": path_value,
                        "url": media_url(path_value),
                        "created_at": version.get("created_at", ""),
                        "source": version.get("source", "upload"),
                        "probe": version.get("probe", {}),
                    }
                )
    return {"images": images, "videos": videos, "voices": voices}


def parse_storyboard(path: Path) -> tuple[list[dict[str, Any]], dict[str, dict[str, str]]]:
    shots = batch_i2v.parse_storyboard_md(path)
    shot_items = [
        {
            "shot_id": shot.shot_id,
            "duration_sec": shot.duration_sec,
            "api_duration": shot.api_duration,
            "prompt": shot.prompt,
            "ref_ids": shot.ref_ids,
            "voice_ids": shot.voice_ids,
        }
        for shot in shots
    ]
    assets = generate_characters.parse_reference_assets(path)
    return shot_items, assets


VOICE_TAG_RE = re.compile(r"<Voice>(V\d+)</Voice>", re.IGNORECASE)
ROLE_LINE_RE = re.compile(
    r"(<role>(R\d+)</role>)(?:用<Voice>(V\d+)</Voice>的音色)?说([：:])",
    re.IGNORECASE,
)


def extract_voice_ids(text: str) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for voice_id in VOICE_TAG_RE.findall(text or ""):
        voice_id = voice_id.upper()
        if voice_id not in seen:
            seen.add(voice_id)
            result.append(voice_id)
    return result


def extract_speaking_roles(text: str) -> list[str]:
    seen: set[str] = set()
    roles: list[str] = []
    for _full, role_id, _voice_id, _colon in ROLE_LINE_RE.findall(text or ""):
        role_id = role_id.upper()
        if role_id not in seen:
            seen.add(role_id)
            roles.append(role_id)
    return roles


def apply_voice_bindings_to_text(content: str, bindings: dict[str, str]) -> str:
    clean_bindings = {
        str(role_id).upper(): str(voice_id).upper()
        for role_id, voice_id in (bindings or {}).items()
        if str(role_id).strip() and str(voice_id).strip()
    }

    def repl(match: re.Match[str]) -> str:
        role_tag, role_id, old_voice_id, colon = match.groups()
        voice_id = clean_bindings.get(role_id.upper())
        if not voice_id:
            return match.group(0)
        return f"{role_tag}用<Voice>{voice_id}</Voice>的音色说{colon}"

    return ROLE_LINE_RE.sub(repl, content)


def speaking_roles_from_shots(shots: list[dict[str, Any]]) -> list[str]:
    seen: set[str] = set()
    roles: list[str] = []
    for shot in shots:
        for role_id in extract_speaking_roles(shot.get("prompt", "")):
            if role_id not in seen:
                seen.add(role_id)
                roles.append(role_id)
    return roles


def next_voice_id(data: dict[str, Any]) -> str:
    max_index = 0
    for voice_id in data.get("voices", {}):
        if isinstance(voice_id, str) and re.fullmatch(r"V\d+", voice_id.upper()):
            max_index = max(max_index, int(voice_id[1:]))
    return f"V{max_index + 1}"


def voice_next_path(path: Path, voice_id: str, ext: str = "mp3") -> Path:
    folder = path / "voices" / voice_id
    folder.mkdir(parents=True, exist_ok=True)
    idx = len(list(folder.glob("v*.*"))) + 1
    return folder / f"v{idx:03d}.{ext}"


def supported_audio_ext(path: Path) -> str:
    ext = path.suffix.lower().lstrip(".")
    if ext not in {"mp3", "wav"}:
        raise HTTPException(status_code=400, detail="只支持 mp3、wav 音频")
    return ext


def probe_audio_file(file_path: Path) -> dict[str, Any]:
    if file_path.stat().st_size > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="单个音频不能超过 15MB")
    probe = ffprobe_streams(file_path)
    streams = probe.get("streams") or []
    has_audio = any(stream.get("codec_type") == "audio" for stream in streams)
    if not has_audio:
        raise HTTPException(status_code=400, detail="上传文件没有可识别音频流")
    duration = float((probe.get("format") or {}).get("duration") or 0)
    if duration < 2 or duration > 15:
        raise HTTPException(status_code=400, detail="音频时长必须在 2-15 秒之间")
    return {"has_audio": True, "duration": duration, "size": file_path.stat().st_size}


def concise_asset_prompt(asset: dict[str, str]) -> str:
    description = (asset.get("description") or "").strip()
    if description:
        return description
    name = (asset.get("name") or "素材").strip()
    return f"{name}，白色背景。"


def is_legacy_expanded_prompt(prompt: str) -> bool:
    legacy_markers = (
        "素材参考图",
        "角色设定参考图",
        "场景设定参考图",
        "道具设定参考图",
        "便于后续图生视频",
        "适合作为分镜",
    )
    return any(marker in prompt for marker in legacy_markers)


def sync_storyboard_state(path: Path) -> None:
    data = read_project(path)
    storyboard = path / "storyboard.md"
    if not storyboard.is_file():
        write_project(path, data)
        return
    shots, assets = parse_storyboard(storyboard)
    data.setdefault("shot_overrides", {})
    data.setdefault("voices", {})
    data.setdefault("role_voice_bindings", {})
    data["cinematic_options"] = cinematic.normalize_options(data.get("cinematic_options"))
    data.setdefault("transitions", {})
    data["shots"] = merge_shot_cinematic_data(data, apply_shot_overrides(data, shots))
    data["speaking_roles"] = speaking_roles_from_shots(data["shots"])
    existing_assets = data.setdefault("assets", {})
    _, source = generate_characters.resolve_style(storyboard=storyboard)
    data["storyboard_style_source"] = source
    for asset_id, asset in assets.items():
        if asset_id == "R1":
            continue
        prompt = concise_asset_prompt(asset)
        current = existing_assets.setdefault(
            asset_id,
            {
                **asset,
                "prompt": prompt,
                "current_version": None,
                "versions": [],
                "status": "pending",
            },
        )
        current.update({k: asset[k] for k in ("asset_id", "kind", "name", "description")})
        current["archived"] = False
        if not current.get("versions") or is_legacy_expanded_prompt(current.get("prompt", "")):
            current["prompt"] = prompt
    for asset_id in list(existing_assets):
        if asset_id not in assets:
            existing_assets[asset_id]["archived"] = True
            existing_assets[asset_id]["status"] = existing_assets[asset_id].get("status") or "archived"
    write_project(path, data)


def load_ark_key() -> str:
    generate_characters.load_ark_api_key()
    return os.environ.get("ARK_API_KEY", "")


def load_storyboard_system_prompt() -> str:
    if not STORYBOARD_SYSTEM_PROMPT.is_file():
        raise RuntimeError(f"未找到故事版 systemPrompt 配置：{STORYBOARD_SYSTEM_PROMPT}")
    return STORYBOARD_SYSTEM_PROMPT.read_text(encoding="utf-8").strip()


def storyboard_max_product_assets() -> int:
    prompt = load_storyboard_system_prompt()
    match = re.search(r"max_product_assets\s*:\s*(\d+)", prompt)
    if not match:
        raise RuntimeError("storyboard_system_prompt.md 缺少配置项：max_product_assets")
    return int(match.group(1))


def parse_reference_assets_from_text(content: str) -> dict[str, dict[str, str]]:
    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8", delete=False) as temp:
        temp.write(content)
        temp_path = Path(temp.name)
    try:
        return generate_characters.parse_reference_assets(temp_path)
    finally:
        temp_path.unlink(missing_ok=True)


def parse_shots_from_text(content: str) -> list[dict[str, Any]]:
    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8", delete=False) as temp:
        temp.write(content)
        temp_path = Path(temp.name)
    try:
        shots = batch_i2v.parse_storyboard_md(temp_path)
        return [
            {
                "shot_id": shot.shot_id,
                "ref_ids": shot.ref_ids,
                "voice_ids": shot.voice_ids,
            }
            for shot in shots
        ]
    finally:
        temp_path.unlink(missing_ok=True)


def visual_has_spoken_line(visual_text: str) -> bool:
    """画面描述里是否包含台词/旁白（兼容模板常用的单引号写法）。"""
    if re.search(r"说[：:]", visual_text):
        return True
    if re.search(r"<role>[^<]+</role>\s*说", visual_text):
        return True
    return False


def validate_generated_storyboard(content: str, project_data: dict[str, Any] | None = None) -> list[str]:
    issues: list[str] = []
    required_sections = {
        "## 分镜明细": "缺少“## 分镜明细”",
        "## 各镜详情": "缺少“## 各镜详情”",
        "## 参考素材清单": "缺少“## 参考素材清单”",
        "### 角色": "参考素材清单缺少“### 角色”",
        "### 场景": "参考素材清单缺少“### 场景”",
        "### 道具": "参考素材清单缺少“### 道具”",
        "### BGM": "缺少“### BGM”",
    }
    for marker, message in required_sections.items():
        if marker not in content:
            issues.append(message)

    assets = parse_reference_assets_from_text(content)
    groups = {"role": [], "location": [], "product": []}
    for asset in assets.values():
        groups.setdefault(asset.get("kind", ""), []).append(asset)

    if not groups["role"]:
        issues.append("参考素材清单里没有可解析的角色 R 编号")
    if not groups["location"]:
        issues.append("参考素材清单里没有可解析的场景 L 编号")
    if not groups["product"]:
        issues.append("参考素材清单里没有可解析的道具 P 编号")
    max_products = storyboard_max_product_assets()
    if len(groups["product"]) > max_products:
        issues.append(f"参考素材清单里的道具超过 {max_products} 个")

    for label, items in (("角色", groups["role"]), ("场景", groups["location"]), ("道具", groups["product"])):
        missing = [item["asset_id"] for item in items if not item.get("description", "").strip()]
        if missing:
            issues.append(f"{label} {', '.join(missing)} 缺少可直接生图的描述词")

    asset_ids = set(assets)
    shots = parse_shots_from_text(content)
    missing_refs = sorted(
        {
            ref_id
            for shot in shots
            for ref_id in shot.get("ref_ids", [])
            if ref_id != "R1" and ref_id not in asset_ids
        },
        key=lambda item: (item[0], int(item[1:]) if item[1:].isdigit() else 9999),
    )
    if missing_refs:
        issues.append(f"分镜画面引用了参考素材清单中不存在的编号：{', '.join(missing_refs)}")

    shot_blocks = re.finditer(r"###\s+(S\d+).*?(?=\n###\s+S\d+|\n##\s+参考素材清单|\Z)", content, re.DOTALL)
    for match in shot_blocks:
        shot_id = match.group(1)
        block = match.group(0)
        narration = re.search(r"\*\*旁白\*\*：(.+?)(?=\n\n|\n\*\*画面\*\*：|\Z)", block, re.DOTALL)
        visual = re.search(r"\*\*画面\*\*：(.+?)(?=\n\n|\n###|\Z)", block, re.DOTALL)
        if narration and narration.group(1).strip() and visual:
            visual_text = visual.group(1)
            if not visual_has_spoken_line(visual_text):
                issues.append(f"{shot_id} 的画面描述缺少“XX说：台词/旁白文案”")

    if project_data:
        issues.extend(validate_project_constraints(content, project_data))

    return issues


def should_repair_storyboard_tail(issues: list[str]) -> bool:
    markers = ("参考素材清单", "### BGM", "不存在的编号")
    return any(any(marker in issue for marker in markers) for issue in issues)


def referenced_asset_ids(content: str) -> dict[str, list[str]]:
    patterns = {
        "role": r"<role>(R\d+)</role>",
        "location": r"<location>(L\d+)</location>",
        "product": r"<product>(P\d+)</product>",
    }
    result: dict[str, list[str]] = {}
    for kind, pattern in patterns.items():
        seen = []
        for asset_id in re.findall(pattern, content):
            if asset_id == "R1" or asset_id in seen:
                continue
            seen.append(asset_id)
        result[kind] = seen
    return result


def repair_storyboard_tail_with_ark(content: str, title: str, model: str, api_key: str) -> str:
    refs = referenced_asset_ids(content)
    required = {
        "角色": refs.get("role", []),
        "场景": refs.get("location", []),
        "道具": refs.get("product", []),
    }
    body = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "你是故事版格式修复助手。只补齐 Markdown 文末缺失的素材清单和 BGM，"
                    "不要改写已有分镜，不要解释，不要写代码块。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"标题：{title}\n\n"
                    f"已有故事版草稿：\n{content[-14000:]}\n\n"
                    "请只输出下面这些章节，并严格使用这个顺序：\n"
                    "## 参考素材清单\n### 角色\n### 场景\n### 道具\n### BGM\n## 使用说明\n\n"
                    f"必须覆盖这些已在分镜画面里引用的编号：{json.dumps(required, ensure_ascii=False)}。\n"
                    "条目格式必须是：\n"
                    "- **R2 角色名**：`assets/project/R2.jpg`\n  - 可直接生图的完整描述词。\n"
                    "- **L1 场景名**：`assets/project/L1.jpg`\n  - 可直接生图的完整描述词。\n"
                    "- **P1 道具名**：`assets/project/P1.jpg`\n  - 可直接生图的完整描述词。\n"
                    "R1 是旁白员，不要放入角色资产。"
                ),
            },
        ],
        "temperature": 0.25,
    }
    req = urllib.request.Request(
        "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    with batch_i2v.urlopen_with_retry(req, timeout=180, label="故事版补全") as resp:
        data = json.loads(resp.read().decode("utf-8"))
    tail = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
    if not tail:
        return content
    cleaned = re.sub(r"\n##\s+参考素材清单[\s\S]*$", "", content).rstrip()
    return f"{cleaned}\n\n{tail}\n"


def describe_cinematic_options(options: dict[str, Any]) -> str:
    presets = cinematic.load_presets(ROOT)
    normalized = cinematic.normalize_options(options)
    language = cinematic.find_by_id(presets["director_languages"], normalized["director_language_id"])
    camera_move = cinematic.find_by_id(presets["camera_moves"], normalized["default_camera_move_id"])
    bridge = cinematic.find_by_id(presets["story_bridges"], normalized["default_story_bridge_id"])
    technical = cinematic.find_by_id(presets["technical_transitions"], normalized["default_technical_transition_id"])
    return (
        "电影语言设置：\n"
        f"- 导演语言卡：{language.get('name', '温情生活')}，{language.get('prompt', '')}\n"
        f"- 默认主运镜：{camera_move.get('name', '缓慢推近')}，{camera_move.get('prompt', '')}\n"
        f"- 默认剧情镜头桥：{bridge.get('name', '无剧情镜头桥')}，结尾：{bridge.get('out', '')} 开头：{bridge.get('in', '')}\n"
        f"- 默认技术转场：{technical.get('name', '直接切')}，{technical.get('prompt', '')}\n"
        "分镜生成时必须遵守：每镜只允许一个主运镜；每镜只安排一个主要动作或一个主要情绪变化；"
        "相邻分镜有剧情关系时，优先设计剧情镜头桥。"
    )


def generate_storyboard_with_ark(
    script: str,
    title: str,
    *,
    cinematic_options: dict[str, Any] | None = None,
    project_constraints: str = "",
    project_data: dict[str, Any] | None = None,
    draft_path: Path | None = None,
) -> str:
    api_key = load_ark_key()
    if not api_key:
        raise RuntimeError("未找到 ARK_API_KEY")
    model = os.environ.get("ARK_LLM_MODEL", "doubao-seed-1-6-250615")
    template = TEMPLATE_STORYBOARD.read_text(encoding="utf-8") if TEMPLATE_STORYBOARD.is_file() else ""
    system = load_storyboard_system_prompt()
    constraint_block = f"{project_constraints}\n\n" if project_constraints.strip() else ""
    base_user = (
        f"标题：{title}\n\n"
        f"{constraint_block}"
        f"参考模板 xyq_storyboard.md：\n{template[:16000]}\n\n"
        f"{describe_cinematic_options(cinematic_options or {})}\n\n"
        "请按 systemPrompt 和参考模板结构生成新故事版。\n\n"
        f"新剧本：\n{script}"
    )
    last_issues: list[str] = []
    last_content = ""
    max_attempts = int(os.environ.get("ARK_STORYBOARD_ATTEMPTS", "3"))
    for attempt in range(max_attempts):
        user = base_user
        if last_issues:
            user += "\n\n上一次输出没有通过格式检查，请修复这些问题后重新输出完整 Markdown：\n- " + "\n- ".join(last_issues)
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.45,
        }
        req = urllib.request.Request(
            "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        )
        try:
            with batch_i2v.urlopen_with_retry(req, timeout=240, label="故事版") as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"故事版生成失败 HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"故事版生成网络错误: {exc.reason}。请检查网络后重试。"
            ) from exc
        content = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
        if not content:
            raise RuntimeError(f"故事版生成未返回内容: {json.dumps(data, ensure_ascii=False)[:500]}")
        last_content = content
        last_issues = validate_generated_storyboard(content, project_data)
        if not last_issues:
            return content
        if should_repair_storyboard_tail(last_issues):
            repaired = repair_storyboard_tail_with_ark(content, title, model, api_key)
            repaired_issues = validate_generated_storyboard(repaired, project_data)
            if not repaired_issues:
                return repaired
            last_content = repaired
            last_issues = repaired_issues
    if draft_path and last_content:
        draft_path.write_text(last_content, encoding="utf-8")
        raise RuntimeError("故事版生成结果不符合模板要求：" + "；".join(last_issues))


def project_source_dir(path: Path) -> Path:
    folder = path / "source"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def resolve_source_video_path(data: dict[str, Any]) -> Path | None:
    rel_path = data.get("source_video_path")
    if not rel_path:
        return None
    target = (ROOT / rel_path).resolve()
    if target.is_file():
        return target
    return None


def save_source_video_upload(path: Path, upload: UploadFile) -> Path:
    filename = upload.filename or "source.mp4"
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext not in {"mp4", "mov", "webm", "mkv"}:
        raise HTTPException(status_code=400, detail="只支持 mp4、mov、webm、mkv 视频")
    folder = project_source_dir(path)
    dest = folder / "source.mp4"
    content = upload.file.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传文件为空")
    if len(content) > 512 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="视频文件不能超过 512MB")
    dest.write_bytes(content)
    return dest


def generate_storyboard_from_video(project_path: Path) -> None:
    data = read_project(project_path)
    api_key = load_ark_key()
    if not api_key:
        raise RuntimeError("未找到 ARK_API_KEY")

    source_dir = project_source_dir(project_path)
    video_path = resolve_source_video_path(data)
    platform = data.get("source_platform") or video_sources.PLATFORM_UNKNOWN
    source_url = data.get("source_video_url") or ""

    if not video_path or not video_path.is_file():
        if source_url:
            set_task(project_path, "video_to_storyboard", "running", "正在下载视频…")
            append_log(project_path, f"开始下载视频：{source_url}")
            append_api_request(
                project_path,
                {"stage": "video_download", "url": source_url, "status": "submitted"},
            )
            try:
                result = video_sources.download_video(source_url, source_dir)
            except Exception as exc:
                append_api_request(
                    project_path,
                    {"stage": "video_download", "url": source_url, "status": "failed", "error": str(exc)},
                )
                raise RuntimeError(f"视频下载失败：{exc}") from exc
            video_path = result.video_path
            platform = result.platform
            data = read_project(project_path)
            data["source_platform"] = platform
            data["source_video_url"] = result.url
            data["source_video_path"] = rel(video_path)
            if not data.get("title") or data.get("title") == data.get("id", "").rsplit("-", 1)[0]:
                data["title"] = result.title[:80] or data.get("title", "未命名项目")
            data.setdefault("video_analysis", {})["source_title"] = result.title
            data["video_analysis"]["duration_sec"] = result.duration_sec
            write_project(project_path, data)
            append_api_request(
                project_path,
                {
                    "stage": "video_download",
                    "url": result.url,
                    "platform": platform,
                    "title": result.title,
                    "status": "succeeded",
                },
            )
            append_log(project_path, f"视频已下载：{result.title}")
        else:
            raise RuntimeError("未找到本地视频。请先粘贴链接或上传 mp4 文件。")

    set_task(project_path, "video_to_storyboard", "running", "正在 AI 分析视频…")
    append_log(project_path, "开始视频内容分析")
    append_api_request(
        project_path,
        {"stage": "video_analyze", "model": video_analyze.video_model(), "status": "submitted"},
    )
    try:
        constraint_hint = describe_project_constraints(data)
        analysis = video_analyze.analyze_video_file(
            api_key,
            video_path,
            work_dir=source_dir,
            extra_instruction=constraint_hint,
        )
    except Exception as exc:
        append_api_request(
            project_path,
            {"stage": "video_analyze", "status": "failed", "error": str(exc)},
        )
        raise
    analysis_path = source_dir / "analysis.md"
    analysis_path.write_text(analysis.text, encoding="utf-8")
    data = read_project(project_path)
    data["video_analysis"] = {
        **(data.get("video_analysis") or {}),
        "model": analysis.model,
        "file_id": analysis.file_id,
        "fps": analysis.fps,
        "preview": analysis.text[:1200],
        "path": rel(analysis_path),
    }
    write_project(project_path, data)
    append_api_request(
        project_path,
        {
            "stage": "video_analyze",
            "model": analysis.model,
            "status": "succeeded",
            "response_preview": analysis.text[:1200],
        },
    )
    append_log(project_path, "视频分析完成，开始生成故事版")

    script = video_sources.build_script_from_analysis(
        analysis.text,
        title=data.get("title", "未命名项目"),
        platform=platform,
        source_url=source_url,
    )
    (project_path / "script.txt").write_text(script, encoding="utf-8")

    set_task(project_path, "video_to_storyboard", "running", "正在生成故事版…")
    model = os.environ.get("ARK_LLM_MODEL", "doubao-seed-1-6-250615")
    append_api_request(
        project_path,
        {
            "stage": "storyboard",
            "model": model,
            "title": data["title"],
            "prompt": script[:2000],
            "status": "submitted",
            "source": "video_analysis",
        },
    )
    try:
        storyboard = generate_storyboard_with_ark(
            script,
            data["title"],
            cinematic_options=data.get("cinematic_options"),
            project_constraints=describe_project_constraints(data),
            project_data=data,
            draft_path=project_path / "storyboard.md",
        )
    except Exception as exc:
        draft = project_path / "storyboard.md"
        if draft.is_file():
            append_log(project_path, "故事版未通过校验，已保存草稿到 storyboard.md")
            try:
                sync_storyboard_state(project_path)
            except Exception:
                pass
        append_api_request(
            project_path,
            {
                "stage": "storyboard",
                "model": model,
                "title": data["title"],
                "status": "failed",
                "error": str(exc),
                "source": "video_analysis",
            },
        )
        raise
    (project_path / "storyboard.md").write_text(storyboard, encoding="utf-8")
    data = read_project(project_path)
    data["stage"] = "storyboard"
    write_project(project_path, data)
    sync_storyboard_state(project_path)
    append_api_request(
        project_path,
        {
            "stage": "storyboard",
            "model": model,
            "title": data["title"],
            "status": "succeeded",
            "response_preview": storyboard[:1200],
            "source": "video_analysis",
        },
    )
    append_log(project_path, "爆款视频已转为故事版")


def asset_next_path(path: Path, asset_id: str, ext: str = "png") -> Path:
    folder = path / "assets" / asset_id
    folder.mkdir(parents=True, exist_ok=True)
    idx = len(list(folder.glob("v*.*"))) + 1
    return folder / f"v{idx:03d}.{ext}"


def supported_image_ext(path: Path) -> str:
    ext = path.suffix.lower().lstrip(".")
    if ext not in {"png", "jpg", "jpeg", "webp"}:
        raise HTTPException(status_code=400, detail="只支持 png、jpg、jpeg、webp 图片")
    return "jpg" if ext == "jpeg" else ext


def append_asset_file_version(
    path: Path,
    asset_id: str,
    source_file: Path,
    *,
    prompt: str = "",
    source: str,
    library_visible_value: bool,
) -> dict[str, Any]:
    data = read_project(path)
    asset = data.get("assets", {}).get(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail=f"未找到资产 {asset_id}")
    ext = supported_image_ext(source_file)
    dest = asset_next_path(path, asset_id, ext=ext)
    shutil.copy2(source_file, dest)
    data = read_project(path)
    asset = data["assets"][asset_id]
    version = len(asset.get("versions", [])) + 1
    version_prompt = prompt or asset.get("prompt", "")
    asset["prompt"] = version_prompt
    asset["current_version"] = version
    asset["status"] = "ready"
    asset["archived"] = False
    asset.setdefault("versions", []).append(
        {
            "version": version,
            "path": rel(dest),
            "prompt": version_prompt,
            "created_at": now(),
            "source": source,
            "library_visible": library_visible_value,
        }
    )
    write_project(path, data)
    append_log(path, f"资产 {asset_id} 已替换为 v{version}")
    return enrich_project(read_project(path))


def append_voice_file_version(
    path: Path,
    voice_id: str,
    source_file: Path,
    *,
    name: str = "",
    role_id: str = "",
    source: str,
    library_visible_value: bool = True,
) -> dict[str, Any]:
    ext = supported_audio_ext(source_file)
    probe = probe_audio_file(source_file)
    data = read_project(path)
    voices = data.setdefault("voices", {})
    voice_id = (voice_id or "").upper() or next_voice_id(data)
    voice = voices.setdefault(
        voice_id,
        {
            "voice_id": voice_id,
            "name": name or voice_id,
            "current_version": None,
            "versions": [],
            "status": "pending",
            "bound_roles": [],
        },
    )
    dest = voice_next_path(path, voice_id, ext=ext)
    shutil.copy2(source_file, dest)
    data = read_project(path)
    voices = data.setdefault("voices", {})
    voice = voices.setdefault(
        voice_id,
        {
            "voice_id": voice_id,
            "name": name or voice_id,
            "current_version": None,
            "versions": [],
            "status": "pending",
            "bound_roles": [],
        },
    )
    version = len(voice.get("versions", [])) + 1
    voice["voice_id"] = voice_id
    voice["name"] = name or voice.get("name") or voice_id
    voice["current_version"] = version
    voice["status"] = "ready"
    voice["archived"] = False
    if role_id:
        role_id = role_id.upper()
        data.setdefault("role_voice_bindings", {})[role_id] = voice_id
        bound_roles = set(voice.get("bound_roles") or [])
        bound_roles.add(role_id)
        voice["bound_roles"] = sorted(bound_roles, key=lambda item: (item[0], int(item[1:]) if item[1:].isdigit() else 9999))
    voice.setdefault("versions", []).append(
        {
            "version": version,
            "path": rel(dest),
            "created_at": now(),
            "source": source,
            "library_visible": library_visible_value,
            "probe": probe,
        }
    )
    write_project(path, data)
    append_log(path, f"音色 {voice_id} 已保存为 v{version}")
    return enrich_project(read_project(path))


def get_current_voice_path(data: dict[str, Any], voice_id: str) -> str | None:
    voice = data.get("voices", {}).get(voice_id)
    if not voice:
        return None
    current = voice.get("current_version")
    for version in voice.get("versions", []):
        if version.get("version") == current:
            return version.get("path")
    return None


def resolve_voice_audio_refs(path: Path, data: dict[str, Any], voice_ids: list[str]) -> tuple[list[tuple[str, Path]], list[str]]:
    refs: list[tuple[str, Path]] = []
    warnings: list[str] = []
    total_duration = 0.0
    for voice_id in voice_ids[:3]:
        voice = data.get("voices", {}).get(voice_id) or {}
        current = voice.get("current_version")
        current_version = next((item for item in voice.get("versions", []) if item.get("version") == current), {})
        duration = float((current_version.get("probe") or {}).get("duration") or 0)
        if duration and total_duration + duration > 15:
            warnings.append(f"{voice_id} 会让本次参考音频总时长超过 15 秒，已跳过")
            continue
        audio_path = current_version.get("path") or get_current_voice_path(data, voice_id)
        if not audio_path:
            warnings.append(f"{voice_id} 尚未绑定音频文件")
            continue
        try:
            resolved = resolve_media_path(audio_path)
        except HTTPException:
            warnings.append(f"{voice_id} 的音频文件不存在")
            continue
        refs.append((voice_id, resolved))
        total_duration += duration
    if len(voice_ids) > 3:
        warnings.append("本镜引用超过 3 个音色，已按台词顺序只使用前 3 个")
    return refs, warnings


def refresh_voice_bound_roles(data: dict[str, Any]) -> None:
    role_bindings = data.setdefault("role_voice_bindings", {})
    for voice in data.setdefault("voices", {}).values():
        voice["bound_roles"] = []
    for role_id, voice_id in role_bindings.items():
        voice = data.get("voices", {}).get(voice_id)
        if not voice:
            continue
        roles = set(voice.get("bound_roles") or [])
        roles.add(role_id)
        voice["bound_roles"] = sorted(roles, key=lambda item: (item[0], int(item[1:]) if item[1:].isdigit() else 9999))


def save_role_voice_binding(path: Path, role_id: str, voice_id: str) -> dict[str, Any]:
    role_id = role_id.upper()
    voice_id = voice_id.upper()
    data = read_project(path)
    if voice_id not in data.get("voices", {}):
        raise HTTPException(status_code=404, detail=f"未找到音色 {voice_id}")
    data.setdefault("role_voice_bindings", {})[role_id] = voice_id
    refresh_voice_bound_roles(data)
    write_project(path, data)
    append_log(path, f"{role_id} 已选择音色 {voice_id}，等待确认写入故事版")
    return enrich_project(read_project(path))


def generate_asset_version(path: Path, asset_id: str, prompt: str) -> None:
    data = read_project(path)
    asset = data.get("assets", {}).get(asset_id)
    if not asset:
        raise RuntimeError(f"未找到资产 {asset_id}")
    size = generate_characters.default_size_for(asset, "", aspect_ratio=project_aspect_ratio(data))
    dest = asset_next_path(path, asset_id)
    append_api_request(
        path,
        {
            "stage": "asset",
            "asset_id": asset_id,
            "model": generate_characters.MODEL,
            "prompt": prompt,
            "size": size,
            "output_format": "png",
            "status": "submitted",
        },
    )
    try:
        resp = generate_characters.generate_image(prompt, size=size, output_format="png")
        image_url = (resp.get("data") or [{}])[0].get("url")
        if not image_url:
            raise RuntimeError(f"{asset_id} 未返回图片 URL")
        generate_characters.download_url(image_url, dest)
    except Exception as exc:
        append_api_request(
            path,
            {
                "stage": "asset",
                "asset_id": asset_id,
                "model": generate_characters.MODEL,
                "prompt": prompt,
                "status": "failed",
                "error": str(exc),
            },
        )
        raise
    data = read_project(path)
    asset = data["assets"][asset_id]
    version = len(asset.get("versions", [])) + 1
    asset["prompt"] = prompt
    asset["current_version"] = version
    asset["status"] = "ready"
    asset.setdefault("versions", []).append(
        {"version": version, "path": rel(dest), "prompt": prompt, "created_at": now(), "source": "generated"}
    )
    write_project(path, data)
    append_api_request(
        path,
        {
            "stage": "asset",
            "asset_id": asset_id,
            "model": generate_characters.MODEL,
            "prompt": prompt,
            "status": "succeeded",
            "version": version,
            "path": rel(dest),
        },
    )


def generate_all_assets(path: Path) -> None:
    sync_storyboard_state(path)
    data = read_project(path)
    for asset_id in sorted(data.get("assets", {}), key=lambda x: ({"R": 0, "L": 1, "P": 2}[x[0]], int(x[1:]))):
        if data["assets"][asset_id].get("archived"):
            continue
        append_log(path, f"生成资产 {asset_id}")
        generate_asset_version(path, asset_id, data["assets"][asset_id]["prompt"])


def get_current_asset_path(data: dict[str, Any], asset_id: str) -> str | None:
    asset = data.get("assets", {}).get(asset_id)
    if not asset:
        return None
    current = asset.get("current_version")
    for version in asset.get("versions", []):
        if version.get("version") == current:
            return version.get("path")
    return None


def extract_ref_ids_from_prompt(prompt: str) -> list[str]:
    ref_ids = []
    seen = set()
    for _kind, asset_id in batch_i2v.REF_TAG_RE.findall(prompt):
        if asset_id == "R1" or asset_id in seen:
            continue
        seen.add(asset_id)
        ref_ids.append(asset_id)
    return ref_ids


def extract_voice_ids_from_prompt(prompt: str) -> list[str]:
    return extract_voice_ids(prompt)


def resolve_visual_prompt(path: Path, shot_id: str, prompt_override: str | None = None) -> str:
    """优先使用卡片传入/已保存的画面描述，其次回落到 storyboard.md。

    返回的是字符串（已经渲染过的最终 prompt），prompt_blocks 单独走另一个入口。
    """
    if prompt_override and prompt_override.strip():
        return prompt_override.strip()
    data = read_project(path)
    clip_prompt = data.get("clips", {}).get(shot_id, {}).get("prompt")
    if clip_prompt and str(clip_prompt).strip():
        return str(clip_prompt).strip()
    storyboard = path / "storyboard.md"
    shot = next((item for item in batch_i2v.parse_storyboard_md(storyboard) if item.shot_id == shot_id), None)
    if not shot:
        raise RuntimeError(f"未找到分镜 {shot_id}")
    return shot.prompt


def resolve_prompt_blocks(
    path: Path,
    shot_id: str,
    prompt_override: str | None = None,
    blocks_override: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """优先使用调用方传入的 blocks_override，否则从已保存数据回退。

    返回规范化后的 blocks 列表。
    """
    if blocks_override:
        normalized = cinematic.normalize_blocks(blocks_override)
        if normalized and not (len(normalized) == 1 and cinematic.is_text_block(normalized[0]) and not normalized[0].get("text", "").strip()):
            return normalized
    data = read_project(path)
    clip = data.get("clips", {}).get(shot_id) or {}
    stored = clip.get("prompt_blocks")
    if isinstance(stored, list) and stored:
        return cinematic.normalize_blocks(stored)
    fallback = (
        (prompt_override or "").strip()
        or (clip.get("prompt") or "").strip()
        or ""
    )
    if not fallback:
        storyboard = path / "storyboard.md"
        sb_shot = next((item for item in batch_i2v.parse_storyboard_md(storyboard) if item.shot_id == shot_id), None)
        if sb_shot:
            fallback = sb_shot.prompt or ""
    return cinematic.string_to_blocks(fallback)


def build_shot_for_project(
    path: Path,
    shot_id: str,
    prompt_override: str | None = None,
    prompt_blocks: list[dict[str, Any]] | None = None,
) -> batch_i2v.Shot:
    storyboard = path / "storyboard.md"
    shots = batch_i2v.parse_storyboard_md(storyboard)
    shot = next((item for item in shots if item.shot_id == shot_id), None)
    if not shot:
        raise RuntimeError(f"未找到分镜 {shot_id}")
    visual_prompt = resolve_visual_prompt(path, shot_id, prompt_override)
    if prompt_blocks:
        rendered = cinematic.render_blocks_to_prompt(prompt_blocks, cinematic.load_presets(ROOT))
        if rendered.strip():
            visual_prompt = rendered
    shot.prompt = visual_prompt
    shot.ref_ids = extract_ref_ids_from_prompt(visual_prompt)
    shot.voice_ids = extract_voice_ids_from_prompt(visual_prompt)
    data = read_project(path)
    duration = data.get("shot_overrides", {}).get(shot_id, {}).get("duration_sec")
    if duration:
        shot.duration_sec = clamp_shot_duration(duration)
        shot.api_duration = clamp_clip_duration(duration)
    shot.refs = []
    shot.missing_refs = []
    for asset_id in shot.ref_ids:
        asset_path = get_current_asset_path(data, asset_id)
        if asset_path:
            shot.refs.append((asset_id, str(ROOT / asset_path)))
        else:
            shot.missing_refs.append(asset_id)
    if shot.missing_refs:
        raise RuntimeError(f"{shot_id} 缺少参考资产: {', '.join(shot.missing_refs)}")
    return shot


def project_shot_data(path: Path, shot_id: str) -> dict[str, Any]:
    data = read_project(path)
    shot = next((item for item in data.get("shots", []) if item.get("shot_id") == shot_id), None)
    if not shot:
        sync_storyboard_state(path)
        data = read_project(path)
        shot = next((item for item in data.get("shots", []) if item.get("shot_id") == shot_id), None)
    if not shot:
        raise RuntimeError(f"未找到分镜 {shot_id}")
    return shot


def build_enhanced_visual_prompt(
    path: Path,
    shot_id: str,
    visual_prompt: str,
    prompt_blocks: list[dict[str, Any]] | None = None,
) -> str:
    data = read_project(path)
    shot_data = next((item for item in data.get("shots", []) if item.get("shot_id") == shot_id), None)
    if not shot_data:
        shot_data = {"shot_id": shot_id, "duration_sec": CLIP_MAX_DURATION, "prompt": visual_prompt}
    return cinematic.build_enhanced_prompt(
        visual_prompt,
        data=data,
        shot=shot_data,
        presets=cinematic.load_presets(ROOT),
        prompt_blocks=prompt_blocks,
    )


def clip_next_path(path: Path, shot_id: str, duration: int) -> Path:
    folder = path / "clips" / shot_id
    folder.mkdir(parents=True, exist_ok=True)
    idx = len(list(folder.glob("v*.mp4"))) + 1
    return folder / f"v{idx:03d}_{duration}s.mp4"


def ffprobe_streams(file_path: Path) -> dict[str, Any]:
    if not file_path.is_file() or file_path.stat().st_size <= 0:
        raise RuntimeError(f"视频文件不存在或为空：{file_path}")
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        str(file_path),
    ]
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(result.stderr[-800:] or "ffprobe 检查失败，请确认已安装 ffprobe")
    return json.loads(result.stdout or "{}")


def verify_video_file(file_path: Path, *, require_audio: bool) -> dict[str, Any]:
    probe = ffprobe_streams(file_path)
    streams = probe.get("streams") or []
    has_video = any(stream.get("codec_type") == "video" for stream in streams)
    has_audio = any(stream.get("codec_type") == "audio" for stream in streams)
    if not has_video:
        raise RuntimeError(f"{file_path.name} 没有视频流")
    if require_audio and not has_audio:
        raise RuntimeError(f"{file_path.name} 没有音频流，请检查 generate_audio 或 BGM/旁白配置")
    duration = float((probe.get("format") or {}).get("duration") or 0)
    return {"has_video": has_video, "has_audio": has_audio, "duration": duration, "size": file_path.stat().st_size}


def save_clip_success(
    path: Path,
    shot_id: str,
    prompt: str,
    task_id: str,
    dest: Path,
    probe: dict[str, Any],
    *,
    segments: list[dict[str, Any]] | None = None,
    tail_frame: Path | None = None,
) -> None:
    data = read_project(path)
    clip = data.setdefault("clips", {}).setdefault(
        shot_id,
        {"shot_id": shot_id, "prompt": prompt, "current_version": None, "versions": [], "status": "pending"},
    )
    version = len(clip.get("versions", [])) + 1
    clip["prompt"] = prompt
    clip["current_version"] = version
    clip["status"] = "ready"
    clip["remote_task_id"] = task_id
    clip["message"] = "完成"
    clip["tail_frame"] = rel(tail_frame) if tail_frame and tail_frame.is_file() else ""
    clip.setdefault("versions", []).append(
        {
            "version": version,
            "path": rel(dest),
            "prompt": prompt,
            "task_id": task_id,
            "probe": probe,
            "tail_frame": rel(tail_frame) if tail_frame and tail_frame.is_file() else "",
            "segments": segments or [],
            "created_at": now(),
        }
    )
    clip["segments"] = segments or []
    write_project(path, data)


def mark_clips_need_regenerate(data: dict[str, Any], shot_ids: list[str], reason: str) -> None:
    clips = data.setdefault("clips", {})
    for shot_id in shot_ids:
        clip = clips.get(shot_id)
        if not clip or not clip.get("current_version"):
            continue
        if clip.get("status") == "running":
            continue
        clip["status"] = "needs_regenerate"
        clip["message"] = reason


def extract_last_frame(video_path: Path, image_path: Path) -> None:
    image_path.parent.mkdir(parents=True, exist_ok=True)
    errors = []
    for offset in ("-0.08", "-0.5", "-1"):
        cmd = [
            "ffmpeg",
            "-y",
            "-sseof",
            offset,
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            str(image_path),
        ]
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if result.returncode == 0 and image_path.is_file() and image_path.stat().st_size > 0:
            return
        errors.append(result.stderr[-800:] or f"offset {offset} 未生成尾帧")
    raise RuntimeError(errors[-1] if errors else "抽取尾帧失败")


def tail_frame_path_for_video(video_path: Path) -> Path:
    return video_path.with_name(f"{video_path.stem}_tail.png")


def previous_tail_frame_for_transition(path: Path, data: dict[str, Any], shot_id: str) -> Path | None:
    shots = data.get("shots", [])
    index = next((idx for idx, item in enumerate(shots) if item.get("shot_id") == shot_id), None)
    if index is None or index <= 0:
        return None
    prev_shot_id = shots[index - 1].get("shot_id")
    transition = data.get("transitions", {}).get(cinematic.transition_key(prev_shot_id, shot_id), {})
    if transition.get("technical_transition_id") != "tail_frame":
        return None
    prev_clip = data.get("clips", {}).get(prev_shot_id, {})
    current = prev_clip.get("current_version")
    version = next((item for item in prev_clip.get("versions", []) if item.get("version") == current), None)
    tail_frame = (version or {}).get("tail_frame") or prev_clip.get("tail_frame") or ""
    if not tail_frame:
        return None
    try:
        resolved = resolve_media_path(tail_frame)
    except HTTPException:
        return None
    return resolved if resolved.is_file() else None


def compose_segment_files(path: Path, shot_id: str, segment_paths: list[Path], duration: int) -> Path:
    if len(segment_paths) == 1:
        return segment_paths[0]
    folder = path / "clips" / shot_id
    list_file = folder / f"segments_{int(time.time())}.txt"
    list_file.write_text(
        "\n".join(f"file '{item.as_posix()}'" for item in segment_paths),
        encoding="utf-8",
    )
    dest = clip_next_path(path, shot_id, duration)
    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", str(dest)]
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(result.stderr[-1200:] or "长镜头片段合并失败")
    return dest


def submit_and_download_clip_segment(
    path: Path,
    shot: batch_i2v.Shot,
    *,
    style: str,
    bgm: str,
    visual_prompt: str,
    segment_id: str,
    segment_path: Path,
    audio_refs: list[tuple[str, Path]] | None = None,
    ratio: str = DEFAULT_ASPECT_RATIO,
) -> tuple[str, dict[str, Any]]:
    body = batch_i2v.build_request_body(
        shot,
        ratio=ratio,
        storyboard_style=style,
        bgm=bgm,
        generate_audio=True,
        watermark=False,
        audio_path=None,
        audio_refs=audio_refs,
    )
    api_prompt = body["content"][0]["text"]
    refs = [{"asset_id": asset_id, "path": ref_path} for asset_id, ref_path in shot.refs]
    audio_ref_log = [{"voice_id": voice_id, "path": str(audio_path)} for voice_id, audio_path in (audio_refs or [])]
    append_api_request(
        path,
        {
            "stage": "clip",
            "shot_id": segment_id,
            "model": batch_i2v.MODEL,
            "prompt": api_prompt,
            "visual_prompt": visual_prompt,
            "refs": refs,
            "audio_refs": audio_ref_log,
            "generate_audio": True,
            "duration": shot.api_duration,
            "status": "submitted",
        },
    )
    task_id = batch_i2v.create_task(
        shot,
        ratio=ratio,
        storyboard_style=style,
        bgm=bgm,
        generate_audio=True,
        watermark=False,
        audio_path=None,
        audio_refs=audio_refs,
    )
    append_api_request(
        path,
        {
            "stage": "clip",
            "shot_id": segment_id,
            "model": batch_i2v.MODEL,
            "prompt": api_prompt,
            "visual_prompt": visual_prompt,
            "refs": refs,
            "audio_refs": audio_ref_log,
            "generate_audio": True,
            "duration": shot.api_duration,
            "status": "remote_submitted",
            "task_id": task_id,
        },
    )
    task = batch_i2v.poll_until_done(task_id, interval=10, timeout=3600)
    video_url = batch_i2v.extract_video_url(task)
    if not video_url:
        raise RuntimeError(f"{segment_id} 成功但未找到视频 URL")
    batch_i2v.download_file(video_url, segment_path)
    probe = verify_video_file(segment_path, require_audio=True)
    append_api_request(
        path,
        {
            "stage": "clip",
            "shot_id": segment_id,
            "model": batch_i2v.MODEL,
            "prompt": api_prompt,
            "visual_prompt": visual_prompt,
            "status": "succeeded",
            "task_id": task_id,
            "path": rel(segment_path),
            "probe": probe,
        },
    )
    return task_id, probe


def generate_clip_version(
    path: Path,
    shot_id: str,
    prompt_override: str | None = None,
    prompt_blocks: list[dict[str, Any]] | None = None,
) -> None:
    # 先解析 prompt_blocks（优先用调用方传入的，其次用项目里存的）
    resolved_blocks = resolve_prompt_blocks(path, shot_id, prompt_override, prompt_blocks)
    # 同时兼容旧 string 视觉化文本
    visual_prompt = resolve_visual_prompt(path, shot_id, prompt_override)
    # 如果 blocks 渲染后非空，覆盖 visual_prompt
    rendered_from_blocks = cinematic.render_blocks_to_prompt(resolved_blocks, cinematic.load_presets(ROOT))
    if rendered_from_blocks.strip():
        visual_prompt = rendered_from_blocks
    data = read_project(path)
    clip = data.setdefault("clips", {}).setdefault(
        shot_id,
        {"shot_id": shot_id, "prompt": visual_prompt, "current_version": None, "versions": [], "status": "pending"},
    )
    clip["prompt"] = visual_prompt
    clip["prompt_blocks"] = resolved_blocks
    write_project(path, data)

    storyboard = path / "storyboard.md"
    enhanced_prompt = build_enhanced_visual_prompt(path, shot_id, visual_prompt, prompt_blocks=resolved_blocks)
    shot = build_shot_for_project(path, shot_id, enhanced_prompt, prompt_blocks=resolved_blocks)
    style = batch_i2v.parse_storyboard_style(storyboard)
    bgm = batch_i2v.parse_storyboard_bgm(storyboard)
    data = read_project(path)
    audio_refs, audio_warnings = resolve_voice_audio_refs(path, data, shot.voice_ids)
    for warning in audio_warnings:
        append_log(path, f"{shot_id} 音色提示：{warning}")
    ratio = project_aspect_ratio(data)
    segment_lengths = cinematic.segment_durations(shot.duration_sec)
    segment_count = len(segment_lengths)
    segment_records: list[dict[str, Any]] = []
    segment_paths: list[Path] = []
    task_ids: list[str] = []
    tail_frame: Path | None = None
    transition_tail_frame: Path | None = previous_tail_frame_for_transition(path, data, shot_id)
    try:
        data = read_project(path)
        clip = data.setdefault("clips", {}).setdefault(
            shot_id,
            {"shot_id": shot_id, "prompt": visual_prompt, "prompt_blocks": resolved_blocks, "current_version": None, "versions": [], "status": "pending"},
        )
        clip["prompt"] = visual_prompt
        clip["prompt_blocks"] = resolved_blocks
        clip["status"] = "running"
        clip["message"] = f"正在生成 {segment_count} 个内部片段"
        write_project(path, data)
        for index, duration in enumerate(segment_lengths, start=1):
            segment_id = shot_id if segment_count == 1 else f"{shot_id}-{index}"
            segment_prompt = cinematic.build_segment_prompt(
                enhanced_prompt,
                segment_index=index,
                segment_count=segment_count,
            )
            segment_shot = batch_i2v.Shot(
                shot_id=segment_id,
                duration_sec=duration,
                prompt=segment_prompt,
                ref_ids=list(shot.ref_ids),
                voice_ids=list(shot.voice_ids),
                api_duration=duration,
            )
            segment_shot.refs = list(shot.refs)
            if index == 1 and transition_tail_frame and transition_tail_frame.is_file():
                segment_shot.refs = [("上一镜尾帧", str(transition_tail_frame)), *segment_shot.refs]
                segment_prompt = f"首尾帧续接：以参考图中的上一镜尾帧作为本镜第一个画面的视觉承接依据，保持构图方向、光线和主要轮廓自然衔接。\n{segment_prompt}"
                segment_shot.prompt = segment_prompt
            if index > 1 and tail_frame and tail_frame.is_file():
                segment_shot.refs = [("上一段尾帧", str(tail_frame)), *segment_shot.refs]
            segment_folder = path / "clips" / shot_id / "segments"
            segment_folder.mkdir(parents=True, exist_ok=True)
            segment_path = segment_folder / f"v{len(clip.get('versions', [])) + 1:03d}_{segment_id}_{duration}s.mp4"
            set_task(path, f"clip_{shot_id}", "running", f"正在生成 {segment_id}（{index}/{segment_count}）")
            append_log(path, f"生成分镜 {segment_id}")
            task_id, segment_probe = submit_and_download_clip_segment(
                path,
                segment_shot,
                style=style,
                bgm=bgm,
                visual_prompt=visual_prompt,
                segment_id=segment_id,
                segment_path=segment_path,
                audio_refs=audio_refs,
                ratio=ratio,
            )
            task_ids.append(task_id)
            segment_paths.append(segment_path)
            tail_frame = segment_folder / f"{segment_id}_tail.png"
            extract_last_frame(segment_path, tail_frame)
            segment_records.append(
                {
                    "segment_id": segment_id,
                    "duration_sec": duration,
                    "path": rel(segment_path),
                    "tail_frame": rel(tail_frame) if tail_frame and tail_frame.is_file() else "",
                    "task_id": task_id,
                    "probe": segment_probe,
                }
            )
        dest = compose_segment_files(path, shot_id, segment_paths, shot.duration_sec)
        probe = verify_video_file(dest, require_audio=True)
        final_tail_frame = tail_frame_path_for_video(dest)
        extract_last_frame(dest, final_tail_frame)
        save_clip_success(path, shot_id, visual_prompt, ",".join(task_ids), dest, probe, segments=segment_records, tail_frame=final_tail_frame)
        append_api_request(
            path,
            {
                "stage": "clip",
                "shot_id": shot_id,
                "model": batch_i2v.MODEL,
                "prompt": enhanced_prompt,
                "visual_prompt": visual_prompt,
                "voice_ids": shot.voice_ids,
                "audio_refs": [{"voice_id": voice_id, "path": str(audio_path)} for voice_id, audio_path in audio_refs],
                "status": "succeeded",
                "task_id": ",".join(task_ids),
                "path": rel(dest),
                "tail_frame": rel(final_tail_frame),
                "probe": probe,
                "segments": segment_records,
            },
        )
    except Exception as exc:
        data = read_project(path)
        clip = data.setdefault("clips", {}).setdefault(
            shot_id,
            {"shot_id": shot_id, "prompt": visual_prompt, "current_version": None, "versions": [], "status": "pending"},
        )
        clip["prompt"] = visual_prompt
        clip["status"] = "failed"
        clip["message"] = str(exc)
        write_project(path, data)
        append_api_request(
            path,
            {
                "stage": "clip",
                "shot_id": shot_id,
                "model": batch_i2v.MODEL,
                "prompt": enhanced_prompt,
                "visual_prompt": visual_prompt,
                "status": "failed",
                "error": str(exc),
            },
        )
        raise


def generate_all_clips(path: Path) -> None:
    sync_storyboard_state(path)
    data = read_project(path)
    for shot in data.get("shots", []):
        append_log(path, f"生成分镜 {shot['shot_id']}")
        override = data.get("clips", {}).get(shot["shot_id"], {}).get("prompt")
        generate_clip_version(path, shot["shot_id"], override)


def poll_remote_clip(path: Path, shot_id: str) -> None:
    data = read_project(path)
    clip = data.get("clips", {}).get(shot_id)
    task_id = (clip or {}).get("remote_task_id") or (clip or {}).get("task_id")
    if not task_id:
        raise RuntimeError(f"{shot_id} 没有可继续轮询的远端 task_id")
    prompt = resolve_visual_prompt(path, shot_id, (clip or {}).get("prompt"))
    shot = build_shot_for_project(path, shot_id, prompt)
    append_log(path, f"{shot_id} 继续轮询 task_id={task_id}")
    task = batch_i2v.query_task(task_id)
    status = (task.get("status") or task.get("task_status") or "").lower()
    if status not in ("succeeded", "success", "completed"):
        if status in ("failed", "error", "cancelled", "canceled"):
            raise RuntimeError(f"{shot_id} 远端任务失败: {json.dumps(task, ensure_ascii=False)[:500]}")
        set_task(path, f"clip_{shot_id}", "running", f"远端仍在生成：{status or 'running'}", remote_task_id=task_id)
        return
    video_url = batch_i2v.extract_video_url(task)
    if not video_url:
        raise RuntimeError(f"{shot_id} 成功但未找到视频 URL")
    dest = clip_next_path(path, shot_id, shot.api_duration)
    batch_i2v.download_file(video_url, dest)
    probe = verify_video_file(dest, require_audio=True)
    tail_frame = tail_frame_path_for_video(dest)
    extract_last_frame(dest, tail_frame)
    save_clip_success(path, shot_id, prompt, task_id, dest, probe, tail_frame=tail_frame)
    append_api_request(
        path,
        {
            "stage": "clip",
            "shot_id": shot_id,
            "model": batch_i2v.MODEL,
            "prompt": prompt,
            "status": "poll_succeeded",
            "task_id": task_id,
            "path": rel(dest),
            "tail_frame": rel(tail_frame),
            "probe": probe,
        },
    )


def activate_asset_version(path: Path, asset_id: str, version: int) -> None:
    def mutate(data: dict[str, Any]) -> None:
        asset = data.get("assets", {}).get(asset_id)
        if not asset:
            raise RuntimeError(f"未找到资产 {asset_id}")
        selected = next((item for item in asset.get("versions", []) if item.get("version") == version), None)
        if not selected:
            raise RuntimeError(f"资产 {asset_id} 没有 v{version}")
        asset["current_version"] = version
        asset["prompt"] = selected.get("prompt", asset.get("prompt", ""))
        asset["status"] = "ready"
        asset["archived"] = False

    update_project(path, mutate)
    append_log(path, f"资产 {asset_id} 已切换到 v{version}")


def activate_clip_version(path: Path, shot_id: str, version: int) -> None:
    def mutate(data: dict[str, Any]) -> None:
        clip = data.get("clips", {}).get(shot_id)
        if not clip:
            raise RuntimeError(f"未找到分镜 {shot_id} 的视频版本")
        selected = next((item for item in clip.get("versions", []) if item.get("version") == version), None)
        if not selected:
            raise RuntimeError(f"分镜 {shot_id} 没有 v{version}")
        clip["current_version"] = version
        clip["prompt"] = selected.get("prompt", clip.get("prompt", ""))
        clip["remote_task_id"] = selected.get("task_id", clip.get("remote_task_id", ""))
        clip["status"] = "ready"
        clip["message"] = "已恢复历史版本"
        clip["segments"] = selected.get("segments", [])
        clip["tail_frame"] = selected.get("tail_frame", "")

    update_project(path, mutate)
    append_log(path, f"分镜 {shot_id} 已切换到 v{version}")


def current_clip_paths(data: dict[str, Any]) -> list[dict[str, Any]]:
    paths = []
    for shot in data.get("shots", []):
        clip = data.get("clips", {}).get(shot["shot_id"])
        if not clip or clip.get("status") != "ready":
            raise RuntimeError(f"分镜 {shot['shot_id']} 尚未生成成功")
        current = clip.get("current_version")
        version = next((v for v in clip.get("versions", []) if v.get("version") == current), None)
        if not version:
            raise RuntimeError(f"分镜 {shot['shot_id']} 没有当前视频版本")
        paths.append({"shot_id": shot["shot_id"], **version})
    return paths


def compose_project(path: Path) -> None:
    data = read_project(path)
    clips = current_clip_paths(data)
    final_dir = path / "final"
    final_dir.mkdir(parents=True, exist_ok=True)
    list_file = final_dir / "concat.txt"
    list_file.write_text(
        "\n".join(f"file '{(ROOT / item['path']).as_posix()}'" for item in clips),
        encoding="utf-8",
    )
    dest = final_dir / f"final_{int(time.time())}.mp4"
    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", str(dest)]
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(result.stderr[-1200:] or "ffmpeg 合成失败")
    require_audio = bool(clips) and all((item.get("probe") or {}).get("has_audio") for item in clips)
    probe = verify_video_file(dest, require_audio=require_audio)
    data["final_video"] = {"path": rel(dest), "created_at": now(), "probe": probe}
    data["stage"] = "done"
    write_project(path, data)


@app.get("/api/projects")
def list_projects() -> dict[str, Any]:
    projects = []
    for item in sorted(PROJECTS_DIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if item.is_dir() and not item.name.startswith("_") and (item / "project.json").is_file():
            data = read_project(item)
            mark_stale_tasks(data["id"], item)
            data = read_project(item)
            projects.append(
                {
                    "id": data["id"],
                    "title": data["title"],
                    "stage": data.get("stage", "draft"),
                    "updated_at": data.get("updated_at", ""),
                }
            )
    return {"projects": projects}


@app.post("/api/projects")
def create_project(req: CreateProjectRequest) -> dict[str, Any]:
    source_url = (req.source_video_url or "").strip()
    script_text = (req.script or "").strip()
    if not script_text and not source_url:
        raise HTTPException(status_code=400, detail="请填写剧本或粘贴视频链接")
    aspect_ratio = normalize_aspect_ratio(req.aspect_ratio)
    if req.target_duration_sec is not None and req.target_duration_sec <= 0:
        raise HTTPException(status_code=400, detail="项目时长必须大于 0")
    if req.target_shot_count is not None and req.target_shot_count <= 0:
        raise HTTPException(status_code=400, detail="分镜数量必须大于 0")
    if source_url:
        try:
            source_url = video_sources.normalize_url(source_url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        platform = video_sources.detect_platform(source_url)
        if platform == video_sources.PLATFORM_UNKNOWN:
            raise HTTPException(status_code=400, detail="暂不支持该链接，请使用 B站 / 抖音 / 小红书链接")
    base = slugify(req.title or "未命名项目")
    project_id = f"{base}-{uuid4().hex[:6]}"
    path = PROJECTS_DIR / project_id
    path.mkdir(parents=True)
    (path / "assets").mkdir()
    (path / "voices").mkdir()
    (path / "clips").mkdir()
    (path / "final").mkdir()
    project_source_dir(path)
    initial_script = script_text or f"# 待分析视频\n\n链接：{source_url}\n"
    (path / "script.txt").write_text(initial_script, encoding="utf-8")
    source_type = "video_link" if source_url else "script"
    data = {
        "id": project_id,
        "title": req.title.strip() or base,
        "aspect_ratio": aspect_ratio,
        "target_duration_sec": req.target_duration_sec,
        "target_shot_count": req.target_shot_count,
        "source_type": source_type,
        "source_video_url": source_url or None,
        "source_platform": video_sources.detect_platform(source_url) if source_url else None,
        "source_video_path": None,
        "video_analysis": None,
        "stage": "script",
        "created_at": now(),
        "updated_at": now(),
        "paths": {"root": rel(path), "script": rel(path / "script.txt"), "storyboard": rel(path / "storyboard.md")},
        "tasks": {},
        "logs": [
            {
                "time": now(),
                "message": f"项目已创建（{'视频链接' if source_url else '剧本'}，比例 {aspect_ratio}）",
            }
        ],
        "shots": [],
        "shot_overrides": {},
        "cinematic_options": cinematic.default_cinematic_options(),
        "transitions": {},
        "assets": {},
        "voices": {},
        "role_voice_bindings": {},
        "speaking_roles": [],
        "clips": {},
        "final_video": None,
    }
    write_project(path, data)
    if source_url:
        run_background(project_id, "video_to_storyboard", generate_storyboard_from_video)
    return enrich_project(read_project(path))


@app.post("/api/projects/{project_id}/source-video/upload")
async def upload_source_video(project_id: str, file: UploadFile = File(...)) -> dict[str, Any]:
    path = project_dir(project_id)
    dest = save_source_video_upload(path, file)

    def mutator(data: dict[str, Any]) -> None:
        data["source_type"] = "video_file"
        data["source_video_path"] = rel(dest)
        data.setdefault("video_analysis", {})

    update_project(path, mutator)
    append_log(path, "已上传本地视频，等待分析")
    run_background(project_id, "video_to_storyboard", generate_storyboard_from_video)
    return enrich_project(read_project(path))


@app.post("/api/projects/{project_id}/video-to-storyboard/run")
def run_video_to_storyboard(project_id: str) -> dict[str, str]:
    project_dir(project_id)
    return run_background(project_id, "video_to_storyboard", generate_storyboard_from_video)


@app.get("/api/projects/{project_id}")
def get_project(project_id: str) -> dict[str, Any]:
    path = project_dir(project_id)
    mark_stale_tasks(project_id, path)
    if (path / "storyboard.md").is_file():
        sync_storyboard_state(path)
    return enrich_project(read_project(path))


@app.delete("/api/projects/{project_id}")
def delete_project(project_id: str) -> dict[str, str]:
    path = project_dir(project_id)
    with PROJECT_LOCK:
        for key, thread in RUNNING_TASKS.items():
            if key.startswith(f"{project_id}:") and thread.is_alive():
                raise HTTPException(status_code=409, detail="项目仍有任务运行中，暂不能删除")
        suffix = time.strftime("%Y%m%d-%H%M%S")
        target = DELETED_PROJECTS_DIR / f"{path.name}-deleted-{suffix}"
        if target.exists():
            target = DELETED_PROJECTS_DIR / f"{path.name}-deleted-{suffix}-{uuid4().hex[:4]}"
        path.rename(target)
    return {"status": "deleted", "path": rel(target)}


@app.post("/api/projects/{project_id}/storyboard/generate")
def generate_storyboard(project_id: str) -> dict[str, str]:
    path = project_dir(project_id)

    def task(project_path: Path) -> None:
        data = read_project(project_path)
        script = (project_path / "script.txt").read_text(encoding="utf-8")
        append_log(project_path, "开始生成故事版")
        model = os.environ.get("ARK_LLM_MODEL", "doubao-seed-1-6-250615")
        append_api_request(
            project_path,
            {
                "stage": "storyboard",
                "model": model,
                "title": data["title"],
                "prompt": script,
                "status": "submitted",
            },
        )
        try:
            storyboard = generate_storyboard_with_ark(
                script,
                data["title"],
                cinematic_options=data.get("cinematic_options"),
                project_constraints=describe_project_constraints(data),
                project_data=data,
                draft_path=project_path / "storyboard.md",
            )
        except Exception as exc:
            draft = project_path / "storyboard.md"
            if draft.is_file():
                append_log(project_path, "故事版未通过校验，已保存草稿到 storyboard.md，可在编辑区修改后点「保存确认」")
                try:
                    sync_storyboard_state(project_path)
                except Exception:
                    pass
            append_api_request(
                project_path,
                {
                    "stage": "storyboard",
                    "model": model,
                    "title": data["title"],
                    "status": "failed",
                    "error": str(exc),
                },
            )
            raise
        (project_path / "storyboard.md").write_text(storyboard, encoding="utf-8")
        data = read_project(project_path)
        data["stage"] = "storyboard"
        write_project(project_path, data)
        sync_storyboard_state(project_path)
        append_api_request(
            project_path,
            {
                "stage": "storyboard",
                "model": model,
                "title": data["title"],
                "status": "succeeded",
                "response_preview": storyboard[:1200],
            },
        )
        append_log(project_path, "故事版已生成")

    return run_background(project_id, "storyboard_generate", task)


@app.get("/api/projects/{project_id}/storyboard")
def get_storyboard(project_id: str) -> dict[str, str]:
    path = project_dir(project_id)
    storyboard = path / "storyboard.md"
    return {"content": storyboard.read_text(encoding="utf-8") if storyboard.is_file() else ""}


@app.put("/api/projects/{project_id}/storyboard")
def update_storyboard(project_id: str, req: StoryboardUpdate) -> dict[str, Any]:
    path = project_dir(project_id)
    (path / "storyboard.md").write_text(req.content, encoding="utf-8")
    data = read_project(path)
    data["stage"] = "storyboard"
    write_project(path, data)
    sync_storyboard_state(path)
    append_log(path, "故事版已保存")
    return enrich_project(read_project(path))


@app.get("/api/cinematic-presets")
def cinematic_presets() -> dict[str, Any]:
    return cinematic.load_presets(ROOT)


@app.put("/api/projects/{project_id}/cinematic-options")
def update_cinematic_options(project_id: str, req: CinematicOptionsUpdate) -> dict[str, Any]:
    path = project_dir(project_id)
    payload = req.dict()
    data = read_project(path)
    data["cinematic_options"] = cinematic.normalize_options({**data.get("cinematic_options", {}), **payload})
    write_project(path, data)
    if (path / "storyboard.md").is_file():
        sync_storyboard_state(path)
    append_log(path, "电影语言设置已保存")
    return enrich_project(read_project(path))


@app.put("/api/projects/{project_id}/shots/{shot_id}/cinematic")
def update_shot_cinematic(project_id: str, shot_id: str, req: ShotCinematicUpdate) -> dict[str, Any]:
    path = project_dir(project_id)
    sync_storyboard_state(path)
    data = read_project(path)
    shot = next((item for item in data.get("shots", []) if item.get("shot_id") == shot_id), None)
    if not shot:
        raise HTTPException(status_code=404, detail=f"未找到分镜 {shot_id}")
    if req.camera_contract:
        current = shot.setdefault("camera_contract", {})
        current.update({key: value for key, value in req.camera_contract.items() if value is not None})
    shot["continuity_in"] = req.continuity_in.strip()
    shot["continuity_out"] = req.continuity_out.strip()
    shot["technical_transition_id"] = req.technical_transition_id.strip()
    shot["long_shot"] = req.long_shot
    if req.duration_sec is not None:
        duration = clamp_shot_duration(req.duration_sec)
        data.setdefault("shot_overrides", {})[shot_id] = {"duration_sec": duration}
        shot["duration_sec"] = duration
        shot["api_duration"] = clamp_clip_duration(duration)
        shot["long_shot"] = req.long_shot or duration > CLIP_MAX_DURATION
    mark_clips_need_regenerate(data, [shot_id], "镜头设置已修改，请重新生成本镜。")
    write_project(path, data)
    append_log(path, f"{shot_id} 镜头语言已保存")
    return enrich_project(read_project(path))


@app.put("/api/projects/{project_id}/transitions/{from_shot_id}/{to_shot_id}")
def update_transition(project_id: str, from_shot_id: str, to_shot_id: str, req: TransitionUpdate) -> dict[str, Any]:
    path = project_dir(project_id)
    sync_storyboard_state(path)
    data = read_project(path)
    shot_ids = [item.get("shot_id") for item in data.get("shots", [])]
    if from_shot_id not in shot_ids or to_shot_id not in shot_ids:
        raise HTTPException(status_code=404, detail="未找到要衔接的分镜")
    key = cinematic.transition_key(from_shot_id, to_shot_id)
    presets = cinematic.load_presets(ROOT)
    bridge = cinematic.find_by_id(presets["story_bridges"], req.bridge_id.strip())
    continuity_out = req.continuity_out.strip() or bridge.get("out", "")
    continuity_in = req.continuity_in.strip() or bridge.get("in", "")
    data.setdefault("transitions", {})[key] = {
        "from_shot_id": from_shot_id,
        "to_shot_id": to_shot_id,
        "bridge_id": req.bridge_id.strip() or bridge.get("id", "none"),
        "continuity_out": continuity_out,
        "continuity_in": continuity_in,
        "technical_transition_id": req.technical_transition_id.strip(),
    }
    for shot in data.get("shots", []):
        if shot.get("shot_id") == from_shot_id:
            shot["continuity_out"] = continuity_out
        if shot.get("shot_id") == to_shot_id:
            shot["continuity_in"] = continuity_in
            if req.technical_transition_id.strip():
                shot["technical_transition_id"] = req.technical_transition_id.strip()
    mark_clips_need_regenerate(data, [from_shot_id, to_shot_id], "剧情桥已修改，请重新生成相关分镜。")
    write_project(path, data)
    append_log(path, f"已保存 {from_shot_id} -> {to_shot_id} 剧情镜头桥")
    return enrich_project(read_project(path))


@app.get("/api/asset-library")
def get_asset_library() -> dict[str, Any]:
    return asset_library()


@app.post("/api/projects/{project_id}/voices/upload")
async def upload_voice(
    project_id: str,
    file: UploadFile = File(...),
    voice_id: str = "",
    role_id: str = "",
) -> dict[str, Any]:
    path = project_dir(project_id)
    ext = supported_audio_ext(Path(file.filename or "voice.mp3"))
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传文件为空")
    with tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}") as temp:
        temp.write(content)
        temp_path = Path(temp.name)
    try:
        result = append_voice_file_version(
            path,
            voice_id.upper(),
            temp_path,
            name=voice_id.upper() or "",
            role_id=role_id.upper(),
            source="upload",
            library_visible_value=True,
        )
        return result
    finally:
        temp_path.unlink(missing_ok=True)


@app.post("/api/projects/{project_id}/voices/replace-from-library")
def replace_voice_from_library(project_id: str, req: VoiceLibraryReplaceRequest) -> dict[str, Any]:
    path = project_dir(project_id)
    source_file = resolve_media_path(req.source_path)
    voice_id = req.voice_id.upper() or next_voice_id(read_project(path))
    result = append_voice_file_version(
        path,
        voice_id,
        source_file,
        name=voice_id,
        role_id=req.role_id.upper(),
        source="library",
        library_visible_value=True,
    )
    if req.role_id:
        return save_role_voice_binding(path, req.role_id, voice_id)
    return result


@app.put("/api/projects/{project_id}/roles/{role_id}/voice")
def bind_role_voice(project_id: str, role_id: str, req: VoiceBindRequest) -> dict[str, Any]:
    path = project_dir(project_id)
    if not req.voice_id.strip():
        data = read_project(path)
        data.setdefault("role_voice_bindings", {}).pop(role_id.upper(), None)
        refresh_voice_bound_roles(data)
        write_project(path, data)
        append_log(path, f"{role_id.upper()} 已取消音色绑定")
        return enrich_project(read_project(path))
    return save_role_voice_binding(path, role_id, req.voice_id)


@app.post("/api/projects/{project_id}/storyboard/apply-voices")
def apply_storyboard_voices(project_id: str, req: ApplyVoicesRequest) -> dict[str, Any]:
    path = project_dir(project_id)
    storyboard = path / "storyboard.md"
    if not storyboard.is_file():
        raise HTTPException(status_code=404, detail="故事版不存在")
    content = storyboard.read_text(encoding="utf-8")
    clean_bindings = {role.upper(): voice.upper() for role, voice in req.bindings.items() if role and voice}
    data = read_project(path)
    missing = [voice_id for voice_id in clean_bindings.values() if voice_id not in data.get("voices", {})]
    if missing:
        raise HTTPException(status_code=404, detail=f"未找到音色：{', '.join(sorted(set(missing)))}")
    data.setdefault("role_voice_bindings", {}).update(clean_bindings)
    refresh_voice_bound_roles(data)
    write_project(path, data)
    storyboard.write_text(apply_voice_bindings_to_text(content, clean_bindings), encoding="utf-8")
    sync_storyboard_state(path)
    append_log(path, "已将角色音色绑定写入故事版")
    return enrich_project(read_project(path))


@app.post("/api/projects/{project_id}/assets/generate")
def generate_assets(project_id: str) -> dict[str, str]:
    project_dir(project_id)
    return run_background(project_id, "assets_generate", generate_all_assets)


@app.post("/api/projects/{project_id}/assets/{asset_id}/regenerate")
def regenerate_asset(project_id: str, asset_id: str, req: PromptUpdate) -> dict[str, str]:
    project_dir(project_id)
    return run_background(project_id, f"asset_{asset_id}", lambda path: generate_asset_version(path, asset_id, req.prompt))


@app.post("/api/projects/{project_id}/assets/{asset_id}/replace-from-library")
def replace_asset_from_library(project_id: str, asset_id: str, req: LibraryReplaceRequest) -> dict[str, Any]:
    path = project_dir(project_id)
    source_file = resolve_media_path(req.source_path)
    supported_image_ext(source_file)
    return append_asset_file_version(
        path,
        asset_id,
        source_file,
        source="library",
        library_visible_value=False,
    )


@app.post("/api/projects/{project_id}/assets/{asset_id}/upload-replacement")
async def upload_asset_replacement(project_id: str, asset_id: str, file: UploadFile = File(...)) -> dict[str, Any]:
    path = project_dir(project_id)
    ext = supported_image_ext(Path(file.filename or "upload.png"))
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传文件为空")
    with tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}") as temp:
        temp.write(content)
        temp_path = Path(temp.name)
    try:
        return append_asset_file_version(
            path,
            asset_id,
            temp_path,
            source="upload",
            library_visible_value=False,
        )
    finally:
        temp_path.unlink(missing_ok=True)


@app.post("/api/projects/{project_id}/assets/{asset_id}/versions/{version}/activate")
def activate_asset(project_id: str, asset_id: str, version: int) -> dict[str, Any]:
    path = project_dir(project_id)
    activate_asset_version(path, asset_id, version)
    return enrich_project(read_project(path))


@app.post("/api/projects/{project_id}/clips/generate")
def generate_clips(project_id: str) -> dict[str, str]:
    project_dir(project_id)
    return run_background(project_id, "clips_generate", generate_all_clips)


def migrate_shot_project_data(path: Path, renames: list[tuple[str, str]]) -> None:
    """按 (旧镜号, 新镜号) 倒序迁移 clips 目录与 project.json 键。"""
    if not renames:
        return
    clips_dir = path / "clips"

    def mutate(data: dict[str, Any]) -> None:
        for old_id, new_id in renames:
            old_folder = clips_dir / old_id
            new_folder = clips_dir / new_id
            if old_folder.is_dir():
                if new_folder.exists():
                    raise RuntimeError(f"clips 目录冲突：{new_folder}")
                old_folder.rename(new_folder)

            clips = data.setdefault("clips", {})
            if old_id in clips:
                clip = clips.pop(old_id)
                clip["shot_id"] = new_id
                for version in clip.get("versions", []):
                    path_value = version.get("path")
                    if path_value:
                        version["path"] = path_value.replace(f"clips/{old_id}/", f"clips/{new_id}/")
                clips[new_id] = clip

            overrides = data.setdefault("shot_overrides", {})
            if old_id in overrides:
                overrides[new_id] = overrides.pop(old_id)

            tasks = data.setdefault("tasks", {})
            old_task = f"clip_{old_id}"
            new_task = f"clip_{new_id}"
            if old_task in tasks:
                tasks[new_task] = tasks.pop(old_task)

        rename_map = {old_id: new_id for old_id, new_id in renames}
        transitions = data.setdefault("transitions", {})
        migrated_transitions = {}
        for key, value in transitions.items():
            from_id = rename_map.get(value.get("from_shot_id"), value.get("from_shot_id"))
            to_id = rename_map.get(value.get("to_shot_id"), value.get("to_shot_id"))
            if from_id and to_id:
                migrated = {**value, "from_shot_id": from_id, "to_shot_id": to_id}
                migrated_transitions[cinematic.transition_key(from_id, to_id)] = migrated
            else:
                migrated_transitions[key] = value
        data["transitions"] = migrated_transitions

    update_project(path, mutate)


@app.post("/api/projects/{project_id}/shots/insert")
def insert_shot(project_id: str, req: ShotInsert) -> dict[str, Any]:
    path = project_dir(project_id)
    storyboard = path / "storyboard.md"
    if not storyboard.is_file():
        raise HTTPException(status_code=400, detail="请先生成或保存故事版")

    content = storyboard.read_text(encoding="utf-8")
    existing_ids = storyboard_edit.list_shot_ids(content)
    if req.after_shot_id and req.after_shot_id not in existing_ids:
        raise HTTPException(status_code=404, detail=f"未找到分镜 {req.after_shot_id}")

    duration = clamp_shot_duration(req.duration_sec)
    _, renames = storyboard_edit.insert_index_and_renames(req.after_shot_id, existing_ids)

    try:
        migrate_shot_project_data(path, renames)
        new_content, new_shot_id = storyboard_edit.insert_shot(
            content,
            req.after_shot_id,
            duration_sec=duration,
            narration=req.narration,
            prompt=req.prompt,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    storyboard.write_text(new_content, encoding="utf-8")
    sync_storyboard_state(path)

    prompt_text = req.prompt.strip() or storyboard_edit.default_prompt(new_content, req.narration)
    update_project(
        path,
        lambda data: data.setdefault("clips", {}).setdefault(
            new_shot_id,
            {
                "shot_id": new_shot_id,
                "prompt": prompt_text,
                "current_version": None,
                "versions": [],
                "status": "pending",
            },
        ),
    )
    append_log(path, f"已插入分镜 {new_shot_id}（位于 {req.after_shot_id or '最前'} 之后）")
    return enrich_project(read_project(path))


def remove_shot_project_data(path: Path, shot_id: str) -> None:
    clips_dir = path / "clips" / shot_id
    if clips_dir.is_dir():
        deleted_dir = path / "deleted-shots"
        deleted_dir.mkdir(exist_ok=True)
        target = deleted_dir / f"{shot_id}-deleted-{time.strftime('%Y%m%d-%H%M%S')}"
        if target.exists():
            target = deleted_dir / f"{shot_id}-deleted-{time.strftime('%Y%m%d-%H%M%S')}-{uuid4().hex[:4]}"
        clips_dir.rename(target)

    def mutate(data: dict[str, Any]) -> None:
        data.setdefault("clips", {}).pop(shot_id, None)
        data.setdefault("shot_overrides", {}).pop(shot_id, None)
        data.setdefault("tasks", {}).pop(f"clip_{shot_id}", None)
        transitions = data.setdefault("transitions", {})
        data["transitions"] = {
            key: value
            for key, value in transitions.items()
            if value.get("from_shot_id") != shot_id and value.get("to_shot_id") != shot_id
        }

    update_project(path, mutate)


@app.delete("/api/projects/{project_id}/shots/{shot_id}")
def delete_shot(project_id: str, shot_id: str) -> dict[str, Any]:
    path = project_dir(project_id)
    storyboard = path / "storyboard.md"
    if not storyboard.is_file():
        raise HTTPException(status_code=400, detail="请先生成或保存故事版")

    content = storyboard.read_text(encoding="utf-8")
    existing_ids = storyboard_edit.list_shot_ids(content)
    if shot_id not in existing_ids:
        raise HTTPException(status_code=404, detail=f"未找到分镜 {shot_id}")
    if len(existing_ids) <= 1:
        raise HTTPException(status_code=400, detail="至少保留一个分镜，无法删除")

    renames = storyboard_edit.delete_renames(shot_id, existing_ids)
    try:
        remove_shot_project_data(path, shot_id)
        migrate_shot_project_data(path, renames)
        new_content = storyboard_edit.delete_shot(content, shot_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    storyboard.write_text(new_content, encoding="utf-8")
    sync_storyboard_state(path)
    append_log(path, f"已删除分镜 {shot_id}")
    return enrich_project(read_project(path))


@app.put("/api/projects/{project_id}/shots/{shot_id}")
def update_shot(project_id: str, shot_id: str, req: ShotUpdate) -> dict[str, Any]:
    path = project_dir(project_id)
    sync_storyboard_state(path)
    data = read_project(path)
    if not any(shot.get("shot_id") == shot_id for shot in data.get("shots", [])):
        raise HTTPException(status_code=404, detail=f"未找到分镜 {shot_id}")
    duration = clamp_shot_duration(req.duration_sec)
    data.setdefault("shot_overrides", {})[shot_id] = {"duration_sec": duration}
    data["shots"] = [
        {
            **shot,
            "duration_sec": duration,
            "api_duration": clamp_clip_duration(duration),
            "long_shot": duration > CLIP_MAX_DURATION or shot.get("long_shot", False),
        }
        if shot.get("shot_id") == shot_id
        else shot
        for shot in data.get("shots", [])
    ]
    write_project(path, data)
    append_log(path, f"{shot_id} 时长已更新为 {duration}s")
    return enrich_project(read_project(path))


@app.post("/api/projects/{project_id}/clips/{shot_id}/regenerate")
def regenerate_clip(project_id: str, shot_id: str, req: PromptUpdate) -> dict[str, str]:
    project_dir(project_id)
    return run_background(project_id, f"clip_{shot_id}", lambda path: generate_clip_version(path, shot_id, req.prompt))


@app.post("/api/projects/{project_id}/clips/{shot_id}/poll")
def poll_clip(project_id: str, shot_id: str) -> dict[str, str]:
    project_dir(project_id)
    return run_background(project_id, f"clip_{shot_id}", lambda path: poll_remote_clip(path, shot_id))


@app.post("/api/projects/{project_id}/clips/{shot_id}/versions/{version}/activate")
def activate_clip(project_id: str, shot_id: str, version: int) -> dict[str, Any]:
    path = project_dir(project_id)
    activate_clip_version(path, shot_id, version)
    return enrich_project(read_project(path))


@app.post("/api/projects/{project_id}/compose")
def compose(project_id: str) -> dict[str, str]:
    project_dir(project_id)
    return run_background(project_id, "compose", compose_project)


@app.get("/api/projects/{project_id}/api-requests")
def api_requests(project_id: str, limit: int = 40) -> dict[str, Any]:
    path = project_dir(project_id)
    return {"requests": read_api_requests(path, limit=limit)}


@app.get("/media/{file_path:path}")
def media(file_path: str) -> FileResponse:
    return FileResponse(resolve_media_path(file_path))
