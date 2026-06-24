from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable

from backend.paths import (
    CINEMATIC_PRESETS,
    DIRECTOR_KB_INDEX,
    DIRECTOR_KNOWLEDGE_DIR,
    ROOT,
)
from loop.knowledge.store import KnowledgeChunk, KnowledgeStore

TABLE_ROW_RE = re.compile(r"^\|\s*\d+\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*$")
HEADING_RE = re.compile(r"^(#{1,3})\s+(.+)$")


def _relative_source(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return path.name


def _split_plot_tags(raw: str) -> list[str]:
    text = (raw or "").strip().strip("|")
    if not text:
        return []
    parts = re.split(r"[、，,/|；;]", text)
    return [part.strip() for part in parts if part.strip()]


def _chunk_text_paragraphs(text: str, *, min_chars: int = 400, max_chars: int = 800) -> list[str]:
    paragraphs = [part.strip() for part in re.split(r"\n{2,}", text) if part.strip()]
    if not paragraphs:
        return []
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            chunks.append(current)
        if len(paragraph) <= max_chars:
            current = paragraph
        else:
            for index in range(0, len(paragraph), max_chars):
                chunks.append(paragraph[index : index + max_chars])
            current = ""
    if current:
        chunks.append(current)
    if not chunks and text.strip():
        chunks.append(text.strip())
    return [chunk for chunk in chunks if len(chunk) >= min_chars // 4 or len(chunks) == 1]


def _preset_name_to_move_id(name: str, presets: dict[str, Any]) -> str | None:
    normalized = (name or "").strip()
    for item in presets.get("camera_moves", []):
        item_name = str(item.get("name", ""))
        if normalized == item_name or normalized in item_name or item_name.startswith(normalized):
            return str(item.get("id"))
    alias = {
        "推镜": "dolly_push",
        "拉镜": "dolly_pull",
        "摇镜": "pan_move",
        "移镜": "tracking_move",
        "跟镜": "follow",
        "手持镜头": "handheld",
        "跟拍": "tracking",
    }
    return alias.get(normalized)


def ingest_experience_md(path: Path, presets: dict[str, Any]) -> list[KnowledgeChunk]:
    if not path.is_file():
        return []
    content = path.read_text(encoding="utf-8")
    rel = _relative_source(path)
    chunks: list[KnowledgeChunk] = []
    index = 0
    for line in content.splitlines():
        match = TABLE_ROW_RE.match(line.strip())
        if not match:
            continue
        title, prompt_text, plot_raw = match.groups()
        if title in {"镜头名称", "---"}:
            continue
        tags = _split_plot_tags(plot_raw)
        move_id = _preset_name_to_move_id(title, presets)
        index += 1
        chunks.append(
            KnowledgeChunk(
                id=f"exp-{index:04d}",
                source=rel,
                title=title.strip(),
                text=f"镜头名称：{title.strip()}\n镜头提示词：{prompt_text.strip()}\n适配情节：{plot_raw.strip()}",
                tags=tags,
                preset_ids=[move_id] if move_id else [],
                kind="move_experience",
            )
        )
    return chunks


def ingest_presets_json(path: Path) -> list[KnowledgeChunk]:
    if not path.is_file():
        return []
    presets = json.loads(path.read_text(encoding="utf-8"))
    rel = _relative_source(path)
    chunks: list[KnowledgeChunk] = []
    index = 0
    groups = {
        "director_languages": "director_language",
        "framings": "framing",
        "camera_moves": "camera_move",
        "camera_speeds": "camera_speed",
        "camera_angles": "camera_angle",
        "camera_emotions": "camera_emotion",
        "camera_actions": "camera_action",
        "story_bridges": "story_bridge",
        "technical_transitions": "technical_transition",
    }
    for key, kind in groups.items():
        for item in presets.get(key, []):
            index += 1
            item_id = str(item.get("id", ""))
            name = str(item.get("name", item_id))
            prompt = str(item.get("prompt", "") or item.get("out", "") or item.get("in", ""))
            hint = str(item.get("category_hint", "") or item.get("description", ""))
            tags = _split_plot_tags(hint)
            text_parts = [f"名称：{name}", f"ID：{item_id}"]
            if prompt:
                text_parts.append(f"提示词：{prompt}")
            if hint:
                text_parts.append(f"适用情节：{hint}")
            chunks.append(
                KnowledgeChunk(
                    id=f"preset-{index:04d}",
                    source=rel,
                    title=name,
                    text="\n".join(text_parts),
                    tags=tags,
                    preset_ids=[item_id] if item_id else [],
                    kind=kind,
                )
            )
    return chunks


def ingest_user_books(directory: Path) -> list[KnowledgeChunk]:
    if not directory.is_dir():
        return []
    chunks: list[KnowledgeChunk] = []
    index = 0
    for path in sorted(directory.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".md", ".txt"}:
            continue
        if path.name.lower() == "readme.md":
            continue
        rel = _relative_source(path)
        content = path.read_text(encoding="utf-8")
        sections: list[tuple[str, str]] = []
        current_title = path.stem
        current_lines: list[str] = []
        for line in content.splitlines():
            heading = HEADING_RE.match(line.strip())
            if heading and current_lines:
                sections.append((current_title, "\n".join(current_lines).strip()))
                current_lines = [line]
                current_title = heading.group(2).strip()
                continue
            current_lines.append(line)
        if current_lines:
            sections.append((current_title, "\n".join(current_lines).strip()))
        for title, body in sections:
            for part in _chunk_text_paragraphs(body):
                index += 1
                chunks.append(
                    KnowledgeChunk(
                        id=f"book-{index:04d}",
                        source=rel,
                        title=title,
                        text=part,
                        tags=[],
                        preset_ids=[],
                        kind="book",
                    )
                )
    return chunks


def collect_all_chunks() -> list[KnowledgeChunk]:
    presets = json.loads(CINEMATIC_PRESETS.read_text(encoding="utf-8"))
    chunks: list[KnowledgeChunk] = []
    chunks.extend(ingest_experience_md(ROOT / "docs" / "导演运镜知识" / "运镜经验.md", presets))
    chunks.extend(ingest_presets_json(CINEMATIC_PRESETS))
    chunks.extend(ingest_user_books(DIRECTOR_KNOWLEDGE_DIR))
    return chunks


def ingest_all(*, rebuild: bool = True) -> KnowledgeStore:
    store = KnowledgeStore(DIRECTOR_KB_INDEX)
    if rebuild or not DIRECTOR_KB_INDEX.is_file():
        store.replace_all(collect_all_chunks())
        store.save()
        return store
    store.load()
    return store
