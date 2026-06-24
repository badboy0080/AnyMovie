#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Seedance 2.0 批量图生视频：按 xyq_storyboard.md 分镜提交任务、轮询、下载片段。

API 文档：https://www.volcengine.com/docs/82379/1520757?lang=zh

环境变量：
  ARK_API_KEY  火山方舟 API Key（必填）

示例：
  # 预览所有分镜请求（不调用 API）
  python seedance/batch_i2v.py --dry-run

  # 只生成 S1
  python seedance/batch_i2v.py --shots S1

  # 批量生成全部分镜
  python seedance/batch_i2v.py --shots all

  # 继续轮询已有任务
  python seedance/batch_i2v.py --poll-only
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Iterable

# ── 默认配置 ──────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent


def load_ark_api_key() -> None:
    """从进程环境、Windows 用户变量或 .env 文件加载 ARK_API_KEY。"""
    if os.environ.get("ARK_API_KEY"):
        return
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as key:
                val, _ = winreg.QueryValueEx(key, "ARK_API_KEY")
                if val:
                    os.environ["ARK_API_KEY"] = val
                    return
        except OSError:
            pass
    for env_path in (ROOT / ".env", ROOT / "seedance" / ".env"):
        if not env_path.is_file():
            continue
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == "ARK_API_KEY" and v.strip():
                os.environ["ARK_API_KEY"] = v.strip().strip('"').strip("'")
                return


load_ark_api_key()
DEFAULT_STORYBOARD = ROOT / "xyq_storyboard.md"
DEFAULT_IMAGE_DIR = ROOT / "image"
DEFAULT_AUDIO_FILE = ROOT / "image" / "audio.mp3"
DEFAULT_OUTPUT_DIR = ROOT / "xyq_output" / "seedance_clips"
DEFAULT_JOBS_FILE = DEFAULT_OUTPUT_DIR / "jobs.json"
DEFAULT_STYLE = "电影级质感，主体清晰，光源明确，画面比例16:9，无字幕"

ARK_BASE = os.environ.get("ARK_BASE_URL", "https://ark.cn-beijing.volces.com")
CREATE_PATH = "/api/v3/contents/generations/tasks"
MODEL = "doubao-seedance-2-0-260128"

MIN_DURATION = 4
MAX_DURATION = 15

# 本地缺图时，用相近场景顶替（标签 ID 不变，便于提示词对齐）
LOCATION_FALLBACK: dict[str, str] = {
    "L4": "L2",  # 书房缺图 → 暂用号舍暗光内景
    "L5": "L1",  # 殿试考场缺图 → 暂用紫禁城
}

REF_TAG_RE = re.compile(r"<(?:location|role|product)>([RLP]\d+)", re.IGNORECASE)
VOICE_TAG_RE = re.compile(r"<Voice>(V\d+)</Voice>", re.IGNORECASE)
SHOT_HEADER_RE = re.compile(r"### (S\d+)（(\d+)秒）")
VISUAL_RE = re.compile(
    r"### S\d+（\d+秒）\s*\n\s*\*\*旁白\*\*：[^\n]*\n\s*\*\*画面\*\*：(.*?)(?=\n### |\n## 参考|\Z)",
    re.DOTALL,
)


def parse_storyboard_style(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    m = re.search(r"^- \*\*风格\*\*：(.+)$", text, re.MULTILINE)
    return m.group(1).strip() if m else DEFAULT_STYLE


def parse_storyboard_bgm(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    m = re.search(r"### BGM\s*\n\s*(.*?)(?=\n## |\Z)", text, re.DOTALL)
    if not m:
        return ""
    lines = [line.strip() for line in m.group(1).splitlines() if line.strip()]
    return " ".join(lines)


@dataclass
class Shot:
    shot_id: str
    duration_sec: int
    prompt: str
    ref_ids: list[str] = field(default_factory=list)
    voice_ids: list[str] = field(default_factory=list)
    api_duration: int = 0
    refs: list[tuple[str, str]] = field(default_factory=list)  # (asset_id, file_path)
    missing_refs: list[str] = field(default_factory=list)


@dataclass
class Job:
    shot_id: str
    task_id: str = ""
    status: str = "pending"
    video_path: str = ""
    video_url: str = ""
    error: str = ""
    created_at: str = ""


def clamp_duration(seconds: int) -> int:
    return max(MIN_DURATION, min(MAX_DURATION, seconds))


def parse_storyboard_md(path: Path) -> list[Shot]:
    text = path.read_text(encoding="utf-8")
    shots: list[Shot] = []

    # 按 ### Sx 切块
    blocks = re.split(r"(?=### S\d+（\d+秒）)", text)
    for block in blocks:
        header = SHOT_HEADER_RE.search(block)
        if not header:
            continue
        shot_id, dur_str = header.group(1), header.group(2)
        visual_match = re.search(r"\*\*画面\*\*：(.*?)(?=\n### |\n## |\Z)", block, re.DOTALL)
        if not visual_match:
            continue
        prompt = visual_match.group(1).strip()
        ref_ids = []
        seen = set()
        for asset_id in REF_TAG_RE.findall(prompt):
            asset_id = asset_id.upper()
            # R1 为旁白，无参考图，不参与图生视频
            if asset_id == "R1":
                continue
            if asset_id not in seen:
                seen.add(asset_id)
                ref_ids.append(asset_id)
        voice_ids = []
        seen_voices = set()
        for voice_id in VOICE_TAG_RE.findall(prompt):
            voice_id = voice_id.upper()
            if voice_id not in seen_voices:
                seen_voices.add(voice_id)
                voice_ids.append(voice_id)

        duration = int(dur_str)
        shots.append(
            Shot(
                shot_id=shot_id,
                duration_sec=duration,
                prompt=prompt,
                ref_ids=ref_ids,
                voice_ids=voice_ids,
                api_duration=clamp_duration(duration),
            )
        )
    return shots


def resolve_asset_file(image_dir: Path, asset_id: str) -> Path | None:
    """L1 -> image/L1_v2.jpg.jpeg 或 output/L1_名称.png，兼容 .jpg / .jpeg / .png。"""
    candidates = [
        image_dir / f"{asset_id}_v2.png",
        image_dir / f"{asset_id}_v2.jpg.jpeg",
        image_dir / f"{asset_id}_v2.jpg",
        image_dir / f"{asset_id}_v2.jpeg",
        image_dir / f"{asset_id}.jpg",
        image_dir / f"{asset_id}.jpeg",
        image_dir / f"{asset_id}.jpg.jpeg",
    ]
    for p in candidates:
        if p.is_file():
            return p
    for ext in ("png", "jpg", "jpeg"):
        matches = sorted(image_dir.glob(f"{asset_id}_*.{ext}"))
        if matches:
            return matches[0]
    return None


def file_to_base64_data_uri(path: Path, *, default_mime: str = "application/octet-stream") -> str:
    mime, _ = mimetypes.guess_type(str(path))
    if not mime:
        mime = default_mime
    if path.suffix.lower() == ".mp3":
        mime = "audio/mpeg"
    raw = path.read_bytes()
    b64 = base64.standard_b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}"


def attach_reference_files(
    shots: Iterable[Shot],
    image_dir: Path,
    *,
    skip_refs: set[str] | None = None,
) -> None:
    skip_refs = skip_refs or set()
    for shot in shots:
        shot.refs = []
        shot.missing_refs = []
        for asset_id in shot.ref_ids:
            if asset_id in skip_refs:
                print(f"  [SKIP] 跳过参考图 {asset_id}（用户指定或规避审核）")
                continue
            fp = resolve_asset_file(image_dir, asset_id)
            if not fp and asset_id in LOCATION_FALLBACK:
                alt = LOCATION_FALLBACK[asset_id]
                fp = resolve_asset_file(image_dir, alt)
                if fp:
                    print(f"  [FALLBACK] {asset_id} 缺图，使用 {alt} 代替")
            if fp:
                shot.refs.append((asset_id, str(fp)))
            else:
                shot.missing_refs.append(asset_id)


def ratio_orientation_label(ratio: str) -> str:
    return "竖屏" if ratio in {"9:16", "3:4"} else "横屏"


def build_request_body(
    shot: Shot,
    *,
    ratio: str,
    storyboard_style: str,
    bgm: str,
    generate_audio: bool,
    watermark: bool,
    audio_path: Path | None,
    audio_refs: list[tuple[str, Path | str]] | None = None,
) -> dict:
    """组装 Seedance 2.0 创建任务请求体。"""
    ref_hint_parts = []
    if shot.refs:
        labels = [f"图片{i}对应<{aid}>参考素材" for i, (aid, _p) in enumerate(shot.refs, 1)]
        ref_hint_parts.append("参考素材：" + "；".join(labels))
    clean_audio_refs = [
        (voice_id, Path(fp))
        for voice_id, fp in (audio_refs or [])
        if voice_id and Path(fp).is_file()
    ][:3]
    if clean_audio_refs:
        labels = [f"音频{i}对应<Voice>{voice_id}</Voice>音色参考" for i, (voice_id, _fp) in enumerate(clean_audio_refs, 1)]
        ref_hint_parts.append("；".join(labels))
    elif audio_path and audio_path.is_file():
        ref_hint_parts.append("全程使用音频1作为背景音乐，画面节奏与 BGM 情绪配合")
    elif generate_audio:
        audio_hint = bgm or "生成符合画面情绪的电影配乐、环境声，并朗读旁白文字"
        ref_hint_parts.append(audio_hint)

    ref_hint = "。".join(ref_hint_parts) + ("。" if ref_hint_parts else "")

    text = (
        f"{ref_hint}"
        f"{ratio}{ratio_orientation_label(ratio)}，{storyboard_style}，无字幕。"
        f"{shot.prompt}"
    )

    content: list[dict] = [{"type": "text", "text": text}]

    for _asset_id, fp in shot.refs:
        content.append(
            {
                "type": "image_url",
                "image_url": {
                    "url": file_to_base64_data_uri(Path(fp), default_mime="image/jpeg")
                },
                "role": "reference_image",
            }
        )

    if clean_audio_refs and not shot.refs:
        missing = ", ".join(shot.missing_refs) if shot.missing_refs else "无"
        raise RuntimeError(
            "Seedance 2.0 不支持单独传入音频参考；请至少为本镜提供 1 个参考图片或视频。"
            f"（本镜识别到的参考编号：{', '.join(shot.ref_ids) or '无'}；"
            f"缺失或未生成的资产：{missing}）"
        )

    if clean_audio_refs:
        for _voice_id, fp in clean_audio_refs:
            content.append(
                {
                    "type": "audio_url",
                    "audio_url": {
                        "url": file_to_base64_data_uri(fp, default_mime="audio/mpeg")
                    },
                    "role": "reference_audio",
                }
            )

    # 无参考图时不能仅提交 reference_audio（API 会 400）
    use_ref_audio = bool(shot.refs and audio_path and audio_path.is_file())
    if use_ref_audio and not clean_audio_refs:
        content.append(
            {
                "type": "audio_url",
                "audio_url": {
                    "url": file_to_base64_data_uri(audio_path, default_mime="audio/mpeg")
                },
                "role": "reference_audio",
            }
        )

    return {
        "model": MODEL,
        "content": content,
        "ratio": ratio,
        "duration": shot.api_duration,
        # 默认开启音频生成；有 reference_audio 时也必须开启，否则成片可能无音轨
        "generate_audio": True if generate_audio or clean_audio_refs or not use_ref_audio else use_ref_audio,
        "watermark": watermark,
    }


def is_retryable_network_error(exc: BaseException) -> bool:
    if isinstance(exc, (TimeoutError, ssl.SSLError, ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
        return True
    if isinstance(exc, urllib.error.URLError):
        reason = exc.reason
        if isinstance(reason, ssl.SSLError):
            return True
        message = str(reason or exc)
    else:
        message = str(exc)
    tokens = (
        "UNEXPECTED_EOF_WHILE_READING",
        "EOF occurred",
        "Connection reset",
        "Connection aborted",
        "timed out",
        "Temporary failure",
        "Network is unreachable",
    )
    return any(token in message for token in tokens)


def urlopen_with_retry(
    req: urllib.request.Request,
    *,
    timeout: float = 120,
    retries: int = 4,
    backoff: float = 3.0,
    label: str = "请求",
):
    last_exc: BaseException | None = None
    for attempt in range(retries):
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError:
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_exc = exc
            if attempt >= retries - 1 or not is_retryable_network_error(exc):
                raise
            wait = backoff * (attempt + 1)
            print(f"  {label}网络抖动，{wait:.0f}s 后重试 ({attempt + 1}/{retries})…", file=sys.stderr)
            time.sleep(wait)
    if last_exc:
        raise last_exc
    raise RuntimeError(f"{label}失败")


def ark_request(method: str, path: str, body: dict | None = None) -> dict:
    api_key = os.environ.get("ARK_API_KEY", "")
    if not api_key:
        print("错误：请设置环境变量 ARK_API_KEY", file=sys.stderr)
        sys.exit(1)

    url = f"{ARK_BASE.rstrip('/')}{path}"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")

    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urlopen_with_retry(req, timeout=120, label="API") as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code}: {err}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(
            f"网络错误: {e.reason}。"
            " 这通常是网络不稳定导致，请稍后点「继续轮询」或「重新生成」。"
        ) from e
    except (TimeoutError, OSError) as e:
        raise RuntimeError(
            f"网络错误: {e}。"
            " 这通常是网络不稳定导致，请稍后点「继续轮询」或「重新生成」。"
        ) from e


def create_task(
    shot: Shot,
    *,
    audio_path: Path | None = None,
    audio_refs: list[tuple[str, Path | str]] | None = None,
    **kwargs,
) -> str:
    body = build_request_body(shot, audio_path=audio_path, audio_refs=audio_refs, **kwargs)
    resp = ark_request("POST", CREATE_PATH, body)
    task_id = resp.get("id") or resp.get("task_id") or resp.get("data", {}).get("id")
    if not task_id:
        raise RuntimeError(f"未返回 task_id: {json.dumps(resp, ensure_ascii=False)[:500]}")
    return task_id


def query_task(task_id: str) -> dict:
    return ark_request("GET", f"{CREATE_PATH}/{task_id}")


def extract_video_url(task: dict) -> str:
    for key in ("video_url", "url"):
        if isinstance(task.get(key), str):
            return task[key]
    content = task.get("content")
    if isinstance(content, dict):
        for key in ("video_url", "url"):
            if isinstance(content.get(key), str):
                return content[key]
    output = task.get("output")
    if isinstance(output, dict):
        for key in ("video_url", "url"):
            if isinstance(output.get(key), str):
                return output[key]
    # 深度搜索
    def walk(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in ("video_url", "url") and isinstance(v, str) and v.startswith("http"):
                    return v
                found = walk(v)
                if found:
                    return found
        elif isinstance(obj, list):
            for item in obj:
                found = walk(item)
                if found:
                    return found
        return None

    return walk(task) or ""


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "seedance-batch/1.0"})
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    try:
        with urlopen_with_retry(req, timeout=600, retries=5, backoff=4.0, label="下载") as resp:
            tmp.write_bytes(resp.read())
    except urllib.error.URLError as e:
        raise RuntimeError(
            f"下载视频失败: {e.reason}。"
            " 任务可能已在云端完成，请点「继续轮询」重试下载。"
        ) from e
    except (TimeoutError, OSError) as e:
        raise RuntimeError(
            f"下载视频失败: {e}。"
            " 任务可能已在云端完成，请点「继续轮询」重试下载。"
        ) from e
    tmp.replace(dest)


def poll_until_done(task_id: str, interval: float = 10.0, timeout: float = 3600.0) -> dict:
    start = time.time()
    while True:
        task = query_task(task_id)
        status = (task.get("status") or task.get("task_status") or "").lower()
        if status in ("succeeded", "success", "completed"):
            return task
        if status in ("failed", "error", "cancelled", "canceled"):
            err = task.get("error") or task.get("message") or json.dumps(task, ensure_ascii=False)[:300]
            raise RuntimeError(f"任务失败 ({status}): {err}")
        if time.time() - start > timeout:
            raise RuntimeError(f"轮询超时 ({timeout}s)，最后状态: {status or 'unknown'}")
        print(f"  任务 {task_id} 状态: {status or 'running'}，{interval}s 后重试…")
        time.sleep(interval)


def load_jobs(path: Path) -> dict[str, Job]:
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {k: Job(**v) for k, v in data.items()}


def save_jobs(path: Path, jobs: dict[str, Job]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({k: asdict(v) for k, v in jobs.items()}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def run_batch(args: argparse.Namespace) -> None:
    storyboard = Path(args.storyboard)
    image_dir = Path(args.image_dir)
    audio_path = Path(args.audio_file)
    output_dir = Path(args.output_dir)
    jobs_file = Path(args.jobs_file)

    if not storyboard.is_file():
        print(f"错误：找不到分镜文件 {storyboard}", file=sys.stderr)
        sys.exit(1)
    if not image_dir.is_dir():
        print(f"错误：找不到图片目录 {image_dir}", file=sys.stderr)
        sys.exit(1)
    if not args.no_reference_audio and not audio_path.is_file():
        print(f"错误：找不到参考音频 {audio_path}", file=sys.stderr)
        sys.exit(1)
    ref_audio = None if args.no_reference_audio else audio_path

    skip_refs = {x.strip().upper() for x in args.skip_refs.split(",") if x.strip()}
    all_shots = parse_storyboard_md(storyboard)
    storyboard_style = args.style.strip() or parse_storyboard_style(storyboard)
    bgm = args.bgm.strip() or parse_storyboard_bgm(storyboard)
    attach_reference_files(all_shots, image_dir, skip_refs=skip_refs)

    if args.shots == "all":
        selected = all_shots
    else:
        wanted = {s.strip().upper() for s in args.shots.split(",")}
        selected = [s for s in all_shots if s.shot_id in wanted]
        missing = wanted - {s.shot_id for s in selected}
        if missing:
            print(f"警告：未找到分镜 {', '.join(sorted(missing))}", file=sys.stderr)

    jobs = load_jobs(jobs_file)

    print(f"分镜数: {len(selected)} | 图片目录: {image_dir} | 输出: {output_dir}")
    print(f"视频风格: {storyboard_style}")
    if bgm:
        print(f"BGM/音效: {bgm}")
    print()

    for shot in selected:
        print(f"── {shot.shot_id} ──")
        print(f"  原时长: {shot.duration_sec}s → API时长: {shot.api_duration}s")
        print(f"  参考图: {', '.join(shot.ref_ids) or '（无标签，纯文生视频）'}")
        if shot.missing_refs:
            print(f"  [WARN] 缺少本地参考图: {', '.join(shot.missing_refs)}")
        if shot.refs:
            print(f"  已匹配文件: {', '.join(Path(p).name for _, p in shot.refs)}")
        if ref_audio:
            print(f"  参考音频: {ref_audio.name}")

        body_preview = build_request_body(
            shot,
            ratio=args.ratio,
            storyboard_style=storyboard_style,
            bgm=bgm,
            generate_audio=args.generate_audio,
            watermark=args.watermark,
            audio_path=ref_audio,
        )
        # 预览时不打印 base64 全文
        preview = json.loads(json.dumps(body_preview, ensure_ascii=False))
        for item in preview.get("content", []):
            url_key = None
            if item.get("type") == "image_url":
                url_key = "image_url"
            elif item.get("type") == "audio_url":
                url_key = "audio_url"
            if url_key:
                url = item[url_key]["url"]
                item[url_key]["url"] = url[:60] + f"...({len(url)} chars base64)"
        print(f"  请求预览: {json.dumps(preview, ensure_ascii=False)[:400]}…")

        if args.dry_run:
            print()
            continue

        job = jobs.get(shot.shot_id, Job(shot_id=shot.shot_id))
        if args.force or (job.status == "failed" and not args.poll_only):
            job = Job(shot_id=shot.shot_id)

        if args.poll_only and not job.task_id:
            print("  跳过：无已有 task_id\n")
            continue

        try:
            if not args.poll_only and not job.task_id:
                task_id = create_task(
                    shot,
                    ratio=args.ratio,
                    storyboard_style=storyboard_style,
                    bgm=bgm,
                    generate_audio=args.generate_audio,
                    watermark=args.watermark,
                    audio_path=ref_audio,
                )
                job.task_id = task_id
                job.status = "submitted"
                job.created_at = time.strftime("%Y-%m-%d %H:%M:%S")
                jobs[shot.shot_id] = job
                save_jobs(jobs_file, jobs)
                print(f"  已提交 task_id={task_id}")

            if job.task_id and job.status != "succeeded":
                task = poll_until_done(job.task_id, interval=args.interval, timeout=args.timeout)
                video_url = extract_video_url(task)
                if not video_url:
                    raise RuntimeError("任务成功但未找到 video_url")
                job.video_url = video_url
                dest = output_dir / f"{shot.shot_id}_{shot.api_duration}s.mp4"
                download_file(video_url, dest)
                job.video_path = str(dest)
                job.status = "succeeded"
                jobs[shot.shot_id] = job
                save_jobs(jobs_file, jobs)
                print(f"  [OK] 已下载: {dest}")

        except Exception as e:
            job.status = "failed"
            job.error = str(e)
            jobs[shot.shot_id] = job
            save_jobs(jobs_file, jobs)
            print(f"  [FAIL] {e}", file=sys.stderr)
            if args.stop_on_error:
                sys.exit(1)
        print()

    # 汇总
    ok = sum(1 for j in jobs.values() if j.status == "succeeded")
    print(f"完成: {ok}/{len(selected)} 成功 | 任务记录: {jobs_file}")


def main():
    parser = argparse.ArgumentParser(description="Seedance 2.0 分镜批量图生视频")
    parser.add_argument("--storyboard", default=str(DEFAULT_STORYBOARD), help="分镜 Markdown 路径")
    parser.add_argument("--image-dir", default=str(DEFAULT_IMAGE_DIR), help="参考图目录")
    parser.add_argument(
        "--audio-file",
        default=str(DEFAULT_AUDIO_FILE),
        help="参考音频（reference_audio），默认 image/audio.mp3",
    )
    parser.add_argument(
        "--no-reference-audio",
        action="store_true",
        help="不附带 reference_audio（默认每镜都带 audio.mp3）",
    )
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="视频输出目录")
    parser.add_argument("--jobs-file", default=str(DEFAULT_JOBS_FILE), help="任务状态 JSON")
    parser.add_argument("--shots", default="all", help="分镜号，逗号分隔，如 S1,S2 或 all")
    parser.add_argument("--ratio", default="16:9", help="画面比例")
    parser.add_argument("--style", default="", help="临时覆盖视频整体风格；默认读取故事板「风格」字段")
    parser.add_argument("--bgm", default="", help="临时覆盖 BGM/音效描述；默认读取故事板 BGM 段落")
    parser.add_argument(
        "--generate-audio",
        action="store_true",
        help="强制 generate_audio=true（默认：有 reference_audio 时自动开启）",
    )
    parser.add_argument("--force", action="store_true", help="忽略已有任务记录，重新生成")
    parser.add_argument(
        "--skip-refs",
        default="",
        help="跳过指定参考图 ID，逗号分隔，如 R2（规避真人脸审核）",
    )
    parser.add_argument("--watermark", action="store_true", help="是否加水印")
    parser.add_argument("--dry-run", action="store_true", help="只解析分镜并打印请求，不调用 API")
    parser.add_argument("--poll-only", action="store_true", help="只轮询 jobs.json 里已有 task")
    parser.add_argument("--interval", type=float, default=10.0, help="轮询间隔秒")
    parser.add_argument("--timeout", type=float, default=3600.0, help="单任务轮询超时秒")
    parser.add_argument("--stop-on-error", action="store_true", help="任一分镜失败则退出")
    args = parser.parse_args()
    run_batch(args)


if __name__ == "__main__":
    main()
