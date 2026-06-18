#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""识别抖音/小红书/B站链接，并通过 yt-dlp 下载视频与 metadata。"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

PLATFORM_BILIBILI = "bilibili"
PLATFORM_DOUYIN = "douyin"
PLATFORM_XIAOHONGSHU = "xiaohongshu"
PLATFORM_UNKNOWN = "unknown"

SUPPORTED_PLATFORMS = {PLATFORM_BILIBILI, PLATFORM_DOUYIN, PLATFORM_XIAOHONGSHU}

BILIBILI_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:bilibili\.com|b23\.tv)/",
    re.IGNORECASE,
)
DOUYIN_RE = re.compile(
    r"(?:https?://)?(?:(?:www|v|m)\.)?(?:douyin\.com|iesdouyin\.com)/",
    re.IGNORECASE,
)
XHS_RE = re.compile(
    r"(?:https?://)?(?:(?:www\.)?xiaohongshu\.com|xhslink\.com)/",
    re.IGNORECASE,
)


@dataclass
class VideoDownloadResult:
    platform: str
    url: str
    title: str
    description: str
    duration_sec: float
    video_path: Path
    metadata: dict


def detect_platform(url: str) -> str:
    text = (url or "").strip()
    if not text:
        return PLATFORM_UNKNOWN
    if BILIBILI_RE.search(text):
        return PLATFORM_BILIBILI
    if DOUYIN_RE.search(text):
        return PLATFORM_DOUYIN
    if XHS_RE.search(text):
        return PLATFORM_XIAOHONGSHU
    return PLATFORM_UNKNOWN


def normalize_url(url: str) -> str:
    text = (url or "").strip()
    if not text:
        return ""
    if not text.startswith(("http://", "https://")):
        text = "https://" + text
    parsed = urlparse(text)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("链接必须以 http:// 或 https:// 开头")
    return text


def ytdlp_executable() -> str:
    custom = os.environ.get("YTDLP_PATH", "").strip()
    if custom:
        return custom
    found = shutil.which("yt-dlp")
    if found:
        return found
    raise RuntimeError(
        "未找到 yt-dlp。请安装 yt-dlp 并加入 PATH，或设置环境变量 YTDLP_PATH。"
        "下载：https://github.com/yt-dlp/yt-dlp/releases"
    )


def max_video_duration_sec() -> int:
    try:
        return max(30, int(os.environ.get("VIDEO_MAX_DURATION_SEC", "600")))
    except ValueError:
        return 600


def build_ytdlp_base_args() -> list[str]:
    args = [
        "--no-playlist",
        "--no-warnings",
        "--no-progress",
        "--socket-timeout",
        "30",
        "-f",
        "bv*+ba/b/best",
        "--merge-output-format",
        "mp4",
    ]
    cookies = os.environ.get("YTDLP_COOKIES_FILE", "").strip()
    if cookies and Path(cookies).is_file():
        args.extend(["--cookies", cookies])
    return args


def fetch_metadata(url: str) -> dict:
    exe = ytdlp_executable()
    cmd = [exe, *build_ytdlp_base_args(), "--dump-single-json", "--skip-download", normalize_url(url)]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "yt-dlp 失败").strip()
        raise RuntimeError(detail[-1200:])
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError("yt-dlp 返回的 metadata 不是合法 JSON") from exc


def download_video(url: str, output_dir: Path, *, filename: str = "source") -> VideoDownloadResult:
    platform = detect_platform(url)
    if platform == PLATFORM_UNKNOWN:
        raise ValueError("暂不支持该链接，请使用 B站 / 抖音 / 小红书链接，或改传本地 mp4")

    normalized = normalize_url(url)
    output_dir.mkdir(parents=True, exist_ok=True)
    dest = output_dir / f"{filename}.mp4"
    if dest.is_file():
        dest.unlink()

    meta = fetch_metadata(normalized)
    duration = float(meta.get("duration") or 0)
    max_duration = max_video_duration_sec()
    if duration and duration > max_duration:
        raise RuntimeError(f"视频时长 {int(duration)} 秒，超过上限 {max_duration} 秒，请换更短视频或改传本地文件")

    exe = ytdlp_executable()
    out_template = str(output_dir / f"{filename}.%(ext)s")
    cmd = [
        exe,
        *build_ytdlp_base_args(),
        "--match-filter",
        f"duration <= {max_duration}",
        "-o",
        out_template,
        normalized,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "yt-dlp 下载失败").strip()
        hint = ""
        if platform in {PLATFORM_DOUYIN, PLATFORM_XIAOHONGSHU}:
            hint = " 抖音/小红书常需配置 YTDLP_COOKIES_FILE；也可改传本地 mp4。"
        raise RuntimeError(detail[-1200:] + hint)

    if not dest.is_file():
        candidates = sorted(output_dir.glob(f"{filename}.*"), key=lambda p: p.stat().st_mtime, reverse=True)
        video_candidates = [p for p in candidates if p.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov"}]
        if not video_candidates:
            raise RuntimeError("yt-dlp 未生成视频文件")
        picked = video_candidates[0]
        if picked != dest:
            picked.replace(dest)

    title = str(meta.get("title") or meta.get("fulltitle") or "未命名视频")
    description = str(meta.get("description") or "")
    return VideoDownloadResult(
        platform=platform,
        url=normalized,
        title=title,
        description=description,
        duration_sec=float(meta.get("duration") or 0),
        video_path=dest,
        metadata=meta,
    )


def build_script_from_analysis(analysis_text: str, *, title: str, platform: str, source_url: str = "") -> str:
    """把视频分析报告拼成可供故事版 LLM 使用的剧本文本。"""
    header = [
        f"# 视频拆解报告 · {title}",
        "",
        f"- **来源平台**：{platform}",
    ]
    if source_url:
        header.append(f"- **原链接**：{source_url}")
    header.extend(["", "以下内容由视频理解模型根据画面与音频拆解，请据此生成标准故事版 Markdown。", ""])
    return "\n".join(header) + analysis_text.strip() + "\n"
