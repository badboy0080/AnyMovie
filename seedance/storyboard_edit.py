#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""故事版 Markdown 结构化编辑：插入、删除分镜、重编号、更新元数据。"""

from __future__ import annotations

import re
from typing import Any

SHOT_HEADER_RE = re.compile(r"^### (S(\d+))（(\d+)秒）", re.MULTILINE)
TABLE_ROW_RE = re.compile(r"^\| (S(\d+)) \| ([^|]+) \| ([^|]+) \| ([^|]+) \|", re.MULTILINE)
DEFAULT_NARRATION = "（待填写旁白）"


def list_shot_ids(content: str) -> list[str]:
    return [match.group(1) for match in SHOT_HEADER_RE.finditer(content)]


def shot_number(shot_id: str) -> int:
    return int(shot_id[1:])


def shot_id_from_number(num: int) -> str:
    return f"S{num}"


def parse_style(content: str) -> str:
    match = re.search(r"^- \*\*风格\*\*：(.+)$", content, re.MULTILINE)
    return match.group(1).strip() if match else "电影级质感，主体清晰，光源明确，画面比例16:9，无字幕"


def narration_excerpt(narration: str, limit: int = 40) -> str:
    text = narration.strip() or DEFAULT_NARRATION
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def default_prompt(content: str, narration: str) -> str:
    style = parse_style(content)
    line = narration.strip() or DEFAULT_NARRATION
    return f"{style}。<role>R1</role>说：'{line}'"


def renumber_shot_id(content: str, old_id: str, new_id: str) -> str:
    if old_id == new_id:
        return content
    old_num = shot_number(old_id)
    new_num = shot_number(new_id)

    def replace_table_row(match: re.Match[str]) -> str:
        shot_id = match.group(1)
        if shot_id != old_id:
            return match.group(0)
        return f"| {new_id} | {match.group(3)} | {match.group(4)} | {match.group(5)} |"

    def replace_header(match: re.Match[str]) -> str:
        shot_id, num, duration = match.group(1), match.group(2), match.group(3)
        if shot_id != old_id:
            return match.group(0)
        return f"### {new_id}（{duration}秒）"

    content = TABLE_ROW_RE.sub(replace_table_row, content)
    content = SHOT_HEADER_RE.sub(replace_header, content)
    return content


def renumber_shots_from(content: str, start_num: int) -> str:
    """从 start_num 起，将所有镜号 +1（倒序处理避免冲突）。"""
    shot_ids = list_shot_ids(content)
    if not shot_ids:
        return content
    max_num = max(shot_number(sid) for sid in shot_ids)
    for num in range(max_num, start_num - 1, -1):
        content = renumber_shot_id(content, shot_id_from_number(num), shot_id_from_number(num + 1))
    return content


def build_table_row(shot_id: str, duration_sec: int, narration: str) -> str:
    excerpt = narration_excerpt(narration)
    return f"| {shot_id} | {duration_sec}s | 固定 | {excerpt} |"


def build_detail_block(shot_id: str, duration_sec: int, narration: str, prompt: str) -> str:
    narration_text = narration.strip() or DEFAULT_NARRATION
    prompt_text = prompt.strip() or default_prompt("", narration_text)
    return (
        f"### {shot_id}（{duration_sec}秒）\n\n"
        f"**旁白**：{narration_text}\n\n"
        f"**画面**：{prompt_text}\n"
    )


def insert_table_row(content: str, after_shot_id: str | None, row: str) -> str:
    marker = "## 分镜明细"
    if marker not in content:
        raise ValueError("故事版缺少「## 分镜明细」")
    start = content.index(marker)
    details_marker = "## 各镜详情"
    end = content.index(details_marker) if details_marker in content else len(content)
    section = content[start:end]
    lines = section.splitlines()
    insert_at = len(lines)
    if after_shot_id is None:
        for index, line in enumerate(lines):
            if line.strip().startswith("| S") and not line.strip().startswith("|------"):
                insert_at = index
                break
    else:
        for index, line in enumerate(lines):
            if line.strip().startswith(f"| {after_shot_id} |"):
                insert_at = index + 1
                break
        else:
            raise ValueError(f"分镜明细表格中未找到 {after_shot_id}")
    lines.insert(insert_at, row)
    new_section = "\n".join(lines)
    return content[:start] + new_section + content[end:]


def insert_detail_block(content: str, after_shot_id: str | None, block: str) -> str:
    marker = "## 各镜详情"
    if marker not in content:
        raise ValueError("故事版缺少「## 各镜详情」")
    start = content.index(marker) + len(marker)
    tail = content[start:]
    if after_shot_id is None:
        insert_at = 0
        while insert_at < len(tail) and tail[insert_at] in "\r\n":
            insert_at += 1
        new_tail = "\n\n" + block + tail[insert_at:]
        return content[: start] + new_tail

    pattern = re.compile(
        rf"(### {re.escape(after_shot_id)}（\d+秒）.*?(?=\n### S\d+|\n## |\Z))",
        re.DOTALL,
    )
    match = pattern.search(tail)
    if not match:
        raise ValueError(f"各镜详情中未找到 {after_shot_id}")
    insert_pos = match.end()
    new_tail = tail[:insert_pos] + "\n\n" + block + tail[insert_pos:]
    return content[:start] + new_tail


def update_storyboard_meta(content: str) -> str:
    durations: list[int] = []
    for match in SHOT_HEADER_RE.finditer(content):
        durations.append(int(match.group(3)))
    count = len(durations)
    total = sum(durations)
    minutes = total // 60
    seconds = total % 60
    if minutes:
        duration_label = f"约 {total} 秒（{minutes} 分 {seconds} 秒）"
    else:
        duration_label = f"约 {total} 秒"

    content = re.sub(r"^- \*\*分镜数\*\*：.+$", f"- **分镜数**：{count} 镜", content, count=1, flags=re.MULTILINE)
    content = re.sub(r"^- \*\*总时长\*\*：.+$", f"- **总时长**：{duration_label}", content, count=1, flags=re.MULTILINE)
    return content


def insert_shot(
    content: str,
    after_shot_id: str | None,
    *,
    duration_sec: int,
    narration: str = "",
    prompt: str = "",
) -> tuple[str, str]:
    """
    在 after_shot_id 之后插入新分镜；after_shot_id=None 表示插到最前面。
    返回 (新 markdown, 新镜 shot_id)。
    """
    shot_ids = list_shot_ids(content)
    if after_shot_id is not None and after_shot_id not in shot_ids:
        raise ValueError(f"未找到分镜 {after_shot_id}")

    if after_shot_id is None:
        new_num = 1
    else:
        new_num = shot_number(after_shot_id) + 1

    if shot_ids and new_num <= max(shot_number(sid) for sid in shot_ids):
        content = renumber_shots_from(content, new_num)

    new_shot_id = shot_id_from_number(new_num)
    narration_text = narration.strip() or DEFAULT_NARRATION
    prompt_text = prompt.strip() or default_prompt(content, narration_text)

    content = insert_table_row(content, after_shot_id, build_table_row(new_shot_id, duration_sec, narration_text))
    content = insert_detail_block(
        content,
        after_shot_id,
        build_detail_block(new_shot_id, duration_sec, narration_text, prompt_text),
    )
    content = update_storyboard_meta(content)
    return content, new_shot_id


def renumber_shots_down(content: str, start_num: int) -> str:
    """从 start_num+1 起，将所有镜号 -1（正序处理）。"""
    shot_ids = list_shot_ids(content)
    if not shot_ids:
        return content
    max_num = max(shot_number(sid) for sid in shot_ids)
    for num in range(start_num + 1, max_num + 1):
        content = renumber_shot_id(content, shot_id_from_number(num), shot_id_from_number(num - 1))
    return content


def remove_table_row(content: str, shot_id: str) -> str:
    marker = "## 分镜明细"
    if marker not in content:
        raise ValueError("故事版缺少「## 分镜明细」")
    start = content.index(marker)
    details_marker = "## 各镜详情"
    end = content.index(details_marker) if details_marker in content else len(content)
    section = content[start:end]
    lines = section.splitlines()
    for index, line in enumerate(lines):
        if line.strip().startswith(f"| {shot_id} |"):
            lines.pop(index)
            new_section = "\n".join(lines)
            return content[:start] + new_section + content[end:]
    raise ValueError(f"分镜明细表格中未找到 {shot_id}")


def remove_detail_block(content: str, shot_id: str) -> str:
    marker = "## 各镜详情"
    if marker not in content:
        raise ValueError("故事版缺少「## 各镜详情」")
    start = content.index(marker) + len(marker)
    tail = content[start:]
    pattern = re.compile(
        rf"\n?### {re.escape(shot_id)}（\d+秒）.*?(?=\n### S\d+|\n## |\Z)",
        re.DOTALL,
    )
    match = pattern.search(tail)
    if not match:
        raise ValueError(f"各镜详情中未找到 {shot_id}")
    new_tail = tail[: match.start()] + tail[match.end() :]
    if new_tail.startswith("\n\n\n"):
        new_tail = "\n\n" + new_tail.lstrip("\n")
    return content[:start] + new_tail


def delete_shot(content: str, shot_id: str) -> str:
    shot_ids = list_shot_ids(content)
    if shot_id not in shot_ids:
        raise ValueError(f"未找到分镜 {shot_id}")
    deleted_num = shot_number(shot_id)
    content = remove_table_row(content, shot_id)
    content = remove_detail_block(content, shot_id)
    if deleted_num < max(shot_number(sid) for sid in shot_ids):
        content = renumber_shots_down(content, deleted_num)
    return update_storyboard_meta(content)


def delete_renames(shot_id: str, existing_ids: list[str]) -> list[tuple[str, str]]:
    """返回删除后需正序迁移的 [(旧id, 新id), ...] 映射。"""
    if shot_id not in existing_ids:
        return []
    deleted_num = shot_number(shot_id)
    max_num = max(shot_number(sid) for sid in existing_ids)
    return [
        (shot_id_from_number(num), shot_id_from_number(num - 1))
        for num in range(deleted_num + 1, max_num + 1)
    ]


def insert_index_and_renames(after_shot_id: str | None, existing_ids: list[str]) -> tuple[int, list[tuple[str, str]]]:
    """返回 (新镜序号, [(旧id, 新id), ...] 需倒序重命名的映射)。"""
    if after_shot_id is None:
        new_num = 1
    else:
        new_num = shot_number(after_shot_id) + 1
    renames: list[tuple[str, str]] = []
    if not existing_ids:
        return new_num, renames
    max_num = max(shot_number(sid) for sid in existing_ids)
    if new_num <= max_num:
        for num in range(max_num, new_num - 1, -1):
            renames.append((shot_id_from_number(num), shot_id_from_number(num + 1)))
    return new_num, renames
