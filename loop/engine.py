from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, TypeVar
from uuid import uuid4

from capabilities.base import VerifyResult

T = TypeVar("T")


@dataclass
class LoopRunResult:
    output: Any
    passed: bool
    iterations: int
    last_issues: list[str] = field(default_factory=list)
    last_output: Any = None
    run_id: str = ""


class LoopEngine:
    """DISCOVER→PLAN→EXECUTE→VERIFY→ITERATE 中的 EXECUTE/VERIFY/ITERATE 引擎。"""

    def __init__(
        self,
        *,
        capability_id: str,
        max_iterations: int = 3,
        memory_path: Path | None = None,
    ) -> None:
        self.capability_id = capability_id
        self.max_iterations = max_iterations
        self.memory_path = memory_path
        self.run_id = uuid4().hex[:12]

    def run_until_pass(
        self,
        execute: Callable[[str | None], T],
        verify: Callable[[T], VerifyResult],
    ) -> LoopRunResult:
        from loop.memory import append_loop_iteration

        retry_hint: str | None = None
        last_output: T | None = None
        last_issues: list[str] = []

        for iteration in range(1, self.max_iterations + 1):
            output = execute(retry_hint)
            last_output = output
            result = verify(output)
            last_issues = result.issues

            if self.memory_path:
                append_loop_iteration(
                    self.memory_path,
                    capability_id=self.capability_id,
                    run_id=self.run_id,
                    iteration=iteration,
                    passed=result.passed,
                    issues=result.issues,
                    retry_hint=retry_hint,
                )

            if result.passed:
                return LoopRunResult(
                    output=output,
                    passed=True,
                    iterations=iteration,
                    last_issues=[],
                    last_output=output,
                    run_id=self.run_id,
                )

            retry_hint = result.retry_hint
            time.sleep(0.1)

        return LoopRunResult(
            output=last_output,
            passed=False,
            iterations=self.max_iterations,
            last_issues=last_issues,
            last_output=last_output,
            run_id=self.run_id,
        )
