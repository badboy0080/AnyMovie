from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from capabilities.base import ProjectContext, VerifyResult
from backend.director_apply import apply_director_plan, verify_director_plan
from backend.paths import DIRECTOR_PLANNER_PROMPT, ROOT
from loop.engine import LoopEngine
from loop.knowledge.retriever import DirectorKnowledgeRetriever
from seedance import batch_i2v, cinematic


JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)


def _parse_plan_json(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if not text:
        raise ValueError("导演规划输出为空")
    fence = JSON_BLOCK_RE.search(text)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        text = text[start : end + 1]
    payload = json.loads(text)
    if not isinstance(payload, dict):
        raise ValueError("导演规划必须是 JSON 对象")
    return payload


def _extract_plot_keywords(script: str, storyboard: str) -> list[str]:
    keywords = ["危机", "追逐", "英雄", "紧张", "爆发", "抒情", "浪漫", "孤独", "悬疑", "对决", "出场", "结尾"]
    blob = f"{script}\n{storyboard}"
    return [word for word in keywords if word in blob]


def _build_preset_catalog(presets: dict[str, Any]) -> str:
    lines = ["可用 presets 摘要（规划时 id/name 必须来自下列列表）："]
    for key, label in (
        ("director_languages", "导演语言"),
        ("camera_moves", "主运镜 move_id"),
        ("framings", "景别 framing.name"),
        ("camera_speeds", "速度 speed.name"),
        ("camera_angles", "角度 angle.name"),
        ("camera_emotions", "情绪 emotion.name"),
        ("story_bridges", "剧情桥 bridge_id"),
        ("technical_transitions", "技术转场 technical_transition_id"),
    ):
        items = presets.get(key, [])
        sample = ", ".join(f"{item.get('id')}:{item.get('name')}" for item in items[:12])
        if len(items) > 12:
            sample += f" ...共{len(items)}项"
        lines.append(f"- {label}: {sample}")
    return "\n".join(lines)


def _call_ark_planner(*, system: str, user: str, model: str, api_key: str) -> str:
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.35,
    }
    req = urllib.request.Request(
        "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    with batch_i2v.urlopen_with_retry(req, timeout=240, label="导演规划") as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    choices = payload.get("choices") or []
    if not choices:
        raise RuntimeError("导演规划 API 无返回")
    return str(choices[0].get("message", {}).get("content", "")).strip()


def _rule_based_plan(data: dict[str, Any], presets: dict[str, Any]) -> dict[str, Any]:
    """无 API Key 时的确定性回退，便于本地测试。"""
    options = cinematic.normalize_options(data.get("cinematic_options"))
    shots_out: list[dict[str, Any]] = []
    for index, shot in enumerate(data.get("shots", [])):
        move_id = "handheld" if index == 0 else "slow_push"
        shots_out.append(
            {
                "shot_id": shot["shot_id"],
                "camera_contract": {
                    "framing": "中景 Medium Shot",
                    "move_id": move_id,
                    "speed": "快速" if index == 0 else "缓慢",
                    "angle": "平视",
                    "emotion": "烘托紧张" if index == 0 else "服务剧情情绪变化",
                },
                "continuity_in": shot.get("continuity_in", ""),
                "continuity_out": shot.get("continuity_out", ""),
                "technical_transition_id": "cut",
                "prompt_blocks": [{"type": "text", "text": shot.get("prompt", "")}],
                "reasoning": "规则回退：首镜偏紧张 handheld，其余默认 slow_push",
            }
        )
    transitions: dict[str, Any] = {}
    ordered = data.get("shots", [])
    for idx in range(len(ordered) - 1):
        a = ordered[idx]["shot_id"]
        b = ordered[idx + 1]["shot_id"]
        transitions[f"{a}->{b}"] = {"bridge_id": "none", "continuity_out": "", "continuity_in": ""}
    return {
        "director_language_id": options.get("director_language_id", "warm_story"),
        "shots": shots_out,
        "transitions": transitions,
    }


def plan_shots_with_ark(
    *,
    project_path: Path,
    data: dict[str, Any],
    loop_memory_path: Path | None = None,
) -> dict[str, Any]:
    if os.environ.get("ARK_DIRECTOR_PLAN", "1").strip() == "0":
        return _rule_based_plan(data, cinematic.load_presets(ROOT))

    storyboard = (project_path / "storyboard.md").read_text(encoding="utf-8")
    script_path = project_path / "script.txt"
    script = script_path.read_text(encoding="utf-8") if script_path.is_file() else ""
    presets = cinematic.load_presets(ROOT)
    plot_keywords = _extract_plot_keywords(script, storyboard)
    retriever = DirectorKnowledgeRetriever()
    hits = retriever.retrieve(
        f"{script[:1200]}\n{storyboard[:2000]}",
        plot_keywords=plot_keywords,
        top_k=int(os.environ.get("DIRECTOR_RAG_TOP_K", "10")),
    )
    kb_text = retriever.format_for_prompt(hits)
    system = DIRECTOR_PLANNER_PROMPT.read_text(encoding="utf-8") if DIRECTOR_PLANNER_PROMPT.is_file() else ""
    shot_lines = []
    for shot in data.get("shots", []):
        shot_lines.append(f"- {shot.get('shot_id')} ({shot.get('duration_sec')}s): {shot.get('prompt', '')[:240]}")
    user = (
        f"{_build_preset_catalog(presets)}\n\n"
        f"{kb_text}\n\n"
        f"项目标题：{data.get('title', '未命名')}\n"
        f"导演语言卡（项目级）：{cinematic.normalize_options(data.get('cinematic_options')).get('director_language_id')}\n\n"
        f"剧本摘要：\n{script[:2000]}\n\n"
        f"故事版分镜摘要：\n" + "\n".join(shot_lines) + "\n\n"
        f"故事版全文：\n{storyboard[:6000]}\n\n"
        "请输出完整 JSON 规划。"
    )
    api_key = os.environ.get("ARK_API_KEY", "").strip()
    model = os.environ.get("ARK_LLM_MODEL", "doubao-seed-1-6-250615")
    max_attempts = int(os.environ.get("ARK_DIRECTOR_ATTEMPTS", "2"))

    def execute_once(retry_hint: str | None) -> dict[str, Any]:
        prompt = user + (f"\n\n{retry_hint}" if retry_hint else "")
        if not api_key:
            return _rule_based_plan(data, presets)
        raw = _call_ark_planner(system=system, user=prompt, model=model, api_key=api_key)
        return _parse_plan_json(raw)

    def verify_output(plan: dict[str, Any]) -> VerifyResult:
        issues = verify_director_plan(plan, data, presets)
        if not issues:
            return VerifyResult.ok()
        return VerifyResult.fail(issues, retry_hint="请修复下列问题并重新输出完整 JSON：\n- " + "\n- ".join(issues))

    engine = LoopEngine(
        capability_id="director.plan_shots",
        max_iterations=max_attempts,
        memory_path=loop_memory_path,
    )
    result = engine.run_until_pass(execute_once, verify_output)
    if not result.passed:
        raise RuntimeError("导演规划未通过校验：" + "；".join(result.last_issues))
    return result.output


class DirectorPlanCapability:
    id = "director.plan_shots"

    def execute(self, ctx: ProjectContext, **kwargs: Any) -> dict[str, Any]:
        from backend.project_store import loop_runs_dir, read_project

        data = ctx.data or read_project(ctx.project_path)
        memory = loop_runs_dir(ctx.project_path) / f"{kwargs.get('run_id', 'director')}.md"
        plan = plan_shots_with_ark(project_path=ctx.project_path, data=data, loop_memory_path=memory)
        apply_director_plan(ctx.project_path, plan)
        return plan

    def verify(self, ctx: ProjectContext, output: dict[str, Any]) -> VerifyResult:
        from backend.project_store import read_project

        data = read_project(ctx.project_path)
        presets = cinematic.load_presets(ROOT)
        issues = verify_director_plan(output, data, presets)
        if not issues:
            return VerifyResult.ok()
        return VerifyResult.fail(issues)


class DirectorVerifyPlanCapability:
    id = "director.verify_plan"

    def execute(self, ctx: ProjectContext, **kwargs: Any) -> dict[str, Any]:
        return kwargs.get("plan") or {}

    def verify(self, ctx: ProjectContext, output: dict[str, Any]) -> VerifyResult:
        from backend.project_store import read_project

        data = read_project(ctx.project_path)
        presets = cinematic.load_presets(ROOT)
        issues = verify_director_plan(output, data, presets)
        if not issues:
            return VerifyResult.ok()
        return VerifyResult.fail(issues)
