from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel


@dataclass
class VerifyResult:
    passed: bool
    issues: list[str] = field(default_factory=list)
    retry_hint: str | None = None

    @classmethod
    def ok(cls) -> VerifyResult:
        return cls(passed=True)

    @classmethod
    def fail(cls, issues: list[str], retry_hint: str | None = None) -> VerifyResult:
        return cls(passed=False, issues=issues, retry_hint=retry_hint or _issues_to_hint(issues))


def _issues_to_hint(issues: list[str]) -> str:
    if not issues:
        return ""
    return "请修复以下问题后重新输出完整 Markdown：\n- " + "\n- ".join(issues)


@dataclass
class ProjectContext:
    """Capability 执行上下文：项目路径 + 可选 project.json 快照。"""

    project_path: Path
    project_id: str
    data: dict[str, Any] | None = None


@runtime_checkable
class Capability(Protocol):
    id: str

    def execute(self, ctx: ProjectContext, **kwargs: Any) -> Any: ...

    def verify(self, ctx: ProjectContext, output: Any) -> VerifyResult: ...
