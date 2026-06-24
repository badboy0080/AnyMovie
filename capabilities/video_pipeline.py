from __future__ import annotations

from pathlib import Path
from typing import Any

from capabilities.base import ProjectContext, VerifyResult
from backend.project_store import append_api_request, append_log, read_project, rel, set_task, write_project
from capabilities.storyboard import generate_storyboard_with_ark
from capabilities.storyboard_constraints import describe_project_constraints
from seedance import video_analyze
from seedance import video_sources


def project_source_dir(path: Path) -> Path:
    folder = path / "source"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def resolve_source_video_path(data: dict[str, Any], root: Path) -> Path | None:
    rel_path = data.get("source_video_path")
    if not rel_path:
        return None
    target = (root / rel_path).resolve()
    if target.is_file():
        return target
    return None


class VideoDownloadCapability:
    id = "video.download"

    def execute(self, ctx: ProjectContext, **kwargs: Any) -> Path:
        data = ctx.data or read_project(ctx.project_path)
        source_url = kwargs.get("url") or data.get("source_video_url") or ""
        if not source_url:
            raise RuntimeError("缺少视频链接")
        source_dir = project_source_dir(ctx.project_path)
        set_task(ctx.project_path, "video_to_storyboard", "running", "正在下载视频…")
        append_log(ctx.project_path, f"开始下载视频：{source_url}")
        append_api_request(
            ctx.project_path,
            {"stage": "video_download", "url": source_url, "status": "submitted"},
        )
        try:
            result = video_sources.download_video(source_url, source_dir)
        except Exception as exc:
            append_api_request(
                ctx.project_path,
                {"stage": "video_download", "url": source_url, "status": "failed", "error": str(exc)},
            )
            raise RuntimeError(f"视频下载失败：{exc}") from exc
        data = read_project(ctx.project_path)
        data["source_platform"] = result.platform
        data["source_video_url"] = result.url
        data["source_video_path"] = rel(result.video_path)
        if not data.get("title") or data.get("title") == data.get("id", "").rsplit("-", 1)[0]:
            data["title"] = result.title[:80] or data.get("title", "未命名项目")
        data.setdefault("video_analysis", {})["source_title"] = result.title
        data["video_analysis"]["duration_sec"] = result.duration_sec
        write_project(ctx.project_path, data)
        append_api_request(
            ctx.project_path,
            {
                "stage": "video_download",
                "url": result.url,
                "platform": result.platform,
                "title": result.title,
                "status": "succeeded",
            },
        )
        append_log(ctx.project_path, f"视频已下载：{result.title}")
        return result.video_path

    def verify(self, ctx: ProjectContext, output: Path) -> VerifyResult:
        if output.is_file() and output.stat().st_size > 0:
            return VerifyResult.ok()
        return VerifyResult.fail(["视频文件不存在或为空"])


class VideoAnalyzeCapability:
    id = "video.analyze"

    def execute(self, ctx: ProjectContext, **kwargs: Any) -> str:
        from capabilities.storyboard import load_ark_key

        data = ctx.data or read_project(ctx.project_path)
        api_key = load_ark_key()
        if not api_key:
            raise RuntimeError("未找到 ARK_API_KEY")
        video_path = kwargs.get("video_path")
        if not video_path:
            from backend.paths import ROOT

            video_path = resolve_source_video_path(data, ROOT)
        if not video_path or not Path(video_path).is_file():
            raise RuntimeError("未找到本地视频")
        video_path = Path(video_path)
        source_dir = project_source_dir(ctx.project_path)
        set_task(ctx.project_path, "video_to_storyboard", "running", "正在 AI 分析视频…")
        append_log(ctx.project_path, "开始视频内容分析")
        append_api_request(
            ctx.project_path,
            {"stage": "video_analyze", "model": video_analyze.video_model(), "status": "submitted"},
        )
        try:
            analysis = video_analyze.analyze_video_file(
                api_key,
                video_path,
                work_dir=source_dir,
                extra_instruction=describe_project_constraints(data),
            )
        except Exception as exc:
            append_api_request(
                ctx.project_path,
                {"stage": "video_analyze", "status": "failed", "error": str(exc)},
            )
            raise
        analysis_path = source_dir / "analysis.md"
        analysis_path.write_text(analysis.text, encoding="utf-8")
        data = read_project(ctx.project_path)
        data["video_analysis"] = {
            **(data.get("video_analysis") or {}),
            "model": analysis.model,
            "file_id": analysis.file_id,
            "fps": analysis.fps,
            "preview": analysis.text[:1200],
            "path": rel(analysis_path),
        }
        write_project(ctx.project_path, data)
        append_api_request(
            ctx.project_path,
            {
                "stage": "video_analyze",
                "model": analysis.model,
                "status": "succeeded",
                "response_preview": analysis.text[:1200],
            },
        )
        append_log(ctx.project_path, "视频分析完成")
        return analysis.text

    def verify(self, ctx: ProjectContext, output: str) -> VerifyResult:
        from backend.project_store import read_project
        from capabilities.storyboard import looks_like_storyboard, verify_storyboard_content

        if not output or len(output.strip()) < 100:
            return VerifyResult.fail(["视频分析结果过短或为空"])
        if looks_like_storyboard(output):
            data = read_project(ctx.project_path)
            return verify_storyboard_content(output, data)
        return VerifyResult.fail(["输出不是标准故事版结构，将回退文本 LLM 生成"])


class ScriptFromAnalysisCapability:
    id = "script.from_analysis"

    def execute(self, ctx: ProjectContext, **kwargs: Any) -> str:
        data = ctx.data or read_project(ctx.project_path)
        analysis = kwargs.get("analysis") or ""
        if not analysis:
            analysis_path = ctx.project_path / "source" / "analysis.md"
            if analysis_path.is_file():
                analysis = analysis_path.read_text(encoding="utf-8")
        platform = data.get("source_platform") or video_sources.PLATFORM_UNKNOWN
        source_url = data.get("source_video_url") or ""
        script = video_sources.build_script_from_analysis(
            analysis,
            title=data.get("title", "未命名项目"),
            platform=platform,
            source_url=source_url,
        )
        (ctx.project_path / "script.txt").write_text(script, encoding="utf-8")
        return script

    def verify(self, ctx: ProjectContext, output: str) -> VerifyResult:
        if len(output.strip()) > 50:
            return VerifyResult.ok()
        return VerifyResult.fail(["剧本过短或为空"])
