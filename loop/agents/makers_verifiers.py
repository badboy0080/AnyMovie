from __future__ import annotations

from capabilities.base import ProjectContext, VerifyResult
from capabilities.registry import get_registry


class StoryMakerAgent:
    """EXECUTE：故事版生成（制造者）。"""

    TOOL_IDS = ("storyboard.generate", "storyboard.sync")

    def generate(self, ctx: ProjectContext, **kwargs) -> str:
        return get_registry().run("storyboard.generate", ctx, **kwargs)


class StoryVerifierAgent:
    """VERIFY：纯代码校验（验证者，不调用 LLM 生成）。"""

    TOOL_IDS = ("storyboard.verify",)

    def verify(self, ctx: ProjectContext, content: str) -> VerifyResult:
        return get_registry().verify("storyboard.verify", ctx, content)


class MediaMakerAgent:
    """EXECUTE：资产生图 / 分镜 / 合成。"""

    TOOL_IDS = ("assets.generate", "clips.generate", "compose.final")

    def run(self, capability_id: str, ctx: ProjectContext, **kwargs):
        if capability_id not in self.TOOL_IDS:
            raise ValueError(f"MediaMaker 不允许调用: {capability_id}")
        return get_registry().run(capability_id, ctx, **kwargs)


class MediaVerifierAgent:
    """VERIFY：媒体文件存在性与 metadata 校验。"""

    TOOL_IDS = ("assets.generate", "clips.generate", "compose.final")

    def verify(self, capability_id: str, ctx: ProjectContext, output) -> VerifyResult:
        if capability_id not in self.TOOL_IDS:
            raise ValueError(f"MediaVerifier 不允许校验: {capability_id}")
        return get_registry().verify(capability_id, ctx, output)
