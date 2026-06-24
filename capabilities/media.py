from __future__ import annotations

from pathlib import Path
from typing import Any

from capabilities.base import ProjectContext, VerifyResult


class AssetsGenerateCapability:
    id = "assets.generate"

    def execute(self, ctx: ProjectContext, **kwargs: Any) -> dict[str, Any]:
        import backend.app as app_module

        app_module.generate_all_assets(ctx.project_path)
        from backend.project_store import read_project

        return read_project(ctx.project_path).get("assets", {})

    def verify(self, ctx: ProjectContext, output: dict[str, Any]) -> VerifyResult:
        from backend.project_store import read_project

        data = read_project(ctx.project_path)
        assets = data.get("assets") or output or {}
        issues: list[str] = []
        for asset_id, asset in assets.items():
            if asset.get("archived"):
                continue
            versions = asset.get("versions") or []
            current = asset.get("current_version")
            if not versions or not current:
                issues.append(f"{asset_id} 缺少可用版本")
                continue
            version = next((v for v in versions if v.get("version") == current), None)
            path_str = (version or {}).get("path")
            if not path_str:
                issues.append(f"{asset_id} 无有效文件路径")
                continue
            from backend.paths import ROOT

            if not (ROOT / path_str).is_file():
                issues.append(f"{asset_id} 文件不存在: {path_str}")
        if not assets:
            issues.append("项目中没有待校验的资产")
        if not issues:
            return VerifyResult.ok()
        return VerifyResult.fail(issues)


class ClipsGenerateCapability:
    id = "clips.generate"

    def execute(self, ctx: ProjectContext, **kwargs: Any) -> dict[str, Any]:
        import backend.app as app_module

        app_module.generate_all_clips(ctx.project_path)
        from backend.project_store import read_project

        return read_project(ctx.project_path).get("clips", {})

    def verify(self, ctx: ProjectContext, output: dict[str, Any]) -> VerifyResult:
        from backend.project_store import read_project

        data = read_project(ctx.project_path)
        clips = data.get("clips") or output or {}
        shots = data.get("shots") or []
        issues: list[str] = []
        ok_status = {"ready", "succeeded", "done"}
        for shot in shots:
            shot_id = shot.get("shot_id")
            clip = clips.get(shot_id, {})
            if clip.get("status") in ok_status and clip.get("current_version"):
                versions = clip.get("versions") or []
                current = clip.get("current_version")
                version = next((v for v in versions if v.get("version") == current), None)
                if version and version.get("path"):
                    from backend.paths import ROOT

                    if (ROOT / version["path"]).is_file():
                        continue
            issues.append(f"{shot_id} 分镜视频未就绪")
        if not shots:
            issues.append("项目中没有分镜条目")
        if not issues:
            return VerifyResult.ok()
        return VerifyResult.fail(issues)


class ComposeFinalCapability:
    id = "compose.final"

    def execute(self, ctx: ProjectContext, **kwargs: Any) -> Path:
        import backend.app as app_module

        app_module.compose_project(ctx.project_path)
        from backend.project_store import read_project

        data = read_project(ctx.project_path)
        final = data.get("final_video") or {}
        path_str = final.get("path")
        if not path_str:
            raise RuntimeError("合成完成但未找到成片路径")
        from backend.paths import ROOT

        return ROOT / path_str

    def verify(self, ctx: ProjectContext, output: Path) -> VerifyResult:
        import backend.app as app_module

        if not output.is_file():
            return VerifyResult.fail(["成片文件不存在"])
        try:
            app_module.verify_video_file(output, require_audio=False)
        except Exception as exc:
            return VerifyResult.fail([f"成片校验失败: {exc}"])
        return VerifyResult.ok()
