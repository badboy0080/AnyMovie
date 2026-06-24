from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from backend.paths import DIRECTOR_PLANNER_PROMPT, ROOT
from backend.project_store import read_project, write_project
from seedance import cinematic


def _find_name(items: list[dict[str, Any]], name: str) -> bool:
    target = (name or "").strip()
    return any(str(item.get("name", "")).strip() == target for item in items)


def _shot_ids_from_data(data: dict[str, Any]) -> list[str]:
    return [str(item.get("shot_id")) for item in data.get("shots", []) if item.get("shot_id")]


def verify_director_plan(plan: dict[str, Any], data: dict[str, Any], presets: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    if not isinstance(plan, dict):
        return ["规划结果必须是 JSON 对象"]

    expected_ids = _shot_ids_from_data(data)
    if not expected_ids:
        issues.append("项目中没有分镜，无法应用导演规划")
        return issues

    language_id = plan.get("director_language_id")
    if language_id and not cinematic.find_by_id(presets.get("director_languages", []), str(language_id)):
        issues.append(f"director_language_id 无效: {language_id}")

    shots = plan.get("shots")
    if not isinstance(shots, list) or not shots:
        issues.append("shots 必须是非空数组")
        return issues

    planned_ids = [str(item.get("shot_id", "")) for item in shots if isinstance(item, dict)]
    if planned_ids != expected_ids:
        issues.append(f"镜号必须与故事版一致：期望 {expected_ids}，实际 {planned_ids}")

    move_ids = {str(item.get("id")) for item in presets.get("camera_moves", [])}
    transition_ids = {str(item.get("id")) for item in presets.get("technical_transitions", [])}
    bridge_ids = {str(item.get("id")) for item in presets.get("story_bridges", [])}

    for item in shots:
        if not isinstance(item, dict):
            issues.append("shots 中存在非对象条目")
            continue
        shot_id = str(item.get("shot_id", ""))
        contract = item.get("camera_contract") or {}
        if not isinstance(contract, dict):
            issues.append(f"{shot_id} camera_contract 必须是对象")
            continue
        move_id = str(contract.get("move_id", "")).strip()
        if move_id not in move_ids:
            issues.append(f"{shot_id} move_id 无效: {move_id}")
        for field, key in (
            ("framing", "framings"),
            ("speed", "camera_speeds"),
            ("angle", "camera_angles"),
            ("emotion", "camera_emotions"),
        ):
            value = str(contract.get(field, "")).strip()
            if value and not _find_name(presets.get(key, []), value):
                issues.append(f"{shot_id} {field} 名称不在 presets: {value}")
        tech = str(item.get("technical_transition_id", "cut")).strip()
        if tech not in transition_ids:
            issues.append(f"{shot_id} technical_transition_id 无效: {tech}")
        blocks = item.get("prompt_blocks")
        if blocks is not None and not isinstance(blocks, list):
            issues.append(f"{shot_id} prompt_blocks 必须是数组")

    transitions = plan.get("transitions") or {}
    if not isinstance(transitions, dict):
        issues.append("transitions 必须是对象")
    else:
        for key, transition in transitions.items():
            if not isinstance(transition, dict):
                issues.append(f"transition {key} 必须是对象")
                continue
            bridge_id = str(transition.get("bridge_id", "none")).strip()
            if bridge_id not in bridge_ids:
                issues.append(f"transition {key} bridge_id 无效: {bridge_id}")

    return issues


def apply_director_plan(project_path: Path, plan: dict[str, Any]) -> dict[str, Any]:
    data = read_project(project_path)
    presets = cinematic.load_presets(ROOT)
    issues = verify_director_plan(plan, data, presets)
    if issues:
        raise ValueError("导演规划校验失败：" + "；".join(issues))

    shot_map = {str(item.get("shot_id")): item for item in data.get("shots", [])}
    clips = data.setdefault("clips", {})
    transitions = data.setdefault("transitions", {})

    language_id = plan.get("director_language_id")
    if language_id:
        options = cinematic.normalize_options(data.get("cinematic_options"))
        options["director_language_id"] = str(language_id)
        data["cinematic_options"] = options

    for planned in plan.get("shots", []):
        shot_id = str(planned.get("shot_id"))
        shot = shot_map.get(shot_id)
        if not shot:
            continue
        contract = planned.get("camera_contract") or {}
        shot["camera_contract"] = {
            **cinematic.default_camera_contract(str(contract.get("move_id") or "slow_push")),
            **{k: str(v) for k, v in contract.items() if v is not None and str(v).strip()},
        }
        shot["continuity_in"] = str(planned.get("continuity_in") or "")
        shot["continuity_out"] = str(planned.get("continuity_out") or "")
        shot["technical_transition_id"] = str(planned.get("technical_transition_id") or "cut")
        reasoning = str(planned.get("reasoning") or "").strip()
        if reasoning:
            shot["director_notes"] = reasoning

        blocks = planned.get("prompt_blocks")
        if isinstance(blocks, list) and blocks:
            normalized = cinematic.normalize_blocks(blocks)
            clip = clips.setdefault(
                shot_id,
                {
                    "shot_id": shot_id,
                    "prompt": shot.get("prompt", ""),
                    "prompt_blocks": [],
                    "current_version": None,
                    "versions": [],
                    "status": "pending",
                },
            )
            clip["prompt_blocks"] = normalized
            text_prompt = cinematic.extract_text_from_blocks(normalized)
            if text_prompt:
                clip["prompt"] = text_prompt

    for key, transition in (plan.get("transitions") or {}).items():
        if not isinstance(transition, dict):
            continue
        transitions[str(key)] = {
            "bridge_id": str(transition.get("bridge_id") or "none"),
            "continuity_out": str(transition.get("continuity_out") or ""),
            "continuity_in": str(transition.get("continuity_in") or ""),
        }

    # 把 transition continuity 同步到 shots（与 merge_shot_cinematic_data 行为一致）
    ordered = data.get("shots", [])
    for index, shot in enumerate(ordered):
        shot_id = shot.get("shot_id")
        if index > 0:
            prev_id = ordered[index - 1].get("shot_id")
            prev_key = cinematic.transition_key(str(prev_id), str(shot_id))
            prev_transition = transitions.get(prev_key)
            if prev_transition and prev_transition.get("continuity_in"):
                shot["continuity_in"] = prev_transition["continuity_in"]
        if index < len(ordered) - 1:
            next_id = ordered[index + 1].get("shot_id")
            next_key = cinematic.transition_key(str(shot_id), str(next_id))
            next_transition = transitions.get(next_key)
            if next_transition and next_transition.get("continuity_out"):
                shot["continuity_out"] = next_transition["continuity_out"]

    write_project(project_path, data)
    return data
