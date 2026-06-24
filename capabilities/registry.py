from __future__ import annotations

from typing import Any

from capabilities.base import Capability, ProjectContext, VerifyResult
from capabilities.director import DirectorPlanCapability, DirectorVerifyPlanCapability
from capabilities.media import AssetsGenerateCapability, ClipsGenerateCapability, ComposeFinalCapability
from capabilities.storyboard import (
    StoryboardFromVideoAnalysisCapability,
    StoryboardGenerateCapability,
    StoryboardVerifyCapability,
)
from capabilities.video_pipeline import ScriptFromAnalysisCapability, VideoAnalyzeCapability, VideoDownloadCapability


class CapabilityRegistry:
    def __init__(self) -> None:
        self._caps: dict[str, Capability] = {}

    def register(self, cap: Capability) -> None:
        self._caps[cap.id] = cap

    def get(self, capability_id: str) -> Capability:
        if capability_id not in self._caps:
            raise KeyError(f"未知 capability: {capability_id}")
        return self._caps[capability_id]

    def list_ids(self) -> list[str]:
        return sorted(self._caps)

    def run(self, capability_id: str, ctx: ProjectContext, **kwargs: Any) -> Any:
        cap = self.get(capability_id)
        return cap.execute(ctx, **kwargs)

    def verify(self, capability_id: str, ctx: ProjectContext, output: Any) -> VerifyResult:
        cap = self.get(capability_id)
        return cap.verify(ctx, output)


def build_registry() -> CapabilityRegistry:
    registry = CapabilityRegistry()
    for cap in (
        VideoDownloadCapability(),
        VideoAnalyzeCapability(),
        ScriptFromAnalysisCapability(),
        StoryboardFromVideoAnalysisCapability(),
        StoryboardGenerateCapability(),
        StoryboardVerifyCapability(),
        DirectorPlanCapability(),
        DirectorVerifyPlanCapability(),
        AssetsGenerateCapability(),
        ClipsGenerateCapability(),
        ComposeFinalCapability(),
    ):
        registry.register(cap)
    return registry


_REGISTRY: CapabilityRegistry | None = None


def get_registry() -> CapabilityRegistry:
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = build_registry()
    return _REGISTRY
