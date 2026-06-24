from __future__ import annotations

from pathlib import Path

from backend.project_store import now


def append_loop_iteration(
    memory_path: Path,
    *,
    capability_id: str,
    run_id: str,
    iteration: int,
    passed: bool,
    issues: list[str],
    retry_hint: str | None,
) -> None:
    memory_path.parent.mkdir(parents=True, exist_ok=True)
    header = memory_path.exists()
    with memory_path.open("a", encoding="utf-8") as fh:
        if not header:
            fh.write(f"# Loop Run: {capability_id}\n\n")
            fh.write(f"- run_id: `{run_id}`\n\n")
        fh.write(f"## Iteration {iteration} @ {now()}\n\n")
        fh.write(f"- **passed**: {passed}\n")
        if issues:
            fh.write("- **issues**:\n")
            for issue in issues:
                fh.write(f"  - {issue}\n")
        if retry_hint:
            fh.write(f"- **retry_hint**:\n\n```\n{retry_hint[:2000]}\n```\n")
        fh.write("\n")
