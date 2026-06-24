from __future__ import annotations

import re
from typing import Any

from backend.paths import CLIP_MIN_DURATION, DEFAULT_ASPECT_RATIO


def normalize_aspect_ratio(value: str | None) -> str:
    ratio = (value or DEFAULT_ASPECT_RATIO).strip()
    return ratio if ratio in {"9:16", "16:9", "3:4", "4:3"} else DEFAULT_ASPECT_RATIO


def project_aspect_ratio(data: dict[str, Any]) -> str:
    return normalize_aspect_ratio(data.get("aspect_ratio"))


def describe_project_constraints(data: dict[str, Any]) -> str:
    ratio = project_aspect_ratio(data)
    orientation = "竖屏" if ratio in {"9:16", "3:4"} else "横屏"
    lines = [f"- 画面比例：{ratio} {orientation}，最终成片按此比例输出。"]
    target_duration = data.get("target_duration_sec")
    target_shots = data.get("target_shot_count")
    if target_duration:
        duration = int(target_duration)
        lines.append(
            f"- 【硬性要求】总时长必须为 {duration} 秒：基础信息 `- **总时长**：约 {duration} 秒`，"
            f"且分镜明细表中各镜时长之和必须等于 {duration} 秒。"
        )
    else:
        lines.append("- 目标总时长：未指定，请根据剧本内容自行判断合理总时长。")
    if target_shots:
        shots = int(target_shots)
        shot_range = "S1" if shots == 1 else f"S1 到 S{shots}"
        lines.append(
            f"- 【硬性要求】分镜数必须恰好为 {shots} 镜：基础信息 `- **分镜数**：{shots} 镜`，"
            f"分镜明细表与各镜详情只能包含 {shot_range}，不得多写或少写。"
        )
        if target_duration and shots == 1:
            lines.append(
                f"- 【硬性要求】仅 1 镜时，必须只有 `### S1（{int(target_duration)}秒）`，"
                f"该镜时长为 {int(target_duration)} 秒。"
            )
        elif target_duration and shots > 1:
            lines.append(
                f"- 【硬性要求】{shots} 镜总时长 {int(target_duration)} 秒，请合理分配各镜时长，"
                f"使各镜时长之和恰好等于 {int(target_duration)} 秒（单镜仍须 4-15 秒）。"
            )
    else:
        lines.append("- 目标分镜数：未指定，请根据剧本节奏自行判断合理镜数。")
    lines.append("- 以上带【硬性要求】的条目优先级高于参考模板、视频拆解报告和剧本长度，必须严格执行。")
    return "项目约束：\n" + "\n".join(lines)


def parse_storyboard_total_duration(content: str) -> int:
    total = 0
    for match in re.finditer(r"###\s+S\d+(?:-\d+)?（(\d+)秒）", content):
        total += int(match.group(1))
    if total:
        return total
    table_rows = re.findall(r"^\|\s*(S\d+(?:-\d+)?)\s*\|\s*(\d+)s?\s*\|", content, re.MULTILINE)
    if table_rows:
        return sum(int(duration) for _shot, duration in table_rows)
    header = re.search(r"-\s*\*\*总时长\*\*：约?\s*(\d+)\s*秒", content)
    if header:
        return int(header.group(1))
    return 0


def validate_project_constraints(content: str, data: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    target_shots = data.get("target_shot_count")
    target_duration = data.get("target_duration_sec")
    shot_ids = re.findall(r"###\s+(S\d+(?:-\d+)?)", content)
    if target_shots:
        expected = int(target_shots)
        if len(shot_ids) != expected:
            issues.append(f"分镜数必须为 {expected} 镜，当前为 {len(shot_ids)} 镜（{', '.join(shot_ids) or '无'}）")
        expected_ids = [f"S{index}" for index in range(1, expected + 1)]
        if shot_ids and shot_ids[:expected] != expected_ids:
            issues.append(f"镜号必须连续为 {', '.join(expected_ids)}，当前为 {', '.join(shot_ids)}")
    if target_duration:
        expected_total = int(target_duration)
        actual_total = parse_storyboard_total_duration(content)
        if not actual_total:
            issues.append(
                f"未能解析分镜时长，请确保各镜标题形如 ### S1（{expected_total}秒）且总时长为 {expected_total} 秒"
            )
        elif actual_total != expected_total:
            issues.append(f"各镜时长之和必须为 {expected_total} 秒，当前合计 {actual_total} 秒")
        header = re.search(r"-\s*\*\*总时长\*\*：约?\s*(\d+)\s*秒", content)
        if header and int(header.group(1)) != expected_total:
            issues.append(f"基础信息总时长必须写约 {expected_total} 秒")
        count_match = re.search(r"-\s*\*\*分镜数\*\*：(\d+)\s*镜", content)
        if target_shots and count_match and int(count_match.group(1)) != int(target_shots):
            issues.append(f"基础信息分镜数必须写 {int(target_shots)} 镜")
    return issues
