#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""火山方舟 Files API + Responses API 视频理解。"""

from __future__ import annotations

import json
import mimetypes
import os
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VIDEO_ANALYSIS_PROMPT = ROOT / "config" / "video_analysis_prompt.md"
ARK_BASE = os.environ.get("ARK_BASE_URL", "https://ark.cn-beijing.volces.com")
DEFAULT_VIDEO_MODEL = "doubao-seed-2-0-pro-260215"
MAX_UPLOAD_BYTES = 512 * 1024 * 1024


@dataclass
class VideoAnalysisResult:
    text: str
    model: str
    file_id: str
    fps: float
    video_path: Path


def load_analysis_prompt() -> str:
    if VIDEO_ANALYSIS_PROMPT.is_file():
        return VIDEO_ANALYSIS_PROMPT.read_text(encoding="utf-8")
    return "请拆解该视频的分镜、台词、风格与节奏，输出 Markdown 报告。"


def video_model() -> str:
    return os.environ.get("ARK_VIDEO_MODEL", DEFAULT_VIDEO_MODEL).strip() or DEFAULT_VIDEO_MODEL


def video_fps() -> float:
    try:
        return max(0.25, min(4.0, float(os.environ.get("ARK_VIDEO_FPS", "1"))))
    except ValueError:
        return 1.0


def ensure_uploadable_video(video_path: Path, work_dir: Path) -> Path:
    """若超过 512MB，用 ffmpeg 压缩后再上传。"""
    video_path = Path(video_path)
    if not video_path.is_file():
        raise FileNotFoundError(f"视频不存在: {video_path}")
    if video_path.stat().st_size <= MAX_UPLOAD_BYTES:
        return video_path

    work_dir.mkdir(parents=True, exist_ok=True)
    compressed = work_dir / "source_compressed.mp4"
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(video_path),
        "-vf",
        "scale='min(1280,iw)':-2",
        "-c:v",
        "libx264",
        "-crf",
        "28",
        "-preset",
        "veryfast",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        str(compressed),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError((result.stderr or "ffmpeg 压缩失败")[-1200:])
    if not compressed.is_file():
        raise RuntimeError("ffmpeg 未生成压缩文件")
    if compressed.stat().st_size > MAX_UPLOAD_BYTES:
        raise RuntimeError("压缩后仍超过 512MB，请上传更短视频")
    return compressed


def _api_request(
    api_key: str,
    method: str,
    path: str,
    *,
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 300,
) -> dict:
    url = f"{ARK_BASE.rstrip('/')}{path}"
    req_headers = {"Authorization": f"Bearer {api_key}"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, method=method, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"方舟 API 失败 HTTP {exc.code}: {detail[:1200]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"方舟 API 网络错误: {exc.reason}") from exc


def upload_video_file(api_key: str, video_path: Path, *, fps: float | None = None) -> str:
    fps_value = fps if fps is not None else video_fps()
    mime = mimetypes.guess_type(str(video_path))[0] or "video/mp4"
    boundary = "----VideoAnalyzeBoundary7MA4YWxk"

    with video_path.open("rb") as fp:
        file_bytes = fp.read()

    parts: list[bytes] = []
    parts.append(f"--{boundary}\r\n".encode())
    parts.append(b'Content-Disposition: form-data; name="purpose"\r\n\r\n')
    parts.append(b"user_data\r\n")
    parts.append(f"--{boundary}\r\n".encode())
    parts.append(
        f'Content-Disposition: form-data; name="preprocess_configs[video][fps]"\r\n\r\n'.encode()
    )
    parts.append(f"{fps_value}\r\n".encode())
    parts.append(f"--{boundary}\r\n".encode())
    parts.append(
        f'Content-Disposition: form-data; name="file"; filename="{video_path.name}"\r\n'.encode()
    )
    parts.append(f"Content-Type: {mime}\r\n\r\n".encode())
    parts.append(file_bytes)
    parts.append(f"\r\n--{boundary}--\r\n".encode())
    body = b"".join(parts)

    data = _api_request(
        api_key,
        "POST",
        "/api/v3/files",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        timeout=600,
    )
    file_id = data.get("id") or data.get("file_id")
    if not file_id:
        raise RuntimeError(f"Files API 未返回 file_id: {json.dumps(data, ensure_ascii=False)[:500]}")
    return str(file_id)


def analyze_with_responses(api_key: str, file_id: str, instruction: str, *, model: str | None = None) -> str:
    model_name = model or video_model()
    body = {
        "model": model_name,
        "input": [
            {
                "role": "user",
                "content": [
                    {"type": "input_video", "file_id": file_id},
                    {"type": "input_text", "text": instruction},
                ],
            }
        ],
    }
    data = _api_request(
        api_key,
        "POST",
        "/api/v3/responses",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        timeout=600,
    )
    return extract_response_text(data)


def extract_response_text(data: dict) -> str:
    if isinstance(data.get("output_text"), str) and data["output_text"].strip():
        return data["output_text"].strip()

    chunks: list[str] = []
    for item in data.get("output") or []:
        if not isinstance(item, dict):
            continue
        for part in item.get("content") or []:
            if not isinstance(part, dict):
                continue
            text = part.get("text") or part.get("output_text")
            if isinstance(text, str) and text.strip():
                chunks.append(text.strip())

    if chunks:
        return "\n\n".join(chunks)

    for choice in data.get("choices") or []:
        message = choice.get("message") or {}
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            return content.strip()
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict):
                    text = part.get("text")
                    if isinstance(text, str) and text.strip():
                        chunks.append(text.strip())
    if chunks:
        return "\n\n".join(chunks)

    raise RuntimeError(f"Responses API 未返回文本: {json.dumps(data, ensure_ascii=False)[:800]}")


def analyze_video_file(
    api_key: str,
    video_path: Path,
    *,
    work_dir: Path | None = None,
    extra_instruction: str = "",
) -> VideoAnalysisResult:
    work = work_dir or video_path.parent
    upload_path = ensure_uploadable_video(video_path, work)
    fps = video_fps()
    model = video_model()
    file_id = upload_video_file(api_key, upload_path, fps=fps)
    instruction = load_analysis_prompt()
    if extra_instruction.strip():
        instruction = instruction + "\n\n补充要求：\n" + extra_instruction.strip()
    text = analyze_with_responses(api_key, file_id, instruction, model=model)
    return VideoAnalysisResult(
        text=text,
        model=model,
        file_id=file_id,
        fps=fps,
        video_path=upload_path,
    )
